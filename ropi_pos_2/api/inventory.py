import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import frappe
from frappe.query_builder import Order
from frappe.utils import cint, get_datetime, getdate, now_datetime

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
from ropi_pos_2.ropi_pos_2.doctype.pos_2_hpp_history.pos_2_hpp_history import VALID_HPP_SOURCES
from ropi_pos_2.ropi_pos_2.doctype.pos_2_stock_entry.pos_2_stock_entry import (
	VALID_STOCK_ENTRY_STATUSES,
	VALID_STOCK_ENTRY_TYPES,
)
from ropi_pos_2.ropi_pos_2.doctype.pos_2_stock_ledger.pos_2_stock_ledger import (
	VALID_STOCK_VOUCHER_TYPES,
)
from ropi_pos_2.security import ROLE_MANAGER, require_outlet_access
from ropi_pos_2.validation import normalize_code

BALANCE_PRODUCT_FIELDS = (
	"name",
	"product_name",
	"sku",
	"barcode",
	"category",
	"unit",
	"price",
	"hpp",
	"track_stock",
	"current_stock",
	"is_active",
)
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
)
ENTRY_HEADER_FIELDS = (
	"name",
	"entry_no",
	"outlet",
	"entry_type",
	"posting_datetime",
	"reason",
	"notes",
	"status",
	"total_amount",
	"created_by",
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
	clean_outlet = _require_manager_outlet(outlet)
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
	return _build_stock_balance_response(rows, category_names, unit_names, threshold)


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

	product_names = _fetch_label_map("POS 2 Product", clean_outlet, [row.product for row in rows], "product_name")
	user_names = _fetch_user_full_names([row.created_by for row in rows])
	return [_serialize_ledger_row(row, product_names, user_names) for row in rows]


@frappe.whitelist(methods=["GET", "POST"])
def list_stock_entries(
	outlet: str,
	entry_type: str | None = None,
	status: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
	limit: bool | int | str = 50,
) -> list:
	clean_outlet = _require_manager_outlet(outlet)
	clean_entry_type = optional_str(entry_type, "Tipe transaksi stok")
	if clean_entry_type and clean_entry_type not in VALID_STOCK_ENTRY_TYPES:
		frappe.throw(f"Tipe transaksi stok tidak valid: {clean_entry_type}.", frappe.ValidationError)
	clean_status = optional_str(status, "Status transaksi stok")
	if clean_status and clean_status not in VALID_STOCK_ENTRY_STATUSES:
		frappe.throw(f"Status transaksi stok tidak valid: {clean_status}.", frappe.ValidationError)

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
	query = _apply_datetime_range(query, table.posting_datetime, parsed_from, parsed_to)
	rows = (
		query.orderby(table.posting_datetime, order=Order.desc)
		.orderby(table.creation, order=Order.desc)
		.orderby(table.name, order=Order.desc)
		.limit(clamped_limit)
		.run(as_dict=True)
	)

	user_names = _fetch_user_full_names([row.created_by for row in rows])
	item_counts = _fetch_entry_item_counts([row.name for row in rows])
	return [_serialize_entry_header(row, user_names, item_counts.get(row.name, 0)) for row in rows]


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
			frappe.throw(f"Outlet '{clean_outlet}' tidak ditemukan.", frappe.DoesNotExistError)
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
def get_hpp_history(
	outlet: str,
	product: str | None = None,
	source: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
	limit: bool | int | str = 100,
) -> list:
	clean_outlet = _require_manager_outlet(outlet)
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


def _build_stock_balance_response(
	rows: list,
	category_names: dict[str, str],
	unit_names: dict[str, str],
	threshold: Decimal,
) -> dict:
	items: list[dict] = []
	tracked_count = 0
	out_of_stock_count = 0
	low_stock_count = 0
	total_stock_value = _ZERO

	for row in rows:
		is_tracked = bool(cint(row.track_stock))
		current_stock = _to_decimal(row.current_stock, "Stok saat ini")
		hpp = _to_decimal(row.hpp, "HPP")
		price = _to_decimal(row.price, "Harga jual")
		is_out_of_stock = is_tracked and current_stock <= _ZERO
		is_low_stock = is_tracked and _ZERO < current_stock <= threshold
		stock_value = (
			_round_idr(current_stock * hpp, "Nilai stok")
			if (is_tracked and current_stock > _ZERO)
			else _ZERO
		)

		if is_tracked:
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
				"price": _money(price, "Harga jual"),
				"hpp": _money(hpp, "HPP"),
				"track_stock": 1 if is_tracked else 0,
				"current_stock": float(current_stock),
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


def _parse_stock_entry_payload(payload: dict) -> dict:
	entry_type = require_str(payload.get("entry_type"), "Tipe transaksi stok")
	if entry_type not in VALID_STOCK_ENTRY_TYPES:
		frappe.throw(f"Tipe transaksi stok tidak valid: {entry_type}.", frappe.ValidationError)

	posting_dt = _parse_posting_datetime(payload.get("posting_datetime"))
	reason = optional_str(payload.get("reason"), "Alasan") or ""
	notes = optional_str(payload.get("notes"), "Catatan") or ""
	raw_items = parse_list_arg(payload.get("items"), "Daftar item transaksi stok")
	if not raw_items:
		frappe.throw("Daftar item transaksi stok tidak boleh kosong.", frappe.ValidationError)

	items: list[dict] = []
	for idx, raw in enumerate(raw_items, start=1):
		if not isinstance(raw, dict):
			frappe.throw(f"Baris item ke-{idx} harus berupa objek JSON.", frappe.ValidationError)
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
	user_names = _fetch_user_full_names([entry_doc.created_by])

	data = _serialize_entry_header(entry_doc, user_names, len(rows))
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


def _serialize_entry_header(row, user_names: dict[str, str], item_count: int) -> dict:
	data = {field: row.get(field) for field in ENTRY_HEADER_FIELDS}
	data["reason"] = data["reason"] or ""
	data["notes"] = data["notes"] or ""
	data["total_amount"] = float(
		_round_idr(_to_decimal(data["total_amount"], "Total nilai transaksi stok"), "Total nilai transaksi stok")
	)
	data["created_by_name"] = (
		user_names.get(data["created_by"], data["created_by"]) if data["created_by"] else None
	)
	data["item_count"] = item_count
	return data


def _serialize_ledger_row(row, product_names: dict[str, str], user_names: dict[str, str]) -> dict:
	return {
		"name": row.name,
		"outlet": row.outlet,
		"product": row.product,
		"product_name": product_names.get(row.product, row.product),
		"posting_datetime": row.posting_datetime,
		"voucher_type": row.voucher_type,
		"voucher_no": row.voucher_no,
		"qty_change": float(_to_decimal(row.qty_change, "Perubahan qty")),
		"balance_after": float(_to_decimal(row.balance_after, "Saldo akhir")),
		"unit_cost": _money(_to_decimal(row.unit_cost, "Biaya satuan"), "Biaya satuan"),
		"hpp_after": _money(_to_decimal(row.hpp_after, "HPP akhir"), "HPP akhir"),
		"notes": row.notes or "",
		"created_by": row.created_by,
		"created_by_name": user_names.get(row.created_by, row.created_by) if row.created_by else None,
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


def _require_manager_outlet(outlet: str) -> str:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	# Check access before querying so foreign managers cannot probe nonexistent outlets.
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
	canonical = frappe.db.get_value("POS 2 Outlet", clean_outlet, "name")
	if not canonical:
		frappe.throw(f"Outlet '{clean_outlet}' tidak ditemukan.", frappe.DoesNotExistError)
	if canonical != clean_outlet:
		require_outlet_access(canonical, min_role=ROLE_MANAGER)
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


def _fetch_user_full_names(users: list[str | None]) -> dict[str, str]:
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


def _parse_date_range(date_from: str | None, date_to: str | None):
	parsed_from = _parse_optional_date(date_from, "Tanggal mulai")
	parsed_to = _parse_optional_date(date_to, "Tanggal berakhir")
	if parsed_from and parsed_to and parsed_to < parsed_from:
		frappe.throw(
			"Tanggal berakhir tidak boleh lebih awal dari tanggal mulai.",
			frappe.ValidationError,
		)
	return parsed_from, parsed_to


def _parse_optional_date(value: str | None, field_label: str):
	cleaned = optional_str(value, field_label)
	if not cleaned:
		return None
	if not _ISO_DATE_RE.fullmatch(cleaned):
		frappe.throw(f"{field_label} harus berformat YYYY-MM-DD.", frappe.ValidationError)
	try:
		parsed = getdate(cleaned)
	except Exception:
		frappe.throw(f"{field_label} tidak valid.", frappe.ValidationError)
	if not parsed:
		frappe.throw(f"{field_label} tidak valid.", frappe.ValidationError)
	return parsed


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


def _validate_db_bounds(value: Decimal, label: str = "Nominal") -> Decimal:
	if not value.is_finite() or abs(value) > _MAX_DB_DECIMAL:
		frappe.throw(f"{label} melebihi batas maksimum penyimpanan yang diizinkan.", frappe.ValidationError)
	return value


def _validate_decimal_bounds(value: Decimal, label: str = "Nominal") -> Decimal:
	if not value.is_finite() or abs(value) > _MAX_ABS_DECIMAL:
		frappe.throw(f"{label} melebihi batas maksimum yang diizinkan.", frappe.ValidationError)
	return value


def _to_decimal(value, label: str = "Nominal") -> Decimal:
	if isinstance(value, bool):
		frappe.throw(f"{label} tidak valid.", frappe.ValidationError)
	if isinstance(value, Decimal):
		return _validate_decimal_bounds(value, label)
	try:
		parsed = Decimal(str(0 if (value is None or value == "") else value))
	except (InvalidOperation, OverflowError, ValueError):
		frappe.throw(f"{label} tidak valid.", frappe.ValidationError)
	return _validate_decimal_bounds(parsed, label)


def _round_idr(value: Decimal, label: str = "Nominal") -> Decimal:
	_validate_decimal_bounds(value, label)
	try:
		return value.quantize(_ONE, rounding=ROUND_HALF_UP)
	except (InvalidOperation, OverflowError, ValueError):
		frappe.throw(f"{label} tidak valid atau terlalu besar.", frappe.ValidationError)


def _money(value: Decimal, label: str = "Nominal") -> float:
	_validate_decimal_bounds(value, label)
	try:
		return float(value.quantize(_CENT, rounding=ROUND_HALF_UP))
	except (InvalidOperation, OverflowError, ValueError):
		frappe.throw(f"{label} tidak valid atau terlalu besar.", frappe.ValidationError)


def _combine_notes(reason: str, notes: str) -> str:
	if reason and notes:
		return f"{reason}: {notes}"
	return notes or reason


def _escape_like(value: str) -> str:
	return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
