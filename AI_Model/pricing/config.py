"""
Central settings for the Kalakriti pricing pipeline.

Every stage (scraper, extractor, cleaning, features, training, demo app) reads
its rules from this file. To add a category, a column, a label mapping or a
state, edit this file. No other file should hard-code these values.

Matching rules:
  - State names are matched as whole words, so "Rajasthani" never matches "Rajasthan".
  - All other keyword matching is case-insensitive substring matching.

Sections:
  1. Paths
  2. Categories and sources
  3. Output schema (one definition for every column)
  4. Specification label mapping (page labels -> schema fields)
  5. Normalization rules (styles, materials, decoration, states, blouse, length)
  6. Price rules
  7. Training and app settings
"""

from pathlib import Path

# ---------- 1. Paths ----------
BASE_DIR = Path(__file__).resolve().parent              # AI_Model/pricing
AI_MODEL_DIR = BASE_DIR.parent                          # AI_Model

DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"                              # one JSON file per category
SCRAPER_CACHE_DIR = BASE_DIR / "scraper" / "html_cache"
ARTIFACTS_DIR = BASE_DIR / "artifacts"

CANONICAL_DATA_PATH = DATA_DIR / "canonical_dataset.csv"
CLEANED_DATA_PATH = DATA_DIR / "cleaned_dataset.csv"
CLEANING_REPORT_PATH = DATA_DIR / "cleaning_report.json"
EXTRACTION_REPORT_PATH = DATA_DIR / "extraction_report.json"

MODEL_PATH = ARTIFACTS_DIR / "price_model.joblib"
PREPROCESSOR_PATH = ARTIFACTS_DIR / "preprocessor.joblib"
METADATA_PATH = ARTIFACTS_DIR / "model_metadata.json"

GI_REGISTRY_PATH = AI_MODEL_DIR / "gi_mapping" / "gi_registry.json"
FESTIVAL_CALENDAR_PATH = AI_MODEL_DIR / "trends" / "festival_calendar.json"


def raw_file_for(category_key: str) -> Path:
    """Path of the raw scraped file for one category."""
    return RAW_DIR / f"{category_key}.json"


# ---------- 2. Categories and sources ----------
# enabled:        True = scraped, extracted and cleaned. False = ignored by every stage.
# url:            category page to download when no cached HTML exists. None = no download.
# product_type:   "finished" (priced per piece or set) or "raw" (priced per meter, kg or gram).
# craft_category: written to craft_category when the listing does not name one.
CATEGORIES = {
    "saree": {
        "url": "https://dir.indiamart.com/impcat/handloom-sarees.html",
        "enabled": True,
        "product_type": "finished",
        "craft_category": "saree",
        "source": "indiamart",
    },
    "brass": {
        "url": "https://dir.indiamart.com/impcat/brass-handicrafts.html",
        "enabled": False,
        "product_type": "finished",
        "craft_category": "brass",
        "source": "indiamart",
    },
    "pottery": {
        "url": None,
        "enabled": False,
        "product_type": "finished",
        "craft_category": "pottery",
        "source": "indiamart",
    },
    "woodwork": {
        "url": None,
        "enabled": False,
        "product_type": "finished",
        "craft_category": "woodwork",
        "source": "indiamart",
    },
    "painting": {
        "url": None,
        "enabled": False,
        "product_type": "finished",
        "craft_category": "painting",
        "source": "indiamart",
    },
}

# Where listings come from. Channel and seller type come from the source,
# so a retail listing is marked retail without guessing row by row.
SOURCES = {
    "indiamart": {
        "display_name": "IndiaMART",
        "channel": "wholesale",
        "seller_type": "wholesaler",
    },
    # "flipkart": {"channel": "retail", "seller_type": "retailer"},   # later
    # "etsy": {"channel": "export", "seller_type": "exporter"},       # later
}

SCRAPER_USER_AGENT = "KalakritiPrototype/1.0 (educational research)"
SCRAPER_DELAY_MIN_SECONDS = 2.0
SCRAPER_DELAY_MAX_SECONDS = 4.5
SCRAPER_REQUEST_TIMEOUT_SECONDS = 20
SCRAPER_MIN_TITLE_LENGTH = 5
SCRAPER_ALLOW_LIVE_FETCH = False


def enabled_categories() -> dict:
    return {key: cfg for key, cfg in CATEGORIES.items() if cfg["enabled"]}


# ---------- 3. Output schema ----------
# One entry per column of cleaned_dataset.csv, in column order.
# Roles:
#   id           identifies a listing; never a feature
#   audit        kept for traceability and future filters; never a feature
#   categorical  one-hot encoded
#   binary       0/1, passed through
#   ordinal      ranked integer; levels in ORDINAL_LEVELS
#   numeric      scaled; missing values imputed during training
#   cyclical     encoded as sin/cos using CYCLICAL_PERIODS
#   app_input    entered by the user at prediction time; not trained on
#   target       the value the model predicts
OUTPUT_SCHEMA = [
    ("listing_id", "id"),
    ("category_key", "audit"),
    ("product_type", "audit"),
    ("source", "audit"),
    ("seller_name", "audit"),
    ("seller_city", "audit"),
    ("state_source", "audit"),
    ("source_url", "audit"),
    ("scraped_at", "audit"),
    ("mrp_inr", "audit"),
    ("craft_category", "categorical"),
    ("craft_style", "categorical"),
    ("material", "categorical"),
    ("production_method", "categorical"),
    ("occasion", "categorical"),
    ("state", "categorical"),
    ("channel", "categorical"),
    ("seller_type", "categorical"),
    ("gi_tagged", "binary"),
    ("set_includes_blouse", "binary"),
    ("decoration_complexity", "ordinal"),
    ("length_cm", "numeric"),
    ("days_to_next_festival", "numeric"),
    ("month", "cyclical"),
    ("labour_hours", "app_input"),
    ("selling_price_inr", "target"),
]

TARGET_COLUMN = "selling_price_inr"
ORDINAL_LEVELS = {"decoration_complexity": [1, 2, 3, 4]}
CYCLICAL_PERIODS = {"month": 12}


def canonical_schema_columns() -> list[str]:
    return [name for name, _ in OUTPUT_SCHEMA]


def columns_with_role(*roles: str) -> list[str]:
    return [name for name, role in OUTPUT_SCHEMA if role in roles]


def all_feature_columns() -> list[str]:
    """Columns the model learns from. Excludes ids, audit columns, app inputs and the target."""
    return columns_with_role("categorical", "binary", "ordinal", "numeric", "cyclical")


CATEGORICAL_FEATURES = columns_with_role("categorical")
BINARY_FEATURES = columns_with_role("binary")
ORDINAL_FEATURES = {c: ORDINAL_LEVELS[c] for c in columns_with_role("ordinal")}
NUMERICAL_FEATURES = columns_with_role("numeric")
CYCLICAL_FEATURES = {c: CYCLICAL_PERIODS[c] for c in columns_with_role("cyclical")}


# ---------- 4. Specification label mapping ----------
# Label shown on the listing card -> schema field it feeds.
# Matching ignores letter case and repeated spaces ("Product  Color" = "product color").
# A label listed nowhere here is ignored, so a new label never breaks the pipeline.
SPEC_LABEL_MAP = {
    "material_raw": ["Fabric", "Material", "Fabric Type"],
    "craft_style_raw": ["Saree Type"],
    "decoration_raw": ["Work", "Design", "Pattern", "Pattern/Style", "Weave", "Border Style", "Saree Style"],
    "occasion_raw": ["Occasion"],
    "length_raw": ["Saree Length"],
    "set_content_raw": ["Set Content"],
}

# Labels that describe something other than the listed product. Written down so
# the decision is visible. They are ignored by the same rule as unlisted labels.
SPEC_LABELS_IGNORED = ["Brand", "Brand Name", "Blouse Fabric"]


# ---------- 5. Normalization rules ----------
# Known misspellings seen in listings. Lowercase keys and values.
TYPO_CORRECTIONS = {
    "handlome": "handloom",
    "kanchivaram": "kanchipuram",
}

# Craft style keyword -> canonical style name. No match gives DEFAULT_CRAFT_STYLE.
CRAFT_STYLE_CANONICAL = {
    "banarasi": "Banarasi",
    "paithani": "Paithani",
    "jamdani": "Jamdani",
    "chanderi": "Chanderi",
    "kanchipuram": "Kanchipuram",
    "bhagalpuri": "Bhagalpuri",
    "tussar": "Tussar",
    "khadi": "Khadi",
    "gadwal": "Gadwal",
    "sambalpuri": "Sambalpuri",
    "kalamkari": "Kalamkari",
    "patola": "Patola",
    "ikat": "Ikat",
    "maharani": "Maharani",
}
DEFAULT_CRAFT_STYLE = "General"

# Fabric text -> canonical material. The first match wins, so compound names
# ("cotton silk") come before their parts ("silk", "cotton").
MATERIAL_RULES = [
    ("cotton silk", "cotton_silk"),
    ("silk cotton", "cotton_silk"),
    ("linen", "linen"),
    ("tussar", "silk"),
    ("silk", "silk"),
    ("tissue", "tissue"),
    ("mulmul", "cotton"),
    ("khadi", "cotton"),
    ("cotton", "cotton"),
]
DEFAULT_MATERIAL = "unknown"

# Decoration level (1 = plain, 4 = intricate) from the decoration fields.
# The highest level matched in any decoration field wins.
DECORATION_KEYWORDS = {
    4: ["zari", "brocade", "jamdani", "hand painted", "hand-painted"],
    3: ["weaving", "woven", "embroider", "motif", "buti"],
    2: ["printed", "print", "painted", "body designed"],
    1: ["plain"],
}

# Phrases that set set_includes_blouse. Matched case-insensitively.
# "without" is listed first so it is never read as "with".
BLOUSE_PIECE_PHRASES = {
    "without blouse piece": 0,
    "separate blouse piece": 0,
    "with blouse piece": 1,
}

# Length unit -> centimetres. Stored as length_cm.
LENGTH_UNIT_TO_CM = {
    "cm": 1.0,
    "m": 100.0,
    "meter": 100.0,
    "metre": 100.0,
    "inch": 2.54,
    "in": 2.54,
    '"': 2.54,
}

# States. Matched as whole words in the listing title.
STATE_NAMES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa",
    "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala",
    "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland",
    "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
    "Uttar Pradesh", "Uttarakhand", "West Bengal",
    # Union territories
    "Andaman and Nicobar Islands", "Chandigarh", "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi", "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry",
]

# Other names for a state or UT -> the name in STATE_NAMES.
STATE_ALIASES = {
    "orissa": "Odisha",
    "uttaranchal": "Uttarakhand",
    "pondicherry": "Puducherry",
    "kashmir": "Jammu and Kashmir",
}

# Phrases that contain a state name without indicating origin. Empty for now.
STATE_TERM_EXCLUSIONS: list[str] = []

# Where state came from, stored in state_source.
# State rule: title keyword first, then GI registry (craft style -> state), then "none".
# seller_city is never used to fill state. It stays in its own column.
STATE_SOURCES = ["title", "gi_registry", "none"]


# ---------- 6. Price rules ----------
MIN_VALID_PRICE = 50
MAX_VALID_PRICE = 150000

# Price unit shown on the listing -> product type. Unknown units are not guessed.
PRICE_UNIT_PRODUCT_TYPE = {
    "piece": "finished",
    "pieces": "finished",
    "set": "finished",
    "pair": "finished",
    "dozen": "finished",
    "meter": "raw",
    "metre": "raw",
    "kg": "raw",
    "gram": "raw",
}

VALID_PRODUCT_TYPES = ["finished", "raw"]
VALID_CHANNELS = ["wholesale", "retail", "export"]
VALID_SELLER_TYPES = ["manufacturer", "wholesaler", "retailer", "exporter"]
VALID_PRODUCTION_METHODS = ["handloom", "handmade", "powerloom", "machine_made", "unknown"]
VALID_CRAFT_CATEGORIES = [
    "saree", "pottery", "brass", "woodwork", "painting",
    "textile", "jewelry", "metalware", "bamboo_craft", "other",
]


# ---------- 7. Training and app settings ----------
RANDOM_STATE = 42
TEST_SIZE = 0.2
CV_FOLDS = 5
MIN_ROWS_REQUIRED_TO_TRAIN = 30
MODEL_CANDIDATES = ["ridge", "random_forest", "gradient_boosting"]

# Labour floor check, used only by the demo app. Never trained on.
# PLACEHOLDER: replace with the rate you want to use.
LABOUR_RATE_INR_PER_HOUR = 300

DEFAULT_DAYS_TO_FESTIVAL = 30