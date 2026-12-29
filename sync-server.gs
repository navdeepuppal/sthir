// Phone + PIN sync for NSE Watchlist. Runs free in your own Google account (script.google.com).
// Data is kept in your Google Drive, one small file per phone number.

var MAX_ACCOUNTS = 5;   // stops strangers filling your Drive; raise it if family members join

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
    return {ok: true, symbols: account.symbols, trades: account.trades};
  }
  return {ok: false, error: 'Unknown request'};
}

// Open the web app URL in a browser to check that it is deployed.
function doGet() { return reply({ok: true, service: 'watchlist sync'}); }
