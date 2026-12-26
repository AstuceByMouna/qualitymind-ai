"""Regression harness with privileged fixtures. Never used for operator delivery."""
import argparse
import hashlib
from pathlib import Path
import re

from scripts.qa_disposable import docker, instance


def run(wheels, python_image):
    with instance(wheels, python_image, profile="lab") as (db, runner, _, _):
        runner += ["-e", "DATABASE_URL=postgresql+psycopg://postgres@/qualitymind_test?host=/var/run/postgresql&port=55138"]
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("wheels", type=Path)
    parser.add_argument("--python-image", default="python:3.14-slim")
    args = parser.parse_args()
    run(args.wheels.resolve(strict=True), args.python_image)
