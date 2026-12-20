# stickman-video-director 快照与静态素材免缓存复审（`10287822ba47` → `ce5dc9791ab2`）

- 复核日期：2026-12-19
- 审核人：`mashagua`
- 上游仓库：`https://github.com/kaomei/stickman-video-director.git`
- 安装子路径：`skills/directing-stickman-videos`（保持 `availability: listing-only` 按需获取，不预拉取静态素材缓存）
- 旧 pin：`10287822ba47579321068da1b93801face9160dd`
- 目标 pin：`ce5dc9791ab2d139cf0c1084d76a65dd8c6ddd4a`

## 1. 静态素材与代码分流核验

- 根 `LICENSE`（MIT）在两个快照上逐字节一致，完整保留版权与许可声明。
- 所选路径共 2,576 个文件，全部为 `100644` 普通非可执行文件（无 `100755` 可执行媒体、无符号链接、无子模块）；其中非媒体代码、文档与配置共约 10.71 MiB（`assets/b-audio-library/catalog.json` 为 1.71 MiB 纯 JSON 音频索引，登记于 `budgetExemptPaths`），其余静态音视频/图像/字体素材均通过不可变 Git 目录树核验模式与对象哈希。

## 2. 依赖与环境元数据文件复审

- `skills/directing-stickman-videos/assets/b10/*/source/requirements.txt`：仅声明本地动画渲染所需的 `Pillow`、`numpy`、`scipy` 标准科学计算/图像处理依赖。
- `skills/directing-stickman-videos/assets/b10/performance-seed-v3/source/environment.json`：因文件名包含 `env` 命中保守复审提示；逐行核对为纯渲染环境版本记录（Python 3.9.6、`numpy`/`Pillow`/`scipy`、FFmpeg 8.1，显式标注 `"network_or_generation_calls": false`），不含任何凭据读取或网络请求。

## 3. 审核边界

本复审为只读源码、依赖与 Git 目录树完整性核验，未执行上游渲染脚本，条目继续维持 `listing-only` 按需下载模式。
