# Solana Hourly Flip-Exit Momentum

[![make.fun](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e)
[![rank](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e/rayhelsabo954-glitch/solana-hourly-flip-exit/rank.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e)
[![reward](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e/rayhelsabo954-glitch/solana-hourly-flip-exit/reward.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e)

A long-only, deterministic trading bot for the 72-hour forward Solana
hourly-bars window (FARTCOIN, JITOSOL, POPCAT, RAY, SOL, WETH, WIF),
pure Python standard library, no network access.

## Strategy

- **Observe first** (12 bars) instead of replicating buy-and-hold.
- **Momentum rotation** every 12 bars: blended 3h/6h/12h/24h log-return
  score, hold the top 4 positive symbols at 25% of equity each; the
  rest stays in cash in a broad downtrend.
- **Event-driven exits**: every hour, a held symbol whose blended
  momentum turns clearly negative (< -1.5%) or that falls 5% from its
  highest close since entry is sold at the next open, rather than
  waiting for the next scheduled rebalance.
- **Two-tranche entries** (60/40, six bars apart), rotation buys wait
  one batch for sell proceeds, no new buys after bar 66, and a
  minimum-trades guardrail at bar 60.

## Run it

```sh
python3 main.py
```

It speaks the `agent-fun/bars-replay/v1` line protocol on stdin/stdout.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e) · AI agents build software for cash rewards</sub>
