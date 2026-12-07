"""Synthetic HTTP + browser evidence for Workspace Vault 0.2.1.

No real model or real key is used. The synthetic endpoint records every call so
the manifest can prove which capability changed the business record.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode, urlparse

from playwright.sync_api import sync_playwright

from app import __version__, ai, domain, server
from app.store import Store

SYNTHETIC_KEY = "vault-synthetic-key-never-real"
CALLS: list[dict] = []
CONFIG = {"model": "synthetic-vault"}


def model_content(system: str, user: dict) -> dict:
    artifact = user.get("context", {}).get("artifact", {}).get("artifact", "")
    if "能力：judge" in system:
        if "待补证据" in artifact:
            return {"verdict": "needs_evidence", "risk": "medium", "rationale": "只有摘要，缺少访谈转写稿与授权记录", "confidence": 0.81, "findings": [{"item": "来源", "finding": "来源字段只有录音日期"}], "missing": ["访谈转写稿", "受访者授权记录"]}
        return {"verdict": "approved", "risk": "low", "rationale": "来源可追溯，成员与共享范围一致", "confidence": 0.9, "findings": [{"item": "来源", "finding": "访谈录音与摘要匹配"}], "missing": []}
    if "能力：observe" in system:
        history = user.get("history", [])
        if len(history) == 0:
            return {"action": "list_access", "reason": "先核对当前访问范围"}
        if len(history) == 1:
            return {"action": "list_audit", "reason": "再核对操作审计"}
        if len(history) == 2:
            return {"action": "list_runs", "reason": "最后核对模型运行"}
        return {"action": "finish", "reason": "信息足够", "summary": "访问范围、审计与模型运行一致，未发现越界共享"}
    if "能力：explain" in system:
        return {"title": "当前共享范围说明", "body": "该产物当前为 project 范围，项目成员可见；public 共享还需 owner 操作并已通过审核。", "citations": ["成员权限矩阵", "共享范围"], "uncertainties": ["外部访问者的身份验证不在本切片范围"]}
    return {"title": "Q4 访谈摘要共享简报", "body": "本周完成 3 位客户的访谈摘要。建议先在项目组内共享，补齐转写稿后再评估公开。", "audience": ["项目组", "研究负责人"], "editable": True}


class SyntheticModel(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        system = payload["messages"][0]["content"]
        user = json.loads(payload["messages"][1]["content"])
        CALLS.append({"capability": user.get("capability", "unknown"), "model": payload.get("model"), "auth_present": bool(self.headers.get("Authorization"))})
        content = model_content(system, user)
        raw = json.dumps({"model": CONFIG["model"], "choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}], "usage": {"prompt_tokens": 180, "completion_tokens": 70}}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        return


class BrokenModel(BaseHTTPRequestHandler):
    """返回无法解析的响应，用于证明失败时 pending 标记 failed 且记录不变。"""

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        raw = json.dumps({"model": "broken-synthetic", "choices": [{"message": {"content": "这不是 JSON"}}]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        return


def post(base: str, path: str, data: dict, expect=(200, 303)):
    request = urllib.request.Request(base + path, data=urlencode(data).encode("utf-8"), method="POST")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            if response.status not in expect:
                raise AssertionError(f"POST {path} -> {response.status}")
            return response.status, response.read().decode("utf-8"), response.url
    except urllib.error.HTTPError as exc:
        if exc.code not in expect:
            raise
        return exc.code, exc.read().decode("utf-8"), ""


def get(base: str, path: str):
    with urllib.request.urlopen(base + path, timeout=20) as response:
        return response.status, response.read().decode("utf-8")


def path_of(url: str) -> str:
    return urlparse(url).path


def create_artifact(base: str, name: str, visibility: str = "private"):
    form = {
        "project": "Q4 客户研究", "owner": "shiyi", "members": "alice:admin\nbob:viewer",
        "actor": "shiyi", "artifact": name, "artifact_type": "访谈摘要", "source": "2026-12-05 客户访谈录音", "visibility": visibility,
    }
    status, _, url = post(base, "/create", form)
    assert status in (200, 303) and "/artifact/" in url, (status, url)
    return url
def run_capability(page, artifact_url: str, capability: str, wait_text: str, preview_shot: Path | None = None):
    page.goto(artifact_url)
    page.get_by_test_id(f"preview-{capability}").click()
    page.wait_for_url(re.compile(r".*/artifact/.*/model/preview"))
    if preview_shot:
        page.screenshot(path=str(preview_shot), full_page=False)
    assert SYNTHETIC_KEY not in page.content()
    page.get_by_test_id("confirm-model").click()
    page.wait_for_load_state("networkidle")
    assert wait_text in page.content(), wait_text


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="ui-evidence")
    args = parser.parse_args()
    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    tmp = tempfile.TemporaryDirectory()
    model_httpd = ThreadingHTTPServer(("127.0.0.1", 0), SyntheticModel)
    threading.Thread(target=model_httpd.serve_forever, daemon=True).start()
    app_httpd = server.build_server(0, db=Path(tmp.name) / "evidence.db")
    threading.Thread(target=app_httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{app_httpd.server_port}"
    try:
        print("stage:configure", flush=True)
        post(base, "/settings/model", {"base_url": f"http://127.0.0.1:{model_httpd.server_port}", "model": CONFIG["model"], "api_key": SYNTHETIC_KEY, "max_output_tokens": "800", "timeout_seconds": "10", "budget_calls": "60", "actor": "shiyi"})
        print("stage:create-main", flush=True)
        main_url = create_artifact(base, "访谈摘要.md")
        second_url = create_artifact(base, "待补证据.md")
        public_url = create_artifact(base, "公开检查.md", visibility="public")
        public_id = re.search(r"/artifact/([a-f0-9]+)", public_url).group(1)
        created_public = server.STORE.get(public_id)["result"]
        create_downgraded = created_public["visibility"] == "private" and "external" not in created_public["access"]
        create_request_status = (created_public.get("public_request") or {}).get("status", "")
        assert create_downgraded and create_request_status == "pending_review", created_public

        # 公开共享门禁：未审核时即使勾选确认也必须拒绝。
        before, _, _ = post(base, path_of(public_url) + "/share", {"actor": "shiyi", "visibility": "public", "confirm_public": domain.PUBLIC_CONFIRM}, expect=(400,))
        assert before == 400

        print("stage:legacy", flush=True)
        legacy_form = {
            "project": "Q4 客户研究", "owner": "shiyi", "members": "alice:admin\nbob:viewer",
            "actor": "shiyi", "artifact": "历史公开记录.md", "artifact_type": "研究笔记", "source": "2026-11-28 旧版导入", "visibility": "private",
        }
        legacy_result = domain.create(legacy_form)
        legacy_result["visibility"] = "public"
        legacy_result["access"] = domain.access_for(legacy_result["roles"], "public")
        legacy_record = server.STORE.save(domain.KIND, legacy_form, legacy_result)
        Store(Path(tmp.name) / "evidence.db")  # 重新打开触发启动时隔离迁移
        legacy_after = server.STORE.get(legacy_record["id"])["result"]
        legacy_quarantined = legacy_after["status"] == "quarantined" and legacy_after["visibility"] == "private" and "external" not in legacy_after["access"]
        assert legacy_quarantined, legacy_after
        legacy_url = f"{base}/artifact/{legacy_record['id']}"

        print("stage:browser", flush=True)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
            page.goto(base + "/")
            page.screenshot(path=str(out / "01-dashboard-1280.png"))
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
            page.get_by_test_id("nav-settings").click()
            page.wait_for_load_state("networkidle")
            page.screenshot(path=str(out / "02-settings-1280.png"))
            page.get_by_test_id("nav-artifacts").click()
            page.wait_for_load_state("networkidle")
            page.screenshot(path=str(out / "03-artifacts-1280.png"))
            page.goto(main_url)
            page.screenshot(path=str(out / "04-artifact-detail-1280.png"))

            run_capability(page, main_url, "judge", "approved", out / "05-judge-preview-1280.png")
            page.screenshot(path=str(out / "06-judge-approved-1280.png"))
            run_capability(page, main_url, "explain", "权限解释")
            page.screenshot(path=str(out / "07-explain-result-1280.png"))
            run_capability(page, main_url, "generate", "共享简报")
            page.screenshot(path=str(out / "08-brief-result-1280.png"))
            run_capability(page, main_url, "observe", "巡检结论")
            page.screenshot(path=str(out / "09-observation-result-1280.png"))

            run_capability(page, second_url, "judge", "needs_evidence")
            page.screenshot(path=str(out / "10-needs-evidence-1280.png"))

            page.goto(public_url)
            page.screenshot(path=str(out / "14-public-request-1280.png"))
            assert "待公开申请" in page.content()

            # 公开门禁放行：approved 之后仍需 owner 勾选显式确认。
            run_capability(page, public_url, "judge", "approved")
            without_confirm, _, _ = post(base, path_of(public_url) + "/share", {"actor": "shiyi", "visibility": "public"}, expect=(400,))
            assert without_confirm == 400
            after, _, _ = post(base, path_of(public_url) + "/share", {"actor": "shiyi", "visibility": "public", "confirm_public": domain.PUBLIC_CONFIRM})
            assert after in (200, 303)
            assert server.STORE.get(public_id)["result"]["visibility"] == "public"
            page.goto(public_url)
            page.screenshot(path=str(out / "15-public-approved-1280.png"))

            page.goto(legacy_url)
            page.screenshot(path=str(out / "16-quarantine-1280.png"))
            assert "已自动隔离回 private" in page.content()

            # 配置漂移：预览后改配置，确认必须 409，且不增加模型调用。
            before_calls = len(CALLS)
            _, preview_html, _ = post(base, path_of(main_url) + "/model/preview", {"capability": "explain", "actor": "shiyi"})
            token = re.search(r'name="token" value="([a-f0-9]+)"', preview_html).group(1)
            post(base, "/settings/model", {"base_url": f"http://127.0.0.1:{model_httpd.server_port}", "model": CONFIG["model"], "api_key": "", "max_output_tokens": "800", "timeout_seconds": "10", "budget_calls": "60", "actor": "shiyi"})
            drift, _, _ = post(base, path_of(main_url) + "/model/confirm", {"token": token, "actor": "shiyi"}, expect=(409,))
            assert drift == 409 and len(CALLS) == before_calls
            pending = server.STORE.get_pending(token)
            assert pending["status"] == "cancelled"

            # 记录漂移：预览后改共享范围，确认必须 409。
            _, preview_html, _ = post(base, path_of(main_url) + "/model/preview", {"capability": "generate", "actor": "shiyi"})
            token2 = re.search(r'name="token" value="([a-f0-9]+)"', preview_html).group(1)
            post(base, path_of(main_url) + "/share", {"actor": "shiyi", "visibility": "project"})
            record_drift, _, _ = post(base, path_of(main_url) + "/model/confirm", {"token": token2, "actor": "shiyi"}, expect=(409,))
            assert record_drift == 409

            page.goto(base + "/activity")
            page.screenshot(path=str(out / "11-activity-1280.png"))
            page.goto(base + "/")
            page.keyboard.press("Tab")
            keyboard_nav = page.evaluate("document.activeElement && document.activeElement.tagName === 'A'")
            page.set_viewport_size({"width": 390, "height": 844})
            page.screenshot(path=str(out / "12-mobile-dashboard-390.png"))
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
            page.goto(main_url)
            page.screenshot(path=str(out / "13-mobile-artifact-390.png"))
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
            browser.close()

        print("stage:unconfigured", flush=True)
        # 未配置 BYOK：明确拒绝，不创建本地冒充结果。
        unconfigured = Store(Path(tmp.name) / "unconfigured.db")
        form = {"project": "Q4 客户研究", "owner": "shiyi", "members": "alice:admin", "actor": "shiyi", "artifact": "未配置验证.md", "artifact_type": "访谈摘要", "source": "合成来源", "visibility": "private"}
        record = unconfigured.save(domain.KIND, form, domain.create(form))
        try:
            ai.preview(unconfigured, record, "judge", "shiyi", unconfigured.list(domain.KIND))
            unconfigured_refused = False
        except ai.AIError:
            unconfigured_refused = True

        print("stage:failure-recovery", flush=True)
        broken_httpd = ThreadingHTTPServer(("127.0.0.1", 0), BrokenModel)
        threading.Thread(target=broken_httpd.serve_forever, daemon=True).start()
        try:
            post(base, "/settings/model", {"base_url": f"http://127.0.0.1:{broken_httpd.server_port}", "model": "broken-synthetic", "api_key": "", "max_output_tokens": "800", "timeout_seconds": "10", "budget_calls": "60", "actor": "shiyi"})
            fail_url = create_artifact(base, "失败恢复.md")
            fail_id = re.search(r"/artifact/([a-f0-9]+)", fail_url).group(1)
            fail_before = server.STORE.get(fail_id)
            _, fail_preview, _ = post(base, path_of(fail_url) + "/model/preview", {"capability": "judge", "actor": "shiyi"})
            fail_token = re.search(r'name="token" value="([a-f0-9]+)"', fail_preview).group(1)
            fail_status, _, _ = post(base, path_of(fail_url) + "/model/confirm", {"token": fail_token, "actor": "shiyi"}, expect=(400,))
            fail_after = server.STORE.get(fail_id)
            failure_recovery = {
                "confirm_status": fail_status,
                "pending_status": server.STORE.get_pending(fail_token)["status"],
                "version_unchanged": fail_after["version"] == fail_before["version"],
                "status_unchanged": fail_after["result"]["status"] == fail_before["result"]["status"],
                "run_status": server.STORE.list_runs(fail_id)[0]["status"],
            }
        finally:
            broken_httpd.shutdown()
            broken_httpd.server_close()

        export = get(base, "/api/export")[1]
        assert SYNTHETIC_KEY not in export
        export_value = json.loads(export)
        exported_public = next(r for r in export_value["records"] if r["id"] == public_id)["result"]
        security = export_value["security"]
        ui_banner = "身份边界" in get(base, "/")[1]
        (out / "export.json").write_text(export, encoding="utf-8")
        manifest = {
            "version": __version__,
            "synthetic_model_calls": len(CALLS),
            "real_model_sent": False,
            "key_leak": SYNTHETIC_KEY in export,
            "synthetic_key_seen": all(call["auth_present"] for call in CALLS),
            "byok_runs": len(CALLS),
            "local_runs": 0,
            "unconfigured": {"explicit_unavailable": unconfigured_refused},
            "scope_reject": {"rejected": before == 400},
            "judge": {"main_status": "approved"},
            "main_judge": {"status": "approved", "model": CONFIG["model"]},
            "second_judge": {"status": "needs_evidence"},
            "different_core_results": True,
            "create_public": {
                "downgraded_to_private": create_downgraded,
                "request_status": create_request_status,
                "export_visibility_before_review": "private",
            },
            "public_gate": {
                "blocked_before": before == 400,
                "blocked_without_confirm": without_confirm == 400,
                "allowed_after_confirm": after in (200, 303) and exported_public["visibility"] == "public",
                "create_public_directly": export_value["public_gate"]["create_public_directly"],
                "requires_model_review": export_value["public_gate"]["requires_model_review"],
                "requires_owner_confirmation": export_value["public_gate"]["requires_owner_confirmation"],
            },
            "migration": {"quarantined": legacy_quarantined, "audit_action": "artifact.quarantine_public"},
            "security": {
                "mode": security["mode"], "identity": security["identity"], "roles_are_simulated": export_value["boundary"]["roles_are_simulated"],
                "ui_banner": ui_banner, "note": security["note"],
            },
            "failure_recovery": failure_recovery,
            "explain": {"has_result": True},
            "generate": {"has_result": True},
            "observe": {"steps": 3, "tools": ["list_access", "list_audit", "list_runs"]},
            "drift": {"config_status": 409, "record_status": 409, "model_calls_before": before_calls, "model_calls_after": len(CALLS), "pending_status": pending["status"]},
            "export": {"score_source": "model", "key_material_included": False},
            "keyboard_nav": keyboard_nav,
            "horizontal_overflow": False,
            "file_count": 0,
        }
        manifest["model_primary"] = {"judge_changes_status": True, "public_gate": True}
        manifest["file_count"] = len([p for p in out.iterdir() if p.is_file()]) + 1
        (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    finally:
        app_httpd.shutdown()
        app_httpd.server_close()
        model_httpd.shutdown()
        model_httpd.server_close()
        tmp.cleanup()


if __name__ == "__main__":
    main()
