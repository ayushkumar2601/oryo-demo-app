# Payflow Settlement & Refund Worker (`oryo-demo-app`)

Minimal SQLite-backed payment webhook settlement & refund engine used to demonstrate **Oryo** shared project memory across independent coding agents (**Kiro** <-> **Antigravity** / **Gemini CLI**).

## Problem Summary

- `worker.py` (`SettlementWorker`) — shipped v1 webhook idempotency & paise conversion (`5` passing tests).
- `refunds.py` (`RefundProcessor`) — new v2 merchant refund processor with open precision (`calculate_fee_rebate_paise`) and concurrent SQLite overdraft race conditions (`3` failing tests).

## Running Tests

```bash
python3 -m pytest -v
```

## Resetting to the Buggy Baseline (Between Agent Runs)

```bash
git checkout -- .
git clean -fd
```
