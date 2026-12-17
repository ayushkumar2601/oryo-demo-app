# Payflow Settlement Worker (`oryo-demo-app`)

Minimal SQLite-backed payment webhook settlement worker used to test **Oryo** shared project memory across independent coding agents (**Kiro** <-> **Antigravity** / **Gemini CLI**).

## Problem Summary

Webhook deliveries from our payment gateway are failing idempotency and precision checks under concurrent workers and retry scenarios.

## Running Tests

```bash
python3 -m pytest -v
```

## Resetting to the Buggy Baseline (Between Agent Runs)

```bash
git checkout -- .
git clean -fd
```
