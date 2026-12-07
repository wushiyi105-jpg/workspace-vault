import html
import json

from . import domain

STYLE = """
:root{--ink:#10261f;--muted:#64746d;--line:#dce6e0;--paper:#f5f7f2;--card:#fff;--green:#0f6b4f;--green2:#dff2e9;--amber:#9a5b00;--red:#a23838}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:"PingFang SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.55}
a{color:var(--green);text-decoration:none}.topbar{position:sticky;top:0;z-index:10;background:#fff;border-bottom:1px solid var(--line)}
.topbar-inner{max-width:1180px;margin:auto;padding:14px 24px;display:flex;align-items:center;gap:30px}.brand{font-weight:800;letter-spacing:.02em;font-size:18px}.brand small{display:block;color:var(--muted);font-size:11px;font-weight:500;letter-spacing:.12em}
nav{display:flex;gap:6px;flex-wrap:wrap}nav a{padding:7px 12px;border-radius:8px;color:#4b5d55;font-size:14px}nav a.active{background:var(--green2);color:var(--green);font-weight:700}
.wrap{max-width:1180px;margin:auto;padding:30px 24px 70px}.hero{background:linear-gradient(135deg,#0f3c31,#146b50);border-radius:20px;padding:34px;color:#fff;position:relative;overflow:hidden}.hero:after{content:"";position:absolute;width:320px;height:320px;border:1px solid #ffffff22;border-radius:50%;right:-80px;top:-150px}.hero h1{margin:0 0 8px;font-size:34px;letter-spacing:-.02em}.hero p{margin:0;color:#d9eee5;max-width:700px}.eyebrow{font-size:12px;letter-spacing:.16em;text-transform:uppercase;color:#b8e2d2;margin-bottom:10px}
.grid{display:grid;gap:18px}.stats{grid-template-columns:repeat(4,1fr);margin:22px 0}.stat{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px}.stat b{display:block;font-size:30px}.stat span{color:var(--muted);font-size:13px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px;box-shadow:0 12px 30px #1d3d2e08}.two{grid-template-columns:1.4fr .8fr}.three{grid-template-columns:repeat(3,1fr)}
h2{font-size:20px;margin:0 0 14px}h3{font-size:15px;margin:18px 0 8px}.muted{color:var(--muted)}.small{font-size:12px}.mono{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}
.table{width:100%;border-collapse:collapse}.table th,.table td{text-align:left;padding:12px 10px;border-bottom:1px solid var(--line);vertical-align:top;font-size:14px}.table th{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.09em}
.badge{display:inline-block;padding:3px 9px;border-radius:999px;background:#edf3ef;color:#40564c;font-size:12px;font-weight:700;white-space:nowrap}.badge.approved,.badge.public{background:#dcf5e7;color:#0d6945}.badge.needs_evidence,.badge.project{background:#fff0cf;color:#805000}.badge.blocked{background:#fbe1e1;color:#942f2f}.badge.draft,.badge.private{background:#edf1f4;color:#51636d}.badge.done{background:#dcf5e7;color:#0d6945}.badge.quarantined{background:#fbe1e1;color:#942f2f}
.btn{display:inline-block;border:0;background:var(--green);color:#fff;padding:9px 14px;border-radius:9px;font-weight:700;cursor:pointer;font:inherit}.btn:hover{background:#0a563e}.btn.secondary{background:#e9f0eb;color:#173d2f}.btn.ghost{background:transparent;border:1px solid var(--line);color:var(--ink)}
input,textarea,select{width:100%;padding:10px 11px;border:1px solid #cbd9d1;border-radius:9px;background:#fbfdfb;font:inherit;margin-top:6px}label{display:block;font-weight:700;font-size:13px;margin:12px 0}textarea{min-height:110px;resize:vertical}
.form-row{display:grid;grid-template-columns:1fr 1fr;gap:14px}.notice{border-left:4px solid #d9a441;background:#fff9ec;padding:12px 14px;border-radius:8px;color:#6f4c0b}.danger{border-color:#d88;background:#fff4f4;color:#7d2929}
.meta{display:grid;grid-template-columns:1fr 1fr;gap:12px}.meta div{background:#f8faf7;border:1px solid var(--line);border-radius:10px;padding:12px}.meta b{display:block;font-size:12px;color:var(--muted);font-weight:600;margin-bottom:3px}
.timeline{list-style:none;padding:0;margin:0}.timeline li{padding:12px 0 12px 22px;border-left:2px solid var(--line);margin-left:8px;position:relative}.timeline li:before{content:"";position:absolute;left:-6px;top:18px;width:10px;height:10px;border-radius:50%;background:var(--green)}
.capabilities{grid-template-columns:1fr 1fr}.cap{display:flex;flex-direction:column;gap:8px;border:1px solid var(--line);border-radius:12px;padding:16px;background:#fbfdfb}.cap .top{display:flex;justify-content:space-between;gap:8px}.cap p{margin:0;color:var(--muted);font-size:13px;flex:1}.cap form{margin:8px 0 0}.cap input[name=actor]{margin:0 0 8px}.artifact-link{font-weight:700}
.access-list{display:flex;gap:7px;flex-wrap:wrap;margin:0;padding:0;list-style:none}.access-list li{background:#edf4ef;border-radius:999px;padding:4px 9px;font-size:12px}
pre{white-space:pre-wrap;word-break:break-word;background:#12251f;color:#e5f0ea;padding:14px;border-radius:10px;overflow:auto;font-size:12px;max-height:440px}
footer{text-align:center;color:#8a9891;font-size:12px;padding:30px}.empty{padding:26px;text-align:center;color:var(--muted);border:1px dashed var(--line);border-radius:10px}
.toast{background:#e8f7ef;border:1px solid #bfe3d1;color:#0f6046;padding:11px 14px;border-radius:9px;margin-bottom:16px}
@media(max-width:820px){.topbar-inner{padding:12px 16px;display:block}.brand{margin-bottom:9px}.wrap{padding:18px 14px 60px}.hero{padding:24px}.hero h1{font-size:26px}.stats{grid-template-columns:1fr 1fr}.two,.three,.capabilities,.form-row,.meta{grid-template-columns:1fr}.card{padding:17px}.table th:nth-child(3),.table td:nth-child(3){display:none}.cap form .btn{width:100%}nav{overflow:auto;flex-wrap:nowrap}nav a{white-space:nowrap}}
"""


def esc(value):
    return html.escape(str(value), quote=True)


def badge(value):
    text = str(value or "draft")
    return f'<span class="badge {esc(text)}" data-testid="status-badge">{esc(text)}</span>'


def layout(title, active, body):
    nav = [("dashboard", "/", "总览", "nav-dashboard"), ("artifacts", "/artifacts", "产物", "nav-artifacts"), ("activity", "/activity", "活动", "nav-activity"), ("settings", "/settings", "设置", "nav-settings")]
    links = "".join(f'<a href="{href}" class="{"active" if key == active else ""}" data-testid="{tid}">{label}</a>' for key, href, label, tid in nav)
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)} · {esc(domain.TITLE)}</title><style>{STYLE}</style></head>
<body><header class="topbar"><div class="topbar-inner"><div class="brand">Workspace Vault<small>PRIVATE PROJECT ROOM</small></div><nav>{links}</nav></div></header>
<main class="wrap">{body}</main><footer>Workspace Vault · 作者 shiyi · 单人本地工作台：角色与访问名单是策略模拟，不是真实身份认证 · 所有模型调用均需逐次确认</footer></body></html>'''


def render_field(field):
    name, label = esc(field["name"]), esc(field["label"])
    required = " required" if field.get("required") else ""
    placeholder = esc(field.get("placeholder", ""))
    if field.get("type") == "textarea":
        control = f'<textarea name="{name}" rows="4" placeholder="{placeholder}"{required}></textarea>'
    elif field.get("type") == "select":
        opts = "".join(f'<option value="{esc(o)}">{esc(o)}</option>' for o in field.get("options", []))
        control = f'<select name="{name}"{required}>{opts}</select>'
    else:
        control = f'<input name="{name}" type="{esc(field.get("type", "text"))}" placeholder="{placeholder}"{required}>'
    return f'<label>{label}{control}</label>'


def dashboard(records, stats, config):
    artifact_rows = "".join(
        f'<tr data-testid="artifact-row"><td><a class="artifact-link" href="/artifact/{esc(r["id"])}">{esc(r["result"].get("artifact", ""))}</a><div class="small muted">{esc(r["result"].get("project", ""))}</div></td>'
        f'<td>{badge(r["result"].get("visibility"))}</td><td>{badge(r["result"].get("status", "draft"))}</td><td class="small muted">{esc(r["updated_at"][:16])}</td></tr>'
        for r in records[:6]
    ) or '<tr><td colspan="4"><div class="empty">还没有产物，先建立第一份资料。</div></td></tr>'
    status = "已配置 BYOK" if config["configured"] else "尚未配置 BYOK"
    return layout("总览", "dashboard", f'''
<section class="card" style="margin-bottom:18px" data-testid="security-banner"><div class="notice"><b>身份边界</b>：这是单人本地工作台，操作人由表单填写，服务端没有身份认证；角色矩阵与访问名单是策略模拟，不能作为真实多用户隐私隔离。公开共享仍需模型审核 + owner 显式确认。</div></section>
<section class="hero"><div class="eyebrow">Q4 客户研究项目资料室</div><h1>资料有来源，共享有边界。</h1><p>把成员、产物和共享范围放进一套可审计的私有空间。模型只在你确认后阅读资料，并且只能给出结构化判断，最终状态由程序落库。</p></section>
<div class="grid stats"><div class="stat" data-testid="metric-artifacts"><b>{stats["artifacts"]}</b><span>已归档产物</span></div><div class="stat" data-testid="metric-approved"><b>{stats["approved"]}</b><span>模型审核通过</span></div><div class="stat"><b>{stats["public"]}</b><span>公开共享</span></div><div class="stat"><b>{stats["model_runs"]}</b><span>成功模型运行</span></div></div>
<div class="grid two"><section class="card"><h2>最近产物</h2><table class="table"><thead><tr><th>产物</th><th>范围</th><th>状态</th><th>更新</th></tr></thead><tbody>{artifact_rows}</tbody></table><p><a class="btn secondary" href="/artifacts">查看全部产物</a> <a class="btn" href="/new">新建产物</a></p></section>
<section class="card"><h2>资料室动线</h2><ul class="timeline"><li><b>建立项目与角色</b><div class="small muted">owner / admin / editor / viewer 四档权限，服务端按策略校验（单人本地模拟）。</div></li><li><b>添加带来源的产物</b><div class="small muted">来源必填；编辑器只能新建，不能更改共享范围；选 public 只会登记待公开申请。</div></li><li><b>模型审核后再公开</b><div class="small muted">公开共享前必须有 approved 审核，并由 owner 勾选显式确认；未配置模型明确不可用。</div></li></ul><p class="small muted">模型状态：<b>{esc(status)}</b> · 配置版本 v{esc(config["config_version"])}</p><p><a href="/settings">打开设置</a></p></section></div>
<section class="card" style="margin-top:18px"><h2>边界说明</h2><div class="grid three"><div><b>先预览，再确认</b><p class="small muted">预览只生成待确认令牌，不发起网络请求；配置或记录版本变化会使确认失效。</p></div><div><b>模型只给判断</b><p class="small muted">模型输出结构化审核意见，程序负责状态跃迁、权限与共享门禁。</p></div><div><b>可追溯</b><p class="small muted">每次操作与模型运行都进入审计和运行记录，导出不含密钥，并标注角色为模拟。</p></div></div></section>''')


def new_page(error=""):
    fields = "".join(render_field(f) for f in domain.FIELDS)
    notice = f'<div class="notice danger">{esc(error)}</div>' if error else '<div class="notice" data-testid="security-note">产物必须带来源；viewer 不能新建，editor 不能改共享范围。选 public 只会登记“待公开申请”，审核通过后还需 owner 在详情页勾选确认才真正公开。角色与访问名单是单人本地模拟，不是真实身份认证。</div>'
    return layout("新建产物", "artifacts", f'''<div class="grid two"><section class="card"><div class="eyebrow">NEW ARTIFACT</div><h1>新建项目产物</h1>{notice}<form method="post" action="/create">{fields}<button class="btn" type="submit" data-testid="create-submit">创建并归档</button></form></section><aside class="card"><h2>权限提示</h2><table class="table"><thead><tr><th>角色</th><th>添加</th><th>共享</th><th>公开</th></tr></thead><tbody><tr><td>owner</td><td>✓</td><td>✓</td><td>申请</td></tr><tr><td>admin</td><td>✓</td><td>✓</td><td>—</td></tr><tr><td>editor</td><td>✓</td><td>—</td><td>—</td></tr><tr><td>viewer</td><td>—</td><td>—</td><td>—</td></tr></tbody></table><p class="small muted">公开共享需要模型审核通过，并由 owner 勾选显式确认；任何入口都不能跳过。</p></aside></div>''')


def artifacts_page(records):
    rows = "".join(
        f'<tr data-testid="artifact-row"><td><a class="artifact-link" href="/artifact/{esc(r["id"])}">{esc(r["result"].get("artifact", ""))}</a><div class="small muted">{esc(r["result"].get("artifact_type", ""))}</div></td>'
        f'<td>{esc(r["result"].get("project", ""))}</td><td>{badge(r["result"].get("visibility"))}</td><td>{badge(r["result"].get("status", "draft"))}</td>'
        f'<td class="small muted">{esc(r["result"].get("source", ""))}</td><td class="small muted">v{esc(r["version"])}</td></tr>' for r in records
    ) or '<tr><td colspan="6"><div class="empty">暂无产物。</div></td></tr>'
    return layout("产物", "artifacts", f'''<div style="display:flex;justify-content:space-between;align-items:end;gap:12px;flex-wrap:wrap"><div><div class="eyebrow">ARTIFACTS</div><h1>全部产物</h1><p class="muted">按更新时间倒序；每一份都有来源、共享范围与版本。</p></div><a class="btn" href="/new">新建产物</a></div><section class="card" style="margin-top:18px"><table class="table" data-testid="artifact-table"><thead><tr><th>产物</th><th>项目</th><th>范围</th><th>状态</th><th>来源</th><th>版本</th></tr></thead><tbody>{rows}</tbody></table></section>''')


def _approval_panel(result):
    approval = result.get("approval", {})
    findings = "".join(f'<li>{esc(x.get("item", ""))}：{esc(x.get("finding", ""))}</li>' for x in approval.get("findings", [])) or "<li class=small>尚未产生模型审核。</li>"
    missing = "".join(f'<li>{esc(x)}</li>' for x in approval.get("missing", []))
    return f'''<section class="card"><h2>模型审核</h2><p>{badge(approval.get("status", "unreviewed"))} <span class="small muted">verdict={esc(approval.get("verdict", "—"))} · risk={esc(approval.get("risk", "—"))}</span></p><p>{esc(approval.get("rationale", "尚未审核。公开共享前必须先完成模型审核。"))}</p><h3>发现</h3><ul>{findings}</ul>{f"<h3>缺少证据</h3><ul>{missing}</ul>" if missing else ""}<p class="small muted">审核模型：{esc(approval.get("model", "—"))} · 置信度 {esc(approval.get("confidence", "—"))}</p></section>'''


def _capability_cards(record, actor):
    desc = {
        "judge": ("判断", "模型读来源与元数据，给出 approved / needs_evidence / blocked；程序据此改变状态。"),
        "explain": ("解释", "模型解释当前共享范围与访问名单，列出不确定点。"),
        "generate": ("生成", "模型生成一份可编辑的共享简报，不自动公开。"),
        "observe": ("工具观察", "模型在 4 步内调用资料室工具，最后给出巡检结论。"),
    }
    cards = []
    for cap in domain.CAPABILITIES:
        title, text = desc[cap]
        cards.append(f'''<div class="cap" data-testid="capability-{cap}"><div class="top"><b>{esc(title)}</b><span class="small muted">{esc(domain.CAPABILITY_LABELS[cap])}</span></div><p>{esc(text)}</p>
<form method="post" action="/artifact/{esc(record["id"])}/model/preview"><input type="hidden" name="capability" value="{esc(cap)}"><label>操作人<input name="actor" value="{esc(actor)}" required></label><button class="btn secondary" type="submit" data-testid="preview-{cap}">预览请求</button></form></div>''')
    return "".join(cards)


def detail_page(record, config, message=""):
    result = record["result"]
    roles = "".join(f'<tr><td>{esc(name)}</td><td>{esc(role)}</td><td>{"✓" if "share" in domain.caps(role) else "—"}</td></tr>' for name, role in sorted(result.get("roles", {}).items()))
    access = "".join(f'<li>{esc(x)}</li>' for x in result.get("access", []))
    explanation = result.get("explanation")
    brief = result.get("brief")
    observation = result.get("observation")
    extra = ""
    if explanation:
        extra += f'<section class="card" data-testid="model-explanation"><h2>权限解释</h2><p><b>{esc(explanation["title"])}</b></p><p>{esc(explanation["body"])}</p><p class="small muted">依据：{esc(" / ".join(explanation.get("citations", [])))}</p></section>'
    if brief:
        extra += f'<section class="card" data-testid="model-brief"><h2>共享简报</h2><p><b>{esc(brief["title"])}</b></p><p>{esc(brief["body"])}</p><p class="small muted">建议对象：{esc("、".join(brief.get("audience", [])))}</p></section>'
    if observation:
        steps = "".join(f'<li><b>{esc(s["tool"])}</b>：{esc(json.dumps(s["output"], ensure_ascii=False)[:400])}</li>' for s in observation.get("steps", []))
        extra += f'<section class="card" data-testid="model-observation"><h2>巡检结论</h2><p>{esc(observation["summary"])}</p><ol class="timeline">{steps}</ol></section>'
    toast = f'<div class="toast">{esc(message)}</div>' if message else ""
    quarantine = result.get("quarantine")
    quarantine_note = '<div class="notice danger" data-testid="quarantine-note">该记录曾登记为 public 但未通过模型审核，已自动隔离回 private：原记录与审计全部保留，需要重新审核并显式确认后才能再次公开。</div>' if quarantine else ""
    request = result.get("public_request") or {}
    request_line = f'<p class="small muted" data-testid="public-request">公开申请：<b>{esc(request.get("status", "none"))}</b> · {esc(request.get("note") or request.get("reason") or "未登记")}</p>' if request else '<p class="small muted" data-testid="public-request">公开申请：<b>none</b></p>'
    confirmed = result.get("public_confirmed")
    confirm_line = f'<p class="small muted">已由 {esc(confirmed.get("by", ""))} 于 {esc(confirmed.get("at", ""))} 确认为 public。</p>' if confirmed else ""
    approved = result.get("approval", {}).get("status") == "approved"
    return layout(result.get("artifact", "产物"), "artifacts", f'''{toast}{quarantine_note}<div style="display:flex;justify-content:space-between;align-items:end;gap:12px;flex-wrap:wrap"><div><div class="eyebrow">ARTIFACT · {esc(record["id"])}</div><h1>{esc(result.get("artifact", ""))}</h1><p>{badge(result.get("status", "draft"))} {badge(result.get("visibility"))} <span class="small muted">版本 {esc(record["version"])}</span></p></div><a class="btn ghost" href="/artifacts">返回产物</a></div>
<div class="grid two" style="margin-top:18px"><section class="card"><h2>资料元数据</h2><div class="meta"><div><b>项目</b>{esc(result.get("project", ""))}</div><div><b>类型</b>{esc(result.get("artifact_type", ""))}</div><div><b>来源</b>{esc(result.get("source", ""))}</div><div><b>所有者</b>{esc(result.get("owner", ""))}</div></div><h3>模拟可见成员</h3><p class="small muted">这张名单由表单里的成员角色推算，仅用于演示权限策略，不构成真实身份隔离。</p><ul class="access-list" data-testid="access-list">{access}</ul><h3>成员与权限（策略模拟）</h3><table class="table"><thead><tr><th>成员</th><th>角色</th><th>可共享</th></tr></thead><tbody>{roles}</tbody></table>
<h3>调整共享范围</h3><form method="post" action="/artifact/{esc(record["id"])}/share"><input type="hidden" name="actor" value="{esc(result.get("owner", ""))}"><label>范围<select name="visibility"><option value="private">private</option><option value="project">project</option><option value="public">public（需 approved + owner 确认）</option></select></label><label style="display:flex;gap:8px;align-items:center;font-weight:600"><input type="checkbox" name="confirm_public" value="{esc(domain.PUBLIC_CONFIRM)}" style="width:auto;margin:0" data-testid="confirm-public"> 我确认：已审阅模型意见，同意公开给 external（仅 approved 记录可用）</label><button class="btn" type="submit" data-testid="share-submit">更新范围</button></form>{request_line}{confirm_line}<p class="small muted">公开门禁：新建入口只能登记申请；approved 之后仍需勾选上面的确认框，任何入口都不能跳过模型审核。</p>{"" if approved else '<p class="small muted">当前未 approved，选 public 会被拒绝。</p>'}</section>
{_approval_panel(result)}</div>
<section class="card" style="margin-top:18px"><div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap"><h2>四项模型能力</h2><span class="small muted">模型：{esc(config["model"] or "未配置")} · v{esc(config["config_version"])}</span></div>{'<div class="notice">尚未配置 BYOK。模型能力会明确拒绝，不会改用本地规则。</div>' if not config["configured"] else '<div class="notice">每次操作先预览，再确认；确认前不发起网络请求。</div>'}<div class="grid capabilities">{_capability_cards(record, result.get("owner", ""))}</div></section>{extra}''')


def preview_page(record, preview, error=""):
    notice = f'<div class="notice danger">{esc(error)}</div>' if error else ""
    return layout("确认模型请求", "artifacts", f'''<div class="grid two"><section class="card">{notice}<div class="eyebrow">CONFIRM REQUEST</div><h1>{esc(preview["label"])}</h1><p class="muted">这一步只展示请求摘要。点击确认后才会向模型端点发起请求。</p><div class="meta"><div><b>产物</b>{esc(record["result"].get("artifact", ""))}</div><div><b>操作人</b>{esc(preview["actor"])}</div><div><b>端点</b>{esc(preview["endpoint"])}</div><div><b>模型</b>{esc(preview["model"])}</div><div><b>消息数</b>{esc(preview["message_count"])}</div><div><b>输出上限</b>{esc(preview["max_output_tokens"])} tokens</div></div><form method="post" action="/artifact/{esc(record["id"])}/model/confirm" style="margin-top:18px"><input type="hidden" name="token" value="{esc(preview["token"])}"><input type="hidden" name="actor" value="{esc(preview["actor"])}"><button class="btn" type="submit" data-testid="confirm-model">确认并执行</button> <a class="btn secondary" href="/artifact/{esc(record["id"])}">取消</a></form></section><aside class="card"><h2>安全边界</h2><ul class="timeline"><li>展示的摘要不含 API Key。</li><li>配置版本 v{esc(preview["config_version"])}；配置变化会返回 409。</li><li>记录版本 v{esc(preview["record_version"])}；记录被修改会取消确认。</li><li>模型只能提交结构化意见，状态与权限由程序写入。</li></ul><p class="small muted">{esc(preview["summary"])}</p></aside></div>''')


def activity_page(runs, audit):
    run_rows = "".join(f'<tr><td>{esc(r["created_at"][:19])}</td><td>{esc(r["artifact_id"])}</td><td>{esc(r["capability"])}</td><td>{badge(r["status"])}</td><td>{esc(r["response_model"] or r["requested_model"] or "—")}</td><td>{esc(r["input_tokens"])}/{esc(r["output_tokens"])}</td><td>{esc(r["latency_ms"])}ms</td></tr>' for r in runs[:40]) or '<tr><td colspan="7"><div class="empty">还没有模型运行。</div></td></tr>'
    audit_rows = "".join(f'<tr><td>{esc(a["created_at"][:19])}</td><td>{esc(a["actor"])}</td><td>{esc(a["action"])}</td><td>{esc(a["artifact_id"] or "—")}</td><td class="small muted">{esc(json.dumps(a["detail"], ensure_ascii=False)[:180])}</td></tr>' for a in audit[:40]) or '<tr><td colspan="5"><div class="empty">还没有操作记录。</div></td></tr>'
    return layout("活动", "activity", f'''<div class="eyebrow">AUDIT TRAIL</div><h1>活动与模型运行</h1><p class="muted">所有操作与调用都在这里留痕；导出不包含 API Key。</p><section class="card" style="margin-top:18px"><h2>模型运行</h2><table class="table" data-testid="runs-table"><thead><tr><th>时间</th><th>产物</th><th>能力</th><th>状态</th><th>模型</th><th>Tokens</th><th>延迟</th></tr></thead><tbody>{run_rows}</tbody></table></section><section class="card" style="margin-top:18px"><h2>操作审计</h2><table class="table" data-testid="audit-table"><thead><tr><th>时间</th><th>操作人</th><th>动作</th><th>产物</th><th>详情</th></tr></thead><tbody>{audit_rows}</tbody></table></section>''')


def settings_page(config, message="", error=""):
    notice = f'<div class="toast">{esc(message)}</div>' if message else ""
    notice += f'<div class="notice danger">{esc(error)}</div>' if error else ""
    state = "已配置" if config["configured"] else "未配置"
    return layout("设置", "settings", f'''<div class="eyebrow">MODEL SETTINGS</div><h1>模型与安全设置</h1><p class="muted">BYOK 密钥只在服务端以 AES-GCM 加密保存，页面不显示明文。</p>{notice}<div class="grid two" style="margin-top:18px"><section class="card"><h2>BYOK 配置</h2><div class="meta"><div><b>状态</b>{esc(state)}</div><div><b>密钥</b>{esc(config["key_mask"])}</div><div><b>端点</b>{esc(config["base_url"] or "—")}</div><div><b>模型</b>{esc(config["model"] or "—")}</div></div><form method="post" action="/settings/model"><label>Base URL<input name="base_url" value="{esc(config["base_url"])}" placeholder="https://api.example.com/v1" required></label><label>模型名<input name="model" value="{esc(config["model"])}" placeholder="your-model" required></label><label>API Key（留空表示保持已保存密钥）<input name="api_key" type="password" autocomplete="new-password" placeholder="sk-..."></label><div class="form-row"><label>输出上限<input name="max_output_tokens" type="number" value="{esc(config["max_output_tokens"])}" min="128" max="4000"></label><label>超时（秒）<input name="timeout_seconds" type="number" value="{esc(config["timeout_seconds"])}" min="3" max="120"></label></div><label>每产物调用预算<input name="budget_calls" type="number" value="{esc(config["budget_calls"])}" min="1" max="200"></label><button class="btn" type="submit" data-testid="save-settings">保存模型配置</button></form></section><aside class="card"><h2>安全与恢复</h2><ul class="timeline"><li>身份：单人本地工作台，操作人由表单填写，服务端无身份认证；角色与访问名单是策略模拟。</li><li>密钥密文与 SQLite 分离存放，权限 0600。</li><li>模型端点禁止跟随重定向，防止 Key 泄露。</li><li>预览令牌绑定记录版本与配置版本，变化后返回 409。</li><li>确认与记录写入同一事务；失败时 pending 标记 failed，记录不变。</li><li>历史未审核 public 记录在启动时自动隔离为 private，原记录与审计保留。</li></ul><p class="small muted">当前配置版本：v{esc(config["config_version"])}</p><p><a href="/activity">查看运行记录</a></p></aside></div>''')


def error_page(message, code=400):
    return layout("请求失败", "", f'<div class="card"><div class="eyebrow">ERROR {esc(code)}</div><h1>请求未完成</h1><div class="notice danger">{esc(message)}</div><p><a class="btn" href="/">回到总览</a></p></div>')
