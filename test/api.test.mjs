import test from "node:test";
import assert from "node:assert/strict";
import {createHandler} from "../supabase/functions/watchlist-api/handler.js";

function setup(initialState = {symbols: ["INFY"], trades: [{id: "trade-1", u: 1}]}) {
  let state = initialState;
  const env = new Map([
    ["SYNC_PASSWORD", "shared-secret"],
    ["SUPABASE_URL", "https://project.supabase.co"],
    ["SUPABASE_SERVICE_ROLE_KEY", "service-key"],
    ["APP_ORIGIN", "https://navdeepuppal.github.io"]
  ]);
  const fetchImpl = async (url, options = {}) => {
    if (url.includes("/rest/v1/watchlist_state")) {
      if (options.method === "POST") {
        state = JSON.parse(options.body).state;
        return Response.json(null, {status: 201});
      }
      return Response.json(state ? [{state}] : []);
    }
    throw new Error(`Unexpected request: ${url}`);
  };
  return {handler: createHandler({env: {get: key => env.get(key)}, fetchImpl}), state: () => state};
}

test("state endpoint rejects requests without the shared passphrase", async () => {
  const {handler} = setup();
  const response = await handler(new Request("https://project.supabase.co/functions/v1/watchlist-api/api/state"));
  assert.equal(response.status, 401);
  assert.equal((await response.json()).error, "Enter the sync passphrase");
});

test("state endpoint persists and merges trades for authenticated devices", async () => {
  const {handler, state} = setup();
  const response = await handler(new Request("https://project.supabase.co/functions/v1/watchlist-api/api/state", {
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
