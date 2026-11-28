import re
from datetime import datetime

import regex
from dateutil import parser as date_parser


class ReceiptPreprocessor:
    URDU_MAP = {
        'رسید': 'receipt',
        'تاریخ': 'date',
        'رقم': 'amount',
        'کل': 'total',
        'ٹیکس': 'tax',
        'دکان': 'shop',
        'بل': 'bill',
        'ادائیگی': 'payment',
        'نقد': 'cash',
    }
    AMT_RE = regex.compile(r'(?i)(?:PKR|Rs\.?|₨|رقم)?\s*([0-9,]+(?:\.[0-9]+)?)(?:\s*/-)?', regex.UNICODE)
    TAX_RE = regex.compile(r'(?i)(?:GST|Sales\s*Tax|ST|ٹیکس)[\:\s]*([0-9,\.]+)', regex.UNICODE)
    DATE_RE = [
        r'\b(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4})\b',
        r'\b(\d{4}[/\-\.]\d{1,2}[/\-\.]\d{1,2})\b',
        r'\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+\d{2,4})\b',
    ]
    TOTAL_KW = ['total', 'grand total', 'net amount', 'net payable', 'amount due', 'payable', 'کل', 'کل رقم']

    def clean(self, text: str) -> str:
        text = regex.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
        text = regex.sub(r'[ \t]+', ' ', text)
        return text.strip()

    def map_urdu(self, text: str) -> str:
        for urdu, english in self.URDU_MAP.items():
            text = text.replace(urdu, f'[{english}]')
        return text

    def amounts(self, text: str) -> list:
        amounts = []
        for match in self.AMT_RE.finditer(text):
            try:
                amounts.append(float(match.group(1).replace(',', '')))
            except ValueError:
                pass
        return sorted(set(amounts), reverse=True)

    def total(self, text: str) -> float:
        for line in reversed(text.lower().split('\n')):
            if any(keyword in line for keyword in self.TOTAL_KW):
                amounts = self.amounts(line)
                if amounts:
                    return amounts[0]
        amounts = self.amounts(text)
        return amounts[0] if amounts else 0.0

    def date(self, text: str) -> str:
        for pattern in self.DATE_RE:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                try:
                    return date_parser.parse(match.group(1), dayfirst=True).strftime('%Y-%m-%d')
                except Exception:
                    pass
        return datetime.today().strftime('%Y-%m-%d')

    def vendor(self, lines: list) -> str:
        for line in lines[:5]:
            text = line['text'].strip()
            if len(text) > 3 and line['confidence'] > 0.7 and not self.amounts(text) and not re.match(r'^\d', text):
                return text
        return 'Unknown Vendor'

    def gst(self, text: str) -> float:
        match = self.TAX_RE.search(text)
        return float(match.group(1).replace(',', '')) if match else 0.0

