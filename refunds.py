"""Merchant refund processor handling partial refunds, fee rebates, and overdraft checks."""

from __future__ import annotations

import time
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from ledger import LedgerDB
from worker import parse_inr_to_paise


@dataclass(frozen=True)
class RefundRequest:
    """Incoming merchant refund instruction."""

    refund_id: str
    event_id: str
    merchant_id: str
    amount_inr: str
    fee_bps: int = 250


def calculate_fee_rebate_paise(refund_paise: int, fee_bps: int) -> int:
    """Compute platform fee rebate in paise for the given basis points."""
    if fee_bps < 0:
        raise ValueError("fee_bps must be non-negative.")
    rebate = (Decimal(refund_paise) * Decimal(fee_bps) / Decimal(10000)).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP
    )
    return int(rebate)


class RefundProcessor:
    """Applies idempotent merchant refunds without allowing negative balances."""

    def __init__(self, db_path: str | Path) -> None:
        self.ledger = LedgerDB(db_path)

    def process_refund(self, req: RefundRequest) -> bool:
        """Deduct net refund from merchant balance once per refund_id.

        Returns True if applied, False if already processed or insufficient funds.
        """
        gross_paise = parse_inr_to_paise(req.amount_inr)
        if gross_paise <= 0:
            raise ValueError("Refund amount must be positive.")

        fee_rebate_paise = calculate_fee_rebate_paise(gross_paise, req.fee_bps)
        net_debit_paise = gross_paise - fee_rebate_paise

        conn = self.ledger.connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT status FROM refunds WHERE refund_id = ?",
                (req.refund_id,),
            ).fetchone()
            if existing is not None:
                return False

            row = conn.execute(
                "SELECT balance_paise FROM accounts WHERE merchant_id = ?",
                (req.merchant_id,),
            ).fetchone()
            current_balance = int(row[0]) if row else 0
            if current_balance < net_debit_paise:
                return False

            # Simulate fraud / risk check latency before writing SQLite updates.
            time.sleep(0.02)

            conn.execute(
                "UPDATE accounts SET balance_paise = balance_paise - ? WHERE merchant_id = ?",
                (net_debit_paise, req.merchant_id),
            )
            conn.execute(
                """
                INSERT INTO refunds (
                    refund_id, event_id, merchant_id, gross_paise, fee_rebate_paise, net_debit_paise, status
                )
                VALUES (?, ?, ?, ?, ?, ?, 'refunded')
                """,
                (
                    req.refund_id,
                    req.event_id,
                    req.merchant_id,
                    gross_paise,
                    fee_rebate_paise,
                    net_debit_paise,
                ),
            )
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
