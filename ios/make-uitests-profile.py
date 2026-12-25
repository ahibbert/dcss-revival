#!/usr/bin/env python3
"""Create (or reuse) an App Store Connect development provisioning
profile for the isolated DCSS uitests bundle id, covering the registered test devices, and save the .mobileprovision locally.

Uses the ASC API key in ~/.codex/private/mac-code-apple/account.json.
Pure stdlib + openssl CLI for the ES256 JWT signature.
"""
import base64
import json
import subprocess
import sys
import time
import urllib.request
import uuid

ACCOUNT = "/Users/aydinsareff-hibbert/.codex/private/mac-code-apple/account.json"
BUNDLE_ID = "com.pebblerocket.dcssrevival.uitests"
APP_NAME = "DCSS Revival UI Test Fixture"
PROFILE_NAME = "DCSS Revival UI Test Fixture Dev"
DEVICE_UDIDS = [
    "00008122-001848C43A9A801C",  # iPad Air M3
    "00008140-000C31683A01801C",  # iPhone 16 Pro Max
]
OUT = "/tmp/dcss-revival-uitests-dev.mobileprovision"
API = "https://api.appstoreconnect.apple.com"


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_jwt(cfg) -> str:
    header = {"alg": "ES256", "kid": cfg["key_id"], "typ": "JWT"}
    now = int(time.time())
    payload = {
        "iss": cfg["issuer"],
        "iat": now,
        "exp": now + 1200,
        "aud": "appstoreconnect-v1",
    }
    signing_input = b64url(json.dumps(header).encode()) + "." + b64url(
        json.dumps(payload).encode()
    )
    proc = subprocess.run(
        ["openssl", "dgst", "-sha256", "-sign", cfg["key_path"]],
        input=signing_input.encode(),
        capture_output=True,
        check=True,
    )
    der = proc.stdout
    # DER ECDSA signature: SEQUENCE of two INTEGERs -> raw R||S (32 bytes each)
    assert der[0] == 0x30
    idx = 2 if der[1] < 0x80 else 3
    assert der[idx] == 0x02
    rlen = der[idx + 1]
    r = der[idx + 2 : idx + 2 + rlen].lstrip(b"\x00").rjust(32, b"\x00")
    idx2 = idx + 2 + rlen
    assert der[idx2] == 0x02
    slen = der[idx2 + 1]
    s = der[idx2 + 2 : idx2 + 2 + slen].lstrip(b"\x00").rjust(32, b"\x00")
    return signing_input + "." + b64url(r + s)


def call(token, method, path, body=None):
    req = urllib.request.Request(API + path, method=method)
    req.add_header("Authorization", "Bearer " + token)
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, data=data) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        print(f"API {method} {path} -> {e.code}", file=sys.stderr)
        print(e.read().decode(), file=sys.stderr)
        raise


def main():
    cfg = json.load(open(ACCOUNT))
    token = make_jwt(cfg)

    # Bundle id: reuse or create.
    res = call(
        token,
        "GET",
        f"/v1/bundleIds?filter[identifier]={BUNDLE_ID}&limit=5",
    )
    if res["data"]:
        bundle_id = res["data"][0]["id"]
        print("bundle id exists:", bundle_id)
    else:
        res = call(
            token,
            "POST",
            "/v1/bundleIds",
            {
                "data": {
                    "type": "bundleIds",
                    "attributes": {
                        "identifier": BUNDLE_ID,
                        "name": APP_NAME,
                        "platform": "UNIVERSAL",
                    },
                }
            },
        )
        bundle_id = res["data"]["id"]
        print("bundle id created:", bundle_id)

    # Development certificates.
    res = call(
        token,
        "GET",
        "/v1/certificates?filter[certificateType]=DEVELOPMENT&limit=20",
    )
    certs = [c["id"] for c in res["data"]]
    if not certs:
        print("no DEVELOPMENT certificates found", file=sys.stderr)
        return 1
    print("development certificates:", certs)

    # Devices by UDID.
    device_ids = []
    for udid in DEVICE_UDIDS:
        res = call(token, "GET", f"/v1/devices?filter[udid]={udid}&limit=5")
        if not res["data"]:
            print("device not registered:", udid, file=sys.stderr)
            return 1
        device_ids.append(res["data"][0]["id"])
    print("devices:", device_ids)

    # Existing profile with our name?
    from urllib.parse import quote

    res = call(
        token, "GET", f"/v1/profiles?filter[name]={quote(PROFILE_NAME)}&limit=5"
    )
    if res["data"]:
        prof = res["data"][0]
        print("profile exists:", prof["id"], prof["attributes"]["uuid"])
        content = prof["attributes"]["profileContent"]
    else:
        body = {
            "data": {
                "type": "profiles",
                "attributes": {"name": PROFILE_NAME, "profileType": "IOS_APP_DEVELOPMENT"},
                "relationships": {
                    "bundleId": {"data": {"type": "bundleIds", "id": bundle_id}},
                    "certificates": {
                        "data": [{"type": "certificates", "id": c} for c in certs]
                    },
                    "devices": {
                        "data": [{"type": "devices", "id": d} for d in device_ids]
                    },
                },
            }
        }
        res = call(token, "POST", "/v1/profiles", body)
        prof = res["data"]
        print("profile created:", prof["id"], prof["attributes"]["uuid"])
        content = prof["attributes"]["profileContent"]

    raw = base64.b64decode(content)
    with open(OUT, "wb") as f:
        f.write(raw)
    # Also drop it in Xcode's profile directory under its UUID name.
    prof_uuid = prof["attributes"]["uuid"]
    xcode_path = (
        "/Users/aydinsareff-hibbert/Library/Developer/Xcode/UserData/"
        f"Provisioning Profiles/{prof_uuid}.mobileprovision"
    )
    with open(xcode_path, "wb") as f:
        f.write(raw)
    print("saved:", OUT, "and", xcode_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
