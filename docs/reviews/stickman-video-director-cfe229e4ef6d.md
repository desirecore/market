# Stickman Video Director 字幕与 Gemini 配音静态复核

2026-12-26，对[两次提交之间的变更](https://github.com/kaomei/stickman-video-director/compare/fe587eb7ffb79d36af65e1d264fb1878eefe3f0a...cfe229e4ef6dd36febd540c9af40808a14124ed4)做了只读静态核验。市场继续仅收录该条目，不安装、预取或执行上游程序。本次没有执行上游脚本或测试，没有运行验收，也没有软件安全认证。

## 变更与核验范围

完整 Git 对象比较显示仓库共 10 个路径变化。安装范围 `skills/directing-stickman-videos` 内修改 6 个路径、新增 2 个测试路径，与提案记录的 8 个路径一致：

- `references/autopilot-runtime.md`
- `scripts/align_captions.py`
- `scripts/autopilot.mjs`
- `scripts/b6_production.py`
- `scripts/b8_workflow.py`
- `scripts/gemini-media.mjs`
- `tests/caption-tools.test.mjs`（新增）
- `tests/gemini-speech.test.mjs`（新增）

安装范围外仅 `docs/CHANGELOG.md` 与 `docs/CHANGELOG.zh-CN.md` 增加 2026-12-24 Gemini 旁白说明。根 `LICENSE` 在两个快照上均为 MIT，SHA-256 仍为 `39db520f9483ddb84418c21d59547f39da00083bf2dae1039166299d64f715c3`。`SKILL.md`、`package.json`、全部 `requirements*.txt`（含 `assets/b6/studio/requirements.txt`，Git blob `9d5a5aa51eb9b11fdab71a794fe9e019249d50b9`）和 `assets/b6/studio/engine.json` 未变。所选路径文件数由 2,820 增至 2,822。原有音频索引大小例外保留。

8 个安装范围路径在新快照上均为 `100644` 普通文件，无模式变化。

## 原生库

以下路径相对 `assets/b6/studio/`。两个提交的 Git 模式、字节数和 SHA-256 逐项相同，blob 对象标识也相同。Linux 和 Windows 动态库仍超过单文件默认上限 1 MiB。四个文件都计入总预算，不加入按路径豁免列表。仅收录模式下，`acceptedBehavioralSecurityReview.nativeLibraries` 同时记录两个提交中的完整库清单。

| 文件 | Git 模式 | 字节数 | SHA-256 |
| --- | --- | ---: | --- |
| `bin/linux-x64.so` | 100755 | 1,070,504 | `8bfc425f6e14ded1d2546b5edc33a594e1c61b77b5a159b641d3942f07b1a430` |
| `bin/macos-arm64.dylib` | 100755 | 991,504 | `ee619ab0e6e43c5050317b8fa8266f361a3008ddcfd8bab3948e3e22b96c0141` |
| `bin/stage.lib` | 100644 | 6,134 | `909c9348e3ac885f120d133ca249014bb00c92a5d0e52619a23375b47ccae5d0` |
| `bin/windows-x64.dll` | 100755 | 1,084,416 | `4d94865a9efd86c3b70c7074a0ed336e51063201b14b101573efcabea7ae97ce` |

摘要只确认两个固定快照上的字节一致，未证明发布者身份，也未证明二进制能由附带源码重现。B6 的 `doctor` 仍会经 `b6-studio.mjs` 进入原生库加载路径；该路径本次未改。使用前仍须独立核验二进制来源和权限，并在不含凭据的隔离环境中操作。

## 安装范围差异

- `align_captions.py` 把字幕 JSON 改为 UTF-8 写出。新增 `--doctor`：尝试导入可选的 `whisper`，并列出 `XDG_CACHE_HOME` 或用户缓存下 `whisper/*.pt` 的文件名。该探测不加载权重、不下载模型。实际对齐仍要求模型已缓存，或显式传入 `--allow-model-download`。
- 通用 `autopilot.mjs doctor` 用所选 Python（`--python`、`B6_PYTHON` 或 `python3`）启动上述探测，超时 15 秒，继承当前环境。探测失败只把 `caption_aligner` 记为不可用，不改变退出码。说明文字写明该命令不访问网络、不显示密钥值。B6 默认 `doctor` 仍提前进入 Studio 流程，不走这条通用探测。
- `b6_production.py` 与 `b8_workflow.py` 把既有 JSON、字幕和 HTML 读写改为显式 UTF-8。未见新的网络、凭据或子进程入口。
- `gemini-media.mjs` 仍要求 `--allow-network`，从环境读取 `GEMINI_API_KEY`，并向 `generativelanguage.googleapis.com` 发送一次请求。新增在发请求前检查配音输出扩展名为 `.wav`；完整 WAV 响应按原字节保存，原始 PCM/L16 仍补 WAV 头。密钥不写入回执。缺少授权、连接或密钥时仍应停止。
- 新增测试在静态阅读中使用本地临时目录。`caption-tools.test.mjs` 用桩模块代替 Whisper。`gemini-speech.test.mjs` 替换 `fetch`，并使用占位环境变量。本次未运行这些测试，不能据此认定运行结果。

## 审核边界

本复审只阅读固定 Git 对象、文件模式、字节数和摘要。未执行上游代码，未安装依赖，未调用外部模型或配音服务。结论不是安全认证，也不是运行批准。条目保持 `listing-only`。外部服务的条款、授权、计费和上传同意仍需另行确认。
