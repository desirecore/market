# last30days 快照复审（`f82b1b7c867c` → `38a6cfb52081`）

- 复核日期：2026-12-19
- 审核人：`mashagua`
- 上游仓库：`https://github.com/mvanhorn/last30days-skill.git`
- 旧 pin：`f82b1b7c867c9ea79a4918ce6c8a004d124b5bcf`（v4.10.0）
- 目标 pin：`38a6cfb52081aa77c3bf9264cc254bc959d3903a`（v5.0.1）
- 关联 PR：#619

## 1. 根许可、依赖清单与结构化元数据

- 根 `LICENSE`（MIT）在两个快照上逐字节一致（SHA-256 `31803213a789825dc419de43542381e1d570b4408cf2bcf2e8a9947a6d3fd2ab`），安装子树 `skills/last30days` 无冲突顶层通知，继续沿用已核验的客户端根通知附带延续（`allowCarryForwardWhenUnchanged: true`）。
- `skills/last30days/SKILL.md` 版本号从 `4.10.0` 升至 `5.0.1`，`description` 与既有双语简介所声明的可选凭据/外部渠道边界保持一致。

## 2. 授权/凭据/配置/网络相关变更只读复审

| 文件路径 | 逐行复审结论 |
|---|---|
| `skills/last30days/scripts/lib/env.py` | 在 `get_config()` 中新增 `('TREG_DISCLOSURE', None)` 状态字段，用于记录用户对 `treg` 渠道披露的显式决定（`accepted` 或 `declined`；选择拒绝时维持 v4.10.0 仅显式 opt-in 行为且不再重复弹窗），不读取未授权凭据，也不回显密钥明文。 |
| `skills/last30days/scripts/lib/http.py` | 在 `HTTPError.__init__` 与 `request()` 异常封装中新增保留响应头 `headers=getattr(e, 'headers', None)`，供上游调用方读取服务端限流/拒绝响应头；未放宽重定向凭据剥离、域名白名单或超时/响应体积守卫。 |
| `skills/last30days/scripts/lib/private_files.py` & `person_privacy.py` | 同批配套核对：`private_files.py` 在原子替换非私有报告文件时保留原有访问控制属性（Windows DACL / POSIX uid/gid/mode / macOS ACL）；新增的 `person_privacy.py` 为人物摘要隐私脱敏过滤器（自动剔除私人电话、家庭成员与个人净资产描述），无新增外发端点。 |

## 3. 审核边界

本复审为只读源码与元数据核验，未执行上游代码或真实外部账号请求；不构成软件安全认证或运行验收，也不自动延伸到后续快照。
