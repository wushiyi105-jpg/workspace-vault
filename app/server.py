import argparse
import json
import re
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

from . import __version__, ai, domain, ui
from .store import Store, StoreConflict

STORE = None


def _export():
    settings = ai.config_status(STORE)
    return {
        "product": domain.TITLE, "version": __version__,
        "records": STORE.list(domain.KIND), "runs": STORE.list_runs(), "audit": STORE.list_audit(200),
        "settings": settings,
        "security": domain.SECURITY_MODEL,
        "public_gate": {
            "create_public_directly": False,
            "requires_model_review": True,
            "requires_owner_confirmation": True,
            "confirmation_token": domain.PUBLIC_CONFIRM,
        },
        "boundary": {"key_material_included": False, "model_primary_required": True, "roles_are_simulated": True},
    }


def _redirect(location, message=None):
    suffix = ""
    if message:
        suffix = ("&" if "?" in location else "?") + "ok=" + quote(message)
    return location + suffix


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, content_type="text/html; charset=utf-8"):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _json(self, code, value):
        return self._send(code, json.dumps(value, ensure_ascii=False, allow_nan=False), "application/json; charset=utf-8")

    def _see_other(self, location):
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _read_form(self):
        length = min(int(self.headers.get("Content-Length", "0")), 1_000_000)
        raw = self.rfile.read(length).decode("utf-8")
        return {k: v[-1] for k, v in parse_qs(raw, keep_blank_values=True).items()}

    def _query(self):
        return {k: v[-1] for k, v in parse_qs(urlparse(self.path).query).items()}

    def do_GET(self):
        try:
            return self._do_GET()
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            return self._send(500, ui.error_page("服务器内部错误，请查看服务日志", 500))

    def _do_GET(self):
        path = urlparse(self.path).path
        config = ai.config_status(STORE)
        if path == "/":
            return self._send(200, ui.dashboard(STORE.list(domain.KIND), STORE.stats(), config))
        if path == "/artifacts":
            return self._send(200, ui.artifacts_page(STORE.list(domain.KIND)))
        if path == "/new":
            return self._send(200, ui.new_page())
        if path == "/activity":
            return self._send(200, ui.activity_page(STORE.list_runs(), STORE.list_audit()))
        if path == "/settings":
            return self._send(200, ui.settings_page(config, self._query().get("ok", ""), self._query().get("error", "")))
        if path == "/health":
            return self._json(200, {"status": "ok", "version": __version__, "configured": config["configured"], "security_model": domain.PRODUCT_MODE, "identity": domain.SECURITY_MODEL["identity"]})
        if path == "/api/records":
            return self._json(200, {"records": STORE.list(domain.KIND), "version": __version__, "security": domain.SECURITY_MODEL})
        if path == "/api/export":
            return self._json(200, _export())
        match = re.fullmatch(r"/artifact/([a-f0-9]+)", path)
        if match:
            record = STORE.get(match.group(1))
            if record:
                return self._send(200, ui.detail_page(record, config, self._query().get("ok", "")))
        return self._send(404, ui.error_page("页面不存在", 404))

    def do_POST(self):
        try:
            return self._do_POST()
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            return self._send(500, ui.error_page("服务器内部错误，请查看服务日志", 500))

    def _do_POST(self):
        path = urlparse(self.path).path
        form = self._read_form()
        try:
            if path == "/create":
                result = domain.create(form, existing=STORE.list(domain.KIND))
                record = STORE.save(domain.KIND, form, result)
                STORE.audit(str(form.get("actor", "")).strip(), "artifact.create", record["id"], {"visibility": result["visibility"], "public_request": result.get("public_request")})
                if result.get("public_request"):
                    return self._see_other(_redirect(f"/artifact/{record['id']}", "已登记待公开申请：审核通过后还需 owner 显式确认"))
                return self._see_other(f"/artifact/{record['id']}")
            match = re.fullmatch(r"/artifact/([a-f0-9]+)/share", path)
            if match:
                record = STORE.get(match.group(1))
                if not record:
                    raise ValueError("记录不存在")
                result = domain.act(record, "share", form)
                STORE.update_result(record["id"], result, expected_version=record["version"])
                STORE.audit(str(form.get("actor", "")).strip(), "artifact.share", record["id"], {"visibility": result["visibility"], "confirm": str(form.get("confirm_public", ""))})
                return self._see_other(_redirect(f"/artifact/{record['id']}", "共享范围已更新"))
            match = re.fullmatch(r"/artifact/([a-f0-9]+)/model/preview", path)
            if match:
                record = STORE.get(match.group(1))
                if not record:
                    raise ValueError("记录不存在")
                preview = ai.preview(STORE, record, str(form.get("capability", "")), str(form.get("actor", "")).strip(), STORE.list(domain.KIND))
                return self._send(200, ui.preview_page(record, preview))
            match = re.fullmatch(r"/artifact/([a-f0-9]+)/model/confirm", path)
            if match:
                record = STORE.get(match.group(1))
                if not record:
                    raise ValueError("记录不存在")
                final = ai.confirm(STORE, str(form.get("token", "")), str(form.get("actor", "")).strip(), STORE.list(domain.KIND))
                return self._see_other(_redirect(f"/artifact/{final['id']}", "模型结果已写入，状态与版本已更新"))
            if path == "/settings/model":
                ai.save_settings(STORE, form)
                return self._see_other(_redirect("/settings", "模型配置已加密保存，配置版本已递增"))
        except ai.AIConflict as exc:
            return self._send(409, ui.error_page(str(exc), 409))
        except StoreConflict as exc:
            return self._send(409, ui.error_page(str(exc), 409))
        except (ValueError, ai.AIError) as exc:
            return self._send(400, ui.error_page(str(exc), 400))
        return self._send(404, ui.error_page("路径不存在", 404))

    def log_message(self, fmt, *args):
        return


def build_server(port=0, host="127.0.0.1", db=None):
    global STORE
    STORE = Store(db)
    return ThreadingHTTPServer((host, int(port)), Handler)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--db", default=None)
    args = parser.parse_args(argv)
    server = build_server(args.port, "0.0.0.0", args.db)
    print(f"{domain.TITLE} running at http://127.0.0.1:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
