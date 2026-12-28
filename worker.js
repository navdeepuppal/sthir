const EMPTY_STATE = {
  symbols: [],
  trades: [],
  token: "",
  chatId: "",
  recipient: "",
  lastSent: null
};

const json = (body, status = 200, headers = {}) => new Response(JSON.stringify(body), {
  status,
  headers: {"Content-Type": "application/json", ...headers}
});

function mergeTrades(a, b) {
  const all = new Map();
  [...a, ...b].forEach(trade => {
    if (!trade?.id) return;
    if (!all.has(trade.id) || (all.get(trade.id).u || 0) < (trade.u || 0)) all.set(trade.id, trade);
  });
  return [...all.values()].sort((x, y) => String(x.id).localeCompare(String(y.id)));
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

function safeEqual(a, b) {
  const left = new TextEncoder().encode(a);
  const right = new TextEncoder().encode(b);
  let mismatch = left.length ^ right.length;
  for (let i = 0; i < Math.max(left.length, right.length); i++) mismatch |= (left[i] || 0) ^ (right[i] || 0);
  return mismatch === 0;
}

export function createHandler(env, fetchImpl = fetch) {
  const cors = request => {
    const headers = {
      "Access-Control-Allow-Headers": "Authorization, Content-Type",
      "Access-Control-Allow-Methods": "GET, POST, PUT, OPTIONS"
    };
    const origin = request.headers.get("Origin");
    if (origin && origin === env.APP_ORIGIN) {
      headers["Access-Control-Allow-Origin"] = origin;
      headers.Vary = "Origin";
    }
    return headers;
  };

  const authorize = (request, headers, secret, missingMessage) => {
    if (!secret) return json({error: "Sync is not configured on the server"}, 503, headers);
    const supplied = request.headers.get("Authorization")?.match(/^Bearer (.*)$/i)?.[1];
    if (!supplied) return json({error: missingMessage}, 401, headers);
    if (!safeEqual(secret, supplied)) return json({error: "Invalid sync passphrase"}, 401, headers);
    return null;
  };

  const readState = async () => {
    const saved = await env.WATCHLIST_KV.get("watchlist-state", "json");
    if (!saved) return {...EMPTY_STATE};
    return {...EMPTY_STATE, ...saved};
  };

  const writeState = async state => env.WATCHLIST_KV.put("watchlist-state", JSON.stringify(state));

  const telegram = async (token, method, params = {}) => {
    const response = await fetchImpl(`https://api.telegram.org/bot${token}/${method}`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(params)
    });
    const result = await response.json();
    if (!response.ok || !result.ok) throw new Error(result.description || "Telegram request failed");
    return result.result;
  };

  const sendWeekly = async () => {
    const state = await readState();
    if (!state.token || !state.chatId) return {sent: false, reason: "Telegram is not configured"};
    if (!env.TELEGRAM_MARKET_DATA_URL) throw new Error("Market data URL is not configured");
    const response = await fetchImpl(env.TELEGRAM_MARKET_DATA_URL, {cache: "no-store"});
    if (!response.ok) throw new Error("Could not load the latest market data");
    const data = await response.json();
    const bySymbol = new Map((data.stocks || []).map(stock => [stock.s, stock]));
    const cheap = state.symbols.map(symbol => bySymbol.get(symbol))
      .filter(stock => stock?.status === "CHEAP")
      .sort((a, b) => a.score - b.score).slice(0, 20);
    const lines = [`Buy Cheap · prices of ${data.market_date}`];
    if (!cheap.length) lines.push("", "No stocks in your Buy Cheap list right now.");
    for (const stock of cheap) {
      lines.push(`• ${stock.s} ₹${stock.close.toLocaleString("en-IN", {minimumFractionDigits: 2})} · RSI ${stock.rsi}`);
    }
    lines.push("", "Technical signals only, not investment advice.");
    await telegram(state.token, "sendMessage", {chat_id: state.chatId, text: lines.join("\n")});
    state.lastSent = new Date().toISOString();
    await writeState(state);
    return {sent: true, last_sent: state.lastSent};
  };

  return async request => {
    const headers = cors(request);
    if (request.method === "OPTIONS") return new Response(null, {status: 204, headers});
    const url = new URL(request.url);

    if (url.pathname === "/cron/weekly") {
      const denied = authorize(request, headers, env.CRON_SECRET, "Unauthorized");
      if (denied) return denied;
      if (request.method !== "GET") return json({error: "Method not allowed"}, 405, headers);
      try { return json(await sendWeekly(), 200, headers); }
      catch (error) { return json({error: error.message || "Could not send the report"}, 502, headers); }
    }

    if (url.pathname === "/api/state") {
      const denied = authorize(request, headers, env.SYNC_PASSWORD, "Enter the sync passphrase");
      if (denied) return denied;
      try {
        if (request.method === "GET") return json(publicState(await readState()), 200, headers);
        if (request.method !== "PUT") return json({error: "Method not allowed"}, 405, headers);
        const incoming = await request.json();
        if (!Array.isArray(incoming?.symbols) || !Array.isArray(incoming?.trades)) {
          return json({error: "Invalid watchlist state"}, 400, headers);
        }
        const state = await readState();
        state.symbols = [...new Set(incoming.symbols.map(symbol => String(symbol).trim().toUpperCase()).filter(Boolean))];
        state.trades = mergeTrades(state.trades, incoming.trades);
        await writeState(state);
        return json(publicState(state), 200, headers);
      } catch (error) {
        return json({error: error.message || "Could not save synced data"}, 502, headers);
      }
    }

    if (url.pathname === "/api/telegram/connect" || url.pathname === "/api/telegram/send-weekly") {
      const denied = authorize(request, headers, env.SYNC_PASSWORD, "Enter the sync passphrase");
      if (denied) return denied;
      try {
        const state = await readState();
        if (url.pathname === "/api/telegram/connect" && request.method === "POST") {
          const {token} = await request.json();
          if (typeof token !== "string" || !/^\d+:[A-Za-z0-9_-]+$/.test(token)) {
            return json({error: "Enter a valid bot token"}, 400, headers);
          }
          const updates = await telegram(token, "getUpdates");
          const message = updates.map(update => update.message).filter(item => item?.chat?.type === "private").at(-1);
          if (!message) return json({error: "Send a message to your bot, then try connecting again"}, 400, headers);
          state.token = token;
          state.chatId = message.chat.id;
          state.recipient = [message.chat.first_name, message.chat.last_name].filter(Boolean).join(" ") ||
            message.chat.username || "your account";
          await telegram(token, "sendMessage", {chat_id: state.chatId, text: "Connected to your watchlist notifications."});
          await writeState(state);
          return json(publicState(state), 200, headers);
        }
        if (url.pathname === "/api/telegram/send-weekly" && request.method === "POST") {
          return json(await sendWeekly(), 200, headers);
        }
        return json({error: "Method not allowed"}, 405, headers);
      } catch (error) {
        return json({error: error.message || "Telegram request failed"}, 502, headers);
      }
    }

    return json({error: "Not found"}, 404, headers);
  };
}

export default {
  fetch(request, env, ctx) {
    return createHandler(env)(request);
  }
};
