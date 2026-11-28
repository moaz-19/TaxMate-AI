"""
History Manager – thread-safe, WAL-mode SQLite expense ledger for TaxMate AI.
Supports:
  - Per-user / per-session ownership + anonymous-to-account migration
  - Country & currency isolation (separate ledgers per country_code)
  - Inline receipt editing (update_entry)
  - Attached original receipt image/PDF-preview vault (receipt_file)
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
RECEIPT_VAULT_DIR = os.path.join(os.path.dirname(DB_PATH), 'receipts')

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
        os.makedirs(RECEIPT_VAULT_DIR, exist_ok=True)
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
                    confidence REAL NOT NULL DEFAULT 1.0,
                    country_code TEXT NOT NULL DEFAULT 'PK',
                    currency_code TEXT NOT NULL DEFAULT 'PKR',
                    receipt_file TEXT NOT NULL DEFAULT ''
                )
                """
            )
            # Safe non-destructive migration for existing SQLite databases
            existing_cols = {
                row['name'] for row in conn.execute('PRAGMA table_info(expense_entries)').fetchall()
            }
            if 'country_code' not in existing_cols:
                conn.execute("ALTER TABLE expense_entries ADD COLUMN country_code TEXT NOT NULL DEFAULT 'PK'")
            if 'currency_code' not in existing_cols:
                conn.execute("ALTER TABLE expense_entries ADD COLUMN currency_code TEXT NOT NULL DEFAULT 'PKR'")
            if 'receipt_file' not in existing_cols:
                conn.execute("ALTER TABLE expense_entries ADD COLUMN receipt_file TEXT NOT NULL DEFAULT ''")
            if 'content_hash' not in existing_cols:
                conn.execute("ALTER TABLE expense_entries ADD COLUMN content_hash TEXT NOT NULL DEFAULT ''")

            conn.execute(
                'CREATE INDEX IF NOT EXISTS idx_entries_session_country '
                'ON expense_entries(session_id, country_code, uploaded_at DESC)'
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    country_code TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                'CREATE INDEX IF NOT EXISTS idx_chat_session_country '
                'ON chat_messages(session_id, country_code, id ASC)'
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS category_budgets (
                    session_id TEXT NOT NULL,
                    country_code TEXT NOT NULL,
                    category TEXT NOT NULL,
                    monthly_limit REAL NOT NULL,
                    PRIMARY KEY (session_id, country_code, category)
                )
                """
            )
        _DB_INITIALIZED = True


def load_chat_messages(owner_id: str, country_code: str) -> list[dict]:
    _ensure_schema()
    sid = _sanitize_session_id(owner_id)
    cc = str(country_code or 'PK').upper()
    with _connect() as conn:
        rows = conn.execute(
            'SELECT role, content FROM chat_messages WHERE session_id = ? AND country_code = ? ORDER BY id ASC',
            (sid, cc),
        ).fetchall()
    return [{'role': r['role'], 'content': r['content']} for r in rows[-24:]]


def save_chat_messages(owner_id: str, country_code: str, messages: list[dict]):
    _ensure_schema()
    sid = _sanitize_session_id(owner_id)
    cc = str(country_code or 'PK').upper()
    now = datetime.now().isoformat()
    trimmed = (messages or [])[-24:]
    with _connect() as conn:
        conn.execute('DELETE FROM chat_messages WHERE session_id = ? AND country_code = ?', (sid, cc))
        for m in trimmed:
            conn.execute(
                'INSERT INTO chat_messages (session_id, country_code, role, content, created_at) VALUES (?, ?, ?, ?, ?)',
                (sid, cc, str(m.get('role', 'user')), str(m.get('content', '')), now),
            )


def clear_chat_messages(owner_id: str, country_code: str):
    _ensure_schema()
    sid = _sanitize_session_id(owner_id)
    cc = str(country_code or 'PK').upper()
    with _connect() as conn:
        conn.execute('DELETE FROM chat_messages WHERE session_id = ? AND country_code = ?', (sid, cc))


def get_budgets(owner_id: str, country_code: str) -> dict[str, float]:
    _ensure_schema()
    sid = _sanitize_session_id(owner_id)
    cc = str(country_code or 'PK').upper()
    with _connect() as conn:
        rows = conn.execute(
            'SELECT category, monthly_limit FROM category_budgets WHERE session_id = ? AND country_code = ?',
            (sid, cc),
        ).fetchall()
    return {r['category']: float(r['monthly_limit']) for r in rows}


def set_budget(owner_id: str, country_code: str, category: str, monthly_limit: float):
    _ensure_schema()
    sid = _sanitize_session_id(owner_id)
    cc = str(country_code or 'PK').upper()
    with _connect() as conn:
        if monthly_limit <= 0:
            conn.execute(
                'DELETE FROM category_budgets WHERE session_id = ? AND country_code = ? AND category = ?',
                (sid, cc, category),
            )
        else:
            conn.execute(
                'INSERT OR REPLACE INTO category_budgets (session_id, country_code, category, monthly_limit) VALUES (?, ?, ?, ?)',
                (sid, cc, category, round(float(monthly_limit), 2)),
            )


def delete_all_owner_data(owner_id: str):
    """Permanently delete all receipts, vault images, chat messages, and budgets for an owner."""
    _ensure_schema()
    sid = _sanitize_session_id(owner_id)
    hm = HistoryManager(sid)
    hm.clear()
    with _connect() as conn:
        conn.execute('DELETE FROM chat_messages WHERE session_id = ?', (sid,))
        conn.execute('DELETE FROM category_budgets WHERE session_id = ?', (sid,))


def migrate_session_entries(from_owner: str, to_owner: str) -> int:
    """Move anonymous session receipts into a logged-in user's account."""
    _ensure_schema()
    src = _sanitize_session_id(from_owner)
    dst = _sanitize_session_id(to_owner)
    if src == dst:
        return 0
    with _connect() as conn:
        cur = conn.execute(
            'UPDATE expense_entries SET session_id = ? WHERE session_id = ?',
            (dst, src),
        )
        return cur.rowcount


class HistoryManager:
    def __init__(self, session_id: str = 'default', country_code: str | None = None):
        self.session_id = _sanitize_session_id(session_id)
        self.country_code = str(country_code).upper().strip() if country_code else None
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
            'country_code': row['country_code'] if 'country_code' in row.keys() else 'PK',
            'currency_code': row['currency_code'] if 'currency_code' in row.keys() else 'PKR',
            'receipt_file': row['receipt_file'] if 'receipt_file' in row.keys() else '',
            'has_receipt': bool(row['receipt_file']) if 'receipt_file' in row.keys() else False,
        }

    # ── I/O ───────────────────────────────────────────────────────────────────

    def _read(self) -> list[dict]:
        with _connect() as conn:
            if self.country_code:
                rows = conn.execute(
                    'SELECT * FROM expense_entries WHERE session_id = ? AND country_code = ? ORDER BY uploaded_at ASC',
                    (self.session_id, self.country_code),
                ).fetchall()
            else:
                rows = conn.execute(
                    'SELECT * FROM expense_entries WHERE session_id = ? ORDER BY uploaded_at ASC',
                    (self.session_id,),
                ).fetchall()
        return [self._row_to_entry(r) for r in rows]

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
        ccode = str(entry.get('country_code') or self.country_code or 'PK').upper()[:4]
        curr = str(entry.get('currency_code') or 'PKR').upper()[:8]
        receipt_file = str(entry.get('receipt_file') or '')[:120]
        content_hash = str(entry.get('content_hash') or '')[:64]
        conn.execute(
            """
            INSERT OR REPLACE INTO expense_entries (
                id, session_id, uploaded_at, receipt_date, vendor,
                total_amount, gst_amount, net_amount, category, line_categories,
                confidence, country_code, currency_code, receipt_file, content_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry_id, self.session_id, uploaded_at, receipt_date, vendor,
                total, gst, net, category, line_cats, confidence, ccode, curr, receipt_file, content_hash,
            ),
        )

    # ── Public API ────────────────────────────────────────────────────────────

    def find_duplicate(self, vendor: str, receipt_date: str, total_amount: float, content_hash: str = '') -> dict | None:
        """Detect duplicate receipt by image SHA-256 hash or matching (vendor, date, total_amount)."""
        v_norm = str(vendor or '').strip().lower()
        d_norm = str(receipt_date or '').strip()
        t_val = round(float(total_amount or 0), 2)
        with _connect() as conn:
            if content_hash:
                row = conn.execute(
                    'SELECT * FROM expense_entries WHERE session_id = ? AND country_code = ? AND content_hash = ? LIMIT 1',
                    (self.session_id, self.country_code or 'PK', content_hash),
                ).fetchone()
                if row:
                    return self._row_to_entry(row)
            if v_norm and v_norm != 'unknown':
                rows = conn.execute(
                    'SELECT * FROM expense_entries WHERE session_id = ? AND country_code = ? AND receipt_date = ? AND ABS(total_amount - ?) < 0.01',
                    (self.session_id, self.country_code or 'PK', d_norm, t_val),
                ).fetchall()
                for row in rows:
                    if str(row['vendor']).strip().lower() == v_norm:
                        return self._row_to_entry(row)
        return None

    def bulk_delete(self, entry_ids: list[str]) -> int:
        deleted = 0
        for eid in entry_ids:
            if self.delete_by_id(str(eid)):
                deleted += 1
        return deleted

    def save_entry(self, entry: dict) -> dict:
        entry = dict(entry)
        entry.setdefault('uploaded_at', datetime.now().isoformat())
        entry.setdefault('id', uuid.uuid4().hex)
        if self.country_code:
            entry.setdefault('country_code', self.country_code)
        with _connect() as conn:
            self._insert_row(conn, entry)
        return entry

    def get_entry(self, entry_id: str) -> dict | None:
        with _connect() as conn:
            row = conn.execute(
                'SELECT * FROM expense_entries WHERE session_id = ? AND id = ?',
                (self.session_id, entry_id),
            ).fetchone()
        return self._row_to_entry(row) if row else None

    def update_entry(self, entry_id: str, updates: dict) -> dict | None:
        existing = self.get_entry(entry_id)
        if not existing:
            return None
        vendor = str(updates.get('vendor', existing['vendor'])).strip()[:160]
        receipt_date = str(updates.get('date', existing['date'])).strip()[:20]
        category = str(updates.get('category', existing['category'])).strip()[:60]
        total = round(max(0.0, float(updates.get('total_amount', existing['total_amount']))), 2)
        gst = round(max(0.0, float(updates.get('gst_amount', existing['gst_amount']))), 2)
        net = round(max(0.0, total - gst), 2)

        with _connect() as conn:
            conn.execute(
                """
                UPDATE expense_entries
                SET vendor = ?, receipt_date = ?, category = ?,
                    total_amount = ?, gst_amount = ?, net_amount = ?
                WHERE session_id = ? AND id = ?
                """,
                (vendor, receipt_date, category, total, gst, net, self.session_id, entry_id),
            )
        return self.get_entry(entry_id)

    def delete_by_id(self, entry_id: str) -> bool:
        existing = self.get_entry(entry_id)
        with _connect() as conn:
            cur = conn.execute(
                'DELETE FROM expense_entries WHERE session_id = ? AND id = ?',
                (self.session_id, entry_id),
            )
            deleted = cur.rowcount > 0
        if deleted and existing and existing.get('receipt_file'):
            fpath = os.path.join(RECEIPT_VAULT_DIR, os.path.basename(existing['receipt_file']))
            try:
                if os.path.isfile(fpath):
                    os.remove(fpath)
            except OSError:
                pass
        return deleted

    def delete_by_label(self, selection: str) -> bool:
        for entry in self._read():
            if self._entry_label(entry) == selection:
                return self.delete_by_id(entry['id'])
        return False

    def all_entries(self) -> list[dict]:
        return self._read()

    def clear(self):
        for e in self._read():
            self.delete_by_id(e['id'])

    @staticmethod
    def _effective_date(entry: dict) -> str:
        rdate = str(entry.get('date') or '').strip()
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', rdate):
            return rdate
        return str(entry.get('uploaded_at') or '')[:10]

    # ── Dropdown helpers ──────────────────────────────────────────────────────

    def dropdown_choices(self) -> list[str]:
        history = self._read()
        if not history:
            return ['No history yet']

        choices = ['All Time']
        years = sorted({self._effective_date(e)[:4] for e in history if len(self._effective_date(e)) >= 4}, reverse=True)
        for y in years:
            choices.append(f'Year: {y}')

        months = sorted({self._effective_date(e)[:7] for e in history if len(self._effective_date(e)) >= 7}, reverse=True)
        for m in months:
            try:
                label = datetime.strptime(m, '%Y-%m').strftime('Month: %B %Y')
            except ValueError:
                label = f'Month: {m}'
            choices.append(label)

        for e in reversed(history):
            choices.append(self._entry_label(e))

        return choices

    @classmethod
    def _entry_label(cls, entry: dict) -> str:
        ts = cls._effective_date(entry) or 'Unknown'
        vendor = entry.get('vendor', 'Unknown Vendor')
        total = entry.get('total_amount', 0)
        curr = entry.get('currency_code', 'PKR')
        uid = entry.get('id', '')[:6]
        return f"{ts}  |  {vendor}  |  {curr} {total:,.0f}  |  #{uid}"

    # ── Filtering ─────────────────────────────────────────────────────────────

    def filter_entries(self, selection: str) -> list[dict]:
        history = self._read()
        if not history or selection in ('All Time', 'No history yet', ''):
            return history

        if selection.startswith('Year: '):
            year = selection[6:]
            return [e for e in history if self._effective_date(e).startswith(year)]

        if selection.startswith('Month: '):
            try:
                dt = datetime.strptime(selection[7:], '%B %Y')
                prefix = dt.strftime('%Y-%m')
                return [e for e in history if self._effective_date(e).startswith(prefix)]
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

            month_key = self._effective_date(e)[:7]
            if len(month_key) == 7:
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


def get_history_manager(session_id: str = 'default', country_code: str | None = None) -> HistoryManager:
    return HistoryManager(session_id, country_code=country_code)


HISTORY = get_history_manager('default')
