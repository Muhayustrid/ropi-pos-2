import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import frappe
from frappe import _
from frappe.utils import cint

from ropi_pos_2.access_policy import require_capability
from ropi_pos_2.api.common import optional_str, parse_flag, parse_optional_int, require_str

__all__ = [
	"ZERO",
	"ONE",
	"CENT",
	"MAX_ABS_DECIMAL",
	"MAX_DB_DECIMAL",
	"ISO_DATE_RE",
	"MASTER_LIST_LIMIT",
	"validate_decimal_bounds",
	"validate_db_bounds",
	"to_decimal",
	"round_idr",
	"money",
	"margin_pct",
	"parse_iso_date",
	"parse_optional_date",
	"parse_required_date",
	"parse_optional_date_range",
	"parse_required_date_range",
	"datetime_bounds",
	"escape_like",
	"fetch_user_full_names",
	"fetch_outlet_label_map",
	"require_scoped_record",
	"assert_doc_in_outlet",
	"get_or_new_outlet_doc",
	"list_simple_master",
	"serialize_doc_fields",
	"apply_required_name",
	"apply_optional_text",
	"apply_common_flags",
]

ZERO = Decimal("0")
ONE = Decimal("1")
CENT = Decimal("0.01")
MAX_ABS_DECIMAL = Decimal("1e18")
# Cap below 1e12 so float64 values never round up to decimal(21,9) overflow.
MAX_DB_DECIMAL = Decimal("999999999999")
ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_MIN_SENTINEL_DATE = date(1, 1, 1)
MASTER_LIST_LIMIT = 500


def validate_decimal_bounds(
	value: Decimal,
	label: str = "Nominal",
	*,
	max_abs: Decimal = MAX_ABS_DECIMAL,
) -> Decimal:
	if not value.is_finite() or abs(value) > max_abs:
		frappe.throw(
			_("{0} melebihi batas maksimum yang diizinkan.").format(label),
			frappe.ValidationError,
		)
	return value


def validate_db_bounds(value: Decimal, label: str = "Nominal") -> Decimal:
	if not value.is_finite() or abs(value) > MAX_DB_DECIMAL:
		frappe.throw(
			_("{0} melebihi batas maksimum penyimpanan yang diizinkan.").format(label),
			frappe.ValidationError,
		)
	return value


def to_decimal(
	value,
	label: str = "Nominal",
	*,
	allow_none: bool = True,
	max_abs: Decimal = MAX_ABS_DECIMAL,
) -> Decimal:
	if isinstance(value, bool):
		frappe.throw(_("{0} tidak valid.").format(label), frappe.ValidationError)
	if value is None or (isinstance(value, str) and not value.strip()):
		if allow_none:
			return ZERO
		frappe.throw(_("{0} wajib diisi.").format(label), frappe.ValidationError)
	if isinstance(value, Decimal):
		return validate_decimal_bounds(value, label, max_abs=max_abs)
	try:
		parsed = Decimal(str(value).strip() if isinstance(value, str) else str(value))
	except (InvalidOperation, OverflowError, ValueError):
		frappe.throw(_("{0} tidak valid.").format(label), frappe.ValidationError)
	return validate_decimal_bounds(parsed, label, max_abs=max_abs)


def round_idr(
	value: Decimal,
	label: str = "Nominal",
	*,
	max_abs: Decimal = MAX_ABS_DECIMAL,
) -> Decimal:
	validate_decimal_bounds(value, label, max_abs=max_abs)
	try:
		return value.quantize(ONE, rounding=ROUND_HALF_UP)
	except (InvalidOperation, OverflowError, ValueError):
		frappe.throw(_("{0} tidak valid atau terlalu besar.").format(label), frappe.ValidationError)


def money(
	value: Decimal,
	label: str = "Nominal",
	*,
	max_abs: Decimal = MAX_ABS_DECIMAL,
) -> float:
	validate_decimal_bounds(value, label, max_abs=max_abs)
	try:
		return float(value.quantize(CENT, rounding=ROUND_HALF_UP))
	except (InvalidOperation, OverflowError, ValueError):
		frappe.throw(_("{0} tidak valid atau terlalu besar.").format(label), frappe.ValidationError)


def margin_pct(profit: Decimal, net_sales_excl: Decimal) -> float:
	if net_sales_excl <= ZERO:
		return 0.0
	return float(((profit / net_sales_excl) * Decimal("100")).quantize(CENT, rounding=ROUND_HALF_UP))


def parse_iso_date(cleaned: str, field_label: str) -> date:
	if not isinstance(cleaned, str) or not ISO_DATE_RE.fullmatch(cleaned):
		frappe.throw(
			_("{0} harus berformat YYYY-MM-DD.").format(field_label),
			frappe.ValidationError,
		)
	try:
		parsed = date.fromisoformat(cleaned)
	except ValueError:
		frappe.throw(_("{0} tidak valid.").format(field_label), frappe.ValidationError)
	if parsed == _MIN_SENTINEL_DATE:
		frappe.throw(_("{0} tidak valid.").format(field_label), frappe.ValidationError)
	return parsed


def parse_optional_date(value: str | None, field_label: str) -> date | None:
	cleaned = optional_str(value, field_label)
	if not cleaned:
		return None
	return parse_iso_date(cleaned, field_label)


def parse_required_date(value: str | None, field_label: str) -> date:
	cleaned = require_str(value, field_label)
	return parse_iso_date(cleaned, field_label)


def parse_optional_date_range(
	date_from: str | None,
	date_to: str | None,
) -> tuple[date | None, date | None]:
	parsed_from = parse_optional_date(date_from, "Tanggal mulai")
	parsed_to = parse_optional_date(date_to, "Tanggal berakhir")
	if parsed_from and parsed_to and parsed_to < parsed_from:
		frappe.throw(
			_("Tanggal berakhir tidak boleh lebih awal dari tanggal mulai."),
			frappe.ValidationError,
		)
	return parsed_from, parsed_to


def parse_required_date_range(date_from: str, date_to: str) -> tuple[date, date]:
	parsed_from = parse_required_date(date_from, "Tanggal mulai")
	parsed_to = parse_required_date(date_to, "Tanggal berakhir")
	if parsed_to < parsed_from:
		frappe.throw(
			_("Tanggal berakhir tidak boleh lebih awal dari tanggal mulai."),
			frappe.ValidationError,
		)
	return parsed_from, parsed_to


def datetime_bounds(parsed_from: date, parsed_to: date) -> tuple[str, str]:
	# Inclusive microsecond upper bound avoids date.max overflow on 9999-12-31.
	return f"{parsed_from.isoformat()} 00:00:00", f"{parsed_to.isoformat()} 23:59:59.999999"


def escape_like(value: str) -> str:
	return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def fetch_user_full_names(users: list[str | None]) -> dict[str, str]:
	unique_users = list(dict.fromkeys(user for user in users if user))
	if not unique_users:
		return {}
	rows = frappe.get_all(
		"User",
		filters={"name": ["in", unique_users]},
		fields=["name", "full_name"],
		limit=len(unique_users),
	)
	return {row.name: (row.full_name or row.name) for row in rows}


def fetch_outlet_label_map(
	doctype: str,
	outlet: str,
	names: list[str | None],
	fieldname: str,
	*,
	fallback_to_name: bool = True,
) -> dict[str, str]:
	unique_names = list(dict.fromkeys(name for name in names if name))
	if not unique_names:
		return {}
	rows = frappe.get_all(
		doctype,
		filters={"outlet": outlet, "name": ["in", unique_names]},
		fields=["name", fieldname],
		limit=len(unique_names),
	)
	if fallback_to_name:
		return {row.name: row.get(fieldname) or row.name for row in rows}
	return {row.name: (row.get(fieldname) or "") for row in rows}


def require_scoped_record(
	doctype: str,
	outlet: str,
	name: str,
	label: str,
	*,
	capability: str = "can_manage_catalog",
) -> tuple[str, str]:
	clean_outlet = require_str(outlet, "Outlet")
	clean_name = require_str(name, f"ID {label.lower()}")
	require_capability(clean_outlet, capability)
	assert_doc_in_outlet(doctype, clean_name, clean_outlet, label)
	return clean_outlet, clean_name


def assert_doc_in_outlet(doctype: str, name: str, outlet: str, label: str) -> None:
	doc_outlet = frappe.db.get_value(doctype, name, "outlet")
	if doc_outlet is None:
		frappe.throw(_("{0} '{1}' tidak ditemukan.").format(label, name), frappe.DoesNotExistError)
	if doc_outlet != outlet:
		frappe.throw(
			_("{0} '{1}' bukan milik outlet {2}.").format(label, name, outlet),
			frappe.PermissionError,
		)


def get_or_new_outlet_doc(doctype: str, outlet: str, raw_name, label: str):
	name = optional_str(raw_name, f"ID {label.lower()}")
	if name:
		assert_doc_in_outlet(doctype, name, outlet, label)
		return frappe.get_doc(doctype, name)
	doc = frappe.new_doc(doctype)
	doc.outlet = outlet
	return doc


def list_simple_master(
	doctype: str,
	outlet: str,
	include_inactive: int,
	fields: tuple[str, ...],
	order_by: str,
) -> list:
	filters: dict = {"outlet": outlet}
	if not cint(include_inactive):
		filters["is_active"] = 1
	return frappe.get_all(
		doctype,
		filters=filters,
		fields=list(fields),
		order_by=order_by,
		limit=MASTER_LIST_LIMIT,
	)


def serialize_doc_fields(doc, fields: tuple[str, ...]) -> dict:
	return {field: doc.get(field) for field in fields}


def apply_required_name(doc, payload: dict, fieldname: str, label: str) -> None:
	if doc.is_new() or fieldname in payload:
		doc.set(fieldname, require_str(payload.get(fieldname), label))


def apply_optional_text(doc, payload: dict, specs: tuple[tuple[str, str], ...]) -> None:
	for fieldname, label in specs:
		if fieldname in payload:
			doc.set(fieldname, optional_str(payload[fieldname], label) or "")


def apply_common_flags(doc, payload: dict, *, with_sort_order: bool = False) -> None:
	if with_sort_order and "sort_order" in payload:
		doc.sort_order = parse_optional_int(payload["sort_order"], "Urutan", default=0)
	if "is_active" in payload:
		doc.is_active = parse_flag(payload["is_active"], "Status aktif")
