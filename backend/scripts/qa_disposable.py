"""Build a disposable, offline lab from an existing Linux wheelhouse and local images."""
from contextlib import contextmanager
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


@contextmanager
def instance(wheels, python_image, *, profile):
    """Never combine fixture peer mappings with the private launcher."""
    if profile == "private":
        peers = """private postgres postgres
private daemon postgres
private nobody qm_first_admin
private www-data qm_runtime"""
        rules = """local all postgres peer map=private
local qualitymind_test qm_first_admin,qm_runtime peer map=private
local all all reject"""
    elif profile == "lab":
        peers = """lab postgres postgres
lab root postgres
lab root qm_runtime
lab nobody qm_first_admin"""
        rules = """local qualitymind_test qm_first_admin peer map=lab
local all qm_first_admin reject
local all postgres,qm_runtime peer map=lab"""
    else:
        raise ValueError("Unknown offline profile")
    run_id = "qa170-" + profile + "-" + uuid4().hex
    label = "qa170.lab=" + run_id
    socket = run_id + "-socket"
    deps = run_id + "-deps"
    isolated = ["--network", "none", "--label", label, "--pull", "never"]
    created = []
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
            "run", "--rm", "-d", *isolated, "--tmpfs", "/var/lib/postgresql/data",
            "-v", f"{socket}:/var/run/postgresql", "--entrypoint", "bash",
            "postgres:17", "-ec", f"""
            chown postgres:postgres "$PGDATA" /var/run/postgresql
            gosu postgres initdb -D "$PGDATA" --auth-local=peer --auth-host=reject >/dev/null
            echo '{peers}' > "$PGDATA/pg_ident.conf"
            echo '{rules}' > "$PGDATA/pg_hba.conf"
            exec timeout -k 5 1500 gosu postgres postgres -p 55138 -c listen_addresses= \\
                -c log_statement={'all' if profile == 'lab' else 'none'}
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
        ]
        print("Isolated run", run_id, db, cluster, flush=True)
        yield db, runner, psql, cluster
    finally:
        # A terminal timeout can leave its Docker client disconnected.
        def remaining():
            return docker("ps", "-aq", "--no-trunc", "--filter", "label=" + label,
                          capture=True).splitlines()
        for cid in remaining():
            if not re.fullmatch("[0-9a-f]{64}", cid):
                raise RuntimeError("Unexpected Docker ID")
            try:
                docker("rm", "-fv", cid)
            except subprocess.CalledProcessError:
                if cid in remaining():
                    raise
        for name in created:
            if docker("volume", "inspect", "-f", '{{index .Labels "qa170.lab"}}',
                      name, capture=True) != run_id:
                raise RuntimeError("Volume identity mismatch")
            docker("volume", "rm", name)
        for query in (["ps", "-aq"], ["volume", "ls", "-q"]):
            if docker(*query, "--filter", "label=" + label, capture=True):
                raise RuntimeError("Residual lab resource")
        print("Offline cleanup verified", run_id)
