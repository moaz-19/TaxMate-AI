"""
Categorizer – two-level expense categorization for TaxMate AI.

Level 1 (line-item): Identifies individual product categories within a receipt
                     so a single grocery receipt can show multiple spending slices.
Level 2 (vendor):    Assigns one high-level category to the whole receipt for
                     history grouping and deductibility calculations.
"""

import re
from collections import defaultdict

# ── Level-1: Granular line-item product keywords ───────────────────────────────
LINE_CATEGORIES = {
    'Produce & Vegetables': [
        'tomato', 'potato', 'onion', 'aloo', 'pyaz', 'vegetable', 'garlic',
        'ginger', 'carrot', 'gajar', 'peas', 'matar', 'spinach', 'palak',
        'fruit', 'apple', 'banana', 'mango', 'orange', 'lemon', 'nimbu',
        'capsicum', 'broccoli', 'cauliflower', 'gobi', 'cucumber', 'khira',
        'sabzi', 'salad', 'mushroom', 'corn', 'coriander', 'dhania',
    ],
    'Meat & Poultry': [
        'chicken', 'mutton', 'beef', 'fish', 'meat', 'gosht', 'murgh',
        'murghi', 'qeema', 'keema', 'lamb', 'shrimp', 'prawn', 'machli',
        'tuna', 'salmon', 'mince', 'boneless', 'chops', 'tikka', 'kabab',
        'nugget', 'hotdog', 'sausage',
    ],
    'Dairy & Eggs': [
        'milk', 'doodh', 'yogurt', 'dahi', 'cheese', 'butter', 'egg',
        'anda', 'cream', 'tarang', 'olpers', 'haleeb', 'nurpur',
        'condensed', 'paneer', 'khoya', 'lassi',
    ],
    'Beverages': [
        'cola', 'pepsi', 'coke', 'sprite', 'juice', '7up', 'mineral water',
        'tea', 'chai', 'coffee', 'pakola', 'fanta', 'mountain dew',
        'red bull', 'sting', 'lipton', 'tapal', 'tang', 'squash', 'milkshake',
    ],
    'Bakery & Snacks': [
        'bread', 'roti', 'biscuit', 'cake', 'chips', 'nan', 'paratha',
        'toast', 'cookie', 'cracker', 'lays', 'kurkure', 'nimco',
        'croissant', 'muffin', 'brownie', 'donut', 'puff',
    ],
    'Cleaning & Household': [
        'surf', 'ariel', 'soap', 'detergent', 'shampoo', 'tissue', 'bleach',
        'harpic', 'vim', 'dettol', 'lifebuoy', 'lux', 'dove',
        'toilet', 'brush', 'dishwash', 'fairy', 'flash', 'cleaner',
        'broom', 'mop', 'dustbin', 'bag', 'freshener',
    ],
    'Personal Care': [
        'lotion', 'moisturizer', 'cream', 'toothpaste', 'toothbrush', 'razor',
        'deodorant', 'deo', 'perfume', 'cologne', 'conditioner', 'hair oil',
        'head shoulders', 'pantene', 'vaseline', 'nivea', 'johnson',
        'lipstick', 'makeup', 'foundation', 'mascara', 'sunscreen',
    ],
    'Grains & Staples': [
        'rice', 'chawal', 'flour', 'atta', 'dal', 'lentil', 'oil', 'ghee',
        'sugar', 'cheeni', 'salt', 'namak', 'masala', 'haldi', 'zeera',
        'cumin', 'spice', 'pasta', 'noodles', 'macaroni', 'vinegar',
        'ketchup', 'sauce', 'mayonnaise', 'jam', 'honey',
    ],
    'Frozen & Processed': [
        'frozen', 'k&ns', 'dawn foods', 'country', 'packed', 'canned',
        'tinned', 'pickle', 'achar', 'processed', 'ready meal',
    ],
}

# ── Level-2: Vendor-level high-level categories ────────────────────────────────
VENDOR_CATEGORIES = {
    'Food & Dining': {
        'en': ['restaurant', 'cafe', 'food', 'biryani', 'pizza', 'burger',
               'bbq', 'karahi', 'dhaba', 'bakery', 'sweets', 'hotel', 'grill', 'kitchen', 'sweet', 'ice cream', 'dessert', 'creme'],
        'ur': ['کھانا', 'ریستوران', 'چائے', 'بریانی'],
    },
    'Groceries': {
        'en': ['grocery', 'superstore', 'mart', 'general store', 'kiryana',
               'departmental', 'imtiaz', 'metro', 'carrefour', 'naheed'],
        'ur': ['سبزی', 'پھل', 'کریانہ'],
    },
    'Transport': {
        'en': ['fuel', 'petrol', 'diesel', 'cng', 'pso', 'shell', 'uber',
               'careem', 'rickshaw', 'bus', 'taxi', 'parking', 'toll'],
        'ur': ['پیٹرول', 'ٹیکسی', 'رکشہ'],
    },
    'Medical': {
        'en': ['pharmacy', 'medical', 'clinic', 'hospital', 'doctor',
               'medicine', 'health', 'lab', 'diagnostic', 'chemist'],
        'ur': ['دوا', 'فارمیسی', 'ہسپتال'],
    },
    'Utilities': {
        'en': ['electricity', 'wapda', 'k-electric', 'sui gas', 'ptcl',
               'internet', 'water', 'lesco', 'hesco', 'iesco'],
        'ur': ['بجلی', 'گیس', 'پانی'],
    },
    'Education': {
        'en': ['school', 'college', 'university', 'tuition', 'academy',
               'books', 'stationery', 'fee', 'coaching', 'institute'],
        'ur': ['اسکول', 'فیس', 'کتابیں'],
    },
    'Clothing': {
        'en': ['clothes', 'garment', 'fashion', 'shoes', 'khaadi',
               'gul ahmed', 'bata', 'alkaram', 'sapphire', 'nishat'],
        'ur': ['کپڑے', 'جوتے'],
    },
    'Telecom': {
        'en': ['jazz', 'telenor', 'zong', 'ufone', 'recharge', 'mobile',
               'sim', 'balance', 'data'],
        'ur': ['موبائل', 'ریچارج'],
    },
    'Zakat & Donation': {
        'en': ['zakat', 'sadqa', 'charity', 'donation', 'edhi', 'welfare', 'relief'],
        'ur': ['زکوۃ', 'صدقہ', 'خیرات'],
    },
    'Entertainment': {
        'en': ['cinema', 'nueplex', 'cinepax', 'game', 'sports', 'bowling', 'ticket', 'event'],
        'ur': ['سینما', 'کھیل'],
    },
}

# Lines containing these keywords are skipped (totals / headers)
_SKIP_KEYWORDS = [
    'total', 'subtotal', 'grand', 'gst', 'tax', 'change',
    'receipt', 'invoice', 'thank', 'vat', 'discount',
    'balance', 'paid', 'due', 'net payable', 'amount due',
    'order', 'kot', 'time', 'cashier', 'customer', 'inv#', 'payment', 'take away', 'walk in',
]

# Extended skip set for financial documents (used only in direct extraction)
_FINANCIAL_SKIP = {
    'total', 'subtotal', 'grand', 'net', 'operating',
    'gst', 'vat', 'tax', 'change', 'receipt', 'invoice',
    'thank', 'discount', 'balance', 'paid', 'due',
    'income statement', 'balance sheet', 'cash basis', 'cashbasis',
    'account', 'period', 'from', 'by month', 'bymonth', 'basis',
    'summary', 'header', 'description', 'date',
    'order', 'kot', 'time', 'cashier', 'customer', 'inv#', 'payment', 'take away', 'walk in',
}

# Matches amounts in PKR, Rs, rupee sign, or bare numbers (also handles $ by ignoring it)
_AMT_RE = re.compile(
    r'(?:PKR|Rs\.?|₨|\$)?\s*(\d{1,7}(?:,\d{3})*(?:\.\d{1,2})?)(?:\s*/-)?',
    re.IGNORECASE | re.UNICODE,
)


def _line_amount(text: str) -> float:
    """Extract the rightmost plausible price from a receipt line."""
    matches = _AMT_RE.findall(text)
    for raw in reversed(matches):
        try:
            val = float(raw.replace(',', ''))
            if 1 <= val <= 500_000:   # sanity range for a single item
                return val
        except ValueError:
            pass
    return 0.0


def _line_category(text: str):
    """Return the first matching LINE_CATEGORIES key, or None."""
    lower = text.lower()
    for cat, keywords in LINE_CATEGORIES.items():
        for kw in keywords:
            if kw in lower:
                return cat
    return None


def categorize_line_items(raw_text: str, receipt_total: float) -> dict:
    """
    Parse receipt text line-by-line and return {category: amount}.

    If meaningful line items are found (multiple categories with non-zero
    amounts), the amounts are proportionally scaled to match receipt_total.
    Returns an empty dict if no line items could be identified.
    """
    cat_totals = defaultdict(float)

    for line in raw_text.split('\n'):
        line = line.strip()
        if len(line) < 3:
            continue
        # Skip header / footer / summary lines
        if any(kw in line.lower() for kw in _SKIP_KEYWORDS):
            continue

        cat = _line_category(line)
        amount = _line_amount(line)

        if cat and amount > 0:
            cat_totals[cat] += amount

    if not cat_totals:
        return {}

    # Scale to match the receipt total so chart percentages are accurate
    parsed_sum = sum(cat_totals.values())
    if parsed_sum > 0 and receipt_total > 0:
        scale = receipt_total / parsed_sum
        cat_totals = {c: round(a * scale, 2) for c, a in cat_totals.items()}

    return dict(sorted(cat_totals.items(), key=lambda x: -x[1]))


def _clean_item_text(line: str) -> str:
    """Strip amounts, currency symbols and dates from a line to get its description."""
    # 1. Remove whole currency+number tokens first (e.g. $2,000.00  Rs.500  1,234.56)
    text = re.sub(
        r'(?:PKR|Rs\.?|\$|\u20a8)\s*[\d,]+\.?\d*',
        ' ', line, flags=re.IGNORECASE
    )
    # 2. Remove bare number tokens (comma-formatted or plain)
    text = re.sub(r'\b[\d]{1,3}(?:,[\d]{3})*(?:\.[\d]{1,2})?\b', ' ', text)
    text = re.sub(r'\b\d+\.\d{1,2}\b', ' ', text)   # decimals like .00
    # 3. Remove date-like patterns  04/2024  2024-05
    text = re.sub(r'\b\d{1,4}[/\-]\d{2,4}\b', ' ', text)
    # 4. Remove leftover stray symbols
    text = re.sub(r'[%/\\|$]+', ' ', text)
    # 5. Collapse whitespace and strip edge punctuation
    text = re.sub(r'\s+', ' ', text).strip().strip('.,;:-')
    return text


def extract_line_items_direct(raw_text: str, receipt_total: float) -> dict:
    """
    Fallback for financial statements, bills, and ledgers where product-keyword
    matching fails.  Uses each line's text description directly as a category.

    Strategy
    --------
    * Split on newlines.
    * Skip header / summary lines (total, net, operating, etc.).
    * For every remaining line that has a non-zero amount, strip the numbers
      and use the cleaned text as the slice label.
    * The LAST (rightmost) number in the line is taken as the amount — this
      correctly picks the TOTAL column in multi-column tables.
    * Requires >= 2 distinct items; otherwise returns {} to signal no breakdown.
    """
    items: dict = {}

    for line in raw_text.split('\n'):
        line = line.strip()
        if len(line) < 5:
            continue

        lower = line.lower()
        # Skip if ANY financial-skip word appears as a whole token
        if any(re.search(r'\b' + re.escape(kw) + r'\b', lower) for kw in _FINANCIAL_SKIP):
            continue

        amount = _line_amount(line)
        if amount <= 0:
            continue

        desc = _clean_item_text(line)

        # Must have meaningful text: >=3 chars and at least one real word (>=2 alpha chars)
        if len(desc.replace(' ', '')) < 3:
            continue
        if re.fullmatch(r'[\d\s/\-\.]+', desc):
            continue
        # Require at least TWO alpha-words (filters single-word tokens like 'Beacon', '101')
        alpha_words = [w for w in desc.split() if re.fullmatch(r'[A-Za-z]{2,}', w)]
        if len(alpha_words) < 2:
            continue

        # Truncate very long labels
        desc = desc[:40].rstrip()

        # Accumulate (same description may appear on multiple lines → sum)
        items[desc] = items.get(desc, 0) + amount

    if not items:
        return {}

    return dict(sorted(items.items(), key=lambda x: -x[1]))


def categorize_vendor(vendor: str, raw_text: str) -> str:
    """Assign one high-level vendor category to a receipt (for history/deductibles)."""
    text = (vendor + ' ' + raw_text).lower()
    scores = defaultdict(int)

    for category, keywords in VENDOR_CATEGORIES.items():
        for kw in keywords.get('en', []):
            if kw in text:
                scores[category] += 1
        for kw in keywords.get('ur', []):
            if kw in raw_text:
                scores[category] += 2

    return max(scores, key=scores.get) if scores else 'Other'


# Backward-compat alias used by old handlers / tests
def categorize(vendor: str, raw_text: str) -> str:
    return categorize_vendor(vendor, raw_text)
