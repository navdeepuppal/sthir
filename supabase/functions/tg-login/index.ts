// Telegram bot that proves a user owns a phone number. The user shares their own contact and gets a
// 6-digit code to type on the login page. Needs TG_LOGIN_TOKEN (from @BotFather), saved either as a
// function secret or in the private app_secrets table.
const URL_BASE = Deno.env.get("SUPABASE_URL")!;
const KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
let TOKEN = Deno.env.get("TG_LOGIN_TOKEN") ?? "";
async function loadToken() {
  if (TOKEN) return;
  const r = await fetch(`${URL_BASE}/rest/v1/app_secrets?name=eq.TG_LOGIN_TOKEN&select=value`, {
    headers: { apikey: KEY, Authorization: `Bearer ${KEY}` },
  });
  if (r.ok) TOKEN = ((await r.json())[0]?.value ?? "").trim();
}
const CORS = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*" };

async function tg(method: string, body: unknown = {}) {
  const r = await fetch(`https://api.telegram.org/bot${TOKEN}/${method}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  return await r.json();
}
// Telegram sends this with every update, so nobody else can post fake contacts here.
async function hookSecret() {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode("hook:" + TOKEN));
  return [...new Uint8Array(hash)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  await loadToken();
  if (!TOKEN) return Response.json({ error: "not set up" }, { status: 503, headers: CORS });

  // The login page asks for the bot's name; this also keeps the webhook pointed here.
  if (req.method === "GET") {
    const me = await tg("getMe");
    const set = await tg("setWebhook", {
      url: `${URL_BASE}/functions/v1/tg-login`, secret_token: await hookSecret(), allowed_updates: ["message"],
    });
    if (!me.ok || !set.ok) return Response.json({ error: "bot unavailable" }, { status: 502, headers: CORS });
    return Response.json({ bot: me.result.username }, { headers: CORS });
  }

  if (req.headers.get("x-telegram-bot-api-secret-token") !== await hookSecret()) {
    return new Response("no", { status: 401 });
  }
  const m = (await req.json()).message;
  if (!m || m.chat.type !== "private") return new Response("ok");
  const say = (text: string, reply_markup?: unknown) => tg("sendMessage", { chat_id: m.chat.id, text, reply_markup });
  const ask = { keyboard: [[{ text: "📱 Share my number", request_contact: true }]], resize_keyboard: true, one_time_keyboard: true };

  if (!m.contact) {
    await say("STHIR login.\n\nTap “Share my number” below to get your verification code.", ask);
  } else if (m.contact.user_id !== m.from.id) {
    await say("Please share your own number, using the button below.", ask);
  } else {
    const digits = m.contact.phone_number.replace(/\D/g, "");
    if (!/^91\d{10}$/.test(digits)) {
      await say("Only Indian (+91) numbers are supported.", { remove_keyboard: true });
    } else {
      const r = await fetch(`${URL_BASE}/rest/v1/rpc/tg_code`, {
        method: "POST", headers: { apikey: KEY, Authorization: `Bearer ${KEY}`, "Content-Type": "application/json" },
        body: JSON.stringify({ p_phone: digits.slice(2) }),
      });
      await say(r.ok
        ? `Your STHIR code is ${await r.json()}\n\nIt works for 10 minutes. Type it only on the STHIR login page and never share it with anyone.`
        : "Could not create a code. Please try again.", { remove_keyboard: true });
    }
  }
  return new Response("ok");
});
