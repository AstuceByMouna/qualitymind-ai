"""Private QA service and recipient check. No host TCP listener or system trust."""
import getpass
import os
from pathlib import Path
import secrets
import ssl
import subprocess
import sys
import time
import warnings

import httpx

ORIGIN = "https://localhost:13070"
API = "https://127.0.0.1:18070"


def serve():
    from app.db import engine
    from app.runtime import verify
    from scripts import qa_first_admin as qa

    with qa.connect("qm_runtime") as db:
        qa.verify(db, "qm_runtime", os.environ["QA_DISPOSABLE_CLUSTER_ID"])
        if db.execute("""
            SELECT to_regnamespace('qa_first') IS NULL
              AND NOT EXISTS (SELECT FROM pg_roles
                              WHERE rolname IN ('qm_first_admin','qm_first_admin_owner'))
              AND NOT EXISTS (SELECT FROM pg_policies WHERE policyname='qa_first_check')
              AND (SELECT count(*) FROM public.qm_invites
                   WHERE delivered AND admin AND level=0 AND expires>now())=1
        """).fetchone() != (True,):
            raise RuntimeError("Private retirement check failed")
    with engine.connect() as connection:
        verify(connection)
    os.umask(0o077)
    subprocess.run([
        "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
        "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost",
        "-addext", "basicConstraints=critical,CA:FALSE", "-addext", "extendedKeyUsage=serverAuth",
        "-keyout", "/tmp/key.pem", "-out", "/tmp/leaf.pem",
    ], check=True, stderr=subprocess.DEVNULL)
    Path("/tmp/leaf.pem").rename("/tmp/public.pem")
    os.environ["QM_ORIGIN"] = ORIGIN
    os.execv(sys.executable, [
        sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
        "--port", "18070", "--ssl-keyfile", "/tmp/key.pem", "--ssl-certfile",
        "/tmp/public.pem", "--no-access-log",
    ])


def recipient(leaf, synthetic=None):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cadata=leaf)
    with httpx.Client(base_url=API, verify=context, trust_env=False,
                      headers={"Origin": ORIGIN, "X-QM-Request": "1"}) as client:
        for _ in range(60):
            try:
                if client.get("/health").status_code == 200:
                    break
            except httpx.ConnectError:
                pass
            time.sleep(0.25)
        else:
            raise RuntimeError("Private HTTPS health failed")

        def expect(response, status):
            if response.status_code != status:
                raise RuntimeError("Unexpected private API status")
            return response

        expect(client.get("/access/me"), 401)
        if synthetic is None:
            if not (sys.stdin.isatty() and sys.stdout.isatty()):
                raise RuntimeError("Private recipient terminal required")
            warnings.simplefilter("error", getpass.GetPassWarning)
            project = input("Project ID: ").strip()
            email = input("Synthetic email: ").strip()
            code = getpass.getpass("Private invitation code: ")
            password = getpass.getpass("New disposable password (15-128 characters): ")
            if getpass.getpass("Repeat password: ") != password:
                raise RuntimeError("Password confirmation failed")
        else:
            project, email, code = synthetic
            password = secrets.token_urlsafe(32)
        identity = dict(project=project, email=email, password=password)
        expect(client.post("/access/activate", json=dict(identity, token=code)), 200)
        login = expect(client.post("/access/login", json=identity), 200)
        cookie = login.headers.get("set-cookie", "").lower()
        if not all(flag in cookie for flag in ("__host-qm=", "secure", "httponly", "samesite=strict")):
            raise RuntimeError("Session protection missing")
        me = expect(client.get("/access/me"), 200).json()
        if (me["project"], me["admin"], me["level"], me["effective_level"]) != (project, True, 0, 1):
            raise RuntimeError("Unexpected membership")
        expect(client.get("/access/members"), 200)
        expect(client.get("/api/v1/requirements"), 200)
        expect(client.post("/access/logout"), 200)
        expect(client.get("/access/me"), 401)
        print("PASS HTTPS health, anonymous denial, activation, login, admin Reader, logout")
        if synthetic is None:
            input("Complete. Press Enter to close.")


if __name__ == "__main__":
    if sys.argv[1:] == ["serve"]:
        serve()
    elif sys.argv[1:] == ["recipient"]:
        # Only the public server certificate crosses the launcher boundary.
        recipient(os.environ["QA_PUBLIC_LEAF"])
    else:
        raise SystemExit("Invalid stage")
