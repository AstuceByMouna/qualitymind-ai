// Run inside the offline UI container. User-supplied TLS is reserved for desktop UAT.
const fs = require("node:fs");
const https = require("node:https");
const {execFileSync} = require("node:child_process");
const next = require("next");

async function verifyBackend() {
  const deadline = performance.now() + 20000;
  let refused = 0;
  while (true) {
    let response;
    try {
      response = await fetch(process.env.API_BASE_URL+"/health",{signal:AbortSignal.timeout(3000)});
    } catch (error) {
      if (error.cause?.code !== "ECONNREFUSED" || performance.now() >= deadline) throw error;
      refused++;
      await new Promise(resolve=>setTimeout(resolve,200));
      continue;
    }
    if (response.status !== 200 || (await response.json()).status !== "ok") throw Error("Health failed");
    const anon = await fetch(process.env.API_BASE_URL+"/access/me",{signal:AbortSignal.timeout(3000)});
    if (anon.status !== 401) throw Error("Anonymous check failed");
    fs.writeFileSync("/tmp/probe",String(refused));
    return;
  }
}

async function main() {
  process.umask(0o077);
  const owner = process.argv[2] === "desktop";
  let key = "/operator/server.key", cert = "/operator/localhost.crt";
  if (!owner) {
    key = "/tmp/server.key";
    cert = "/tmp/localhost.crt";
    const openssl = (...args) => execFileSync("openssl", args, {stdio:"ignore"});
    openssl("req","-newkey","rsa:2048","-nodes","-x509","-days","1","-subj","/CN=QA170 ephemeral",
      "-addext","basicConstraints=critical,CA:TRUE,pathlen:0","-addext","keyUsage=critical,keyCertSign",
      "-keyout","/tmp/ca.key","-out","/tmp/public.crt");
    openssl("req","-newkey","rsa:2048","-nodes","-subj","/CN=localhost","-keyout",key,"-out","/tmp/ui.csr");
    fs.writeFileSync("/tmp/extensions", "basicConstraints=critical,CA:FALSE\nsubjectAltName=DNS:localhost,IP:127.0.0.1\nextendedKeyUsage=serverAuth\n");
    openssl("x509","-req","-days","1","-in","/tmp/ui.csr","-CA","/tmp/public.crt",
      "-CAkey","/tmp/ca.key","-CAcreateserial","-extfile","/tmp/extensions","-out",cert);
    fs.unlinkSync("/tmp/ca.key");
  }
  await verifyBackend();
  const app = next({dev:false, hostname:"localhost", port:13070});
  await app.prepare();
  const server = https.createServer({key:fs.readFileSync(key),cert:fs.readFileSync(cert)},
                                    app.getRequestHandler());
  server.listen(13070,"127.0.0.1",()=>fs.writeFileSync("/tmp/ready","ready"));
}
main().catch(()=>process.exit(1));
