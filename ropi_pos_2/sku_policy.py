import re

import frappe
from frappe import _
from frappe.utils import cint

DEFAULT_SKU_SEPARATOR = "-"
DEFAULT_SKU_DIGITS = 4
MIN_SKU_DIGITS = 2
MAX_SKU_DIGITS = 8

_SKU_PREFIX_RE = re.compile(r"^[A-Z0-9]{1,16}$")
_SKU_SEPARATOR_RE = re.compile(r"^[-_/]{0,3}$")


def normalize_sku_prefix_entry(raw: dict) -> dict:
	"""Validate and normalize one SKU prefix configuration row."""
	if not isinstance(raw, dict):
		frappe.throw(_("Format baris Prefix SKU tidak valid."), frappe.ValidationError)

	raw_prefix = str(raw.get("prefix") or "").strip().upper()
	if not raw_prefix:
		frappe.throw(_("Prefix SKU wajib diisi."), frappe.ValidationError)
	if not _SKU_PREFIX_RE.fullmatch(raw_prefix):
		frappe.throw(
			_("Prefix SKU '{0}' hanya boleh berisi huruf/angka A-Z dan 0-9 (maks. 16 karakter).").format(
				raw_prefix
			),
			frappe.ValidationError,
		)

	raw_label = str(raw.get("label") or "").strip()[:80]
	raw_sep = DEFAULT_SKU_SEPARATOR if raw.get("separator") is None else str(raw.get("separator"))
	if not _SKU_SEPARATOR_RE.fullmatch(raw_sep):
		frappe.throw(
			_("Pemisah SKU hanya boleh kosong atau karakter '-', '_', '/' (maks. 3 karakter)."),
			frappe.ValidationError,
		)

	raw_digits = raw.get("digits")
	digits = DEFAULT_SKU_DIGITS if raw_digits in (None, "") else cint(raw_digits)
	if digits < MIN_SKU_DIGITS or digits > MAX_SKU_DIGITS:
		frappe.throw(
			_("Jumlah digit SKU harus antara {0} sampai {1}.").format(MIN_SKU_DIGITS, MAX_SKU_DIGITS),
			frappe.ValidationError,
		)

	is_default = 1 if cint(raw.get("is_default")) else 0
	return {
		"prefix": raw_prefix,
		"label": raw_label,
		"separator": raw_sep,
		"digits": digits,
		"is_default": is_default,
	}


def normalize_sku_prefix_rows(rows: list | tuple | None) -> list[dict]:
	"""Validate uniqueness and single-default invariant across all SKU prefix rows."""
	if not rows:
		return []

	normalized: list[dict] = []
	seen: set[str] = set()
	default_seen = False

	for row in rows:
		entry = normalize_sku_prefix_entry(row if isinstance(row, dict) else _row_to_dict(row))
		if entry["prefix"] in seen:
			frappe.throw(
				_("Prefix SKU '{0}' duplikat.").format(entry["prefix"]),
				frappe.ValidationError,
			)
		seen.add(entry["prefix"])
		if entry["is_default"]:
			if default_seen:
				entry["is_default"] = 0
			else:
				default_seen = True
		normalized.append(entry)

	return normalized


def format_sku_preview(prefix: str, separator: str = DEFAULT_SKU_SEPARATOR, digits: int = DEFAULT_SKU_DIGITS) -> str:
	return f"{prefix}{separator}{1:0{digits}d}"


def serialize_sku_prefix_row(row) -> dict:
	data = row if isinstance(row, dict) else _row_to_dict(row)
	prefix = str(data.get("prefix") or "").strip().upper()
	separator = DEFAULT_SKU_SEPARATOR if data.get("separator") is None else str(data.get("separator"))
	digits = cint(data.get("digits") or DEFAULT_SKU_DIGITS)
	if digits < MIN_SKU_DIGITS or digits > MAX_SKU_DIGITS:
		digits = DEFAULT_SKU_DIGITS
	return {
		"prefix": prefix,
		"label": str(data.get("label") or "").strip(),
		"separator": separator,
		"digits": digits,
		"is_default": 1 if cint(data.get("is_default")) else 0,
		"preview": format_sku_preview(prefix, separator, digits) if prefix else "",
	}


def load_global_sku_prefixes() -> list[dict]:
	"""Load configured global SKU prefixes from POS 2 Settings safely."""
	if not frappe.db.exists("DocType", "POS 2 Settings") or not frappe.db.table_exists("POS 2 SKU Prefix"):
		return []
	settings = frappe.get_single("POS 2 Settings")
	return [serialize_sku_prefix_row(row) for row in (settings.get("sku_prefixes") or []) if row.get("prefix")]


def add_global_sku_prefix(raw: dict) -> dict:
	"""Append a new SKU prefix to global POS 2 Settings and return created + full list."""
	entry = normalize_sku_prefix_entry(raw)
	settings = frappe.get_single("POS 2 Settings")
	existing = [
		_row_to_dict(row) for row in (settings.get("sku_prefixes") or []) if row.get("prefix")
	]
	if any(str(row.get("prefix") or "").strip().upper() == entry["prefix"] for row in existing):
		frappe.throw(
			_("Prefix SKU '{0}' sudah terdaftar.").format(entry["prefix"]),
			frappe.DuplicateEntryError,
		)
	if entry["is_default"]:
		for row in existing:
			row["is_default"] = 0
	existing.append(entry)
	settings.set("sku_prefixes", normalize_sku_prefix_rows(existing))
	settings.save()
	all_prefixes = [serialize_sku_prefix_row(row) for row in (settings.get("sku_prefixes") or [])]
	created = next(item for item in all_prefixes if item["prefix"] == entry["prefix"])
	return {"prefix": created, "prefixes": all_prefixes}


def compute_next_sku_for_outlet(outlet_code: str, prefix_code: str) -> dict:
	"""Compute the next non-colliding sequential SKU for a configured prefix in an outlet."""
	clean_prefix = str(prefix_code or "").strip().upper()
	if not clean_prefix:
		frappe.throw(_("Prefix SKU wajib dipilih."), frappe.ValidationError)

	prefixes = load_global_sku_prefixes()
	config = next((item for item in prefixes if item["prefix"] == clean_prefix), None)
	if not config:
		frappe.throw(
			_("Prefix SKU '{0}' belum terdaftar di Pengaturan.").format(clean_prefix),
			frappe.DoesNotExistError,
		)

	separator = config["separator"]
	digits = config["digits"]
	head = f"{config['prefix']}{separator}"
	head_upper = head.upper()

	product_table = frappe.qb.DocType("POS 2 Product")
	rows = (
		frappe.qb.from_(product_table)
		.select(product_table.sku)
		.where(product_table.outlet == outlet_code)
		.where(product_table.sku.isnotnull())
		.where(product_table.sku != "")
		.run(as_dict=True)
	)

	max_seq = 0
	for row in rows:
		sku_val = str(row.sku or "").strip().upper()
		if not sku_val.startswith(head_upper):
			continue
		tail = sku_val[len(head_upper):]
		if tail.isdigit():
			max_seq = max(max_seq, int(tail))

	next_seq = max_seq + 1
	return {
		"sku": f"{head}{next_seq:0{digits}d}",
		"prefix": config["prefix"],
		"separator": separator,
		"digits": digits,
		"sequence": next_seq,
	}


def _row_to_dict(row) -> dict:
	return {
		"prefix": row.get("prefix"),
		"label": row.get("label"),
		"separator": row.get("separator"),
		"digits": row.get("digits"),
		"is_default": row.get("is_default"),
	}
