import { NextRequest, NextResponse } from "next/server";

export async function proxy(request: NextRequest) {
  const path = request.nextUrl.pathname;
  const api = path.startsWith("/api/");
  const origin = process.env.QM_ORIGIN;
  if (!origin?.startsWith("https://")) return new NextResponse(null, {status:503});
  if (!["GET","HEAD"].includes(request.method) && request.headers.get("origin") !== origin)
    return new NextResponse(null, {status:403});
  if (path !== "/access" && path !== "/api/access") {
    const token = request.cookies.get("__Host-qm")?.value;
    const base = new URL(process.env.API_BASE_URL!);
    if (base.protocol !== "https:" && base.hostname !== "127.0.0.1")
      return new NextResponse(null, {status:503});
    const response = token && /^[\w-]{43}$/.test(token) ? await fetch(new URL("/access/me",base), {
      headers:{Cookie:"__Host-qm="+token}, cache:"no-store", redirect:"error"
    }) : null;
    const level = response?.ok ? (await response.json()).effective_level : 0;
    if (api && level === 1 && !["GET", "HEAD"].includes(request.method))
      return NextResponse.json({error:"Access denied"}, {status:403});
    if (!level) {
      if (api) return NextResponse.json({error:"Access denied"}, {status:response?.ok ? 403 : 401});
      return NextResponse.redirect(new URL("/access",origin));
    }
  }
  const next = NextResponse.next();
  next.headers.set("Cache-Control","private, no-store");
  return next;
}

export const config = {matcher:["/((?!_next/static|_next/image|_next/webpack-hmr|_next/hmr|favicon.ico).*)"]};
