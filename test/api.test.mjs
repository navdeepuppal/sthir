import test from "node:test";
import assert from "node:assert/strict";
import {createHandler} from "../worker.js";

function setup(initialState = {symbols: ["INFY"], trades: [{id: "trade-1", u: 1}]}) {
  let state = initialState;
  const kv = {
    get: async () => state,
    put: async (_key, value) => { state = JSON.parse(value); }
  };
  const env = {
    WATCHLIST_KV: kv,
    SYNC_PASSWORD: "shared-secret",
    APP_ORIGIN: "https://navdeepuppal.github.io"
  };
  return {handler: createHandler(env), state: () => state};
}

test("state endpoint rejects requests without the shared passphrase", async () => {
  const {handler} = setup();
  const response = await handler(new Request("https://watchlist-desk.example.workers.dev/api/state"));
  assert.equal(response.status, 401);
  assert.equal((await response.json()).error, "Enter the sync passphrase");
});

test("state endpoint persists and merges trades for authenticated devices", async () => {
  const {handler, state} = setup();
  const response = await handler(new Request("https://watchlist-desk.example.workers.dev/api/state", {
    method: "PUT",
    headers: {Authorization: "Bearer shared-secret", "Content-Type": "application/json"},
    body: JSON.stringify({symbols: ["tcs", "TCS"], trades: [{id: "trade-2", u: 2}]})
  }));
  const body = await response.json();
  assert.equal(response.status, 200);
  assert.deepEqual(body.symbols, ["TCS"]);
  assert.deepEqual(body.trades.map(trade => trade.id), ["trade-1", "trade-2"]);
  assert.equal(body.telegram.configured, false);
  assert.deepEqual(state().symbols, ["TCS"]);
});
