TITLE = "Workspace Vault"
TAGLINE = "把项目资料、产物和共享范围放在一个有权限边界的私有空间里。"
KIND = "vault_project"
VERSION = "0.2.0"
FIELDS = [
    {"name": "project", "label": "项目", "type": "text", "required": True, "placeholder": "Q4 客户研究"},
    {"name": "owner", "label": "所有者", "type": "text", "required": True, "placeholder": "shiyi"},
    {"name": "members", "label": "成员（每行：姓名:角色）", "type": "textarea", "required": True, "placeholder": "alice:admin\nbob:viewer"},
    {"name": "actor", "label": "当前操作人", "type": "text", "required": True, "placeholder": "alice"},
    {"name": "artifact", "label": "产物名称", "type": "text", "required": True, "placeholder": "访谈摘要.md"},
    {"name": "artifact_type", "label": "产物类型", "type": "select", "required": True, "options": ["访谈摘要", "研究笔记", "数据表", "演示稿"]},
    {"name": "source", "label": "来源", "type": "text", "required": True, "placeholder": "2026-12-05 访谈录音"},
    {"name": "visibility", "label": "共享范围", "type": "select", "required": True, "options": ["private", "project", "public"]},
]
ACTIONS = [{"value": "share", "label": "调整共享范围"}]
ROLE_CAPS = {
    "owner": ["read", "add", "share", "public", "export", "manage"],
    "admin": ["read", "add", "share", "export"],
    "editor": ["read", "add"],
    "viewer": ["read"],
}
CAPABILITIES = ["judge", "explain", "generate", "observe"]
CAPABILITY_LABELS = {"judge": "模型审核", "explain": "权限解释", "generate": "生成共享简报", "observe": "资料室巡检"}
TOOL_SPECS = [
    {"name": "list_access", "description": "查看当前共享范围与可见成员", "args": {}},
    {"name": "list_audit", "description": "查看该产物最近操作", "args": {}},
    {"name": "list_runs", "description": "查看模型运行记录", "args": {}},
    {"name": "finish", "description": "信息足够，结束巡检", "args": {"summary": "结论"}},
]


def _members(raw, owner):
    roles = {owner: "owner"}
    for line in str(raw).splitlines():
        if not line.strip():
            continue
        name, _, role = line.partition(":")
        if not name.strip() or role.strip() not in ("admin", "editor", "viewer"):
            raise ValueError("成员格式必须是 姓名:admin/editor/viewer")
        if name.strip() == owner:
            raise ValueError("所有者不能在其他成员行中重复定义")
        roles[name.strip()] = role.strip()
    return roles


def caps(role):
    return ROLE_CAPS.get(role, [])


def can(roles, actor, capability):
    return capability in caps(roles.get(actor, ""))


def access_for(roles, visibility):
    if visibility == "public":
        return sorted(list(roles) + ["external"])
    if visibility == "project":
        return sorted(roles)
    return sorted([name for name, role in roles.items() if role in ("owner", "admin")])


def create(p, existing=None):
    project = str(p.get("project", "")).strip()
    owner = str(p.get("owner", "")).strip()
    if not project or not owner:
        raise ValueError("项目和所有者不能为空")
    roles = _members(p.get("members", ""), owner)
    actor = str(p.get("actor", "")).strip()
    if actor not in roles:
        raise ValueError("操作人不在项目成员中")
    if not can(roles, actor, "add"):
        raise ValueError("只有 owner/admin/editor 可以添加产物")
    visibility = p.get("visibility", "private")
    if visibility not in ("private", "project", "public"):
        raise ValueError("共享范围只能是 private/project/public")
    if visibility != "private" and not can(roles, actor, "share"):
        raise ValueError("当前角色只能创建 private 产物")
    if visibility == "public" and not can(roles, actor, "public"):
        raise ValueError("只有 owner 可以直接创建公开产物")
    artifact = str(p.get("artifact", "")).strip()
    source = str(p.get("source", "")).strip()
    if not artifact or not source:
        raise ValueError("产物名称和来源不能为空")
    return {
        "project": project,
        "owner": owner,
        "roles": roles,
        "actor": actor,
        "artifact": artifact,
        "artifact_type": p.get("artifact_type", "访谈摘要"),
        "source": source,
        "visibility": visibility,
        "access": access_for(roles, visibility),
        "status": "draft",
        "approval": {"status": "unreviewed", "verdict": "", "risk": "", "model": "", "rationale": "", "missing": [], "confidence": 0},
        "explanation": None,
        "brief": None,
        "observation": None,
        "summary": f"{project}: {artifact} / {visibility}",
    }


def act(record, action, form):
    result = record["result"]
    roles = result.get("roles", {})
    if action not in ("share", "approve"):
        raise ValueError("未知操作")
    actor = str(form.get("actor", "")).strip() or str(result.get("actor", ""))
    if actor not in roles:
        raise ValueError("操作人不在项目成员中")
    if action == "share":
        if not can(roles, actor, "share"):
            raise ValueError("当前角色没有调整共享范围的权限")
        visibility = str(form.get("note", "")).strip() or str(form.get("visibility", "")).strip() or result["visibility"]
        if visibility not in ("private", "project", "public"):
            raise ValueError("共享范围只能是 private/project/public")
        if visibility == "public":
            if not can(roles, actor, "public"):
                raise ValueError("只有 owner 可以公开共享")
            if result.get("approval", {}).get("status") != "approved":
                raise ValueError("公开共享前必须先通过模型审核")
        updated = dict(result)
        updated["visibility"] = visibility
        updated["access"] = access_for(roles, visibility)
        updated["status"] = "shared"
        updated["summary"] = f"{updated['project']}: {updated['artifact']} / {visibility}"
        return updated
    raise ValueError("审核只能通过模型能力完成")


def apply_judge(result, parsed, model_name):
    verdict = parsed["verdict"]
    status = {"approved": "approved", "needs_evidence": "needs_evidence", "blocked": "blocked"}[verdict]
    updated = dict(result)
    updated["approval"] = {
        "status": status,
        "verdict": verdict,
        "risk": parsed["risk"],
        "model": model_name,
        "rationale": parsed["rationale"],
        "missing": parsed["missing"],
        "confidence": parsed["confidence"],
        "findings": parsed["findings"],
    }
    updated["status"] = status
    return updated


def apply_explain(result, parsed, model_name):
    updated = dict(result)
    updated["explanation"] = {"title": parsed["title"], "body": parsed["body"], "citations": parsed["citations"], "uncertainties": parsed["uncertainties"], "model": model_name}
    return updated


def apply_generate(result, parsed, model_name):
    updated = dict(result)
    updated["brief"] = {"title": parsed["title"], "body": parsed["body"], "audience": parsed["audience"], "editable": True, "model": model_name}
    return updated


def apply_observe(result, parsed, model_name):
    updated = dict(result)
    updated["observation"] = {"summary": parsed["summary"], "steps": parsed["steps"], "model": model_name}
    return updated


def artifact_context(record, records):
    result = record["result"]
    return {
        "artifact_id": record["id"],
        "project": result.get("project"),
        "artifact": result.get("artifact"),
        "artifact_type": result.get("artifact_type"),
        "source": result.get("source"),
        "visibility": result.get("visibility"),
        "access": result.get("access", []),
        "roles": result.get("roles", {}),
        "status": result.get("status"),
        "approval": result.get("approval", {}),
        "version": record.get("version", 0),
        "project_artifacts": [
            {"id": item["id"], "artifact": item["result"].get("artifact"), "visibility": item["result"].get("visibility"), "status": item["result"].get("status")}
            for item in records if item["result"].get("project") == result.get("project")
        ],
    }


def demo():
    created = create({"project": "Q4 客户研究", "owner": "shiyi", "members": "alice:admin\nbob:viewer", "actor": "alice", "artifact": "访谈摘要.md", "artifact_type": "访谈摘要", "source": "访谈录音", "visibility": "private"})
    return {"created": created, "action": act({"result": created}, "share", {"actor": "alice", "note": "project"})}
