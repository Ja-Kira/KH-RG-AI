import base64
import os
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

_previous_database_url = os.environ.get("DATABASE_URL")
os.environ["DATABASE_URL"] = "sqlite://"
from license_server.app import create_app
if _previous_database_url is None:
    os.environ.pop("DATABASE_URL", None)
else:
    os.environ["DATABASE_URL"] = _previous_database_url


class FakeModels:
    def list(self):
        return [SimpleNamespace(name="models/gemini-2.5-flash")]

    def generate_content(self, **_kwargs):
        return SimpleNamespace(text="translated")


class FakeGeminiClient:
    def __init__(self, _api_key):
        self.models = FakeModels()


class LicenseApiTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            database_url="sqlite://",
            gemini_api_key="test-key",
            admin_token="test-admin",
            gemini_client_factory=FakeGeminiClient,
        )
        self.client_context = TestClient(self.app)
        self.client = self.client_context.__enter__()
        self.admin_headers = {"Authorization": "Bearer test-admin"}

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.app.state.engine.dispose()

    def create_key(self, days=7, monthly_requests=2):
        response = self.client.post(
            "/v1/admin/licenses",
            headers=self.admin_headers,
            json={"days": days, "monthly_requests": monthly_requests},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["license_key"]

    def test_expiry_starts_at_first_activation_and_is_device_bound(self):
        key = self.create_key(days=7)
        activation = self.client.post(
            "/v1/licenses/activate",
            json={"license_key": key, "device_id": "device-one"},
        )
        self.assertEqual(activation.status_code, 200, activation.text)
        result = activation.json()
        expiry = datetime.fromisoformat(result["expires_at"])
        self.assertGreater(expiry, datetime.now(timezone.utc) + timedelta(days=6, hours=23))

        other_device = self.client.post(
            "/v1/licenses/validate",
            json={"license_key": key, "device_id": "device-two"},
        )
        self.assertEqual(other_device.status_code, 409)

    def test_only_seven_fifteen_and_thirty_day_keys_can_be_created(self):
        for days in (7, 15, 30):
            response = self.client.post(
                "/v1/admin/licenses",
                headers=self.admin_headers,
                json={"days": days, "monthly_requests": 1},
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["days"], days)

        invalid = self.client.post(
            "/v1/admin/licenses",
            headers=self.admin_headers,
            json={"days": 10, "monthly_requests": 1},
        )
        self.assertEqual(invalid.status_code, 422)

    def test_server_proxy_enforces_monthly_request_quota(self):
        key = self.create_key(monthly_requests=1)
        credentials = {"license_key": key, "device_id": "device-one"}
        activation = self.client.post("/v1/licenses/activate", json=credentials)
        self.assertEqual(activation.status_code, 200, activation.text)

        payload = {
            **credentials,
            "model": "gemini-2.5-flash",
            "audio_b64": base64.b64encode(b"audio").decode("ascii"),
            "system_prompt": "Translate this audio.",
        }
        first = self.client.post("/v1/gemini/generate", json=payload)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()["text"], "translated")

        second = self.client.post("/v1/gemini/generate", json=payload)
        self.assertEqual(second.status_code, 429)
        self.assertEqual(second.json()["detail"]["code"], "monthly_quota_exceeded")

    def test_revoked_license_cannot_be_validated(self):
        key = self.create_key()
        revoked = self.client.post(
            "/v1/admin/licenses/revoke",
            headers=self.admin_headers,
            json={"license_key": key},
        )
        self.assertEqual(revoked.status_code, 200, revoked.text)
        validation = self.client.post(
            "/v1/licenses/validate",
            json={"license_key": key, "device_id": "device-one"},
        )
        self.assertEqual(validation.status_code, 403)
        self.assertEqual(validation.json()["detail"]["code"], "license_revoked")

    def test_device_reset_requires_reactivation(self):
        key = self.create_key(days=15)
        credentials = {"license_key": key, "device_id": "device-one"}
        first_activation = self.client.post("/v1/licenses/activate", json=credentials)
        self.assertEqual(first_activation.status_code, 200, first_activation.text)
        original_expiry = first_activation.json()["expires_at"]

        reset = self.client.post(
            "/v1/admin/licenses/reset-device",
            headers=self.admin_headers,
            json={"license_key": key},
        )
        self.assertEqual(reset.status_code, 200, reset.text)
        validation = self.client.post("/v1/licenses/validate", json=credentials)
        self.assertEqual(validation.status_code, 409)
        self.assertEqual(validation.json()["detail"]["code"], "device_unassigned")

        reactivation = self.client.post(
            "/v1/licenses/activate",
            json={"license_key": key, "device_id": "device-two"},
        )
        self.assertEqual(reactivation.status_code, 200, reactivation.text)
        self.assertEqual(reactivation.json()["expires_at"], original_expiry)


if __name__ == "__main__":
    unittest.main()
