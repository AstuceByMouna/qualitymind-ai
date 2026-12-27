"""Owner-controlled, offline first-admin rehearsal. Defaults to synthetic verification."""
import argparse
from contextlib import nullcontext
import os
from pathlib import Path
import queue
import re
import subprocess
import threading
import time

from scripts import qa_browser
from scripts.qa_disposable import BACKEND, docker, instance

MIGRATOR = ("1", "postgres")
OPERATOR = ("65534", "qm_first_admin")
RUNTIME = ("33", "qm_runtime")


def terminal(command, seconds):
    # No interactive shell, Docker socket, script prompt or inherited output file.
    subprocess.run(["docker", *command], creationflags=subprocess.CREATE_NEW_CONSOLE,
                   check=True, timeout=seconds)


def launch(wheels, image, address, browser=None, relay=None):
    with instance(wheels, image, profile="private") as (db, runner, psql, cluster):
        def query(statement):
            return docker(*psql, "-d", "qualitymind_test", "-c", statement, capture=True)

        def process(identity, *options):
            uid, role = identity
            result = runner.copy()
            # Share only the isolated loopback namespace, never a host port.
            result[result.index("--network") + 1] = "container:" + db
            result += ["--log-driver=none", "--user", uid, "--cap-drop=ALL",
                       "--security-opt=no-new-privileges"]
            if role:
                url = f"postgresql+psycopg://{role}@/qualitymind_test?host=/var/run/postgresql&port=55138"
                result += ["-e", "DATABASE_URL=" + url]
            else:
                index = next(i for i, arg in enumerate(result) if arg.endswith(":/var/run/postgresql:ro"))
                del result[index-1:index+1]
            return [*result, *options, image, "timeout", "-k", "5", "1200", "python", "-m"]

        if docker("inspect", "-f", "{{.HostConfig.NetworkMode}}", db, capture=True) != "none":
            raise RuntimeError("Offline namespace required")
        docker(*process(MIGRATOR), "alembic", "upgrade", "head")
        target = address or "private-run@example.invalid"
        docker(*process(MIGRATOR, "-e", "QA_SYNTHETIC_RECIPIENT=" + target),
               "scripts.qa_first_admin", "prepare")
        if query("SELECT NOT rolcanlogin FROM pg_roles WHERE rolname='qm_runtime'") != "t":
            raise RuntimeError("Runtime not locked")
        # Exercise actual peer authentication before issuance, even for an empty instance.
        if not address:
            docker(*process(RUNTIME), "scripts.check_qa_private", "preflight")
            print("PASS runtime refused before retirement")

        client = None
        try:
            if address:
                terminal([*process(OPERATOR, "-it"), "scripts.qa_first_admin", "issue"], 540)
            else:
                client = subprocess.Popen([
                    "docker", *process(OPERATOR, "-i", "-e", "QA_TEST_DISPOSABLE=private-pty"),
                    "scripts.check_qa_private", *(["browser"] if browser else []),
                ], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                status = queue.Queue()
                threading.Thread(target=lambda: status.put(client.stdout.readline()),
                                 daemon=True).start()
                if status.get(timeout=70).strip() != "PTY CLOSED":
                    raise RuntimeError("Operator failed before handoff")
                print("PASS cancellation and private CLI handoff under operator UID")

            docker(*process(MIGRATOR), "scripts.qa_first_admin", "retire")
            if query("""
                SELECT (SELECT system_identifier::text FROM pg_control_system()) ||
                       ':' || (SELECT count(*) FROM qm_audit) ||
                       ':' || (SELECT count(*) FROM qm_invites WHERE delivered AND admin AND level=0)
            """) != cluster + ":2:1":
                raise RuntimeError("Unexpected retired cluster")
            print("PASS private operation retired before runtime launch")
            api = docker(*process(RUNTIME, "-d"), "scripts.qa_private_runtime", "serve", capture=True)
            for _ in range(45):
                if docker("inspect", "-f", "{{.State.Running}}", api, capture=True) != "true":
                    raise RuntimeError("Runtime rejected the target")
                ready = docker("exec", api, "python", "-c",
                               "from pathlib import Path; print(Path('/tmp/public.pem').exists())",
                               capture=True)
                if ready == "True":
                    break
                time.sleep(0.4)
            else:
                raise RuntimeError("Private HTTPS startup timed out")
            leaf = docker("exec", api, "cat", "/tmp/public.pem", capture=True)
            if not re.fullmatch(r"-----BEGIN CERTIFICATE-----\s+[A-Za-z0-9+/=\s]+-----END CERTIFICATE-----", leaf):
                raise RuntimeError("Invalid public certificate")
            if browser:
                if query("SELECT count(*) FROM qm_accounts") != "0":
                    raise RuntimeError("Unexpected activation before browser handoff")
                qa_browser.run(browser, db, api, leaf, client, relay)
                if relay:
                    print("Desktop session ended. Owner acceptance must be recorded separately.")
                    return
            elif client:
                client.stdin.write(leaf + "\n")
                client.stdin.close()
                if client.wait(timeout=55) or not client.stdout.read().startswith("PASS HTTPS"):
                    raise RuntimeError("Private runtime login failed")
            else:
                terminal([*process(("65532", None), "-it", "-e", "QA_PUBLIC_LEAF=" + leaf),
                          "scripts.qa_private_runtime", "recipient"], 540)
            if query("""
                SELECT (SELECT count(*) FROM qm_members WHERE level=0 AND admin),
                       (SELECT count(*) FROM qm_audit WHERE action='login'),
                       (SELECT count(*) FROM qm_sessions),
                       (SELECT count(*) FROM qm_invites)
            """) != "1|1|0|0":
                raise RuntimeError("Unexpected login audit or residual session")
            print("PASS committed administrator, one login audit, no session or invitation left")
        finally:
            if client and client.poll() is None:
                client.kill()
                client.wait(timeout=10)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("wheels", type=Path)
    parser.add_argument("--python-image", default="python:3.14-slim")
    parser.add_argument("--private-recipient")
    parser.add_argument("--reviewed-sha")
    parser.add_argument("--browser", type=Path, metavar="BUILT_FRONTEND")
    parser.add_argument("--linux-swc", type=Path)
    parser.add_argument("--desktop-tls", type=Path)
    args = parser.parse_args()
    if args.desktop_tls and not (args.browser and args.private_recipient):
        raise SystemExit("Desktop TLS is only for approved browser sessions")
    if args.private_recipient is not None:
        if os.name != "nt" or not re.fullmatch(r"[a-z0-9._+%-]+@example\.invalid", args.private_recipient):
            raise SystemExit("Private Windows QA requires a synthetic recipient")
        def git(*params):
            return subprocess.check_output(["git", "-C", str(BACKEND), *params], text=True).strip()
        if git("rev-parse", "HEAD") != args.reviewed_sha or git("status", "--porcelain", "--ignored", "."):
            raise SystemExit("Only a clean reviewed checkout without extra backend files is eligible")
        if args.python_image not in ("python:3.12-slim", "python:3.14-slim"):
            raise SystemExit("Use a reviewed local image")
        if input("Separate operator present, private unrecorded desktop. Type PRIVATE: ") != "PRIVATE":
            raise SystemExit("Cancelled")
    browser = qa_browser.reviewed_image(args.browser, args.linux_swc) if args.browser else None
    desktop = qa_browser.desktop(args.desktop_tls) if browser and args.private_recipient else nullcontext()
    with desktop as relay:
        launch(args.wheels.resolve(strict=True), args.python_image, args.private_recipient, browser, relay)


if __name__ == "__main__":
    main()
