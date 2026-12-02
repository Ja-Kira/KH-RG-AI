import base64
import hashlib
import json
import os
import sys
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


class LicenseError(RuntimeError):
    def __init__(self, code, message, status=None):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.status = status


class LicenseClient:
    def __init__(self, config_path=None, state_path=None):
        self.config_path = Path(config_path) if config_path else ROOT / "license_config.json"
        self.state_path = Path(state_path) if state_path else self._default_state_path()
        self.api_base_url = self._read_api_base_url()
        self.device_id = self._load_or_create_device_id()
        self.license_key = self._load_license_key()

    @staticmethod
    def _default_state_path():
        if os.name == "nt":
            base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        else:
            base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        return base / "SamrayReung" / "license.json"

    def _read_api_base_url(self):
        try:
            config = json.loads(self.config_path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise LicenseError("license_config_missing", "license_config.json មិនមានទេ។") from exc
        except (OSError, json.JSONDecodeError) as exc:
            raise LicenseError("license_config_invalid", "មិនអាចអាន license_config.json បានទេ។") from exc

        if not isinstance(config, dict):
            raise LicenseError("license_config_invalid", "license_config.json ត្រូវមានទម្រង់ object។")
        configured_url = config.get("api_base_url", "")
        if not isinstance(configured_url, str):
            raise LicenseError("license_config_invalid", "api_base_url ត្រូវជាអក្សរ URL។")
        base_url = configured_url.strip().rstrip("/")
        parsed = urlparse(base_url)
        if not parsed.scheme or not parsed.hostname:
            raise LicenseError("license_config_invalid", "សូមកំណត់ api_base_url ឱ្យបានត្រឹមត្រូវ។")
        if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1"}:
            raise LicenseError("license_config_insecure", "Server សម្រាប់ការប្រើប្រាស់ពិតត្រូវប្រើ HTTPS។")
        if "YOUR-SERVICE" in base_url:
            raise LicenseError("license_config_invalid", "សូមដាក់ URL server អាជ្ញាបណ្ណពិតក្នុង license_config.json។")
        return base_url

    def _read_state(self):
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, json.JSONDecodeError) as exc:
            raise LicenseError("license_state_invalid", "ឯកសារអាជ្ញាបណ្ណក្នុង AppData ខូច ឬមិនអាចអានបាន។") from exc
        if not isinstance(state, dict):
            raise LicenseError("license_state_invalid", "ឯកសារអាជ្ញាបណ្ណក្នុង AppData មានទម្រង់មិនត្រឹមត្រូវ។")
        return state

    def _write_state(self, state):
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path = self.state_path.with_suffix(".tmp")
            temporary_path.write_text(json.dumps(state), encoding="utf-8")
            os.replace(temporary_path, self.state_path)
        except OSError as exc:
            raise LicenseError("license_state_write_failed", "មិនអាចរក្សាទុកអាជ្ញាបណ្ណក្នុង AppData បានទេ។") from exc

    def _load_or_create_device_id(self):
        if os.name == "nt":
            try:
                import winreg

                with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"SOFTWARE\Microsoft\Cryptography",
                    0,
                    winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
                ) as registry_key:
                    machine_guid, _ = winreg.QueryValueEx(registry_key, "MachineGuid")
                return hashlib.sha256(machine_guid.encode("utf-8")).hexdigest()
            except (ImportError, OSError):
                pass

        state = self._read_state()
        device_id = state.get("device_id")
        if device_id:
            return device_id
        device_id = uuid.uuid4().hex
        state["device_id"] = device_id
        self._write_state(state)
        return device_id

    def _load_license_key(self):
        license_key = self._read_state().get("license_key", "")
        if not isinstance(license_key, str):
            raise LicenseError("license_state_invalid", "License Key ក្នុង AppData មានទម្រង់មិនត្រឹមត្រូវ។")
        return license_key

    def _request(self, path, payload, timeout=90):
        body = json.dumps(payload).encode("utf-8")
        request = Request(
            f"{self.api_base_url}{path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            try:
                error_payload = json.loads(exc.read().decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                error_payload = {}
            detail = error_payload.get("detail", {})
            if isinstance(detail, dict):
                code = detail.get("code", "license_request_failed")
                message = detail.get("message", "Server បានបដិសេធសំណើ។")
            else:
                code = "license_request_failed"
                message = str(detail) or "Server បានបដិសេធសំណើ។"
            raise LicenseError(code, message, status=exc.code) from exc
        except (URLError, TimeoutError) as exc:
            raise LicenseError("license_server_unreachable", "មិនអាចភ្ជាប់ទៅ server អាជ្ញាបណ្ណបានទេ។") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise LicenseError("license_server_invalid_response", "Server អាជ្ញាបណ្ណផ្ញើទិន្នន័យមិនត្រឹមត្រូវ។") from exc

    def activate(self, license_key):
        key = license_key.strip().upper()
        result = self._request(
            "/v1/licenses/activate",
            {"license_key": key, "device_id": self.device_id},
        )
        self.license_key = key
        state = self._read_state()
        state["device_id"] = self.device_id
        state["license_key"] = key
        self._write_state(state)
        return result

    def validate(self):
        if not self.license_key:
            raise LicenseError("license_missing", "មិនទាន់មាន License Key ទេ។")
        return self._request(
            "/v1/licenses/validate",
            {"license_key": self.license_key, "device_id": self.device_id},
        )

    def clear_license_key(self):
        state = self._read_state()
        state["device_id"] = self.device_id
        state.pop("license_key", None)
        self._write_state(state)
        self.license_key = ""

    def list_models(self):
        response = self._request(
            "/v1/gemini/models",
            {"license_key": self.license_key, "device_id": self.device_id},
        )
        return response["models"]

    def generate_content(self, model, audio_bytes, system_prompt):
        response = self._request(
            "/v1/gemini/generate",
            {
                "license_key": self.license_key,
                "device_id": self.device_id,
                "model": model,
                "audio_b64": base64.b64encode(audio_bytes).decode("ascii"),
                "system_prompt": system_prompt,
            },
            timeout=300,
        )
        return response["text"]
