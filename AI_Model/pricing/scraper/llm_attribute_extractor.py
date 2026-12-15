"""
LLM-assisted attribute extractor for finished-product listings.

For every enabled category it reads the raw scraped file and, per listing:
1. Maps page specification labels to schema fields (config.SPEC_LABEL_MAP).
2. Applies normalization rules (material, craft style, decoration, length, state).
3. Calls the LLM only for fields the page and title do not provide (optional).
4. Tags the source of every value: page, title, derived, llm, default, missing.

Rules:
- The LLM never overrides a value the page provides.
- Prices come only from the page. Labour hours are an app input and are never scraped.
- Only listings whose price unit maps to product_type "finished" are kept.

Switches (environment variables):
- EXTRACT_USE_LLM=0  run rules only, no Groq calls (default is 1)

Writes:
- data/canonical_dataset.csv     columns in OUTPUT_SCHEMA order
- data/extraction_report.json    counts, skip reasons, per-listing field sources
- data/llm_cache.json            LLM replies keyed by prompt hash
- data/extraction_error.log      full traceback, only if the run crashes

Run from AI_Model:
    python pricing/scraper/llm_attribute_extractor.py
"""

import csv
import faulthandler
import hashlib
import json
import os
import random
import re
import sys
import time
import traceback
from collections import Counter
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

# Print a native-crash traceback (segfault, access violation) instead of exiting silently.
faulthandler.enable()

# Make `pricing.config` importable when this file is run directly.
AI_MODEL_DIR = Path(__file__).resolve().parents[2]
if str(AI_MODEL_DIR) not in sys.path:
    sys.path.insert(0, str(AI_MODEL_DIR))

from pricing import config as cfg  # noqa: E402


# ---------------------------------------------------------------------------
# Settings. Values shared with other steps belong in config.py.
# ---------------------------------------------------------------------------

ENV_PATH = cfg.AI_MODEL_DIR.parent / "Backend" / ".env"
LLM_CACHE_PATH = cfg.DATA_DIR / "llm_cache.json"
ERROR_LOG_PATH = cfg.DATA_DIR / "extraction_error.log"
USE_LLM = os.getenv("EXTRACT_USE_LLM", "1").strip() != "0"
DEFAULT_LLM_MODEL = "openai/gpt-oss-120b"
LLM_TEMPERATURE = 0.1
LLM_MAX_TOKENS = 1024
LLM_ATTEMPTS = 3
LLM_DELAY_RANGE = (0.6, 1.2)
MAX_CONSECUTIVE_LLM_FAILURES = 5
MAX_LLM_FAILURE_RATIO = 0.2

# Fields the LLM may fill when the page and title do not give them.
LLM_ELIGIBLE_FIELDS = ["craft_style", "decoration_complexity", "occasion", "production_method"]

# Used only when rules and the LLM both give nothing. Always tagged "default".
DEFAULT_DECORATION_LEVEL = 2
DEFAULT_OCCASION = "Unknown"
DEFAULT_PRODUCTION_METHOD = "unknown"
DEFAULT_STATE = "Unknown"

DEFAULTS = {
    "craft_style": cfg.DEFAULT_CRAFT_STYLE,
    "decoration_complexity": DEFAULT_DECORATION_LEVEL,
    "occasion": DEFAULT_OCCASION,
    "production_method": DEFAULT_PRODUCTION_METHOD,
}

# Ordered: first match wins.
PRODUCTION_METHOD_KEYWORDS = [
    ("powerloom", ["powerloom", "power loom"]),
    ("handloom", ["handloom"]),
    ("handmade", ["handmade", "hand made"]),
    ("machine_made", ["machine made", "machine-made"]),
]

LENGTH_PATTERN = re.compile(
    r'(\d+(?:\.\d+)?)\s*(centimet(?:er|re)s?|cm|metres?|meters?|m|inch(?:es)?|in|")(?![a-z])',
    re.IGNORECASE,
)
LENGTH_UNIT_ALIASES = {
    "centimeter": "cm", "centimeters": "cm", "centimetre": "cm", "centimetres": "cm",
    "meter": "m", "meters": "m", "metre": "m", "metres": "m",
    "inches": "inch",
}


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------

class AbortRun(Exception):
    """Raised when the LLM keeps failing, so no partial dataset is written."""


def pairs(obj):
    """Return (key, value) pairs from a dict or a list of pairs, in order."""
    if isinstance(obj, dict):
        return list(obj.items())
    return [tuple(item) for item in obj]


def clean_text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def norm_text(value):
    """Lowercase, collapse spaces, and correct known typos from config."""
    text = clean_text(value).lower()
    for wrong, right in pairs(cfg.TYPO_CORRECTIONS):
        text = text.replace(str(wrong).lower(), str(right).lower())
    return text


def contains_word(text, phrase):
    """Whole-word match, so 'rajasthan' does not match 'rajasthani'."""
    return re.search(rf"(?<![a-z]){re.escape(phrase)}(?![a-z])", text) is not None


def first_match(candidates, default=None, default_source=None):
    """Return the first (value, source) pair that has a real value."""
    for value, source in candidates:
        if value not in (None, ""):
            return value, source
    return default, default_source


def load_json(path, default):
    path = Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def read_api_key():
    for name in ("GROQ_API_KEY", "GROQ_API_KEYS"):
        for part in os.getenv(name, "").split(","):
            if part.strip():
                return part.strip()
    return ""


def month_from(timestamp):
    try:
        return datetime.strptime(str(timestamp), "%Y-%m-%d %H:%M:%S").month
    except ValueError:
        return None


def product_type_for_unit(unit):
    """Route by price unit. Accepts {unit: type} or {type: [units]} in config."""
    unit = clean_text(unit).lower()
    for key, value in pairs(cfg.PRICE_UNIT_PRODUCT_TYPE):
        if isinstance(value, (list, tuple, set)):
            if unit in {str(u).lower() for u in value}:
                return str(key)
        elif str(key).lower() == unit:
            return str(value)
    return None


# ---------------------------------------------------------------------------
# Page label mapping
# ---------------------------------------------------------------------------

def build_label_lookup():
    """Map a lowercased page label to its raw field name, from SPEC_LABEL_MAP."""
    lookup = {}
    for raw_field, labels in pairs(cfg.SPEC_LABEL_MAP):
        for label in labels:
            lookup[str(label).strip().lower()] = raw_field
    return lookup


def collect_raw_fields(specs, label_lookup):
    ignored = {str(label).strip().lower() for label in cfg.SPEC_LABELS_IGNORED}
    collected = {}
    for label, value in specs.items():
        key = str(label).strip().lower()
        field = label_lookup.get(key)
        if key in ignored or field is None:
            continue
        text = clean_text(value)
        if text:
            collected.setdefault(field, []).append(text)
    return {field: " | ".join(parts) for field, parts in collected.items()}


# ---------------------------------------------------------------------------
# Normalization rules
# ---------------------------------------------------------------------------

def normalize_material(text):
    text = norm_text(text)
    for pattern, canonical in pairs(cfg.MATERIAL_RULES):
        if str(pattern).lower() in text:
            return canonical
    return None


def find_craft_style(text):
    text = norm_text(text)
    for key, canonical in pairs(cfg.CRAFT_STYLE_CANONICAL):
        if contains_word(text, str(key).lower()):
            return canonical
    return None


def decoration_level(text):
    """Highest decoration level whose keyword appears. Substring match, because
    titles are often run together (for example 'PrintedHandmade')."""
    text = norm_text(text)
    levels = []
    for level, words in pairs(cfg.DECORATION_KEYWORDS):
        if any(str(word).lower() in text for word in words):
            levels.append(int(level))
    return max(levels) if levels else None


def find_production_method(text):
    text = norm_text(text)
    for method, phrases in PRODUCTION_METHOD_KEYWORDS:
        if any(phrase in text for phrase in phrases):
            return method
    return None


def length_factors():
    """Expand LENGTH_UNIT_TO_CM keys such as 'meter/metre' into single entries."""
    table = {}
    for keys, factor in pairs(cfg.LENGTH_UNIT_TO_CM):
        for key in str(keys).lower().split("/"):
            table[key.strip()] = float(factor)
    return table


LENGTH_FACTORS = length_factors()


def length_to_cm(text):
    match = LENGTH_PATTERN.search(clean_text(text))
    if not match:
        return None
    unit = match.group(2).lower()
    unit = LENGTH_UNIT_ALIASES.get(unit, unit)
    factor = LENGTH_FACTORS.get(unit)
    if factor is None:
        return None
    return round(float(match.group(1)) * factor, 1)


def blouse_flag(text):
    text = norm_text(text)
    for phrase, value in pairs(cfg.BLOUSE_PIECE_PHRASES):
        if str(phrase).lower() in text:
            return int(value)
    return None


def normalize_occasion(text):
    text = re.sub(r"\bwear\b", "", clean_text(text), flags=re.IGNORECASE)
    return clean_text(text).title() or None


# ---------------------------------------------------------------------------
# State and GI lookup
# ---------------------------------------------------------------------------

def build_state_lookup():
    lookup = {str(name).lower(): name for name in cfg.STATE_NAMES}
    for alias, canonical in pairs(cfg.STATE_ALIASES):
        lookup[str(alias).lower()] = canonical
    # Longest phrases first, so "jammu and kashmir" wins over "kashmir".
    return sorted(lookup.items(), key=lambda kv: len(kv[0]), reverse=True)


def state_from_title(title, state_lookup):
    text = norm_text(title)
    for term in cfg.STATE_TERM_EXCLUSIONS:
        text = text.replace(str(term).lower(), " ")
    for phrase, state in state_lookup:
        if contains_word(text, phrase):
            return state
    return None


def load_gi_entries():
    entries = json.loads(Path(cfg.GI_REGISTRY_PATH).read_text(encoding="utf-8"))
    return [entry for entry in entries if entry.get("normalized_name")]


def match_gi(craft_style, gi_entries):
    if not craft_style or craft_style == cfg.DEFAULT_CRAFT_STYLE:
        return None
    key = craft_style.lower()
    for entry in gi_entries:
        if contains_word(str(entry["normalized_name"]).lower(), key):
            return entry
    return None


# ---------------------------------------------------------------------------
# LLM fallback
# ---------------------------------------------------------------------------

STYLE_CHOICES = sorted({value for _, value in pairs(cfg.CRAFT_STYLE_CANONICAL)})
STYLE_BY_LOWER = {style.lower(): style for style in STYLE_CHOICES}


def build_prompt(title, specs, needed):
    facts = json.dumps({"title": title, "specifications": specs}, ensure_ascii=False)
    lines = [
        "You classify Indian handicraft saree listings.",
        "Facts from the listing page:",
        facts,
        "",
        f"Fill only these fields: {', '.join(needed)}.",
        f"- craft_style: one of {', '.join(STYLE_CHOICES)}, or null.",
        "- decoration_complexity: integer 1 (plain) to 4 (heavy zari, brocade or jamdani), or null.",
        "- occasion: one word such as Festive, Wedding, Casual, Formal or Daily, or null.",
        f"- production_method: one of {', '.join(cfg.VALID_PRODUCTION_METHODS)}, or null.",
        "Give your best guess from the facts. Use null only when there is no basis at all.",
        f"Reply with only a JSON object with exactly these keys: {', '.join(needed)}.",
    ]
    return "\n".join(lines)


def parse_json_object(reply):
    match = re.search(r"\{.*\}", reply, flags=re.DOTALL)
    if not match:
        raise ValueError("reply contained no JSON object")
    data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise ValueError("reply JSON is not an object")
    return data


def validate_llm_fields(result, needed):
    values = {}
    if "craft_style" in needed:
        style = STYLE_BY_LOWER.get(str(result.get("craft_style") or "").strip().lower())
        if style:
            values["craft_style"] = style
    if "decoration_complexity" in needed:
        try:
            level = int(result.get("decoration_complexity"))
        except (TypeError, ValueError):
            level = None
        if level in (1, 2, 3, 4):
            values["decoration_complexity"] = level
    if "occasion" in needed:
        occasion = normalize_occasion(result.get("occasion") or "")
        if occasion:
            values["occasion"] = occasion
    if "production_method" in needed:
        method = str(result.get("production_method") or "").strip().lower()
        if method in cfg.VALID_PRODUCTION_METHODS:
            values["production_method"] = method
    return values


# ---------------------------------------------------------------------------
# Per-listing extraction
# ---------------------------------------------------------------------------

class Extractor:
    def __init__(self, client, model):
        self.client = client
        self.model = model
        self.label_lookup = build_label_lookup()
        self.state_lookup = build_state_lookup()
        self.gi_entries = load_gi_entries()
        self.cache = load_json(LLM_CACHE_PATH, {})
        self.stats = Counter()
        self.consecutive_failures = 0

    def extract(self, item, category_key):
        """Return (record, field_sources, None) or (None, None, skip_reason)."""
        product_type = product_type_for_unit(item.get("price_unit"))
        price = item.get("numeric_price_inr")
        if price is None or not (cfg.MIN_VALID_PRICE <= price <= cfg.MAX_VALID_PRICE):
            return None, None, "invalid_price"
        if product_type != "finished":
            unit = clean_text(item.get("price_unit")) or "no_unit"
            return None, None, f"not_finished:{unit}"

        title = clean_text(item.get("title"))
        specs = item.get("specs") or {}
        raw = collect_raw_fields(specs, self.label_lookup)
        spec_text = " | ".join(clean_text(v) for v in specs.values())

        values, sources = {}, {}

        values["material"], sources["material"] = first_match(
            [(normalize_material(raw.get("material_raw")), "page"),
             (normalize_material(title), "title")],
            cfg.DEFAULT_MATERIAL, "default",
        )
        values["craft_style"], sources["craft_style"] = first_match([
            (find_craft_style(raw.get("craft_style_raw")), "page"),
            (find_craft_style(title), "title"),
        ])

        page_level = decoration_level(raw.get("decoration_raw"))
        title_level = decoration_level(title)
        level = max((lvl for lvl in (page_level, title_level) if lvl is not None), default=None)
        values["decoration_complexity"] = level
        if level is not None:
            sources["decoration_complexity"] = "page" if page_level is not None else "title"
        else:
            sources["decoration_complexity"] = None

        values["occasion"], sources["occasion"] = first_match(
            [(normalize_occasion(raw.get("occasion_raw")), "page")]
        )
        values["production_method"], sources["production_method"] = first_match([
            (find_production_method(spec_text), "page"),
            (find_production_method(title), "title"),
        ])
        values["length_cm"], sources["length_cm"] = first_match([
            (length_to_cm(raw.get("length_raw")), "page"),
            (length_to_cm(title), "title"),
        ], None, "missing")
        values["set_includes_blouse"], sources["set_includes_blouse"] = first_match([
            (blouse_flag(raw.get("set_content_raw")), "page"),
            (blouse_flag(raw.get("length_raw")), "page"),
            (blouse_flag(title), "title"),
        ], None, "missing")

        # LLM only for eligible fields the page and title did not provide.
        needed = [field for field in LLM_ELIGIBLE_FIELDS if values[field] is None]
        if needed:
            for field, value in self.ask_llm(title, specs, needed).items():
                values[field] = value
                sources[field] = "llm"
        for field in LLM_ELIGIBLE_FIELDS:
            if values[field] is None:
                values[field] = DEFAULTS[field]
                sources[field] = "default"

        gi_entry = match_gi(values["craft_style"], self.gi_entries)
        values["gi_tagged"] = 1 if gi_entry else 0
        sources["gi_tagged"] = "derived"

        state = state_from_title(title, self.state_lookup)
        state_source = "title" if state else None
        if not state and gi_entry and gi_entry.get("states"):
            state, state_source = gi_entry["states"][0], "gi_registry"
        if not state:
            state, state_source = DEFAULT_STATE, "none"
        values["state"] = state
        sources["state"] = state_source

        channel_info = cfg.SOURCES[item["source"]]
        record = {
            "listing_id": item.get("listing_id"),
            "category_key": category_key,
            "product_type": product_type,
            "source": item.get("source"),
            "seller_name": clean_text(item.get("seller_name")),
            "seller_city": clean_text(item.get("location_text")),
            "state_source": state_source,
            "source_url": item.get("product_url"),
            "scraped_at": item.get("scraped_at"),
            "mrp_inr": None,
            "craft_category": cfg.CATEGORIES[category_key]["craft_category"],
            "craft_style": values["craft_style"],
            "material": values["material"],
            "production_method": values["production_method"],
            "occasion": values["occasion"],
            "state": values["state"],
            "channel": channel_info["channel"],
            "seller_type": channel_info["seller_type"],
            "gi_tagged": values["gi_tagged"],
            "set_includes_blouse": values["set_includes_blouse"],
            "decoration_complexity": values["decoration_complexity"],
            "length_cm": values["length_cm"],
            "days_to_next_festival": None,
            "month": month_from(item.get("scraped_at")),
            "labour_hours": None,
            "selling_price_inr": price,
        }

        sources.update({
            "product_type": "derived",
            "channel": "derived",
            "seller_type": "derived",
            "month": "derived",
            "days_to_next_festival": "deferred",
            "labour_hours": "app_input",
            "mrp_inr": "missing",
            "selling_price_inr": "page",
        })
        return record, sources, None

    def ask_llm(self, title, specs, needed):
        """Return validated LLM values for the needed fields, or {} when off or failed."""
        if not USE_LLM:
            self.stats["llm_disabled"] += 1
            return {}

        prompt = build_prompt(title, specs, needed)
        key = hashlib.sha1(f"{self.model}\n{prompt}".encode("utf-8")).hexdigest()
        if key in self.cache:
            self.stats["llm_cache_hits"] += 1
            return validate_llm_fields(self.cache[key], needed)

        self.stats["llm_requests"] += 1
        last_error = None
        for attempt in range(1, LLM_ATTEMPTS + 1):
            try:
                completion = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=LLM_TEMPERATURE,
                    max_tokens=LLM_MAX_TOKENS,
                )
                result = parse_json_object(completion.choices[0].message.content or "")
            except Exception as exc:  # network, rate limit, or unparsable reply
                last_error = exc
                time.sleep(2 * attempt)
                continue

            self.cache[key] = result
            self.consecutive_failures = 0
            time.sleep(random.uniform(*LLM_DELAY_RANGE))
            return validate_llm_fields(result, needed)

        self.stats["llm_failed"] += 1
        self.consecutive_failures += 1
        print(f"[llm-fail] fields={needed} {type(last_error).__name__}: {str(last_error)[:160]}", flush=True)
        if self.consecutive_failures >= MAX_CONSECUTIVE_LLM_FAILURES:
            raise AbortRun(f"{self.consecutive_failures} LLM calls failed in a row")
        return {}


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------

def write_canonical(records):
    columns = cfg.canonical_schema_columns()
    cfg.CANONICAL_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(cfg.CANONICAL_DATA_PATH, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)


def write_report(total, records, skipped, field_rows, stats, model):
    counts = {}
    for row in field_rows:
        for field, source in row["field_sources"].items():
            counts.setdefault(field, Counter())[source or "none"] += 1

    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "llm_enabled": USE_LLM,
        "llm_model": model,
        "input_listings": total,
        "kept_listings": len(records),
        "skipped": dict(skipped),
        "llm": {
            "requests": stats["llm_requests"],
            "cache_hits": stats["llm_cache_hits"],
            "failed": stats["llm_failed"],
            "disabled_calls": stats["llm_disabled"],
        },
        "field_source_counts": {field: dict(c) for field, c in counts.items()},
        "listings": field_rows,
    }
    save_json(cfg.EXTRACTION_REPORT_PATH, report)
    return counts


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def build_client():
    """Return a Groq client, or None when the LLM is switched off."""
    if not USE_LLM:
        print("[mode] rules only (EXTRACT_USE_LLM=0). No Groq calls will be made.", flush=True)
        return None
    load_dotenv(ENV_PATH)
    api_key = read_api_key()
    if not api_key:
        raise SystemExit(
            f"[error] no Groq key found. Checked GROQ_API_KEY and GROQ_API_KEYS in {ENV_PATH}. "
            "Set EXTRACT_USE_LLM=0 to run without the LLM."
        )
    return Groq(api_key=api_key)


def main():
    model = os.getenv("GROQ_MODEL", DEFAULT_LLM_MODEL)
    extractor = Extractor(build_client(), model)

    records, field_rows, skipped = [], [], Counter()
    total = 0
    try:
        for category_key in cfg.enabled_categories():
            raw_path = Path(cfg.raw_file_for(category_key))
            if not raw_path.exists():
                raise SystemExit(f"[error] {raw_path} not found. Run the scraper first.")
            items = json.loads(raw_path.read_text(encoding="utf-8"))
            print(f"[start] {category_key}: {len(items)} raw listings from {raw_path.name}", flush=True)
            for index, item in enumerate(items, start=1):
                total += 1
                record, sources, reason = extractor.extract(item, category_key)
                status = reason or "kept"
                print(f"[item] {index}/{len(items)} id={item.get('listing_id')} {status}", flush=True)
                if record is None:
                    skipped[reason] += 1
                    continue
                records.append(record)
                field_rows.append({"listing_id": record["listing_id"], "field_sources": sources})
    except AbortRun as exc:
        raise SystemExit(f"[abort] {exc}. Nothing written.")

    requests = extractor.stats["llm_requests"]
    failure_ratio = extractor.stats["llm_failed"] / requests if requests else 0.0
    if failure_ratio > MAX_LLM_FAILURE_RATIO:
        raise SystemExit(
            f"[abort] LLM failure ratio {failure_ratio:.0%} is above the limit. Nothing written."
        )

    save_json(LLM_CACHE_PATH, extractor.cache)
    write_canonical(records)
    counts = write_report(total, records, skipped, field_rows, extractor.stats, model)

    print(f"[summary] input={total} kept={len(records)} skipped={dict(skipped)}", flush=True)
    print(
        f"[llm] enabled={USE_LLM} requests={extractor.stats['llm_requests']} "
        f"cache_hits={extractor.stats['llm_cache_hits']} "
        f"failed={extractor.stats['llm_failed']} model={model}",
        flush=True,
    )
    for field in sorted(counts):
        print(f"[sources] {field}: {dict(counts[field])}", flush=True)
    print(f"[done] canonical -> {cfg.CANONICAL_DATA_PATH}", flush=True)
    print(f"[done] report    -> {cfg.EXTRACTION_REPORT_PATH}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException:
        error_text = traceback.format_exc()
        print(error_text, flush=True)
        ERROR_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        ERROR_LOG_PATH.write_text(error_text, encoding="utf-8")
        print(f"[error] traceback saved to {ERROR_LOG_PATH}", flush=True)
        raise SystemExit(1)