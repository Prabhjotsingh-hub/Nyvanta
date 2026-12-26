import assert from "node:assert/strict";
import test from "node:test";

// Mirrors the single-flight + generation-counter state machine in lib/auth-context.tsx
function createSingleFlightController(refreshFn) {
  let inFlight = null;
  let generation = 0;
  let token = null;
  let user = null;

  const refresh = () => {
    if (inFlight !== null) {
      return inFlight;
    }
    const expectedGen = generation;
    const p = (async () => {
      try {
        const res = await refreshFn();
        if (generation === expectedGen) {
          token = res.access_token;
          user = res.user;
          return token;
        }
        return null;
      } catch {
        if (generation === expectedGen) {
          token = null;
          user = null;
        }
        return null;
      } finally {
        if (inFlight === p) {
          inFlight = null;
        }
      }
    })();
    inFlight = p;
    return p;
  };

  const login = (nextToken, nextUser) => {
    generation += 1;
    inFlight = null;
    token = nextToken;
    user = nextUser;
  };

  return {
    refresh,
    login,
    getState: () => ({ token, user }),
  };
}

// Mirrors safe decodeURIComponent guard in lib/api-client.ts
function safeReadCsrf(cookieHeader, name = "nyvanta_csrf_token") {
  for (const raw of cookieHeader.split(";")) {
    const [key, ...rest] = raw.trim().split("=");
    if (key === name) {
      try {
        return decodeURIComponent(rest.join("="));
      } catch {
        return null;
      }
    }
  }
  return null;
}

test("Strict Mode double-mount / concurrent callers share exactly one HTTP refresh", async () => {
  let calls = 0;
  let resolveRefresh;
  const ctrl = createSingleFlightController(
    () =>
      new Promise((resolve) => {
        calls += 1;
        resolveRefresh = resolve;
      })
  );

  const p1 = ctrl.refresh();
  const p2 = ctrl.refresh();
  const p3 = ctrl.refresh();
  assert.equal(calls, 1);

  resolveRefresh({ access_token: "fresh-jwt", user: { id: "u1" } });
  const results = await Promise.all([p1, p2, p3]);
  assert.deepEqual(results, ["fresh-jwt", "fresh-jwt", "fresh-jwt"]);
  assert.equal(ctrl.getState().token, "fresh-jwt");
});

test("Slow bootstrap refresh does NOT overwrite a newer login or registration", async () => {
  let resolveBootstrap;
  const ctrl = createSingleFlightController(
    () =>
      new Promise((resolve) => {
        resolveBootstrap = resolve;
      })
  );

  const bootPromise = ctrl.refresh();
  ctrl.login("new-login-jwt", { id: "u2" });
  resolveBootstrap({ access_token: "stale-jwt", user: { id: "u1" } });
  const bootResult = await bootPromise;

  assert.equal(bootResult, null);
  assert.equal(ctrl.getState().token, "new-login-jwt");
  assert.equal(ctrl.getState().user.id, "u2");
});

test("Refresh failure clears session state consistently", async () => {
  const ctrl = createSingleFlightController(async () => {
    throw new Error("401 Unauthorized");
  });
  ctrl.login("old-jwt", { id: "u1" });
  const res = await ctrl.refresh();
  assert.equal(res, null);
  assert.equal(ctrl.getState().token, null);
  assert.equal(ctrl.getState().user, null);
});

test("safeReadCsrf handles valid, prefixed, missing, and malformed cookies", () => {
  assert.equal(safeReadCsrf("other_nyvanta_csrf_token=bad; nyvanta_csrf_token=ok%201"), "ok 1");
  assert.equal(safeReadCsrf("nyvanta_csrf_token=%E0%A4%A"), null);
  assert.equal(safeReadCsrf("other=123"), null);
});

test("After login bumps generation, next refresh starts fresh instead of joining stale promise", async () => {
  let callNum = 0;
  let resolveFirst;
  const ctrl = createSingleFlightController(() => {
    callNum += 1;
    if (callNum === 1) {
      return new Promise((resolve) => {
        resolveFirst = resolve;
      });
    }
    return Promise.resolve({ access_token: "gen1-refreshed", user: { id: "u2" } });
  });

  const stalePromise = ctrl.refresh();
  ctrl.login("gen1-login", { id: "u2" });
  const freshResult = await ctrl.refresh();
  resolveFirst({ access_token: "gen0-stale", user: { id: "u1" } });
  const staleResult = await stalePromise;

  assert.equal(callNum, 2);
  assert.equal(freshResult, "gen1-refreshed");
  assert.equal(staleResult, null);
  assert.equal(ctrl.getState().token, "gen1-refreshed");
});
