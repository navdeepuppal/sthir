const crypto = require("node:crypto");

const EMPTY_STATE = () => ({
  symbols: [],
  trades: [],
  token: "",
  chatId: "",
  recipient: "",
  lastSent: null
});

function json(res, status, body) {
  res.status(status).json(body);
}

function cors(req, res) {
  const origin = req.headers.origin;
  if (origin && origin === process.env.APP_ORIGIN) {
    res.setHeader("Access-Control-Allow-Origin", origin);
    res.setHeader("Vary", "Origin");
  }
  res.setHeader("Access-Control-Allow-Headers", "Authorization, Content-Type");
  res.setHeader("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS");
  if (req.method === "OPTIONS") {
    res.status(204).end();
    return true;
  }
  return false;
}

function authorized(req, res) {
  if (cors(req, res)) return false;
  const expected = process.env.SYNC_PASSWORD;
  if (!expected) {
    json(res, 503, {error: "Sync is not configured on the server"});
    return false;
  }
  const supplied = req.headers.authorization?.replace(/^Bearer /, "");
  if (typeof supplied !== "string") {
    json(res, 401, {error: "Enter the sync passphrase"});
    return false;
  }
  const a = Buffer.from(expected);
  const b = Buffer.from(supplied);
  if (a.length !== b.length || !crypto.timingSafeEqual(a, b)) {
    json(res, 401, {error: "Invalid sync passphrase"});
    return false;
  }
  return true;
}

async function redis(command) {
  const url = process.env.UPSTASH_REDIS_REST_URL;
  const token = process.env.UPSTASH_REDIS_REST_TOKEN;
  if (!url || !token) throw new Error("Upstash is not configured on the server");
  const response = await fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json"
    },
    body: JSON.stringify(command)
  });
  const body = await response.json();
  if (!response.ok || body.error) throw new Error(body.error || "Upstash request failed");
  return body.result;
}

async function readState() {
  const saved = await redis(["GET", "account"]);
  if (!saved) return EMPTY_STATE();
  const state = typeof saved === "string" ? JSON.parse(saved) : saved;
  if (!state || !Array.isArray(state.symbols) || !Array.isArray(state.trades)) {
    throw new Error("Saved sync data is invalid");
  }
  return {...EMPTY_STATE(), ...state};
}

async function writeState(state) {
  await redis(["SET", "account", JSON.stringify(state)]);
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

async function telegram(token, method, params = {}) {
  const response = await fetch(`https://api.telegram.org/bot${token}/${method}`, {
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
  const dataUrl = process.env.TELEGRAM_MARKET_DATA_URL;
  if (!dataUrl) throw new Error("Market data URL is not configured on the server");
  const response = await fetch(dataUrl, {cache: "no-store"});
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

async function handleState(req, res) {
  if (!authorized(req, res)) return;
  if (req.method === "GET") {
    try {
      return json(res, 200, publicState(await readState()));
    } catch (error) {
      return json(res, 502, {error: error.message || "Could not load synced data"});
    }
  }
  if (req.method !== "PUT") return json(res, 405, {error: "Method not allowed"});
  const incoming = req.body;
  if (!Array.isArray(incoming?.symbols) || !Array.isArray(incoming?.trades)) {
    return json(res, 400, {error: "Invalid watchlist state"});
  }
  try {
    const state = await readState();
    state.symbols = [...new Set(incoming.symbols.map(s => String(s).trim().toUpperCase()).filter(Boolean))];
    state.trades = mergeTrades(state.trades, incoming.trades);
    await writeState(state);
    return json(res, 200, publicState(state));
  } catch (error) {
    return json(res, 502, {error: error.message || "Could not save synced data"});
  }
}

async function handleTelegram(req, res) {
  if (!authorized(req, res)) return;
  try {
    const state = await readState();
    if (req.method === "POST" && req.url.startsWith("/api/telegram/connect")) {
      const token = req.body?.token;
      if (typeof token !== "string" || !/^\d+:[A-Za-z0-9_-]+$/.test(token)) {
        return json(res, 400, {error: "Enter a valid bot token"});
      }
      const updates = await telegram(token, "getUpdates");
      const message = updates.map(update => update.message)
        .filter(item => item?.chat?.type === "private").at(-1);
      if (!message) return json(res, 400, {error: "Send a message to your bot, then try connecting again"});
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
      return json(res, 200, publicState(state));
    }
    if (req.method === "POST" && req.url.startsWith("/api/telegram/send-weekly")) {
      return json(res, 200, await sendWeekly());
    }
    return json(res, 404, {error: "Not found"});
  } catch (error) {
    return json(res, 502, {error: error.message || "Telegram request failed"});
  }
}

module.exports = {authorized, handleState, handleTelegram, readState, sendWeekly};
