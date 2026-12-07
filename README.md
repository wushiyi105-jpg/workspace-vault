# Workspace Vault

Q4 客户研究项目资料室 · 0.2.1

把项目成员、带来源产物和 private/project/public 共享范围放进一个有权限边界的私有空间。模型只在你确认后参与，并且只能给出结构化审核意见；最终状态、权限和共享门禁由程序写入。

## 已实现

- 多页工作台：总览、全部产物、产物详情、活动审计、模型设置
- 业务闭环：建立项目角色 → 添加带来源产物 → 模型审核 → 公开共享门禁
- 四档权限：owner / admin / editor / viewer，服务端按策略校验（单人本地模拟）
- 四项模型能力：judge / explain / generate / observe（工具巡检最多 4 步）
- 模型审核决定核心状态：approved / needs_evidence / blocked；改判非 approved 会自动撤回已有 public
- 公开门禁双层：新建时选 public 只登记“待公开申请”，落库为 private；approved 后仍需 owner 勾选显式确认才转 public
- 历史未审核 public 记录在启动时自动隔离回 private（`quarantined`），原记录与审计保留
- BYOK AES-GCM 加密保存，禁止重定向，页面与导出不回显密钥
- 预览 → 确认 → 单事务写回；配置或记录版本漂移返回 409；失败时 pending 标记 failed，记录不变
- 未配置 BYOK 明确“不可用”，不使用本地规则冒充模型结果
- SQLite 持久化、审计、模型运行记录与 `allow_nan=False` 导出

## 本地运行

```bash
python -m pip install -e ".[dev]"
python -m app.cli demo
python -m app.cli serve --port 8080
```

打开 `http://127.0.0.1:8080`。模型设置页填写 OpenAI-compatible Base URL、模型名和 API Key；密钥只在服务端加密保存。

## 测试

```bash
python -m pytest -q
```

CI 在 Python 3.10 / 3.12 各跑一次单元与合成 HTTP 测试，并生成 JUnit、wheel 和 Playwright UI 证据。模型证据只访问本地合成端点，不使用真实 Key。

## 身份与权限边界

这是**单人本地工作台**，不是多用户服务：

- 操作人由表单字段 `actor` 填写，服务端**没有身份认证**，任何人都能填任意成员名。
- 角色矩阵、访问名单、`/api/records` 与 `/api/export` 的可见范围都是**权限策略模拟**，用于演示业务规则，不构成真实隐私隔离或多用户授权。
- 服务默认绑定 `127.0.0.1`；导出与 `/health` 都显式标注 `mode=single_user_local`、`identity=none`、`roles_are_simulated=true`。
- 如果需要真实多人隔离，必须自行接入认证并对读取、导出、写入统一授权；当前切片的公开门禁（模型审核 + owner 确认）不替代身份认证。

## 边界

当前交付是 0.2.1 整改切片。模型端点、外部身份认证和真实生产并发仍需部署方接入；不得把合成证据当作真实模型效果。作者：shiyi。
