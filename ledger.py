"""SQLite persistence layer for merchant accounts and processed webhook events."""

from __future__ import annotations

import sqlite3
from pathlib import Path


class LedgerDB:
    """Thin SQLite wrapper storing merchant balances and webhook event state."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        self._init_schema()

    def connect(self) -> sqlite3.Connection:
        """Open a SQLite connection safe for multi-threaded test workers."""
        return sqlite3.connect(self.db_path, timeout=5.0, check_same_thread=False)

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    merchant_id TEXT PRIMARY KEY,
                    balance_paise INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS processed_events (
                    event_id TEXT PRIMARY KEY,
                    merchant_id TEXT NOT NULL,
                    amount_paise INTEGER NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('succeeded', 'failed'))
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS refunds (
                    refund_id TEXT PRIMARY KEY,
                    event_id TEXT NOT NULL,
                    merchant_id TEXT NOT NULL,
                    gross_paise INTEGER NOT NULL,
                    fee_rebate_paise INTEGER NOT NULL,
                    net_debit_paise INTEGER NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('refunded', 'rejected'))
                )
                """
            )
            conn.commit()

    def seed_account(self, merchant_id: str, initial_paise: int = 0) -> None:
        """Create or reset a merchant account balance."""
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO accounts (merchant_id, balance_paise)
                VALUES (?, ?)
                ON CONFLICT(merchant_id) DO UPDATE SET balance_paise = excluded.balance_paise
                """,
                (merchant_id, initial_paise),
            )
            conn.commit()

    def get_balance_paise(self, merchant_id: str) -> int:
        """Return the current merchant balance in integer paise."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT balance_paise FROM accounts WHERE merchant_id = ?",
                (merchant_id,),
            ).fetchone()
            return int(row[0]) if row else 0

    def get_event_status(self, event_id: str) -> str | None:
        """Return recorded processing status for an event ID, if present."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT status FROM processed_events WHERE event_id = ?",
                (event_id,),
            ).fetchone()
            return str(row[0]) if row else None
