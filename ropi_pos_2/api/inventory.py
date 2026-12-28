from collections import defaultdict
import re
from decimal import ROUND_HALF_UP, Decimal

import frappe
from frappe import _
from frappe.query_builder import Order
from frappe.utils import cint, get_datetime, getdate, now_datetime, nowdate

from ropi_pos_2.api.catalog import compute_component_availability, load_product_components
from ropi_pos_2.api.common import (
	next_document_number,
	optional_str,
	parse_dict_arg,
	parse_flag,
	parse_float,
	parse_list_arg,
	parse_optional_int,
	require_str,
)
from ropi_pos_2.inventory_engine import apply_stock_movements
from ropi_pos_2.inventory_policy import (
	build_opname_template_csv,
	build_stock_report,
	delete_opname_draft,
	finalize_opname_session,
	get_active_opname_state,
	is_production_bom_enabled,
	parse_and_apply_opname_csv,
	require_production_bom_enabled,
	start_opname_session,
	update_opname_draft,
)
from ropi_pos_2.ropi_pos_2.doctype.pos_2_hpp_history.pos_2_hpp_history import VALID_HPP_SOURCES
from ropi_pos_2.ropi_pos_2.doctype.pos_2_stock_entry.pos_2_stock_entry import (
	VALID_STOCK_ENTRY_STATUSES,
	VALID_STOCK_ENTRY_TYPES,
)
from ropi_pos_2.ropi_pos_2.doctype.pos_2_stock_ledger.pos_2_stock_ledger import (
	VALID_STOCK_VOUCHER_TYPES,
)
from ropi_pos_2.access_policy import (
	ROLE_CASHIER,
	can_view_hpp,
	has_capability,
	require_capability,
	require_outlet_access,
)
from ropi_pos_2.primitives import (
	escape_like as _escape_like,
	fetch_user_full_names as _fetch_user_full_names,
	money as _money,
	parse_optional_date_range as _parse_date_range,
	round_idr as _round_idr,
	to_decimal as _to_decimal,
	validate_db_bounds as _validate_db_bounds,
	validate_decimal_bounds as _validate_decimal_bounds,
)
from ropi_pos_2.suppliers import is_supplier_allowed_for_outlet
from ropi_pos_2.validation import normalize_code

BALANCE_PRODUCT_FIELDS = (
	"name",
	"product_name",
	"sku",
	"barcode",
	"category",
	"unit",
	"purchase_uom",
	"purchase_conversion_factor",
	"price",
	"hpp",
	"track_stock",
	"current_stock",
	"component_mode",
	"is_active",
)
DAILY_STOCK_PRODUCT_FIELDS = (
	"name",
	"product_name",
	"sku",
	"barcode",
	"category",
	"unit",
	"track_stock",
	"current_stock",
	"image",
)
VALID_DAILY_STOCK_MODES = ("add",)
LEDGER_FIELDS = (
	"name",
	"outlet",
	"product",
	"posting_datetime",
	"voucher_type",
	"voucher_no",
	"qty_change",
	"balance_after",
	"unit_cost",
	"hpp_after",
	"notes",
	"created_by",
	"creation",
	"modified",
	"modified_by",
)
ENTRY_HEADER_FIELDS = (
	"name",
	"entry_no",
	"outlet",
	"entry_type",
	"supplier",
	"posting_datetime",
	"reason",
	"notes",
	"status",
	"total_amount",
	"created_by",
	"creation",
	"modified",
	"modified_by",
)
HPP_HISTORY_FIELDS = (
	"name",
	"outlet",
	"product",
	"old_hpp",
	"new_hpp",
	"source",
	"reference_doctype",
	"reference_name",
	"changed_at",
	"changed_by",
	"notes",
)
_DEFAULT_LOW_STOCK_THRESHOLD = Decimal("5")
_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_ISO_DATETIME_RE = re.compile(
	r"\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?)?"
)
_ZERO = Decimal("0")
_ONE = Decimal("1")
_CENT = Decimal("0.01")
_MIN_QTY = Decimal("0.000000001")
_MAX_ABS_DECIMAL = Decimal("1e18")
# Cap below 1e12 so float64 values never round up to decimal(21,9) overflow.
_MAX_DB_DECIMAL = Decimal("999999999999")


@frappe.whitelist(methods=["GET", "POST"])
def get_stock_balance(
	outlet: str,
	search: str | None = None,
	category: str | None = None,
	tracked_only: bool | int | str = 1,
	# Include bool so Frappe's Pydantic layer does not coerce True/False before parse_float.
	low_stock_threshold: bool | float | int | str | None = None,
) -> dict:
	clean_outlet, access = _require_outlet_with_capability(outlet, "can_manage_inventory")
	clean_search = optional_str(search, "Pencarian")
	clean_category = optional_str(category, "Kategori")
	only_tracked = bool(parse_flag(tracked_only, "Filter lacak stok"))
	threshold = _parse_low_stock_threshold(low_stock_threshold)

	product_table = frappe.qb.DocType("POS 2 Product")
	query = (
		frappe.qb.from_(product_table)
		.select(*(product_table[field] for field in BALANCE_PRODUCT_FIELDS))
		.where(product_table.outlet == clean_outlet)
	)
	if only_tracked:
		query = query.where(product_table.track_stock == 1)
	if clean_category:
		query = query.where(product_table.category == clean_category)
	if clean_search:
		pattern = f"%{_escape_like(clean_search)}%"
		query = query.where(
			(product_table.product_name.like(pattern))
			| (product_table.sku.like(pattern))
			| (product_table.barcode.like(pattern))
		)
	rows = (
		query.orderby(product_table.sort_order, order=Order.asc)
		.orderby(product_table.product_name, order=Order.asc)
		.orderby(product_table.name, order=Order.asc)
		.run(as_dict=True)
	)

	category_names = _fetch_label_map("POS 2 Category", clean_outlet, [row.category for row in rows], "category_name")
	unit_names = _fetch_label_map("POS 2 Unit", clean_outlet, [row.unit for row in rows], "unit_name")
	comp_map = (
		load_product_components(clean_outlet, [row.name for row in rows], auto_only=True)
		if is_production_bom_enabled(clean_outlet)
		else {}
	)
	res = _build_stock_balance_response(rows, category_names, unit_names, threshold, comp_map)
	if not can_view_hpp(access):
		for item in res.get("items") or []:
			item.pop("hpp", None)
			item.pop("stock_value", None)
		if isinstance(res.get("summary"), dict):
			res["summary"].pop("total_stock_value", None)
	return res


@frappe.whitelist(methods=["GET", "POST"])
def get_stock_ledger(
	outlet: str,
	product: str | None = None,
	voucher_type: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
	# Include bool so Frappe's Pydantic layer does not coerce True/False before parse_optional_int.
	limit: bool | int | str = 100,
) -> list:
	clean_outlet = _require_manager_outlet(outlet)
	clean_product = _validate_optional_outlet_product(clean_outlet, product)
	clean_voucher_type = optional_str(voucher_type, "Tipe voucher stok")
	if clean_voucher_type and clean_voucher_type not in VALID_STOCK_VOUCHER_TYPES:
		frappe.throw(f"Tipe voucher stok tidak valid: {clean_voucher_type}.", frappe.ValidationError)

	parsed_from, parsed_to = _parse_date_range(date_from, date_to)
	clamped_limit = max(1, min(500, parse_optional_int(limit, "Batas data", default=100)))

	table = frappe.qb.DocType("POS 2 Stock Ledger")
	query = (
		frappe.qb.from_(table)
		.select(*(table[field] for field in LEDGER_FIELDS))
		.where(table.outlet == clean_outlet)
	)
	if clean_product:
		query = query.where(table.product == clean_product)
	if clean_voucher_type:
		query = query.where(table.voucher_type == clean_voucher_type)
	query = _apply_datetime_range(query, table.posting_datetime, parsed_from, parsed_to)
	rows = (
		query.orderby(table.posting_datetime, order=Order.desc)
		.orderby(table.creation, order=Order.desc)
		.orderby(table.name, order=Order.desc)
		.limit(clamped_limit)
		.run(as_dict=True)
	)

	product_ids = list(dict.fromkeys(row.product for row in rows if row.product))
	products_by_id: dict[str, dict] = {}
	if product_ids:
		product_rows = frappe.get_all(
			"POS 2 Product",
			filters={"outlet": clean_outlet, "name": ["in", product_ids]},
			fields=["name", "product_name", "unit"],
			limit=len(product_ids),
		)
		products_by_id = {row.name: row for row in product_rows}
	unit_names = _fetch_label_map(
		"POS 2 Unit", clean_outlet, [row.unit for row in products_by_id.values()], "unit_name"
	)
	user_names = _fetch_user_full_names([row.created_by for row in rows] + [row.modified_by for row in rows])
	voucher_displays = _resolve_ledger_voucher_displays(clean_outlet, rows)
	return [_serialize_ledger_row(row, products_by_id, unit_names, user_names, voucher_displays) for row in rows]


@frappe.whitelist(methods=["GET", "POST"])
def get_stock_movement_summary(
	outlet: str,
	search: str | None = None,
	product: str | None = None,
	voucher_type: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_search = optional_str(search, "Pencarian")
	clean_product = _validate_optional_outlet_product(clean_outlet, product)
	clean_voucher_type = optional_str(voucher_type, "Tipe voucher stok")
	if clean_voucher_type and clean_voucher_type not in VALID_STOCK_VOUCHER_TYPES:
		frappe.throw(f"Tipe voucher stok tidak valid: {clean_voucher_type}.", frappe.ValidationError)
	parsed_from, parsed_to = _parse_date_range(date_from, date_to)

	ledger_conditions = ["outlet = %s"]
	params: list = [clean_outlet]
	if clean_product:
		ledger_conditions.append("product = %s")
		params.append(clean_product)
	if clean_voucher_type:
		ledger_conditions.append("voucher_type = %s")
		params.append(clean_voucher_type)
	if parsed_from:
		ledger_conditions.append("posting_datetime >= %s")
		params.append(f"{parsed_from.isoformat()} 00:00:00")
	if parsed_to:
		ledger_conditions.append("posting_datetime <= %s")
		params.append(f"{parsed_to.isoformat()} 23:59:59.999999")

	product_conditions = ["p.outlet = %s"]
	params.append(clean_outlet)
	if clean_product:
		product_conditions.append("p.name = %s")
		params.append(clean_product)
	if clean_search:
		pattern = f"%{_escape_like(clean_search)}%"
		product_conditions.append(
			"(p.product_name LIKE %s OR p.sku LIKE %s OR p.barcode LIKE %s)"
		)
		params.extend([pattern, pattern, pattern])

	# Keep explicit product deep-links visible even with 0 movements in the selected filter window.
	join_type = "LEFT JOIN" if clean_product else "INNER JOIN"
	rows = frappe.db.sql(
		"SELECT p.name AS product, p.product_name, COALESCE(p.sku, '') AS sku, "
		"COALESCE(p.barcode, '') AS barcode, COALESCE(p.price, 0) AS price, "
		"p.category, COALESCE(NULLIF(c.category_name, ''), '') AS category_name, "
		"p.unit, COALESCE(NULLIF(u.unit_name, ''), '') AS unit_name, "
		"COALESCE(p.current_stock, 0) AS current_stock, COALESCE(p.hpp, 0) AS hpp, "
		"COALESCE(p.is_active, 0) AS is_active, "
		"COALESCE(sl.qty_in, 0) AS qty_in, "
		"COALESCE(sl.value_in, 0) AS value_in, "
		"COALESCE(sl.qty_out, 0) AS qty_out, "
		"COALESCE(sl.value_out, 0) AS value_out, "
		"COALESCE(sl.net_change, 0) AS net_change, "
		"COALESCE(sl.in_count, 0) AS in_count, "
		"COALESCE(sl.out_count, 0) AS out_count, "
		"COALESCE(sl.movement_count, 0) AS movement_count, "
		"sl.last_posting_datetime "
		"FROM `tabPOS 2 Product` p "
		"LEFT JOIN `tabPOS 2 Category` c ON c.name = p.category AND c.outlet = p.outlet "
		"LEFT JOIN `tabPOS 2 Unit` u ON u.name = p.unit AND u.outlet = p.outlet "
		f"{join_type} ("
		"  SELECT product, "
		"    COALESCE(SUM(CASE WHEN qty_change > 0 THEN qty_change ELSE 0 END), 0) AS qty_in, "
		"    COALESCE(SUM(CASE WHEN qty_change > 0 THEN qty_change * COALESCE(unit_cost, 0) ELSE 0 END), 0) AS value_in, "
		"    COALESCE(SUM(CASE WHEN qty_change < 0 THEN ABS(qty_change) ELSE 0 END), 0) AS qty_out, "
		"    COALESCE(SUM(CASE WHEN qty_change < 0 THEN ABS(qty_change) * COALESCE(unit_cost, 0) ELSE 0 END), 0) AS value_out, "
		"    COALESCE(SUM(qty_change), 0) AS net_change, "
		"    SUM(CASE WHEN qty_change > 0 THEN 1 ELSE 0 END) AS in_count, "
		"    SUM(CASE WHEN qty_change < 0 THEN 1 ELSE 0 END) AS out_count, "
		"    COUNT(*) AS movement_count, "
		"    MAX(posting_datetime) AS last_posting_datetime "
		"  FROM `tabPOS 2 Stock Ledger` "
		f"  WHERE {' AND '.join(ledger_conditions)} "
		"  GROUP BY product"
		") sl ON sl.product = p.name "
		f"WHERE {' AND '.join(product_conditions)} "
		"ORDER BY sl.last_posting_datetime DESC, p.product_name ASC, p.name ASC",
		tuple(params),
		as_dict=True,
	)
	ending_snapshots = (
		_fetch_ledger_snapshots_as_of(
			clean_outlet,
			[row.product for row in rows],
			f"{parsed_to.isoformat()} 23:59:59.999999",
		)
		if parsed_to and rows
		else {}
	)
	return _build_movement_summary_response(rows, ending_snapshots)


@frappe.whitelist(methods=["GET", "POST"])
def list_stock_entries(
	outlet: str,
	entry_type: str | None = None,
	status: str | None = None,
	supplier: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
	limit: bool | int | str = 50,
) -> list:
	clean_outlet = _require_manager_outlet(outlet)
	clean_entry_type = optional_str(entry_type, "Tipe transaksi stok")
	if clean_entry_type and clean_entry_type not in VALID_STOCK_ENTRY_TYPES:
		frappe.throw(
			_("Tipe transaksi stok tidak valid: {0}.").format(clean_entry_type),
			frappe.ValidationError,
		)
	clean_status = optional_str(status, "Status transaksi stok")
	if clean_status and clean_status not in VALID_STOCK_ENTRY_STATUSES:
		frappe.throw(
			_("Status transaksi stok tidak valid: {0}.").format(clean_status),
			frappe.ValidationError,
		)
	clean_supplier = optional_str(supplier, "Supplier")

	parsed_from, parsed_to = _parse_date_range(date_from, date_to)
	clamped_limit = max(1, min(200, parse_optional_int(limit, "Batas data", default=50)))

	table = frappe.qb.DocType("POS 2 Stock Entry")
	query = (
		frappe.qb.from_(table)
		.select(*(table[field] for field in ENTRY_HEADER_FIELDS))
		.where(table.outlet == clean_outlet)
	)
	if clean_entry_type:
		query = query.where(table.entry_type == clean_entry_type)
	if clean_status:
		query = query.where(table.status == clean_status)
	if clean_supplier:
		query = query.where(table.supplier == clean_supplier)
	query = _apply_datetime_range(query, table.posting_datetime, parsed_from, parsed_to)
	rows = (
		query.orderby(table.posting_datetime, order=Order.desc)
		.orderby(table.creation, order=Order.desc)
		.orderby(table.name, order=Order.desc)
		.limit(clamped_limit)
		.run(as_dict=True)
	)

	user_names = _fetch_user_full_names([row.created_by for row in rows] + [row.modified_by for row in rows])
	supplier_names = _fetch_supplier_names([row.supplier for row in rows])
	item_counts = _fetch_entry_item_counts([row.name for row in rows])
	item_previews = _fetch_entry_item_previews(clean_outlet, [row.name for row in rows])
	return [
		_serialize_entry_header(
			row,
			user_names,
			item_counts.get(row.name, 0),
			supplier_names=supplier_names,
			items_preview=item_previews.get(row.name, []),
		)
		for row in rows
	]


@frappe.whitelist(methods=["GET", "POST"])
def get_stock_entry(outlet: str, name: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_name = require_str(name, "Transaksi stok")
	entry_outlet = frappe.db.get_value("POS 2 Stock Entry", clean_name, "outlet")
	if not entry_outlet:
		frappe.throw(f"Transaksi stok '{clean_name}' tidak ditemukan.", frappe.DoesNotExistError)
	if entry_outlet != clean_outlet:
		frappe.throw(
			f"Transaksi stok '{clean_name}' bukan milik outlet {clean_outlet}.",
			frappe.PermissionError,
		)
	entry_doc = frappe.get_doc("POS 2 Stock Entry", clean_name)
	if entry_doc.outlet != clean_outlet:
		frappe.throw(
			f"Transaksi stok '{clean_name}' bukan milik outlet {clean_outlet}.",
			frappe.PermissionError,
		)
	return _serialize_stock_entry(entry_doc)


@frappe.whitelist(methods=["POST"])
def create_stock_entry(outlet: str, data: dict | str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	payload = parse_dict_arg(data, "Data transaksi stok")
	entry_spec = _parse_stock_entry_payload(payload)
	clean_supplier = entry_spec.get("supplier")
	if clean_supplier:
		supplier_row = frappe.db.get_value(
			"POS 2 Supplier",
			clean_supplier,
			["name", "outlet", "is_global", "is_hq_supplier"],
			as_dict=True,
		)
		if not supplier_row:
			frappe.throw(
				_("Supplier '{0}' tidak ditemukan.").format(clean_supplier),
				frappe.ValidationError,
			)
		if not is_supplier_allowed_for_outlet(supplier_row, clean_outlet):
			frappe.throw(
				_("Supplier '{0}' tidak tersedia untuk outlet {1}.").format(clean_supplier, clean_outlet),
				frappe.PermissionError,
			)
	parsed_items = _resolve_and_validate_entry_products(clean_outlet, entry_spec["entry_type"], entry_spec["items"])

	savepoint = "pos2_stock_entry"
	frappe.db.savepoint(savepoint)
	try:
		# Lock POS 2 Outlet via next_document_number before locking POS 2 Product rows.
		entry_no = next_document_number(
			"POS 2 Stock Entry",
			"entry_no",
			clean_outlet,
			"SE",
			getdate(entry_spec["posting_datetime"]),
		)
		locked_outlet = frappe.db.sql(
			"SELECT allow_negative_stock FROM `tabPOS 2 Outlet` WHERE name = %s FOR UPDATE",
			(clean_outlet,),
			as_dict=True,
		)
		if not locked_outlet:
			frappe.throw(_("Outlet '{0}' tidak ditemukan.").format(clean_outlet), frappe.DoesNotExistError)
		allow_negative_stock = bool(cint(locked_outlet[0].allow_negative_stock))
		product_state = _lock_tracked_products(clean_outlet, [row["product"] for row in parsed_items])
		child_items, movements, total_amount = _build_entry_lines_and_movements(
			entry_spec["entry_type"],
			parsed_items,
			product_state,
			movement_notes=_combine_notes(entry_spec["reason"], entry_spec["notes"]),
		)
		entry_doc = frappe.get_doc(
			{
				"doctype": "POS 2 Stock Entry",
				"entry_no": entry_no,
				"outlet": clean_outlet,
				"entry_type": entry_spec["entry_type"],
				"supplier": clean_supplier,
				"posting_datetime": entry_spec["posting_datetime"],
				"reason": entry_spec["reason"],
				"notes": entry_spec["notes"],
				"status": "Posted",
				"total_amount": float(total_amount),
				"created_by": frappe.session.user,
				"items": child_items,
			}
		).insert()
		if movements:
			apply_stock_movements(
				clean_outlet,
				movements,
				voucher_type="POS 2 Stock Entry",
				voucher_no=entry_doc.name,
				posting_datetime=entry_spec["posting_datetime"],
				allow_negative=allow_negative_stock if entry_spec["entry_type"] == "Stock Out" else False,
				update_hpp=entry_spec["entry_type"] == "Stock In",
				hpp_source="Stock In" if entry_spec["entry_type"] == "Stock In" else None,
				created_by=frappe.session.user,
			)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	return _serialize_stock_entry(entry_doc)


@frappe.whitelist(methods=["GET", "POST"])
def get_stock_report(
	outlet: str,
	days: bool | int | str = 7,
	low_stock_threshold: bool | float | int | str = 5,
) -> dict:
	clean_outlet, access = _require_outlet_with_capability(outlet, "can_manage_inventory")
	period_days = parse_optional_int(days, "Periode hari", default=7)
	threshold = _parse_low_stock_threshold(low_stock_threshold)
	res = build_stock_report(clean_outlet, days=period_days, low_stock_threshold=float(threshold))
	if not can_view_hpp(access):
		for key in ("low_stock_items", "top_in_items", "top_out_items"):
			for item in res.get(key) or []:
				item.pop("hpp", None)
				item.pop("stock_value", None)
		if isinstance(res.get("summary"), dict):
			res["summary"].pop("total_stock_value", None)
	return res


@frappe.whitelist(methods=["GET", "POST"])
def get_stock_opname_state(outlet: str, history_limit: bool | int | str = 20) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	limit_val = max(1, min(100, parse_optional_int(history_limit, "Batas riwayat", default=20)))
	return get_active_opname_state(clean_outlet, history_limit=limit_val)


@frappe.whitelist(methods=["POST"])
def start_stock_opname(outlet: str, notes: str = "") -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_notes = optional_str(notes, "Catatan") or ""
	return start_opname_session(clean_outlet, notes=clean_notes)


@frappe.whitelist(methods=["POST"])
def update_stock_opname_draft(
	outlet: str,
	name: str,
	items: list | str | None = None,
	notes: str | None = None,
) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_name = require_str(name, "Sesi Stock Opname")
	parsed_items = parse_list_arg(items, "Daftar item Stock Opname") if items is not None else None
	clean_notes = optional_str(notes, "Catatan") if notes is not None else None
	return update_opname_draft(clean_outlet, clean_name, items=parsed_items, notes=clean_notes)


@frappe.whitelist(methods=["POST"])
def delete_stock_opname_draft(outlet: str, name: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_name = require_str(name, "Sesi Stock Opname")
	return delete_opname_draft(clean_outlet, clean_name)


@frappe.whitelist(methods=["POST"])
def finalize_stock_opname(outlet: str, name: str, notes: str | None = None) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_name = require_str(name, "Sesi Stock Opname")
	clean_notes = optional_str(notes, "Catatan") if notes is not None else None
	return finalize_opname_session(clean_outlet, clean_name, notes=clean_notes)


@frappe.whitelist(methods=["GET", "POST"])
def export_stock_opname_template(outlet: str, name: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_name = require_str(name, "Sesi Stock Opname")
	return build_opname_template_csv(clean_outlet, clean_name)


@frappe.whitelist(methods=["POST"])
def import_stock_opname_template(outlet: str, name: str, csv_content: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_name = require_str(name, "Sesi Stock Opname")
	raw_csv = require_str(csv_content, "Isi template CSV")
	return parse_and_apply_opname_csv(clean_outlet, clean_name, raw_csv)


@frappe.whitelist(methods=["GET", "POST"])
def list_production_entries(
	outlet: str,
	date_from: str | None = None,
	date_to: str | None = None,
	product: str | None = None,
	limit: bool | int | str = 100,
) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	require_production_bom_enabled(clean_outlet)
	clean_product = _validate_optional_outlet_product(clean_outlet, product)
	parsed_from, parsed_to = _parse_date_range(date_from, date_to)
	clamped_limit = max(1, min(500, parse_optional_int(limit, "Batas data", default=100)))

	table = frappe.qb.DocType("POS 2 Stock Entry")
	query = (
		frappe.qb.from_(table)
		.select(
			table.name,
			table.entry_no,
			table.posting_datetime,
			table.output_product,
			table.output_qty,
			table.total_amount,
			table.notes,
			table.status,
			table.created_by,
			table.creation,
		)
		.where(table.outlet == clean_outlet)
		.where(table.entry_type == "Production")
	)
	if clean_product:
		query = query.where(table.output_product == clean_product)
	query = _apply_datetime_range(query, table.posting_datetime, parsed_from, parsed_to)
	rows = (
		query.orderby(table.posting_datetime, order=Order.desc)
		.orderby(table.creation, order=Order.desc)
		.limit(clamped_limit)
		.run(as_dict=True)
	)
	return {"items": _serialize_production_entries(clean_outlet, rows)}


@frappe.whitelist(methods=["POST"])
def create_production_entry(outlet: str, data: dict | str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	require_production_bom_enabled(clean_outlet)
	payload = parse_dict_arg(data, "Data masak / produksi")
	spec = _parse_production_payload(payload)
	output_doc, comp_rows = _load_batch_production_target(clean_outlet, spec["product"])

	savepoint = "pos2_production_entry"
	frappe.db.savepoint(savepoint)
	try:
		entry_no = next_document_number(
			"POS 2 Stock Entry",
			"entry_no",
			clean_outlet,
			"PRD",
			getdate(spec["posting_datetime"]),
		)
		locked_outlet = frappe.db.sql(
			"SELECT allow_negative_stock FROM `tabPOS 2 Outlet` WHERE name = %s FOR UPDATE",
			(clean_outlet,),
			as_dict=True,
		)
		if not locked_outlet:
			frappe.throw(f"Outlet '{clean_outlet}' tidak ditemukan.", frappe.DoesNotExistError)
		allow_negative_stock = bool(cint(locked_outlet[0].allow_negative_stock))

		all_product_ids = [output_doc.name] + [c["ingredient"] for c in comp_rows]
		product_state = _lock_tracked_products(clean_outlet, all_product_ids)
		child_items, ing_movements, output_movement, total_material_cost = _build_production_lines(
			output_doc=output_doc,
			comp_rows=comp_rows,
			output_qty=spec["qty"],
			product_state=product_state,
			allow_negative_stock=allow_negative_stock,
			notes=spec["notes"],
		)
		entry_doc = frappe.get_doc(
			{
				"doctype": "POS 2 Stock Entry",
				"entry_no": entry_no,
				"outlet": clean_outlet,
				"entry_type": "Production",
				"posting_datetime": spec["posting_datetime"],
				"reason": "Masak / Produksi",
				"notes": spec["notes"],
				"status": "Posted",
				"output_product": output_doc.name,
				"output_qty": float(spec["qty"]),
				"total_amount": float(total_material_cost),
				"created_by": frappe.session.user,
				"items": child_items,
			}
		).insert(ignore_permissions=True)

		apply_stock_movements(
			clean_outlet,
			ing_movements,
			voucher_type="POS 2 Stock Entry",
			voucher_no=entry_doc.name,
			posting_datetime=spec["posting_datetime"],
			allow_negative=allow_negative_stock,
			update_hpp=False,
			created_by=frappe.session.user,
		)
		apply_stock_movements(
			clean_outlet,
			[output_movement],
			voucher_type="POS 2 Stock Entry",
			voucher_no=entry_doc.name,
			posting_datetime=spec["posting_datetime"],
			allow_negative=True,
			update_hpp=True,
			hpp_source="Production",
			created_by=frappe.session.user,
		)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	serialized = _serialize_production_entries(
		clean_outlet,
		[
			frappe._dict(
				name=entry_doc.name,
				entry_no=entry_doc.entry_no,
				posting_datetime=entry_doc.posting_datetime,
				output_product=entry_doc.output_product,
				output_qty=entry_doc.output_qty,
				total_amount=entry_doc.total_amount,
				notes=entry_doc.notes,
				status=entry_doc.status,
				created_by=entry_doc.created_by,
			)
		],
	)
	return serialized[0]


@frappe.whitelist(methods=["GET", "POST"])
def get_daily_stock_list(
	outlet: str,
	search: str | None = None,
	category: str | None = None,
) -> dict:
	clean_outlet, access = _require_outlet_with_role(outlet, ROLE_CASHIER)
	clean_search = optional_str(search, "Pencarian")
	clean_category = optional_str(category, "Kategori")

	product_table = frappe.qb.DocType("POS 2 Product")
	query = (
		frappe.qb.from_(product_table)
		.select(*(product_table[field] for field in DAILY_STOCK_PRODUCT_FIELDS))
		.where(product_table.outlet == clean_outlet)
		.where(product_table.is_active == 1)
		.where(product_table.show_in_pos == 1)
	)
	if clean_category:
		query = query.where(product_table.category == clean_category)
	if clean_search:
		pattern = f"%{_escape_like(clean_search)}%"
		query = query.where(
			(product_table.product_name.like(pattern))
			| (product_table.sku.like(pattern))
			| (product_table.barcode.like(pattern))
		)
	rows = (
		query.orderby(product_table.sort_order, order=Order.asc)
		.orderby(product_table.product_name, order=Order.asc)
		.orderby(product_table.name, order=Order.asc)
		.run(as_dict=True)
	)

	categories = frappe.get_all(
		"POS 2 Category",
		filters={"outlet": clean_outlet, "is_active": 1},
		fields=["name", "category_name", "color", "icon"],
		order_by="sort_order asc, category_name asc",
		limit=0,
	)
	category_names = {cat.name: cat.category_name for cat in categories}
	missing_cats = [row.category for row in rows if row.category and row.category not in category_names]
	if missing_cats:
		category_names.update(_fetch_label_map("POS 2 Category", clean_outlet, missing_cats, "category_name"))
	unit_names = _fetch_label_map("POS 2 Unit", clean_outlet, [row.unit for row in rows], "unit_name")

	items = [
		{
			"name": row.name,
			"product_name": row.product_name,
			"sku": row.sku or "",
			"barcode": row.barcode or "",
			"category": row.category,
			"category_name": category_names.get(row.category, row.category) if row.category else "",
			"unit": row.unit,
			"unit_name": unit_names.get(row.unit, row.unit) if row.unit else "",
			"track_stock": cint(row.track_stock),
			"current_stock": float(_to_decimal(row.current_stock, "Stok saat ini")),
			"image": row.image or "",
		}
		for row in rows
	]

	recent_rows = frappe.get_all(
		"POS 2 Stock Entry",
		filters={
			"outlet": clean_outlet,
			"entry_type": ["in", ["Stock In", "Adjustment"]],
		},
		fields=["name", "entry_no", "entry_type", "posting_datetime", "reason", "notes", "created_by"],
		order_by="posting_datetime desc, creation desc",
		limit=5,
	)
	recent_updates = _serialize_daily_stock_entries(clean_outlet, recent_rows)

	return {
		"items": items,
		"categories": categories,
		"can_toggle_tracking": has_capability(access, "can_manage_inventory"),
		"recent_updates": recent_updates,
	}


@frappe.whitelist(methods=["GET", "POST"])
def get_daily_stock_history(
	outlet: str,
	date_from: str | None = None,
	date_to: str | None = None,
	search: str | None = None,
	limit: bool | int | str = 50,
) -> dict:
	clean_outlet, _ = _require_outlet_with_role(outlet, ROLE_CASHIER)
	parsed_from, parsed_to = _parse_date_range(date_from, date_to)
	clean_search = optional_str(search, "Pencarian")
	clamped_limit = max(1, min(200, parse_optional_int(limit, "Batas data", default=50)))
	fetch_limit = 200 if clean_search else clamped_limit

	entry_table = frappe.qb.DocType("POS 2 Stock Entry")
	query = (
		frappe.qb.from_(entry_table)
		.select(
			entry_table.name,
			entry_table.entry_no,
			entry_table.entry_type,
			entry_table.posting_datetime,
			entry_table.reason,
			entry_table.notes,
			entry_table.created_by,
		)
		.where(entry_table.outlet == clean_outlet)
		.where(entry_table.entry_type.isin(["Stock In", "Adjustment"]))
	)
	query = _apply_datetime_range(query, entry_table.posting_datetime, parsed_from, parsed_to)
	rows = (
		query.orderby(entry_table.posting_datetime, order=Order.desc)
		.orderby(entry_table.creation, order=Order.desc)
		.limit(fetch_limit)
		.run(as_dict=True)
	)

	entries = _serialize_daily_stock_entries(clean_outlet, rows)
	if clean_search:
		needle = clean_search.lower()
		entries = [
			entry
			for entry in entries
			if needle in (entry["entry_no"] or "").lower()
			or needle in (entry["notes"] or "").lower()
			or needle in (entry["created_by_name"] or "").lower()
			or needle in (entry["reason"] or "").lower()
			or any(needle in (item["product_name"] or "").lower() for item in entry["items"])
		][:clamped_limit]

	return {"items": entries}


def _serialize_daily_stock_entries(outlet: str, rows: list) -> list[dict]:
	if not rows:
		return []
	entry_names = [r.name for r in rows]
	item_rows = frappe.get_all(
		"POS 2 Stock Entry Item",
		filters={
			"parent": ["in", entry_names],
			"parenttype": "POS 2 Stock Entry",
			"parentfield": "items",
		},
		fields=["parent", "product", "qty", "system_qty", "actual_qty", "idx"],
		order_by="parent asc, idx asc",
		limit=0,
	)
	product_ids = list(dict.fromkeys(row.product for row in item_rows if row.product))
	prod_meta: dict[str, dict] = {}
	unit_ids: list[str] = []
	if product_ids:
		prod_docs = frappe.get_all(
			"POS 2 Product",
			filters={"outlet": outlet, "name": ["in", product_ids]},
			fields=["name", "product_name", "unit"],
			limit=len(product_ids),
		)
		for prod in prod_docs:
			prod_meta[prod.name] = prod
			if prod.unit:
				unit_ids.append(prod.unit)
	unit_names = _fetch_label_map("POS 2 Unit", outlet, unit_ids, "unit_name") if unit_ids else {}
	user_names = _fetch_user_full_names([r.created_by for r in rows])

	items_by_entry: dict[str, list[dict]] = {}
	for item in item_rows:
		prod = prod_meta.get(item.product)
		qty_val = _to_decimal(item.qty, "Perubahan stok")
		before_val = _to_decimal(item.system_qty, "Stok sebelum")
		after_val = _to_decimal(item.actual_qty, "Stok sesudah")
		items_by_entry.setdefault(item.parent, []).append(
			{
				"product": item.product,
				"product_name": prod.product_name if prod else item.product,
				"unit_name": unit_names.get(prod.unit, "") if (prod and prod.unit) else "",
				"qty": float(qty_val),
				"stock_before": float(before_val),
				"stock_after": float(after_val),
			}
		)

	serialized: list[dict] = []
	for r in rows:
		entry_items = items_by_entry.get(r.name, [])
		total_qty = sum((abs(_to_decimal(it["qty"], "Jumlah stok")) for it in entry_items), _ZERO)
		serialized.append(
			{
				"name": r.name,
				"entry_no": r.entry_no,
				"entry_type": r.entry_type,
				"posting_datetime": str(r.posting_datetime) if r.posting_datetime else None,
				"reason": r.reason or "",
				"notes": r.notes or "",
				"created_by": r.created_by,
				"created_by_name": user_names.get(r.created_by, r.created_by) if r.created_by else None,
				"item_count": len(entry_items),
				"total_qty": float(total_qty),
				"items": entry_items,
			}
		)
	return serialized


@frappe.whitelist(methods=["POST"])
def save_daily_stock(outlet: str, data: dict | str) -> dict:
	clean_outlet, _ = _require_outlet_with_role(outlet, ROLE_CASHIER)

	payload = parse_dict_arg(data, "Data stok harian")
	mode = (optional_str(payload.get("mode"), "Mode input stok") or "add").lower()
	if mode not in VALID_DAILY_STOCK_MODES:
		frappe.throw(
			"Stok Harian hanya mendukung penambahan stok masuk.",
			frappe.ValidationError,
		)

	clean_notes = optional_str(payload.get("notes"), "Catatan") or ""
	raw_items = parse_list_arg(payload.get("items"), "Daftar produk")
	if not raw_items:
		frappe.throw("Minimal 1 produk harus diisi untuk menyimpan stok.", frappe.ValidationError)

	parsed_rows: list[dict] = []
	seen_products: set[str] = set()
	for idx, raw_row in enumerate(raw_items, start=1):
		if not isinstance(raw_row, dict):
			frappe.throw(f"Baris produk ke-{idx} tidak valid.", frappe.ValidationError)
		product_id = require_str(raw_row.get("product"), f"Produk baris ke-{idx}")
		if product_id in seen_products:
			frappe.throw(
				f"Produk '{product_id}' tidak boleh muncul lebih dari sekali.",
				frappe.ValidationError,
			)
		seen_products.add(product_id)
		qty = _parse_qty_decimal(
			raw_row.get("qty"),
			f"Jumlah stok baris ke-{idx}",
			allow_zero=False,
		)
		parsed_rows.append({"product": product_id, "qty": qty})

	posting_dt = now_datetime()
	savepoint = "pos2_daily_stock_save"
	frappe.db.savepoint(savepoint)
	try:
		locked: dict[str, dict] = {}
		for product_id in sorted(seen_products):
			found = frappe.db.sql(
				"SELECT name, outlet, product_name, is_active, show_in_pos, track_stock, current_stock, hpp "
				"FROM `tabPOS 2 Product` WHERE name = %s FOR UPDATE",
				(product_id,),
				as_dict=True,
			)
			if not found:
				frappe.throw(f"Produk '{product_id}' tidak ditemukan.", frappe.DoesNotExistError)
			row = found[0]
			if row.outlet != clean_outlet:
				frappe.throw(
					f"Produk '{product_id}' bukan milik outlet {clean_outlet}.",
					frappe.PermissionError,
				)
			if not cint(row.is_active) or not cint(row.show_in_pos):
				frappe.throw(
					f"Produk '{row.product_name}' tidak aktif di menu Kasir.",
					frappe.ValidationError,
				)
			if not cint(row.track_stock):
				frappe.throw(
					f"Produk '{row.product_name}' tidak melacak stok (dibuat saat pesanan).",
					frappe.ValidationError,
				)
			locked[product_id] = row

		reason = "Tambah stok harian"
		entry_type = "Stock In"
		child_items: list[dict] = []
		movements: list[dict] = []
		result_items: list[dict] = []
		total_amount = _ZERO

		for spec in parsed_rows:
			prod = locked[spec["product"]]
			current_qty = _to_decimal(prod.current_stock, "Stok saat ini")
			delta = spec["qty"]
			target_qty = _validate_db_bounds(current_qty + delta, "Stok akhir")

			unit_cost = _to_decimal(prod.hpp, "HPP").quantize(_CENT, rounding=ROUND_HALF_UP)
			line_total = _round_idr(abs(delta) * unit_cost, "Total nilai stok")
			total_amount = _validate_decimal_bounds(total_amount + line_total, "Total nilai stok")
			child_items.append(
				{
					"product": prod.name,
					"qty": float(delta),
					"system_qty": float(current_qty),
					"actual_qty": float(target_qty),
					"unit_cost": float(unit_cost),
					"total_cost": float(line_total),
				}
			)
			movements.append(
				{
					"product": prod.name,
					"qty_change": float(delta),
					"unit_cost": float(unit_cost),
					"notes": _combine_notes(reason, clean_notes),
				}
			)
			result_items.append(
				{
					"product": prod.name,
					"product_name": prod.product_name,
					"previous_stock": float(current_qty),
					"delta": float(delta),
					"current_stock": float(target_qty),
				}
			)

		if not child_items:
			return {"entry": None, "updated_count": 0, "items": []}

		entry_no = next_document_number(
			"POS 2 Stock Entry",
			"entry_no",
			clean_outlet,
			"SE",
			getdate(posting_dt),
		)
		entry_doc = frappe.get_doc(
			{
				"doctype": "POS 2 Stock Entry",
				"entry_no": entry_no,
				"outlet": clean_outlet,
				"entry_type": entry_type,
				"posting_datetime": posting_dt,
				"reason": reason,
				"notes": clean_notes,
				"status": "Posted",
				"total_amount": float(total_amount),
				"created_by": frappe.session.user,
				"items": child_items,
			}
		).insert(ignore_permissions=True)

		apply_stock_movements(
			clean_outlet,
			movements,
			voucher_type="POS 2 Stock Entry",
			voucher_no=entry_doc.name,
			posting_datetime=posting_dt,
			allow_negative=False,
			update_hpp=False,
			notes=_combine_notes(reason, clean_notes),
			created_by=frappe.session.user,
		)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	user_names = _fetch_user_full_names([entry_doc.created_by])
	return {
		"entry": {
			"name": entry_doc.name,
			"entry_no": entry_doc.entry_no,
			"entry_type": entry_doc.entry_type,
			"posting_datetime": str(entry_doc.posting_datetime),
			"reason": entry_doc.reason or "",
			"notes": entry_doc.notes or "",
			"created_by": entry_doc.created_by,
			"created_by_name": user_names.get(entry_doc.created_by, entry_doc.created_by),
			"item_count": len(child_items),
		},
		"updated_count": len(child_items),
		"items": result_items,
	}


@frappe.whitelist(methods=["POST"])
def toggle_product_track_stock(
	outlet: str,
	product: str,
	track_stock: bool | int | str,
) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_product = _validate_optional_outlet_product(clean_outlet, product)
	if not clean_product:
		frappe.throw("Produk wajib dipilih.", frappe.ValidationError)
	next_flag = parse_flag(track_stock, "Lacak stok")
	doc = frappe.get_doc("POS 2 Product", clean_product)
	doc.track_stock = next_flag
	doc.save()
	return {
		"name": doc.name,
		"product_name": doc.product_name,
		"track_stock": cint(doc.track_stock),
		"current_stock": float(_to_decimal(doc.current_stock, "Stok saat ini")),
	}


@frappe.whitelist(methods=["GET", "POST"])
def get_hpp_history(
	outlet: str,
	product: str | None = None,
	source: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
	limit: bool | int | str = 100,
) -> list:
	clean_outlet, _ = _require_outlet_with_capability(outlet, "can_view_hpp")
	clean_product = _validate_optional_outlet_product(clean_outlet, product)
	clean_source = optional_str(source, "Sumber perubahan HPP")
	if clean_source and clean_source not in VALID_HPP_SOURCES:
		frappe.throw(f"Sumber perubahan HPP tidak valid: {clean_source}.", frappe.ValidationError)

	parsed_from, parsed_to = _parse_date_range(date_from, date_to)
	clamped_limit = max(1, min(500, parse_optional_int(limit, "Batas data", default=100)))

	table = frappe.qb.DocType("POS 2 HPP History")
	query = (
		frappe.qb.from_(table)
		.select(*(table[field] for field in HPP_HISTORY_FIELDS))
		.where(table.outlet == clean_outlet)
	)
	if clean_product:
		query = query.where(table.product == clean_product)
	if clean_source:
		query = query.where(table.source == clean_source)
	query = _apply_datetime_range(query, table.changed_at, parsed_from, parsed_to)
	rows = (
		query.orderby(table.changed_at, order=Order.desc)
		.orderby(table.creation, order=Order.desc)
		.orderby(table.name, order=Order.desc)
		.limit(clamped_limit)
		.run(as_dict=True)
	)

	product_names = _fetch_label_map("POS 2 Product", clean_outlet, [row.product for row in rows], "product_name")
	user_names = _fetch_user_full_names([row.changed_by for row in rows])
	return [_serialize_hpp_history_row(row, product_names, user_names) for row in rows]


def _fetch_ledger_snapshots_as_of(
	outlet: str,
	product_ids: list[str],
	cutoff_datetime: str,
) -> dict[str, dict]:
	unique_ids = list(dict.fromkeys(pid for pid in product_ids if pid))
	if not unique_ids:
		return {}
	placeholders = ", ".join(["%s"] * len(unique_ids))
	rows = frappe.db.sql(
		"SELECT sl.product, COALESCE(sl.balance_after, 0) AS balance_after, "
		"COALESCE(sl.hpp_after, 0) AS hpp_after "
		"FROM `tabPOS 2 Stock Ledger` sl "
		"INNER JOIN ("
		"  SELECT product, MAX(posting_datetime) AS max_dt "
		"  FROM `tabPOS 2 Stock Ledger` "
		f"  WHERE outlet = %s AND product IN ({placeholders}) AND posting_datetime <= %s "
		"  GROUP BY product"
		") latest ON latest.product = sl.product AND latest.max_dt = sl.posting_datetime "
		f"WHERE sl.outlet = %s AND sl.product IN ({placeholders}) "
		"ORDER BY sl.posting_datetime DESC, sl.creation DESC, sl.name DESC",
		(outlet, *unique_ids, cutoff_datetime, outlet, *unique_ids),
		as_dict=True,
	)
	snapshots: dict[str, dict] = {}
	for row in rows:
		if row.product not in snapshots:
			snapshots[row.product] = row
	return snapshots


def _build_movement_summary_response(
	rows: list,
	ending_snapshots: dict[str, dict] | None = None,
) -> dict:
	items: list[dict] = []
	total_qty_in = _ZERO
	total_qty_out = _ZERO
	total_beginning_value = _ZERO
	total_value_in = _ZERO
	total_value_out = _ZERO
	total_ending_value = _ZERO
	total_movements = 0
	snapshots = ending_snapshots or {}

	for row in rows:
		qty_in = _to_decimal(row.qty_in, "Qty masuk")
		qty_out = _to_decimal(row.qty_out, "Qty keluar")
		value_in = _round_idr(_to_decimal(row.value_in, "Nilai masuk"), "Nilai masuk")
		value_out = _round_idr(_to_decimal(row.value_out, "Nilai keluar"), "Nilai keluar")
		net_change = _to_decimal(row.net_change, "Perubahan bersih")
		current_stock = _to_decimal(row.current_stock, "Stok saat ini")
		hpp = _to_decimal(row.hpp, "HPP")
		price = _to_decimal(row.price, "Harga jual")
		movement_count = int(row.movement_count or 0)

		if row.product in snapshots:
			ending_qty = _to_decimal(snapshots[row.product].balance_after, "Saldo akhir")
			ending_hpp = _to_decimal(snapshots[row.product].hpp_after, "HPP akhir")
		else:
			ending_qty = current_stock
			ending_hpp = hpp

		beginning_qty = ending_qty - net_change
		beginning_value = _round_idr(beginning_qty * ending_hpp, "Nilai awal")
		ending_value = _round_idr(ending_qty * ending_hpp, "Nilai akhir")

		total_qty_in = _validate_decimal_bounds(total_qty_in + qty_in, "Total qty masuk")
		total_qty_out = _validate_decimal_bounds(total_qty_out + qty_out, "Total qty keluar")
		total_beginning_value = _validate_decimal_bounds(
			total_beginning_value + beginning_value, "Total nilai awal"
		)
		total_value_in = _validate_decimal_bounds(total_value_in + value_in, "Total nilai masuk")
		total_value_out = _validate_decimal_bounds(total_value_out + value_out, "Total nilai keluar")
		total_ending_value = _validate_decimal_bounds(total_ending_value + ending_value, "Total nilai akhir")
		total_movements += movement_count

		items.append(
			{
				"product": row.product,
				"product_name": row.product_name,
				"sku": row.sku or "",
				"barcode": row.barcode or "",
				"category": row.category,
				"category_name": row.category_name or None,
				"unit": row.unit,
				"unit_name": row.unit_name or None,
				"price": _money(price, "Harga jual"),
				"current_stock": float(current_stock),
				"hpp": _money(hpp, "HPP"),
				"is_active": cint(row.is_active),
				"beginning_qty": float(beginning_qty),
				"beginning_value": float(beginning_value),
				"qty_in": float(qty_in),
				"value_in": float(value_in),
				"qty_out": float(qty_out),
				"value_out": float(value_out),
				"ending_qty": float(ending_qty),
				"ending_value": float(ending_value),
				"net_change": float(net_change),
				"in_count": int(row.in_count or 0),
				"out_count": int(row.out_count or 0),
				"movement_count": movement_count,
				"last_posting_datetime": row.last_posting_datetime,
			}
		)

	return {
		"items": items,
		"summary": {
			"product_count": len(items),
			"total_qty_in": float(total_qty_in),
			"total_qty_out": float(total_qty_out),
			"total_beginning_value": float(total_beginning_value),
			"total_value_in": float(total_value_in),
			"total_value_out": float(total_value_out),
			"total_ending_value": float(total_ending_value),
			"total_movements": total_movements,
		},
	}


def _build_stock_balance_response(
	rows: list,
	category_names: dict[str, str],
	unit_names: dict[str, str],
	threshold: Decimal,
	comp_map: dict[str, list[dict]] | None = None,
) -> dict:
	items: list[dict] = []
	tracked_count = 0
	out_of_stock_count = 0
	low_stock_count = 0
	total_stock_value = _ZERO
	components_by_product = comp_map or {}

	for row in rows:
		comps = components_by_product.get(row.name) or []
		has_components = bool(comps)
		available_from_components, est_comp_hpp = (
			compute_component_availability(comps) if has_components else (None, 0.0)
		)
		is_tracked = bool(cint(row.track_stock))
		current_stock = _to_decimal(row.current_stock, "Stok saat ini")
		hpp = _to_decimal(est_comp_hpp if has_components else row.hpp, "HPP")
		price = _to_decimal(row.price, "Harga jual")
		if has_components:
			effective_stock = (
				_to_decimal(available_from_components, "Stok dari bahan")
				if available_from_components is not None
				else None
			)
			is_out_of_stock = effective_stock is not None and effective_stock <= _ZERO
			is_low_stock = effective_stock is not None and _ZERO < effective_stock <= threshold
			stock_value = _ZERO
		else:
			is_out_of_stock = is_tracked and current_stock <= _ZERO
			is_low_stock = is_tracked and _ZERO < current_stock <= threshold
			stock_value = (
				_round_idr(current_stock * hpp, "Nilai stok")
				if (is_tracked and current_stock > _ZERO)
				else _ZERO
			)

		if is_tracked and not has_components:
			tracked_count += 1
			total_stock_value = _validate_decimal_bounds(
				total_stock_value + stock_value, "Total nilai stok"
			)
		if is_out_of_stock:
			out_of_stock_count += 1
		if is_low_stock:
			low_stock_count += 1

		items.append(
			{
				"name": row.name,
				"product_name": row.product_name,
				"sku": row.sku or "",
				"barcode": row.barcode or "",
				"category": row.category,
				"category_name": category_names.get(row.category, row.category) if row.category else None,
				"unit": row.unit,
				"unit_name": unit_names.get(row.unit, row.unit) if row.unit else None,
				"purchase_uom": (row.get("purchase_uom") or "").strip(),
				"purchase_conversion_factor": float(row.get("purchase_conversion_factor") or 1.0) or 1.0,
				"price": _money(price, "Harga jual"),
				"hpp": _money(hpp, "HPP"),
				"track_stock": 1 if is_tracked else 0,
				"current_stock": float(current_stock),
				"component_mode": (row.get("component_mode") or "Auto").strip() or "Auto",
				"has_components": 1 if has_components else 0,
				"available_from_components": available_from_components,
				"stock_value": float(stock_value),
				"is_out_of_stock": is_out_of_stock,
				"is_low_stock": is_low_stock,
				"is_active": cint(row.is_active),
			}
		)

	return {
		"items": items,
		"summary": {
			"tracked_count": tracked_count,
			"out_of_stock_count": out_of_stock_count,
			"low_stock_count": low_stock_count,
			"total_stock_value": float(total_stock_value),
		},
	}


def _parse_production_payload(payload: dict) -> dict:
	product = require_str(payload.get("product"), "Menu hasil masak")
	qty = _parse_qty_decimal(payload.get("qty"), "Jumlah hasil masak", allow_zero=False)
	posting_dt = _parse_posting_datetime(payload.get("posting_datetime"))
	if getdate(posting_dt) > getdate(nowdate()):
		frappe.throw("Tanggal produksi tidak boleh melebihi hari ini.", frappe.ValidationError)
	notes = optional_str(payload.get("notes"), "Catatan") or ""
	return {
		"product": product,
		"qty": qty,
		"posting_datetime": posting_dt,
		"notes": notes,
	}


def _load_batch_production_target(outlet: str, product_id: str) -> tuple:
	prod = frappe.db.get_value(
		"POS 2 Product",
		product_id,
		["name", "outlet", "product_name", "track_stock", "is_active", "component_mode"],
		as_dict=True,
	)
	if not prod:
		frappe.throw(f"Produk '{product_id}' tidak ditemukan.", frappe.DoesNotExistError)
	if prod.outlet != outlet:
		frappe.throw(f"Produk '{product_id}' bukan milik outlet {outlet}.", frappe.PermissionError)
	if not cint(prod.is_active):
		frappe.throw(f"Produk '{prod.product_name}' sudah tidak aktif.", frappe.ValidationError)
	if not cint(prod.track_stock):
		frappe.throw(
			f"Produk '{prod.product_name}' tidak mengaktifkan pelacakan stok.",
			frappe.ValidationError,
		)
	if ((prod.component_mode or "Auto").strip() or "Auto") != "Batch":
		frappe.throw(
			f"Produk '{prod.product_name}' tidak menggunakan mode Masak / Produksi Dulu (Batch).",
			frappe.ValidationError,
		)
	comp_map = load_product_components(outlet, [prod.name], auto_only=False)
	comp_rows = comp_map.get(prod.name) or []
	if not comp_rows:
		frappe.throw(
			f"Produk '{prod.product_name}' belum memiliki komposisi bahan baku.",
			frappe.ValidationError,
		)
	for comp in comp_rows:
		if not cint(comp.get("is_active")):
			frappe.throw(
				f"Bahan baku '{comp['ingredient_name']}' sudah tidak aktif.",
				frappe.ValidationError,
			)
	return prod, comp_rows


def _build_production_lines(
	*,
	output_doc,
	comp_rows: list[dict],
	output_qty: Decimal,
	product_state: dict[str, dict],
	allow_negative_stock: bool,
	notes: str,
) -> tuple[list[dict], list[dict], dict, Decimal]:
	child_items: list[dict] = []
	ing_movements: list[dict] = []
	total_material_cost = _ZERO
	note_text = _combine_notes(f"Masak / Produksi: {output_doc.product_name}", notes)

	for comp in comp_rows:
		ing_id = comp["ingredient"]
		state = product_state[ing_id]
		needed_qty = _validate_qty_precision(
			_validate_db_bounds(comp["qty"] * output_qty, f"Kebutuhan bahan {state['product_name']}"),
			f"Kebutuhan bahan {state['product_name']}",
		)
		if not allow_negative_stock and state["stock"] < needed_qty:
			frappe.throw(
				f"Stok bahan baku '{state['product_name']}' tidak cukup "
				f"(tersedia {float(state['stock']):g}, dibutuhkan {float(needed_qty):g}).",
				frappe.ValidationError,
			)
		unit_cost = state["hpp"]
		line_cost = _validate_db_bounds(
			_round_idr(needed_qty * unit_cost, f"Biaya bahan {state['product_name']}"),
			f"Biaya bahan {state['product_name']}",
		)
		total_material_cost = _validate_db_bounds(
			total_material_cost + line_cost, "Total biaya produksi"
		)
		qty_before = state["stock"]
		qty_after = _validate_db_bounds(qty_before - needed_qty, "Stok setelah produksi")
		state["stock"] = qty_after

		child_items.append(
			{
				"product": ing_id,
				"qty": float(-needed_qty),
				"system_qty": float(qty_before),
				"actual_qty": float(qty_after),
				"unit_cost": _money(unit_cost, "Biaya satuan bahan"),
				"total_cost": float(line_cost),
			}
		)
		ing_movements.append(
			{
				"product": ing_id,
				"qty_change": float(-needed_qty),
				"unit_cost": _money(unit_cost, "Biaya satuan bahan"),
				"notes": note_text,
			}
		)

	output_unit_cost = _validate_db_bounds(
		_round_idr(total_material_cost / output_qty, "HPP hasil produksi"),
		"HPP hasil produksi",
	)
	out_state = product_state[output_doc.name]
	out_before = out_state["stock"]
	out_after = _validate_db_bounds(out_before + output_qty, "Stok hasil produksi")
	child_items.append(
		{
			"product": output_doc.name,
			"qty": float(output_qty),
			"system_qty": float(out_before),
			"actual_qty": float(out_after),
			"unit_cost": _money(output_unit_cost, "HPP hasil produksi"),
			"total_cost": float(total_material_cost),
		}
	)
	output_movement = {
		"product": output_doc.name,
		"qty_change": float(output_qty),
		"unit_cost": _money(output_unit_cost, "HPP hasil produksi"),
		"notes": note_text,
	}
	return child_items, ing_movements, output_movement, total_material_cost


def _serialize_production_entries(outlet: str, rows: list) -> list[dict]:
	if not rows:
		return []
	entry_names = [row.name for row in rows]
	item_rows = frappe.get_all(
		"POS 2 Stock Entry Item",
		filters={"parent": ["in", entry_names], "parenttype": "POS 2 Stock Entry"},
		fields=["parent", "product", "qty", "unit_cost", "total_cost", "idx"],
		order_by="parent asc, idx asc",
		limit=0,
	)
	product_ids = list(
		dict.fromkeys(
			[row.output_product for row in rows if row.output_product]
			+ [item.product for item in item_rows if item.product]
		)
	)
	prod_meta: dict[str, dict] = {}
	unit_ids: list[str] = []
	if product_ids:
		prod_docs = frappe.get_all(
			"POS 2 Product",
			filters={"outlet": outlet, "name": ["in", product_ids]},
			fields=["name", "product_name", "unit"],
			limit=len(product_ids),
		)
		for p in prod_docs:
			prod_meta[p.name] = p
			if p.unit:
				unit_ids.append(p.unit)
	unit_names = _fetch_label_map("POS 2 Unit", outlet, unit_ids, "unit_name") if unit_ids else {}
	user_names = _fetch_user_full_names([row.created_by for row in rows])

	ingredients_by_entry: dict[str, list[dict]] = {}
	for item in item_rows:
		qty_change = _to_decimal(item.qty, "Perubahan qty")
		if qty_change >= _ZERO:
			continue
		p = prod_meta.get(item.product)
		ingredients_by_entry.setdefault(item.parent, []).append(
			{
				"product": item.product,
				"product_name": p.product_name if p else item.product,
				"unit_name": unit_names.get(p.unit, "") if (p and p.unit) else "",
				"qty_used": float(abs(qty_change)),
				"unit_cost": float(item.unit_cost or 0),
				"total_cost": float(item.total_cost or 0),
			}
		)

	result: list[dict] = []
	for row in rows:
		out_qty = _to_decimal(row.output_qty or 0, "Jumlah hasil produksi")
		total_amt = _to_decimal(row.total_amount or 0, "Total biaya produksi")
		unit_cost = (
			_round_idr(total_amt / out_qty, "HPP hasil produksi")
			if out_qty > _ZERO
			else _ZERO
		)
		out_meta = prod_meta.get(row.output_product)
		result.append(
			{
				"name": row.name,
				"entry_no": row.entry_no,
				"posting_datetime": row.posting_datetime,
				"output_product": row.output_product,
				"output_product_name": out_meta.product_name if out_meta else (row.output_product or ""),
				"output_unit_name": unit_names.get(out_meta.unit, "") if (out_meta and out_meta.unit) else "",
				"output_qty": float(out_qty),
				"unit_cost": float(unit_cost),
				"total_amount": float(total_amt),
				"notes": row.notes or "",
				"status": row.status or "Posted",
				"created_by": row.created_by,
				"created_by_name": user_names.get(row.created_by, row.created_by) if row.created_by else None,
				"ingredients": ingredients_by_entry.get(row.name, []),
			}
		)
	return result


def _parse_stock_entry_payload(payload: dict) -> dict:
	entry_type = require_str(payload.get("entry_type"), "Tipe transaksi stok")
	if entry_type not in ("Stock In", "Stock Out", "Adjustment"):
		frappe.throw(f"Tipe transaksi stok tidak valid: {entry_type}.", frappe.ValidationError)

	posting_dt = _parse_posting_datetime(payload.get("posting_datetime"))
	supplier = optional_str(payload.get("supplier"), "Supplier")
	reason = optional_str(payload.get("reason"), "Alasan") or ""
	notes = optional_str(payload.get("notes"), "Catatan") or ""
	raw_items = parse_list_arg(payload.get("items"), "Daftar item transaksi stok")
	if not raw_items:
		frappe.throw(_("Daftar item transaksi stok tidak boleh kosong."), frappe.ValidationError)

	items: list[dict] = []
	for idx, raw in enumerate(raw_items, start=1):
		if not isinstance(raw, dict):
			frappe.throw(
				_("Baris item ke-{0} harus berupa objek JSON.").format(idx),
				frappe.ValidationError,
			)
		product = require_str(raw.get("product"), f"Produk pada baris ke-{idx}")
		if entry_type == "Stock In":
			qty = _parse_qty_decimal(raw.get("qty"), f"Qty baris ke-{idx}", allow_zero=False)
			unit_cost = _parse_non_negative_decimal(raw.get("unit_cost"), f"Biaya satuan baris ke-{idx}")
			_validate_db_bounds(unit_cost, f"Biaya satuan baris ke-{idx}")
			items.append({"product": product, "qty": qty, "unit_cost": unit_cost})
		elif entry_type == "Stock Out":
			qty = _parse_qty_decimal(raw.get("qty"), f"Qty baris ke-{idx}", allow_zero=False)
			items.append({"product": product, "qty": qty})
		else:
			actual_qty = _parse_qty_decimal(raw.get("actual_qty"), f"Qty fisik baris ke-{idx}", allow_zero=True)
			items.append({"product": product, "actual_qty": actual_qty})

	return {
		"entry_type": entry_type,
		"supplier": supplier,
		"posting_datetime": posting_dt,
		"reason": reason,
		"notes": notes,
		"items": items,
	}


def _resolve_and_validate_entry_products(outlet: str, entry_type: str, items: list[dict]) -> list[dict]:
	raw_names = sorted({row["product"] for row in items})
	existing = frappe.get_all(
		"POS 2 Product",
		filters={"name": ["in", raw_names]},
		fields=["name", "outlet", "product_name", "track_stock"],
		limit=len(raw_names),
	)
	by_key = {row.name.lower(): row for row in existing}
	comp_map = (
		load_product_components(outlet, [row.name for row in existing], auto_only=True)
		if is_production_bom_enabled(outlet)
		else {}
	)
	seen_canonical: set[str] = set()
	resolved: list[dict] = []

	for row in items:
		product_row = by_key.get(row["product"].lower())
		if not product_row:
			frappe.throw(f"Produk '{row['product']}' tidak ditemukan.", frappe.DoesNotExistError)
		if product_row.outlet != outlet:
			frappe.throw(
				f"Produk '{product_row.name}' bukan milik outlet {outlet}.",
				frappe.PermissionError,
			)
		if product_row.name in comp_map:
			frappe.throw(
				f"Produk '{product_row.product_name}' menggunakan pemotongan stok otomatis dari bahan baku. "
				"Lakukan penyesuaian stok pada produk bahan bakunya.",
				frappe.ValidationError,
			)
		if not cint(product_row.track_stock):
			frappe.throw(
				f"Produk '{product_row.product_name}' tidak mengaktifkan pelacakan stok.",
				frappe.ValidationError,
			)
		if entry_type == "Adjustment" and product_row.name in seen_canonical:
			frappe.throw(
				f"Produk '{product_row.product_name}' tidak boleh duplikat dalam satu penyesuaian stok.",
				frappe.ValidationError,
			)
		seen_canonical.add(product_row.name)
		resolved.append({**row, "product": product_row.name})
	return resolved


def _lock_tracked_products(outlet: str, product_ids: list[str]) -> dict[str, dict]:
	state: dict[str, dict] = {}
	# Sorted distinct lock order matches inventory_engine to avoid deadlocks.
	for product_id in sorted(set(product_ids)):
		rows = frappe.db.sql(
			"SELECT name, outlet, product_name, track_stock, current_stock, hpp "
			"FROM `tabPOS 2 Product` WHERE name = %s FOR UPDATE",
			(product_id,),
			as_dict=True,
		)
		if not rows:
			frappe.throw(f"Produk '{product_id}' tidak ditemukan.", frappe.DoesNotExistError)
		row = rows[0]
		if row.outlet != outlet:
			frappe.throw(f"Produk '{product_id}' bukan milik outlet {outlet}.", frappe.PermissionError)
		if not cint(row.track_stock):
			frappe.throw(
				f"Produk '{row.product_name}' tidak mengaktifkan pelacakan stok.",
				frappe.ValidationError,
			)
		state[product_id] = {
			"product_name": row.product_name,
			"stock": _to_decimal(row.current_stock, "Stok saat ini"),
			"hpp": _to_decimal(row.hpp, "HPP saat ini"),
		}
	return state


def _build_entry_lines_and_movements(
	entry_type: str,
	items: list[dict],
	product_state: dict[str, dict],
	*,
	movement_notes: str,
) -> tuple[list[dict], list[dict], Decimal]:
	child_items: list[dict] = []
	movements: list[dict] = []
	total_amount = _ZERO
	running_stock = {pid: state["stock"] for pid, state in product_state.items()}

	for idx, row in enumerate(items, start=1):
		pid = row["product"]
		current_hpp = product_state[pid]["hpp"]

		if entry_type == "Stock In":
			qty = row["qty"]
			unit_cost = row["unit_cost"]
			running_stock[pid] = _validate_db_bounds(running_stock[pid] + qty, f"Stok akhir baris ke-{idx}")
			total_cost = _validate_db_bounds(
				_round_idr(qty * unit_cost, f"Total biaya baris ke-{idx}"),
				f"Total biaya baris ke-{idx}",
			)
			child_items.append(
				{
					"product": pid,
					"qty": float(qty),
					"system_qty": 0.0,
					"actual_qty": 0.0,
					"unit_cost": float(unit_cost),
					"total_cost": float(total_cost),
				}
			)
			movements.append(
				{"product": pid, "qty_change": qty, "unit_cost": unit_cost, "notes": movement_notes}
			)
		elif entry_type == "Stock Out":
			qty = row["qty"]
			running_stock[pid] = _validate_db_bounds(running_stock[pid] - qty, f"Stok akhir baris ke-{idx}")
			total_cost = _validate_db_bounds(
				_round_idr(qty * current_hpp, f"Total biaya baris ke-{idx}"),
				f"Total biaya baris ke-{idx}",
			)
			child_items.append(
				{
					"product": pid,
					"qty": float(-qty),
					"system_qty": 0.0,
					"actual_qty": 0.0,
					"unit_cost": float(current_hpp),
					"total_cost": float(total_cost),
				}
			)
			movements.append(
				{"product": pid, "qty_change": -qty, "unit_cost": current_hpp, "notes": movement_notes}
			)
		else:
			system_qty = product_state[pid]["stock"]
			actual_qty = row["actual_qty"]
			delta = _validate_db_bounds(actual_qty - system_qty, f"Selisih stok baris ke-{idx}")
			_validate_qty_precision(delta, f"Selisih stok baris ke-{idx}")
			total_cost = _validate_db_bounds(
				_round_idr(abs(delta) * current_hpp, f"Total biaya baris ke-{idx}"),
				f"Total biaya baris ke-{idx}",
			)
			child_items.append(
				{
					"product": pid,
					"qty": float(delta),
					"system_qty": float(system_qty),
					"actual_qty": float(actual_qty),
					"unit_cost": float(current_hpp),
					"total_cost": float(total_cost),
				}
			)
			if delta != _ZERO:
				movements.append(
					{"product": pid, "qty_change": delta, "unit_cost": current_hpp, "notes": movement_notes}
				)

		total_amount = _validate_db_bounds(total_amount + total_cost, "Total nilai transaksi stok")

	return child_items, movements, _validate_db_bounds(
		_round_idr(total_amount, "Total nilai transaksi stok"),
		"Total nilai transaksi stok",
	)


def _serialize_stock_entry(entry_doc) -> dict:
	rows = entry_doc.items or []
	product_ids = list(dict.fromkeys(row.product for row in rows if row.product))
	products_by_id: dict[str, dict] = {}
	if product_ids:
		product_rows = frappe.get_all(
			"POS 2 Product",
			filters={"name": ["in", product_ids]},
			fields=["name", "product_name", "unit"],
			limit=len(product_ids),
		)
		products_by_id = {row.name: row for row in product_rows}
	unit_names = _fetch_label_map(
		"POS 2 Unit", entry_doc.outlet, [row.unit for row in products_by_id.values()], "unit_name"
	)
	user_names = _fetch_user_full_names([entry_doc.created_by, entry_doc.modified_by])
	supplier_names = _fetch_supplier_names([entry_doc.get("supplier")])

	data = _serialize_entry_header(entry_doc, user_names, len(rows), supplier_names=supplier_names)
	serialized_items = []
	for row in rows:
		product_meta = products_by_id.get(row.product)
		unit_id = product_meta.unit if product_meta else None
		serialized_items.append(
			{
				"name": row.name,
				"product": row.product,
				"product_name": product_meta.product_name if product_meta else row.product,
				"unit_name": unit_names.get(unit_id, unit_id) if unit_id else None,
				"qty": float(_to_decimal(row.qty, "Qty")),
				"system_qty": float(_to_decimal(row.system_qty, "Stok sistem")),
				"actual_qty": float(_to_decimal(row.actual_qty, "Stok fisik")),
				"unit_cost": _money(_to_decimal(row.unit_cost, "Biaya satuan"), "Biaya satuan"),
				"total_cost": float(_round_idr(_to_decimal(row.total_cost, "Total biaya"), "Total biaya")),
			}
		)
	data["items"] = serialized_items
	return data


def _serialize_entry_header(
	row,
	user_names: dict[str, str],
	item_count: int,
	*,
	supplier_names: dict[str, str] | None = None,
	items_preview: list[dict] | None = None,
) -> dict:
	data = {field: row.get(field) for field in ENTRY_HEADER_FIELDS}
	data["supplier"] = data.get("supplier") or None
	data["supplier_name"] = (
		(supplier_names or {}).get(data["supplier"], data["supplier"]) if data["supplier"] else None
	)
	data["reason"] = data["reason"] or ""
	data["notes"] = data["notes"] or ""
	data["total_amount"] = float(
		_round_idr(_to_decimal(data["total_amount"], "Total nilai transaksi stok"), "Total nilai transaksi stok")
	)
	data["created_by_name"] = (
		user_names.get(data["created_by"], data["created_by"]) if data["created_by"] else None
	)
	data["modified_by_name"] = (
		user_names.get(data["modified_by"], data["modified_by"]) if data["modified_by"] else None
	)
	data["item_count"] = item_count
	if items_preview is not None:
		data["items_preview"] = items_preview
	return data


def _fetch_supplier_names(supplier_ids: list[str | None]) -> dict[str, str]:
	clean = sorted({s for s in supplier_ids if s})
	if not clean:
		return {}
	rows = frappe.get_all(
		"POS 2 Supplier",
		filters={"name": ["in", clean]},
		fields=["name", "supplier_name"],
		limit=len(clean),
	)
	return {row.name: row.supplier_name for row in rows}


def _fetch_entry_item_previews(outlet: str, entry_names: list[str]) -> dict[str, list[dict]]:
	if not entry_names:
		return {}
	item_rows = frappe.get_all(
		"POS 2 Stock Entry Item",
		filters={"parent": ["in", entry_names], "parenttype": "POS 2 Stock Entry", "parentfield": "items"},
		fields=["parent", "product", "qty", "unit_cost", "total_cost", "idx"],
		order_by="parent asc, idx asc",
		limit=0,
	)
	product_ids = list({r.product for r in item_rows if r.product})
	prod_map: dict[str, dict] = {}
	if product_ids:
		for p in frappe.get_all(
			"POS 2 Product",
			filters={"outlet": outlet, "name": ["in", product_ids]},
			fields=["name", "product_name", "unit"],
			limit=len(product_ids),
		):
			prod_map[p.name] = p
	unit_names = _fetch_label_map("POS 2 Unit", outlet, [p.unit for p in prod_map.values()], "unit_name")
	grouped: dict[str, list[dict]] = {}
	for row in item_rows:
		meta = prod_map.get(row.product)
		grouped.setdefault(row.parent, []).append(
			{
				"product": row.product,
				"product_name": meta.product_name if meta else row.product,
				"unit_name": unit_names.get(meta.unit, "") if (meta and meta.unit) else "",
				"qty": float(_to_decimal(row.qty, "Qty")),
				"unit_cost": _money(_to_decimal(row.unit_cost, "Biaya satuan"), "Biaya satuan"),
				"total_cost": float(_round_idr(_to_decimal(row.total_cost, "Total biaya"), "Total biaya")),
			}
		)
	return grouped


def _resolve_ledger_voucher_displays(clean_outlet: str, rows: list) -> dict[tuple[str, str], str]:
	voucher_field_map = {
		"POS 2 Order": "order_no",
		"POS 2 Stock Entry": "entry_no",
		"POS 2 Purchase Receipt": "receipt_no",
		"POS 2 Stock Opname": "opname_no",
	}
	by_type: dict[str, list[str]] = defaultdict(list)
	for row in rows:
		vtype = row.voucher_type or ""
		vno = row.voucher_no or ""
		if vtype in voucher_field_map and vno:
			by_type[vtype].append(vno)

	resolved: dict[tuple[str, str], str] = {}
	for vtype, ids in by_type.items():
		unique_ids = list(dict.fromkeys(ids))
		field = voucher_field_map[vtype]
		label_map = _fetch_label_map(vtype, clean_outlet, unique_ids, field)
		for doc_id, label in label_map.items():
			if label:
				resolved[(vtype, doc_id)] = label
	return resolved


def _serialize_ledger_row(
	row,
	products_by_id: dict[str, dict],
	unit_names: dict[str, str],
	user_names: dict[str, str],
	voucher_displays: dict[tuple[str, str], str] | None = None,
) -> dict:
	product_meta = products_by_id.get(row.product)
	unit_id = product_meta.unit if product_meta else None
	display_map = voucher_displays or {}
	voucher_display = display_map.get((row.voucher_type or "", row.voucher_no or "")) or row.voucher_no
	return {
		"name": row.name,
		"outlet": row.outlet,
		"product": row.product,
		"product_name": product_meta.product_name if product_meta else row.product,
		"unit_name": unit_names.get(unit_id, unit_id) if unit_id else None,
		"posting_datetime": row.posting_datetime,
		"voucher_type": row.voucher_type,
		"voucher_no": row.voucher_no,
		"voucher_display": voucher_display,
		"qty_change": float(_to_decimal(row.qty_change, "Perubahan qty")),
		"balance_after": float(_to_decimal(row.balance_after, "Saldo akhir")),
		"unit_cost": _money(_to_decimal(row.unit_cost, "Biaya satuan"), "Biaya satuan"),
		"hpp_after": _money(_to_decimal(row.hpp_after, "HPP akhir"), "HPP akhir"),
		"notes": row.notes or "",
		"created_by": row.created_by,
		"created_by_name": user_names.get(row.created_by, row.created_by) if row.created_by else None,
		"creation": row.creation,
		"modified": row.modified,
		"modified_by": row.modified_by,
		"modified_by_name": user_names.get(row.modified_by, row.modified_by) if row.modified_by else None,
	}


def _serialize_hpp_history_row(row, product_names: dict[str, str], user_names: dict[str, str]) -> dict:
	return {
		"name": row.name,
		"outlet": row.outlet,
		"product": row.product,
		"product_name": product_names.get(row.product, row.product),
		"old_hpp": _money(_to_decimal(row.old_hpp, "HPP lama"), "HPP lama"),
		"new_hpp": _money(_to_decimal(row.new_hpp, "HPP baru"), "HPP baru"),
		"source": row.source,
		"reference_doctype": row.reference_doctype or "",
		"reference_name": row.reference_name or "",
		"changed_at": row.changed_at,
		"changed_by": row.changed_by,
		"changed_by_name": user_names.get(row.changed_by, row.changed_by) if row.changed_by else None,
		"notes": row.notes or "",
	}


def _require_outlet_with_role(outlet: str, min_role: str) -> tuple[str, dict]:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	# Check access before querying so foreign users cannot probe nonexistent outlets.
	access = require_outlet_access(clean_outlet, min_role=min_role)
	canonical = frappe.db.get_value("POS 2 Outlet", clean_outlet, "name")
	if not canonical:
		frappe.throw(_("Outlet '{0}' tidak ditemukan.").format(clean_outlet), frappe.DoesNotExistError)
	if canonical != clean_outlet:
		access = require_outlet_access(canonical, min_role=min_role)
	return canonical, access


def _require_outlet_with_capability(outlet: str, capability: str) -> tuple[str, dict]:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_capability(clean_outlet, capability)
	canonical = frappe.db.get_value("POS 2 Outlet", clean_outlet, "name")
	if not canonical:
		frappe.throw(_("Outlet '{0}' tidak ditemukan.").format(clean_outlet), frappe.DoesNotExistError)
	if canonical != clean_outlet:
		access = require_capability(canonical, capability)
	return canonical, access


def _require_manager_outlet(outlet: str) -> str:
	canonical, _ = _require_outlet_with_capability(outlet, "can_manage_inventory")
	return canonical


def _validate_optional_outlet_product(outlet: str, product: str | None) -> str | None:
	clean_product = optional_str(product, "Produk")
	if not clean_product:
		return None
	row = frappe.db.get_value("POS 2 Product", clean_product, ["name", "outlet"], as_dict=True)
	if not row:
		frappe.throw(f"Produk '{clean_product}' tidak ditemukan.", frappe.DoesNotExistError)
	if row.outlet != outlet:
		frappe.throw(f"Produk '{row.name}' bukan milik outlet {outlet}.", frappe.PermissionError)
	return row.name


def _fetch_label_map(doctype: str, outlet: str, names: list[str | None], label_field: str) -> dict[str, str]:
	unique_names = list(dict.fromkeys(name for name in names if name))
	if not unique_names:
		return {}
	rows = frappe.get_all(
		doctype,
		filters={"outlet": outlet, "name": ["in", unique_names]},
		fields=["name", label_field],
		limit=len(unique_names),
	)
	return {row.name: row.get(label_field) or row.name for row in rows}


def _fetch_entry_item_counts(entry_names: list[str]) -> dict[str, int]:
	if not entry_names:
		return {}
	placeholders = ", ".join(["%s"] * len(entry_names))
	rows = frappe.db.sql(
		f"SELECT parent, COUNT(*) AS item_count FROM `tabPOS 2 Stock Entry Item` "
		f"WHERE parenttype = 'POS 2 Stock Entry' AND parentfield = 'items' "
		f"AND parent IN ({placeholders}) GROUP BY parent",
		tuple(entry_names),
		as_dict=True,
	)
	return {row.parent: int(row.item_count) for row in rows}


def _apply_datetime_range(query, column, parsed_from, parsed_to):
	if parsed_from:
		query = query.where(column >= f"{parsed_from.isoformat()} 00:00:00")
	if parsed_to:
		# Inclusive microsecond upper bound avoids date.max overflow on 9999-12-31.
		query = query.where(column <= f"{parsed_to.isoformat()} 23:59:59.999999")
	return query


def _parse_posting_datetime(value):
	cleaned = optional_str(value, "Waktu posting")
	if not cleaned:
		return now_datetime()
	if not _ISO_DATETIME_RE.fullmatch(cleaned):
		frappe.throw("Waktu posting harus berformat lokal YYYY-MM-DD HH:MM:SS.", frappe.ValidationError)
	try:
		parsed = get_datetime(cleaned)
	except Exception:
		frappe.throw("Waktu posting tidak valid.", frappe.ValidationError)
	if not parsed or getattr(parsed, "tzinfo", None) is not None:
		frappe.throw("Waktu posting harus berformat lokal YYYY-MM-DD HH:MM:SS.", frappe.ValidationError)
	return parsed


def _parse_low_stock_threshold(value) -> Decimal:
	if value is None or (isinstance(value, str) and not value.strip()):
		return _DEFAULT_LOW_STOCK_THRESHOLD
	parsed = _parse_non_negative_decimal(value, "Batas stok menipis")
	return _validate_db_bounds(parsed, "Batas stok menipis")


def _parse_qty_decimal(value, label: str, *, allow_zero: bool) -> Decimal:
	parsed = _parse_non_negative_decimal(value, label)
	if not allow_zero and parsed <= _ZERO:
		frappe.throw(f"{label} harus lebih besar dari 0.", frappe.ValidationError)
	_validate_db_bounds(parsed, label)
	_validate_qty_precision(parsed, label)
	return parsed


def _parse_non_negative_decimal(value, label: str) -> Decimal:
	parse_float(value, label)
	raw = value.strip() if isinstance(value, str) else value
	parsed = _to_decimal(raw, label)
	if parsed < _ZERO:
		frappe.throw(f"{label} tidak boleh bernilai negatif.", frappe.ValidationError)
	return parsed


def _validate_qty_precision(value: Decimal, label: str) -> Decimal:
	if value == _ZERO:
		return value
	if abs(value) < _MIN_QTY:
		frappe.throw(f"{label} terlalu kecil (minimum 0.000000001).", frappe.ValidationError)
	exponent = value.normalize().as_tuple().exponent
	if isinstance(exponent, int) and exponent < -9:
		frappe.throw(f"{label} maksimal memiliki 9 angka di belakang koma.", frappe.ValidationError)
	return value


def _combine_notes(reason: str, notes: str) -> str:
	if reason and notes:
		return f"{reason}: {notes}"
	return notes or reason
