"""
History Manager – thread-safe, WAL-mode SQLite expense ledger for TaxMate AI.
Replaces per-user JSON files so high concurrency and large user counts do not
corrupt files or exhaust directory inodes.
"""

import json
import os
import re
import sqlite3
import threading
import uuid
from collections import defaultdict
from datetime import datetime

DB_PATH = os.environ.get(
    'TAXMATE_DB_PATH',
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'taxmate.db'),
)

_DB_INIT_LOCK = threading.Lock()
_DB_INITIALIZED = False
_SID_RE = re.compile(r'^[A-Za-z0-9_-]{1,64}$')


def _sanitize_session_id(session_id: str) -> str:
    sid = str(session_id or 'default').strip()
    if not _SID_RE.match(sid):
        sid = re.sub(r'[^A-Za-z0-9_-]', '', sid)[:64] or 'default'
    return sid


def _connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL;')
    conn.execute('PRAGMA synchronous=NORMAL;')
    conn.execute('PRAGMA busy_timeout=10000;')
    return conn


def _ensure_schema():
    global _DB_INITIALIZED
    if _DB_INITIALIZED:
        return
    with _DB_INIT_LOCK:
        if _DB_INITIALIZED:
            return
        with _connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS expense_entries (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    uploaded_at TEXT NOT NULL,
                    receipt_date TEXT NOT NULL,
                    vendor TEXT NOT NULL,
                    total_amount REAL NOT NULL,
                    gst_amount REAL NOT NULL,
                    net_amount REAL NOT NULL,
                    category TEXT NOT NULL,
                    line_categories TEXT NOT NULL,
                    confidence REAL NOT NULL DEFAULT 1.0
                )
                """
            )
            conn.execute(
                'CREATE INDEX IF NOT EXISTS idx_entries_session_time '
                'ON expense_entries(session_id, uploaded_at DESC)'
            )
        _DB_INITIALIZED = True


class HistoryManager:
    def __init__(self, session_id: str = 'default'):
        self.session_id = _sanitize_session_id(session_id)
        _ensure_schema()

    @staticmethod
    def _row_to_entry(row: sqlite3.Row) -> dict:
        try:
            line_cats = json.loads(row['line_categories'] or '{}')
        except json.JSONDecodeError:
            line_cats = {}
        return {
            'id': row['id'],
            'uploaded_at': row['uploaded_at'],
            'date': row['receipt_date'],
            'vendor': row['vendor'],
            'total_amount': float(row['total_amount']),
            'gst_amount': float(row['gst_amount']),
            'net_amount': float(row['net_amount']),
            'category': row['category'],
            'line_categories': line_cats,
            'confidence': float(row['confidence']),
        }

    # ── I/O ───────────────────────────────────────────────────────────────────

    def _read(self) -> list[dict]:
        with _connect() as conn:
            rows = conn.execute(
                'SELECT * FROM expense_entries WHERE session_id = ? ORDER BY uploaded_at ASC',
                (self.session_id,),
            ).fetchall()
        return [self._row_to_entry(r) for r in rows]

    def _write(self, data: list[dict]):
        with _connect() as conn:
            conn.execute('DELETE FROM expense_entries WHERE session_id = ?', (self.session_id,))
            for entry in data:
                self._insert_row(conn, entry)

    def _insert_row(self, conn: sqlite3.Connection, entry: dict):
        entry_id = str(entry.get('id') or uuid.uuid4().hex)
        uploaded_at = str(entry.get('uploaded_at') or datetime.now().isoformat())
        receipt_date = str(entry.get('date') or uploaded_at[:10])
        vendor = str(entry.get('vendor') or 'Unknown Vendor')[:160]
        total = max(0.0, float(entry.get('total_amount', 0) or 0))
        gst = max(0.0, float(entry.get('gst_amount', 0) or 0))
        net = max(0.0, float(entry.get('net_amount', max(0.0, total - gst)) or 0))
        category = str(entry.get('category') or 'Other')[:60]
        line_cats = json.dumps(entry.get('line_categories') or {}, ensure_ascii=False)
        confidence = float(entry.get('confidence', 1.0) or 0.0)
        conn.execute(
            """
            INSERT OR REPLACE INTO expense_entries (
                id, session_id, uploaded_at, receipt_date, vendor,
                total_amount, gst_amount, net_amount, category, line_categories, confidence
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry_id, self.session_id, uploaded_at, receipt_date, vendor,
                total, gst, net, category, line_cats, confidence,
            ),
        )

    # ── Public API ────────────────────────────────────────────────────────────

    def save_entry(self, entry: dict) -> dict:
        entry = dict(entry)
        entry.setdefault('uploaded_at', datetime.now().isoformat())
        entry.setdefault('id', uuid.uuid4().hex)
        with _connect() as conn:
            self._insert_row(conn, entry)
        return entry

    def delete_by_id(self, entry_id: str) -> bool:
        with _connect() as conn:
            cur = conn.execute(
                'DELETE FROM expense_entries WHERE session_id = ? AND id = ?',
                (self.session_id, entry_id),
            )
            return cur.rowcount > 0

    def delete_by_label(self, selection: str) -> bool:
        for entry in self._read():
            if self._entry_label(entry) == selection:
                return self.delete_by_id(entry['id'])
        return False

    def all_entries(self) -> list[dict]:
        return self._read()

    def clear(self):
        with _connect() as conn:
            conn.execute('DELETE FROM expense_entries WHERE session_id = ?', (self.session_id,))

    # ── Dropdown helpers ──────────────────────────────────────────────────────

    def dropdown_choices(self) -> list[str]:
        history = self._read()
        if not history:
            return ['No history yet']

        choices = ['All Time']
        years = sorted({e.get('uploaded_at', '')[:4] for e in history if e.get('uploaded_at')}, reverse=True)
        for y in years:
            choices.append(f'Year: {y}')

        months = sorted({e.get('uploaded_at', '')[:7] for e in history if e.get('uploaded_at')}, reverse=True)
        for m in months:
            try:
                label = datetime.strptime(m, '%Y-%m').strftime('Month: %B %Y')
            except ValueError:
                label = f'Month: {m}'
            choices.append(label)

        for e in reversed(history):
            choices.append(self._entry_label(e))

        return choices

    @staticmethod
    def _entry_label(entry: dict) -> str:
        ts = entry.get('uploaded_at', '')[:10]
        vendor = entry.get('vendor', 'Unknown Vendor')
        total = entry.get('total_amount', 0)
        uid = entry.get('id', '')[:6]
        return f"{ts}  |  {vendor}  |  Rs. {total:,.0f}  |  #{uid}"

    # ── Filtering ─────────────────────────────────────────────────────────────

    def filter_entries(self, selection: str) -> list[dict]:
        history = self._read()
        if not history or selection in ('All Time', 'No history yet', ''):
            return history

        if selection.startswith('Year: '):
            year = selection[6:]
            return [e for e in history if e.get('uploaded_at', '').startswith(year)]

        if selection.startswith('Month: '):
            try:
                dt = datetime.strptime(selection[7:], '%B %Y')
                prefix = dt.strftime('%Y-%m')
                return [e for e in history if e.get('uploaded_at', '').startswith(prefix)]
            except ValueError:
                return history

        for e in history:
            if self._entry_label(e) == selection:
                return [e]

        return history

    # ── Aggregation ───────────────────────────────────────────────────────────

    def aggregate(self, entries: list[dict]) -> dict:
        if not entries:
            return {}

        total = sum(e.get('total_amount', 0) for e in entries)
        gst = sum(e.get('gst_amount', 0) for e in entries)

        vendor_cat: dict[str, float] = defaultdict(float)
        line_cat: dict[str, float] = defaultdict(float)
        monthly: dict[str, float] = defaultdict(float)
        vendor_totals: dict[str, float] = defaultdict(float)

        for e in entries:
            v_cat = e.get('category', 'Other')
            vendor_cat[v_cat] += e.get('total_amount', 0)

            for cat, amt in e.get('line_categories', {}).items():
                line_cat[cat] += amt

            month_key = e.get('uploaded_at', '')[:7]
            if month_key:
                monthly[month_key] += e.get('total_amount', 0)

            vendor_totals[e.get('vendor', 'Unknown')] += e.get('total_amount', 0)

        by_vendor_cat = dict(sorted(vendor_cat.items(), key=lambda x: -x[1]))
        by_line_cat = dict(sorted(line_cat.items(), key=lambda x: -x[1]))
        by_month = dict(sorted(monthly.items()))
        top_vendors = dict(sorted(vendor_totals.items(), key=lambda x: -x[1])[:5])

        top_cat = max(by_vendor_cat, key=by_vendor_cat.get) if by_vendor_cat else 'N/A'
        top_line = max(by_line_cat, key=by_line_cat.get) if by_line_cat else None

        return {
            'total_spending': round(total, 2),
            'total_gst': round(gst, 2),
            'receipt_count': len(entries),
            'avg_per_receipt': round(total / len(entries), 2) if entries else 0,
            'by_category': by_vendor_cat,
            'by_line_category': by_line_cat,
            'by_month': {k: round(v, 2) for k, v in by_month.items()},
            'top_vendors': top_vendors,
            'top_category': top_cat,
            'top_line_category': top_line,
        }


def get_history_manager(session_id: str = 'default') -> HistoryManager:
    return HistoryManager(session_id)


HISTORY = get_history_manager('default')
