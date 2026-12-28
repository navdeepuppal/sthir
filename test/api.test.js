const test = require("node:test");
const assert = require("node:assert/strict");
const handler = require("../api/state");

function response() {
  return {
    headers: {},
    statusCode: 200,
    setHeader(name, value) { this.headers[name] = value; },
    status(code) { this.statusCode = code; return this; },
    json(body) { this.body = body; return this; },
    end() { return this; }
  };
}

test("state endpoint rejects requests without the shared passphrase", async () => {
  process.env.SYNC_PASSWORD = "correct horse battery staple";
  const res = response();
  await handler({method: "GET", headers: {}}, res);
  assert.equal(res.statusCode, 401);
  assert.equal(res.body.error, "Enter the sync passphrase");
});

test("state endpoint persists and merges trades for authenticated devices", async () => {
  process.env.SYNC_PASSWORD = "shared-secret";
  process.env.UPSTASH_REDIS_REST_URL = "https://redis.example";
  process.env.UPSTASH_REDIS_REST_TOKEN = "test-token";
  let state = {symbols: ["INFY"], trades: [{id: "trade-1", u: 1}]};
  global.fetch = async (_url, options) => {
    const [command, key, value] = JSON.parse(options.body);
    assert.equal(key, "account");
    if (command === "GET") return {ok: true, json: async () => ({result: JSON.stringify(state)})};
    assert.equal(command, "SET");
    state = JSON.parse(value);
    return {ok: true, json: async () => ({result: "OK"})};
  };

  const res = response();
  await handler({
    method: "PUT",
    headers: {authorization: "Bearer shared-secret"},
    body: {symbols: ["tcs", "TCS"], trades: [{id: "trade-2", u: 2}]}
  }, res);

  assert.equal(res.statusCode, 200);
  assert.deepEqual(res.body.symbols, ["TCS"]);
  assert.deepEqual(res.body.trades.map(trade => trade.id), ["trade-1", "trade-2"]);
  assert.equal(res.body.telegram.configured, false);
  delete global.fetch;
});
