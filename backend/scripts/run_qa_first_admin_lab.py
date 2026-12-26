"""Build a disposable, offline lab from an existing Linux wheelhouse and local images."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import time
from uuid import uuid4


BACKEND = Path(__file__).resolve().parents[1]


def docker(*args, capture=False):
    result = subprocess.run(
        ["docker", *args], text=True, check=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture and args[0] == "logs" else None,
    )
    if capture:
        return result.stdout.strip()


def run(wheels, python_image):
    run_id = "qa170-lab-" + uuid4().hex
    label = "qa170.lab=" + run_id
    socket = run_id + "-socket"
    deps = run_id + "-deps"
    isolated = ["--network", "none", "--label", label, "--pull", "never"]
    created = []
    db = None
    try:
        for name in (socket, deps):
            docker("volume", "create", "--label", label, name)
            created.append(name)
        docker("run", "--rm", *isolated, "-v", f"{deps}:/deps",
               "-v", f"{wheels}:/wheels:ro", "-v", f"{BACKEND}:/rc:ro",
               python_image, "python", "-m", "pip", "install", "--no-index",
               "--no-compile", "--no-cache-dir", "--find-links=/wheels",
               "--target=/deps", "-q", "-r", "/rc/requirements.txt")
        # A passwordless peer-only cluster. No database password or TCP listener.
        db = docker(
            "run", "-d", *isolated, "--tmpfs", "/var/lib/postgresql/data",
            "-v", f"{socket}:/var/run/postgresql", "--entrypoint", "bash",
            "postgres:17", "-ec", """
            chown postgres:postgres "$PGDATA" /var/run/postgresql
            gosu postgres initdb -D "$PGDATA" --auth-local=peer --auth-host=reject >/dev/null
            echo 'lab postgres postgres
lab root postgres
lab root qm_runtime
lab nobody qm_first_admin' > "$PGDATA/pg_ident.conf"
            echo 'local qualitymind_test qm_first_admin peer map=lab
local all qm_first_admin reject
local all postgres,qm_runtime peer map=lab' > "$PGDATA/pg_hba.conf"
            exec gosu postgres postgres -p 55138 -c listen_addresses= -c log_statement=all
            """, capture=True,
        )
        psql = ["exec", "--user", "postgres", db, "psql", "-XAt", "-p", "55138",
                "-v", "ON_ERROR_STOP=1"]
        for _ in range(60):
            if "ready to accept connections" in docker("logs", db, capture=True):
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("Disposable PostgreSQL failed to start")
        docker(*psql, "-d", "postgres", "-c", "CREATE DATABASE qualitymind_test")
        identity = docker(*psql, "-d", "qualitymind_test", "-c", """
            SELECT current_database(), current_user, current_setting('listen_addresses'),
                   (SELECT count(*) FROM pg_tables WHERE schemaname='public'), system_identifier
            FROM pg_control_system()
        """, capture=True)
        if not re.fullmatch(r"qualitymind_test\|postgres\|\|0\|[0-9]+", identity):
            raise RuntimeError("Unexpected pre-migration identity")
        cluster = identity.split("|")[-1]
        docker(*psql, "-d", "qualitymind_test", "-c",
               "REVOKE TEMP ON DATABASE qualitymind_test FROM PUBLIC")
        runner = [
            "run", "--rm", *isolated, "--read-only", "--tmpfs", "/tmp",
            "-v", f"{socket}:/var/run/postgresql:ro", "-v", f"{deps}:/deps:ro",
            "-v", f"{BACKEND}:/rc:ro", "-w", "/rc", "-e", "APP_ENV=qa",
            "-e", "PYTHONPATH=/deps:/rc", "-e", "PYTHONDONTWRITEBYTECODE=1",
            "-e", f"QA_DISPOSABLE_CLUSTER_ID={cluster}",
            "-e", "DATABASE_URL=postgresql+psycopg://postgres@/qualitymind_test?host=/var/run/postgresql&port=55138",
        ]
        docker(*runner, python_image, "python", "-m", "alembic", "upgrade", "head")
        results = docker(*runner, "--log-driver=none", "-e", "QA_TEST_DISPOSABLE=one-use-lab",
                         python_image, "python", "-m", "scripts.check_qa_first_admin", capture=True)
        logs = docker("logs", db, capture=True)
        if "qa_first.issue" not in logs:
            raise AssertionError("Unexpected database log coverage")
        summary, marker, fingerprint = results.rpartition("Log check fingerprint ")
        if not marker or not re.fullmatch("[0-9a-f]{64}", fingerprint):
            raise AssertionError("Missing log check evidence")
        for stream in (results, logs):
            candidates = re.findall(r"[A-Za-z0-9_-]{43}", stream)
            if "Private invitation code:" in stream or any(
                hashlib.sha256(("lab:" + value).encode()).hexdigest() == fingerprint
                for value in candidates
            ):
                raise AssertionError("Possible invitation code in captured output")
        print(summary.rstrip())
        print("PASS operator and database statement logs contain no invitation code")
    finally:
        if db:
            docker("rm", "-fv", db)
        for name in created:
            docker("volume", "rm", name)
        for query in (["ps", "-aq"], ["volume", "ls", "-q"]):
            if docker(*query, "--filter", "label=" + label, capture=True):
                raise RuntimeError("Residual lab resource")
        print("Lab cleanup verified", run_id)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("wheels", type=Path)
    parser.add_argument("--python-image", default="python:3.14-slim")
    args = parser.parse_args()
    run(args.wheels.resolve(strict=True), args.python_image)
