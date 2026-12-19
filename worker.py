"""Webhook settlement worker responsible for crediting merchant accounts."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from ledger import LedgerDB


@dataclass(frozen=True)
class WebhookEvent:
    """Incoming payment gateway settlement webhook."""

    event_id: str
    merchant_id: str
    amount_inr: str
    simulate_downstream_failure: bool = False


def parse_inr_to_paise(amount_inr: str) -> int:
    """Convert a decimal INR string (e.g. '19.99') into integer paise."""
    return round(float(amount_inr) * 100)


class SettlementWorker:
    """Processes incoming settlement webhooks into the SQLite ledger."""

    def __init__(self, db_path: str | Path) -> None:
        self.ledger = LedgerDB(db_path)

    def process_webhook(self, event: WebhookEvent) -> bool:
        """Credit the merchant once per event_id. Returns True if credited, False if skipped."""
        # Simulate signature verification / ledger lookup delay.
        time.sleep(0.02)

        amount_paise = parse_inr_to_paise(event.amount_inr)
        if amount_paise <= 0:
            raise ValueError("Settlement amount must be positive.")

        if event.simulate_downstream_failure:
            raise RuntimeError("Downstream settlement gateway timed out.")

        conn = self.ledger.connect()
        try:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO processed_events (event_id, merchant_id, amount_paise, status)
                VALUES (?, ?, ?, 'succeeded')
                """,
                (event.event_id, event.merchant_id, amount_paise),
            )
            if cur.rowcount == 0:
                return False

            conn.execute(
                """
                INSERT INTO accounts (merchant_id, balance_paise)
                VALUES (?, ?)
                ON CONFLICT(merchant_id) DO UPDATE
                    SET balance_paise = accounts.balance_paise + excluded.balance_paise
                """,
                (event.merchant_id, amount_paise),
            )
            conn.commit()
            return True
        finally:
            conn.close()
