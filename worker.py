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
    return int(float(amount_inr) * 100)


class SettlementWorker:
    """Processes incoming settlement webhooks into the SQLite ledger."""

    def __init__(self, db_path: str | Path) -> None:
        self.ledger = LedgerDB(db_path)

    def process_webhook(self, event: WebhookEvent) -> bool:
        """Credit the merchant once per event_id. Returns True if credited, False if skipped."""
        conn = self.ledger.connect()
        try:
            existing = conn.execute(
                "SELECT status FROM processed_events WHERE event_id = ?",
                (event.event_id,),
            ).fetchone()
            if existing is not None and existing[0] == "succeeded":
                return False

            # Simulate signature verification / ledger lookup delay.
            time.sleep(0.02)

            amount_paise = parse_inr_to_paise(event.amount_inr)
            if amount_paise <= 0:
                raise ValueError("Settlement amount must be positive.")

            if event.simulate_downstream_failure:
                raise RuntimeError("Downstream settlement gateway timed out.")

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

            conn.execute(
                """
                INSERT INTO processed_events (event_id, merchant_id, amount_paise, status)
                VALUES (?, ?, ?, 'succeeded')
                ON CONFLICT(event_id) DO UPDATE SET status = 'succeeded'
                """,
                (event.event_id, event.merchant_id, amount_paise),
            )
            conn.commit()
            return True
        finally:
            conn.close()
