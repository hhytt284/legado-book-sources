#!/usr/bin/env python3
"""每周抓取公开 Legado 书源上游，合并去重、探活、去失效，输出可导入合集。

判定原则（避免海外 CI 误杀国内站点）：
- 只把 404 / 410 / DNS 不存在算作“确定失效”，且要连续多周才移除；
- 403 / 401 / 429 等受限（WAF、地域、人机验证）说明站点活着，保留；
- 超时 / 5xx / TLS 错误算“未知”，保留且不累计失效周数；
- 新源首次探活即确定失效的，不加入合集；
- 任一上游抓取失败，或合集数量骤降超过阈值，整轮中止、不写文件，
  防止上游临时故障把好源整批删掉。

CI 无法完整执行 Legado 的 JS / WebView 规则，所以“可用”指：
结构完整（搜索/目录/正文规则齐全）+ 站点可达或受限。最终以 App 内实测为准。

只用标准库，无第三方依赖。用法：
    python3 scripts/update_sources.py            # 抓取 + 探活 + 写 dist/
    python3 scripts/update_sources.py --no-probe # 只抓取清洗，不探活
    python3 scripts/update_sources.py --dry-run  # 不写任何文件，只打印报告
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import re
import socket
import ssl
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "upstreams.json"
CUSTOM_DIR = ROOT / "sources" / "custom"
DIST_DIR = ROOT / "dist"
STATE_PATH = ROOT / "data" / "state.json"

USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
)

# ---------------------------------------------------------------- 基础工具


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path: Path, default):
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    tmp.replace(path)


def fetch_json(url: str, timeout: int = 60):
    """抓取一个上游 JSON。失败抛异常，由调用方决定是否整轮中止。"""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    text = raw.decode("utf-8-sig", errors="replace").strip()
    data = json.loads(text)
    if isinstance(data, dict):  # 个别上游是单源对象
        data = [data]
    if not isinstance(data, list):
        raise ValueError(f"上游不是 JSON 数组: {url}")
    return data


# ---------------------------------------------------------------- 清洗去重

_AUTHOR_MARK = re.compile(r"(##.*|#.*)$")


def normalize_url(url: str) -> str:
    """规范化 bookSourceUrl 作为去重键：去掉作者标记、统一大小写与尾斜杠。"""
    url = (url or "").strip()
    url = _AUTHOR_MARK.sub("", url).strip()
    parts = urlsplit(url)
    if not parts.netloc:
        return url.rstrip("/").lower()
    scheme = (parts.scheme or "https").lower()
    netloc = parts.netloc.lower()
    path = parts.path.rstrip("/")
    return urlunsplit((scheme, netloc, path, parts.query, ""))


def probe_url(source: dict) -> str:
    """探活地址：规范化后的站点根地址（只探域名是否活着，不探具体规则）。"""
    parts = urlsplit(normalize_url(source.get("bookSourceUrl", "")))
    if not parts.netloc:
        return ""
    return urlunsplit((parts.scheme or "https", parts.netloc, "/", "", ""))


def completeness(source: dict) -> int:
    """规则完整度打分，去重时保留更完整的一条。"""
    score = 0
    for key in ("searchUrl", "exploreUrl", "bookUrlPattern", "header", "loginUrl"):
        if source.get(key):
            score += 1
    for group in ("ruleSearch", "ruleExplore", "ruleBookInfo", "ruleToc", "ruleContent"):
        rules = source.get(group) or {}
        if isinstance(rules, dict):
            score += sum(1 for v in rules.values() if v)
    return score


def is_usable_shape(source, cfg_filter: dict) -> tuple[bool, str]:
    """结构过滤：文本小说源 + 搜索/目录/正文规则齐全。返回 (是否保留, 原因)。"""
    if not isinstance(source, dict):
        return False, "not_object"
    if source.get("bookSourceType", 0) != 0:
        return False, "not_text_type"
    name = str(source.get("bookSourceName") or "").strip()
    url = str(source.get("bookSourceUrl") or "").strip()
    if not name or not url:
        return False, "missing_name_or_url"
    if not urlsplit(normalize_url(url)).netloc:
        return False, "bad_url"
    group = str(source.get("bookSourceGroup") or "")
    for kw in cfg_filter.get("exclude_group_keywords", []):
        if kw in group or kw in name:
            return False, f"excluded_keyword:{kw}"
    comment = str(source.get("bookSourceComment") or "")
    for kw in cfg_filter.get("block_keywords", []):
        if kw.lower() in name.lower() or kw.lower() in comment.lower():
            return False, f"blocked_keyword:{kw}"
    # 需要登录 / 人机验证的源一律去掉（用户 2026-12-25 要求）
    for field in ("loginUrl", "loginUi", "loginCheckJs"):
        if str(source.get(field) or "").strip():
            return False, f"login_or_verification:{field}"
    text = f"{name}\n{comment}".lower()
    for neg in cfg_filter.get("login_negations", []):
        text = text.replace(neg.lower(), "")
    for kw in cfg_filter.get("login_keywords", []):
        if kw.lower() in text:
            return False, f"login_or_verification:{kw}"
    rule_search = source.get("ruleSearch") or {}
    rule_toc = source.get("ruleToc") or {}
    rule_content = source.get("ruleContent") or {}
    if not (source.get("searchUrl") and rule_search.get("bookList")):
        return False, "missing_search_rule"
    if not rule_toc.get("chapterList"):
        return False, "missing_toc_rule"
    if not rule_content.get("content"):
        return False, "missing_content_rule"
    return True, ""


def dedupe(candidates: list[dict]) -> list[dict]:
    """candidates 每项含 _priority（越小越优先）。同 URL 保留完整度高、
    更新时间新、优先级高的一条。"""
    best: dict[str, dict] = {}
    for cand in candidates:
        key = normalize_url(cand["bookSourceUrl"])
        rank = (
            completeness(cand),
            int(cand.get("lastUpdateTime") or 0),
            -int(cand.get("_priority", 999)),
        )
        if key not in best or rank > best[key][0]:
            best[key] = (rank, cand)
    return [item[1] for item in best.values()]


# ---------------------------------------------------------------- 探活

DEAD, RESTRICTED, OK, UNKNOWN = "dead", "restricted", "ok", "unknown"


def classify_status(status: int) -> str:
    if 200 <= status < 400:
        return OK
    if status in (404, 410):
        return DEAD
    if status in (401, 403, 405, 406, 429, 451):
        return RESTRICTED
    return UNKNOWN


def probe_one(url: str, timeout: int) -> tuple[str, str]:
    """探活单个站点根地址，返回 (分类, 证据)。"""
    if not url:
        return UNKNOWN, "no_url"
    host = urlsplit(url).hostname or ""
    try:
        socket.getaddrinfo(host, 443)
    except socket.gaierror:
        return DEAD, "dns_not_found"
    except Exception as exc:  # DNS 临时故障不算死
        return UNKNOWN, f"dns_error:{type(exc).__name__}"
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(
            url, method=method, headers={"User-Agent": USER_AGENT}
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return classify_status(resp.status), f"http_{resp.status}"
        except urllib.error.HTTPError as exc:
            if method == "HEAD" and exc.code in (405, 501):
                continue  # 不支持 HEAD，换 GET 再试
            return classify_status(exc.code), f"http_{exc.code}"
        except (ssl.SSLError, ConnectionError, TimeoutError, OSError) as exc:
            return UNKNOWN, f"{type(exc).__name__}"
        except Exception as exc:
            return UNKNOWN, f"{type(exc).__name__}"
    return UNKNOWN, "unreachable"


def probe_all(sources: list[dict], timeout: int, concurrency: int) -> dict[str, tuple[str, str]]:
    """按站点根地址探活（同域只探一次）。"""
    urls = {probe_url(s) for s in sources}
    urls.discard("")
    results: dict[str, tuple[str, str]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = {pool.submit(probe_one, u, timeout): u for u in urls}
        for fut in concurrent.futures.as_completed(futures):
            results[futures[fut]] = fut.result()
    return results


# ---------------------------------------------------------------- 主流程


def collect(cfg: dict) -> tuple[list[dict], list[dict]]:
    """抓取所有启用的上游 + 本地 custom 源。任一上游失败直接抛异常。"""
    candidates: list[dict] = []
    upstream_report = []
    for up in cfg.get("upstreams", []):
        if not up.get("enabled", True):
            continue
        data = fetch_json(up["url"])
        kept = 0
        excluded_login = 0
        for src in data:
            ok, reason = is_usable_shape(src, cfg.get("filter", {}))
            if not ok and reason.startswith("login_or_verification"):
                excluded_login += 1
            if ok:
                src = dict(src)
                src["_priority"] = up.get("priority", 999)
                src["_origin"] = up["name"]
                candidates.append(src)
                kept += 1
        upstream_report.append(
            {"name": up["name"], "url": up["url"], "fetched": len(data), "kept": kept,
             "excluded_login_or_verification": excluded_login}
        )
        print(f"[上游] {up['name']}: 抓到 {len(data)} 条，结构合格 {kept} 条")
    if CUSTOM_DIR.exists():
        for path in sorted(CUSTOM_DIR.glob("*.json")):
            data = load_json(path, [])
            if isinstance(data, dict):
                data = [data]
            kept = 0
            excluded_login = 0
            for src in data:
                ok, reason = is_usable_shape(src, cfg.get("filter", {}))
                if not ok and reason.startswith("login_or_verification"):
                    excluded_login += 1
                if ok:
                    src = dict(src)
                    src["_priority"] = 0  # 本地自维护源最优先
                    src["_origin"] = f"custom/{path.name}"
                    candidates.append(src)
                    kept += 1
            upstream_report.append(
                {"name": f"custom/{path.name}", "url": "", "fetched": len(data), "kept": kept,
                 "excluded_login_or_verification": excluded_login}
            )
            print(f"[本地] {path.name}: {len(data)} 条，结构合格 {kept} 条")
    return candidates, upstream_report


def apply_probe(sources, probe_results, state, prev_keys, dead_weeks):
    """结合探活结果与历史状态，决定保留/移除。返回 (保留列表, 移除列表, 新状态)。"""
    kept, removed = [], []
    new_state = {}
    today = now_iso()
    for src in sources:
        key = normalize_url(src["bookSourceUrl"])
        cls, evidence = probe_results.get(probe_url(src), (UNKNOWN, "not_probed"))
        old = state.get(key, {})
        dead_streak = int(old.get("consecutive_dead", 0))
        if cls == DEAD:
            dead_streak += 1
        elif cls in (OK, RESTRICTED):
            dead_streak = 0
        # UNKNOWN 不累计也不清零
        entry = {
            "name": src.get("bookSourceName", ""),
            "first_seen": old.get("first_seen", today),
            "last_seen": today,
            "last_probe": cls,
            "last_evidence": evidence,
            "consecutive_dead": dead_streak,
        }
        if cls in (OK, RESTRICTED):
            entry["last_ok"] = today
        elif old.get("last_ok"):
            entry["last_ok"] = old["last_ok"]
        new_state[key] = entry

        is_new = key not in prev_keys
        if cls == DEAD and is_new:
            removed.append({**public(src), "_removed_reason": f"新源探活失效({evidence})"})
        elif cls == DEAD and dead_streak >= dead_weeks:
            removed.append(
                {**public(src), "_removed_reason": f"连续{dead_streak}周确定失效({evidence})"}
            )
        else:
            kept.append(src)
    return kept, removed, new_state


def public(source: dict) -> dict:
    """去掉内部字段，得到可导入的书源对象。"""
    return {k: v for k, v in source.items() if not k.startswith("_")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-probe", action="store_true", help="不探活，只抓取清洗")
    parser.add_argument("--dry-run", action="store_true", help="不写文件，只打印报告")
    parser.add_argument("--allow-partial", action="store_true",
                        help="某个上游抓取失败时仍继续（默认整轮中止）")
    args = parser.parse_args()

    cfg = load_json(CONFIG_PATH, {})
    probe_cfg = cfg.get("probe", {})
    prev_dist = load_json(DIST_DIR / "book-sources.json", [])
    prev_keys = {normalize_url(s.get("bookSourceUrl", "")) for s in prev_dist}
    state = load_json(STATE_PATH, {})

    try:
        candidates, upstream_report = collect(cfg)
    except Exception as exc:
        if not args.allow_partial:
            print(f"上游抓取失败，整轮中止（不改动现有合集）: {exc}", file=sys.stderr)
            return 1
        raise

    sources = dedupe(candidates)
    print(f"[去重] 候选 {len(candidates)} 条 -> 去重后 {len(sources)} 条")

    if args.no_probe:
        kept, removed, new_state = sources, [], state
        probe_summary = {"skipped": True}
    else:
        results = probe_all(
            sources,
            timeout=int(probe_cfg.get("timeout_seconds", 8)),
            concurrency=int(probe_cfg.get("concurrency", 16)),
        )
        kept, removed, new_state = apply_probe(
            sources, results, state, prev_keys,
            dead_weeks=int(probe_cfg.get("dead_weeks_to_remove", 2)),
        )
        probe_summary = {}
        for cls, _ in results.values():
            probe_summary[cls] = probe_summary.get(cls, 0) + 1
        print(f"[探活] 站点分类: {probe_summary}，移除 {len(removed)} 条")

    kept_public = sorted(
        (public(s) for s in kept),
        key=lambda s: (str(s.get("bookSourceGroup") or ""), str(s.get("bookSourceName") or "")),
    )
    kept_keys = {normalize_url(s["bookSourceUrl"]) for s in kept_public}
    added = sorted(kept_keys - prev_keys)
    gone = sorted(prev_keys - kept_keys)

    # 安全闸：数量骤降说明上游出问题，宁可不更新
    max_drop = float(probe_cfg.get("max_drop_ratio", 0.3))
    if prev_keys and len(kept_public) < len(prev_keys) * (1 - max_drop):
        print(
            f"合集数量从 {len(prev_keys)} 骤降到 {len(kept_public)}"
            f"（超过 {max_drop:.0%}），疑似上游故障，整轮中止。",
            file=sys.stderr,
        )
        return 1

    report = {
        "updated_at": now_iso(),
        "total": len(kept_public),
        "previous_total": len(prev_keys),
        "added_count": len(added),
        "removed_count": len(gone),
        "probe_sites": probe_summary,
        "excluded_login_or_verification": sum(
            up.get("excluded_login_or_verification", 0) for up in upstream_report
        ),
        "upstreams": upstream_report,
        "content_hash": hashlib.sha256(
            json.dumps(kept_public, ensure_ascii=False, sort_keys=True).encode()
        ).hexdigest(),
    }
    print(json.dumps(report, ensure_ascii=False, indent=1))

    if args.dry_run:
        print("[dry-run] 未写任何文件")
        return 0

    write_json(DIST_DIR / "book-sources.json", kept_public)
    write_json(DIST_DIR / "removed.json", removed)
    write_json(DIST_DIR / "report.json", report)
    write_json(STATE_PATH, new_state)
    (DIST_DIR / "report.md").write_text(render_report_md(report, removed), encoding="utf-8")
    print(f"[完成] dist/book-sources.json 共 {len(kept_public)} 条")
    return 0


def render_report_md(report: dict, removed: list[dict]) -> str:
    lines = [
        "# 书源更新报告",
        "",
        f"- 更新时间（UTC）：{report['updated_at']}",
        f"- 合集总数：**{report['total']}** 条（上周 {report['previous_total']} 条）",
        f"- 本周新增：{report['added_count']} 条；移除：{report['removed_count']} 条",
        f"- 探活站点分类：{report['probe_sites']}",
        f"- 因需要登录/验证去掉：{report.get('excluded_login_or_verification', 0)} 条",
        "",
        "## 上游",
        "",
    ]
    for up in report["upstreams"]:
        lines.append(f"- {up['name']}：抓到 {up['fetched']} 条，结构合格 {up['kept']} 条")
    if removed:
        lines += ["", "## 本周移除（确定失效）", ""]
        for src in removed:
            lines.append(
                f"- {src.get('bookSourceName')}（{src.get('bookSourceUrl')}）"
                f" — {src.get('_removed_reason')}"
            )
    lines += [
        "",
        "> 判定说明：404/410/DNS 不存在连续多周才移除；403/429 受限与超时保留，",
        "> 避免海外 CI 误杀国内站点。CI 无法完整执行 Legado 的 JS/WebView 规则，",
        "> “可用”指结构完整 + 站点可达或受限，最终以 App 内实测为准。",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
