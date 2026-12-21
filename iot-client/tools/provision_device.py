"""Provision the ESP32 in the existing backend using ONLY existing REST endpoints.

Endpoints (verified against app/api/v1/admin.py and app/api/v1/devices.py,
see docs/lab4/API_INTEGRATION.md):
  1. POST /api/v1/auth/login     - administrator login (credentials asked interactively)
  2. GET  /api/v1/admin/users    - pre-check: the DEVICE username must be free      (ADMIN)
  3. GET  /api/v1/devices        - pre-check: state of the device_uid (incl. deleted) (ADMIN/OPERATOR/...)
  4. POST /api/v1/devices        - register the device_uid                           (ADMIN)
  5. POST /api/v1/admin/users    - create a DEVICE-role account bound to device.id   (ADMIN)
         body: {username, email, full_name, password, role: "device", device_id: <device UUID>}
  6. POST /api/v1/auth/login     - verify that the DEVICE account can log in

Safety rules:
  * Existing devices are never modified, restored or deleted by this script.
  * A soft-deleted (is_deleted=true) or non-active device_uid is never reused:
    POST /admin/users would answer 404 "Target device ... was not found" for a
    deleted device, and a deactivated device must be restored explicitly by an
    administrator. Choose a new --device-uid instead.
  * An already existing ACTIVE device is reused only with --reuse-existing.

Usage (backend running, from the repository root):
  python iot-client/tools/provision_device.py --api http://127.0.0.1:8000/api/v1 \
      --device-uid ESP32-NODE-67 --username esp32-node-67

  --dry-run performs only the read-only checks (steps 1-3) and creates nothing.

The device password is generated randomly unless --device-password-prompt is given.
It is printed ONCE so it can be copied into iot-client/include/secrets.h (git-ignored).
Admin credentials may also come from the environment variables IOT_ADMIN_USERNAME /
IOT_ADMIN_PASSWORD (used by automated tests); otherwise they are asked interactively.
Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import secrets
import sys
import urllib.error
import urllib.request

PAGE = 200


def call(method: str, url: str, body: dict | None = None, token: str | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    request.add_header("Accept", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read() or b"{}")
        except json.JSONDecodeError:
            payload = {}
        return exc.code, payload
    except urllib.error.URLError as exc:
        raise SystemExit(f"Backend is not reachable at {url}: {exc.reason}") from None


def error_text(payload: dict) -> str:
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict) and error.get("message"):
        return f"{error.get('code', 'error')}: {error['message']}"
    return json.dumps(payload, ensure_ascii=False)[:300]


def iterate(api: str, token: str, path: str) -> list[dict]:
    """Read every page of a PaginatedResponse endpoint."""
    items: list[dict] = []
    offset = 0
    sep = "&" if "?" in path else "?"
    while True:
        status, page = call("GET", f"{api}{path}{sep}limit={PAGE}&offset={offset}", token=token)
        if status != 200:
            raise SystemExit(f"GET {path} failed ({status}): {error_text(page)}")
        items.extend(page["items"])
        offset += PAGE
        if offset >= page["total"] or not page["items"]:
            return items


def find_device(api: str, token: str, device_uid: str) -> dict | None:
    for item in iterate(api, token, "/devices?include_deleted=true"):
        if item["device_uid"] == device_uid:
            return item
    return None


def find_user(api: str, token: str, username: str) -> dict | None:
    for item in iterate(api, token, "/admin/users"):
        if item["username"] == username:
            return item
    return None


def describe(device: dict) -> str:
    return f"{device['device_uid']} (id {device['id']}, status {device['status']}, is_deleted={device['is_deleted']})"


def check_reusable(device: dict, reuse_existing: bool) -> None:
    """Refuse deleted / non-active devices; reuse an active one only on explicit request."""
    if device["is_deleted"]:
        raise SystemExit(
            f"Device {describe(device)} is soft-deleted. It is NOT reused and NOT restored by this script\n"
            "(the backend refuses to bind a DEVICE account to a deleted device: 404).\n"
            "Choose a new --device-uid, e.g. --device-uid ESP32-NODE-67."
        )
    if device["status"] != "active":
        raise SystemExit(
            f"Device {describe(device)} is not active. It is NOT reused and NOT modified by this script.\n"
            "Restore it explicitly as an administrator (PATCH /api/v1/admin/devices/{id}/status) "
            "or choose a new --device-uid."
        )
    if not reuse_existing:
        raise SystemExit(
            f"Device {describe(device)} already exists. Re-run with --reuse-existing to bind the new "
            "DEVICE account to it, or choose a new --device-uid."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", default="http://127.0.0.1:8000/api/v1", help="backend base URL incl. /api/v1")
    parser.add_argument("--device-uid", required=True, help="new device_uid, e.g. ESP32-NODE-67")
    parser.add_argument("--device-name", default=None, help="device name (default: 'ESP32 IoT client <uid>')")
    parser.add_argument("--username", required=True, help="DEVICE account username, e.g. esp32-node-67")
    parser.add_argument("--email", default=None, help="DEVICE account e-mail (default: <username>@iot.local)")
    parser.add_argument("--device-password-prompt", action="store_true", help="enter the device password manually")
    parser.add_argument("--reuse-existing", action="store_true",
                        help="allow binding to an already registered ACTIVE, non-deleted device")
    parser.add_argument("--dry-run", action="store_true", help="only run read-only checks, create nothing")
    args = parser.parse_args()
    api = args.api.rstrip("/")
    email = args.email or f"{args.username}@iot.local"

    admin_user = os.environ.get("IOT_ADMIN_USERNAME") or input("Administrator username: ").strip()
    admin_password = os.environ.get("IOT_ADMIN_PASSWORD") or getpass.getpass("Administrator password: ")
    status, login = call("POST", f"{api}/auth/login", {"username": admin_user, "password": admin_password})
    if status != 200:
        raise SystemExit(f"Admin login failed ({status}): {error_text(login)}")
    if login["user"]["role"] != "admin":
        raise SystemExit(f"User '{admin_user}' has role '{login['user']['role']}'; ADMIN is required "
                         "for POST /devices and POST /admin/users")
    token = login["access_token"]
    print(f"[1/5] Administrator '{admin_user}' logged in")

    # --- read-only pre-checks: nothing is created if any of them fails --------------------------
    existing_user = find_user(api, token, args.username)
    if existing_user is not None:
        raise SystemExit(
            f"Username '{args.username}' already exists (role {existing_user['role']}, "
            f"device_id {existing_user['device_id']}). Choose another --username."
        )
    for other in iterate(api, token, "/admin/users"):
        if other["email"].lower() == email.lower():
            raise SystemExit(f"E-mail '{email}' is already used by '{other['username']}'. Pass --email.")

    device = find_device(api, token, args.device_uid)
    if device is not None:
        check_reusable(device, args.reuse_existing)
    print(f"[2/5] Pre-checks passed: username '{args.username}' is free, device_uid '{args.device_uid}' "
          + ("is new" if device is None else f"reused: {describe(device)}"))

    if args.dry_run:
        print("Dry run: nothing was created.")
        return

    # --- device -----------------------------------------------------------------------------------
    if device is None:
        status, device = call(
            "POST",
            f"{api}/devices",
            {
                "device_uid": args.device_uid,
                "name": args.device_name or f"ESP32 IoT client {args.device_uid}",
                "description": "ESP32 + DHT22 (GPIO21) + BH1750 (SDA 17 / SCL 16) + network switch (GPIO4)",
                "device_type": "esp32",
                "status": "active",
            },
            token,
        )
        if status == 409:
            # Registered concurrently or invisible to the pre-check: inspect, never modify.
            device = find_device(api, token, args.device_uid)
            if device is None:
                raise SystemExit("POST /devices returned 409 but the device_uid is not in the device list")
            check_reusable(device, args.reuse_existing)
        elif status != 201:
            raise SystemExit(f"Device registration failed ({status}): {error_text(device)}")
        else:
            print(f"[3/5] Device registered: {describe(device)}")
    else:
        print(f"[3/5] Reusing existing active device: {describe(device)}")
    if device.get("is_deleted") or device.get("status") != "active":
        raise SystemExit(f"Refusing to bind a DEVICE account to {describe(device)}")

    # --- DEVICE account ---------------------------------------------------------------------------
    if args.device_password_prompt:
        device_password = getpass.getpass("New DEVICE account password (8-128 chars): ")
        if not 8 <= len(device_password) <= 128:
            raise SystemExit("The password must contain 8-128 characters")
    else:
        device_password = secrets.token_urlsafe(18)

    status, user = call(
        "POST",
        f"{api}/admin/users",
        {
            "username": args.username,
            "email": email,
            "full_name": f"Device account for {args.device_uid}",
            "password": device_password,
            "role": "device",
            "device_id": device["id"],
        },
        token,
    )
    if status != 201:
        hint = ""
        if status == 404:
            hint = ("\nHint: the backend did not find the target device (deleted?) or the route. "
                    f"Device used: {describe(device)}")
        raise SystemExit(f"DEVICE account creation failed ({status}): {error_text(user)}{hint}\n"
                         f"Note: device {args.device_uid} stays registered; re-run with --reuse-existing.")
    print(f"[4/5] DEVICE account '{user['username']}' created, device_id {user['device_id']}")

    status, check = call("POST", f"{api}/auth/login", {"username": args.username, "password": device_password})
    if status != 200 or check["user"]["role"] != "device" or check["user"]["device_id"] != device["id"]:
        raise SystemExit(f"DEVICE login check failed ({status}): {error_text(check)}")
    print("[5/5] DEVICE account login verified (role=device, bound to the device)")

    print("\nPut these values into iot-client/include/secrets.h (never commit that file):\n")
    print(f'#define SECRET_DEVICE_UID "{device["device_uid"]}"')
    print(f'#define SECRET_DEVICE_USERNAME "{args.username}"')
    print(f'#define SECRET_DEVICE_PASSWORD "{device_password}"')
    print("\nor at runtime via the serial console:")
    print(f"  config set device_uid {device['device_uid']}")
    print(f"  config set device_user {args.username}")
    print("  config set device_pass <password above>")
    print("  config save")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
