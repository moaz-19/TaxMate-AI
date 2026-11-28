"""
TaxMate AI – Production-hardened Flask Web Server
Wraps working/ backend modules with bounded TTL caches, SQLite WAL storage,
upload validation + cleanup, rate limiting, and HTTP security headers.
"""

import io
import os
import re
import secrets
import shutil
import sys
import tempfile
import threading
import time
import uuid
import warnings
from collections import OrderedDict, deque
from datetime import datetime
from types import SimpleNamespace

import pandas as pd
from flask import Flask, Response, abort, jsonify, render_template, request, session
from PIL import Image
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
warnings.filterwarnings('ignore')

from working.charting import make_receipt_chart
from working.config import (
    DEFAULT_ANNUAL_INCOME,
    FBR_SLABS,
    GROQ_API_KEY,
    TAX_YEAR,
    USE_PREPROCESSED_JSON,
)
from working.handlers import (
    chat_fn,
    delete_history_entry,
    process_images,
    quick_tax,
    view_history,
)
from working.history_manager import get_history_manager
from working.llm_parser import VALID_CATEGORIES
from working.tax_engine import compute_tax, find_deductibles

ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
MAX_UPLOAD_FILES = 10
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get('FLASK_SECRET_KEY', secrets.token_hex(32)),
    MAX_CONTENT_LENGTH=10 * 1024 * 1024,  # 10 MB max per request
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=os.environ.get('FLASK_HTTPS', 'false').lower() == 'true',
    TEMPLATES_AUTO_RELOAD=True,
)


def _check_ocr_available() -> bool:
    if USE_PREPROCESSED_JSON:
        return True
    try:
        import paddleocr  # noqa: F401
        return True
    except ImportError:
        return False


OCR_AVAILABLE = _check_ocr_available()


# ── Bounded TTL + LRU Cache (prevents memory leaks under heavy traffic) ───────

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
    """Thread-safe per-key sliding-window rate limiter with bounded key table."""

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


def _get_session_id() -> str:
    sid = session.get('sid')
    if not sid or not isinstance(sid, str) or len(sid) > 32:
        sid = uuid.uuid4().hex[:16]
        session['sid'] = sid
    return sid


def _get_session_data() -> tuple[str, dict]:
    sid = _get_session_id()
    data = SESSION_CACHE.get(sid)
    if data is None:
        data = {'state': {'tax_result': {}, 'deductibles': {}}, 'chat_history': []}
        SESSION_CACHE.set(sid, data)
    return sid, data


def _req_stub(sid: str):
    return SimpleNamespace(session_hash=sid)


def _store_chart_bytes(sid: str, chart_path: str | None) -> str | None:
    """Read generated PNG into bounded memory cache, delete temp file, and scope to sid."""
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
    CHART_CACHE.set(f'{sid}:{chart_id}', png_bytes)
    return f'/chart/{chart_id}'


def _parse_income(raw_val) -> float:
    try:
        val = float(str(raw_val).replace(',', '').strip())
        if val < 0 or val > 1_000_000_000:
            raise ValueError
        return val
    except (ValueError, TypeError):
        return float(DEFAULT_ANNUAL_INCOME)


# ── Security Headers & Error Handlers ─────────────────────────────────────────

@app.after_request
def add_security_headers(resp: Response) -> Response:
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['X-Frame-Options'] = 'DENY'
    resp.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    resp.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
    resp.headers['Content-Security-Policy'] = (
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "script-src 'self' 'unsafe-inline'; "
        "img-src 'self' blob: data:; "
        "connect-src 'self';"
    )
    return resp


@app.errorhandler(RequestEntityTooLarge)
def handle_large_upload(_err):
    return jsonify({'error': 'Upload exceeds the 10 MB limit.'}), 413


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        'status': 'ok',
        'tax_year': TAX_YEAR,
        'ocr_available': OCR_AVAILABLE,
        'ai_configured': bool(GROQ_API_KEY),
    })


@app.route('/')
def index():
    sid, _ = _get_session_data()
    choices = get_history_manager(sid).dropdown_choices()
    return render_template(
        'index.html',
        tax_year=TAX_YEAR,
        default_income=DEFAULT_ANNUAL_INCOME,
        categories=VALID_CATEGORIES,
        ocr_available=OCR_AVAILABLE,
        ai_configured=bool(GROQ_API_KEY),
        initial_choices=choices,
    )


@app.route('/chart/<chart_id>')
def serve_chart(chart_id: str):
    if not re.fullmatch(r'[a-f0-9]{32}', chart_id):
        abort(404)
    sid = _get_session_id()
    png_bytes = CHART_CACHE.get(f'{sid}:{chart_id}')
    if png_bytes is None:
        abort(404)
    return Response(
        png_bytes,
        mimetype='image/png',
        headers={'Cache-Control': 'private, max-age=600'},
    )


@app.route('/api/expense', methods=['POST'])
def api_add_expense():
    """Log a real expense manually (no OCR dependency, no hardcoded fixtures)."""
    limited = _enforce_rate_limit('expense', limit=60, window_sec=60)
    if limited:
        return limited

    sid, data = _get_session_data()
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
        return jsonify({'error': 'Amount and GST must be valid numbers.'}), 400

    if total <= 0 or total > 1_000_000_000:
        return jsonify({'error': 'Total amount must be greater than 0.'}), 400
    if gst < 0 or gst > total:
        return jsonify({'error': 'GST must be between 0 and the total amount.'}), 400

    category = str(payload.get('category') or 'Other').strip()
    if category not in VALID_CATEGORIES:
        category = 'Other'

    annual_income = _parse_income(payload.get('annual_income', DEFAULT_ANNUAL_INCOME))
    net = round(total - gst, 2)

    history_mgr = get_history_manager(sid)
    saved = history_mgr.save_entry({
        'uploaded_at': datetime.now().isoformat(),
        'date': receipt_date,
        'vendor': vendor,
        'total_amount': total,
        'gst_amount': gst,
        'net_amount': net,
        'category': category,
        'line_categories': {vendor: total},
        'confidence': 1.0,
    })

    all_entries = history_mgr.all_entries()
    df = pd.DataFrame(all_entries)
    tax_res = compute_tax(annual_income)
    deductibles = find_deductibles(df)
    data['state'] = {'tax_result': tax_res, 'deductibles': deductibles}
    SESSION_CACHE.set(sid, data)

    by_cat = df.groupby('category')['total_amount'].sum().sort_values(ascending=False)
    total_spend = round(float(df['total_amount'].sum()), 2)
    total_gst = round(float(df['gst_amount'].sum()), 2)
    top_cat = by_cat.index[0] if not by_cat.empty else category

    chart_path = make_receipt_chart(by_cat.round(2).to_dict(), top_cat, total_spend)

    marginal_rate = 0.0
    for _upper, lower, rate in FBR_SLABS:
        if annual_income > lower:
            marginal_rate = rate
    total_deductible = sum(item['deductible_amt'] for item in deductibles.values())
    tax_saved = round(total_deductible * marginal_rate, 2)

    lines = [
        f"Logged: {saved['vendor']} (Rs. {total:,.2f})",
        f"Session Receipts : {len(all_entries)}",
        f"Total Spending   : Rs. {total_spend:,.2f}",
        f"Total GST Paid   : Rs. {total_gst:,.2f}",
        f"Top Category     : {top_cat}",
        '',
        f"---- FBR Tax Estimate ({TAX_YEAR}) ----",
        f"Annual Income    : Rs. {annual_income:,.0f}",
        f"Annual Tax Due   : Rs. {tax_res['annual_tax']:,.2f}",
        f"Monthly Tax      : Rs. {tax_res['monthly_tax']:,.2f}",
        f"Effective Rate   : {tax_res['effective_rate']}%",
    ]
    if deductibles:
        lines += ['', '-- Deductible Expenses --']
        for cat, item in deductibles.items():
            lines.append(f"  {cat}: Rs. {item['deductible_amt']:,.2f} deductible")
        lines.append(f"Estimated Tax Saved: Rs. {tax_saved:,.2f}")

    return jsonify({
        'summary': '\n'.join(lines),
        'chart_url': _store_chart_bytes(sid, chart_path),
        'rows': list(reversed(all_entries)),
        'total_spend': total_spend,
        'total_gst': total_gst,
        'tax_result': tax_res,
        'deductibles': deductibles,
        'history_choices': history_mgr.dropdown_choices(),
    })


@app.route('/api/analyze', methods=['POST'])
def api_analyze():
    limited = _enforce_rate_limit('analyze', limit=15, window_sec=60)
    if limited:
        return limited

    if not OCR_AVAILABLE:
        return jsonify({
            'error': (
                'Receipt image OCR requires PaddleOCR (not installed in this environment). '
                'Install paddlepaddle + paddleocr for image scanning, or log your receipt using the Manual Entry form.'
            )
        }), 503

    sid, data = _get_session_data()
    annual_income = _parse_income(request.form.get('annual_income', DEFAULT_ANNUAL_INCOME))
    files = [f for f in request.files.getlist('receipts') if f and f.filename]

    if not files:
        return jsonify({'error': 'Upload at least one JPG, PNG, or WebP receipt image.'}), 400
    if len(files) > MAX_UPLOAD_FILES:
        return jsonify({'error': f'Upload at most {MAX_UPLOAD_FILES} receipts per batch.'}), 400

    batch_dir = tempfile.mkdtemp(prefix='taxmate_upload_')
    saved_paths: list[str] = []
    try:
        for file in files:
            clean_name = secure_filename(file.filename)
            ext = os.path.splitext(clean_name)[1].lower()
            if ext not in ALLOWED_EXTENSIONS:
                return jsonify({'error': f'Unsupported file type: {ext or "unknown"}. Use JPG, PNG, or WebP.'}), 400

            raw_bytes = file.read()
            try:
                with Image.open(io.BytesIO(raw_bytes)) as img:
                    img.verify()
            except Exception:
                return jsonify({'error': f'"{clean_name}" is not a valid image file.'}), 400

            dest = os.path.join(batch_dir, f'{uuid.uuid4().hex[:8]}_{clean_name}')
            with open(dest, 'wb') as out:
                out.write(raw_bytes)
            saved_paths.append(dest)

        summary, chart_path, _hidden, display_df, _dropdown, new_state = process_images(
            saved_paths,
            annual_income,
            data['state'],
            request=_req_stub(sid),
        )
        data['state'] = new_state
        SESSION_CACHE.set(sid, data)

        rows = display_df.to_dict(orient='records') if display_df is not None and not display_df.empty else []
        total_spend = round(sum(float(r.get('total_amount', 0) or 0) for r in rows), 2)
        total_gst = round(sum(float(r.get('gst_amount', 0) or 0) for r in rows), 2)
        choices = get_history_manager(sid).dropdown_choices()

        return jsonify({
            'summary': summary,
            'chart_url': _store_chart_bytes(sid, chart_path),
            'rows': rows,
            'total_spend': total_spend,
            'total_gst': total_gst,
            'tax_result': new_state.get('tax_result', {}),
            'deductibles': new_state.get('deductibles', {}),
            'history_choices': choices,
        })
    finally:
        shutil.rmtree(batch_dir, ignore_errors=True)


@app.route('/api/history/choices', methods=['GET'])
def api_history_choices():
    sid, _ = _get_session_data()
    return jsonify({'choices': get_history_manager(sid).dropdown_choices()})


@app.route('/api/history/view', methods=['POST'])
def api_history_view():
    sid, _ = _get_session_data()
    payload = request.get_json(silent=True) or {}
    selection = str(payload.get('selection') or '')
    summary, chart_path, table = view_history(selection, request=_req_stub(sid))
    history_mgr = get_history_manager(sid)
    entries = history_mgr.filter_entries(selection) if selection and selection != 'No history yet' else []
    agg = history_mgr.aggregate(entries) if entries else {}
    return jsonify({
        'summary': summary,
        'chart_url': _store_chart_bytes(sid, chart_path),
        'table': table,
        'agg': agg,
        'entries': list(reversed(entries)),
    })


@app.route('/api/history/delete', methods=['POST'])
def api_history_delete():
    sid, _ = _get_session_data()
    payload = request.get_json(silent=True) or {}
    selection = str(payload.get('selection') or '')
    _dd, _summary, _chart, _table, status_msg = delete_history_entry(selection, request=_req_stub(sid))
    return jsonify({
        'choices': get_history_manager(sid).dropdown_choices(),
        'status': status_msg,
    })


@app.route('/api/chat', methods=['POST'])
def api_chat():
    limited = _enforce_rate_limit('chat', limit=20, window_sec=60)
    if limited:
        return limited

    sid, data = _get_session_data()
    payload = request.get_json(silent=True) or {}
    message = str(payload.get('message') or '').strip()
    if not message:
        return jsonify({'error': 'Message cannot be empty.'}), 400
    if len(message) > 2000:
        return jsonify({'error': 'Message must be 2000 characters or fewer.'}), 400

    # Keep chat history bounded per session
    history = data['chat_history'][-20:]
    updated_history, _ = chat_fn(message, history, data['state'], request=_req_stub(sid))
    data['chat_history'] = updated_history[-24:]
    SESSION_CACHE.set(sid, data)
    return jsonify({'history': data['chat_history']})


@app.route('/api/chat/clear', methods=['POST'])
def api_chat_clear():
    sid, data = _get_session_data()
    data['chat_history'] = []
    SESSION_CACHE.set(sid, data)
    return jsonify({'history': []})


@app.route('/api/quick-tax', methods=['POST'])
def api_quick_tax():
    payload = request.get_json(silent=True) or {}
    try:
        income = float(str(payload.get('income', DEFAULT_ANNUAL_INCOME)).replace(',', '').strip())
        if income < 0 or income > 1_000_000_000:
            raise ValueError
    except (ValueError, TypeError):
        return jsonify({'error': 'Enter a valid income between 0 and 1,000,000,000 PKR.'}), 400
    return jsonify({
        'result': quick_tax(income),
        'structured': compute_tax(income),
    })


if __name__ == '__main__':
    host = os.environ.get('FLASK_HOST', '127.0.0.1')
    port = int(os.environ.get('FLASK_PORT', '5000'))
    app.run(host=host, port=port, debug=False, threaded=True)
