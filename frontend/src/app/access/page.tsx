import { backend } from "@/lib/backend";
import Access from "./form";

export default async function Page() {
  const response = await backend("/access/me");
  const user = response.ok ? await response.json() : null;
  const members = user?.admin ? await backend("/access/members") : null;
  return <Access user={user} members={members?.ok ? await members.json() : []}/>;
}
