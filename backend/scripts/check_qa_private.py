"""Synthetic-only PTY driver. The real issue command runs in a child with a real tty."""
import os
import pty
import re
import select
import socket
import struct
import subprocess
import sys

import psycopg

from scripts import qa_first_admin as qa
from scripts.qa_private_runtime import recipient

ADDRESS = "private-run@example.invalid"


def denied(role):
    try:
        with qa.connect(role):
            raise RuntimeError("Unexpected peer access")
    except psycopg.OperationalError:
        pass


def drive(confirm):
    master, slave = pty.openpty()
    try:
        with subprocess.Popen([sys.executable, "-m", "scripts.qa_first_admin", "issue"],
                              stdin=slave, stdout=slave, stderr=slave) as child:
            def read_until(marker):
                data = b""
                while marker not in data:
                    if not select.select([master], [], [], 15)[0] or len(data) > 4096:
                        child.kill()
                        raise RuntimeError("Private terminal protocol failed")
                    data += os.read(master, 1024)
                return data

            read_until(b"synthetic recipient: ")
            os.write(master, (ADDRESS + "\n").encode())
            read_until(b"Type CONFIRM: ")
            os.write(master, b"CONFIRM\n" if confirm else b"CANCEL\n")
            if not confirm:
                if child.wait(timeout=10) == 0:
                    raise RuntimeError("Cancellation accepted")
                return
            output = read_until(b"Press Enter to close")
            os.write(master, b"\n")
            if child.wait(timeout=10):
                raise RuntimeError("Issue command failed")
            match = re.search(rb"Project ID: ([0-9a-f-]{36})\s+Private invitation code: ([\w-]{43})\s", output)
            if not match or output.count(b"Private invitation code:") != 1:
                raise RuntimeError("Invalid private output")
            return match[1].decode(), ADDRESS, match[2].decode()
    finally:
        os.close(master)
        os.close(slave)


if __name__ == "__main__":
    if sys.argv[1:] == ["preflight"] and os.getuid() == 33:
        for identity in ("qm_runtime", "postgres", qa.OPERATOR):
            denied(identity)
        raise SystemExit(0)
    if os.getuid() != 65534 or os.getenv("QA_TEST_DISPOSABLE") != "private-pty":
        raise SystemExit("Private test container required")
    denied("postgres")
    denied("qm_runtime")
    with qa.connect(qa.OPERATOR) as db:
        qa.verify(db, qa.OPERATOR, os.environ["QA_DISPOSABLE_CLUSTER_ID"])
    drive(False)
    synthetic = drive(True)
    # No code in host pipes, persistent volumes, process arguments or Docker logs.
    if sys.argv[1:] == ["browser"]:
        # Test-only transfer in the isolated Linux network namespace. No files or TCP.
        with socket.socket(socket.AF_UNIX) as channel:
            channel.bind("\0qa170-disposable")
            channel.listen(1)
            channel.settimeout(150)
            print("PTY CLOSED", flush=True)
            with channel.accept()[0] as peer:
                _, uid, _ = struct.unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                if uid != 1000:
                    raise RuntimeError("Unexpected synthetic recipient")
                denied(qa.OPERATOR)
                denied("qm_runtime")
                peer.sendall("\n".join(synthetic).encode())
        print("PASS private browser handoff")
    else:
        print("PTY CLOSED", flush=True)
        leaf = sys.stdin.read()
        denied(qa.OPERATOR)
        denied("qm_runtime")
        recipient(leaf, synthetic)
