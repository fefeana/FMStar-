import http.client
import json
import os
import socket
import subprocess
import sys
import time
import unittest


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FMStarStudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = _get_free_port()
        env = os.environ.copy()
        env["PORT"] = str(cls.port)
        env["FMSTAR_ENABLE_LOCAL_MEDIA_RENDER"] = "true"
        env.pop("OMNIROOT_BASE_URL", None)
        env.pop("OMNIROOT_API_KEY", None)
        env.pop("OMNIROOT_MODEL", None)
        env.pop("OMNIROOT_LOCAL_URL", None)
        env.pop("OMNIROUTE_BASE_URL", None)
        env.pop("OMNIROUTE_CLOUD_URL", None)
        env.pop("OMNIROUTE_API_KEY", None)
        env.pop("GEMINI_API_KEY", None)
        cls.proc = subprocess.Popen(
            [sys.executable, "server_3000.py"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        deadline = time.time() + 8.0
        while time.time() < deadline:
            if cls.proc.poll() is not None:
                raise RuntimeError("server_3000.py exited unexpectedly during test startup")
            try:
                conn = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=1)
                conn.request("GET", "/api/v1/health")
                resp = conn.getresponse()
                resp.read()
                conn.close()
                if resp.status == 200:
                    return
            except Exception:
                time.sleep(0.15)
        raise TimeoutError("Timed out waiting for server_3000.py to listen")

    @classmethod
    def tearDownClass(cls):
        if cls.proc:
            if cls.proc.poll() is None:
                cls.proc.terminate()
                try:
                    cls.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    cls.proc.kill()
                    cls.proc.wait(timeout=5)
            if cls.proc.stdout:
                cls.proc.stdout.close()
            if cls.proc.stderr:
                cls.proc.stderr.close()

    def test_global_post_body_limit_rejects_oversized_request_before_reading(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(
            "POST",
            "/api/v1/tasks",
            body=b"",
            headers={"Content-Length": str(8 * 1024 * 1024 + 1), "Content-Type": "application/json"},
        )
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        self.assertEqual(resp.status, 413)
        self.assertEqual(data.get("error"), "Payload too large")

    def test_health_endpoint(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/api/v1/health", headers={"Origin": "https://fefeana.github.io"})
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        allow_origin = resp.getheader("Access-Control-Allow-Origin")
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertEqual(data.get("status"), "ok")
        self.assertFalse(data.get("omniroute_configured"))
        self.assertEqual(allow_origin, "https://fefeana.github.io")

    def test_providers_endpoint_reports_readiness_without_secrets(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/api/v1/providers", headers={"Origin": "https://fefeana.github.io"})
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8")
        data = json.loads(raw)
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertTrue(data.get("ok"))
        self.assertIn("omniroute", [item["id"] for item in data.get("providers", [])])
        self.assertNotIn("API_KEY", raw)

    def test_models_endpoint_explains_missing_gateway_credentials(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/api/v1/models", headers={"Origin": "https://fefeana.github.io"})
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        self.assertEqual(resp.status, 503)
        self.assertEqual(data.get("status"), "provider_not_configured")
        self.assertEqual(data.get("models"), [])

    def test_omniroute_models_url_normalizes_completion_suffix_and_punctuation(self):
        import server_3000
        self.assertEqual(
            server_3000._omniroute_models_url("https://cloud.omniroute.online/v1/chat/completions."),
            "https://cloud.omniroute.online/v1/models",
        )

    def test_cors_options_for_github_pages(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(
            "OPTIONS",
            "/api/v1/studio/generate",
            headers={
                "Origin": "https://fefeana.github.io",
                "Access-Control-Request-Method": "POST",
            },
        )
        resp = conn.getresponse()
        resp.read()
        allow_origin = resp.getheader("Access-Control-Allow-Origin")
        conn.close()
        self.assertIn(resp.status, (200, 204))
        self.assertEqual(allow_origin, "https://fefeana.github.io")

    def test_cors_rejects_unlisted_hosted_subdomain(self):
        import server_3000
        from unittest.mock import patch

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ALLOWED_ORIGIN", None)
            self.assertEqual(
                server_3000.resolve_cors_origin("https://untrusted.onrender.com"),
                "",
            )
            self.assertEqual(
                server_3000.resolve_cors_origin("https://fefeana.github.io"),
                "https://fefeana.github.io",
            )

    def test_forwarded_ip_header_is_ignored_unless_proxy_trust_is_explicit(self):
        import server_3000
        from unittest.mock import patch

        handler = server_3000.FMStarHandler.__new__(server_3000.FMStarHandler)
        handler.headers = {"X-Forwarded-For": "198.51.100.99, 203.0.113.7"}
        handler.client_address = ("127.0.0.1", 12345)
        with patch.dict(os.environ, {"FMSTAR_TRUST_PROXY_HEADERS": "false"}):
            self.assertEqual(handler._get_client_ip(), "127.0.0.1")
        with patch.dict(os.environ, {"FMSTAR_TRUST_PROXY_HEADERS": "true"}):
            self.assertEqual(handler._get_client_ip(), "203.0.113.7")
        handler.headers = {"X-Forwarded-For": "not-an-ip"}
        with patch.dict(os.environ, {"FMSTAR_TRUST_PROXY_HEADERS": "true"}):
            self.assertEqual(handler._get_client_ip(), "127.0.0.1")

    def test_api_json_responses_include_security_headers(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/api/v1/health")
        resp = conn.getresponse()
        resp.read()
        self.assertEqual(resp.getheader("X-Content-Type-Options"), "nosniff")
        self.assertEqual(resp.getheader("X-Frame-Options"), "DENY")
        self.assertEqual(resp.getheader("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertIsNotNone(resp.getheader("Permissions-Policy"))
        conn.close()

    def test_main_generator_does_not_claim_generation_without_provider(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(
            "POST",
            "/api/generate",
            body=json.dumps({"prompt": "فيلم قصير عن الأمل", "tool": "فيديو", "mode": "فيديو"}),
            headers={"Content-Type": "application/json", "Origin": "https://fefeana.github.io"},
        )
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        self.assertEqual(resp.status, 503)
        self.assertFalse(data.get("ok"))
        self.assertEqual(data.get("status"), "provider_unavailable")

    def test_v1_generate_empty_prompt_returns_400(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(
            "POST",
            "/api/v1/studio/generate",
            body=json.dumps({"prompt": "   "}),
            headers={"Content-Type": "application/json", "Origin": "https://fefeana.github.io"},
        )
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        self.assertEqual(resp.status, 400)
        self.assertFalse(data.get("ok"))

    def test_v1_generate_and_tasks_require_high_entropy_capability(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        body = json.dumps({"prompt": "قصيدة قصيرة عن الفجر"})
        conn.request(
            "POST",
            "/api/v1/studio/generate",
            body=body,
            headers={"Content-Type": "application/json", "Origin": "https://fefeana.github.io"},
        )
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertTrue(data.get("ok"))
        task_id = data.get("task_id", "")
        self.assertGreaterEqual(len(task_id), 40)

        # A missing task ID must never disclose the global task queue.
        list_conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        list_conn.request("POST", "/api/v1/tasks", body="{}", headers={"Content-Type": "application/json"})
        list_resp = list_conn.getresponse()
        list_data = json.loads(list_resp.read().decode("utf-8"))
        list_conn.close()
        self.assertEqual(list_resp.status, 400)
        self.assertNotIn("tasks", list_data)

        get_conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        get_conn.request("GET", "/api/v1/tasks")
        get_resp = get_conn.getresponse()
        get_data = json.loads(get_resp.read().decode("utf-8"))
        get_conn.close()
        self.assertEqual(get_resp.status, 400)
        self.assertNotIn("tasks", get_data)

        conn2 = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn2.request(
            "POST",
            "/api/v1/tasks",
            body=json.dumps({"task_id": task_id}),
            headers={"Content-Type": "application/json"},
        )
        resp2 = conn2.getresponse()
        task_data = json.loads(resp2.read().decode("utf-8"))
        conn2.close()
        self.assertEqual(resp2.status, 200)
        self.assertTrue(task_data.get("ok"))
        self.assertEqual(task_data["task"]["id"], task_id)

        get_valid_conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        get_valid_conn.request("GET", "/api/v1/tasks?task_id=" + task_id)
        get_valid_resp = get_valid_conn.getresponse()
        get_valid_data = json.loads(get_valid_resp.read().decode("utf-8"))
        get_valid_conn.close()
        self.assertEqual(get_valid_resp.status, 200)
        self.assertEqual(get_valid_data["task"]["id"], task_id)

    def test_v1_reference_image_renders_verified_mp4(self):
        import shutil
        from pathlib import Path

        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("FFmpeg toolchain unavailable")

        image_data = (
            "data:image/png;base64,"
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/lWQAAAAASUVORK5CYII="
        )
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        conn.request(
            "POST",
            "/api/v1/studio/generate",
            body=json.dumps({"prompt": "مشهد سينمائي تجريبي", "mode": "فيديو", "reference_image": image_data}),
            headers={"Content-Type": "application/json", "Origin": "https://fefeana.github.io"},
        )
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertTrue(data.get("ok"))
        self.assertTrue(data.get("video_url", "").endswith(".mp4"))
        self.assertEqual(data.get("provider"), "ffmpeg-still-image-motion")

        media_conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        media_conn.request("GET", data["video_url"])
        media_resp = media_conn.getresponse()
        video_bytes = media_resp.read()
        media_conn.close()
        self.assertEqual(media_resp.status, 200)
        self.assertIn(b"ftyp", video_bytes[:32])

        output_path = Path("public/generated") / data["video_url"].rsplit("/", 1)[-1]
        output_path.unlink(missing_ok=True)

    def test_index_has_studio_engine_and_preview_helper(self):
        with open("index.html", "r", encoding="utf-8") as f:
            html = f.read()
        self.assertIn("fmstarStudioEngine", html)
        self.assertIn("fmstarGenerateAndPreview", html)
        self.assertIn("/api/v1/studio/generate", html)

    def test_omniroute_v1_base_url_does_not_double_v1(self):
        import http.server
        import threading

        seen_paths = []
        seen_payloads = []

        class MockOmniRoute(http.server.BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_POST(self):
                seen_paths.append(self.path)
                length = int(self.headers.get("Content-Length", 0))
                seen_payloads.append(json.loads(self.rfile.read(length).decode("utf-8")))
                if self.path == "/v1/chat/completions":
                    body = json.dumps({
                        "model": "mock-omni",
                        "choices": [{"message": {"content": "معاينة حية من OmniRoute"}}]
                    }).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

        mock_srv = http.server.HTTPServer(("127.0.0.1", 0), MockOmniRoute)
        mock_port = mock_srv.server_address[1]
        mock_thread = threading.Thread(target=mock_srv.serve_forever, daemon=True)
        mock_thread.start()

        env = os.environ.copy()
        test_port = _get_free_port()
        env["PORT"] = str(test_port)
        env.pop("OMNIROUTE_BASE_URL", None)
        env.pop("OMNIROUTE_CLOUD_URL", None)
        env.pop("OMNIROUTE_API_KEY", None)
        env["OMNIROOT_BASE_URL"] = f"http://127.0.0.1:{mock_port}/v1"
        env["OMNIROOT_API_KEY"] = "test-omni-key"
        env["OMNIROOT_MODEL"] = "mock-omni"
        proc = subprocess.Popen(
            [sys.executable, "server_3000.py"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        try:
            deadline = time.time() + 6.0
            ready = False
            while time.time() < deadline:
                try:
                    c = http.client.HTTPConnection("127.0.0.1", test_port, timeout=1)
                    c.request("GET", "/api/v1/health")
                    r = c.getresponse()
                    r.read()
                    c.close()
                    if r.status == 200:
                        ready = True
                        break
                except Exception:
                    time.sleep(0.1)
            self.assertTrue(ready)

            conn = http.client.HTTPConnection("127.0.0.1", test_port, timeout=5)
            conn.request(
                "POST",
                "/api/v1/studio/generate",
                body=json.dumps({"prompt": "اختبار", "mode": "فيديو", "tool": "فيديو"}),
                headers={"Content-Type": "application/json"},
            )
            resp = conn.getresponse()
            data = json.loads(resp.read().decode("utf-8"))
            conn.close()
            self.assertEqual(resp.status, 200)
            self.assertTrue(data.get("ok"))
            self.assertEqual(data.get("provider"), "omniroute")
            self.assertEqual(data.get("preview"), "معاينة حية من OmniRoute")
            self.assertEqual(seen_payloads[0].get("model"), "mock-omni")
            self.assertIn("حزمة إنتاج فيديو", seen_payloads[0]["messages"][0]["content"])

            # Verify the mobile/global-studio chat endpoint reaches the configured
            # provider bridge for every selectable agent, not only the v1 generator.
            for selected_agent in ("gemini", "chatgpt", "claude"):
                chat_conn = http.client.HTTPConnection("127.0.0.1", test_port, timeout=10)
                chat_conn.request(
                    "POST",
                    "/api/agent/chat",
                    body=json.dumps({
                        "actor": "CI",
                        "agent": selected_agent,
                        "prompt": "Reply with READY",
                    }),
                    headers={"Content-Type": "application/json"},
                )
                chat_resp = chat_conn.getresponse()
                chat_data = json.loads(chat_resp.read().decode("utf-8"))
                chat_conn.close()
                self.assertEqual(chat_resp.status, 200)
                self.assertTrue(chat_data.get("agent_result", {}).get("ok"))
                self.assertEqual(chat_data["agent_result"].get("provider"), "omniroute")
                self.assertEqual(chat_data["agent_result"].get("agent"), selected_agent)
                self.assertEqual(chat_data["agent_result"].get("preview"), "معاينة حية من OmniRoute")

            self.assertEqual(seen_paths, ["/v1/chat/completions"] * 4)
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()
            mock_srv.shutdown()
            mock_srv.server_close()

    def test_render_backend_server_runtime_and_agent_chat(self):
        backend_port = _get_free_port()
        env = os.environ.copy()
        env["PORT"] = str(backend_port)
        for key in ("OMNIROOT_BASE_URL", "OMNIROOT_API_KEY", "OMNIROOT_MODEL", "OMNIROOT_LOCAL_URL",
                    "OMNIROUTE_BASE_URL", "OMNIROUTE_CLOUD_URL", "OMNIROUTE_API_KEY",
                    "GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
            env.pop(key, None)
        proc = subprocess.Popen(
            [sys.executable, "backend/server_3000.py"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        try:
            deadline = time.time() + 8.0
            ready = False
            while time.time() < deadline:
                if proc.poll() is not None:
                    self.fail("backend/server_3000.py exited unexpectedly")
                try:
                    conn = http.client.HTTPConnection("127.0.0.1", backend_port, timeout=1)
                    conn.request("GET", "/api/v1/health")
                    resp = conn.getresponse()
                    body = json.loads(resp.read().decode("utf-8"))
                    conn.close()
                    if resp.status == 200 and body.get("status") == "ok":
                        ready = True
                        break
                except Exception:
                    time.sleep(0.15)
            self.assertTrue(ready, "Render backend server did not become healthy")

            status_conn = http.client.HTTPConnection("127.0.0.1", backend_port, timeout=5)
            status_conn.request("GET", "/api/v1/bridge/status")
            status_resp = status_conn.getresponse()
            status_data = json.loads(status_resp.read().decode("utf-8"))
            status_conn.close()
            self.assertEqual(status_resp.status, 200)
            self.assertEqual(status_data.get("status"), "ok")
            self.assertIn("providers", status_data.get("mcp", {}))
            self.assertIn("munsit", status_data["mcp"]["providers"])
            self.assertFalse(status_data["mcp"]["providers"]["munsit"]["configured"])

            chat_conn = http.client.HTTPConnection("127.0.0.1", backend_port, timeout=10)
            chat_conn.request(
                "POST",
                "/api/agent/chat",
                body=json.dumps({"actor": "CI", "agent": "gemini", "prompt": "Reply with READY"}),
                headers={"Content-Type": "application/json"},
            )
            chat_resp = chat_conn.getresponse()
            chat_data = json.loads(chat_resp.read().decode("utf-8"))
            chat_conn.close()
            self.assertEqual(chat_resp.status, 200)
            self.assertTrue(chat_data.get("agent_result", {}).get("ok"))
            self.assertTrue(chat_data["agent_result"].get("degraded"))
            self.assertEqual(chat_data["agent_result"].get("provider"), "studio-local")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()

    def test_bridge_status_and_audit_endpoints(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/api/v1/bridge/status")
        resp = conn.getresponse()
        status_data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertEqual(status_data.get("status"), "ok")
        self.assertEqual(status_data["bridge"]["providers"], ["gemini", "chatgpt", "claude"])

        conn2 = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn2.request("GET", "/api/v1/bridge/audit")
        resp2 = conn2.getresponse()
        audit_data = json.loads(resp2.read().decode("utf-8"))
        conn2.close()
        self.assertEqual(resp2.status, 200)
        self.assertTrue(audit_data.get("ok"))
        self.assertEqual(audit_data["syntax"].get("server_3000.py"), "ok")
        self.assertEqual(audit_data["syntax"].get("backend/server_3000.py"), "ok")

    def test_bridge_run_all_agents_resilient_fallback(self):
        for agent in ("auto", "claude", "gemini", "chatgpt"):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            conn.request(
                "POST",
                "/api/v1/bridge/run",
                body=json.dumps({"prompt": "اختبار جسر الوكلاء", "agent": agent}),
                headers={"Content-Type": "application/json"},
            )
            resp = conn.getresponse()
            data = json.loads(resp.read().decode("utf-8"))
            conn.close()
            self.assertEqual(resp.status, 200)
            self.assertTrue(data.get("ok"))
            self.assertTrue(data.get("degraded"))
            self.assertEqual(data.get("provider"), "studio-local")
            self.assertEqual(data.get("agent"), agent)

    def test_malformed_json_and_path_traversal_hardening(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(
            "POST",
            "/api/v1/bridge/run",
            body=b"{not-valid-json",
            headers={"Content-Type": "application/json"},
        )
        resp = conn.getresponse()
        err_data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        self.assertEqual(resp.status, 400)
        self.assertFalse(err_data.get("ok"))

        import io
        import zipfile
        conn2 = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn2.request(
            "POST",
            "/api/creations/batch-download",
            body=json.dumps(["../../etc/passwd"]),
            headers={"Content-Type": "application/json"},
        )
        resp2 = conn2.getresponse()
        zip_bytes = resp2.read()
        conn2.close()
        self.assertEqual(resp2.status, 200)
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            names = zf.namelist()
            self.assertEqual(names, ["passwd"])
            content = zf.read("passwd").decode("utf-8", errors="ignore")
            self.assertIn("Archived", content)
            self.assertNotIn("root:x:0:0", content)

        conn3 = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn3.request(
            "POST",
            "/api/creations/export-pdf",
            body=json.dumps({"title": "Test PDF", "text": "Hello FMStar Studio"}),
            headers={"Content-Type": "application/json"},
        )
        resp3 = conn3.getresponse()
        pdf_bytes = resp3.read()
        conn3.close()
        self.assertEqual(resp3.status, 200)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
        self.assertTrue(pdf_bytes.endswith(b"%%EOF"))

    def test_ai_bridge_cli_direct_invocation(self):
        proc = subprocess.run(
            [sys.executable, "scripts/ai_bridge.py", "--health"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0)
        health = json.loads(proc.stdout)
        self.assertEqual(health.get("status"), "ok")
        self.assertEqual(health.get("mode"), "cli-anything-free-bridge")

        proc_run = subprocess.run(
            [sys.executable, "scripts/ai_bridge.py", "--run", "مقطع قصير", "--agent", "claude"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc_run.returncode, 0)
        run_out = json.loads(proc_run.stdout)
        self.assertTrue(run_out.get("ok"))
        self.assertEqual(run_out.get("agent"), "claude")

    def test_index_has_agent_selector_and_no_double_bind(self):
        with open("index.html", "r", encoding="utf-8") as f:
            html = f.read()
        self.assertIn("fmstar-agent-select", html)
        self.assertIn("/api/v1/bridge/run", html)
        self.assertIn('btn.id === "generateBtn"', html)
        self.assertIn("!data.degraded", html)

    def test_cli_anything_auto_memory_bridge_and_workflow(self):
        import tempfile
        with open(".github/workflows/fmstar-auto-memory.yml", "r", encoding="utf-8") as wf:
            yml_text = wf.read()
        self.assertIn("concurrency:", yml_text)
        self.assertNotIn("\t", yml_text)
        self.assertIn('node-version: "22"', yml_text)
        self.assertIn("[skip ci]", yml_text)

        script_path = os.path.abspath("scripts/cli_anything_bridge.py")
        with tempfile.TemporaryDirectory() as tmpdir:
            proc = subprocess.run(
                [sys.executable, script_path, "--note", "اختبار الذاكرة السحابية", "--commit", "abc1234"],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(proc.returncode, 0)
            state_path = os.path.join(tmpdir, "memory", "state.json")
            md_path = os.path.join(tmpdir, "memory", "FMSTAR_UNIFIED_MEMORY.md")
            self.assertTrue(os.path.isfile(state_path))
            self.assertTrue(os.path.isfile(md_path))
            with open(state_path, "r", encoding="utf-8") as sf:
                state_data = json.load(sf)
            self.assertEqual(state_data.get("commit"), "abc1234")
            self.assertEqual(state_data.get("note"), "اختبار الذاكرة السحابية")
            with open(md_path, "r", encoding="utf-8") as mf:
                md_text = mf.read()
            self.assertIn("اختبار الذاكرة السحابية", md_text)

    def test_gzip_compression_on_large_json_response(self):
        import gzip
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/api/v1/bridge/audit", headers={"Accept-Encoding": "gzip"})
        resp = conn.getresponse()
        raw = resp.read()
        content_enc = resp.getheader("Content-Encoding")
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertEqual(content_enc, "gzip")
        data = json.loads(gzip.decompress(raw).decode("utf-8"))
        self.assertTrue(data.get("ok"))

    def test_pqc_bundle_agent_memory_and_agent_endpoints(self):
        import tempfile
        import agent_memory as am
        import pqc_crypto

        bundle = pqc_crypto.build_signed_agent_bundle("FMStar build verification", actor="Reviewer")
        self.assertTrue(bundle.get("protected"))
        self.assertTrue(bundle.get("verified"))
        self.assertEqual(bundle.get("actor"), "Reviewer")

        with tempfile.TemporaryDirectory() as tmpdir:
            orig_files = dict(am.MEMORY_FILES)
            try:
                am.MEMORY_FILES["claude_mem_store"] = os.path.join(tmpdir, "claude_mem_store.json")
                am.MEMORY_FILES["conversation_log"] = os.path.join(tmpdir, "conversation-log.md")

                am.record_mem_observation("build_note", "Entry one", actor="Collaborator")
                am.record_mem_observation("build_note", "Entry one", actor="Collaborator")
                am.record_mem_observation("build_note", "Entry two", actor="FMStar")

                recalled = am.recall_claude_mem()
                self.assertTrue(recalled.get("recalled"))
                self.assertEqual(recalled.get("count"), 3)

                compacted = am.compact_memory_log(max_entries=10)
                self.assertTrue(compacted.get("compacted"))
                self.assertEqual(compacted.get("removed_duplicates"), 1)
                self.assertEqual(compacted.get("after_entries"), 2)

                import cli_anything_bridge as cab
                import server_3000
                self.assertEqual(len(cab.list_cli_agents()), 3)
                for ag in ("gemini", "chatgpt", "claude-code"):
                    cli_out = server_3000.run_cli_anything_agent(ag, "بناء وتنسيق وحدة استوديو FMStar", actor="FMStar")
                    self.assertTrue(cli_out.get("ok"))
                    self.assertEqual(cli_out.get("mode"), "bridge_safe_ready")

                pipe = server_3000.run_protected_agent_pipeline("verify pqc pipeline", actor="Tester")
                self.assertTrue(pipe.get("ok"))
                self.assertTrue(pipe.get("pqc_bundle", {}).get("verified"))
                self.assertTrue(pipe.get("claude_mem", {}).get("recalled"))

                conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
                conn.request("GET", "/api/agent/status?task=pqc-status")
                status_resp = conn.getresponse()
                status_body = status_resp.read()
                conn.close()
                self.assertEqual(status_resp.status, 200)
                status_json = json.loads(status_body.decode("utf-8"))
                self.assertTrue(status_json.get("ok"))
                self.assertEqual(status_json.get("cli_anything", {}).get("task"), "pqc-status")

                conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
                conn.request(
                    "POST",
                    "/api/agent/chat",
                    body=json.dumps({"actor": "Tester", "prompt": ""}),
                    headers={"Content-Type": "application/json"},
                )
                chat_resp = conn.getresponse()
                chat_body = chat_resp.read()
                conn.close()
                self.assertEqual(chat_resp.status, 200)
                chat_json = json.loads(chat_body.decode("utf-8"))
                self.assertTrue(chat_json.get("ok"))
                self.assertTrue(chat_json.get("pipeline", {}).get("pqc_bundle", {}).get("verified"))
                self.assertTrue(chat_json.get("pipeline", {}).get("claude_mem", {}).get("recalled"))
                self.assertIn("agent_result", chat_json)
                self.assertFalse(chat_json["agent_result"].get("ok"))
                
                live_conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
                live_conn.request(
                    "POST",
                    "/api/agent/chat",
                    body=json.dumps({"actor": "Tester", "agent": "gemini", "prompt": "Reply with the word READY"}),
                    headers={"Content-Type": "application/json"},
                )
                live_resp = live_conn.getresponse()
                live_body = json.loads(live_resp.read().decode("utf-8"))
                live_conn.close()
                self.assertEqual(live_resp.status, 200)
                self.assertTrue(live_body.get("ok"))
                self.assertTrue(live_body.get("agent_result", {}).get("ok"))
                self.assertTrue(live_body["agent_result"].get("provider"))
                self.assertTrue(live_body["agent_result"].get("preview"))
            finally:
                am.MEMORY_FILES.clear()
                am.MEMORY_FILES.update(orig_files)


if __name__ == "__main__":
    unittest.main()

    def test_primary_ui_uses_real_v1_gateway_and_rejects_degraded_output(self):
        with open("index.html", "r", encoding="utf-8") as f:
            html = f.read()
        self.assertIn('const SECURE_GENERATE_API = window.fmstarApiUrl("/api/v1/studio/generate");', html)
        self.assertNotIn('const SECURE_GENERATE_API = window.fmstarApiUrl("/api/generate");', html)
        self.assertIn("data.preview || data.result || data.lyrics", html)
        self.assertIn("data.degraded", html)
        self.assertIn('maxlength="4000"', html)

    def test_video_and_poetry_use_distinct_real_gateway_prompts(self):
        from unittest.mock import patch
        import server_3000

        fake_result = {
            "ok": True,
            "degraded": False,
            "provider": "test-provider",
            "preview": "نص تجريبي للاختبار",
        }
        with patch.object(server_3000, "_omniroute_chat", return_value=fake_result) as mocked:
            status, payload = server_3000.handle_fmstar_v1_post(
                None, "/api/v1/studio/generate",
                {"prompt": "قصة عن طفل شجاع", "mode": "فيديو"}
            )
            self.assertEqual(status, 200)
            self.assertTrue(payload["ok"])
            self.assertIn("مخرج ومنتج فيديو", mocked.call_args.kwargs["system_text"])

        with patch.object(server_3000, "_omniroute_chat", return_value=fake_result) as mocked:
            status, payload = server_3000.handle_fmstar_v1_post(
                None, "/api/v1/studio/generate",
                {"prompt": "قصيدة عن البحر", "mode": "قصيدة"}
            )
            self.assertEqual(status, 200)
            self.assertTrue(payload["ok"])
            self.assertIn("شاعر عربي محترف", mocked.call_args.kwargs["system_text"])

    def test_legacy_poetry_page_no_longer_returns_a_static_mock(self):
        with open("frontend/src/app/poetry/page.tsx", "r", encoding="utf-8") as f:
            source = f.read()
        self.assertIn("/api/v1/studio/generate", source)
        self.assertIn("mode: 'قصيدة'", source)
        self.assertIn("data.degraded", source)
        self.assertNotIn("setTimeout(", source)
        self.assertNotIn("يا فخر إف إم ستار", source)

