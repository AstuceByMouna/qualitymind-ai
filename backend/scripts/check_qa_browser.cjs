// Automated only. No traces, screenshots, password files or invitation in process arguments.
const {chromium} = require("playwright");
const {execFileSync} = require("node:child_process");
const fs = require("node:fs");
const net = require("node:net");
const {randomBytes} = require("node:crypto");
const assert = require("node:assert/strict");
const origin = "https://localhost:13070";
let stage = "ephemeral trust";

function handoff() {
  return new Promise((resolve, reject) => {
    const peer = net.createConnection({path:"\0qa170-disposable"});
    let body = "";
    peer.setTimeout(10000,()=>peer.destroy(new Error("deadline")));
    peer.on("error",reject);
    peer.on("data",data=>body+=data);
    peer.on("end",()=>resolve(body.split("\n")));
  });
}

async function run() {
  const home = process.env.HOME;
  const db = home + "/.pki/nssdb";
  fs.mkdirSync(db,{recursive:true});
  fs.mkdirSync(home + "/.local/share",{recursive:true});
  fs.symlinkSync(home + "/.pki", home + "/.local/share/pki");
  const certutil = (...args) => execFileSync("certutil", [...args,"-d","sql:"+db],{stdio:"ignore"});
  certutil("-N","--empty-password");
  fs.writeFileSync("/tmp/issuer.crt",process.env.QA_BROWSER_CA);
  certutil("-A","-t","C,,","-n","qa170-ephemeral","-i","/tmp/issuer.crt");
  stage = "launch";
  const browser = await chromium.launch({executablePath:"/usr/bin/chromium", headless:true});
  try {
    const page = await browser.newPage({ignoreHTTPSErrors:false});
    page.setDefaultTimeout(15000);
    const button = name => page.getByRole("button",{name,exact:true});
    stage = "HTTPS access page";
    const first = await page.goto(origin+"/access");
    console.log("HTTPS /access",first.status());
    assert.equal(first.status(),200);
    stage = "issuer";
    const tls = await first.securityDetails();
    assert.equal(tls.issuer,"QA170 ephemeral");
    stage = "secure context";
    assert.equal(await page.evaluate(()=>window.isSecureContext),true);
    stage = "anonymous Next proxy";
    const status = await page.evaluate(async()=> (await fetch("/api/access?action=me")).status);
    console.log("Anonymous Next proxy status",status);
    assert.equal(status,401);
    console.log("PASS Chromium",browser.version(),tls.protocol,"trusted ephemeral issuer and anonymous 401");
    stage = "Use invitation";
    await button("Use invitation").click();
    const [project,email,code] = await handoff();
    assert.equal(code.length,43);
    const password = randomBytes(32).toString("hex");
    async function fill() {
      await page.getByLabel("Project ID").fill(project);
      await page.getByLabel("Email",{exact:true}).fill(email);
      await page.getByLabel("Password",{exact:true}).fill(password);
    }
    async function submit(label,action) {
      const response = page.waitForResponse(origin+"/api/access?action="+action);
      await button(label).click();
      assert.equal((await response).status(),200);
    }
    stage = "browser activation";
    await fill();
    await page.getByLabel("Invitation code").fill(code);
    await submit("Accept invitation","activate");
    await page.getByText("Invitation accepted. Sign in to your project.",{exact:true}).waitFor();
    console.log("PASS Use invitation and browser activation");
    stage = "browser login";
    await fill();
    await submit("Sign in","login");
    await page.waitForURL(origin+"/");
    await page.getByRole("heading",{name:"Requirements Workbench"}).waitFor();
    stage = "same project";
    await page.goto(origin+"/access");
    await page.getByRole("heading",{name:"Project administration"}).waitFor();
    await page.getByText(project,{exact:true}).waitFor();
    await page.getByText(/Effective access: Reader/).waitFor();
    await page.getByRole("row").filter({hasText:email}).waitFor();
    console.log("PASS workspace and original administrator project with effective Reader");
    stage = "logout";
    await submit("Sign out","logout");
    await button("Use invitation").waitFor();
    assert.equal(await page.evaluate(async()=> (await fetch("/api/access?action=me")).status),401);
    console.log("PASS logout and subsequent anonymous 401");
  } finally {
    await browser.close();
  }
}

run().catch((error)=>{
  const hint = String(error.message).match(/net::ERR_[A-Z_]+/)?.[0] ?? error.name;
  console.error("Browser check failed at",stage,hint);
  process.exitCode=1;
});
