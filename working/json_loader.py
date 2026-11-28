"""
json_loader.py – Development mode JSON loader for TaxMate AI.

In DEV_MODE, this module replaces the full OCR + LLM pipeline by:
1. Scanning the Json/ folder for pre-processed FHIR-style receipt JSON files.
2. Matching an uploaded image to the closest JSON file by filename similarity.
3. Mapping the JSON schema into the same structured dict that llm_parser.py produces,
   so all downstream components (charts, history, chatbot) work identically.

Schema supported:
  receipt.store_info.name        → vendor_name
  receipt.transaction_info.date  → date
  receipt.financials.grand_total / .total → total_amount
  receipt.financials.tax.amount  → gst_amount
  receipt.items[].description    → line_items[].name
  receipt.items[].quantity       → line_items[].quantity
  receipt.items[].rate / .unit_price → line_items[].unit_price
  receipt.items[].amount / .total_price → line_items[].line_total
"""

import json
import os
import re

from .llm_parser import VALID_CATEGORIES, _empty_result, _validate_and_clean

# ---------------------------------------------------------------------------
# Category guesser (lightweight, no regex rules — just keyword matching on
# the vendor name so DEV_MODE gives a reasonable category without an LLM call)
# ---------------------------------------------------------------------------
_CATEGORY_HINTS: list[tuple[list[str], str]] = [
    (['restaurant', 'cafe', 'food', 'biryani', 'pizza', 'burger', 'bbq', 'grill',
      'kitchen', 'sweet', 'creme', 'bakery', 'sweets', 'ice cream', 'dessert'], 'Food & Dining'),
    (['grocery', 'superstore', 'mart', 'general store', 'kiryana', 'imtiaz',
      'metro', 'carrefour', 'naheed', 'shopping center', 'shopping'], 'Groceries'),
    (['fuel', 'petrol', 'diesel', 'cng', 'pso', 'shell', 'uber', 'careem',
      'parking', 'toll'], 'Transport'),
    (['pharmacy', 'medical', 'clinic', 'hospital', 'doctor', 'medicine',
      'health', 'lab', 'diagnostic', 'chemist'], 'Medical'),
    (['electricity', 'wapda', 'k-electric', 'sui gas', 'ptcl',
      'internet', 'water', 'lesco'], 'Utilities'),
    (['school', 'college', 'university', 'tuition', 'academy',
      'books', 'stationery', 'institute'], 'Education'),
    (['clothes', 'garment', 'fashion', 'shoes', 'khaadi',
      'gul ahmed', 'bata', 'alkaram', 'sapphire'], 'Clothing'),
    (['jazz', 'telenor', 'zong', 'ufone', 'mobile', 'sim', 'recharge'], 'Telecom'),
    (['zakat', 'sadqa', 'charity', 'donation', 'edhi', 'welfare'], 'Zakat & Donation'),
    (['cinema', 'nueplex', 'cinepax', 'game', 'sports', 'bowling', 'ticket'], 'Entertainment'),
]


def _guess_category(vendor_name: str) -> str:
    lower = vendor_name.lower()
    for keywords, cat in _CATEGORY_HINTS:
        if any(kw in lower for kw in keywords):
            return cat
    return 'Other'


# ---------------------------------------------------------------------------
# File matching helpers
# ---------------------------------------------------------------------------

def _img_stem(name: str) -> str:
    """Strip extension from an image name and return lowercase stem.
    Works on bare filenames AND full paths.
    'shopping-receipt3.jpg'              -> 'shopping-receipt3'
    '/tmp/gradio/abc/shopping-receipt3.jpg' -> 'shopping-receipt3'
    """
    return os.path.splitext(os.path.basename(name))[0].lower().strip()


def _norm(stem: str) -> str:
    """Remove all non-alphanumeric chars for fuzzy comparison.
    'shopping-receipt3' -> 'shoppingreceipt3'
    """
    return re.sub(r'[^a-z0-9]', '', stem)


# Backward-compat aliases used by other modules
def _stem(path: str) -> str:
    return _norm(_img_stem(path))

def _raw_stem(path: str) -> str:
    return _img_stem(path)

def _norm_stem(path: str) -> str:
    return _norm(_img_stem(path))


def find_matching_json(image_name: str, json_folder: str, index: int = 0) -> str | None:
    """
    Find the JSON file whose stem (name without extension) matches the
    image stem.  Simple and direct per the user's plan:

        upload 'shopping-receipt3.jpg'
        stem   = 'shopping-receipt3'
        search Json/ for 'shopping-receipt3.json'  <- exact stem match
        fallback: normalized match, then index

    image_name may be:
      - bare filename:  'shopping-receipt3.jpg'
      - full temp path: '/tmp/gradio/abc/shopping-receipt3.jpg'
    Both produce the correct stem via os.path.basename + splitext.
    """
    # ── 1. Locate the Json folder ──────────────────────────────────────────
    # Build absolute paths so the app works regardless of working directory
    _this_dir = os.path.dirname(os.path.abspath(__file__))  # working/
    _proj_dir = os.path.dirname(_this_dir)                   # project root

    candidates = [
        json_folder,                                          # from config (absolute)
        os.path.join(_this_dir, 'Json'),                     # working/Json/
        os.path.join(_this_dir, 'json'),
        os.path.join(_proj_dir, 'working', 'Json'),          # root/working/Json/
        os.path.join(_proj_dir, 'working', 'json'),
        os.path.join(_proj_dir, 'Json'),                     # root/Json/
        os.path.join(os.getcwd(), 'working', 'Json'),
        os.path.join(os.getcwd(), 'Json'),
    ]

    folder = None
    for c in candidates:
        if c and os.path.isdir(c):
            folder = c
            break

    if folder is None:
        print(f'[json_loader] ERROR: Json folder not found. Tried: {candidates[:3]}')
        return None

    # ── 2. List JSON files ─────────────────────────────────────────────────
    try:
        entries = os.listdir(folder)
    except OSError as e:
        print(f'[json_loader] ERROR listing {folder}: {e}')
        return None

    json_files = sorted([f for f in entries if f.lower().endswith('.json')])
    if not json_files:
        print(f'[json_loader] ERROR: No .json files in {folder}')
        return None

    # ── 3. Compute query stem ──────────────────────────────────────────────
    # Strip extension from whatever was uploaded:
    #   'shopping-receipt3.jpg'              -> query = 'shopping-receipt3'
    #   '/tmp/gradio/abc/shopping-receipt3.jpg' -> query = 'shopping-receipt3'
    query = _img_stem(image_name)   # lowercase, no extension
    print(f'[json_loader] folder={folder}  query="{query}"  available={json_files}')

    # ── 4a. Exact stem match (primary — the user's plan) ──────────────────
    for jf in json_files:
        jf_stem = os.path.splitext(jf)[0].lower().strip()  # strip .json
        if jf_stem == query:
            path = os.path.join(folder, jf)
            print(f'[json_loader] EXACT: "{query}" -> {jf}')
            return path

    # ── 4b. Normalized match (strips hyphens/spaces) ──────────────────────
    query_norm = _norm(query)
    if query_norm:  # only if the query has alphanumeric content
        for jf in json_files:
            jf_norm = _norm(os.path.splitext(jf)[0])
            if jf_norm == query_norm:
                path = os.path.join(folder, jf)
                print(f'[json_loader] NORM:  "{query_norm}" -> {jf}')
                return path

    # ── 4c. Index fallback (Gradio gave a temp hash, no original name) ────
    fallback = json_files[index % len(json_files)]
    path = os.path.join(folder, fallback)
    print(f'[json_loader] FALLBACK index[{index}]: "{query}" has no match -> {fallback}')
    return path


# ---------------------------------------------------------------------------
# Schema mapper
# ---------------------------------------------------------------------------

def _safe_float(value) -> float:
    try:
        return max(0.0, float(value or 0))
    except (ValueError, TypeError):
        return 0.0


def map_json_to_structured(raw_json: dict) -> dict:
    """
    Convert the FHIR-style receipt JSON schema used in the Json/ folder
    into the same structured dict produced by llm_parser.parse_receipt_with_llm().
    """
    receipt = raw_json.get('receipt', raw_json)   # handle both top-level shapes

    # ── Store / vendor info ──────────────────────────────────────────────
    store = receipt.get('store_info', {}) or {}
    vendor_name = str(store.get('name', 'Unknown') or 'Unknown').strip()

    # ── Transaction info ─────────────────────────────────────────────────
    txn = receipt.get('transaction_info', {}) or {}
    raw_date = str(txn.get('date', 'Unknown') or 'Unknown')
    # Normalise common date formats to YYYY-MM-DD
    date = _normalise_date(raw_date)

    # ── Financials ───────────────────────────────────────────────────────
    fin = receipt.get('financials', {}) or {}
    total_amount = _safe_float(
        fin.get('grand_total') or fin.get('total') or fin.get('total_amount')
    )
    tax_block = fin.get('tax', {}) or {}
    gst_amount = _safe_float(
        tax_block.get('amount') if isinstance(tax_block, dict) else tax_block
    )

    # ── Line items ───────────────────────────────────────────────────────
    raw_items = receipt.get('items', []) or []
    line_items = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        name = str(item.get('description', item.get('name', '')) or '').strip()
        if not name:
            continue
        qty        = _safe_float(item.get('quantity', 1))
        unit_price = _safe_float(item.get('rate') or item.get('unit_price'))
        line_total = _safe_float(item.get('amount') or item.get('total_price') or item.get('line_total'))

        # Derive missing values
        if unit_price == 0 and qty > 0 and line_total > 0:
            unit_price = round(line_total / qty, 2)
        if line_total == 0 and unit_price > 0:
            line_total = round(qty * unit_price, 2)

        line_items.append({
            'name':       name,
            'quantity':   qty,
            'unit_price': unit_price,
            'line_total': line_total,
        })

    vendor_category = _guess_category(vendor_name)

    return _validate_and_clean({
        'vendor_name':     vendor_name,
        'date':            date,
        'total_amount':    total_amount,
        'gst_amount':      gst_amount,
        'vendor_category': vendor_category,
        'line_items':      line_items,
    })


def _normalise_date(raw: str) -> str:
    """Try to convert common date strings into YYYY-MM-DD."""
    raw = raw.strip()
    # Already correct
    if re.match(r'^\d{4}-\d{2}-\d{2}$', raw):
        return raw
    # MM/DD/YYYY
    m = re.match(r'^(\d{2})/(\d{2})/(\d{4})$', raw)
    if m:
        return f'{m.group(3)}-{m.group(1)}-{m.group(2)}'
    # DD/MM/YYYY
    m = re.match(r'^(\d{2})/(\d{2})/(\d{4})$', raw)
    if m:
        return f'{m.group(3)}-{m.group(2)}-{m.group(1)}'
    return raw if raw else 'Unknown'


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def load_structured_from_json(image_path: str, json_folder: str, index: int = 0) -> dict | None:
    """
    Main entry point for DEV_MODE.

    Returns a fully validated structured dict (same shape as llm_parser output),
    or None if no matching JSON file could be found / parsed.
    """
    json_path = find_matching_json(image_path, json_folder, index)
    if not json_path:
        print(f'[json_loader] No JSON file found in {json_folder} — falling back to OCR pipeline.')
        return None

    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            raw_json = json.load(f)
        print(f'[json_loader] DEV_MODE: Loaded {os.path.basename(json_path)} for {os.path.basename(image_path)}')
        return map_json_to_structured(raw_json)
    except Exception as exc:
        print(f'[json_loader] Failed to load {json_path}: {exc}')
        return None
