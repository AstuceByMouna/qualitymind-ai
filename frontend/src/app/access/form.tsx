"use client";
import Link from "next/link";
import {useEffect, useRef, useState, useSyncExternalStore, type FormEvent} from "react";

type Grant = {level:number; admin:boolean};
const roles = ["No business access","Reader","Contributor","QA Lead"];
const field = "block w-full rounded border p-2";
const button = "rounded bg-sky-800 px-4 py-2 text-white";

export default function Access({user,members}:{user:(Grant & {project:string})|null;members:(Grant & {email:string})[]}) {
  const [message,setMessage] = useState("");
  const status = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (message) status.current?.focus();
  }, [message]);
  const [activate,setActivate] = useState(false);
  const [pending,setBusy] = useState(false);
  const ready = useSyncExternalStore(() => () => {}, () => true, () => false);
  const busy = pending || !ready;
  async function submit(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = Object.fromEntries(new FormData(form));
    const action = (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value");
    const data = user ? {email:values.email,level:Number(values.level),admin:!!values.admin} : values;
    setBusy(true);
    setMessage("");
    try {
      const response = await fetch("/api/access?action="+action,{method:"POST",
        headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
      if (!response.ok) throw new Error();
      if (action === "invite") setMessage(`Invitation pending for ${values.email}. A separate QA operator delivers the invitation code privately within 24 hours.`);
      else if (action === "activate") {
        form.reset(); setActivate(false); setMessage("Invitation accepted. Sign in to your project.");
      } else location.replace(action === "login" ? "/" : "/access");
    } catch { setMessage("Request denied or unavailable. Check your details and try again later."); }
    finally {setBusy(false);}
  }
  const email = <label>Email<input disabled={!ready} className={field} name="email" type="email" autoComplete="username" required/></label>;
  return <main className="mx-auto my-10 w-full max-w-lg space-y-5 rounded border p-6">
    <h1 className="text-2xl font-semibold">Project access</h1>
    <p ref={status} role="status" tabIndex={-1} className={message ? "rounded border border-sky-700 p-3" : "sr-only"}>{message}</p>
    {user ? <>
      <p>{user.project} · {roles[user.level]} {user.admin && "· Administrator"}</p>
      {!!user.level && <Link href="/" className="underline">Open workspace</Link>}
      <form method="post" onSubmit={submit}><button disabled={busy} className={button} value="logout">Sign out</button></form>
      {user.admin && <>
        <h2>Project members</h2>
        <ul>{members.map(m=><li key={m.email}>{m.email} · {roles[m.level]} {m.admin && "· Administrator"}</li>)}</ul>
        <form method="post" onSubmit={submit} className="grid gap-4">
          {email}
          <label>Business permission<select className={field} name="level">{roles.map((r,i)=><option key={i} value={i}>{r}</option>)}</select></label>
          <label><input disabled={!ready} type="checkbox" name="admin"/> Administrator</label>
          <button className={button} disabled={busy} value="invite">Issue or replace invitation</button>
          <p>Updating access ends existing project sessions. Clearing both permissions removes access and cancels invitations.</p>
          <button disabled={busy} className={button} value="grant">Update access</button>
        </form>
      </>}
    </> : <form method="post" className="grid gap-4" onSubmit={submit}>
      <label>Project ID<input disabled={!ready} className={field} required name="project"/></label>
      {email}
      <label>Password<input disabled={!ready} className={field} required name="password" type="password" minLength={15} maxLength={128} autoComplete={activate?"new-password":"current-password"}/></label>
      {activate && <><p>Use your existing password or choose at least 15 characters for a new account.</p>
        <label>Invitation code<input disabled={!ready} required className={field} name="token" autoComplete="off"/></label></>}
      <button className={button} disabled={busy} value={activate?"activate":"login"}>{activate?"Accept invitation":"Sign in"}</button>
      <button type="button" disabled={busy} className="underline" onClick={()=>{setActivate(!activate);setMessage("")}}>{activate?"Back to sign in":"Use invitation"}</button>
    </form>}

  </main>;
}
