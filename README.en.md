# Workspace Vault

Private project room for Q4 customer research · 0.2.1

Workspace Vault keeps members, sourced artifacts and private/project/public sharing scopes inside one permissioned, auditable room. Models participate only after explicit confirmation and can submit structured review output; the application owns state transitions, permissions and sharing gates.

## Implemented

- Multi-page workbench: dashboard, artifacts, artifact detail, audit, model settings
- End-to-end flow: project roles → sourced artifact → model review → public-sharing gate
- owner / admin / editor / viewer enforced as a server-side policy simulation (single-user local)
- judge / explain / generate / observe (bounded four-step tool loop)
- Model review drives the core status: approved / needs_evidence / blocked; a non-approved re-review revokes public automatically
- Two-layer public gate: choosing public at creation only registers a pending request and stores private; after approval the owner must tick an explicit confirmation
- Legacy unreviewed public records are quarantined back to private on startup, keeping the record and audit history
- BYOK encrypted with AES-GCM; redirects rejected; keys never rendered or exported
- Preview → confirm → one SQLite transaction; config/record drift returns 409; failures mark the pending token failed and leave the record unchanged
- Unconfigured BYOK is explicitly unavailable; no local-rule impersonation
- SQLite persistence, audit trail, model runs and `allow_nan=False` export

## Run

```bash
python -m pip install -e ".[dev]"
python -m app.cli demo
python -m app.cli serve --port 8080
```

Open `http://127.0.0.1:8080`, then configure an OpenAI-compatible endpoint on Settings.

## Identity boundary

This is a single-user local workbench, not a multi-user service. The operator name comes from the `actor` form field and is not authenticated; roles, access lists, `/api/records` and `/api/export` describe a policy simulation, not real privacy isolation. The service binds `127.0.0.1` by default and export/health report `mode=single_user_local`, `identity=none`, `roles_are_simulated=true`. Real multi-user isolation requires the deployer to add authentication and unify authorization for read, export and write.

Author: shiyi
