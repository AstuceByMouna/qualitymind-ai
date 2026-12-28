"""Browser handoff for a private offline instance. No host ports during automation."""
import base64
from contextlib import contextmanager
import os
import re
import socket
import socketserver
import ssl
import subprocess
import threading
import time

from scripts.qa_disposable import BACKEND, docker

SCRIPTS = BACKEND / "scripts"


def reviewed_image(frontend, swc):
    tree = subprocess.check_output(["git", "-C", str(BACKEND), "rev-parse", "HEAD:frontend"],
                                   text=True).strip()
    tag = "qa170-private-ui:" + tree
    image = docker("image", "inspect", "-f", '{{.Id}} {{index .Config.Labels "qa170.frontend-tree"}}',
                   tag, capture=True)
    if not re.fullmatch("sha256:[a-f0-9]{64} " + tree, image):
        raise RuntimeError("Build the browser image from the reviewed frontend tree")
    print("Frontend tree and local image", tree, image.split()[0])
    frontend = frontend.resolve(strict=True)
    if subprocess.check_output(["git", "-C", str(frontend), "rev-parse", "HEAD:frontend"],
                               text=True).strip() != tree:
        raise RuntimeError("Different frontend revision")
    subprocess.run(["git", "-C", str(frontend), "diff", "--exit-code", "--quiet", "HEAD", "--",
                    ".", ":(exclude)tsconfig.json"], check=True)
    build = (frontend / ".next" / "BUILD_ID").read_text().strip()
    if not re.fullmatch(r"[\w-]+", build):
        raise RuntimeError("Missing Next build")
    mounts = ["-v", f"{frontend}/node_modules:/ui/node_modules:ro",
              "-v", f"{frontend}/.next:/ui/.next:ro"]
    if swc:
        mounts.extend(["-v", f"{swc.resolve(strict=True)}:/linux/@next/swc-linux-x64-gnu:ro",
                       "-e", "NODE_PATH=/linux"])
    return image.split()[0], mounts, build


class Relay(socketserver.BaseRequestHandler):
    """Opaque loopback TLS. The desktop browser validates Next's actual certificate."""
    def handle(self):
        program = ("const s=require('net').connect(13070,'127.0.0.1');"
                   "process.stdin.pipe(s).pipe(process.stdout);"
                   "s.on('close',()=>process.exit());s.on('error',()=>process.exit(1))")
        with subprocess.Popen(["docker", "exec", "-i", self.server.ui, "node", "-e", program],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, bufsize=0) as pipe:
            def forward():
                try:
                    while data := self.request.recv(65536):
                        view = memoryview(data)
                        while view:
                            written = pipe.stdin.write(view)
                            if not written:
                                return
                            view = view[written:]
                except OSError:
                    pass
                finally:
                    pipe.stdin.close()
            self.request.settimeout(90)
            threading.Thread(target=forward, daemon=True).start()
            try:
                while data := pipe.stdout.read(65536):
                    self.request.sendall(data)
            except OSError:
                pass
            finally:
                pipe.kill()


@contextmanager
def desktop(tls):
    # Future, separately approved owner operation only. No import into trust stores.
    if os.name != "nt" or not tls or not os.isatty(0):
        raise RuntimeError("Approved private Windows terminal and trusted TLS files required")
    tls = tls.resolve(strict=True)
    if (set(p.name for p in tls.iterdir()) != {"localhost.crt", "server.key"}
            or any(not p.is_file() or p.is_symlink() for p in tls.iterdir())
            or tls.is_relative_to(BACKEND.parent) or "," in str(tls)):
        raise RuntimeError("Use a dedicated private TLS directory outside the repository")
    certificate = tls / "localhost.crt"
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(certificate, tls / "server.key", password=b"")
    client = ssl.create_default_context()
    # Check the actual chain, name and key in memory before creating a project.
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    server_in, server_out = ssl.MemoryBIO(), ssl.MemoryBIO()
    endpoints = [(client.wrap_bio(incoming, outgoing, server_hostname="localhost"), outgoing, server_in),
                 (server.wrap_bio(server_in, server_out, server_side=True), server_out, incoming)]
    for _ in range(8):
        complete = True
        for endpoint, src, dest in endpoints:
            try:
                endpoint.do_handshake()
            except ssl.SSLWantReadError:
                complete = False
            if src.pending:
                dest.write(src.read())
        if complete:
            break
    else:
        raise RuntimeError("Trusted localhost handshake required")
    checked = endpoints[0][0]
    if ssl.cert_time_to_seconds(checked.getpeercert()["notAfter"]) < time.time()+1500:
        raise RuntimeError("Insufficient TLS validity")
    with socketserver.ThreadingTCPServer(("127.0.0.1", 13070), Relay, bind_and_activate=False) as relay:
        relay.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        relay.server_bind()
        relay.daemon_threads = True
        relay.tls = tls
        relay.expected = checked.getpeercert(binary_form=True)
        yield relay


def wait_for_end(stop, services):
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        if stop():
            return
        states = subprocess.check_output(
            ["docker", "inspect", "-f", "{{.State.Running}}", *services],
            text=True, timeout=5,
        )
        if states.split() != ["true"] * len(services):
            raise RuntimeError("Private service stopped")
        time.sleep(1)
    raise TimeoutError("Private browser session expired")


def owner_session(relay, ui, api, db):
    import msvcrt

    relay.ui = ui
    relay.server_activate()
    threading.Thread(target=relay.serve_forever, daemon=True).start()
    try:
        with socket.create_connection(relay.server_address, timeout=15) as raw:
            with ssl.create_default_context().wrap_socket(raw, server_hostname="localhost") as stream:
                if stream.getpeercert(binary_form=True) != relay.expected:
                    raise RuntimeError("Unexpected desktop certificate")
                stream.sendall(b"GET /access HTTP/1.1\r\nHost: localhost:13070\r\nConnection: close\r\n\r\n")
                if not stream.makefile("rb").readline().startswith(b"HTTP/1.1 200"):
                    raise RuntimeError("Desktop readiness failed")
        print("https://localhost:13070/access | Verify trust. Use invitation. Sign out before ending.")
        print("Ten minutes maximum. Press Enter here to discard the project.", flush=True)
        wait_for_end(lambda: msvcrt.kbhit() and msvcrt.getwch() == "\r", (ui, api, db))
    finally:
        relay.shutdown()


def run(browser, db, api, leaf, client, relay):
    image, build_mounts, build = browser
    label = docker("inspect", "-f", '{{index .Config.Labels "qa170.lab"}}', db, capture=True)
    if not re.fullmatch("qa170-private-[0-9a-f]{32}", label):
        raise RuntimeError("Incorrect private environment")
    options = ["run", "--rm", "--pull", "never", "--network", "container:" + db,
               "--label", "qa170.lab=" + label, "--user", "1000:1000", "--read-only",
               "--tmpfs", "/tmp", "--cap-drop=ALL", "--security-opt=no-new-privileges",
               "--log-driver=none", *build_mounts]
    mounts = ["--mount", f"type=bind,src={relay.tls},dst=/operator,readonly"] if relay else []
    ui = docker(*options, "-d", *mounts, "-v", f"{SCRIPTS}/qa_browser_server.cjs:/ui/server.cjs:ro",
                "-e", "QM_ORIGIN=https://localhost:13070", "-e", "API_BASE_URL=https://127.0.0.1:18070",
                "-e", "NODE_EXTRA_CA_CERTS=/tmp/api.crt",
                "-e", "QA_API_LEAF="+base64.b64encode(leaf.encode()).decode(),
                image, "timeout", "-k", "5", "720", "sh", "-ec",
                'echo "$QA_API_LEAF" | base64 -d > /tmp/api.crt; exec node server.cjs "$1"',
                "ui", "desktop" if relay else "check", capture=True)
    docker("exec", ui, "sh", "-ec",
           "for i in $(seq 1 100); do test ! -f /tmp/ready || exit 0; sleep .3; done; exit 1")
    print("Next to API strict HTTPS 200/401, connection refusals during startup",
          int(docker("exec", ui, "cat", "/tmp/probe", capture=True)), flush=True)
    if docker("exec", ui, "cat", "/ui/.next/BUILD_ID", capture=True) != build:
        raise RuntimeError("Next build changed")
    print("Next build", build)
    if relay:
        owner_session(relay, ui, api, db)
        return
    issuer = docker("exec", ui, "cat", "/tmp/public.crt", capture=True)
    docker(*options, "--shm-size=512m", "-v", f"{SCRIPTS}/check_qa_browser.cjs:/ui/check.cjs:ro",
           "-e", "QA_BROWSER_CA="+issuer, image, "timeout", "-k", "5", "100", "node", "check.cjs")
    if client.wait(timeout=10) or not client.stdout.read().startswith("PASS private browser handoff"):
        raise RuntimeError("Synthetic handoff failed")
