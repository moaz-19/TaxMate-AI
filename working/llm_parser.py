"""
llm_parser.py – Semantic receipt parser using Groq (Llama-3).

parse_receipt_with_llm(raw_text, api_key, model)
    Reads raw OCR text and returns a strict, validated, deduplicated dict:
    {
        'vendor_name':      str,
        'date':             str,       # YYYY-MM-DD or 'Unknown'
        'total_amount':     float,
        'gst_amount':       float,
        'vendor_category':  str,       # one of VALID_CATEGORIES
        'line_items':       [          # actual purchases only, no headers/metadata
            {'name': str, 'quantity': float, 'unit_price': float, 'line_total': float}
        ]
    }

Falls back gracefully to an empty-but-safe structure if the API call fails
or the OCR text is too garbled to parse.
"""

import json
import re
import traceback

from groq import Groq

VALID_CATEGORIES = [
    'Food & Dining',
    'Groceries',
    'Transport',
    'Medical',
    'Utilities',
    'Education',
    'Clothing',
    'Telecom',
    'Zakat & Donation',
    'Entertainment',
    'Other',
]

_SYSTEM_PROMPT = """You are a precise receipt data extractor for a Pakistani tax application.

Your task is to read raw OCR text from a receipt/invoice and return ONLY a JSON object. No explanation, no markdown, only valid JSON.

RULES:
1. Extract ONLY actual purchased items — ignore order numbers, KOT numbers, table numbers, time stamps, cashier names, customer type, mode of payment, and all other metadata.
2. For each item, correctly identify:
   - "name": the product/service name as a clean string
   - "quantity": the numeric quantity (default 1 if not shown)
   - "unit_price": price PER UNIT (NOT the total line amount if quantity > 1)
   - "line_total": quantity × unit_price
3. "total_amount" is the GRAND TOTAL (including tax), NOT the sub-total.
4. "gst_amount" is the tax/GST/VAT portion only.
5. "vendor_category" MUST be exactly one of these values:
   Food & Dining, Groceries, Transport, Medical, Utilities, Education, Clothing, Telecom, Zakat & Donation, Entertainment, Other
6. "date" must be in YYYY-MM-DD format. Use "Unknown" if not found.
7. Remove ANY duplicate items (same name appearing more than once → merge into one entry and sum quantities).
8. If a field cannot be determined, use: 0.0 for numbers, "Unknown" for strings, [] for line_items.

Return EXACTLY this JSON structure:
{
  "vendor_name": "string",
  "date": "YYYY-MM-DD",
  "total_amount": 0.0,
  "gst_amount": 0.0,
  "vendor_category": "Other",
  "line_items": [
    {"name": "string", "quantity": 1.0, "unit_price": 0.0, "line_total": 0.0}
  ]
}"""


def _empty_result() -> dict:
    return {
        'vendor_name': 'Unknown',
        'date': 'Unknown',
        'total_amount': 0.0,
        'gst_amount': 0.0,
        'vendor_category': 'Other',
        'line_items': [],
    }


def _validate_and_clean(data: dict) -> dict:
    """Validate schema, fix bad values, remove duplicates."""
    result = _empty_result()

    # Scalar fields
    result['vendor_name'] = str(data.get('vendor_name', 'Unknown') or 'Unknown').strip()
    result['date'] = str(data.get('date', 'Unknown') or 'Unknown').strip()
    result['vendor_category'] = (
        data.get('vendor_category', 'Other')
        if data.get('vendor_category') in VALID_CATEGORIES
        else 'Other'
    )

    # Numeric fields — coerce safely
    try:
        result['total_amount'] = max(0.0, float(data.get('total_amount', 0) or 0))
    except (ValueError, TypeError):
        result['total_amount'] = 0.0

    try:
        result['gst_amount'] = max(0.0, float(data.get('gst_amount', 0) or 0))
    except (ValueError, TypeError):
        result['gst_amount'] = 0.0

    # Line items — deduplicate and sanity-check
    raw_items = data.get('line_items', []) or []
    seen: dict = {}  # name.lower() → item dict
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        name = str(item.get('name', '') or '').strip()
        if not name:
            continue

        try:
            qty = max(0.0, float(item.get('quantity', 1) or 1))
        except (ValueError, TypeError):
            qty = 1.0

        try:
            unit_price = max(0.0, float(item.get('unit_price', 0) or 0))
        except (ValueError, TypeError):
            unit_price = 0.0

        # Skip items with no price and no plausible name
        if unit_price == 0.0 and qty == 0.0:
            continue

        # Sanity: unit price must be a plausible PKR amount
        if unit_price > 1_000_000:
            continue

        line_total = round(qty * unit_price, 2)

        key = name.lower()
        if key in seen:
            # Merge duplicate entries
            seen[key]['quantity'] += qty
            seen[key]['line_total'] = round(seen[key]['quantity'] * unit_price, 2)
        else:
            seen[key] = {
                'name': name,
                'quantity': qty,
                'unit_price': unit_price,
                'line_total': line_total,
            }

    result['line_items'] = list(seen.values())
    return result


def parse_receipt_with_llm(
    raw_text: str,
    api_key: str,
    model: str = 'llama-3.3-70b-versatile',
) -> dict:
    """
    Primary entry point.  Returns a validated structured dict.
    Falls back to _empty_result() on any failure.
    """
    if not raw_text or not raw_text.strip():
        return _empty_result()

    if not api_key or api_key.strip() == '':
        return _empty_result()

    try:
        client = Groq(api_key=api_key.strip())

        response = client.chat.completions.create(
            model=model,
            messages=[
                {'role': 'system', 'content': _SYSTEM_PROMPT},
                {'role': 'user', 'content': f'Extract data from this receipt OCR text:\n\n{raw_text.strip()}'},
            ],
            max_tokens=1024,
            temperature=0.0,          # deterministic — we want facts not creativity
            response_format={'type': 'json_object'},
        )

        raw_json = response.choices[0].message.content
        data = json.loads(raw_json)
        return _validate_and_clean(data)

    except Exception as exc:
        print(f'[llm_parser] LLM extraction failed: {exc}\n{traceback.format_exc()}')
        return _empty_result()
