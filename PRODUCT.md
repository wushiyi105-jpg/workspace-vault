# Workspace Vault 产品说明

Q4 客户研究项目资料室 · 0.2.1

## 核心对象

- 项目与成员：owner / admin / editor / viewer（单人本地工作台的策略模拟）
- 产物：名称、类型、来源、共享范围、版本
- 审核：模型给出 approved / needs_evidence / blocked，程序写入状态；非 approved 会自动撤回 public
- 共享：private / project / public；public 需要 approved + owner 勾选显式确认
- 运行：judge / explain / generate / observe，全部经预览确认后才联网

## 权限矩阵（策略模拟）

| 角色 | 读取 | 添加 | 调整共享 | 登记公开申请 | 确认公开 | 导出 |
| --- | --- | --- | --- | --- | --- | --- |
| owner | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| admin | ✓ | ✓ | ✓ | — | — | ✓ |
| editor | ✓ | ✓ | — | — | — | — |
| viewer | ✓ | — | — | — | — | — |

editor 只能创建 private 产物；新建时选 public 只会登记“待公开申请”，落库为 private。

## 公开门禁（WV-R1）

1. `/create` 收到 `visibility=public`：只允许 owner 登记申请，记录实际保存为 `private`，`public_request.status=pending_review`，访问名单不含 `external`。
2. 模型 judge 返回 approved：核心状态变为 approved，但 public 仍不可用。
3. `/artifact/<id>/share` 转 public：必须同时满足 owner 角色、`approval.status=approved`、表单带 `confirm_public=confirm-public`（owner 显式勾选）。
4. 若已 public 的产物被再次 judge 为 needs_evidence / blocked：自动撤回 private，写 `public_revoked`，访问名单移除 `external`。
5. 历史数据：启动时把 `visibility=public` 且未 approved 的记录隔离为 private，`status=quarantined`，并写审计 `artifact.quarantine_public`；已 approved 的历史 public 记录补 `public_confirmed`（`via=migration-approved`）后保留。

## 身份边界（WV-R2）

- 单人本地工作台，服务默认绑定 `127.0.0.1`。
- 操作人来自表单 `actor` 字段，服务端没有身份认证；角色矩阵、访问名单、`/api/records`、`/api/export` 都是策略模拟。
- `/health` 与 `/api/export` 显式输出 `security.model=single_user_local`、`identity=none`、`roles_are_simulated=true`；页面顶部有身份边界横幅，访问名单标题写明“模拟可见成员”。
- 真实多用户隔离需要部署方接入认证并对读取、导出、写入统一授权；当前公开门禁不替代身份认证。

## 模型与安全

- BYOK 密钥用 AES-GCM 加密，密文与 SQLite 分离，密钥文件 0600。
- 端点禁止跟随重定向，避免 Authorization 泄露。
- 每次模型能力先创建预览令牌，绑定产物版本和配置版本；任一变化返回 409。
- 确认与记录、运行写入在同一 SQLite 事务内；失败时 pending 标记 failed，记录不变。
- 未配置模型时明确失败，不创建“本地规则”结果。
- 导出不包含密钥材料。

## 验收证据

CI 五项：lint、Python 3.10 测试、Python 3.12 测试、wheel、Playwright UI 证据。合成 HTTP 证据覆盖四项能力、两个不同审核结论、新建 public 降级、approved 后无确认拒绝 / 有确认放行、历史 public 隔离、配置/记录漂移、模型失败恢复、未配置拒绝、身份边界标注与移动端布局。

作者：shiyi
