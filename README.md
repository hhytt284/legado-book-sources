# Legado 阅读书源自动更新仓库

每周自动抓取多个公开的 Legado（阅读 App）小说书源合集，合并去重、过滤非小说源与需要登录/人机验证的源、探活站点，**去掉确定失效的源、加入新出现的可用源**，生成一份可以直接网络导入的书源合集。


## 导入方法

打开阅读 App → 我的 → 书源管理 → 右上角菜单 → **网络导入**，粘贴下面任意一条：

```
https://raw.githubusercontent.com/hhytt284/legado-book-sources/main/dist/book-sources.json
```

国内访问 GitHub Raw 慢时用镜像（内容相同，CDN 缓存可能延迟几小时；2026-12-25 实测均可达且为最新版）：

```
https://cdn.jsdelivr.net/gh/hhytt284/legado-book-sources@main/dist/book-sources.json
https://fastly.jsdelivr.net/gh/hhytt284/legado-book-sources@main/dist/book-sources.json
https://gcore.jsdelivr.net/gh/hhytt284/legado-book-sources@main/dist/book-sources.json
https://cdn.statically.io/gh/hhytt284/legado-book-sources/main/dist/book-sources.json
```

也可以下载 `dist/book-sources.json` 后在 App 里**本地导入**。反复导入同一地址即可更新到最新版，App 会自己合并去重，不会越导越多。

## 每周自动更新机制

GitHub Actions 每周一北京时间约 10:17 自动运行（`.github/workflows/weekly-update.yml`），也可以在仓库的 Actions 页手动触发（可勾选是否探活）。每轮做四件事：

1. **抓取**：拉取 `config/upstreams.json` 里所有启用的上游合集，加上 `sources/custom/` 里自己维护的源。任一上游抓取失败，整轮中止、不改动现有合集，防止上游临时故障误删好源。
2. **清洗**：只保留文本小说源（`bookSourceType = 0`，剔除漫画/听书/影视等分组和解锁付费类关键词），且搜索、目录、正文规则齐全；同站点多条规则去重，保留规则最完整的一条。
3. **探活**：逐个站点根地址探活（同域只探一次），按下面的规则判定去留。
4. **发布**：有变更才自动提交，合集写到 `dist/book-sources.json`，本周报告在 `dist/report.md` / `dist/report.json`，被移除的源记录在 `dist/removed.json`。合集数量单周骤降超过 30% 时整轮中止，疑似上游故障。

### 判定规则

GitHub Actions 的机器在海外，访问国内站点经常被 WAF 拦或超时，所以判定故意保守——**宁可多留一周，不误杀好源**：

| 探活结果 | 含义 | 处理 |
|---|---|---|
| 200–399 | 站点可达 | 保留，失效计数清零 |
| 401 / 403 / 405 / 406 / 429 / 451 | 受限（WAF、人机验证、地域限制） | 保留（站点活着），失效计数清零 |
| 超时 / 5xx / TLS 错误 | 未知（链路抖动居多） | 保留，失效计数不增不减 |
| 404 / 410 / DNS 不存在 | 确定失效 | 新源直接不加入；老源连续 2 周都这样才移除 |
| 带登录字段（loginUrl/loginUi/loginCheckJs）或备注写明需登录/验证码/Cloudflare 等 | 需要登录或验证 | 直接去掉，不进合集（写明“无需登录”的保留） |

### 探活的局限（重要）

CI 里**无法完整执行 Legado 的 JS / WebView 规则**（登录、验证码、加密签名、动态 Cookie 都还原不了）。所以本仓库说的“可用” = **结构完整（搜索/目录/正文规则齐全）+ 站点可达或受限**，不保证每条源在 App 里搜索、目录、正文全链路都通。个别源在 App 里失效属于正常现象，换一条同站或等下周更新即可；最终以 App 内实测为准。

## 本地运行

只需要 Python 3.10+，无第三方依赖：

```bash
python3 scripts/update_sources.py            # 抓取 + 探活，写 dist/ 和 data/state.json
python3 scripts/update_sources.py --no-probe # 只抓取清洗，不探活
python3 scripts/update_sources.py --dry-run  # 只打印报告，不写文件
python3 -m unittest discover -s tests -v     # 离线单元测试
```

## 如何加新上游

编辑 `config/upstreams.json`，在 `upstreams` 里加一条：

```json
{
  "name": "上游名字",
  "url": "https://example.com/book-sources.json",
  "priority": 50,
  "enabled": true,
  "license": "上游许可",
  "homepage": "https://example.com"
}
```

- `url` 必须是能直接返回 Legado 书源 JSON 数组的直链；
- `priority` 越小越优先：同一站点多条规则完整度相同时保留优先级高的；
- 临时停用某个上游把 `enabled` 改成 `false` 即可，不要直接删，方便恢复；
- 只添加你有权再分发的公开来源，并在下面的致谢里注明出处与许可。

## 如何加自己的源

把自己维护的书源 JSON（单源对象或数组都可以）放进 `sources/custom/`，例如本仓库自带的 `sources/custom/twkan.json`。本地源优先级最高，去重时优先保留；同样会参与结构过滤和探活。

## 公开仓 vs 私有仓

| | 公开仓 | 私有仓 |
|---|---|---|
| 网络导入 | ✅ Raw / jsDelivr 直链，App 直接粘贴导入 | ❌ App 无法带登录态拉取，只能下载文件本地导入 |
| 风险 | 书源聚合存在版权与平台服务条款风险，仓库可能被投诉下架 | 更稳妥，不对外分发 |
| 适合 | 想一键导入、分享给朋友 | 只给自己用、手动同步文件 |

建议：想要网络导入的便利就用公开仓，但心里有数——同类仓库有被 GitHub 屏蔽的先例，重要源请在本地留一份备份；介意风险就用私有仓，每周下载 `dist/book-sources.json` 本地导入，自动化部分不受影响。

## 上游致谢与许可

本仓库的书源规则来自以下公开上游，感谢原作者的整理维护：

| 上游 | 许可 |
|---|---|
| [tickmao/Novel](https://github.com/tickmao/Novel) 精选版 | MIT |
| [XIU2/Yuedu](https://yuedu.xiu2.xyz) 精品书源 | GPL-3.0 |
| [liufuyou/read](https://github.com/liufuyou/read)（YCK / Yiove 小说源） | 见上游仓库 |

各上游的书源规则版权归其原作者所有；再分发时请遵守对应许可（尤其 GPL-3.0 的传染性要求）。本仓库自身的脚本与配置如需授权，另行声明。

## 免责声明

- 本仓库**不存储、不提供任何小说正文**，仅聚合公开分享的 Legado 书源规则（站点地址与解析规则），书籍内容版权归原作者及原站点所有，请支持正版阅读。
- 书源规则来自第三方上游，本仓库不保证其合法性、准确性与持续可用性；使用产生的风险由使用者自行承担。
- 如你是权利方且认为某条书源侵犯了你的权益，请开 Issue 或通过仓库联系方式告知，核实后会立即移除相关条目。
- 本项目仅供个人学习交流，请勿用于商业用途。
