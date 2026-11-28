"""
TaxMate AI – Global 50-Country Production-Hardened Flask Web Server
Features:
  - 50-country tax engine with Filing Status, Worker Type, and State/Local tax toggles
  - User accounts (register/login/logout) with cross-device SQLite WAL sync
  - Country-isolated ledgers with inline receipt editing & original receipt photo vault
  - Cloud Vision OCR via Groq supporting JPG, PNG, WebP, and PDF invoices + live NDJSON ETA stream
  - 1-click CSV Ledger and printable PDF Tax Pack exports
"""

import hashlib
import io
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import uuid
import warnings
from collections import OrderedDict, deque
from datetime import datetime
from types import SimpleNamespace

import pandas as pd
from flask import Flask, Response, abort, jsonify, redirect, render_template, request, send_file, session, stream_with_context, url_for
from PIL import Image
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.utils import secure_filename

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
warnings.filterwarnings('ignore')

from working.auth import (
    authenticate_user,
    change_password,
    delete_user_account,
    get_user_by_id,
    register_user,
    upsert_oauth_user,
)
from working.charting import make_receipt_chart
from working.config import (
    DEFAULT_ANNUAL_INCOME,
    GROQ_API_KEY,
    GROQ_VISION_MODEL,
    TAX_YEAR,
    USE_PREPROCESSED_JSON,
)
from working.countries import COUNTRIES, DEFAULT_COUNTRY_CODE, get_country, list_countries_summary
from working.handlers import (
    chat_fn,
    delete_history_entry,
    quick_tax,
    view_history,
)
from working.history_manager import (
    RECEIPT_VAULT_DIR,
    clear_chat_messages,
    delete_all_owner_data,
    get_budgets,
    get_history_manager,
    load_chat_messages,
    migrate_session_entries,
    save_chat_messages,
    set_budget,
)
from working.llm_parser import VALID_CATEGORIES, parse_receipt_image_with_groq
from working.pdf_tools import (
    build_csv_export,
    build_pdf_tax_pack,
    render_pdf_first_page_to_jpeg,
)
from working.tax_engine import compute_tax, find_deductibles

ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.pdf'}
MAX_UPLOAD_FILES = max(1, int(os.environ.get('TAXMATE_MAX_BATCH_FILES', '3')))
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')

IS_HF_SPACE = bool(os.environ.get('SPACE_ID'))
IS_RENDER = os.environ.get('RENDER', '').lower() == 'true'
IS_HTTPS = IS_HF_SPACE or IS_RENDER or os.environ.get('FLASK_HTTPS', 'false').lower() == 'true'

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config.update(
    SECRET_KEY=os.environ.get('FLASK_SECRET_KEY', secrets.token_hex(32)),
    MAX_CONTENT_LENGTH=12 * 1024 * 1024,  # 12 MB max per request
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='None' if IS_HF_SPACE else 'Lax',
    SESSION_COOKIE_SECURE=IS_HTTPS,
    TEMPLATES_AUTO_RELOAD=True,
)


def _oauth_providers() -> dict[str, bool]:
    return {
        'google': bool(os.environ.get('GOOGLE_CLIENT_ID', '').strip() and os.environ.get('GOOGLE_CLIENT_SECRET', '').strip()),
        'github': bool(os.environ.get('GITHUB_CLIENT_ID', '').strip() and os.environ.get('GITHUB_CLIENT_SECRET', '').strip()),
    }


def _http_json(url: str, data: dict | None = None, headers: dict | None = None) -> dict | list:
    hdrs = {'Accept': 'application/json', 'User-Agent': 'TaxMateAI/1.0'}
    if headers:
        hdrs.update(headers)
    encoded = urllib.parse.urlencode(data).encode('utf-8') if data is not None else None
    req = urllib.request.Request(url, data=encoded, headers=hdrs)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode('utf-8'))


def _check_ocr_available() -> bool:
    return bool(GROQ_API_KEY) or USE_PREPROCESSED_JSON


OCR_AVAILABLE = _check_ocr_available()


# ── Bounded TTL + LRU Cache & Rate Limiter ────────────────────────────────────

class _BoundedTTLCache:
    def __init__(self, max_items: int, ttl_seconds: int):
        self._max = max_items
        self._ttl = ttl_seconds
        self._data: OrderedDict[str, tuple[float, object]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str):
        now = time.monotonic()
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            expires_at, value = item
            if now > expires_at:
                del self._data[key]
                return None
            self._data.move_to_end(key)
            return value

    def set(self, key: str, value):
        now = time.monotonic()
        with self._lock:
            self._data[key] = (now + self._ttl, value)
            self._data.move_to_end(key)
            while len(self._data) > self._max:
                self._data.popitem(last=False)


class _RateLimiter:
    def __init__(self, max_keys: int = 20_000):
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()
        self._max_keys = max_keys
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_sec: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_sec
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket
            else:
                self._buckets.move_to_end(key)

            while bucket and bucket[0] < cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = max(1, int(bucket[0] + window_sec - now) + 1)
                return False, retry_after

            bucket.append(now)
            while len(self._buckets) > self._max_keys:
                self._buckets.popitem(last=False)
            return True, 0


SESSION_CACHE = _BoundedTTLCache(max_items=5_000, ttl_seconds=3600)
CHART_CACHE = _BoundedTTLCache(max_items=500, ttl_seconds=900)
RATE_LIMITER = _RateLimiter()


def _client_ip() -> str:
    forwarded = request.headers.get('X-Forwarded-For', '')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.remote_addr or 'unknown'


def _enforce_rate_limit(bucket_name: str, limit: int, window_sec: int):
    allowed, retry = RATE_LIMITER.allow(f'{bucket_name}:{_client_ip()}', limit, window_sec)
    if not allowed:
        resp = jsonify({'error': f'Too many requests. Please wait {retry}s and try again.'})
        resp.status_code = 429
        resp.headers['Retry-After'] = str(retry)
        return resp
    return None


def _get_anon_sid() -> str:
    sid = session.get('sid')
    if not sid or not isinstance(sid, str) or len(sid) > 32:
        sid = uuid.uuid4().hex[:16]
        session['sid'] = sid
    return sid


def _get_current_user() -> dict | None:
    return get_user_by_id(session.get('user_id'))


def _get_owner_id() -> str:
    uid = session.get('user_id')
    if uid:
        return f'user_{uid}'
    return _get_anon_sid()


def _get_session_data() -> tuple[str, dict]:
    owner = _get_owner_id()
    data = SESSION_CACHE.get(owner)
    if data is None:
        data = {'state': {'tax_result': {}, 'deductibles': {}}, 'chat_history': []}
        SESSION_CACHE.set(owner, data)
    return owner, data


def _req_stub(owner: str):
    return SimpleNamespace(session_hash=owner)


def _get_country_code() -> str:
    code = session.get('country_code')
    if code and code in COUNTRIES:
        return code
    return DEFAULT_COUNTRY_CODE


def _get_active_country() -> dict:
    return get_country(_get_country_code())


def _parse_income(raw_val, default_val: float | None = None) -> float:
    fallback = float(default_val if default_val is not None else DEFAULT_ANNUAL_INCOME)
    try:
        val = float(str(raw_val).replace(',', '').strip())
        if val < 0 or val > 100_000_000_000:
            raise ValueError
        return val
    except (ValueError, TypeError):
        return fallback


def _store_chart_bytes(owner: str, chart_path: str | None) -> str | None:
    if not chart_path or not os.path.isfile(chart_path):
        return None
    try:
        with open(chart_path, 'rb') as f:
            png_bytes = f.read()
    finally:
        try:
            os.remove(chart_path)
        except OSError:
            pass

    chart_id = uuid.uuid4().hex
    CHART_CACHE.set(f'{owner}:{chart_id}', png_bytes)
    return f'/chart/{chart_id}'


def _save_vault_image(owner: str, jpeg_bytes: bytes) -> str:
    """Persist a validated JPEG copy of an uploaded receipt/PDF page-1 in the receipt vault."""
    os.makedirs(RECEIPT_VAULT_DIR, exist_ok=True)
    fname = f'{owner}_{uuid.uuid4().hex[:12]}.jpg'
    dest = os.path.join(RECEIPT_VAULT_DIR, fname)
    with open(dest, 'wb') as out:
        out.write(jpeg_bytes)
    return fname


def _prepare_upload_as_jpeg(raw_bytes: bytes, ext: str) -> bytes:
    """Validate an uploaded image or PDF and normalize to a clean JPEG for Vision OCR + vault."""
    if ext == '.pdf':
        return render_pdf_first_page_to_jpeg(raw_bytes)
    with Image.open(io.BytesIO(raw_bytes)) as img:
        img.verify()
    with Image.open(io.BytesIO(raw_bytes)) as img:
        rgb = img.convert('RGB')
        max_dim = 1800
        if max(rgb.size) > max_dim:
            ratio = max_dim / max(rgb.size)
            rgb = rgb.resize(
                (int(rgb.size[0] * ratio), int(rgb.size[1] * ratio)),
                Image.Resampling.LANCZOS,
            )
        buf = io.BytesIO()
        rgb.save(buf, format='JPEG', quality=88, optimize=True)
        return buf.getvalue()


def _build_dashboard_payload(
    owner: str,
    data: dict,
    country: dict,
    annual_income: float,
    filing_status: str = 'single',
    worker_type: str = 'salaried',
    local_tax_pct: float = 0.0,
) -> dict:
    ccode = country['code']
    sym = country['currency_symbol']
    tax_lbl = country['sales_tax_label']
    history_mgr = get_history_manager(owner, country_code=ccode)
    all_entries = history_mgr.all_entries()

    tax_res = compute_tax(
        annual_income, ccode,
        filing_status=filing_status,
        worker_type=worker_type,
        local_tax_pct=local_tax_pct,
    )

    if not all_entries:
        data['state'] = {'tax_result': tax_res, 'deductibles': {}}
        SESSION_CACHE.set(owner, data)
        return {
            'summary': f"No {country['name']} receipts recorded yet. Log or scan a receipt to generate your breakdown.",
            'chart_url': None,
            'rows': [],
            'total_spend': 0.0,
            'total_gst': 0.0,
            'tax_result': tax_res,
            'deductibles': {},
            'history_choices': history_mgr.dropdown_choices(),
        }

    df = pd.DataFrame(all_entries)
    deductibles = find_deductibles(df, ccode)
    data['state'] = {'tax_result': tax_res, 'deductibles': deductibles}
    SESSION_CACHE.set(owner, data)

    by_cat = df.groupby('category')['total_amount'].sum().sort_values(ascending=False)
    total_spend = round(float(df['total_amount'].sum()), 2)
    total_gst = round(float(df['gst_amount'].sum()), 2)
    top_cat = by_cat.index[0] if not by_cat.empty else 'Other'

    chart_path = make_receipt_chart(
        by_cat.round(2).to_dict(),
        top_cat,
        total_spend,
        label_type='Category',
        currency_symbol=sym,
        currency_code=country['currency_code'],
    )

    marginal_rate = tax_res.get('marginal_rate', 0.0) / 100.0
    total_deductible = sum(item['deductible_amt'] for item in deductibles.values())
    tax_saved = round(total_deductible * marginal_rate, 2)

    lines = [
        f"Receipts ({country['name']}) : {len(all_entries)}",
        f"Total Spending   : {sym}{total_spend:,.2f}",
        f"Total {tax_lbl:<10} : {sym}{total_gst:,.2f}",
        f"Top Category     : {top_cat}",
        '',
        f"---- {country['authority']} Tax Estimate ({country['name']} · {country['tax_year']}) ----",
        f"Annual Income    : {sym}{annual_income:,.0f}",
        f"Annual Tax Due   : {sym}{tax_res['annual_tax']:,.2f}",
        f"Monthly Tax      : {sym}{tax_res['monthly_tax']:,.2f}",
        f"Effective Rate   : {tax_res['effective_rate']}%",
    ]
    if deductibles:
        lines += ['', '-- Potentially Deductible Expenses --']
        for cat, item in deductibles.items():
            lines.append(f"  {cat}: {sym}{item['deductible_amt']:,.2f} deductible")
        lines.append(f"Estimated Tax Saved: {sym}{tax_saved:,.2f}")

    return {
        'summary': '\n'.join(lines),
        'chart_url': _store_chart_bytes(owner, chart_path),
        'rows': list(reversed(all_entries)),
        'total_spend': total_spend,
        'total_gst': total_gst,
        'tax_result': tax_res,
        'deductibles': deductibles,
        'history_choices': history_mgr.dropdown_choices(),
    }


# ── Security Headers & Error Handlers ─────────────────────────────────────────

@app.after_request
def add_security_headers(resp: Response) -> Response:
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    if not IS_HF_SPACE:
        resp.headers['X-Frame-Options'] = 'DENY'
    resp.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    resp.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
    frame_ancestors = "frame-ancestors 'self' https://huggingface.co https://*.hf.space;" if IS_HF_SPACE else "frame-ancestors 'none';"
    resp.headers['Content-Security-Policy'] = (
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "script-src 'self' 'unsafe-inline'; "
        "img-src 'self' blob: data:; "
        "connect-src 'self'; "
        + frame_ancestors
    )
    return resp


@app.errorhandler(RequestEntityTooLarge)
def handle_large_upload(_err):
    return jsonify({'error': 'Upload exceeds the 12 MB limit.'}), 413


# ── Health, Favicon & Main Page ───────────────────────────────────────────────

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        'status': 'ok',
        'tax_year': TAX_YEAR,
        'countries_supported': len(COUNTRIES),
        'ocr_available': OCR_AVAILABLE,
        'ocr_engine': 'groq_vision' if GROQ_API_KEY else 'disabled',
        'vision_model': GROQ_VISION_MODEL if GROQ_API_KEY else None,
        'ai_configured': bool(GROQ_API_KEY),
        'pdf_upload_supported': True,
    })


@app.route('/favicon.ico')
def favicon():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect width="64" height="64" rx="14" fill="#d9532f"/>'
        '<text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" '
        'font-family="Georgia,serif" font-weight="700" font-size="36" fill="#fff">T</text>'
        '</svg>'
    )
    return Response(svg, mimetype='image/svg+xml', headers={'Cache-Control': 'public, max-age=86400'})


@app.route('/manifest.webmanifest')
def manifest():
    return jsonify({
        'name': 'TaxMate — Global Tax & Receipt Ledger',
        'short_name': 'TaxMate',
        'start_url': '/',
        'display': 'standalone',
        'background_color': '#faf7f2',
        'theme_color': '#d9532f',
        'icons': [
            {'src': '/favicon.ico', 'sizes': '64x64', 'type': 'image/svg+xml'},
        ],
    })


@app.route('/sw.js')
def service_worker():
    js = "self.addEventListener('install', () => self.skipWaiting()); self.addEventListener('activate', () => self.clients.claim());"
    return Response(js, mimetype='application/javascript')


@app.route('/')
def index():
    owner, _ = _get_session_data()
    country = _get_active_country()
    user = _get_current_user()
    has_saved_country = bool(session.get('country_code') in COUNTRIES)
    # Signed-in users with a saved country go straight to their ledger; others see the country picker
    show_country_modal = not (bool(user) and has_saved_country)
    choices = get_history_manager(owner, country_code=country['code']).dropdown_choices()
    country_public = {k: v for k, v in country.items() if k != 'slabs'}
    return render_template(
        'index.html',
        country=country_public,
        country_selected=has_saved_country,
        show_country_modal=show_country_modal,
        countries_list=list_countries_summary(),
        current_user=user,
        oauth_providers=_oauth_providers(),
        categories=VALID_CATEGORIES,
        ocr_available=OCR_AVAILABLE,
        ai_configured=bool(GROQ_API_KEY),
        max_upload_files=MAX_UPLOAD_FILES,
        initial_choices=choices,
    )


# ── Auth Routes (Cross-Device Accounts) ───────────────────────────────────────

@app.route('/api/auth/me', methods=['GET'])
def api_auth_me():
    return jsonify({'user': _get_current_user()})


@app.route('/api/auth/register', methods=['POST'])
def api_auth_register():
    limited = _enforce_rate_limit('auth', limit=10, window_sec=60)
    if limited:
        return limited

    anon_sid = _get_anon_sid()
    payload = request.get_json(silent=True) or {}
    user, err = register_user(payload.get('email', ''), payload.get('password', ''), payload.get('name', ''))
    if err:
        return jsonify({'error': err}), 400

    session['user_id'] = user['id']
    migrated = migrate_session_entries(anon_sid, f"user_{user['id']}")
    owner, data = _get_session_data()
    country = _get_active_country()
    dash = _build_dashboard_payload(owner, data, country, country['default_income'])
    return jsonify({'user': user, 'migrated_receipts': migrated, 'dashboard': dash})


@app.route('/api/auth/login', methods=['POST'])
def api_auth_login():
    limited = _enforce_rate_limit('auth', limit=15, window_sec=60)
    if limited:
        return limited

    anon_sid = _get_anon_sid()
    payload = request.get_json(silent=True) or {}
    user, err = authenticate_user(payload.get('email', ''), payload.get('password', ''))
    if err:
        return jsonify({'error': err}), 401

    session['user_id'] = user['id']
    migrated = migrate_session_entries(anon_sid, f"user_{user['id']}")
    owner, data = _get_session_data()
    country = _get_active_country()
    dash = _build_dashboard_payload(owner, data, country, country['default_income'])
    return jsonify({'user': user, 'migrated_receipts': migrated, 'dashboard': dash})


@app.route('/api/auth/logout', methods=['POST'])
def api_auth_logout():
    session.pop('user_id', None)
    owner, data = _get_session_data()
    country = _get_active_country()
    dash = _build_dashboard_payload(owner, data, country, country['default_income'])
    return jsonify({'user': None, 'dashboard': dash})


@app.route('/api/auth/change-password', methods=['POST'])
def api_auth_change_password():
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'Sign in first to change your password.'}), 401
    payload = request.get_json(silent=True) or {}
    ok, err = change_password(user['id'], payload.get('current_password', ''), payload.get('new_password', ''))
    if not ok:
        return jsonify({'error': err}), 400
    return jsonify({'status': 'Password updated successfully.'})


@app.route('/api/auth/account', methods=['DELETE'])
def api_auth_delete_account():
    user = _get_current_user()
    if not user:
        return jsonify({'error': 'Sign in first to delete your account.'}), 401
    payload = request.get_json(silent=True) or {}
    ok, err = delete_user_account(user['id'], payload.get('password', ''))
    if not ok:
        return jsonify({'error': err}), 400
    delete_all_owner_data(f"user_{user['id']}")
    session.pop('user_id', None)
    owner, data = _get_session_data()
    country = _get_active_country()
    dash = _build_dashboard_payload(owner, data, country, country['default_income'])
    return jsonify({'status': 'Account and all associated data permanently deleted.', 'user': None, 'dashboard': dash})


# ── Google & GitHub OAuth 2.0 Sign-In ─────────────────────────────────────────

@app.route('/auth/google')
def auth_google_start():
    client_id = os.environ.get('GOOGLE_CLIENT_ID', '').strip()
    client_secret = os.environ.get('GOOGLE_CLIENT_SECRET', '').strip()
    if not client_id or not client_secret:
        return redirect('/?auth_error=Google+Sign-In+is+not+configured+in+.env')
    state = secrets.token_urlsafe(24)
    session['oauth_state'] = state
    redirect_uri = url_for('auth_google_callback', _external=True)
    params = urllib.parse.urlencode({
        'client_id': client_id,
        'redirect_uri': redirect_uri,
        'response_type': 'code',
        'scope': 'openid email profile',
        'state': state,
        'prompt': 'select_account',
    })
    return redirect(f'https://accounts.google.com/o/oauth2/v2/auth?{params}')


@app.route('/auth/google/callback')
def auth_google_callback():
    expected_state = session.pop('oauth_state', None)
    if not expected_state or request.args.get('state') != expected_state:
        return redirect('/?auth_error=Invalid+OAuth+state.+Please+try+again.')
    code = request.args.get('code')
    if not code:
        return redirect('/?auth_error=Google+sign-in+was+cancelled.')

    client_id = os.environ.get('GOOGLE_CLIENT_ID', '').strip()
    client_secret = os.environ.get('GOOGLE_CLIENT_SECRET', '').strip()
    redirect_uri = url_for('auth_google_callback', _external=True)

    try:
        token_data = _http_json('https://oauth2.googleapis.com/token', data={
            'code': code,
            'client_id': client_id,
            'client_secret': client_secret,
            'redirect_uri': redirect_uri,
            'grant_type': 'authorization_code',
        })
        access_token = token_data.get('access_token', '')
        profile = _http_json(
            'https://openidconnect.googleapis.com/v1/userinfo',
            headers={'Authorization': f'Bearer {access_token}'},
        )
        anon_sid = _get_anon_sid()
        user, err = upsert_oauth_user(profile.get('email', ''), profile.get('name', ''), provider='google')
        if err or not user:
            return redirect('/?auth_error=' + urllib.parse.quote(err or 'Google sign-in failed.'))
        session['user_id'] = user['id']
        migrate_session_entries(anon_sid, f"user_{user['id']}")
        return redirect('/?auth_ok=google')
    except Exception:
        return redirect('/?auth_error=Google+sign-in+failed.+Check+your+client+ID/secret+and+redirect+URI.')


@app.route('/auth/github')
def auth_github_start():
    client_id = os.environ.get('GITHUB_CLIENT_ID', '').strip()
    client_secret = os.environ.get('GITHUB_CLIENT_SECRET', '').strip()
    if not client_id or not client_secret:
        return redirect('/?auth_error=GitHub+Sign-In+is+not+configured+in+.env')
    state = secrets.token_urlsafe(24)
    session['oauth_state'] = state
    redirect_uri = url_for('auth_github_callback', _external=True)
    params = urllib.parse.urlencode({
        'client_id': client_id,
        'redirect_uri': redirect_uri,
        'scope': 'read:user user:email',
        'state': state,
    })
    return redirect(f'https://github.com/login/oauth/authorize?{params}')


@app.route('/auth/github/callback')
def auth_github_callback():
    expected_state = session.pop('oauth_state', None)
    if not expected_state or request.args.get('state') != expected_state:
        return redirect('/?auth_error=Invalid+OAuth+state.+Please+try+again.')
    code = request.args.get('code')
    if not code:
        return redirect('/?auth_error=GitHub+sign-in+was+cancelled.')

    client_id = os.environ.get('GITHUB_CLIENT_ID', '').strip()
    client_secret = os.environ.get('GITHUB_CLIENT_SECRET', '').strip()
    redirect_uri = url_for('auth_github_callback', _external=True)

    try:
        token_data = _http_json('https://github.com/login/oauth/access_token', data={
            'code': code,
            'client_id': client_id,
            'client_secret': client_secret,
            'redirect_uri': redirect_uri,
        })
        access_token = token_data.get('access_token', '')
        auth_hdr = {'Authorization': f'Bearer {access_token}'}
        profile = _http_json('https://api.github.com/user', headers=auth_hdr)
        email = profile.get('email') or ''
        if not email:
            emails = _http_json('https://api.github.com/user/emails', headers=auth_hdr)
            if isinstance(emails, list):
                primary = next((e for e in emails if e.get('primary') and e.get('verified')), None)
                any_verified = next((e for e in emails if e.get('verified')), None)
                picked = primary or any_verified
                email = picked.get('email', '') if picked else ''

        anon_sid = _get_anon_sid()
        user, err = upsert_oauth_user(email, profile.get('name') or profile.get('login') or '', provider='github')
        if err or not user:
            return redirect('/?auth_error=' + urllib.parse.quote(err or 'GitHub sign-in failed.'))
        session['user_id'] = user['id']
        migrate_session_entries(anon_sid, f"user_{user['id']}")
        return redirect('/?auth_ok=github')
    except Exception:
        return redirect('/?auth_error=GitHub+sign-in+failed.+Check+your+client+ID/secret+and+callback+URL.')


# ── Country & Dashboard State Routes ──────────────────────────────────────────

@app.route('/api/countries', methods=['GET'])
def api_countries():
    return jsonify({
        'countries': list_countries_summary(),
        'selected_code': session.get('country_code'),
        'active_country': {k: v for k, v in _get_active_country().items() if k != 'slabs'},
    })


@app.route('/api/country', methods=['POST'])
def api_set_country():
    owner, data = _get_session_data()
    payload = request.get_json(silent=True) or {}
    code = str(payload.get('code') or '').upper().strip()
    if code not in COUNTRIES:
        return jsonify({'error': f'Unsupported country code: {code}'}), 400
    session['country_code'] = code
    country = get_country(code)
    data['state'] = {'tax_result': {}, 'deductibles': {}}
    data['chat_history'] = []
    SESSION_CACHE.set(owner, data)
    dash = _build_dashboard_payload(owner, data, country, country['default_income'])
    return jsonify({
        'country': {k: v for k, v in country.items() if k != 'slabs'},
        'history_choices': dash['history_choices'],
        'dashboard': dash,
    })


@app.route('/api/dashboard/state', methods=['GET'])
def api_dashboard_state():
    owner, data = _get_session_data()
    country = _get_active_country()
    income = _parse_income(request.args.get('income', country['default_income']), country['default_income'])
    dash = _build_dashboard_payload(owner, data, country, income)
    return jsonify(dash)


# ── Chart & Receipt Photo Vault Serving ───────────────────────────────────────

@app.route('/chart/<chart_id>')
def serve_chart(chart_id: str):
    if not re.fullmatch(r'[a-f0-9]{32}', chart_id):
        abort(404)
    owner = _get_owner_id()
    png_bytes = CHART_CACHE.get(f'{owner}:{chart_id}')
    if png_bytes is None:
        abort(404)
    return Response(
        png_bytes,
        mimetype='image/png',
        headers={'Cache-Control': 'private, max-age=600'},
    )


@app.route('/receipt-image/<entry_id>')
def serve_receipt_image(entry_id: str):
    if not re.fullmatch(r'[A-Za-z0-9_-]{8,64}', entry_id):
        abort(404)
    owner = _get_owner_id()
    entry = get_history_manager(owner).get_entry(entry_id)
    if not entry or not entry.get('receipt_file'):
        abort(404)
    fpath = os.path.join(RECEIPT_VAULT_DIR, os.path.basename(entry['receipt_file']))
    if not os.path.isfile(fpath):
        abort(404)
    return send_file(fpath, mimetype='image/jpeg', max_age=3600)


# ── Expense Create & Inline Edit ──────────────────────────────────────────────

@app.route('/api/expense', methods=['POST'])
def api_add_expense():
    limited = _enforce_rate_limit('expense', limit=60, window_sec=60)
    if limited:
        return limited

    owner, data = _get_session_data()
    payload = request.get_json(silent=True) or {}

    vendor = str(payload.get('vendor') or '').strip()
    if not vendor or len(vendor) > 120:
        return jsonify({'error': 'Enter a vendor name (1–120 characters).'}), 400

    receipt_date = str(payload.get('date') or datetime.today().strftime('%Y-%m-%d')).strip()
    if not DATE_RE.match(receipt_date):
        return jsonify({'error': 'Date must be in YYYY-MM-DD format.'}), 400

    try:
        total = round(float(payload.get('total_amount', 0)), 2)
        gst = round(float(payload.get('gst_amount', 0) or 0), 2)
    except (ValueError, TypeError):
        return jsonify({'error': 'Amount and tax must be valid numbers.'}), 400

    if total <= 0 or total > 100_000_000_000:
        return jsonify({'error': 'Total amount must be greater than 0.'}), 400
    if gst < 0 or gst > total:
        return jsonify({'error': 'Tax must be between 0 and the total amount.'}), 400

    category = str(payload.get('category') or 'Other').strip()
    if category not in VALID_CATEGORIES:
        category = 'Other'

    country = _get_active_country()
    annual_income = _parse_income(payload.get('annual_income', country['default_income']), country['default_income'])
    net = round(total - gst, 2)

    history_mgr = get_history_manager(owner, country_code=country['code'])
    if not payload.get('allow_duplicate'):
        dup = history_mgr.find_duplicate(vendor, receipt_date, total)
        if dup:
            return jsonify({
                'error': f"Duplicate receipt detected ({vendor}, {receipt_date}, {country['currency_symbol']}{total:,.2f}). Click 'Save Anyway' to record it twice.",
                'duplicate': True,
            }), 409

    history_mgr.save_entry({
        'uploaded_at': datetime.now().isoformat(),
        'date': receipt_date,
        'vendor': vendor,
        'total_amount': total,
        'gst_amount': gst,
        'net_amount': net,
        'category': category,
        'line_categories': {vendor: total},
        'confidence': 1.0,
        'country_code': country['code'],
        'currency_code': country['currency_code'],
        'receipt_file': '',
    })

    return jsonify(_build_dashboard_payload(owner, data, country, annual_income))


@app.route('/api/expense/<entry_id>', methods=['PUT'])
def api_edit_expense(entry_id: str):
    """Inline edit for any existing receipt in the active user's ledger."""
    if not re.fullmatch(r'[A-Za-z0-9_-]{8,64}', entry_id):
        return jsonify({'error': 'Invalid receipt ID.'}), 400

    owner, data = _get_session_data()
    payload = request.get_json(silent=True) or {}

    vendor = str(payload.get('vendor') or '').strip()
    if not vendor or len(vendor) > 120:
        return jsonify({'error': 'Vendor name must be 1–120 characters.'}), 400

    receipt_date = str(payload.get('date') or '').strip()
    if receipt_date != 'Unknown' and not DATE_RE.match(receipt_date):
        return jsonify({'error': 'Date must be YYYY-MM-DD.'}), 400

    try:
        total = round(float(payload.get('total_amount', 0)), 2)
        gst = round(float(payload.get('gst_amount', 0) or 0), 2)
    except (ValueError, TypeError):
        return jsonify({'error': 'Amount and tax must be valid numbers.'}), 400

    if total <= 0 or gst < 0 or gst > total:
        return jsonify({'error': 'Total must be > 0 and tax must be between 0 and total.'}), 400

    category = str(payload.get('category') or 'Other').strip()
    if category not in VALID_CATEGORIES:
        category = 'Other'

    country = _get_active_country()
    history_mgr = get_history_manager(owner, country_code=country['code'])
    updated = history_mgr.update_entry(entry_id, {
        'vendor': vendor,
        'date': receipt_date,
        'category': category,
        'total_amount': total,
        'gst_amount': gst,
    })
    if not updated:
        return jsonify({'error': 'Receipt not found.'}), 404

    annual_income = _parse_income(payload.get('annual_income', country['default_income']), country['default_income'])
    dash = _build_dashboard_payload(owner, data, country, annual_income)
    return jsonify({'entry': updated, 'dashboard': dash})


# ── Streaming OCR Scan (JPG, PNG, WebP, and PDF Invoices) ─────────────────────

@app.route('/api/analyze-stream', methods=['POST'])
def api_analyze_stream():
    limited = _enforce_rate_limit('analyze', limit=15, window_sec=60)
    if limited:
        return limited

    if not OCR_AVAILABLE:
        return jsonify({'error': 'Cloud receipt OCR requires GROQ_API_KEY in your .env file.'}), 503

    owner, data = _get_session_data()
    country = _get_active_country()
    ccode = country['code']
    sym = country['currency_symbol']
    tax_lbl = country['sales_tax_label']
    annual_income = _parse_income(request.form.get('annual_income', country['default_income']), country['default_income'])
    files = [f for f in request.files.getlist('receipts') if f and f.filename]

    if not files:
        return jsonify({'error': 'Upload at least one JPG, PNG, WebP, or PDF receipt.'}), 400
    if len(files) > MAX_UPLOAD_FILES:
        return jsonify({'error': f'Upload at most {MAX_UPLOAD_FILES} receipts per batch.'}), 400

    batch_dir = tempfile.mkdtemp(prefix='taxmate_upload_')
    saved_items: list[tuple[str, str, bytes]] = []
    try:
        for file in files:
            clean_name = secure_filename(file.filename)
            ext = os.path.splitext(clean_name)[1].lower()
            if ext not in ALLOWED_EXTENSIONS:
                shutil.rmtree(batch_dir, ignore_errors=True)
                return jsonify({'error': f'Unsupported file type: {ext or "unknown"}. Use JPG, PNG, WebP, or PDF.'}), 400

            raw_bytes = file.read()
            try:
                jpeg_bytes = _prepare_upload_as_jpeg(raw_bytes, ext)
            except Exception:
                shutil.rmtree(batch_dir, ignore_errors=True)
                return jsonify({'error': f'"{clean_name}" is not a valid image or PDF file.'}), 400

            dest = os.path.join(batch_dir, f'{uuid.uuid4().hex[:8]}.jpg')
            with open(dest, 'wb') as out:
                out.write(jpeg_bytes)
            saved_items.append((clean_name, dest, jpeg_bytes))
    except Exception:
        shutil.rmtree(batch_dir, ignore_errors=True)
        raise

    def emit(obj: dict) -> str:
        return json.dumps(obj, ensure_ascii=False) + '\n'

    def generate():
        total_files = len(saved_items)
        history_mgr = get_history_manager(owner, country_code=ccode)
        batch_rows = []
        durations: list[float] = []
        est_per_img = 4.0

        try:
            yield emit({
                'type': 'start',
                'total': total_files,
                'eta_seconds': round(total_files * est_per_img + 1.5, 1),
            })

            for idx, (orig_name, image_path, jpeg_bytes) in enumerate(saved_items, start=1):
                avg_sec = (sum(durations) / len(durations)) if durations else est_per_img
                remaining_after = total_files - idx
                yield emit({
                    'type': 'progress',
                    'index': idx,
                    'total': total_files,
                    'filename': orig_name,
                    'stage': f'Scanning receipt {idx} of {total_files}: {orig_name}',
                    'eta_seconds': round(avg_sec + remaining_after * avg_sec + 1.5, 1),
                })

                t0 = time.monotonic()
                wait_events: list[float] = []
                result_holder: dict = {}
                err_holder: dict = {}
                done_evt = threading.Event()
                wait_evt = threading.Event()

                def _on_wait(sec: float):
                    wait_events.append(sec)
                    wait_evt.set()

                def _run_ocr():
                    try:
                        result_holder['structured'] = parse_receipt_image_with_groq(
                            image_path, GROQ_API_KEY, GROQ_VISION_MODEL, on_wait=_on_wait, country=country
                        )
                    except Exception as exc:
                        err_holder['exc'] = exc
                    finally:
                        done_evt.set()
                        wait_evt.set()

                threading.Thread(target=_run_ocr, daemon=True).start()

                while not done_evt.is_set():
                    wait_evt.wait(timeout=0.5)
                    wait_evt.clear()
                    while wait_events:
                        w_sec = wait_events.pop(0)
                        yield emit({
                            'type': 'rate_limit',
                            'index': idx,
                            'total': total_files,
                            'filename': orig_name,
                            'wait_seconds': round(w_sec, 1),
                            'eta_seconds': round(w_sec + avg_sec + remaining_after * avg_sec + 1.5, 1),
                            'stage': f'Groq rate limit pause ({int(round(w_sec))}s) before receipt {idx}/{total_files}…',
                        })

                elapsed_img = max(0.5, time.monotonic() - t0)
                durations.append(elapsed_img)

                if 'exc' in err_holder:
                    err_msg = str(err_holder['exc'])
                    friendly = 'Rate limited by Groq — please retry' if '429' in err_msg else f'Scan failed: {err_msg[:36]}'
                    batch_rows.append({'vendor': friendly})
                else:
                    structured = result_holder['structured']
                    vendor = structured['vendor_name']
                    date = structured['date']
                    total = structured['total_amount']
                    gst = structured['gst_amount']
                    net = round(total - gst, 2) if total > gst else total
                    vendor_category = structured['vendor_category']

                    line_cats: dict = {}
                    for item in structured.get('line_items', []):
                        name = item.get('name', 'Item')
                        lt = item.get('line_total', 0.0)
                        if lt > 0:
                            line_cats[name] = round(lt, 2)

                    img_hash = hashlib.sha256(jpeg_bytes).hexdigest()
                    dup = history_mgr.find_duplicate(vendor, date, total, content_hash=img_hash)
                    if dup:
                        batch_rows.append({'vendor': f'{vendor} (duplicate skipped)'})
                        yield emit({
                            'type': 'duplicate',
                            'index': idx,
                            'total': total_files,
                            'filename': orig_name,
                            'vendor': vendor,
                        })
                    else:
                        vault_fname = _save_vault_image(owner, jpeg_bytes)
                        saved_entry = history_mgr.save_entry({
                            'uploaded_at': datetime.now().isoformat(),
                            'date': date,
                            'vendor': vendor,
                            'total_amount': total,
                            'gst_amount': gst,
                            'net_amount': net,
                            'category': vendor_category,
                            'line_categories': line_cats,
                            'confidence': 1.0,
                            'country_code': ccode,
                            'currency_code': country['currency_code'],
                            'receipt_file': vault_fname,
                            'content_hash': img_hash,
                        })
                        batch_rows.append(saved_entry)

                new_avg = sum(durations) / len(durations)
                yield emit({
                    'type': 'item_done',
                    'index': idx,
                    'total': total_files,
                    'filename': orig_name,
                    'vendor': batch_rows[-1]['vendor'],
                    'eta_seconds': round((total_files - idx) * new_avg + 1.2, 1),
                })

            yield emit({
                'type': 'finalizing',
                'stage': f"Calculating {country['authority']} tax & rendering spending chart…",
                'eta_seconds': 1.2,
            })

            dash_payload = _build_dashboard_payload(owner, data, country, annual_income)
            yield emit({'type': 'complete', 'data': dash_payload})
        except Exception as exc:
            yield emit({'type': 'error', 'error': str(exc)})
        finally:
            shutil.rmtree(batch_dir, ignore_errors=True)

    return Response(
        stream_with_context(generate()),
        mimetype='application/x-ndjson',
        headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'},
    )


# ── History, Exports, Chat & Calculator ───────────────────────────────────────

@app.route('/api/history/choices', methods=['GET'])
def api_history_choices():
    owner, _ = _get_session_data()
    return jsonify({'choices': get_history_manager(owner, country_code=_get_country_code()).dropdown_choices()})


@app.route('/api/history/view', methods=['POST'])
def api_history_view():
    owner, _ = _get_session_data()
    ccode = _get_country_code()
    payload = request.get_json(silent=True) or {}
    selection = str(payload.get('selection') or '')
    summary, chart_path, table = view_history(selection, request=_req_stub(owner), country_code=ccode)
    history_mgr = get_history_manager(owner, country_code=ccode)
    entries = history_mgr.filter_entries(selection) if selection and selection != 'No history yet' else []
    agg = history_mgr.aggregate(entries) if entries else {}
    return jsonify({
        'summary': summary,
        'chart_url': _store_chart_bytes(owner, chart_path),
        'table': table,
        'agg': agg,
        'entries': list(reversed(entries)),
    })


@app.route('/api/history/delete', methods=['POST'])
def api_history_delete():
    owner, _ = _get_session_data()
    ccode = _get_country_code()
    payload = request.get_json(silent=True) or {}
    selection = str(payload.get('selection') or '')
    _dd, _summary, _chart, _table, status_msg = delete_history_entry(
        selection, request=_req_stub(owner), country_code=ccode
    )
    return jsonify({
        'choices': get_history_manager(owner, country_code=ccode).dropdown_choices(),
        'status': status_msg,
    })


@app.route('/api/history/bulk-delete', methods=['POST'])
def api_history_bulk_delete():
    owner, data = _get_session_data()
    country = _get_active_country()
    ccode = country['code']
    payload = request.get_json(silent=True) or {}
    ids = payload.get('ids') or []
    if not isinstance(ids, list) or not ids:
        return jsonify({'error': 'Select at least one receipt to delete.'}), 400
    hm = get_history_manager(owner, country_code=ccode)
    removed = hm.bulk_delete([str(i) for i in ids[:100]])
    dash = _build_dashboard_payload(owner, data, country, country['default_income'])
    return jsonify({'deleted': removed, 'choices': hm.dropdown_choices(), 'dashboard': dash})


@app.route('/api/budgets', methods=['GET'])
def api_get_budgets():
    owner, _ = _get_session_data()
    country = _get_active_country()
    ccode = country['code']
    limits = get_budgets(owner, ccode)
    month_prefix = datetime.now().strftime('%Y-%m')
    entries = get_history_manager(owner, country_code=ccode).all_entries()
    spent_this_month: dict[str, float] = {}
    for e in entries:
        eff_date = str(e.get('date') or e.get('uploaded_at') or '')
        if eff_date.startswith(month_prefix):
            cat = e.get('category', 'Other')
            spent_this_month[cat] = round(spent_this_month.get(cat, 0.0) + float(e.get('total_amount', 0) or 0), 2)
    return jsonify({
        'month': month_prefix,
        'limits': limits,
        'spent': spent_this_month,
        'filing_deadline': country['filing_deadline'],
    })


@app.route('/api/budgets', methods=['POST'])
def api_set_budget():
    owner, _ = _get_session_data()
    country = _get_active_country()
    payload = request.get_json(silent=True) or {}
    category = str(payload.get('category') or '').strip()
    if category not in VALID_CATEGORIES:
        return jsonify({'error': 'Invalid category.'}), 400
    try:
        limit_val = float(payload.get('monthly_limit', 0) or 0)
    except (ValueError, TypeError):
        return jsonify({'error': 'Budget limit must be a valid number.'}), 400
    if limit_val < 0 or limit_val > 100_000_000_000:
        return jsonify({'error': 'Budget limit out of range.'}), 400
    set_budget(owner, country['code'], category, limit_val)
    return api_get_budgets()


@app.route('/api/export/csv', methods=['GET'])
def api_export_csv():
    owner, _ = _get_session_data()
    country = _get_active_country()
    entries = get_history_manager(owner, country_code=country['code']).all_entries()
    csv_text = build_csv_export(entries, country)
    fname = f"TaxMate_{country['code']}_Ledger_{datetime.now().strftime('%Y%m%d')}.csv"
    return Response(
        csv_text.encode('utf-8'),
        mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename="{fname}"'},
    )


@app.route('/api/export/pdf', methods=['GET'])
def api_export_pdf():
    owner, _ = _get_session_data()
    country = _get_active_country()
    ccode = country['code']
    entries = get_history_manager(owner, country_code=ccode).all_entries()

    income = _parse_income(request.args.get('income', country['default_income']), country['default_income'])
    filing_status = request.args.get('filing_status', 'single')
    worker_type = request.args.get('worker_type', 'salaried')
    try:
        local_tax_pct = float(request.args.get('local_tax_pct', 0) or 0)
    except (ValueError, TypeError):
        local_tax_pct = 0.0

    tax_res = compute_tax(
        income, ccode,
        filing_status=filing_status,
        worker_type=worker_type,
        local_tax_pct=local_tax_pct,
    )
    df = pd.DataFrame(entries) if entries else pd.DataFrame()
    deductibles = find_deductibles(df, ccode)

    chart_bytes = None
    if entries:
        by_cat = df.groupby('category')['total_amount'].sum().sort_values(ascending=False)
        top_cat = by_cat.index[0] if not by_cat.empty else 'Other'
        total_spend = round(float(df['total_amount'].sum()), 2)
        cpath = make_receipt_chart(
            by_cat.round(2).to_dict(), top_cat, total_spend,
            label_type='Category',
            currency_symbol=country['currency_symbol'],
            currency_code=country['currency_code'],
        )
        if cpath and os.path.isfile(cpath):
            try:
                with open(cpath, 'rb') as f:
                    chart_bytes = f.read()
            finally:
                try:
                    os.remove(cpath)
                except OSError:
                    pass

    pdf_bytes = build_pdf_tax_pack(entries, country, tax_res, deductibles, chart_bytes=chart_bytes)
    fname = f"TaxMate_{ccode}_TaxPack_{datetime.now().strftime('%Y%m%d')}.pdf"
    return Response(
        pdf_bytes,
        mimetype='application/pdf',
        headers={'Content-Disposition': f'attachment; filename="{fname}"'},
    )


@app.route('/api/chat', methods=['POST'])
def api_chat():
    limited = _enforce_rate_limit('chat', limit=20, window_sec=60)
    if limited:
        return limited

    owner, data = _get_session_data()
    payload = request.get_json(silent=True) or {}
    message = str(payload.get('message') or '').strip()
    if not message:
        return jsonify({'error': 'Message cannot be empty.'}), 400
    if len(message) > 2000:
        return jsonify({'error': 'Message must be 2000 characters or fewer.'}), 400

    ccode = _get_country_code()
    history = load_chat_messages(owner, ccode)[-20:]
    updated_history, _ = chat_fn(message, history, data['state'], request=_req_stub(owner), country_code=ccode)
    save_chat_messages(owner, ccode, updated_history[-24:])
    return jsonify({'history': updated_history[-24:]})


@app.route('/api/chat/history', methods=['GET'])
def api_chat_history():
    owner, _ = _get_session_data()
    return jsonify({'history': load_chat_messages(owner, _get_country_code())})


@app.route('/api/chat/clear', methods=['POST'])
def api_chat_clear():
    owner, _ = _get_session_data()
    clear_chat_messages(owner, _get_country_code())
    return jsonify({'history': []})


@app.route('/api/quick-tax', methods=['POST'])
def api_quick_tax():
    country = _get_active_country()
    ccode = country['code']
    payload = request.get_json(silent=True) or {}
    try:
        income = float(str(payload.get('income', country['default_income'])).replace(',', '').strip())
        if income < 0 or income > 100_000_000_000:
            raise ValueError
    except (ValueError, TypeError):
        return jsonify({'error': f"Enter a valid income amount in {country['currency_code']}."}), 400

    filing_status = payload.get('filing_status', 'single')
    worker_type = payload.get('worker_type', 'salaried')
    try:
        local_tax_pct = float(payload.get('local_tax_pct', 0) or 0)
    except (ValueError, TypeError):
        local_tax_pct = 0.0

    return jsonify({
        'result': quick_tax(
            income, ccode,
            filing_status=filing_status,
            worker_type=worker_type,
            local_tax_pct=local_tax_pct,
        ),
        'structured': compute_tax(
            income, ccode,
            filing_status=filing_status,
            worker_type=worker_type,
            local_tax_pct=local_tax_pct,
        ),
    })


if __name__ == '__main__':
    host = os.environ.get('FLASK_HOST', '127.0.0.1')
    port = int(os.environ.get('FLASK_PORT', '5000'))
    app.run(host=host, port=port, debug=False, threaded=True)
