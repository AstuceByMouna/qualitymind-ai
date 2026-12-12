"use client";

import Link from "next/link";
import {useRouter} from "next/navigation";
import {useEffect, useRef, useState, useSyncExternalStore, type FormEvent} from "react";
import styles from "./dashboard.module.css";

export interface Member {email: string; level: number; effective_level: number; admin: boolean}
interface Props {project: string; level: number; effectiveLevel: number; members: Member[] | null}
const roles = ["None assigned", "Reader", "Contributor", "QA Lead"];
const palette = ["#778481", "#459b8b", "#237f70", "#154d45"];
const subscribe = () => () => {};

export default function Dashboard({project, level, effectiveLevel, members}: Props) {
  const router = useRouter();
  const [mode, setMode] = useState<"invite" | "grant">("invite");
  const [email, setEmail] = useState("");
  const [permission, setPermission] = useState(0);
  const [admin, setAdmin] = useState(false);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{message:string; error:boolean} | null>(null);
  const notice = useRef<HTMLParagraphElement>(null);
  const address = useRef<HTMLInputElement>(null);
  const ready = useSyncExternalStore(subscribe, () => true, () => false);
  useEffect(() => { if (feedback) notice.current?.focus(); }, [feedback]);

  function select(next: typeof mode, member?: Member) {
    setMode(next);
    setEmail(member?.email ?? "");
    setPermission(member?.level ?? 0);
    setAdmin(member?.admin ?? false);
    setFeedback(null);
    address.current?.focus();
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !ready) return;
    setBusy(true);
    setFeedback(null);
    try {
      const response = await fetch("/api/access?action=" + mode, {
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({email, level:permission, admin})
      });
      if (!response.ok) throw new Error();
      setFeedback({message:mode === "invite"
        ? `Invitation pending for ${email}. A separate QA operator delivers the code privately within 24 hours.`
        : `Project access updated for ${email}.`, error:false});
      if (mode === "grant") router.refresh();
    } catch {
      setFeedback({message:"Request denied or unavailable. Check the address and permissions.",error:true});
    } finally { setBusy(false); }
  }

  async function logout() {
    setBusy(true);
    try {
      const response = await fetch("/api/access?action=logout",{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"});
      if (!response.ok) throw new Error();
      location.replace("/access");
    } catch {
      setBusy(false);
      setFeedback({message:"Sign out failed. Please try again.",error:true});
    }
  }

  return <main className={styles.page}>
    <div className={styles.wrap}>
      <header className={styles.header}>
        <div><span className={styles.brand}>QualityMind AI</span>
          <h1>Project administration</h1>
          <p className={styles.project}>Project ID <code>{project}</code></p>
          <p className={styles.project}>Assigned role: {roles[level]} · Effective access: {roles[effectiveLevel]}</p>
        </div>
        <div className={styles.tools}>
          {effectiveLevel > 0 && <Link href="/">Open workspace</Link>}
          <button type="button" onClick={logout} disabled={busy || !ready}>Sign out</button>
        </div>
      </header>
      <p ref={notice} role="status" tabIndex={-1} className={feedback ? (feedback.error ? styles.error : styles.success) : "sr-only"}>{feedback?.message}</p>
      <div className={styles.summary}>
        <section className={styles.stat}><h2>Project members</h2><strong>{members?.length ?? "Unavailable"}</strong></section>
        <section className={styles.stat}><h2>Administrators</h2><strong>{members?.filter(m => m.admin).length ?? "Unavailable"}</strong></section>
        <section className={styles.roles}><h2>Assigned business roles</h2>
          {members ? <ul>{roles.map((role,index) => {
            const count = members.filter(m => m.level === index).length;
            return <li key={role}><span>{role}</span><div aria-hidden="true" className={styles.track}><i style={{width:`${members.length ? 100 * count / members.length : 0}%`,background:palette[index]}}/></div><b>{count}</b></li>;
          })}</ul> : <p>Distribution unavailable.</p>}
        </section>
      </div>
      <div className={styles.columns}>
        <section className={styles.panel}><h2>Member directory</h2>
          {members === null ? <p role="status">Member data is unavailable. <button type="button" className={styles.link} onClick={() => router.refresh()}>Try again</button></p>
          : members.length === 0 ? <p>No project members.</p>
          : <div className={styles.scroll} role="region" aria-label="Project members table" tabIndex={0}>
            <table><caption className="sr-only">Current project members and their permissions</caption>
              <thead><tr><th scope="col">Email</th><th scope="col">Assigned role</th><th scope="col">Effective access</th><th scope="col">Administrator</th><th scope="col"><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>{members.map(m => <tr key={m.email}><th scope="row">{m.email}</th><td><span className={styles.role}>{roles[m.level]}</span></td><td>{roles[m.effective_level]}</td><td>{m.admin ? "Yes" : "No"}</td>
                <td><button type="button" disabled={busy || !ready} className={styles.link} aria-label={`Edit access for ${m.email}`} onClick={() => select("grant",m)}>Edit</button></td></tr>)}</tbody>
            </table>
          </div>}
        </section>
        <section className={styles.panel}><h2>Manage access</h2>
          <div className={styles.switches} role="group" aria-label="Access action">
            <button type="button" disabled={busy || !ready} aria-pressed={mode==="invite"} onClick={()=>select("invite")}>Invite</button>
            <button type="button" disabled={busy || !ready} aria-pressed={mode==="grant"} onClick={()=>select("grant")}>Update</button>
          </div>
          <form method="post" onSubmit={submit}>
            <fieldset disabled={busy || !ready}>
              <label>Email<input ref={address} type="email" required value={email} onChange={e=>setEmail(e.target.value)} autoComplete="off"/></label>
              <label><span id="business-permission-label">Business permission</span><select aria-labelledby="business-permission-label" value={permission} onChange={e=>setPermission(Number(e.target.value))}>{roles.map((r,i)=><option key={r} value={i}>{r}</option>)}</select></label>
              <label className={styles.check}><input type="checkbox" checked={admin} onChange={e=>setAdmin(e.target.checked)}/> Administrator</label>
              <p className={styles.help}>{mode==="invite" ? "Choose a business permission, administrator access, or both." : "Updating access ends this member’s project sessions. Clearing both permissions removes access and cancels invitations."}</p>
              <button className={styles.primary} disabled={mode==="invite" && !permission && !admin}>{mode==="invite" ? "Issue or replace invitation" : "Update access"}</button>
            </fieldset>
          </form>
        </section>
      </div>
    </div>
  </main>;
}
