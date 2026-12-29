from datetime import date, datetime
import re

try:
	import frappe
except ImportError:  # pragma: no cover - pure-Python unit tests outside bench venv
	frappe = None

NAMING_DOC_KEYS: tuple[str, ...] = (
	"order",
	"draft_order",
	"return_order",
	"stock_entry",
	"production",
	"opname",
	"purchase_order",
	"purchase_receipt",
	"purchase_payment",
	"expense",
)

NAMING_DOC_LABELS: dict[str, str] = {
	"order": "Pesanan / Faktur",
	"draft_order": "Draft Pesanan",
	"return_order": "Retur Pesanan",
	"stock_entry": "Transaksi Stok",
	"production": "Produksi",
	"opname": "Stock Opname",
	"purchase_order": "Purchase Order",
	"purchase_receipt": "Penerimaan Barang",
	"purchase_payment": "Pembayaran Pembelian",
	"expense": "Pengeluaran",
}

VALID_OUTLET_FORMATS: tuple[str, ...] = ("Full", "Short3")
VALID_DATE_FORMATS: tuple[str, ...] = ("YYYYMMDD", "YYMMDD", "YYYYMM", "YYMM", "None")
VALID_SEPARATORS: tuple[str, ...] = ("", "-", "/", ".")
SUPPORTED_PATTERN_TOKENS: frozenset[str] = frozenset(
	{"OUTLET", "OUT3", "ABBR", "YYYY", "YY", "MM", "DD", "WW"}
)
MIN_NAMING_DIGITS = 2
MAX_NAMING_DIGITS = 6
DEFAULT_OMITTED_HASH_DIGITS = 5
MAX_PATTERN_LENGTH = 80

_PREFIX_RE = re.compile(r"^[A-Z0-9-]{0,12}$")
_PATTERN_CHARS_RE = re.compile(r"^[A-Z0-9\-/\.#]+$")
_HASH_SEGMENT_RE = re.compile(r"^#+$")
_TOKEN_CANDIDATE_RE = re.compile(r"^[A-Z][A-Z0-9]*$")
_DATE_STRFTIME = {
	"YYYYMMDD": "%Y%m%d",
	"YYMMDD": "%y%m%d",
	"YYYYMM": "%Y%m",
	"YYMM": "%y%m",
	"None": "",
}
_DATE_FORMAT_TO_PATTERN = {
	"YYYYMMDD": ".YYYY..MM..DD.",
	"YYMMDD": ".YY..MM..DD.",
	"YYYYMM": ".YYYY..MM.",
	"YYMM": ".YY..MM.",
	"None": "",
}

DEFAULT_NAMING_RULES: dict[str, dict] = {
	"order": {
		"doc_key": "order",
		"series_pattern": ".OUTLET.-.YYYY..MM..DD.-.####",
		"prefix": "",
		"include_outlet": 1,
		"outlet_format": "Full",
		"date_format": "YYYYMMDD",
		"separator": "-",
		"digits": 4,
	},
	"draft_order": {
		"doc_key": "draft_order",
		"series_pattern": ".OUTLET.-DRF-.YYYY..MM..DD.-.####",
		"prefix": "DRF",
		"include_outlet": 1,
		"outlet_format": "Full",
		"date_format": "YYYYMMDD",
		"separator": "-",
		"digits": 4,
	},
	"return_order": {
		"doc_key": "return_order",
		"series_pattern": ".OUTLET.-RET-.YYYY..MM..DD.-.####",
		"prefix": "RET",
		"include_outlet": 1,
		"outlet_format": "Full",
		"date_format": "YYYYMMDD",
		"separator": "-",
		"digits": 4,
	},
	"stock_entry": {
		"doc_key": "stock_entry",
		"series_pattern": ".OUTLET.-SE-.YYYY..MM..DD.-.####",
		"prefix": "SE",
		"include_outlet": 1,
		"outlet_format": "Full",
		"date_format": "YYYYMMDD",
		"separator": "-",
		"digits": 4,
	},
	"production": {
		"doc_key": "production",
		"series_pattern": ".OUTLET.-PRD-.YYYY..MM..DD.-.####",
		"prefix": "PRD",
		"include_outlet": 1,
		"outlet_format": "Full",
		"date_format": "YYYYMMDD",
		"separator": "-",
		"digits": 4,
	},
	"opname": {
		"doc_key": "opname",
		"series_pattern": ".OUTLET.-OPN-.YYYY..MM..DD.-.####",
		"prefix": "OPN",
		"include_outlet": 1,
		"outlet_format": "Full",
		"date_format": "YYYYMMDD",
		"separator": "-",
		"digits": 4,
	},
	"purchase_order": {
		"doc_key": "purchase_order",
		"series_pattern": "PO-.OUT3.-.YY..MM..DD.-.##",
		"prefix": "PO",
		"include_outlet": 1,
		"outlet_format": "Short3",
		"date_format": "YYMMDD",
		"separator": "-",
		"digits": 2,
	},
	"purchase_receipt": {
		"doc_key": "purchase_receipt",
		"series_pattern": ".OUTLET.-PR-.YYYY..MM..DD.-.####",
		"prefix": "PR",
		"include_outlet": 1,
		"outlet_format": "Full",
		"date_format": "YYYYMMDD",
		"separator": "-",
		"digits": 4,
	},
	"purchase_payment": {
		"doc_key": "purchase_payment",
		"series_pattern": ".OUTLET.-PAY-.YYYY..MM..DD.-.####",
		"prefix": "PAY",
		"include_outlet": 1,
		"outlet_format": "Full",
		"date_format": "YYYYMMDD",
		"separator": "-",
		"digits": 4,
	},
	"expense": {
		"doc_key": "expense",
		"series_pattern": ".OUTLET.-EXP-.YYYY..MM..DD.-.####",
		"prefix": "EXP",
		"include_outlet": 1,
		"outlet_format": "Full",
		"date_format": "YYYYMMDD",
		"separator": "-",
		"digits": 4,
	},
}

_DOCTYPE_PREFIX_TO_KEY: dict[tuple[str, str], str] = {
	("POS 2 Order", "DRF"): "draft_order",
	("POS 2 Order", "RET"): "return_order",
	("POS 2 Stock Entry", "SE"): "stock_entry",
	("POS 2 Stock Entry", "PRD"): "production",
	("POS 2 Stock Entry", "OPN"): "opname",
	("POS 2 Purchase Receipt", "PR"): "purchase_receipt",
	("POS 2 Purchase Payment", "PAY"): "purchase_payment",
	("POS 2 Expense", "EXP"): "expense",
}

_PO_TAG_GENERIC_WORDS = frozenset(
	{"CUST", "OUT", "OUTLET", "FRC", "POS", "ROPI", "ROTI", "STORE", "CABANG", "TOKO", "PT", "CV", "KOTA"}
)
_PO_TAG_VOWELS = frozenset("AEIOU")


def resolve_doc_key(doctype: str, prefix: str) -> str | None:
	"""Map legacy (doctype, prefix) numbering calls to canonical naming rule doc_key."""
	if not isinstance(doctype, str) or not isinstance(prefix, str):
		return None
	return _DOCTYPE_PREFIX_TO_KEY.get((doctype.strip(), prefix.strip().upper()))


def derive_outlet_short_tag(outlet_code: str, outlet_name: str | None = None) -> str:
	"""Derive a clean 3-letter uppercase outlet tag (e.g. Aceh (FRC) -> ACH, OUT-DLG -> DLG)."""
	code_parts = [p for p in re.split(r"[^A-Za-z0-9]+", (outlet_code or "").upper()) if p]
	for part in code_parts:
		if len(part) == 3 and part.isalpha() and part not in _PO_TAG_GENERIC_WORDS:
			return part

	words = [
		w
		for w in re.findall(r"[A-Za-z]+", (outlet_name or "").upper())
		if w not in _PO_TAG_GENERIC_WORDS
	]
	if len(words) >= 3:
		return "".join(w[0] for w in words[:3])
	if len(words) == 2:
		w1, w2 = words
		if len(w2) == 1:
			c1 = next((ch for ch in w1[1:] if ch not in _PO_TAG_VOWELS), w1[1:2] or "X")
			return f"{w1[0]}{c1}{w2[0]}"[:3]
		c2 = next((ch for ch in w2[1:] if ch not in _PO_TAG_VOWELS), w2[1:2] or "X")
		return f"{w1[0]}{w2[0]}{c2}"[:3]
	if len(words) == 1:
		word = words[0]
		consonants = [ch for ch in word[1:] if ch not in _PO_TAG_VOWELS]
		vowels = [ch for ch in word[1:] if ch in _PO_TAG_VOWELS]
		tag = "".join([word[0], *consonants, *vowels])[:3]
		return tag.ljust(3, "X")

	fallback = re.sub(r"[^A-Za-z0-9]", "", (outlet_code or "").upper())[:3]
	return (fallback or "OUT").ljust(3, "X")


def structured_rule_to_pattern(rule: dict) -> str:
	"""Convert legacy structured naming fields into a Frappe-style dot-token series pattern."""
	sep = rule.get("separator")
	if sep == ".":
		# Legacy literal dot separator cannot be expressed via Frappe dot-delimited tokens.
		return ""

	clean_sep = "-" if sep is None else str(sep)
	outlet_token = ""
	if int(rule.get("include_outlet") or 0):
		outlet_token = ".OUT3." if rule.get("outlet_format") == "Short3" else ".OUTLET."

	date_token = _DATE_FORMAT_TO_PATTERN.get(str(rule.get("date_format") or "None"), "")
	prefix_part = str(rule.get("prefix") or "").strip().upper()
	doc_key = str(rule.get("doc_key") or "").strip()
	ordered = (
		(prefix_part, outlet_token, date_token)
		if doc_key == "purchase_order"
		else (outlet_token, prefix_part, date_token)
	)
	parts = [part for part in ordered if part]
	digits = int(rule.get("digits") or 4)
	hash_token = "." + ("#" * digits)
	if not parts:
		return hash_token
	return f"{clean_sep.join(parts)}{clean_sep}{hash_token}"


def validate_series_pattern(pattern: str, doc_key: str = "order") -> tuple[str, int]:
	"""Validate a Frappe/ERPNext-style naming series pattern and return (normalized, digits)."""
	if not isinstance(pattern, str):
		_throw_validation(f"Format series '{doc_key}' harus berupa teks.")
	cleaned = pattern.strip().upper()
	if not cleaned:
		_throw_validation(f"Format series '{doc_key}' wajib diisi.")
	if len(cleaned) > MAX_PATTERN_LENGTH:
		_throw_validation(
			f"Format series '{doc_key}' maksimal {MAX_PATTERN_LENGTH} karakter."
		)
	if not _PATTERN_CHARS_RE.fullmatch(cleaned):
		_throw_validation(
			f"Format series '{doc_key}' hanya boleh berisi huruf A-Z, angka 0-9, '-', '/', '.', dan '#'."
		)

	raw_parts = cleaned.split(".")
	non_empty = [(idx, part) for idx, part in enumerate(raw_parts) if part]
	if not non_empty:
		_throw_validation(f"Format series '{doc_key}' tidak valid.")

	last_non_empty_idx = non_empty[-1][0]
	digits = DEFAULT_OMITTED_HASH_DIGITS
	for idx, part in non_empty:
		if "#" in part:
			if not _HASH_SEGMENT_RE.fullmatch(part):
				_throw_validation(
					f"Gunakan titik sebelum tanda # pada format series '{doc_key}' (contoh: INV-.####)."
				)
			if idx != last_non_empty_idx:
				_throw_validation(
					f"Tanda # pada format series '{doc_key}' harus berada di bagian paling akhir."
				)
			if len(part) < MIN_NAMING_DIGITS or len(part) > MAX_NAMING_DIGITS:
				_throw_validation(
					f"Jumlah digit (#) pada format series '{doc_key}' harus antara {MIN_NAMING_DIGITS} sampai {MAX_NAMING_DIGITS}."
				)
			digits = len(part)
			continue

		flanked_by_dots = idx > 0 and idx < len(raw_parts) - 1
		if (
			flanked_by_dots
			and _TOKEN_CANDIDATE_RE.fullmatch(part)
			and part not in SUPPORTED_PATTERN_TOKENS
		):
			_throw_validation(
				f"Variabel '.{part}.' pada format series '{doc_key}' tidak dikenali. "
				"Gunakan .OUTLET., .OUT3., .ABBR., .YYYY., .YY., .MM., .DD., atau .WW."
			)

	return cleaned, digits


def normalize_naming_rule(doc_key: str, raw: dict | None = None) -> dict:
	"""Validate and normalize one naming series rule with backward-compatible defaults."""
	clean_key = str(doc_key or "").strip()
	if clean_key not in DEFAULT_NAMING_RULES:
		_throw_validation(f"Jenis dokumen penomoran tidak valid: '{clean_key}'.")

	base = DEFAULT_NAMING_RULES[clean_key]
	if raw is None:
		return dict(base)
	data = _row_to_dict(raw)

	raw_pattern = data.get("series_pattern")
	if raw_pattern is not None and not isinstance(raw_pattern, str):
		_throw_validation(f"Format series '{clean_key}' harus berupa teks.")
	has_explicit_pattern = isinstance(raw_pattern, str) and bool(raw_pattern.strip())

	if has_explicit_pattern:
		clean_pattern, pattern_digits = validate_series_pattern(raw_pattern, clean_key)
		return {
			"doc_key": clean_key,
			"series_pattern": clean_pattern,
			"prefix": _safe_str_or_default(data.get("prefix"), base["prefix"]),
			"include_outlet": _safe_flag_or_default(data.get("include_outlet"), base["include_outlet"]),
			"outlet_format": _safe_choice_or_default(
				data.get("outlet_format"), VALID_OUTLET_FORMATS, base["outlet_format"]
			),
			"date_format": _safe_choice_or_default(
				data.get("date_format"), VALID_DATE_FORMATS, base["date_format"]
			),
			"separator": _safe_choice_or_default(
				data.get("separator"), VALID_SEPARATORS, base["separator"]
			),
			"digits": pattern_digits,
		}

	if "prefix" in data and data["prefix"] is not None:
		if not isinstance(data["prefix"], str):
			_throw_validation(f"Prefix penomoran '{clean_key}' harus berupa teks.")
		prefix = data["prefix"].strip().upper()
	else:
		prefix = base["prefix"]
	if not _PREFIX_RE.fullmatch(prefix):
		_throw_validation(
			f"Prefix penomoran '{clean_key}' hanya boleh berisi huruf A-Z, angka 0-9, dan tanda hubung (maks. 12 karakter)."
		)

	raw_include = data.get("include_outlet")
	include_outlet = (
		base["include_outlet"]
		if raw_include is None
		else _parse_binary_flag(raw_include, f"Sertakan outlet ({clean_key})")
	)

	raw_outlet_fmt = data.get("outlet_format")
	outlet_format = (
		base["outlet_format"]
		if raw_outlet_fmt in (None, "")
		else str(raw_outlet_fmt).strip()
	)
	if outlet_format not in VALID_OUTLET_FORMATS:
		_throw_validation(f"Format outlet tidak valid untuk '{clean_key}': '{outlet_format}'.")

	raw_date_fmt = data.get("date_format")
	date_format = (
		base["date_format"]
		if raw_date_fmt in (None, "")
		else str(raw_date_fmt).strip()
	)
	if date_format not in VALID_DATE_FORMATS:
		_throw_validation(f"Format tanggal tidak valid untuk '{clean_key}': '{date_format}'.")

	raw_sep = data.get("separator")
	if raw_sep is None:
		separator = base["separator"]
	elif not isinstance(raw_sep, str):
		_throw_validation(f"Pemisah tidak valid untuk '{clean_key}'.")
	else:
		separator = raw_sep
	if separator not in VALID_SEPARATORS:
		_throw_validation(
			f"Pemisah penomoran '{clean_key}' hanya boleh '-', '/', '.', atau kosong."
		)

	raw_digits = data.get("digits")
	digits = base["digits"] if raw_digits in (None, "") else _parse_digits(raw_digits, clean_key)

	normalized = {
		"doc_key": clean_key,
		"prefix": prefix,
		"include_outlet": include_outlet,
		"outlet_format": outlet_format,
		"date_format": date_format,
		"separator": separator,
		"digits": digits,
	}
	normalized["series_pattern"] = structured_rule_to_pattern(normalized)
	return normalized


def normalize_naming_series_rows(rows: list | tuple | None) -> list[dict]:
	"""Normalize naming series rows into all 10 canonical rules, rejecting duplicates or unknown keys."""
	if not rows:
		return [dict(DEFAULT_NAMING_RULES[key]) for key in NAMING_DOC_KEYS]

	by_key: dict[str, dict] = {}
	for row in rows:
		data = _row_to_dict(row)
		doc_key = str(data.get("doc_key") or "").strip()
		if doc_key not in DEFAULT_NAMING_RULES:
			_throw_validation(f"Jenis dokumen penomoran tidak valid: '{doc_key}'.")
		if doc_key in by_key:
			_throw_validation(f"Aturan penomoran untuk '{doc_key}' duplikat.")
		by_key[doc_key] = normalize_naming_rule(doc_key, data)

	return [by_key.get(key, dict(DEFAULT_NAMING_RULES[key])) for key in NAMING_DOC_KEYS]


def build_series_prefix(
	rule: dict,
	outlet_code: str,
	posting_date=None,
	*,
	outlet_name: str | None = None,
) -> tuple[str, int]:
	"""Build deterministic series prefix and digit width from pattern or legacy structured rule."""
	doc_key = str(rule.get("doc_key") or "").strip()
	normalized = (
		normalize_naming_rule(doc_key, rule)
		if doc_key in DEFAULT_NAMING_RULES
		else _normalize_anonymous_rule(rule)
	)
	pattern = (normalized.get("series_pattern") or "").strip()
	if pattern:
		return _render_pattern_prefix(
			pattern,
			outlet_code,
			posting_date=posting_date,
			outlet_name=outlet_name,
			doc_key=doc_key or "order",
		)

	return _render_structured_prefix(
		normalized,
		outlet_code,
		posting_date=posting_date,
		outlet_name=outlet_name,
	)


def format_document_number(
	rule: dict,
	outlet_code: str,
	seq: int,
	posting_date=None,
	*,
	outlet_name: str | None = None,
) -> str:
	"""Format a full document number for a sequence integer under the given naming rule."""
	series_prefix, digits = build_series_prefix(
		rule,
		outlet_code,
		posting_date=posting_date,
		outlet_name=outlet_name,
	)
	return f"{series_prefix}{int(seq):0{digits}d}"


def preview_naming_rule(
	rule: dict,
	sample_outlet: str = "OUT01",
	*,
	posting_date=None,
	outlet_name: str | None = None,
) -> str:
	"""Render a live sample number (seq=1) for a naming rule."""
	return format_document_number(
		rule,
		sample_outlet,
		1,
		posting_date=posting_date,
		outlet_name=outlet_name,
	)


def serialize_naming_rule(
	rule: dict,
	sample_outlet: str = "OUT01",
	*,
	posting_date=None,
) -> dict:
	doc_key = str(rule.get("doc_key") or "").strip()
	normalized = normalize_naming_rule(doc_key, rule)
	return {
		**normalized,
		"doc_label": NAMING_DOC_LABELS.get(doc_key, doc_key),
		"default_series_pattern": DEFAULT_NAMING_RULES[doc_key]["series_pattern"],
		"preview": preview_naming_rule(
			normalized,
			sample_outlet=sample_outlet,
			posting_date=posting_date,
		),
	}


def get_all_naming_rules(
	settings_doc=None,
	*,
	sample_outlet: str = "OUT01",
	posting_date=None,
) -> list[dict]:
	"""Return all 10 normalized naming rules (with live preview) from POS 2 Settings or defaults."""
	stored_by_key = _load_stored_rules_map(settings_doc=settings_doc)
	return [
		serialize_naming_rule(
			stored_by_key.get(key, DEFAULT_NAMING_RULES[key]),
			sample_outlet=sample_outlet,
			posting_date=posting_date,
		)
		for key in NAMING_DOC_KEYS
	]


def get_naming_rule(doc_key: str, settings_doc=None) -> dict:
	"""Return one normalized naming rule for doc_key from POS 2 Settings or default."""
	clean_key = str(doc_key or "").strip()
	if clean_key not in DEFAULT_NAMING_RULES:
		_throw_validation(f"Jenis dokumen penomoran tidak valid: '{clean_key}'.")
	stored_by_key = _load_stored_rules_map(settings_doc=settings_doc)
	return dict(stored_by_key.get(clean_key, DEFAULT_NAMING_RULES[clean_key]))


def _render_pattern_prefix(
	pattern: str,
	outlet_code: str,
	*,
	posting_date=None,
	outlet_name: str | None = None,
	doc_key: str = "order",
) -> tuple[str, int]:
	cleaned, digits = validate_series_pattern(pattern, doc_key)
	target_date = _coerce_date(posting_date)
	clean_code = str(outlet_code or "").strip()
	short_tag = derive_outlet_short_tag(clean_code, outlet_name)
	token_values = {
		"OUTLET": clean_code,
		"OUT3": short_tag,
		"ABBR": short_tag,
		"YYYY": target_date.strftime("%Y"),
		"YY": target_date.strftime("%y"),
		"MM": target_date.strftime("%m"),
		"DD": target_date.strftime("%d"),
		"WW": f"{target_date.isocalendar().week:02d}",
	}

	rendered_parts: list[str] = []
	for part in cleaned.split("."):
		if not part or _HASH_SEGMENT_RE.fullmatch(part):
			continue
		rendered_parts.append(token_values.get(part, part))
	return "".join(rendered_parts), digits


def _render_structured_prefix(
	normalized: dict,
	outlet_code: str,
	*,
	posting_date=None,
	outlet_name: str | None = None,
) -> tuple[str, int]:
	outlet_part = ""
	if normalized["include_outlet"]:
		clean_code = str(outlet_code or "").strip()
		if normalized["outlet_format"] == "Short3":
			outlet_part = derive_outlet_short_tag(clean_code, outlet_name)
		else:
			outlet_part = clean_code

	fmt = _DATE_STRFTIME[normalized["date_format"]]
	date_part = _coerce_date(posting_date).strftime(fmt) if fmt else ""
	prefix_part = normalized["prefix"]

	if normalized["doc_key"] == "purchase_order":
		ordered = (prefix_part, outlet_part, date_part)
	else:
		ordered = (outlet_part, prefix_part, date_part)

	parts = [part for part in ordered if part]
	sep = normalized["separator"]
	series_prefix = f"{sep.join(parts)}{sep}" if parts else ""
	return series_prefix, normalized["digits"]


def _load_stored_rules_map(settings_doc=None) -> dict[str, dict]:
	doc = settings_doc if settings_doc is not None else _load_cached_settings_doc()
	if doc is None:
		return {}
	raw_rows = doc.get("naming_series") if hasattr(doc, "get") else getattr(doc, "naming_series", None)
	if not raw_rows:
		return {}
	result: dict[str, dict] = {}
	for row in raw_rows:
		data = _row_to_dict(row)
		doc_key = str(data.get("doc_key") or "").strip()
		if doc_key in DEFAULT_NAMING_RULES and doc_key not in result:
			result[doc_key] = normalize_naming_rule(doc_key, data)
	return result


def _load_cached_settings_doc():
	if frappe is None or not getattr(frappe, "db", None):
		return None
	if not frappe.db.exists("DocType", "POS 2 Settings") or not frappe.db.table_exists(
		"POS 2 Naming Series"
	):
		return None
	return frappe.get_cached_doc("POS 2 Settings")


def _row_to_dict(row) -> dict:
	if isinstance(row, dict):
		return row
	if hasattr(row, "get"):
		return {
			key: row.get(key)
			for key in (
				"doc_key",
				"series_pattern",
				"prefix",
				"include_outlet",
				"outlet_format",
				"date_format",
				"separator",
				"digits",
			)
		}
	_throw_validation("Format baris aturan penomoran tidak valid.")
	return {}


def _normalize_anonymous_rule(rule: dict) -> dict:
	return normalize_naming_rule("order", {**rule, "doc_key": "order"})


def _safe_str_or_default(value, default: str) -> str:
	if isinstance(value, str):
		cleaned = value.strip().upper()
		if _PREFIX_RE.fullmatch(cleaned):
			return cleaned
	return default


def _safe_flag_or_default(value, default: int) -> int:
	if value in (0, 1, True, False):
		return 1 if value else 0
	return default


def _safe_choice_or_default(value, valid: tuple[str, ...], default: str) -> str:
	if isinstance(value, str) and value in valid:
		return value
	return default


def _parse_binary_flag(value, label: str) -> int:
	if isinstance(value, bool):
		return 1 if value else 0
	if isinstance(value, int) and value in (0, 1):
		return value
	if isinstance(value, str):
		cleaned = value.strip().lower()
		if cleaned in ("1", "true"):
			return 1
		if cleaned in ("0", "false"):
			return 0
	_throw_validation(f"{label} harus berupa nilai 0 atau 1.")
	return 0


def _parse_digits(value, doc_key: str) -> int:
	if isinstance(value, bool):
		_throw_validation(
			f"Jumlah digit penomoran '{doc_key}' harus antara {MIN_NAMING_DIGITS} sampai {MAX_NAMING_DIGITS}."
		)
	try:
		parsed = int(str(value).strip()) if isinstance(value, str) else int(value)
	except (TypeError, ValueError):
		_throw_validation(
			f"Jumlah digit penomoran '{doc_key}' harus antara {MIN_NAMING_DIGITS} sampai {MAX_NAMING_DIGITS}."
		)
		return 4
	if parsed < MIN_NAMING_DIGITS or parsed > MAX_NAMING_DIGITS:
		_throw_validation(
			f"Jumlah digit penomoran '{doc_key}' harus antara {MIN_NAMING_DIGITS} sampai {MAX_NAMING_DIGITS}."
		)
	return parsed


def _coerce_date(value) -> date:
	if value is None:
		if frappe is not None and getattr(frappe, "db", None):
			return frappe.utils.getdate()
		return date.today()
	if isinstance(value, datetime):
		return value.date()
	if isinstance(value, date):
		return value
	text = str(value).strip()
	if len(text) == 8 and text.isdigit():
		return date(int(text[:4]), int(text[4:6]), int(text[6:8]))
	if len(text) >= 10:
		try:
			return date.fromisoformat(text[:10])
		except ValueError:
			pass
	if frappe is not None:
		return frappe.utils.getdate(value)
	_throw_validation(f"Tanggal penomoran tidak valid: '{value}'.")
	return date.today()


def _throw_validation(message: str) -> None:
	if frappe is not None:
		frappe.throw(message, frappe.ValidationError)
	raise ValueError(message)
