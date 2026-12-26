"""Tests for v3 PayoutProcessor precision and concurrency safety."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ledger import LedgerDB
from payouts import PayoutProcessor, calculate_tds_paise


def test_tds_uses_decimal_half_up() -> None:
    # 1050 * 0.5% = 5.25 -> 5; 1050 * 1.5% = 15.75 -> 16 (ROUND_HALF_UP)
    # 1995 * 1.0% = 19.95 -> 20 (float int() truncates 19.95 to 19!)
    assert calculate_tds_paise(1995, "1.0") == 20
    assert calculate_tds_paise(1050, "1.5") == 16


def test_concurrent_payouts_never_overdraft(tmp_path: Path) -> None:
    db = LedgerDB(tmp_path / "payouts.db")
    db.seed_account("m-payout", 10_000)

    def _run(i: int) -> str:
        proc = PayoutProcessor(db)
        return proc.request_payout(
            payout_id=f"po-{i}",
            merchant_id="m-payout",
            gross_paise=4_000,
        ).status

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(_run, range(6)))

    assert statuses.count("paid") == 2
    assert statuses.count("rejected") == 4
    assert db.get_balance_paise("m-payout") == 2_000
