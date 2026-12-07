# Workspace Vault

Q4 客户研究项目资料室 · 0.2.0

把项目成员、带来源产物和 private/project/public 共享范围放进一个有权限边界的私有空间。模型只在你确认后参与，并且只能给出结构化审核意见；最终状态、权限和共享门禁由程序写入。

## 已实现

- 多页工作台：总览、全部产物、产物详情、活动审计、模型设置
- 业务闭环：建立项目角色 → 添加带来源产物 → 模型审核 → 公开共享门禁
- 四档权限：owner / admin / editor / viewer，服务端强制校验
- 四项模型能力：judge / explain / generate / observe（工具巡检最多 4 步）
- 模型审核决定核心状态：approved / needs_evidence / blocked
- BYOK AES-GCM 加密保存，禁止重定向，页面与导出不回显密钥
- 预览 → 确认 → 单事务写回；配置或记录版本漂移返回 409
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

## 边界

当前交付是 0.2.0 完整业务切片。模型端点、外部身份认证和真实生产并发仍需部署方接入；不得把合成证据当作真实模型效果。作者：shiyi。
