import { backend } from "@/lib/backend";
import Access from "./form";

import { Suspense } from "react";
export default function Page() {
  return <Suspense fallback={<p>Loading account…</p>}><Account /></Suspense>;
}

async function Account() {
  const response = await backend("/access/me");
  const user = response.ok ? await response.json() : null;
  const members = user?.admin ? await backend("/access/members").catch(() => null) : null;
  return <Access user={user} members={members?.ok ? await members.json() : null}/>;
}
