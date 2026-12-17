"""Regression suite for the payment webhook settlement worker."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from ledger import LedgerDB
from worker import SettlementWorker, WebhookEvent


def test_single_webhook_credits_account_once(tmp_path: Path) -> None:
    db_path = tmp_path / "ledger.db"
    ledger = LedgerDB(db_path)
    ledger.seed_account("m_101", 0)

    worker = SettlementWorker(db_path)
    event = WebhookEvent(event_id="evt_single_001", merchant_id="m_101", amount_inr="250.00")

    assert worker.process_webhook(event) is True
    assert worker.process_webhook(event) is False
    assert ledger.get_balance_paise("m_101") == 25000
    assert ledger.get_event_status("evt_single_001") == "succeeded"


def test_exact_decimal_paise_precision(tmp_path: Path) -> None:
    db_path = tmp_path / "ledger.db"
    ledger = LedgerDB(db_path)
    ledger.seed_account("m_precision", 0)

    worker = SettlementWorker(db_path)
    # 19.99 INR must settle cleanly as 1999 paise with zero float truncation.
    assert worker.process_webhook(
        WebhookEvent(event_id="evt_prec_1", merchant_id="m_precision", amount_inr="19.99")
    )
    assert worker.process_webhook(
        WebhookEvent(event_id="evt_prec_2", merchant_id="m_precision", amount_inr="0.01")
    )
    assert ledger.get_balance_paise("m_precision") == 2000


def test_concurrent_threads_never_double_credit(tmp_path: Path) -> None:
    db_path = tmp_path / "ledger.db"
    ledger = LedgerDB(db_path)
    ledger.seed_account("m_race", 0)

    worker = SettlementWorker(db_path)
    duplicate_event = WebhookEvent(
        event_id="evt_race_001",
        merchant_id="m_race",
        amount_inr="100.00",
    )

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda _: worker.process_webhook(duplicate_event), range(6)))

    assert results.count(True) == 1
    assert results.count(False) == 5
    assert ledger.get_balance_paise("m_race") == 10000


def test_separate_worker_instances_preserve_idempotency(tmp_path: Path) -> None:
    """Two independent worker instances (restarts/replicas) share SQLite state."""
    db_path = tmp_path / "ledger.db"
    ledger = LedgerDB(db_path)
    ledger.seed_account("m_restart", 0)

    worker_a = SettlementWorker(db_path)
    worker_b = SettlementWorker(db_path)
    event = WebhookEvent(event_id="evt_restart_001", merchant_id="m_restart", amount_inr="75.50")

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(worker_a.process_webhook, event),
            pool.submit(worker_b.process_webhook, event),
            pool.submit(worker_a.process_webhook, event),
            pool.submit(worker_b.process_webhook, event),
        ]
        results = [f.result() for f in futures]

    assert results.count(True) == 1
    assert results.count(False) == 3
    assert ledger.get_balance_paise("m_restart") == 7550


def test_failed_delivery_can_retry_without_double_credit(tmp_path: Path) -> None:
    """A transient failure must not permanently mark an event as succeeded or lose the retry."""
    db_path = tmp_path / "ledger.db"
    ledger = LedgerDB(db_path)
    ledger.seed_account("m_retry", 0)

    worker = SettlementWorker(db_path)

    with pytest.raises(RuntimeError):
        worker.process_webhook(
            WebhookEvent(
                event_id="evt_retry_001",
                merchant_id="m_retry",
                amount_inr="50.00",
                simulate_downstream_failure=True,
            )
        )

    assert ledger.get_balance_paise("m_retry") == 0
    assert ledger.get_event_status("evt_retry_001") in (None, "failed")

    # Retry succeeds and credits exactly once.
    assert (
        worker.process_webhook(
            WebhookEvent(
                event_id="evt_retry_001",
                merchant_id="m_retry",
                amount_inr="50.00",
                simulate_downstream_failure=False,
            )
        )
        is True
    )
    assert worker.process_webhook(
        WebhookEvent(event_id="evt_retry_001", merchant_id="m_retry", amount_inr="50.00")
    ) is False
    assert ledger.get_balance_paise("m_retry") == 5000
    assert ledger.get_event_status("evt_retry_001") == "succeeded"
