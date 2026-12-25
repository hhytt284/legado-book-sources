# 书源更新报告

- 更新时间（UTC）：2026-12-25T01:24:12Z
- 合集总数：**609** 条（上周 712 条）
- 本周新增：0 条；移除：103 条
- 探活站点分类：{'ok': 329, 'restricted': 48, 'unknown': 227, 'dead': 38}
- 因需要登录/验证去掉：209 条

## 上游

- tickmao/Novel 精选版：抓到 387 条，结构合格 338 条
- XIU2/Yuedu 精品书源：抓到 22 条，结构合格 11 条
- liufuyou/read YCK 小说源：抓到 267 条，结构合格 187 条
- liufuyou/read Yiove 小说源：抓到 714 条，结构合格 635 条
- custom/twkan.json：抓到 1 条，结构合格 0 条

## 本周移除（确定失效）

- 阅友小说（http://m.suixkan.com/） — 新源探活失效(http_404)
- 菠萝包轻小说（https://minipapi.sfacg.com#） — 新源探活失效(http_404)
- 阅友小说（优+）（https://sma.yueyouxs.com） — 新源探活失效(http_404)
- 菠萝包轻小说（https://api.sfacg.com） — 新源探活失效(http_404)
- 菠萝包轻小说（https://api.sfacg.com已校验） — 新源探活失效(dns_not_found)
- 腾讯浏览器（https://so.html.qq.com/） — 新源探活失效(dns_not_found)
- 思路客（http://www.siluke.cc#🎃） — 新源探活失效(dns_not_found)
- 无影小说网（https://www.seying.cc/） — 新源探活失效(http_404)
- 腾讯浏览器（https://novel.html.qq.com） — 新源探活失效(dns_not_found)
- 免费追书（https://cxb-pro.cread.com） — 新源探活失效(http_404)
- 艾途小说（https://m.aitbooks.com） — 新源探活失效(http_404)
- 七猫小说（优++）（https://api-bc.wtzw.com#yc1101b） — 新源探活失效(http_404)
- 我的书城（优++）（https://wodushu.com） — 新源探活失效(dns_not_found)
- 猫眼看书（优++）（http://download.yichnmedia.com） — 新源探活失效(dns_not_found)
- 全本小说（优++）（http://119.45.176.116:5006） — 新源探活失效(http_404)
- 趣悦小说（优++）（https://vreader.vivo.com.cn） — 新源探活失效(http_404)
- 幻想小说（优++）（https://m.huanxiangxs.com） — 新源探活失效(dns_not_found)
- 旭日小说（优+）（https://m.xuribook.com） — 新源探活失效(http_404)
- 安读书网（优+）（https://www.88haoshu.com） — 新源探活失效(dns_not_found)
- 言情港吧（优）（https://www.yanqinggang.com#） — 新源探活失效(dns_not_found)
- 红牛小说（优）（https://www.songdalaw.com） — 新源探活失效(dns_not_found)
- 七点小说（https://7xdian.com） — 新源探活失效(dns_not_found)
- 安之原创（http://www.azycjd.com-8） — 新源探活失效(dns_not_found)
- 布咕阅读（http://www.bgwxc.com#） — 新源探活失效(dns_not_found)
- 刺猬猫吧（https://wap.ciweimao.com1） — 新源探活失效(dns_not_found)
- 随心看吧（https://m.suixkan.com#） — 新源探活失效(http_404)
- 安之原创（http://www.azycjd.com-3） — 新源探活失效(dns_not_found)
- 安之原创（http://www.azycjd.com-6） — 新源探活失效(dns_not_found)
- 安之原创（http://www.azycjd.com-a） — 新源探活失效(dns_not_found)
- 阅友小说（http://m.yueyouxs.com#） — 新源探活失效(http_404)
- 安之原创（http://www.azycjd.com-7） — 新源探活失效(dns_not_found)
- 星空小说（https://api-bc.zonghengxiaoshuo.com） — 新源探活失效(http_404)
- 尾小说网（https://www.2kxs.info） — 新源探活失效(dns_not_found)
- 梦幻小说（http://www.pan5.net*） — 新源探活失效(dns_not_found)
- 西瓜小说（https://xgmf.zuanqianyi.com） — 新源探活失效(http_404)
- 百度小说（https://novelapi.baidu.com） — 新源探活失效(http_404)
- 笔趣阁（http://www.xbiquge.laa） — 新源探活失效(dns_not_found)
- 安之原创（http://www.azycjd.com-2） — 新源探活失效(dns_not_found)

> 判定说明：404/410/DNS 不存在连续多周才移除；403/429 受限与超时保留，
> 避免海外 CI 误杀国内站点。CI 无法完整执行 Legado 的 JS/WebView 规则，
> “可用”指结构完整 + 站点可达或受限，最终以 App 内实测为准。
