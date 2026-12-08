import {backend} from "@/lib/backend";

async function relay(request:Request) {
  const action = new URL(request.url).searchParams.get("action") ?? "";
  const read = request.method === "GET";
  if (!(read ? ["me","members"] : ["activate","login","logout","grant","invite"]).includes(action))
    return new Response(null,{status:404});
  const response = await backend("/access/"+action, read ? {} : {
    method:"POST", headers:{"Content-Type":"application/json"}, body:await request.text()
  });
  const headers = new Headers({"Content-Type":"application/json","Cache-Control":"private, no-store"});
  const cookie = response.headers.get("set-cookie");
  if (cookie) headers.set("Set-Cookie",cookie);
  return new Response(response.body,{headers,status:response.status});
}
export {relay as GET, relay as POST};
