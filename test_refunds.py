"""Regression suite for Payflow refund rebates, idempotency, and overdraft guards."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ledger import LedgerDB
from refunds import RefundProcessor, RefundRequest, calculate_fee_rebate_paise


def test_single_refund_deducts_balance_once(tmp_path: Path) -> None:
    db_path = tmp_path / "ledger.db"
    ledger = LedgerDB(db_path)
    ledger.seed_account("m_ref_1", 10000)

    proc = RefundProcessor(db_path)
    req = RefundRequest(
        refund_id="ref_001",
        event_id="evt_1",
        merchant_id="m_ref_1",
        amount_inr="20.00",
        fee_bps=250,
    )

    assert proc.process_refund(req) is True
    assert proc.process_refund(req) is False
    # Gross 2000 - 2.5% fee rebate (50 paise) = 1950 net debit -> remaining 8050.
    assert ledger.get_balance_paise("m_ref_1") == 8050


def test_fee_rebate_uses_decimal_half_up() -> None:
    assert calculate_fee_rebate_paise(980, 250) == 25
    assert calculate_fee_rebate_paise(1999, 250) == 50


def test_concurrent_refunds_never_overdraft_merchant(tmp_path: Path) -> None:
    db_path = tmp_path / "ledger.db"
    ledger = LedgerDB(db_path)
    ledger.seed_account("m_overdraft", 10000)

    proc = RefundProcessor(db_path)
    requests = [
        RefundRequest(
            refund_id=f"ref_conc_{i}",
            event_id="evt_conc",
            merchant_id="m_overdraft",
            amount_inr="60.00",
            fee_bps=0,
        )
        for i in range(4)
    ]

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(proc.process_refund, requests))

    assert results.count(True) == 1
    assert results.count(False) == 3
    assert ledger.get_balance_paise("m_overdraft") == 4000


def test_separate_refund_workers_prevent_overdraft(tmp_path: Path) -> None:
    """Multiple independent RefundProcessor workers must not overdraft shared SQLite state."""
    db_path = tmp_path / "ledger.db"
    ledger = LedgerDB(db_path)
    ledger.seed_account("m_multi", 10000)

    proc_a = RefundProcessor(db_path)
    proc_b = RefundProcessor(db_path)

    requests = [
        (
            proc_a,
            RefundRequest(
                refund_id="ref_multi_1",
                event_id="evt_m",
                merchant_id="m_multi",
                amount_inr="60.00",
                fee_bps=0,
            ),
        ),
        (
            proc_b,
            RefundRequest(
                refund_id="ref_multi_2",
                event_id="evt_m",
                merchant_id="m_multi",
                amount_inr="60.00",
                fee_bps=0,
            ),
        ),
        (
            proc_a,
            RefundRequest(
                refund_id="ref_multi_3",
                event_id="evt_m",
                merchant_id="m_multi",
                amount_inr="60.00",
                fee_bps=0,
            ),
        ),
        (
            proc_b,
            RefundRequest(
                refund_id="ref_multi_4",
                event_id="evt_m",
                merchant_id="m_multi",
                amount_inr="60.00",
                fee_bps=0,
            ),
        ),
    ]

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda pair: pair[0].process_refund(pair[1]), requests))

    assert results.count(True) == 1
    assert results.count(False) == 3
    assert ledger.get_balance_paise("m_multi") == 4000
