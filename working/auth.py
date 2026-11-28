"""
User Authentication store (SQLite WAL + Werkzeug password hashing).
Enables persistent cross-device sync for TaxMate ledgers.
"""

import re
import sqlite3
import threading
import uuid
from datetime import datetime

from werkzeug.security import check_password_hash, generate_password_hash

from .history_manager import DB_PATH, _connect

_AUTH_LOCK = threading.Lock()
_AUTH_INITIALIZED = False
_EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _ensure_auth_schema():
    global _AUTH_INITIALIZED
    if _AUTH_INITIALIZED:
        return
    with _AUTH_LOCK:
        if _AUTH_INITIALIZED:
            return
        with _connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users(email)')
        _AUTH_INITIALIZED = True


def register_user(email: str, password: str, name: str = '') -> tuple[dict | None, str | None]:
    _ensure_auth_schema()
    email_clean = str(email or '').strip().lower()
    if not _EMAIL_RE.match(email_clean) or len(email_clean) > 160:
        return None, 'Enter a valid email address.'
    if not password or len(password) < 8:
        return None, 'Password must be at least 8 characters.'
    if len(password) > 128:
        return None, 'Password is too long.'

    display_name = str(name or email_clean.split('@')[0]).strip()[:80] or 'User'
    user_id = uuid.uuid4().hex[:16]
    pw_hash = generate_password_hash(password)
    now = datetime.now().isoformat()

    try:
        with _connect() as conn:
            conn.execute(
                'INSERT INTO users (id, email, name, password_hash, created_at) VALUES (?, ?, ?, ?, ?)',
                (user_id, email_clean, display_name, pw_hash, now),
            )
    except sqlite3.IntegrityError:
        return None, 'An account with this email already exists.'

    return {'id': user_id, 'email': email_clean, 'name': display_name}, None


def authenticate_user(email: str, password: str) -> tuple[dict | None, str | None]:
    _ensure_auth_schema()
    email_clean = str(email or '').strip().lower()
    if not email_clean or not password:
        return None, 'Email and password are required.'

    with _connect() as conn:
        row = conn.execute(
            'SELECT id, email, name, password_hash FROM users WHERE email = ?',
            (email_clean,),
        ).fetchone()

    if not row or not check_password_hash(row['password_hash'], password):
        return None, 'Invalid email or password.'

    return {'id': row['id'], 'email': row['email'], 'name': row['name']}, None


def get_user_by_id(user_id: str | None) -> dict | None:
    if not user_id:
        return None
    _ensure_auth_schema()
    with _connect() as conn:
        row = conn.execute(
            'SELECT id, email, name FROM users WHERE id = ?',
            (str(user_id),),
        ).fetchone()
    if not row:
        return None
    return {'id': row['id'], 'email': row['email'], 'name': row['name']}


def upsert_oauth_user(email: str, name: str = '', provider: str = 'oauth') -> tuple[dict | None, str | None]:
    """Find an existing user by verified OAuth email, or create one automatically."""
    _ensure_auth_schema()
    email_clean = str(email or '').strip().lower()
    if not _EMAIL_RE.match(email_clean):
        return None, f'{provider.title()} did not provide a valid email address.'

    with _connect() as conn:
        row = conn.execute(
            'SELECT id, email, name FROM users WHERE email = ?',
            (email_clean,),
        ).fetchone()
        if row:
            return {'id': row['id'], 'email': row['email'], 'name': row['name']}, None

        display_name = str(name or email_clean.split('@')[0]).strip()[:80] or 'User'
        user_id = uuid.uuid4().hex[:16]
        # Random unusable password hash for OAuth-created accounts
        pw_hash = generate_password_hash(uuid.uuid4().hex + uuid.uuid4().hex)
        conn.execute(
            'INSERT INTO users (id, email, name, password_hash, created_at) VALUES (?, ?, ?, ?, ?)',
            (user_id, email_clean, display_name, pw_hash, datetime.now().isoformat()),
        )
    return {'id': user_id, 'email': email_clean, 'name': display_name}, None


def change_password(user_id: str, current_password: str, new_password: str) -> tuple[bool, str | None]:
    _ensure_auth_schema()
    if not new_password or len(new_password) < 8:
        return False, 'New password must be at least 8 characters.'
    if len(new_password) > 128:
        return False, 'New password is too long.'
    with _connect() as conn:
        row = conn.execute('SELECT password_hash FROM users WHERE id = ?', (str(user_id),)).fetchone()
        if not row or not check_password_hash(row['password_hash'], current_password or ''):
            return False, 'Current password is incorrect.'
        conn.execute(
            'UPDATE users SET password_hash = ? WHERE id = ?',
            (generate_password_hash(new_password), str(user_id)),
        )
    return True, None


def delete_user_account(user_id: str, password: str) -> tuple[bool, str | None]:
    """Verify password and delete the user account row (caller deletes receipts/budgets/chat)."""
    _ensure_auth_schema()
    with _connect() as conn:
        row = conn.execute('SELECT password_hash FROM users WHERE id = ?', (str(user_id),)).fetchone()
        if not row or not check_password_hash(row['password_hash'], password or ''):
            return False, 'Password is incorrect.'
        conn.execute('DELETE FROM users WHERE id = ?', (str(user_id),))
    return True, None
