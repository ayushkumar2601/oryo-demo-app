"""Merchant payout & TDS withholding processor (v3)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from ledger import LedgerDB


@dataclass(frozen=True)
class PayoutResult:
    payout_id: str
    status: str
    tds_paise: int
    net_payout_paise: int


def calculate_tds_paise(gross_paise: int, tds_rate_pct: str) -> int:
    """Calculate TDS in integer paise using Decimal ROUND_HALF_UP."""
    if gross_paise <= 0:
        return 0
    exact = (Decimal(gross_paise) * Decimal(str(tds_rate_pct))) / Decimal("100")
    return int(exact.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


class PayoutProcessor:
    """Processes merchant payouts atomically against LedgerDB balances."""

    def __init__(self, db: LedgerDB) -> None:
        self.db = db

    def request_payout(
        self,
        *,
        payout_id: str,
        merchant_id: str,
        gross_paise: int,
        tds_rate_pct: str = "1.0",
    ) -> PayoutResult:
        tds_paise = calculate_tds_paise(gross_paise, tds_rate_pct)
        net_payout = gross_paise - tds_paise

        conn = self.db.connect()
        try:
            conn.isolation_level = None
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT balance_paise FROM accounts WHERE merchant_id = ?",
                (merchant_id,),
            ).fetchone()
            balance = int(row[0]) if row else 0
            if balance < gross_paise:
                conn.execute("ROLLBACK")
                return PayoutResult(
                    payout_id=payout_id,
                    status="rejected",
                    tds_paise=0,
                    net_payout_paise=0,
                )
            conn.execute(
                "UPDATE accounts SET balance_paise = balance_paise - ? WHERE merchant_id = ?",
                (gross_paise, merchant_id),
            )
            conn.execute("COMMIT")
        except sqlite3.Error:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

        return PayoutResult(
            payout_id=payout_id,
            status="paid",
            tds_paise=tds_paise,
            net_payout_paise=net_payout,
        )
