const enc = new TextEncoder();
const b64url = bytes => btoa(String.fromCharCode(...new Uint8Array(bytes)))
  .replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
const decode64url = value => Uint8Array.from(atob(value.replaceAll("-", "+").replaceAll("_", "/")), c => c.charCodeAt(0));
const json = (body, status = 200) => new Response(JSON.stringify(body), {
  status, headers: {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"}
});

function cors(request, env, response) {
  const origin = request.headers.get("Origin");
  if (origin && origin !== new URL(env.APP_ORIGIN).origin) return response;
  const headers = new Headers(response.headers);
  if (origin) {
    headers.set("Access-Control-Allow-Origin", origin);
    headers.set("Vary", "Origin");
  }
  headers.set("Access-Control-Allow-Headers", "Authorization, Content-Type");
  headers.set("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS");
  return new Response(response.body, {status: response.status, headers});
}

async function sign(value, secret) {
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), {name: "HMAC", hash: "SHA-256"}, false, ["sign"]);
  return b64url(await crypto.subtle.sign("HMAC", key, enc.encode(value)));
}

async function session(login, env) {
  const payload = b64url(enc.encode(JSON.stringify({
    login, exp: Math.floor(Date.now() / 1000) + 60 * 60 * 24 * 30
  })));
  const body = `v1.${payload}`;
  return `${body}.${await sign(body, env.SESSION_SECRET)}`;
}

async function authenticated(request, env) {
  const token = request.headers.get("Authorization")?.replace(/^Bearer /, "");
  if (!token) return false;
  const [version, payload, signature, extra] = token.split(".");
  if (version !== "v1" || !payload || !signature || extra) return false;
  if (await sign(`${version}.${payload}`, env.SESSION_SECRET) !== signature) return false;
  try {
    const claims = JSON.parse(new TextDecoder().decode(decode64url(payload)));
    return claims.login === env.OWNER_LOGIN.toLowerCase() && claims.exp > Date.now() / 1000;
  } catch {
    return false;
  }
}

async function readState(env) {
  const saved = await env.STATE.get("account", "json");
  if (saved) return saved;
  const state = {symbols: [], trades: [], token: "", chatId: "", recipient: "", lastSent: null};
  if (env.LEGACY_STATE_URL) {
    const response = await fetch(env.LEGACY_STATE_URL);
    if (response.ok) {
      const legacy = await response.json();
      if (Array.isArray(legacy.symbols)) state.symbols = [...new Set(legacy.symbols.map(s => String(s).toUpperCase()))];
    }
  }
  await env.STATE.put("account", JSON.stringify(state));
  return state;
}
function mergeTrades(current, incoming) {
  const all = new Map();
  [...current, ...incoming].forEach(trade => {
    if (!trade?.id) return;
    if (!all.has(trade.id) || (all.get(trade.id).u || 0) < (trade.u || 0)) all.set(trade.id, trade);
  });
  return [...all.values()].sort((a, b) => String(a.id).localeCompare(String(b.id)));
}
const publicState = state => ({
  symbols: state.symbols, trades: state.trades,
  telegram: {configured: !!(state.token && state.chatId), recipient: state.recipient, last_sent: state.lastSent}
});

async function telegram(token, method, params = {}) {
  const response = await fetch(`https://api.telegram.org/bot${token}/${method}`, {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(params)
  });
  const result = await response.json();
  if (!response.ok || !result.ok) throw new Error(result.description || "Telegram request failed");
  return result.result;
}

function notification(data, symbols) {
  const bySymbol = new Map((data.stocks || []).map(stock => [stock.s, stock]));
  const cheap = symbols.map(symbol => bySymbol.get(symbol)).filter(stock => stock?.status === "CHEAP")
    .sort((a, b) => a.score - b.score).slice(0, 20);
  const lines = [`Buy Cheap · prices of ${data.market_date}`];
  if (!cheap.length) lines.push("", "No stocks in your Buy Cheap list right now.");
  for (const stock of cheap) lines.push(`• ${stock.s} ₹${stock.close.toLocaleString("en-IN", {minimumFractionDigits: 2})} · RSI ${stock.rsi}`);
  lines.push("", "Technical signals only, not investment advice.");
  return lines.join("\n");
}

async function sendWeekly(env) {
  const state = await readState(env);
  if (!state.token || !state.chatId) return {sent: false, reason: "Telegram is not configured"};
  const response = await fetch(`${env.APP_ORIGIN}/data.json?t=${Date.now()}`, {cache: "no-store"});
  if (!response.ok) throw new Error("Could not load the latest market data");
  const data = await response.json();
  await telegram(state.token, "sendMessage", {chat_id: state.chatId, text: notification(data, state.symbols)});
  state.lastSent = new Date().toISOString();
  await env.STATE.put("account", JSON.stringify(state));
  return {sent: true, last_sent: state.lastSent};
}

async function handle(request, env) {
  const url = new URL(request.url);
  if (request.method === "OPTIONS") return new Response(null, {status: 204});

  if (url.pathname === "/login" && request.method === "GET") {
    const state = crypto.randomUUID();
    const callback = `${url.origin}/auth/callback`;
    const redirect = new URL("https://github.com/login/oauth/authorize");
    redirect.search = new URLSearchParams({
      client_id: env.GITHUB_CLIENT_ID, redirect_uri: callback, scope: "read:user", state
    });
    return new Response(null, {status: 302, headers: {
      Location: redirect, "Set-Cookie": `oauth_state=${state}; Path=/auth/callback; HttpOnly; Secure; SameSite=Lax; Max-Age=600`
    }});
  }

  if (url.pathname === "/auth/callback" && request.method === "GET") {
    const cookie = request.headers.get("Cookie") || "";
    const expected = cookie.match(/(?:^|; )oauth_state=([^;]+)/)?.[1];
    const state = url.searchParams.get("state");
    const clearCookie = "oauth_state=; Path=/auth/callback; HttpOnly; Secure; SameSite=Lax; Max-Age=0";
    if (!expected || !state || expected !== state || !url.searchParams.get("code")) {
      return Response.redirect(`${env.APP_ORIGIN}/#login_error=Sign-in%20could%20not%20be%20verified`, 302);
    }
    const exchange = await fetch("https://github.com/login/oauth/access_token", {
      method: "POST", headers: {"Accept": "application/json", "Content-Type": "application/json"},
      body: JSON.stringify({client_id: env.GITHUB_CLIENT_ID, client_secret: env.GITHUB_CLIENT_SECRET,
        code: url.searchParams.get("code"), redirect_uri: `${url.origin}/auth/callback`})
    });
    const credentials = await exchange.json();
    if (!exchange.ok || !credentials.access_token) {
      return new Response("GitHub sign-in failed", {status: 401, headers: {"Set-Cookie": clearCookie}});
    }
    const profileResponse = await fetch("https://api.github.com/user", {
      headers: {Authorization: `Bearer ${credentials.access_token}`, "User-Agent": "Watchlist-Desk"}
    });
    const profile = await profileResponse.json();
    if (!profileResponse.ok || profile.login?.toLowerCase() !== env.OWNER_LOGIN.toLowerCase()) {
      return new Response("This GitHub account is not allowed to use this private watchlist.", {
        status: 403, headers: {"Set-Cookie": clearCookie}
      });
    }
    const headers = new Headers({Location: `${env.APP_ORIGIN}/#session=${await session(profile.login.toLowerCase(), env)}`,
      "Set-Cookie": clearCookie});
    return new Response(null, {status: 302, headers});
  }

  if (url.pathname.startsWith("/api/") && !await authenticated(request, env)) return json({error: "Sign in with GitHub first"}, 401);

  if (url.pathname === "/api/state" && request.method === "GET") {
    return json(publicState(await readState(env)));
  }
  if (url.pathname === "/api/state" && request.method === "PUT") {
    const incoming = await request.json();
    if (!Array.isArray(incoming.symbols) || !Array.isArray(incoming.trades)) return json({error: "Invalid watchlist state"}, 400);
    const state = await readState(env);
    state.symbols = [...new Set(incoming.symbols.map(s => String(s).trim().toUpperCase()).filter(Boolean))];
    state.trades = mergeTrades(state.trades, incoming.trades);
    await env.STATE.put("account", JSON.stringify(state));
    return json(publicState(state));
  }
  if (url.pathname === "/api/telegram/connect" && request.method === "POST") {
    const {token} = await request.json();
    if (typeof token !== "string" || !/^\d+:[A-Za-z0-9_-]+$/.test(token)) return json({error: "Enter a valid bot token"}, 400);
    try {
      const updates = await telegram(token, "getUpdates");
      const message = updates.map(update => update.message).filter(item => item?.chat?.type === "private").at(-1);
      if (!message) return json({error: "Send a message to your bot, then try connecting again"}, 400);
      const name = [message.chat.first_name, message.chat.last_name].filter(Boolean).join(" ") ||
        message.chat.username || "your account";
      await telegram(token, "sendMessage", {chat_id: message.chat.id, text: "Connected to your watchlist notifications."});
      const state = await readState(env);
      state.token = token; state.chatId = message.chat.id; state.recipient = name;
      await env.STATE.put("account", JSON.stringify(state));
      return json(publicState(state));
    } catch (error) {
      return json({error: error.message || "Telegram connection failed"}, 502);
    }
  }
  if (url.pathname === "/api/telegram/send-weekly" && request.method === "POST") {
    try { return json(await sendWeekly(env)); }
    catch (error) { return json({error: error.message || "Could not send the report"}, 502); }
  }
  return json({error: "Not found"}, 404);
}

export default {
  async fetch(request, env) {
    const response = await handle(request, env);
    return cors(request, env, response);
  },
  async scheduled(_event, env, ctx) {
    ctx.waitUntil(sendWeekly(env));
  }
};
