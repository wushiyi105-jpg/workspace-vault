TITLE = "Workspace Vault"
TAGLINE = "把项目资料、产物和共享范围放在一个有权限边界的私有空间里。"
KIND = "vault_project"
FIELDS = [
    {"name": "project", "label": "项目", "type": "text", "required": True, "placeholder": "Q4 客户研究"},
    {"name": "owner", "label": "所有者", "type": "text", "required": True, "placeholder": "shiyi"},
    {"name": "members", "label": "成员（每行：姓名:角色）", "type": "textarea", "required": True, "placeholder": "alice:admin\nbob:viewer"},
    {"name": "actor", "label": "当前操作人", "type": "text", "required": True, "placeholder": "alice"},
    {"name": "artifact", "label": "产物名称", "type": "text", "required": True, "placeholder": "访谈摘要.md"},
    {"name": "source", "label": "来源", "type": "text", "required": True, "placeholder": "2026-12-05 访谈录音"},
    {"name": "visibility", "label": "共享范围", "type": "select", "required": True, "options": ["private", "project", "public"]},
]
ACTIONS = [{"value": "share", "label": "调整共享范围"}]


def _members(raw, owner):
    roles = {owner: "owner"}
    for line in str(raw).splitlines():
        if not line.strip():
            continue
        name, _, role = line.partition(":")
        if not name.strip() or role.strip() not in ("admin", "editor", "viewer"):
            raise ValueError("成员格式必须是 姓名:admin/editor/viewer")
        roles[name.strip()] = role.strip()
    return roles


def create(p, existing=None):
    owner = str(p.get("owner", "")).strip()
    roles = _members(p.get("members", ""), owner)
    actor = str(p.get("actor", "")).strip()
    if actor not in roles:
        raise ValueError("操作人不在项目成员中")
    if roles[actor] not in ("owner", "admin"):
        raise ValueError("只有 owner/admin 可以添加产物")
    visibility = p.get("visibility", "private")
    access = [name for name, role in roles.items() if visibility == "public" or role in ("owner", "admin") or visibility == "project"]
    return {
        "project": p.get("project", ""),
        "owner": owner,
        "roles": roles,
        "actor": actor,
        "artifact": p.get("artifact", ""),
        "source": p.get("source", ""),
        "visibility": visibility,
        "access": sorted(access),
        "status": "stored",
        "summary": f"{p.get('project', '')}: {p.get('artifact', '')} / {visibility}",
    }


def act(record, action, form):
    if action != "share":
        raise ValueError("未知操作")
    visibility = str(form.get("note", "")).strip() or record["result"]["visibility"]
    if visibility not in ("private", "project", "public"):
        raise ValueError("共享范围只能是 private/project/public")
    result = dict(record["result"])
    result["visibility"] = visibility
    result["access"] = sorted([
        name for name, role in result["roles"].items()
        if visibility == "public" or role in ("owner", "admin") or visibility == "project"
    ])
    result["status"] = "shared"
    result["summary"] = f"{result['project']}: {result['artifact']} / {visibility}"
    return result


def demo():
    created = create({"project": "Q4 客户研究", "owner": "shiyi", "members": "alice:admin\nbob:viewer", "actor": "alice", "artifact": "访谈摘要.md", "source": "访谈录音", "visibility": "project"})
    return {"created": created, "action": act({"result": created}, "share", {"note": "private"})}
