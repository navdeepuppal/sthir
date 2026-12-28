const EMPTY_STATE = () => ({
  symbols: [],
  trades: [],
  token: "",
  chatId: "",
  recipient: "",
  lastSent: null
});

const json = (body, status = 200, headers = {}) =>
  new Response(JSON.stringify(body), {
    status,
    headers: {"Content-Type": "application/json", ...headers}
  });

function constantTimeEqual(left, right) {
  const a = new TextEncoder().encode(left);
  const b = new TextEncoder().encode(right);
  let mismatch = a.length ^ b.length;
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    mismatch |= (a[i] || 0) ^ (b[i] || 0);
  }
  return mismatch === 0;
}

function mergeTrades(current, incoming) {
  const all = new Map();
  [...current, ...incoming].forEach(trade => {
    if (!trade?.id) return;
    if (!all.has(trade.id) || (all.get(trade.id).u || 0) < (trade.u || 0)) {
      all.set(trade.id, trade);
    }
  });
  return [...all.values()].sort((a, b) => String(a.id).localeCompare(String(b.id)));
}

function publicState(state) {
  return {
    symbols: state.symbols,
    trades: state.trades,
    telegram: {
      configured: !!(state.token && state.chatId),
      recipient: state.recipient,
      last_sent: state.lastSent
    }
  };
}

export function createHandler({env, fetchImpl}) {
  const setting = name => env.get(name);

  function cors(request) {
    const headers = {};
    const origin = request.headers.get("origin");
    if (origin && origin === setting("APP_ORIGIN")) {
      headers["Access-Control-Allow-Origin"] = origin;
      headers.Vary = "Origin";
    }
    headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type, apikey";
    headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, OPTIONS";
    return headers;
  }

  function authorized(request, headers) {
    const expected = setting("SYNC_PASSWORD");
    if (!expected) return json({error: "Sync is not configured on the server"}, 503, headers);
    const supplied = request.headers.get("authorization")?.match(/^Bearer (.*)$/i)?.[1];
    if (supplied === undefined) return json({error: "Enter the sync passphrase"}, 401, headers);
    if (!constantTimeEqual(expected, supplied)) {
      return json({error: "Invalid sync passphrase"}, 401, headers);
    }
    return null;
  }

  async function database(path, options = {}) {
    const url = setting("SUPABASE_URL");
    const key = setting("SUPABASE_SERVICE_ROLE_KEY");
    if (!url || !key) throw new Error("Supabase is not configured on the server");
    const response = await fetchImpl(`${url}/rest/v1/${path}`, {
      ...options,
      headers: {
        apikey: key,
        Authorization: `Bearer ${key}`,
        ...(options.body ? {"Content-Type": "application/json"} : {}),
        ...options.headers
      }
    });
    const body = await response.json().catch(() => null);
    if (!response.ok) {
      throw new Error(body?.message || body?.error || "Supabase database request failed");
    }
    return body;
  }

  async function readState() {
    const rows = await database("watchlist_state?id=eq.1&select=state");
    if (!rows.length) return EMPTY_STATE();
    const state = rows[0].state;
    if (!state || !Array.isArray(state.symbols) || !Array.isArray(state.trades)) {
      throw new Error("Saved sync data is invalid");
    }
    return {...EMPTY_STATE(), ...state};
  }

  async function writeState(state) {
    await database("watchlist_state?on_conflict=id", {
      method: "POST",
      headers: {Prefer: "resolution=merge-duplicates,return=minimal"},
      body: JSON.stringify({id: 1, state, updated_at: new Date().toISOString()})
    });
  }

  async function telegram(token, method, params = {}) {
    const response = await fetchImpl(`https://api.telegram.org/bot${token}/${method}`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(params)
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
    for (const stock of cheap) {
      lines.push(`• ${stock.s} ₹${stock.close.toLocaleString("en-IN", {minimumFractionDigits: 2})} · RSI ${stock.rsi}`);
    }
    lines.push("", "Technical signals only, not investment advice.");
    return lines.join("\n");
  }

  async function sendWeekly() {
    const state = await readState();
    if (!state.token || !state.chatId) return {sent: false, reason: "Telegram is not configured"};
    const dataUrl = setting("TELEGRAM_MARKET_DATA_URL");
    if (!dataUrl) throw new Error("Market data URL is not configured on the server");
    const response = await fetchImpl(dataUrl, {cache: "no-store"});
    if (!response.ok) throw new Error("Could not load the latest market data");
    const data = await response.json();
    await telegram(state.token, "sendMessage", {
      chat_id: state.chatId,
      text: notification(data, state.symbols)
    });
    state.lastSent = new Date().toISOString();
    await writeState(state);
    return {sent: true, last_sent: state.lastSent};
  }

  async function handleState(request, headers) {
    const denied = authorized(request, headers);
    if (denied) return denied;
    if (request.method === "GET") {
      try {
        return json(publicState(await readState()), 200, headers);
      } catch (error) {
        return json({error: error.message || "Could not load synced data"}, 502, headers);
      }
    }
    if (request.method !== "PUT") return json({error: "Method not allowed"}, 405, headers);
    let incoming;
    try {
      incoming = await request.json();
    } catch {
      return json({error: "Invalid watchlist state"}, 400, headers);
    }
    if (!Array.isArray(incoming?.symbols) || !Array.isArray(incoming?.trades)) {
      return json({error: "Invalid watchlist state"}, 400, headers);
    }
    try {
      const state = await readState();
      state.symbols = [...new Set(incoming.symbols.map(symbol => String(symbol).trim().toUpperCase()).filter(Boolean))];
      state.trades = mergeTrades(state.trades, incoming.trades);
      await writeState(state);
      return json(publicState(state), 200, headers);
    } catch (error) {
      return json({error: error.message || "Could not save synced data"}, 502, headers);
    }
  }

  async function handleTelegram(request, path, headers) {
    const denied = authorized(request, headers);
    if (denied) return denied;
    try {
      const state = await readState();
      if (request.method === "POST" && path === "/telegram/connect") {
        const token = (await request.json()).token;
        if (typeof token !== "string" || !/^\d+:[A-Za-z0-9_-]+$/.test(token)) {
          return json({error: "Enter a valid bot token"}, 400, headers);
        }
        const updates = await telegram(token, "getUpdates");
        const message = updates.map(update => update.message)
          .filter(item => item?.chat?.type === "private").at(-1);
        if (!message) return json({error: "Send a message to your bot, then try connecting again"}, 400, headers);
        const name = [message.chat.first_name, message.chat.last_name].filter(Boolean).join(" ") ||
          message.chat.username || "your account";
        await telegram(token, "sendMessage", {
          chat_id: message.chat.id,
          text: "Connected to your watchlist notifications."
        });
        state.token = token;
        state.chatId = message.chat.id;
        state.recipient = name;
        await writeState(state);
        return json(publicState(state), 200, headers);
      }
      if (request.method === "POST" && path === "/telegram/send-weekly") {
        return json(await sendWeekly(), 200, headers);
      }
      return json({error: "Not found"}, 404, headers);
    } catch (error) {
      return json({error: error.message || "Telegram request failed"}, 502, headers);
    }
  }

  return async request => {
    const headers = cors(request);
    if (request.method === "OPTIONS") return new Response(null, {status: 204, headers});

    const pathname = new URL(request.url).pathname;
    const route = pathname.split("/watchlist-api")[1]?.replace(/^\/api(?=\/)/, "") || "/";
    if (route === "/cron/weekly") {
      const secret = setting("CRON_SECRET");
      if (!secret) return json({error: "Cron is not configured"}, 503, headers);
      const supplied = request.headers.get("authorization")?.match(/^Bearer (.*)$/i)?.[1] || "";
      if (!constantTimeEqual(secret, supplied)) return json({error: "Unauthorized"}, 401, headers);
      if (request.method !== "GET") return json({error: "Method not allowed"}, 405, headers);
      try {
        return json(await sendWeekly(), 200, headers);
      } catch (error) {
        return json({error: error.message || "Could not send the report"}, 502, headers);
      }
    }
    if (route === "/state") return handleState(request, headers);
    if (route === "/telegram/connect" || route === "/telegram/send-weekly") {
      return handleTelegram(request, route, headers);
    }
    return json({error: "Not found"}, 404, headers);
  };
}
