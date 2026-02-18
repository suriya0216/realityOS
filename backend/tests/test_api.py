import base64
import json
import os
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

_TMP_DIR = tempfile.mkdtemp(prefix="realityos-tests-")
_DB_PATH = Path(_TMP_DIR) / "runtime.db"

os.environ["SIMULATION_MODE"] = "true"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_DB_PATH.as_posix()}"
os.environ["ADMIN_PASSWORD"] = "realityos-admin"
os.environ["AUTH_JWT_SECRET"] = "test-secret-key-1234567890-abcdef"
os.environ["AUTH_JWT_ACTIVE_KID"] = "test-primary"
os.environ["AUTH_JWT_PREVIOUS_SECRETS"] = ""
os.environ["RATE_LIMIT_REQUESTS_PER_MINUTE"] = "1000"
os.environ["RATE_LIMIT_WINDOW_SECONDS"] = "60"
os.environ["REDIS_ENABLED"] = "false"

from config import Settings  # noqa: E402
from main import app  # noqa: E402
from security.auth import AdminAuthManager  # noqa: E402


class RealityOSApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client_ctx = TestClient(app)
        cls.client = cls.client_ctx.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client_ctx.__exit__(None, None, None)

    def _wait_for_latest(self, timeout_seconds: float = 8.0) -> dict:
        deadline = time.time() + timeout_seconds
        last_error = None

        while time.time() < deadline:
            response = self.client.get("/api/v1/latest")
            if response.status_code == 200:
                return response.json()
            last_error = response.text
            time.sleep(0.25)

        self.fail(f"Latest snapshot did not become ready in time. Last response: {last_error}")

    def test_health(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)

        payload = response.json()
        self.assertEqual(payload["status"], "ok")
        self.assertIn("timestamp", payload)
        self.assertIn(payload["mode"], ["simulation", "live-camera", "live-camera-fallback", "live-camera-unavailable"])
        self.assertIn(payload["rate_limit_backend"], ["memory", "redis"])
        self.assertIn(payload["token_blocklist_backend"], ["memory", "redis", "disabled"])
        self.assertIn(payload["security_posture"], ["pass", "warn", "fail"])

    def test_metrics_and_trace_id_header(self) -> None:
        trace_id = "trace-test-abc123"
        response = self.client.get("/health", headers={"X-Trace-Id": trace_id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("x-trace-id"), trace_id)

        metrics_response = self.client.get("/metrics")
        self.assertEqual(metrics_response.status_code, 200)
        self.assertIn("text/plain", metrics_response.headers.get("content-type", ""))
        self.assertIn("realityos_http_requests_total", metrics_response.text)
        self.assertIn("realityos_pipeline_cycles_total", metrics_response.text)

    def test_latest_snapshot_contract(self) -> None:
        response = self.client.get("/api/v1/latest")
        if response.status_code != 200:
            payload = self._wait_for_latest()
        else:
            payload = response.json()

        self.assertIn("perception", payload)
        self.assertIn("behavior", payload)
        self.assertIn("prediction", payload)
        self.assertIn("decision", payload)
        self.assertIn("runtime_feature", payload)
        self.assertIn("explanation", payload)

        self.assertGreaterEqual(payload["perception"]["people_count"], 0)
        self.assertIn(payload["perception"]["density_level"], ["LOW", "MEDIUM", "HIGH"])
        self.assertGreaterEqual(payload["behavior"]["engagement_score"], 0.0)
        self.assertLessEqual(payload["behavior"]["engagement_score"], 1.0)
        self.assertGreaterEqual(payload["prediction"]["risk_probability"], 0.0)
        self.assertLessEqual(payload["prediction"]["risk_probability"], 1.0)
        self.assertIn(payload["runtime_feature"]["system_type"], [
            "CRITICAL-RISK",
            "CONGESTION-PRONE",
            "ENGAGEMENT-DECLINE",
            "GROWTH-SURGE",
            "DISSIPATING-FLOW",
            "STABLE-OPERATIONS",
        ])
        self.assertIn(payload["runtime_feature"]["trend_direction"], ["volatile-uptrend", "uptrend", "downtrend", "engagement-decline", "stable"])
        self.assertGreaterEqual(payload["runtime_feature"]["predicted_people_5m"], 0)
        self.assertGreaterEqual(payload["runtime_feature"]["predicted_risk_5m"], 0.0)
        self.assertLessEqual(payload["runtime_feature"]["predicted_risk_5m"], 1.0)

    def test_access_register_login_and_logout(self) -> None:
        register = self.client.post(
            "/api/v1/access/register",
            json={"name": "Test User", "email": "test.user@example.com", "password": "secret-pass-123"},
        )
        self.assertEqual(register.status_code, 200)
        reg_payload = register.json()
        self.assertEqual(reg_payload.get("role"), "user")
        token = reg_payload.get("access_token")
        self.assertTrue(token)

        headers = {"Authorization": f"Bearer {token}"}
        me = self.client.get("/api/v1/access/me", headers=headers)
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json().get("email"), "test.user@example.com")

        duplicate = self.client.post(
            "/api/v1/access/register",
            json={"name": "Other", "email": "test.user@example.com", "password": "secret-pass-123"},
        )
        self.assertEqual(duplicate.status_code, 409)

        logout = self.client.post("/api/v1/access/logout", headers=headers)
        self.assertEqual(logout.status_code, 200)
        self.assertTrue(logout.json().get("revoked"))

        me_after = self.client.get("/api/v1/access/me", headers=headers)
        self.assertEqual(me_after.status_code, 401)

        login = self.client.post(
            "/api/v1/access/login",
            json={"email": "test.user@example.com", "password": "secret-pass-123"},
        )
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.json().get("role"), "user")

    def test_runtime_feature_endpoint(self) -> None:
        response = self.client.get("/api/v1/runtime/feature")
        if response.status_code != 200:
            self._wait_for_latest()
            response = self.client.get("/api/v1/runtime/feature")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("system_type", payload)
        self.assertIn("trend_direction", payload)
        self.assertGreaterEqual(payload["predicted_people_5m"], 0)
        self.assertGreaterEqual(payload["predicted_risk_5m"], 0.0)
        self.assertLessEqual(payload["predicted_risk_5m"], 1.0)

    def test_admin_auth_and_protected_routes(self) -> None:
        unauthorized_alerts = self.client.get("/api/v1/admin/alerts?limit=5")
        self.assertEqual(unauthorized_alerts.status_code, 401)

        bad_login = self.client.post("/api/v1/admin/login", json={"password": "wrong-password"})
        self.assertEqual(bad_login.status_code, 401)

        good_login = self.client.post("/api/v1/admin/login", json={"password": "realityos-admin"})
        self.assertEqual(good_login.status_code, 200)
        self.assertEqual(good_login.json().get("role"), "admin")

        token = good_login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        alerts = self.client.get("/api/v1/admin/alerts?limit=5", headers=headers)
        self.assertEqual(alerts.status_code, 200)
        self.assertIsInstance(alerts.json(), list)

        inspection = self.client.get("/api/v1/admin/security/inspection", headers=headers)
        self.assertEqual(inspection.status_code, 200)
        inspection_payload = inspection.json()
        self.assertIn(inspection_payload.get("overall_status"), ["pass", "warn", "fail"])
        self.assertGreaterEqual(inspection_payload.get("signing_key_count", 0), 1)
        self.assertIn(inspection_payload.get("perception_mode"), ["simulation", "live-camera", "live-camera-fallback", "live-camera-unavailable"])
        self.assertIn(inspection_payload.get("database_backend"), ["postgresql", "sqlite-or-other"])
        self.assertIn("checks", inspection_payload)
        check_codes = {item["code"] for item in inspection_payload["checks"]}
        self.assertIn("jwt.secret_strength", check_codes)
        self.assertIn("admin.password_hash", check_codes)
        self.assertIn("database.backend", check_codes)
        self.assertIn("cors.origins", check_codes)

        mode_inspection = self.client.get("/api/v1/admin/perception-mode", headers=headers)
        self.assertEqual(mode_inspection.status_code, 200)
        mode_payload = mode_inspection.json()
        self.assertIn(mode_payload.get("runtime_mode"), ["simulation", "live-camera", "live-camera-fallback", "live-camera-unavailable"])
        self.assertIn(mode_payload.get("requested_mode"), ["auto", "simulation", "live"])

        set_live_mode = self.client.post("/api/v1/admin/perception-mode", headers=headers, json={"mode": "live"})
        self.assertEqual(set_live_mode.status_code, 200)
        set_live_payload = set_live_mode.json()
        self.assertEqual(set_live_payload.get("requested_mode"), "live")
        self.assertIn(set_live_payload.get("runtime_mode"), ["simulation", "live-camera", "live-camera-fallback", "live-camera-unavailable"])

        set_sim_mode = self.client.post("/api/v1/admin/perception-mode", headers=headers, json={"mode": "simulation"})
        self.assertEqual(set_sim_mode.status_code, 200)
        set_sim_payload = set_sim_mode.json()
        self.assertEqual(set_sim_payload.get("requested_mode"), "simulation")
        self.assertIn(set_sim_payload.get("runtime_mode"), ["simulation", "live-camera", "live-camera-fallback", "live-camera-unavailable"])

        export_response = self.client.get("/api/v1/admin/export.csv?limit=300", headers=headers)
        self.assertEqual(export_response.status_code, 200)
        self.assertIn("text/csv", export_response.headers.get("content-type", ""))
        first_line = export_response.text.splitlines()[0]
        self.assertTrue(first_line.startswith("timestamp,people_count"))

        logout_response = self.client.post("/api/v1/admin/logout", headers=headers)
        self.assertEqual(logout_response.status_code, 200)
        self.assertTrue(logout_response.json().get("revoked"))

        revoked_token_alerts = self.client.get("/api/v1/admin/alerts?limit=5", headers=headers)
        self.assertEqual(revoked_token_alerts.status_code, 401)

        second_login = self.client.post("/api/v1/admin/login", json={"password": "realityos-admin"})
        second_token = second_login.json()["access_token"]
        second_headers = {"Authorization": f"Bearer {second_token}"}
        audit_logs_response = self.client.get("/api/v1/admin/audit-logs?limit=50", headers=second_headers)
        self.assertEqual(audit_logs_response.status_code, 200)
        self.assertIsInstance(audit_logs_response.json(), list)
        self.assertGreater(len(audit_logs_response.json()), 0)
        event_types = {item["event_type"] for item in audit_logs_response.json()}
        self.assertIn("auth.login.success", event_types)
        self.assertIn("auth.logout", event_types)

    def test_rate_limit_headers_present(self) -> None:
        response = self.client.get("/api/v1/latest")
        if response.status_code != 200:
            response = self.client.get("/api/v1/latest")
        self.assertIn("x-ratelimit-limit", response.headers)
        self.assertIn("x-ratelimit-remaining", response.headers)

    def test_jwt_key_rotation_support(self) -> None:
        legacy_secret = "legacy-secret-1234567890-abcdef"
        current_secret = "current-secret-1234567890-abcdef"

        legacy_settings = Settings(
            auth_jwt_secret=legacy_secret,
            auth_jwt_active_kid="legacy-k1",
            admin_password="realityos-admin",
        )
        legacy_manager = AdminAuthManager(legacy_settings)
        legacy_session = legacy_manager.login("realityos-admin")
        self.assertIsNotNone(legacy_session)
        assert legacy_session is not None
        legacy_token, _ = legacy_session

        rotated_settings = Settings(
            auth_jwt_secret=current_secret,
            auth_jwt_previous_secrets=[legacy_secret],
            auth_jwt_active_kid="primary-k2",
            admin_password="realityos-admin",
        )
        rotated_manager = AdminAuthManager(rotated_settings)

        self.assertTrue(rotated_manager.key_rotation_enabled)
        self.assertEqual(rotated_manager.signing_key_count, 2)
        self.assertEqual(rotated_manager.active_kid, "primary-k2")
        self.assertIsNotNone(rotated_manager.validate(legacy_token))

        new_session = rotated_manager.login("realityos-admin")
        self.assertIsNotNone(new_session)
        assert new_session is not None
        new_token, _ = new_session
        header_segment = new_token.split(".")[0]
        padding = "=" * (-len(header_segment) % 4)
        header = json.loads(base64.urlsafe_b64decode(header_segment + padding).decode("utf-8"))
        self.assertEqual(header.get("kid"), "primary-k2")


if __name__ == "__main__":
    unittest.main(verbosity=2)
