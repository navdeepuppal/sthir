// Sign in with Google. GET gives the login page the Client ID; POST checks Google's signed token and
// opens a session. With a session in the request, it links that Google account instead.
const URL_BASE = Deno.env.get("SUPABASE_URL")!;
const KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const CORS = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*" };
const auth = { apikey: KEY, Authorization: `Bearer ${KEY}`, "Content-Type": "application/json" };
const reply = (body: unknown, status = 200) => Response.json(body, { status, headers: CORS });

async function clientId() {
  const r = await fetch(`${URL_BASE}/rest/v1/app_secrets?name=eq.GOOGLE_CLIENT_ID&select=value`, { headers: auth });
  return r.ok ? ((await r.json())[0]?.value ?? "").trim() : "";
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  const id = await clientId();
  if (req.method === "GET") return reply({ client_id: id });
  if (!id) return reply({ error: "Google sign-in is not set up yet." }, 503);

  const { credential, session } = await req.json();
  const check = await fetch(`https://oauth2.googleapis.com/tokeninfo?id_token=${encodeURIComponent(credential ?? "")}`);
  const who = check.ok ? await check.json() : null;
  if (!who || who.aud !== id || !["accounts.google.com", "https://accounts.google.com"].includes(who.iss) ||
      who.email_verified !== "true" || Number(who.exp) * 1000 < Date.now()) {
    return reply({ error: "Google could not confirm this sign-in." });
  }
  const r = await fetch(`${URL_BASE}/rest/v1/rpc/google_login`, {
    method: "POST", headers: auth, body: JSON.stringify({ p_email: who.email.toLowerCase(), p_session: session ?? null }),
  });
  return r.ok ? reply(await r.json()) : reply({ error: "Could not sign in. Try again." }, 502);
});
