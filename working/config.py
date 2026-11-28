import os
from dotenv import load_dotenv

load_dotenv()

GROQ_MODEL = os.environ.get('GROQ_MODEL', 'qwen/qwen3.8-27b').strip()
GROQ_VISION_MODEL = os.environ.get('GROQ_VISION_MODEL', 'qwen/qwen3.8-27b').strip()
GROQ_API_KEY = os.environ.get('GROQ_API_KEY', '').strip()
TAX_YEAR = int(os.environ.get('TAXMATE_TAX_YEAR', '2026'))
DEFAULT_ANNUAL_INCOME = int(os.environ.get('TAXMATE_DEFAULT_INCOME', '1800000'))

# Development toggle: disabled by default so real uploads are never silently replaced
# by sample JSON fixtures unless explicitly opted in via TAXMATE_USE_JSON=true.
USE_PREPROCESSED_JSON = os.environ.get('TAXMATE_USE_JSON', 'false').lower() == 'true'
JSON_FOLDER = os.path.join(os.path.dirname(__file__), 'Json')

FBR_SLABS = [
    (600_000, 0, 0.00),
    (1_200_000, 600_000, 0.05),
    (2_200_000, 1_200_000, 0.15),
    (3_200_000, 2_200_000, 0.25),
    (4_100_000, 3_200_000, 0.30),
    (float('inf'), 4_100_000, 0.35),
]

DEDUCTIBLE_CATEGORIES = {
    'Medical': 0.10,
    'Education': 1.0,
    'Zakat & Donation': 1.0,
    'Other': 0.0,
}
