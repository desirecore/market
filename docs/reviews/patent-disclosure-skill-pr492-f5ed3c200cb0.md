# PR492 安装范围新增子项与网络实现复审（`patent-disclosure-skill`）

旧 pin：`37c865f769f05c2bddfc8080679d54a9adbbe068`；目标 pin：`f5ed3c200cb042d49962ca6da23abd3e1e41b73f`。
审核人：`mashagua`。复审日期：`2026-12-09`。

## 1. 合集成员变更复审（10 → 11 个子技能）
- 新增子技能 **`skills/patent-layout`**（`user-invocable: false`）：将原 `skills/patent-disclosure` 中包含的「保护型 1+N 专利布局（分解 → 突围 → 功效矩阵 → 立项 → 分件简报）」独立拆分为同级子技能，仅在用户显式点名时触发。
- `skills/patent-disclosure/SKILL.md` 简介相应收窄（移除「、保护型1+N专利布局」），已同步更新 `collection-child-overrides.json`、`entry.json` 与 `catalog-metadata.v1.json` 的中英文简介。
- 核对 `skills/patent-layout/tools/browser.py` 与 `tools/crawl/cnipa_epub_crawler.py`：与主仓已审核快照 `37c865f7` 下 `skills/patent-disclosure/tools/` 中的同名文件完全一致（无新增浏览器或网络提权能力）。

## 2. `authorization-config-network-review` 行为复审
本次仅 2 个新增文件触发网络命名复审，逐行审查如下：

| 文件 | 审查结论 |
| --- | --- |
| `skills/patent-exam-policy/tools/cnipa_http.py` | **只读公开抓取，无越权**：仅使用标准库 `urllib.request` 与 `ssl.create_default_context()`（严格 TLS 校验、无关闭证书校验）请求 `https://www.cnipa.gov.cn/` 公开政策栏目页并解析 CDATA 列表，无本地凭据/Cookie 读取、无写入或第三方回传。 |
| `skills/patent-exam-policy/tests/test_cnipa_http.py` | **纯离线单测**：读取本地 fixture `col99_snippet.html` 断言 `parse_column` 解析结果，无网络或外部副作用。 |

## 3. 根许可交付核验
- 根部 MIT `LICENSE` 在 `37c865f7` 与 `f5ed3c20` 之间逐字节未变（1,070 bytes，SHA-256 `d9329ae3b2de58aebaa015d8d1570513d48f1702318e6423896a4620845ab798`），无根 `NOTICE` 文件。
- 全部 11 个子目录（含新增 `skills/patent-layout`）顶层均无同名 `LICENSE`/`NOTICE`/`COPYING` 冲突；已沿用经核验的 DesireCore `v10.0.219` 合集子项附带机制（`clientCommit 28128a15b3abd76e1529b983ca8a921bdfe9ff30`，`clientTree e8c1321e6a098eb905f4646b2027bc7b2259ca6b`）更新全部 11 个 scope。
- 既有 `budgetExemptPaths`（`skills/patent-disclosure/tools/vendor/mermaid.min.js`）保持不变。

## 4. 审核边界
本复审为只读源码与元数据核验，未执行上游脚本或真实外部网络抓取；不构成软件安全认证或运行验收，也不自动延伸到未来快照。
