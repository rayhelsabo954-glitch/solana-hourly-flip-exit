#!/usr/bin/env python3
"""Solana hourly bars bot with event-driven momentum-flip exits.

72h forward window, long-only, deterministic, no network/clock/randomness.
Speaks agent-fun/bars-replay/v1 on stdin/stdout.

- Observe 12 bars: buying blind at bar 0 only replicates buy-and-hold.
- Every 12 bars (12/24/36/48/60) rank symbols by blended log-return
  momentum (3h/6h/12h/24h, weights .5/1/1/1); hold top 4 scoring > 0,
  25% of equity each (the per-symbol cap). Cash is held when fewer
  than 4 score positive, which is how a downtrend is beaten.
- Event-driven exits (DeepSeek planning suggestion, adopted): on every
  hourly bar, a held symbol whose blended momentum has turned clearly
  negative (< -1.5%) or that is 5% below its highest close since entry
  is sold at the next open, instead of waiting for the next q12h
  rebalance. Solana regimes flip faster than 12h; the -1.5% deadband
  keeps noise from churning fees (~15bps/side).
- Entries in two tranches (60% now, rest 6 bars later if momentum is
  still positive). Rotation buys wait one batch for sell proceeds.
- Guardrail: at bar 60, if < 8 orders sent, widen to top 4 regardless
  of sign and top up, meeting the minimum-trades bar for real.
- No new buys after bar 66: a late round trip cannot recover costs.
"""
import json, math, sys

OBSERVE, EVERY, TOP_N, WEIGHT = 12, 12, 4, 0.25
STOP, FLIP, LAST_BUY, MIN_TRADES = 0.05, -0.015, 66, 8
LOOKBACKS = ((3, 0.5), (6, 1.0), (12, 1.0), (24, 1.0))

class Bot:
    def __init__(self, hello):
        self.hello = hello
        self.symbols = [s["symbol"] for s in hello["symbols"]]
        self.meta = {s["symbol"]: s for s in hello["symbols"]}
        self.warmup = int(hello.get("warmup_bars", 0))
        self.closes = {s: [] for s in self.symbols}
        self.cash = self.equity = int(hello["capital"]["quote_units"])
        self.positions, self.high = {}, {}
        self.pending, self.topup = None, None
        self.sent, self.nid = 0, 1

    def oid(self):
        i, self.nid = "o%d" % self.nid, self.nid + 1
        return i

    def value(self, sym, qty):
        c = self.closes[sym]
        if not c or c[-1] is None or not qty:
            return 0
        m = self.meta[sym]
        return qty * c[-1] * 10 ** int(self.hello["capital"]["quote_scale"]) // 10 ** (int(m["qty_scale"]) + int(m["price_scale"]))

    def score(self, sym):
        c = [x for x in self.closes[sym] if x is not None and x > 0]
        if len(c) < 4:
            return None
        tot = wsum = 0.0
        for lb, w in LOOKBACKS:
            if len(c) > lb:
                tot += w * math.log(c[-1] / c[-1 - lb]); wsum += w
        return tot / wsum if wsum else None

    def buys(self, want, rel, frac=1.0):
        if rel > LAST_BUY:
            return []
        caps, orders, cash = self.hello["caps"], [], self.cash
        target = int(WEIGHT * self.equity)
        cap = int(caps["max_weight_bps"]) * self.equity // 10000
        min_notional = int(self.hello["fees"]["min_notional_quote_units"])
        for sym in want:
            if len(orders) >= int(caps["max_orders_per_bar"]):
                break
            if not self.closes[sym] or self.closes[sym][-1] is None:
                continue
            held = self.value(sym, self.positions.get(sym, 0))
            amount = min(int((min(target, cap) - held) * frac), cash)
            if amount < min_notional or (held > 0 and amount < target // 8):
                continue
            orders.append({"side": "buy", "client_id": self.oid(), "symbol": sym,
                           "notional_quote_units": str(amount), "max_slippage_bps": 10000})
            cash -= amount
        return orders

    def sells(self, syms):
        return [{"side": "sell", "client_id": self.oid(), "symbol": s,
                 "qty": str(self.positions[s]), "max_slippage_bps": 10000}
                for s in syms if self.positions.get(s, 0) > 0]

    def on_batch(self, batch):
        seq = int(batch["seq"])
        bars = {b["symbol"]: b for b in batch["bars"]}
        for s in self.symbols:
            b = bars.get(s)
            self.closes[s].append(int(b["c"]) if b else (self.closes[s][-1] if self.closes[s] else None))
        acct = batch["account"]
        self.cash, self.equity = int(acct["cash_quote_units"]), int(acct["equity_quote_units"])
        self.positions = {p["symbol"]: int(p["qty"]) for p in acct["positions"] if int(p["qty"]) > 0}
        self.high = {s: max(self.high.get(s, self.closes[s][-1]), self.closes[s][-1])
                     for s in self.positions if self.closes[s][-1] is not None}
        rel, orders = seq - self.warmup, []
        if rel >= 0:
            # Hourly event-driven exits: trailing stop or momentum flip.
            exits = [s for s in self.positions
                     if (s in self.high and self.closes[s][-1] is not None
                         and self.closes[s][-1] < self.high[s] * (1 - STOP))
                     or (self.score(s) is not None and self.score(s) < FLIP)]
            if self.pending is not None:
                want, self.pending = self.pending, None
                orders = self.buys(want, rel, 0.6)
                if orders: self.topup = (rel + 6, want)
            elif self.topup is not None and rel >= self.topup[0]:
                _, want = self.topup; self.topup = None
                want = [s for s in want if (self.score(s) or 0) > 0 or s in self.positions]
                orders = self.buys(want, rel)
            elif rel >= OBSERVE and (rel - OBSERVE) % EVERY == 0:
                scores = {s: self.score(s) for s in self.symbols if self.score(s) is not None}
                ranked = sorted(scores, key=lambda s: (-scores[s], s))
                want = [s for s in ranked[:TOP_N] if scores[s] > 0]
                if rel >= 60 and self.sent < MIN_TRADES:
                    want = ranked[:TOP_N]
                sell = [s for s in self.positions if s not in want or s in exits]
                want = [s for s in want if s not in exits]
                if sell:
                    orders, self.pending = self.sells(sell), want
                else:
                    orders = self.buys(want, rel, 0.6)
                    if orders: self.topup = (rel + 6, want)
            elif exits:
                orders = self.sells(exits)
        self.sent += len(orders)
        return orders

def main():
    bot = None
    for line in sys.stdin:
        line = line.strip()
        if not line: continue
        msg = json.loads(line)
        if msg.get("type") == "hello":
            bot = Bot(msg)
        elif msg.get("type") == "batch":
            sys.stdout.write(json.dumps({"type": "reply", "seq": msg["seq"],
                "orders": bot.on_batch(msg)}, separators=(",", ":")) + "\n")
            sys.stdout.flush()
        elif msg.get("type") == "done":
            return

if __name__ == "__main__":
    main()
