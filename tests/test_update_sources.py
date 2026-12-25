"""update_sources 的离线单元测试：不联网、不读真实上游。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import update_sources as us  # noqa: E402

FILTER_CFG = {
    "exclude_group_keywords": ["漫画", "听书", "有声", "影视", "视频", "音乐"],
    "block_keywords": ["破解", "全解锁"],
    "login_keywords": ["需登录", "登录后", "验证码", "人机验证", "cloudflare"],
    "login_negations": ["无需登录", "免登录", "无需验证", "无验证码"],
}


def make_source(**overrides):
    """一条结构合格的文本小说源，可用 overrides 改字段。"""
    src = {
        "bookSourceName": "示例小说",
        "bookSourceUrl": "https://example.com",
        "bookSourceType": 0,
        "bookSourceGroup": "小说",
        "searchUrl": "https://example.com/search?q={{key}}",
        "ruleSearch": {"bookList": ".item", "name": "a@text"},
        "ruleToc": {"chapterList": ".toc a", "chapterName": "text"},
        "ruleContent": {"content": "#content@text"},
    }
    src.update(overrides)
    return src


class NormalizeUrlTest(unittest.TestCase):
    def test_strips_double_hash_author_mark(self):
        self.assertEqual(
            us.normalize_url("https://example.com##@遇知"), "https://example.com"
        )

    def test_strips_single_hash_author_mark(self):
        self.assertEqual(
            us.normalize_url("https://example.com/path#妍希"),
            "https://example.com/path",
        )

    def test_strips_trailing_slash(self):
        self.assertEqual(us.normalize_url("https://example.com/"), "https://example.com")
        self.assertEqual(
            us.normalize_url("https://example.com/book/"), "https://example.com/book"
        )

    def test_lowercases_scheme_and_host(self):
        self.assertEqual(
            us.normalize_url("HTTPS://Example.COM/Book"), "https://example.com/Book"
        )

    def test_same_source_different_marks_collide(self):
        a = us.normalize_url("https://EXAMPLE.com/##作者甲")
        b = us.normalize_url("https://example.com#作者乙")
        self.assertEqual(a, b)


class IsUsableShapeTest(unittest.TestCase):
    def test_valid_source_passes(self):
        ok, reason = us.is_usable_shape(make_source(), FILTER_CFG)
        self.assertTrue(ok, reason)

    def test_non_text_type_rejected(self):
        for type_id in (1, 2, 3, 4):  # 听书/图片/文件/视频
            ok, reason = us.is_usable_shape(
                make_source(bookSourceType=type_id), FILTER_CFG
            )
            self.assertFalse(ok)
            self.assertEqual(reason, "not_text_type")

    def test_comic_group_rejected(self):
        ok, reason = us.is_usable_shape(
            make_source(bookSourceGroup="漫画"), FILTER_CFG
        )
        self.assertFalse(ok)
        self.assertTrue(reason.startswith("excluded_keyword"))

    def test_missing_search_rule_rejected(self):
        ok, reason = us.is_usable_shape(make_source(searchUrl=""), FILTER_CFG)
        self.assertFalse(ok)
        self.assertEqual(reason, "missing_search_rule")

    def test_missing_toc_rule_rejected(self):
        ok, reason = us.is_usable_shape(make_source(ruleToc={}), FILTER_CFG)
        self.assertFalse(ok)
        self.assertEqual(reason, "missing_toc_rule")

    def test_missing_content_rule_rejected(self):
        ok, reason = us.is_usable_shape(make_source(ruleContent={}), FILTER_CFG)
        self.assertFalse(ok)
        self.assertEqual(reason, "missing_content_rule")

    def test_block_keyword_in_name_rejected(self):
        ok, reason = us.is_usable_shape(
            make_source(bookSourceName="某站全解锁"), FILTER_CFG
        )
        self.assertFalse(ok)
        self.assertTrue(reason.startswith("blocked_keyword"))

    def test_block_keyword_in_comment_rejected(self):
        ok, reason = us.is_usable_shape(
            make_source(bookSourceComment="破解版"), FILTER_CFG
        )
        self.assertFalse(ok)
        self.assertTrue(reason.startswith("blocked_keyword"))


    def test_login_url_rejected(self):
        ok, reason = us.is_usable_shape(
            make_source(loginUrl="https://example.com/login"), FILTER_CFG
        )
        self.assertFalse(ok)
        self.assertTrue(reason.startswith("login_or_verification"))

    def test_login_ui_rejected(self):
        ok, _ = us.is_usable_shape(make_source(loginUi="webView"), FILTER_CFG)
        self.assertFalse(ok)

    def test_login_keyword_in_comment_rejected(self):
        ok, _ = us.is_usable_shape(
            make_source(bookSourceComment="需登录后阅读"), FILTER_CFG
        )
        self.assertFalse(ok)

    def test_captcha_keyword_rejected(self):
        ok, _ = us.is_usable_shape(
            make_source(bookSourceComment="搜索要过验证码"), FILTER_CFG
        )
        self.assertFalse(ok)

    def test_no_login_needed_kept(self):
        ok, reason = us.is_usable_shape(
            make_source(bookSourceComment="无需登录，无验证码"), FILTER_CFG
        )
        self.assertTrue(ok, reason)


class DedupeTest(unittest.TestCase):
    def test_keeps_more_complete(self):
        sparse = make_source(_priority=10)
        rich = make_source(
            _priority=40,  # 优先级更低，但规则更完整
            exploreUrl="https://example.com/rank",
            ruleExplore={"bookList": ".item"},
            ruleBookInfo={"name": "h1@text", "author": ".author@text"},
        )
        result = us.dedupe([sparse, rich])
        self.assertEqual(len(result), 1)
        self.assertIs(result[0], rich)

    def test_different_urls_both_kept(self):
        a = make_source(bookSourceUrl="https://a.example.com", _priority=10)
        b = make_source(bookSourceUrl="https://b.example.com", _priority=10)
        self.assertEqual(len(us.dedupe([a, b])), 2)


class ClassifyStatusTest(unittest.TestCase):
    def test_ok(self):
        for status in (200, 204, 301, 302):
            self.assertEqual(us.classify_status(status), us.OK)

    def test_dead(self):
        for status in (404, 410):
            self.assertEqual(us.classify_status(status), us.DEAD)

    def test_restricted(self):
        for status in (401, 403, 405, 406, 429, 451):
            self.assertEqual(us.classify_status(status), us.RESTRICTED)

    def test_unknown(self):
        for status in (500, 502, 503, 418):
            self.assertEqual(us.classify_status(status), us.UNKNOWN)


class ApplyProbeTest(unittest.TestCase):
    def run_probe(self, cls, *, prev_keys, state=None, evidence="http_404"):
        src = make_source()
        probe_results = {us.probe_url(src): (cls, evidence)}
        kept, removed, new_state = us.apply_probe(
            [src], probe_results, state or {}, prev_keys, dead_weeks=2
        )
        return src, kept, removed, new_state

    def test_new_dead_source_not_added(self):
        _, kept, removed, _ = self.run_probe(us.DEAD, prev_keys=set())
        self.assertEqual(kept, [])
        self.assertEqual(len(removed), 1)

    def test_old_source_first_dead_week_kept(self):
        key = us.normalize_url("https://example.com")
        _, kept, removed, new_state = self.run_probe(us.DEAD, prev_keys={key})
        self.assertEqual(len(kept), 1)
        self.assertEqual(removed, [])
        self.assertEqual(new_state[key]["consecutive_dead"], 1)

    def test_old_source_second_consecutive_dead_week_removed(self):
        key = us.normalize_url("https://example.com")
        state = {key: {"consecutive_dead": 1, "first_seen": "2026-01-01T00:00:00Z"}}
        _, kept, removed, new_state = self.run_probe(
            us.DEAD, prev_keys={key}, state=state
        )
        self.assertEqual(kept, [])
        self.assertEqual(len(removed), 1)
        self.assertEqual(new_state[key]["consecutive_dead"], 2)

    def test_restricted_403_kept_and_streak_reset(self):
        key = us.normalize_url("https://example.com")
        state = {key: {"consecutive_dead": 1}}
        _, kept, removed, new_state = self.run_probe(
            us.RESTRICTED, prev_keys={key}, state=state, evidence="http_403"
        )
        self.assertEqual(len(kept), 1)
        self.assertEqual(removed, [])
        self.assertEqual(new_state[key]["consecutive_dead"], 0)

    def test_unknown_does_not_accumulate(self):
        key = us.normalize_url("https://example.com")
        state = {key: {"consecutive_dead": 1}}
        _, kept, removed, new_state = self.run_probe(
            us.UNKNOWN, prev_keys={key}, state=state, evidence="TimeoutError"
        )
        self.assertEqual(len(kept), 1)
        self.assertEqual(removed, [])
        self.assertEqual(new_state[key]["consecutive_dead"], 1)

    def test_ok_kept_and_streak_reset(self):
        key = us.normalize_url("https://example.com")
        state = {key: {"consecutive_dead": 1}}
        _, kept, removed, new_state = self.run_probe(
            us.OK, prev_keys={key}, state=state, evidence="http_200"
        )
        self.assertEqual(len(kept), 1)
        self.assertEqual(removed, [])
        self.assertEqual(new_state[key]["consecutive_dead"], 0)
        self.assertIn("last_ok", new_state[key])


if __name__ == "__main__":
    unittest.main()
