# Workspace Vault

Private project room for Q4 customer research · 0.2.0

Workspace Vault keeps members, sourced artifacts and private/project/public sharing scopes inside one permissioned, auditable room. Models participate only after explicit confirmation and can submit structured review output; the application owns state transitions, permissions and sharing gates.

## Implemented

- Multi-page workbench: dashboard, artifacts, artifact detail, audit, model settings
- End-to-end flow: project roles → sourced artifact → model review → public-sharing gate
- owner / admin / editor / viewer, enforced server-side
- judge / explain / generate / observe (bounded four-step tool loop)
- Model review drives the core status: approved / needs_evidence / blocked
- BYOK encrypted with AES-GCM; redirects rejected; keys never rendered or exported
- Preview → confirm → one SQLite transaction; config/record drift returns 409
- Unconfigured BYOK is explicitly unavailable; no local-rule impersonation
- SQLite persistence, audit trail, model runs and `allow_nan=False` export

## Run

```bash
python -m pip install -e ".[dev]"
python -m app.cli demo
python -m app.cli serve --port 8080
```

Open `http://127.0.0.1:8080`, then configure an OpenAI-compatible endpoint on Settings.

Author: shiyi
