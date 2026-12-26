# Stickman Video Director 的 B6 Studio 62 静态复核

2026-12-26，`codex:static-review` 对[两次提交之间的变更](https://github.com/kaomei/stickman-video-director/compare/d0a258a6d01139b2671c23f39d218ad15f287da2...fe587eb7ffb79d36af65e1d264fb1878eefe3f0a)做了静态核验。市场继续仅收录该条目，不安装、预取或执行上游程序。没有人工签署、运行验收或安全认证。

## 变更与核验范围

在 `skills/directing-stickman-videos` 内新增 196 个路径，修改 19 个路径。B6 新项目默认使用 Studio 62，旧项目保留原工作流。新快照含 2,820 个文件。其中 1,715 个静态素材按 Git 对象标识和非可执行模式核对，其他 1,105 个文件共 15,270,550 字节。原有的音频索引大小例外保留。根 MIT LICENSE 未变。新增字体附带 `src/OFL-ArchivoBlack.txt`。分发或使用素材前仍须核实权利。

从两个完整提交的 Git 树批量取回需读的非媒体对象后，使用 `audit_snapshots` 重放审核。另从空目录运行 `audit_update`，除审核时间外，回执逐项一致。以下路径相对 `assets/b6/studio/`。对照[上游清单](https://github.com/kaomei/stickman-video-director/blob/fe587eb7ffb79d36af65e1d264fb1878eefe3f0a/skills/directing-stickman-videos/assets/b6/studio/engine.json)逐项核对了 56 个非媒体文件的 SHA-256。另读了 `art/notice.svg`，它是图形素材，摘要与清单一致。嵌套许可检查按既有图像规则识别该文件。声明的许可证、NOTICE 和依赖清单仍单独核对。

| 文件 | Git 模式 | 字节数 | SHA-256 |
| --- | --- | ---: | --- |
| `bin/linux-x64.so` | 100755 | 1,070,504 | `8bfc425f6e14ded1d2546b5edc33a594e1c61b77b5a159b641d3942f07b1a430` |
| `bin/macos-arm64.dylib` | 100755 | 991,504 | `ee619ab0e6e43c5050317b8fa8266f361a3008ddcfd8bab3948e3e22b96c0141` |
| `bin/stage.lib` | 100644 | 6,134 | `909c9348e3ac885f120d133ca249014bb00c92a5d0e52619a23375b47ccae5d0` |
| `bin/windows-x64.dll` | 100755 | 1,084,416 | `4d94865a9efd86c3b70c7074a0ed336e51063201b14b101573efcabea7ae97ce` |

Linux 和 Windows 动态库超过单文件默认上限 1 MiB。所有四个文件都计入总预算，不加入按路径豁免列表。仅收录模式下，`acceptedBehavioralSecurityReview.nativeLibraries` 要求同时记录两个提交中的完整库清单，包括小文件与导入库。换提交、缺记录、修改文件模式、字节数或摘要均需重新审核。

## 运行风险与操作边界

- `build.py` 展示了从 `src/stage.cpp` 编译 C++17 共享库的流程。`src/b6.h` 定义镜头和场景接口。静态检查了文件格式和动态库依赖。macOS 库使用链接器生成的临时签名。清单和库来自同一上游，摘要只能确认字节一致，未证明发布者身份或二进制能由附带的源码重现。
- `scripts/b6-studio.mjs` 启动 Python 子进程并继承环境。它在普通工程流程中检查引擎清单，但 `doctor` 先进入 `studio.py`，经 `director.py` 调用 `ctypes.CDLL`。因此连环境检查也须先独立确认二进制来源、执行许可、解释器和 FFmpeg 路径。使用不含凭据的隔离环境。无法建立信任时停止，不运行检查或生成命令。
- 需要 Python 3.12、WebGPU 设备、支持 libx264 和 AAC 的 FFmpeg、FFprobe，以及 `requirements.txt` 中固定的 wgpu、numpy、resvg-py、Pillow。未安装或运行这些依赖。应遵守各自条款，缺少依赖时保留原工程并停止对应步骤。
- 诊断命中的 `tests/b6_studio_author_test.py` 使用本地场景与临时目录测试双画幅、轨迹、模式和防覆盖。静态检查未发现该测试读取凭据或发起远程请求。制作工具通过本地 Node.js 和 FFmpeg 子进程处理工程。模拟预览不能授权正式渲染或发布。外部配音、模型服务的连接、授权、计费和上传同意仍需另行确认。
