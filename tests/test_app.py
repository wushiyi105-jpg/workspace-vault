import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar
from urllib.parse import urlencode

from app import ai, domain, server
from app.store import Store, StoreConflict


def base_form(**overrides):
    form = {
        "project": "Q4 客户研究", "owner": "shiyi", "members": "alice:admin\nbob:viewer",
        "actor": "alice", "artifact": "访谈摘要.md", "artifact_type": "访谈摘要",
        "source": "2026-12-05 访谈录音", "visibility": "private",
    }
    form.update(overrides)
    return form


class DomainTest(unittest.TestCase):
    def test_viewer_cannot_add_artifact(self):
        with self.assertRaises(ValueError):
            domain.create(base_form(actor="bob", members="bob:viewer"))

    def test_private_access_limited(self):
        result = domain.create(base_form())
        self.assertEqual(result["access"], ["alice", "shiyi"])

    def test_editor_cannot_create_project_visible(self):
        with self.assertRaises(ValueError):
            domain.create(base_form(actor="eve", members="eve:editor", visibility="project"))

    def test_admin_cannot_public_share(self):
        created = domain.create(base_form())
        record = {"result": created}
        with self.assertRaises(ValueError):
            domain.act(record, "share", {"actor": "alice", "note": "public"})

    def test_public_share_requires_approval(self):
        created = domain.create(base_form())
        record = {"result": created}
        with self.assertRaises(ValueError):
            domain.act(record, "share", {"actor": "shiyi", "visibility": "public", "confirm_public": domain.PUBLIC_CONFIRM})
        approved = dict(created)
        approved["approval"] = {"status": "approved"}
        shared = domain.act({"result": approved}, "share", {"actor": "shiyi", "visibility": "public", "confirm_public": domain.PUBLIC_CONFIRM})
        self.assertEqual(shared["visibility"], "public")
        self.assertIn("external", shared["access"])
        self.assertEqual(shared["public_confirmed"]["via"], "owner-confirm")

    def test_public_share_needs_owner_confirmation(self):
        created = domain.create(base_form())
        approved = dict(created)
        approved["approval"] = {"status": "approved"}
        with self.assertRaisesRegex(ValueError, "勾选显式确认"):
            domain.act({"result": approved}, "share", {"actor": "shiyi", "visibility": "public"})

    def test_create_public_is_only_a_request(self):
        created = domain.create(base_form(actor="shiyi", visibility="public"))
        self.assertEqual(created["visibility"], "private")
        self.assertEqual(created["public_request"]["status"], "pending_review")
        self.assertNotIn("external", created["access"])

    def test_admin_cannot_register_public_request(self):
        with self.assertRaises(ValueError):
            domain.create(base_form(actor="alice", visibility="public"))

    def test_judge_downgrade_revokes_public(self):
        created = domain.create(base_form(actor="shiyi", visibility="public"))
        approved = domain.apply_judge(created, {"verdict": "approved", "risk": "low", "rationale": "ok", "missing": [], "confidence": 0.9, "findings": [{"item": "来源", "finding": "有录音"}]}, "m")
        shared = domain.act({"result": approved}, "share", {"actor": "shiyi", "visibility": "public", "confirm_public": domain.PUBLIC_CONFIRM})
        blocked = domain.apply_judge(shared, {"verdict": "blocked", "risk": "high", "rationale": "来源失效", "missing": [], "confidence": 0.95, "findings": [{"item": "来源", "finding": "录音缺失"}]}, "m")
        self.assertEqual(blocked["visibility"], "private")
        self.assertNotIn("external", blocked["access"])
        self.assertEqual(blocked["status"], "blocked")
        self.assertIsNone(blocked["public_confirmed"])

    def test_duplicate_owner_member_rejected(self):
        with self.assertRaises(ValueError):
            domain.create(base_form(members="shiyi:viewer"))


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "app.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_optimistic_version_and_pending_atomic(self):
        created = domain.create(base_form())
        record = self.store.save(domain.KIND, base_form(), created)
        updated = dict(created)
        updated["status"] = "approved"
        self.store.update_result(record["id"], updated, expected_version=0)
        with self.assertRaises(StoreConflict):
            self.store.update_result(record["id"], updated, expected_version=0)

    def test_finished_token_cannot_reuse(self):
        record = self.store.save(domain.KIND, base_form(), domain.create(base_form()))
        token = self.store.create_pending(record["id"], "judge", "shiyi", record["version"], 1)
        result = dict(record["result"])
        result["status"] = "approved"
        self.store.finish_pending(token, result, {"detail": {}})
        with self.assertRaises(StoreConflict):
            self.store.finish_pending(token, result, {"detail": {}})

    def test_legacy_unreviewed_public_is_quarantined(self):
        legacy = dict(domain.create(base_form()))
        legacy["visibility"] = "public"
        legacy["access"] = domain.access_for(legacy["roles"], "public")
        record = self.store.save(domain.KIND, base_form(), legacy)
        reopened = Store(Path(self.tmp.name) / "app.db")
        migrated = reopened.get(record["id"])
        self.assertEqual(migrated["result"]["visibility"], "private")
        self.assertEqual(migrated["result"]["status"], "quarantined")
        self.assertEqual(migrated["result"]["quarantine"]["from"], "public")
        self.assertNotIn("external", migrated["result"]["access"])
        actions = [a["action"] for a in reopened.list_audit()]
        self.assertIn("artifact.quarantine_public", actions)

    def test_approved_public_is_kept_and_marked(self):
        approved = dict(domain.create(base_form()))
        approved["visibility"] = "public"
        approved["approval"] = {"status": "approved"}
        record = self.store.save(domain.KIND, base_form(), approved)
        reopened = Store(Path(self.tmp.name) / "app.db")
        kept = reopened.get(record["id"])
        self.assertEqual(kept["result"]["visibility"], "public")
        self.assertEqual(kept["result"]["public_confirmed"]["via"], "migration-approved")


class ParseTest(unittest.TestCase):
    def test_judge_rejects_nan_confidence(self):
        text = json.dumps({"verdict": "approved", "risk": "low", "rationale": "ok", "confidence": float("nan"), "findings": [{"item": "来源", "finding": "有录音"}], "missing": []})
        with self.assertRaises(ai.AIError):
            ai.parse_output("judge", text)

    def test_judge_parses_structured_findings(self):
        text = json.dumps({"verdict": "needs_evidence", "risk": "medium", "rationale": "来源可以进一步补充", "confidence": 0.7, "findings": [{"item": "来源", "finding": "只有录音"}], "missing": ["转写稿"]}, ensure_ascii=False)
        parsed = ai.parse_output("judge", text)
        self.assertEqual(parsed["verdict"], "needs_evidence")
        self.assertEqual(parsed["missing"], ["转写稿"])


class HTTPTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.httpd = server.build_server(0, db=Path(self.tmp.name) / "http.db")
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def test_multipage_flow_and_export_has_no_key(self):
        home = urllib.request.urlopen(self.base + "/", timeout=5).read().decode("utf-8")
        self.assertIn("资料有来源", home)
        settings_request = urllib.request.Request(self.base + "/settings/model", data=urlencode({"base_url": "http://127.0.0.1:9", "model": "synthetic", "api_key": "http-test-secret", "max_output_tokens": "800", "timeout_seconds": "10", "budget_calls": "40", "actor": "shiyi"}).encode("utf-8"), method="POST")
        try:
            with urllib.request.urlopen(settings_request, timeout=5) as response:
                self.assertIn("/settings", response.url)
        except urllib.error.HTTPError as exc:
            self.fail(exc.read().decode("utf-8"))
        request = urllib.request.Request(self.base + "/create", data=urlencode(base_form()).encode("utf-8"), method="POST")
        with urllib.request.urlopen(request, timeout=5) as response:
            body = response.read().decode("utf-8")
            self.assertIn("/artifact/", response.url)
        self.assertIn("四项模型能力", body)
        settings = urllib.request.urlopen(self.base + "/settings", timeout=5).read().decode("utf-8")
        self.assertIn("BYOK 配置", settings)
        self.assertNotIn("http-test-secret", settings)
        export = urllib.request.urlopen(self.base + "/api/export", timeout=5).read().decode("utf-8")
        self.assertNotIn("synthetic-secret-key", export)
        self.assertIn('"key_material_included": false', export)
        health = urllib.request.urlopen(self.base + "/health", timeout=5).read().decode("utf-8")
        self.assertIn('"version": "0.2.1"', health)
        self.assertIn('"security_model": "single_user_local"', health)

    def _post(self, path, data, expect=(200, 303)):
        request = urllib.request.Request(self.base + path, data=urlencode(data).encode("utf-8"), method="POST")
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                if response.status not in expect:
                    self.fail(f"{path} -> {response.status}")
                return response.status, response.read().decode("utf-8"), response.url
        except urllib.error.HTTPError as exc:
            if exc.code not in expect:
                self.fail(f"{path} -> {exc.code}: {exc.read().decode('utf-8')[:400]}")
            return exc.code, exc.read().decode("utf-8"), ""

    def test_create_public_is_request_only_and_follows_gate(self):
        _status, html, url = self._post("/create", base_form(actor="shiyi", visibility="public"), expect=(200, 303))
        self.assertIn("/artifact/", url)
        self.assertIn("已登记待公开申请", html)
        artifact_id = url.split("/artifact/")[1].split("?")[0]
        export = json.loads(urllib.request.urlopen(self.base + "/api/export", timeout=5).read().decode("utf-8"))
        record = next(r for r in export["records"] if r["id"] == artifact_id)
        self.assertEqual(record["result"]["visibility"], "private")
        self.assertEqual(record["result"]["public_request"]["status"], "pending_review")
        self.assertNotIn("external", record["result"]["access"])
        self.assertEqual(export["security"]["mode"], "single_user_local")
        self.assertEqual(export["security"]["identity"], "none")
        self.assertTrue(export["boundary"]["roles_are_simulated"])
        self.assertFalse(export["public_gate"]["create_public_directly"])

        # 未配置模型：真实 HTTP 明确拒绝，不产生本地冒充结果。
        self._post(f"/artifact/{artifact_id}/model/preview", {"capability": "judge", "actor": "shiyi"}, expect=(400,))
        # 未审核 + 显式确认也不能公开。
        self._post(f"/artifact/{artifact_id}/share", {"actor": "shiyi", "visibility": "public", "confirm_public": domain.PUBLIC_CONFIRM}, expect=(400,))

        stored = server.STORE.get(artifact_id)
        approved = dict(stored["result"])
        approved["approval"] = {"status": "approved"}
        server.STORE.update_result(artifact_id, approved, expected_version=stored["version"])
        # 已 approved 但没勾选确认，仍然拒绝。
        self._post(f"/artifact/{artifact_id}/share", {"actor": "shiyi", "visibility": "public"}, expect=(400,))
        _, body, url = self._post(f"/artifact/{artifact_id}/share", {"actor": "shiyi", "visibility": "public", "confirm_public": domain.PUBLIC_CONFIRM})
        self.assertIn("/artifact/", url)
        self.assertIn("共享范围已更新", body)
        export = json.loads(urllib.request.urlopen(self.base + "/api/export", timeout=5).read().decode("utf-8"))
        record = next(r for r in export["records"] if r["id"] == artifact_id)
        self.assertEqual(record["result"]["visibility"], "public")
        self.assertIn("external", record["result"]["access"])

        # 模型改判 blocked：public 自动撤回 private。
        current = server.STORE.get(artifact_id)
        blocked = domain.apply_judge(current["result"], {"verdict": "blocked", "risk": "high", "rationale": "来源失效", "missing": [], "confidence": 0.9, "findings": [{"item": "来源", "finding": "录音缺失"}]}, "synthetic")
        server.STORE.update_result(artifact_id, blocked, expected_version=current["version"])
        export = json.loads(urllib.request.urlopen(self.base + "/api/export", timeout=5).read().decode("utf-8"))
        record = next(r for r in export["records"] if r["id"] == artifact_id)
        self.assertEqual(record["result"]["visibility"], "private")
        self.assertNotIn("external", record["result"]["access"])
        self.assertEqual(record["result"]["public_revoked"]["reason"], "judge:blocked")


class SyntheticModel(BaseHTTPRequestHandler):
    calls: ClassVar[list] = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        auth = self.headers.get("Authorization", "")
        SyntheticModel.calls.append({"auth": auth, "payload": payload})
        system = payload["messages"][0]["content"]
        user = json.loads(payload["messages"][1]["content"])
        if "能力：judge" in system:
            content = {"verdict": "approved", "risk": "low", "rationale": "来源完整，范围与成员匹配", "confidence": 0.88, "findings": [{"item": "来源", "finding": "有访谈录音"}], "missing": []}
        elif "能力：observe" in system:
            count = len(user.get("history", []))
            if count == 0:
                content = {"action": "list_access", "reason": "先看访问范围"}
            elif count == 1:
                content = {"action": "list_audit", "reason": "再查操作记录"}
            elif count == 2:
                content = {"action": "list_runs", "reason": "最后看模型运行"}
            else:
                content = {"action": "finish", "reason": "已足够", "summary": "访问范围与审计一致，模型运行均成功"}
        elif "能力：explain" in system:
            content = {"title": "当前共享范围", "body": "仅项目成员可见", "citations": ["权限矩阵"], "uncertainties": []}
        else:
            content = {"title": "Q4 资料共享简报", "body": "本周完成访谈摘要，建议在项目内共享。", "audience": ["项目组"], "editable": True}
        raw = json.dumps({"model": "synthetic-model", "choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}], "usage": {"prompt_tokens": 120, "completion_tokens": 45}}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        return


class InvalidModel(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        raw = json.dumps({"model": "synthetic-model", "choices": [{"message": {"content": "这不是 JSON"}}]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        return


class AITest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "app.db")
        SyntheticModel.calls = []
        self.model_server = ThreadingHTTPServer(("127.0.0.1", 0), SyntheticModel)
        threading.Thread(target=self.model_server.serve_forever, daemon=True).start()
        self.record = self.store.save(domain.KIND, base_form(), domain.create(base_form()))
        ai.save_settings(self.store, {"base_url": f"http://127.0.0.1:{self.model_server.server_port}", "model": "synthetic-model", "api_key": "synthetic-secret-key", "max_output_tokens": "800", "timeout_seconds": "10", "budget_calls": "40", "actor": "shiyi"})

    def tearDown(self):
        self.model_server.shutdown()
        self.model_server.server_close()
        self.tmp.cleanup()

    def test_judge_changes_core_status_and_uses_synthetic_http(self):
        preview = ai.preview(self.store, self.record, "judge", "shiyi", self.store.list(domain.KIND))
        self.assertNotIn("synthetic-secret-key", json.dumps(preview, ensure_ascii=False))
        final = ai.confirm(self.store, preview["token"], "shiyi", self.store.list(domain.KIND))
        self.assertEqual(final["result"]["status"], "approved")
        self.assertEqual(final["result"]["approval"]["model"], "synthetic-model")
        self.assertEqual(len(SyntheticModel.calls), 1)
        self.assertEqual(SyntheticModel.calls[0]["auth"], "Bearer synthetic-secret-key")
        self.assertEqual(len(self.store.list_runs(self.record["id"])), 1)

    def test_observe_executes_three_tools_then_finishes(self):
        preview = ai.preview(self.store, self.record, "observe", "shiyi", self.store.list(domain.KIND))
        final = ai.confirm(self.store, preview["token"], "shiyi", self.store.list(domain.KIND))
        self.assertEqual([s["tool"] for s in final["result"]["observation"]["steps"]], ["list_access", "list_audit", "list_runs"])
        self.assertEqual(len(SyntheticModel.calls), 4)

    def test_unconfigured_is_explicit(self):
        store = Store(Path(self.tmp.name) / "unconfigured.db")
        record = store.save(domain.KIND, base_form(), domain.create(base_form()))
        with self.assertRaisesRegex(ai.AIError, "模型评分不可用"):
            ai.preview(store, record, "judge", "shiyi", store.list(domain.KIND))

    def test_model_failure_marks_pending_failed_and_keeps_record(self):
        broken = ThreadingHTTPServer(("127.0.0.1", 0), InvalidModel)
        threading.Thread(target=broken.serve_forever, daemon=True).start()
        try:
            ai.save_settings(self.store, {"base_url": f"http://127.0.0.1:{broken.server_port}", "model": "synthetic-model", "api_key": "", "max_output_tokens": "800", "timeout_seconds": "10", "budget_calls": "40", "actor": "shiyi"})
            preview = ai.preview(self.store, self.record, "judge", "shiyi", self.store.list(domain.KIND))
            with self.assertRaises(ai.AIError):
                ai.confirm(self.store, preview["token"], "shiyi", self.store.list(domain.KIND))
            pending = self.store.get_pending(preview["token"])
            self.assertEqual(pending["status"], "failed")
            fresh = self.store.get(self.record["id"])
            self.assertEqual(fresh["version"], self.record["version"])
            self.assertEqual(fresh["result"]["status"], "draft")
            self.assertEqual(self.store.list_runs(self.record["id"])[0]["status"], "failed")
        finally:
            broken.shutdown()
            broken.server_close()


if __name__ == "__main__":
    unittest.main()
