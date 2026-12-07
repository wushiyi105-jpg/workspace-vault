from __future__ import annotations

import json
import math
from . import domain, model
from .security import decrypt_secret, encrypt_secret
from .store import StoreConflict

SYSTEM_PROMPT = (
    "你是 Workspace Vault 的项目资料室审核员。你只能处理给定的项目产物，不得编造来源、成员或权限。"
    "所有需要联网的动作都必须由用户在看到预览后逐次确认。"
    "只输出一个 JSON 对象，不要 Markdown 代码围栏。"
)
SCHEMAS = {
    "judge": '{"verdict":"approved|needs_evidence|blocked","risk":"low|medium|high","rationale":"...","confidence":0.0,"findings":[{"item":"...","finding":"..."}],"missing":["..."]}',
    "explain": '{"title":"...","body":"...","citations":["..."],"uncertainties":["..."]}',
    "generate": '{"title":"...","body":"...","audience":["role"],"editable":true}',
    "observe": '{"action":"list_access|list_audit|list_runs|finish","reason":"...","summary":"finish 时填写结论"}',
}


class AIError(ValueError):
    pass


class AIConflict(RuntimeError):
    pass


def _configured(settings):
    return bool(settings.get("base_url") and settings.get("model") and settings.get("api_key_cipher"))


def config_status(store):
    settings = store.settings()
    return {
        "configured": _configured(settings),
        "base_url": settings.get("base_url", ""),
        "model": settings.get("model", ""),
        "key_saved": bool(settings.get("api_key_cipher")),
        "key_mask": "已加密保存" if settings.get("api_key_cipher") else "未配置",
        "max_output_tokens": settings.get("max_output_tokens", 800),
        "timeout_seconds": settings.get("timeout_seconds", 20),
        "budget_calls": settings.get("budget_calls", 40),
        "config_version": settings.get("config_version", 1),
    }


def save_settings(store, form):
    current = store.settings()
    base_url = str(form.get("base_url", "")).strip().rstrip("/")
    model_name = str(form.get("model", "")).strip()
    if not base_url.startswith(("http://", "https://")):
        raise AIError("Base URL 必须以 http:// 或 https:// 开头")
    if not model_name:
        raise AIError("模型名称不能为空")
    try:
        max_tokens = int(form.get("max_output_tokens", 800))
        timeout = int(form.get("timeout_seconds", 20))
        budget = int(form.get("budget_calls", 40))
    except (TypeError, ValueError) as exc:
        raise AIError("预算与超时必须是整数") from exc
    if not 128 <= max_tokens <= 4000:
        raise AIError("输出上限必须在 128–4000 tokens")
    if not 3 <= timeout <= 120:
        raise AIError("超时必须在 3–120 秒")
    if not 1 <= budget <= 200:
        raise AIError("调用预算必须在 1–200 次")
    api_key = str(form.get("api_key", "")).strip()
    cipher = current.get("api_key_cipher", "")
    if api_key:
        cipher = encrypt_secret(api_key, store.secret_path)
    if not cipher:
        raise AIError("首次配置必须填写 API Key")
    store.save_settings({
        "base_url": base_url, "model": model_name, "api_key_cipher": cipher,
        "max_output_tokens": max_tokens, "timeout_seconds": timeout, "budget_calls": budget,
    })
    store.audit(str(form.get("actor", "owner")).strip() or "owner", "model.settings", detail={"base_url": base_url, "model": model_name})
    return config_status(store)


def _context(record, records, store):
    result = record["result"]
    return {
        "artifact": domain.artifact_context(record, records),
        "brief": result.get("brief"),
        "explanation": result.get("explanation"),
        "recent_runs": [
            {"capability": r["capability"], "status": r["status"], "model": r["response_model"] or r["requested_model"]}
            for r in store.list_runs(record["id"])[:8]
        ],
    }


def _messages(capability, record, records, store, history=None):
    context = _context(record, records, store)
    if capability == "observe":
        prompt = {
            "capability": "observe",
            "context": context,
            "tools": domain.TOOL_SPECS,
            "history": history or [],
            "rules": ["只能选择已登记工具", "每步只选一个动作，最多 4 步", "信息足够就 finish"],
        }
    else:
        prompt = {"capability": capability, "context": context}
    return [
        {"role": "system", "content": SYSTEM_PROMPT + "\n能力：" + capability + "\n输出 schema：" + SCHEMAS[capability]},
        {"role": "user", "content": json.dumps(prompt, ensure_ascii=False, sort_keys=True)},
    ]


def preview(store, record, capability, actor, records):
    if capability not in domain.CAPABILITIES:
        raise AIError("未知模型能力")
    settings = config_status(store)
    if not settings["configured"]:
        raise AIError("模型评分不可用：尚未配置 BYOK，未发起本地规则或伪造模型调用")
    role = record["result"].get("roles", {}).get(actor, "")
    needed = "share" if capability == "judge" else "read"
    if not domain.can(record["result"].get("roles", {}), actor, needed):
        raise AIError("当前角色没有执行该模型能力的权限")
    used = len([r for r in store.list_runs(record["id"]) if r["status"] == "success"])
    if used >= settings["budget_calls"]:
        raise AIError("该产物已达到模型调用预算")
    messages = _messages(capability, record, records, store)
    token = store.create_pending(record["id"], capability, actor, record["version"], settings["config_version"])
    return {
        "token": token, "capability": capability, "actor": actor, "label": domain.CAPABILITY_LABELS[capability],
        "model": settings["model"], "endpoint": settings["base_url"], "message_count": len(messages),
        "max_output_tokens": settings["max_output_tokens"], "record_version": record["version"],
        "config_version": settings["config_version"], "role": role,
        "summary": f"将向 {settings['base_url']} / {settings['model']} 发起一次已确认请求；确认前不会联网。",
    }


def confirm(store, token, actor, records):
    pending = store.get_pending(token)
    if not pending:
        raise AIConflict("确认令牌不存在")
    if pending["status"] != "preview":
        raise AIConflict("确认令牌已使用或已失效")
    if pending["actor"] != actor:
        raise AIConflict("确认人与预览发起人不一致")
    settings = store.settings()
    if int(settings.get("config_version", 0)) != int(pending["config_version"]):
        store.cancel_pending(token)
        raise AIConflict("模型配置已变化，请重新预览")
    record = store.get(pending["artifact_id"])
    if not record:
        store.cancel_pending(token)
        raise AIConflict("产物不存在")
    if record["version"] != pending["expected_version"]:
        store.cancel_pending(token)
        raise AIConflict("产物版本已变化，确认已取消")
    if not _configured(settings):
        store.fail_pending(token, {"error": "模型未配置"})
        raise AIError("模型评分不可用：尚未配置 BYOK")
    try:
        api_key = decrypt_secret(settings["api_key_cipher"], store.secret_path)
        parsed, usage, calls = _execute(pending["capability"], record, records, store, api_key, settings)
        if pending["capability"] == "judge":
            updated = domain.apply_judge(record["result"], parsed, settings["model"])
        elif pending["capability"] == "explain":
            updated = domain.apply_explain(record["result"], parsed, settings["model"])
        elif pending["capability"] == "generate":
            updated = domain.apply_generate(record["result"], parsed, settings["model"])
        else:
            updated = domain.apply_observe(record["result"], parsed, settings["model"])
        run = {
            "requested_model": settings["model"], "response_model": usage["response_model"],
            "input_tokens": usage["input_tokens"], "output_tokens": usage["output_tokens"],
            "latency_ms": usage["latency_ms"],
            "detail": {"capability": pending["capability"], "calls": calls, "parsed": parsed, "config_version": pending["config_version"]},
        }
        final = store.finish_pending(token, updated, run)
        store.audit(actor, "model." + pending["capability"], record["id"], {"model": settings["model"], "calls": calls})
        return final
    except (AIError, StoreConflict) as exc:
        store.fail_pending(token, {"error": str(exc)})
        if isinstance(exc, StoreConflict):
            raise AIConflict(str(exc)) from exc
        raise


def _request(messages, settings, api_key):
    return model.complete(
        base_url=settings["base_url"], api_key=api_key, model=settings["model"], messages=messages,
        max_tokens=int(settings["max_output_tokens"]), timeout=float(settings["timeout_seconds"]),
    )


def _execute(capability, record, records, store, api_key, settings):
    if capability != "observe":
        messages = _messages(capability, record, records, store)
        try:
            result = _request(messages, settings, api_key)
        except model.ModelError as exc:
            raise AIError(str(exc)) from exc
        parsed = parse_output(capability, result.content)
        return parsed, {"input_tokens": result.input_tokens, "output_tokens": result.output_tokens, "latency_ms": result.latency_ms, "response_model": result.response_model or ""}, 1
    history = []
    total_in = total_out = total_ms = 0
    response_model = ""
    for _ in range(4):
        messages = _messages("observe", record, records, store, history)
        try:
            result = _request(messages, settings, api_key)
        except model.ModelError as exc:
            raise AIError(str(exc)) from exc
        total_in += result.input_tokens
        total_out += result.output_tokens
        total_ms += result.latency_ms
        response_model = result.response_model or response_model
        action = parse_observe_action(result.content)
        if action["action"] == "finish":
            steps = [item for item in history if item.get("tool")]
            if not steps:
                raise AIError("模型在未执行任何工具时结束巡检")
            return {"summary": action["summary"], "steps": steps}, {"input_tokens": total_in, "output_tokens": total_out, "latency_ms": total_ms, "response_model": response_model}, len(history) + 1
        output = _tool(store, record, action["action"])
        history.append({"tool": action["action"], "reason": action["reason"], "output": output})
    raise AIError("模型巡检超过 4 步仍未结束")


def _tool(store, record, name):
    if name == "list_access":
        return {"visibility": record["result"].get("visibility"), "access": record["result"].get("access", [])}
    if name == "list_audit":
        return store.list_audit(20)
    if name == "list_runs":
        return [{"capability": r["capability"], "status": r["status"]} for r in store.list_runs(record["id"])]
    raise AIError("未知工具")


def _json_block(text):
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        raise AIError("模型响应中没有 JSON 对象")
    try:
        value = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError as exc:
        raise AIError("模型响应 JSON 无法解析") from exc
    if not isinstance(value, dict):
        raise AIError("模型响应必须是 JSON 对象")
    return value


def _finite(value, low, high, message):
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise AIError(message) from exc
    if not math.isfinite(number) or not low <= number <= high:
        raise AIError(message)
    return number


def parse_observe_action(text):
    value = _json_block(text)
    action = str(value.get("action", ""))
    if action not in ("list_access", "list_audit", "list_runs", "finish"):
        raise AIError("observe.action 不在允许工具内")
    summary = str(value.get("summary", ""))[:1000]
    if action == "finish" and not summary:
        raise AIError("observe.finish 必须给出结论")
    return {"action": action, "reason": str(value.get("reason", ""))[:400], "summary": summary}


def parse_output(capability, text):
    value = _json_block(text)
    if capability == "judge":
        verdict = str(value.get("verdict", ""))
        risk = str(value.get("risk", ""))
        if verdict not in ("approved", "needs_evidence", "blocked"):
            raise AIError("judge.verdict 不在允许值内")
        if risk not in ("low", "medium", "high"):
            raise AIError("judge.risk 不在允许值内")
        rationale = str(value.get("rationale", "")).strip()
        if not rationale:
            raise AIError("judge.rationale 不能为空")
        findings = value.get("findings")
        if not isinstance(findings, list) or not findings:
            raise AIError("judge.findings 必须是非空数组")
        clean = []
        for item in findings[:20]:
            if not isinstance(item, dict):
                raise AIError("judge.findings 项必须是对象")
            clean.append({"item": str(item.get("item", ""))[:120], "finding": str(item.get("finding", ""))[:500]})
        return {
            "verdict": verdict, "risk": risk, "rationale": rationale[:1200],
            "confidence": _finite(value.get("confidence"), 0, 1, "judge.confidence 必须是 0–1 的有限数字"),
            "findings": clean, "missing": [str(x)[:200] for x in (value.get("missing") or [])][:20],
        }
    if capability == "explain":
        title = str(value.get("title", "")).strip()
        body = str(value.get("body", "")).strip()
        if not title or not body:
            raise AIError("explain.title/body 不能为空")
        return {"title": title[:200], "body": body[:4000], "citations": [str(x)[:80] for x in (value.get("citations") or [])][:20], "uncertainties": [str(x)[:500] for x in (value.get("uncertainties") or [])][:10]}
    if capability == "generate":
        title = str(value.get("title", "")).strip()
        body = str(value.get("body", "")).strip()
        audience = value.get("audience")
        if not title or not body:
            raise AIError("generate.title/body 不能为空")
        if not isinstance(audience, list) or not audience:
            raise AIError("generate.audience 必须是非空数组")
        return {"title": title[:200], "body": body[:8000], "audience": [str(x)[:40] for x in audience][:10]}
    raise AIError("未知模型能力")
