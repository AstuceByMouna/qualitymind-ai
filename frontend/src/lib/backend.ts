import { cookies, headers } from "next/headers";

export async function backend(input: string | URL, options: RequestInit = {}) {
  const session = (await cookies()).get("__Host-qm")?.value;
  const base = new URL(process.env.API_BASE_URL!);
  const url = new URL(input, base);
  if (url.origin !== base.origin || url.username || url.password ||
      (url.protocol !== "https:" && url.hostname !== "127.0.0.1")) throw new Error("Invalid backend");
  const outgoing = new Headers(options.headers);

  if (session && /^[\w-]{43}$/.test(session)) outgoing.set("Cookie", "__Host-qm=" + session);
  if (options.method && options.method !== "GET") {
    const origin = (await headers()).get("origin");
    if (!origin || origin !== process.env.QM_ORIGIN) return new Response(null, {status:403});
    outgoing.set("Origin", origin);
    outgoing.set("X-QM-Request", "1");
  }
  return fetch(url, {...options, headers:outgoing, cache:"no-store", redirect:"error"});
}
