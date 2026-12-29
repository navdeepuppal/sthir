// Phone + PIN sync for NSE Watchlist. Runs free in your own Google account (script.google.com).
// Data is kept in your Google Drive, one small file per phone number.
// After pasting a new version: run "setup" once (allow access), then
// Deploy > Manage deployments > edit > Version: New version > Deploy. The URL stays the same.

var MAX_ACCOUNTS = 5;   // stops strangers filling your Drive; raise it if family members join
var DATA_URL = 'https://navdeepuppal.github.io/watchlist_desk/data.json';
var RANK = {CHEAP: 0, FAIR: 1, COSTLY: 2};

// Run this once from the editor. It asks for permissions and schedules Sunday 9 AM IST.
function setup() {
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'sendWeekly') ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('sendWeekly').timeBased().onWeekDay(ScriptApp.WeekDay.SUNDAY)
    .atHour(9).inTimezone('Asia/Kolkata').create();
  UrlFetchApp.fetch(DATA_URL, {muteHttpExceptions: true});
}

function doPost(e) {
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    return reply(handle(JSON.parse(e.postData.contents)));
  } catch (error) {
    return reply({ok: false, error: 'Server error'});
  } finally {
    lock.releaseLock();
  }
}

function reply(value) {
  return ContentService.createTextOutput(JSON.stringify(value)).setMimeType(ContentService.MimeType.JSON);
}

function hash(text) {
  return Utilities.base64Encode(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, text));
}

function handle(q) {
  var phone = String(q.phone || '');
  if (!/^\+\d{11,15}$/.test(phone)) return {ok: false, error: 'Enter a valid phone number'};
  var props = PropertiesService.getScriptProperties();
  var key = 'acct_' + phone;
  var id = props.getProperty(key);
  var file = id ? DriveApp.getFileById(id) : null;
  var account = file ? JSON.parse(file.getBlob().getDataAsString()) : null;
  function store() { file.setContent(JSON.stringify(account)); }

  if (q.action === 'login' || q.action === 'register') {
    if (!/^\d{4,6}$/.test(String(q.pin || ''))) return {ok: false, error: 'PIN must be 4 to 6 digits'};
    if (!account) {
      if (q.action === 'login') return {ok: false, code: 'new'};
      var count = Object.keys(props.getProperties()).filter(function (k) { return k.indexOf('acct_') === 0; }).length;
      if (count >= MAX_ACCOUNTS) return {ok: false, error: 'This server is not accepting new numbers'};
      var salt = Utilities.getUuid();
      account = {salt: salt, pin: hash(salt + q.pin), fails: 0, lockedUntil: 0, tokens: [], symbols: [], trades: []};
      file = DriveApp.createFile('watchlist-' + phone.slice(-4) + '.json', JSON.stringify(account), 'application/json');
      props.setProperty(key, file.getId());
    } else {
      if (Date.now() < account.lockedUntil) {
        return {ok: false, error: 'Too many wrong PINs. Try again in ' + Math.ceil((account.lockedUntil - Date.now()) / 60000) + ' minutes'};
      }
      if (hash(account.salt + q.pin) !== account.pin) {
        account.fails++;
        // every 5th wrong PIN locks the number, for twice as long each time
        if (account.fails % 5 === 0) account.lockedUntil = Date.now() + 15 * 60000 * Math.pow(2, account.fails / 5 - 1);
        store();
        return {ok: false, error: 'Wrong PIN'};
      }
      account.fails = 0;
    }
    var token = Utilities.getUuid() + Utilities.getUuid();
    account.tokens = account.tokens.concat(hash(token)).slice(-20);
    store();
    return {ok: true, token: token};
  }

  if (!account || account.tokens.indexOf(hash(String(q.token))) < 0) return {ok: false, code: 'auth', error: 'Please log in again'};

  if (q.action === 'logout') {
    account.tokens = account.tokens.filter(function (t) { return t !== hash(String(q.token)); });
    store();
    return {ok: true};
  }

  if (q.action === 'sync') {
    (q.ops || []).forEach(function (op) {   // [symbol, true = add / false = remove]
      var at = account.symbols.indexOf(op[0]);
      if (op[1] && at < 0) account.symbols.push(String(op[0]));
      if (!op[1] && at >= 0) account.symbols.splice(at, 1);
    });
    var byId = {};
    account.trades.concat(q.trades || []).forEach(function (t) {   // newest version of each trade wins
      if (!byId[t.id] || (byId[t.id].u || 0) <= (t.u || 0)) byId[t.id] = t;
    });
    account.trades = Object.keys(byId).sort().map(function (k) { return byId[k]; });
    store();
    return {ok: true, symbols: account.symbols, trades: account.trades, telegram: publicTelegram(account)};
  }

  if (q.action === 'telegramSave') {
    var bot = String(q.bot || '').trim();
    if (!/^\d+:[\w-]+$/.test(bot)) return {ok: false, error: 'That does not look like a bot token'};
    var updates = telegram(bot, 'getUpdates', {});
    if (!updates) return {ok: false, error: 'Telegram rejected the bot token'};
    var chats = updates.map(function (u) { return u.message && u.message.chat; })
      .filter(function (c) { return c && c.type === 'private'; });
    if (!chats.length) return {ok: false, error: 'Open your bot in Telegram, send it "hi", then try again'};
    var chat = chats[chats.length - 1];
    var name = (chat.first_name || chat.username || 'you') + (chat.username ? ' (@' + chat.username + ')' : '');
    if (!telegram(bot, 'sendMessage', {chat_id: chat.id, text: 'Connected to your NSE watchlist. Reports arrive on Sundays about 9 AM.'})) {
      return {ok: false, error: 'Telegram did not accept the test message'};
    }
    account.telegram = {bot: bot, chat: chat.id, name: name, lastSent: '', lastError: ''};
    store();
    return {ok: true, telegram: publicTelegram(account)};
  }

  if (q.action === 'telegramSend') {
    if (!account.telegram) return {ok: false, error: 'Connect Telegram first'};
    var sent = sendReport(account, marketData());
    store();
    return sent ? {ok: true, telegram: publicTelegram(account)} : {ok: false, error: account.telegram.lastError};
  }

  if (q.action === 'telegramOff') {
    delete account.telegram;
    store();
    return {ok: true, telegram: null};
  }
  return {ok: false, error: 'Unknown request'};
}

// The bot token never goes back to the browser.
function publicTelegram(account) {
  var t = account.telegram;
  return t ? {name: t.name, lastSent: t.lastSent, lastError: t.lastError} : null;
}

function telegram(bot, method, params) {
  var r = UrlFetchApp.fetch('https://api.telegram.org/bot' + bot + '/' + method,
    {method: 'post', payload: params, muteHttpExceptions: true});
  var body = JSON.parse(r.getContentText());
  return body.ok ? body.result : null;
}

function marketData() {
  return JSON.parse(UrlFetchApp.fetch(DATA_URL).getContentText());
}

function line(x) {
  var sign = x.k === 'index' ? '' : x.k === 'us' ? '$' : '₹';
  var below = [9, 20, 50].filter(function (n) { return x.close < x['e' + n]; }).join('/');
  return '• ' + x.s + ' ' + sign + x.close.toFixed(2) + ', RSI ' + x.rsi + (below ? ', below EMA ' + below : '');
}

function buildReport(data, symbols) {
  var out = ['Weekly cheap list (prices of ' + data.market_date + ')'];
  var mine = data.stocks.filter(function (x) { return symbols.indexOf(x.s) >= 0; })
    .sort(function (a, b) { return a.score - b.score; });
  if (symbols.length) {
    var moved = mine.filter(function (x) { return x.status !== x.status_w; })
      .sort(function (a, b) { return Math.abs(RANK[b.status] - RANK[b.status_w]) - Math.abs(RANK[a.status] - RANK[a.status_w]); })
      .slice(0, 20).map(function (x) { return '• ' + x.s + ': ' + x.status_w + ' → ' + x.status; });
    var cheap = mine.filter(function (x) { return x.status === 'CHEAP'; }).slice(0, 10).map(line);
    out = out.concat(['', 'Changes in your watchlist'], moved.length ? moved : ['No status changes.']);
    out = out.concat(['', 'Cheap in your watchlist'], cheap.length ? cheap : ['None this week.']);
  }
  var becoming = data.stocks.filter(function (x) {
    return x.liq && x.k !== 'index' && x.k !== 'us' && x.score < x.score_w && x.score <= 45;
  }).sort(function (a, b) { return (a.status !== 'CHEAP') - (b.status !== 'CHEAP') || a.score - b.score; })
    .slice(0, 10).map(line);
  out = out.concat(['', 'Becoming cheap on NSE'], becoming.length ? becoming : ['None this week.']);
  return out.concat(['', 'Technical signals only, not investment advice.']).join('\n');
}

// Changes account.telegram; the caller saves the account.
function sendReport(account, data) {
  var t = account.telegram;
  var ok = telegram(t.bot, 'sendMessage', {chat_id: t.chat, text: buildReport(data, account.symbols).slice(0, 4096)});
  if (ok) t.lastSent = new Date().toISOString();
  t.lastError = ok ? '' : 'Telegram did not accept the report';
  return !!ok;
}

function sendWeekly() {
  var props = PropertiesService.getScriptProperties().getProperties();
  var data = marketData();
  Object.keys(props).filter(function (k) { return k.indexOf('acct_') === 0; }).forEach(function (k) {
    var lock = LockService.getScriptLock();
    lock.waitLock(20000);
    try {
      var file = DriveApp.getFileById(props[k]);
      var account = JSON.parse(file.getBlob().getDataAsString());
      if (account.telegram) {
        sendReport(account, data);
        file.setContent(JSON.stringify(account));
      }
    } catch (error) {
      console.error('Weekly report failed: ' + error.name);
    } finally {
      lock.releaseLock();
    }
  });
}

// Open the web app URL in a browser to check that it is deployed.
function doGet() { return reply({ok: true, service: 'watchlist sync'}); }
