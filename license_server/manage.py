import argparse
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


def request_json(url, payload, token):
    parsed = urlparse(url)
    if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1"}:
        raise ValueError("Admin requests to remote servers require HTTPS.")
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Server returned HTTP {exc.code}: {detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"Could not connect to license server: {exc.reason}") from exc


def main():
    parser = argparse.ArgumentParser(description="Manage Samray Reung license keys.")
    parser.add_argument(
        "--server-url",
        default=os.getenv("SAMRAY_LICENSE_SERVER_URL", ""),
        help="Public server URL, or set SAMRAY_LICENSE_SERVER_URL.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="Create one license key.")
    create.add_argument("--days", type=int, choices=(7, 15, 30), required=True)
    create.add_argument("--monthly-requests", type=int, required=True)
    revoke = commands.add_parser("revoke", help="Revoke a license key.")
    revoke.add_argument("license_key")
    reset = commands.add_parser("reset-device", help="Allow a license to activate on a replacement computer.")
    reset.add_argument("license_key")
    args = parser.parse_args()

    token = os.getenv("SAMRAY_LICENSE_ADMIN_TOKEN", "")
    if not args.server_url:
        parser.error("Provide --server-url or set SAMRAY_LICENSE_SERVER_URL.")
    if not token:
        parser.error("Set SAMRAY_LICENSE_ADMIN_TOKEN in your shell environment.")

    base_url = args.server_url.rstrip("/")
    if args.command == "create":
        if args.monthly_requests < 1:
            parser.error("--monthly-requests must be greater than zero.")
        result = request_json(
            f"{base_url}/v1/admin/licenses",
            {"days": args.days, "monthly_requests": args.monthly_requests},
            token,
        )
        print("License key (shown once; store it securely):")
        print(result["license_key"])
        print(f"Duration: {result['days']} days from first activation")
        print(f"Monthly Gemini requests: {result['monthly_requests']}")
        return

    route = "revoke" if args.command == "revoke" else "reset-device"
    result = request_json(
        f"{base_url}/v1/admin/licenses/{route}",
        {"license_key": args.license_key},
        token,
    )
    print(result["status"])


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
