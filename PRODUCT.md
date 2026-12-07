# Workspace Vault 产品说明

Q4 客户研究项目资料室 · 0.2.0

## 核心对象

- 项目与成员：owner / admin / editor / viewer
- 产物：名称、类型、来源、共享范围、版本
- 审核：模型给出 approved / needs_evidence / blocked，程序写入状态
- 共享：private / project / public；public 需要 owner 且审核通过
- 运行：judge / explain / generate / observe，全部经预览确认后才联网

## 权限矩阵

| 角色 | 读取 | 添加 | 调整共享 | 公开 | 导出 |
| --- | --- | --- | --- | --- | --- |
| owner | ✓ | ✓ | ✓ | ✓ | ✓ |
| admin | ✓ | ✓ | ✓ | — | ✓ |
| editor | ✓ | ✓ | — | — | — |
| viewer | ✓ | — | — | — | — |

editor 只能创建 private 产物；公开共享必须经过模型审核。

## 模型与安全

- BYOK 密钥用 AES-GCM 加密，密文与 SQLite 分离，密钥文件 0600。
- 端点禁止跟随重定向，避免 Authorization 泄露。
- 每次模型能力先创建预览令牌，绑定产物版本和配置版本；任一变化返回 409。
- 确认与记录、运行写入在同一 SQLite 事务内；失败时 pending 标记 failed，记录不变。
- 未配置模型时明确失败，不创建“本地规则”结果。
- 导出不包含密钥材料。

## 验收证据

CI 五项：lint、Python 3.10 测试、Python 3.12 测试、wheel、Playwright UI 证据。合成 HTTP 证据覆盖四项能力、两个不同审核结论、公开门禁、配置/记录漂移、未配置拒绝与移动端布局。

作者：shiyi
