import hmac
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import frappe
from frappe.query_builder import Order
from frappe.utils import cint, get_datetime, getdate, now_datetime, today

from ropi_pos_2 import hq_bridge
from ropi_pos_2.api.catalog import (
	LIST_LIMIT,
	_apply_common_flags,
	_apply_optional_text,
	_apply_required_name,
	_escape_like,
	_get_or_new_doc,
	_parse_flag,
	_require_scoped_record,
	ensure_outlet_unit,
)
from ropi_pos_2.api.common import (
	delete_or_archive,
	is_inventory_enabled,
	next_document_number,
	optional_str,
	parse_dict_arg,
	parse_flag,
	parse_float,
	parse_list_arg,
	parse_optional_int,
	reattach_outlet_file,
	require_inventory_enabled,
	require_str,
	validate_outlet_media_url,
)
from ropi_pos_2.hq_bridge import (
	ALLOWED_BRIDGE_MODES,
	HQBridgeError,
	cancel_purchase_order_in_hq,
	pull_purchase_order_hq_status,
	revise_purchase_order_in_hq,
	scrub_hq_error,
	sync_purchase_order_to_hq,
)
from ropi_pos_2.inventory_engine import apply_stock_movements
from ropi_pos_2.ropi_pos_2.doctype.pos_2_purchase_order.pos_2_purchase_order import (
	VALID_PAYMENT_STATUSES,
	VALID_PO_STATUSES,
)
from ropi_pos_2.security import ROLE_MANAGER, require_global_admin, require_outlet_access
from ropi_pos_2.suppliers import (
	get_allowed_global_supplier_names,
	get_supplier_allowed_outlets_map,
	is_supplier_allowed_for_outlet,
)
from ropi_pos_2.validation import normalize_code

SUPPLIER_FIELDS = (
	"name",
	"outlet",
	"is_global",
	"supplier_name",
	"phone",
	"address",
	"notes",
	"is_hq_supplier",
	"is_active",
)
PO_HEADER_FIELDS = (
	"name",
	"po_no",
	"outlet",
	"supplier",
	"order_date",
	"expected_date",
	"status",
	"receipt_status",
	"payment_status",
	"grand_total",
	"paid_amount",
	"outstanding_amount",
	"shortage_closed",
	"shortage_close_reason",
	"shortage_closed_by",
	"shortage_closed_at",
	"notes",
	"is_hq_order",
	"hq_warehouse",
	"hq_sync_status",
	"hq_sales_order",
	"hq_so_status",
	"hq_delivery_status",
	"hq_invoice_status",
	"hq_last_synced_at",
	"hq_sync_error",
	"created_by",
)
RECEIPT_HEADER_FIELDS = (
	"name",
	"receipt_no",
	"outlet",
	"supplier",
	"purchase_order",
	"receipt_date",
	"status",
	"payment_status",
	"grand_total",
	"paid_amount",
	"outstanding_amount",
	"proof_file",
	"skip_stock_update",
	"notes",
	"created_by",
)
PAYMENT_FIELDS = (
	"name",
	"payment_no",
	"outlet",
	"supplier",
	"purchase_order",
	"purchase_receipt",
	"payment_date",
	"amount",
	"payment_method_name",
	"reference_no",
	"proof_file",
	"notes",
	"created_by",
)

_LOCKED_PO_COLUMNS = (
	*PO_HEADER_FIELDS,
	"creation",
	"modified",
	"owner",
)
_LOCKED_PO_ITEM_COLUMNS = (
	"name",
	"parent",
	"parenttype",
	"parentfield",
	"idx",
	"product",
	"item_name_snapshot",
	"hq_item_code",
	"qty",
	"received_qty",
	"unit_cost",
	"line_total",
)
_LOCKED_RECEIPT_COLUMNS = (
	*RECEIPT_HEADER_FIELDS,
	"creation",
	"modified",
	"owner",
)

_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_ZERO = Decimal("0")
_ONE = Decimal("1")
_MIN_QTY = Decimal("0.000000001")
_QTY_QUANT = Decimal("0.000000001")
_MAX_ABS_DECIMAL = Decimal("1e18")
# Cap below 1e12 so float64 values never round up to decimal(21,9) overflow.
_MAX_DB_DECIMAL = Decimal("999999999999")


@frappe.whitelist(methods=["GET", "POST"])
def list_suppliers(
	outlet: str,
	search: str | None = None,
	include_inactive: int = 0,
	include_all_global: int = 0,
) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	access = require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
	is_admin = bool(access and access.get("is_global_admin"))
	show_inactive = bool(_parse_flag(include_inactive, "Tampilkan nonaktif"))
	show_all_global = is_admin and bool(_parse_flag(include_all_global, "Tampilkan semua supplier global"))
	clean_search = (search or "").strip()

	local_rows = _query_suppliers(
		is_global=0,
		outlet=clean_outlet,
		allowed_names=None,
		search=clean_search,
		show_inactive=show_inactive,
	)
	if show_all_global:
		global_rows = _query_suppliers(
			is_global=1,
			outlet=None,
			allowed_names=None,
			search=clean_search,
			show_inactive=show_inactive,
		)
	else:
		allowed_ids = get_allowed_global_supplier_names(clean_outlet)
		global_rows = (
			_query_suppliers(
				is_global=1,
				outlet=None,
				allowed_names=allowed_ids,
				search=clean_search,
				show_inactive=show_inactive,
			)
			if allowed_ids
			else []
		)

	allowed_map = (
		get_supplier_allowed_outlets_map([row.name for row in global_rows])
		if (is_admin and global_rows)
		else {}
	)
	serialized = [
		_serialize_supplier_row(row, outlet=clean_outlet, is_admin=is_admin, allowed_map=allowed_map)
		for row in [*global_rows, *local_rows]
	]
	serialized.sort(
		key=lambda r: (
			0 if (cint(r.get("is_global")) and cint(r.get("is_hq_supplier"))) else 1,
			(r.get("supplier_name") or "").casefold(),
			r.get("name") or "",
		)
	)
	return serialized


@frappe.whitelist(methods=["POST"])
def save_supplier(outlet: str, data: dict | str) -> dict:
	require_global_admin()
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
	payload = parse_dict_arg(data, "Data supplier")

	doc = _load_or_new_supplier_doc(clean_outlet, payload)
	_apply_required_name(doc, payload, "supplier_name", "Nama supplier")
	_apply_optional_text(
		doc,
		payload,
		(("phone", "Nomor telepon"), ("address", "Alamat"), ("notes", "Catatan")),
	)
	if "is_hq_supplier" in payload:
		doc.is_hq_supplier = _parse_flag(payload["is_hq_supplier"], "Supplier HQ")
	_apply_common_flags(doc, payload)
	if cint(doc.is_global) and "allowed_outlets" in payload:
		cleaned_outlets = _parse_allowed_outlets(payload.get("allowed_outlets"))
		doc.set("allowed_outlets", [{"outlet": code} for code in cleaned_outlets])
	doc.save()
	allowed_outlets = [row.outlet for row in (doc.get("allowed_outlets") or []) if row.outlet]
	return _serialize_supplier_row(
		doc,
		outlet=clean_outlet,
		is_admin=True,
		allowed_map={doc.name: allowed_outlets},
	)


@frappe.whitelist(methods=["POST"])
def delete_supplier(outlet: str, name: str) -> dict:
	require_global_admin()
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
	clean_name = require_str(name, "Supplier")
	row = frappe.db.get_value("POS 2 Supplier", clean_name, ["name", "outlet", "is_global"], as_dict=True)
	if not row:
		frappe.throw(f"Supplier '{clean_name}' tidak ditemukan.", frappe.DoesNotExistError)
	if not cint(row.is_global):
		_require_scoped_record("POS 2 Supplier", clean_outlet, clean_name, "Supplier")
	reference_checks = [
		("POS 2 Purchase Order", {"supplier": clean_name}),
		("POS 2 Purchase Receipt", {"supplier": clean_name}),
		("POS 2 Purchase Payment", {"supplier": clean_name}),
	]
	return delete_or_archive("POS 2 Supplier", clean_name, reference_checks)


@frappe.whitelist(methods=["GET", "POST"])
def list_purchase_orders(
	outlet: str,
	status: str | None = None,
	supplier: str | None = None,
	payment_status: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
	hq_only: bool | int | str = 0,
	# Include bool so Frappe's Pydantic layer does not coerce True/False before parse_optional_int.
	limit: bool | int | str = 50,
) -> list:
	clean_outlet = _require_manager_outlet(outlet)
	clean_status = _validate_optional_enum(status, VALID_PO_STATUSES, "Status PO")
	clean_payment_status = _validate_optional_enum(
		payment_status, VALID_PAYMENT_STATUSES, "Status pembayaran"
	)
	clean_supplier = _validate_optional_outlet_supplier(clean_outlet, supplier)
	parsed_from, parsed_to = _parse_date_range(date_from, date_to)
	only_hq = bool(parse_flag(hq_only, "Filter pesanan HQ"))
	clamped_limit = max(1, min(200, parse_optional_int(limit, "Batas data", default=50)))

	table = frappe.qb.DocType("POS 2 Purchase Order")
	query = (
		frappe.qb.from_(table)
		.select(*(table[field] for field in PO_HEADER_FIELDS))
		.where(table.outlet == clean_outlet)
	)
	if clean_status:
		query = query.where(table.status == clean_status)
	if clean_payment_status:
		query = query.where(table.payment_status == clean_payment_status)
	if clean_supplier:
		query = query.where(table.supplier == clean_supplier)
	if only_hq:
		query = query.where(table.is_hq_order == 1)
	query = _apply_date_range(query, table.order_date, parsed_from, parsed_to)
	rows = (
		query.orderby(table.order_date, order=Order.desc)
		.orderby(table.creation, order=Order.desc)
		.orderby(table.name, order=Order.desc)
		.limit(clamped_limit)
		.run(as_dict=True)
	)

	supplier_names = _fetch_supplier_names(clean_outlet, [row.supplier for row in rows])
	user_names = _fetch_user_full_names([row.created_by for row in rows])
	return [_serialize_po_header(row, supplier_names, user_names) for row in rows]


@frappe.whitelist(methods=["GET", "POST"])
def get_purchase_order(outlet: str, name: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	po_doc = _get_scoped_doc("POS 2 Purchase Order", clean_outlet, name, "Purchase Order")
	return _serialize_purchase_order(po_doc)


@frappe.whitelist(methods=["POST"])
def save_purchase_order(outlet: str, data: dict | str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	payload = parse_dict_arg(data, "Data Purchase Order")
	spec = _parse_po_payload(payload)
	supplier_row = _require_outlet_supplier(clean_outlet, spec["supplier"])
	is_hq_order = cint(supplier_row.is_hq_supplier)

	savepoint = "pos2_save_po"
	target_status = "Ordered" if spec["submit"] else "Draft"
	frappe.db.savepoint(savepoint)
	try:
		resolved_items, products_by_key = _resolve_po_item_products(
			clean_outlet,
			is_hq_order=is_hq_order,
			items=spec["items"],
			fail_closed_hq_prices=bool(spec["submit"]),
		)
		child_items, grand_total = _build_po_items(resolved_items, products_by_key)
		if spec["name"]:
			po_doc = _lock_scoped_doc("POS 2 Purchase Order", clean_outlet, spec["name"], "Purchase Order")
			if po_doc.status != "Draft":
				frappe.throw(
					"Hanya Purchase Order berstatus Draft yang dapat diubah.",
					frappe.ValidationError,
				)
			updates = {
				"supplier": supplier_row.name,
				"order_date": spec["order_date"],
				"expected_date": spec["expected_date"],
				"notes": spec["notes"],
				"status": target_status,
				"grand_total": float(grand_total),
				"paid_amount": 0.0,
				"outstanding_amount": float(grand_total),
				"is_hq_order": is_hq_order,
				"hq_warehouse": spec["hq_warehouse"] if is_hq_order else "",
				"hq_sync_status": "Pending" if is_hq_order else "None",
			}
			if not is_hq_order:
				updates.update(
					{
						"hq_sales_order": "",
						"hq_so_status": "",
						"hq_delivery_status": "",
						"hq_invoice_status": "",
						"hq_last_synced_at": None,
						"hq_sync_error": "",
					}
				)
			frappe.db.set_value("POS 2 Purchase Order", po_doc.name, updates)
			po_doc.update(updates)
			po_doc["items"] = _replace_po_items(po_doc.name, child_items)
		else:
			po_no = next_po_number(clean_outlet, spec["order_date"])
			po_doc = frappe.get_doc(
				{
					"doctype": "POS 2 Purchase Order",
					"po_no": po_no,
					"outlet": clean_outlet,
					"supplier": supplier_row.name,
					"order_date": spec["order_date"],
					"expected_date": spec["expected_date"],
					"status": target_status,
					"receipt_status": "Belum",
					"payment_status": "Belum Dibayar",
					"grand_total": float(grand_total),
					"paid_amount": 0.0,
					"outstanding_amount": float(grand_total),
					"notes": spec["notes"],
					"is_hq_order": is_hq_order,
					"hq_warehouse": spec["hq_warehouse"] if is_hq_order else "",
					"hq_sync_status": "Pending" if is_hq_order else "None",
					"created_by": frappe.session.user,
					"items": child_items,
				}
			).insert()
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	if target_status == "Ordered" and is_hq_order:
		_attempt_auto_sync_hq(clean_outlet, po_doc)

	return _serialize_purchase_order(po_doc)


@frappe.whitelist(methods=["POST"])
def submit_purchase_order(outlet: str, name: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	po_doc = _lock_scoped_doc("POS 2 Purchase Order", clean_outlet, name, "Purchase Order")
	if po_doc.status != "Draft":
		frappe.throw("Hanya Purchase Order berstatus Draft yang dapat diajukan.", frappe.ValidationError)
	if not (po_doc.get("items") or []):
		frappe.throw("Purchase Order harus memiliki minimal satu item.", frappe.ValidationError)
	grand_total = _to_decimal(po_doc.grand_total, "Grand total PO")
	paid_amount = _to_decimal(po_doc.paid_amount, "Nominal dibayar")
	updates = {
		"status": "Ordered",
		"outstanding_amount": float(max(_ZERO, grand_total - paid_amount)),
	}
	frappe.db.set_value("POS 2 Purchase Order", po_doc.name, updates)
	po_doc.update(updates)
	if cint(po_doc.is_hq_order) == 1:
		_attempt_auto_sync_hq(clean_outlet, po_doc)
	return _serialize_purchase_order(po_doc)


@frappe.whitelist(methods=["POST"])
def revise_purchase_order(outlet: str, data: dict | str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	payload = parse_dict_arg(data, "Data revisi Purchase Order")
	spec = _parse_po_payload(payload)
	if not spec["name"]:
		frappe.throw("Purchase Order wajib dipilih untuk direvisi.", frappe.ValidationError)

	frappe.db.sql("SELECT name FROM `tabPOS 2 Outlet` WHERE name = %s FOR UPDATE", (clean_outlet,))
	po_doc = _lock_scoped_doc("POS 2 Purchase Order", clean_outlet, spec["name"], "Purchase Order")
	if po_doc.status != "Ordered":
		frappe.throw(
			"Hanya Purchase Order berstatus Ordered yang dapat direvisi.",
			frappe.ValidationError,
		)
	if spec["supplier"] != po_doc.supplier:
		frappe.throw(
			"Supplier tidak dapat diubah saat merevisi Purchase Order yang sudah dipesan.",
			frappe.ValidationError,
		)
	_assert_po_has_no_local_receipt_or_payment(clean_outlet, po_doc, "direvisi")

	is_hq_order = cint(po_doc.is_hq_order)
	outlet_doc = frappe.get_doc("POS 2 Outlet", clean_outlet) if is_hq_order else None
	hq_mode = (outlet_doc.hq_bridge_mode or "Off").strip() if outlet_doc else "Off"

	savepoint = "pos2_revise_po"
	frappe.db.savepoint(savepoint)
	try:
		resolved_items, products_by_key = _resolve_po_item_products(
			clean_outlet,
			is_hq_order=is_hq_order,
			items=spec["items"],
			fail_closed_hq_prices=True,
		)
		child_items, grand_total = _build_po_items(resolved_items, products_by_key)
		updates = {
			"order_date": spec["order_date"],
			"expected_date": spec["expected_date"],
			"notes": spec["notes"],
			"grand_total": float(grand_total),
			"outstanding_amount": float(grand_total),
			"hq_warehouse": spec["hq_warehouse"] if is_hq_order else "",
		}
		frappe.db.set_value("POS 2 Purchase Order", po_doc.name, updates)
		po_doc.update(updates)
		po_doc["items"] = _replace_po_items(po_doc.name, child_items)

		if is_hq_order and hq_mode in ALLOWED_BRIDGE_MODES:
			if (po_doc.hq_sales_order or "").strip():
				try:
					hq_res = revise_purchase_order_in_hq(outlet_doc, po_doc)
				except HQBridgeError as exc:
					secrets = _extract_outlet_hq_secrets(outlet_doc)
					frappe.throw(scrub_hq_error(str(exc), secrets=secrets), frappe.ValidationError)
				hq_updates = {
					"hq_sync_status": "Synced",
					"hq_sales_order": hq_res["hq_sales_order"],
					"hq_so_status": hq_res["hq_so_status"],
					"hq_delivery_status": hq_res["hq_delivery_status"],
					"hq_invoice_status": hq_res["hq_invoice_status"],
					"hq_last_synced_at": hq_res["hq_last_synced_at"],
					"hq_sync_error": "",
				}
				frappe.db.set_value("POS 2 Purchase Order", po_doc.name, hq_updates)
				po_doc.update(hq_updates)
			else:
				_attempt_auto_sync_hq(clean_outlet, po_doc, outlet_doc=outlet_doc)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	return _serialize_purchase_order(po_doc)


@frappe.whitelist(methods=["POST"])
def cancel_purchase_order(outlet: str, name: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	# Match global Outlet -> PO -> Receipt -> Payment lock order to prevent AB-BA deadlocks.
	frappe.db.sql("SELECT name FROM `tabPOS 2 Outlet` WHERE name = %s FOR UPDATE", (clean_outlet,))
	po_doc = _lock_scoped_doc("POS 2 Purchase Order", clean_outlet, name, "Purchase Order")
	if po_doc.status not in ("Draft", "Ordered"):
		frappe.throw(
			"Hanya Purchase Order berstatus Draft atau Ordered yang dapat dibatalkan.",
			frappe.ValidationError,
		)
	_assert_po_has_no_local_receipt_or_payment(clean_outlet, po_doc, "dibatalkan")

	updates: dict = {"status": "Cancelled", "outstanding_amount": 0.0}
	if cint(po_doc.is_hq_order) == 1 and (po_doc.hq_sales_order or "").strip():
		outlet_doc = frappe.get_doc("POS 2 Outlet", clean_outlet)
		if (outlet_doc.hq_bridge_mode or "Off").strip() in ALLOWED_BRIDGE_MODES:
			try:
				hq_res = cancel_purchase_order_in_hq(outlet_doc, po_doc)
			except HQBridgeError as exc:
				secrets = _extract_outlet_hq_secrets(outlet_doc)
				frappe.throw(scrub_hq_error(str(exc), secrets=secrets), frappe.ValidationError)
			updates.update(
				{
					"hq_so_status": hq_res["hq_so_status"],
					"hq_delivery_status": hq_res["hq_delivery_status"],
					"hq_invoice_status": hq_res["hq_invoice_status"],
					"hq_last_synced_at": hq_res["hq_last_synced_at"],
					"hq_sync_error": "",
				}
			)

	frappe.db.set_value("POS 2 Purchase Order", po_doc.name, updates)
	po_doc.update(updates)
	return _serialize_purchase_order(po_doc)


@frappe.whitelist(methods=["POST"])
def delete_purchase_order(outlet: str, name: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	# Match global Outlet -> PO -> Receipt -> Payment lock order to prevent AB-BA deadlocks.
	frappe.db.sql("SELECT name FROM `tabPOS 2 Outlet` WHERE name = %s FOR UPDATE", (clean_outlet,))
	po_doc = _lock_scoped_doc("POS 2 Purchase Order", clean_outlet, name, "Purchase Order")
	if po_doc.status != "Draft":
		frappe.throw(
			"Hanya Purchase Order berstatus Draft yang dapat dihapus.",
			frappe.ValidationError,
		)
	_assert_po_has_no_local_receipt_or_payment(clean_outlet, po_doc, "dihapus")
	if (po_doc.hq_sales_order or "").strip():
		frappe.throw(
			"Purchase Order yang sudah terhubung ke Sales Order HQ tidak dapat dihapus.",
			frappe.ValidationError,
		)
	deleted_no = po_doc.po_no
	frappe.delete_doc("POS 2 Purchase Order", po_doc.name)
	return {"deleted": True, "name": po_doc.name, "po_no": deleted_no}


@frappe.whitelist(methods=["GET", "POST"])
def list_purchase_receipts(
	outlet: str,
	supplier: str | None = None,
	purchase_order: str | None = None,
	payment_status: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
	limit: bool | int | str = 50,
) -> list:
	clean_outlet = _require_manager_outlet(outlet)
	clean_supplier = _validate_optional_outlet_supplier(clean_outlet, supplier)
	clean_po = _validate_optional_outlet_doc(
		clean_outlet, "POS 2 Purchase Order", purchase_order, "Purchase Order"
	)
	clean_payment_status = _validate_optional_enum(
		payment_status, VALID_PAYMENT_STATUSES, "Status pembayaran"
	)
	parsed_from, parsed_to = _parse_date_range(date_from, date_to)
	clamped_limit = max(1, min(200, parse_optional_int(limit, "Batas data", default=50)))

	table = frappe.qb.DocType("POS 2 Purchase Receipt")
	query = (
		frappe.qb.from_(table)
		.select(*(table[field] for field in RECEIPT_HEADER_FIELDS))
		.where(table.outlet == clean_outlet)
	)
	if clean_supplier:
		query = query.where(table.supplier == clean_supplier)
	if clean_po:
		query = query.where(table.purchase_order == clean_po)
	if clean_payment_status:
		query = query.where(table.payment_status == clean_payment_status)
	query = _apply_date_range(query, table.receipt_date, parsed_from, parsed_to)
	rows = (
		query.orderby(table.receipt_date, order=Order.desc)
		.orderby(table.creation, order=Order.desc)
		.orderby(table.name, order=Order.desc)
		.limit(clamped_limit)
		.run(as_dict=True)
	)

	supplier_names = _fetch_supplier_names(clean_outlet, [row.supplier for row in rows])
	po_nos = _fetch_label_map("POS 2 Purchase Order", clean_outlet, [row.purchase_order for row in rows], "po_no")
	user_names = _fetch_user_full_names([row.created_by for row in rows])
	return [_serialize_receipt_header(row, supplier_names, po_nos, user_names) for row in rows]


@frappe.whitelist(methods=["GET", "POST"])
def get_purchase_receipt(outlet: str, name: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	rcpt_doc = _get_scoped_doc("POS 2 Purchase Receipt", clean_outlet, name, "Purchase Receipt")
	return _serialize_purchase_receipt(rcpt_doc)


@frappe.whitelist(methods=["POST"])
def close_po_with_shortage(outlet: str, name: str, reason: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_reason = require_str(reason, "Alasan penutupan selisih")
	po_doc = _lock_scoped_doc("POS 2 Purchase Order", clean_outlet, name, "Purchase Order")
	if po_doc.status != "Ordered":
		frappe.throw(
			"Hanya Purchase Order berstatus Ordered yang dapat ditutup dengan selisih.",
			frappe.ValidationError,
		)
	if po_doc.receipt_status != "Sebagian":
		frappe.throw(
			"Penutupan dengan selisih hanya berlaku untuk Purchase Order yang sudah diterima sebagian.",
			frappe.ValidationError,
		)
	updates = {
		"status": "Completed",
		"shortage_closed": 1,
		"shortage_close_reason": clean_reason,
		"shortage_closed_by": frappe.session.user,
		"shortage_closed_at": now_datetime(),
	}
	frappe.db.set_value("POS 2 Purchase Order", po_doc.name, updates)
	po_doc.update(updates)
	return _serialize_purchase_order(po_doc)


@frappe.whitelist(methods=["POST"])
def create_purchase_receipt(outlet: str, data: dict | str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	inventory_enabled = is_inventory_enabled(clean_outlet)
	payload = parse_dict_arg(data, "Data penerimaan barang")
	spec = _parse_receipt_payload(payload)
	if not inventory_enabled and not spec["purchase_order"]:
		require_inventory_enabled(clean_outlet)
	proof_url = (
		validate_outlet_media_url(clean_outlet, spec["proof_file"], "Bukti penerimaan", purpose="proof")
		if spec["proof_file"]
		else None
	)

	savepoint = "pos2_purchase_receipt"
	frappe.db.savepoint(savepoint)
	try:
		# Global lock order: Outlet -> PO -> Receipt -> Products (sorted in inventory_engine).
		receipt_no = next_document_number(
			"POS 2 Purchase Receipt", "receipt_no", clean_outlet, "PR", spec["receipt_date"]
		)
		po_doc = None
		if spec["purchase_order"]:
			po_doc = _lock_scoped_doc(
				"POS 2 Purchase Order", clean_outlet, spec["purchase_order"], "Purchase Order"
			)
			if po_doc.status != "Ordered":
				frappe.throw(
					"Penerimaan barang hanya dapat dibuat dari Purchase Order berstatus Ordered.",
					frappe.ValidationError,
				)
			supplier_name = _resolve_receipt_supplier_from_po(clean_outlet, po_doc, spec["supplier"])
			child_items, movements, grand_total = _build_po_receipt_items(clean_outlet, po_doc, spec["items"])
			new_receipt_status = _compute_po_receipt_status(po_doc.get("items") or [])
			if not inventory_enabled and new_receipt_status != "Penuh" and not spec["notes"]:
				frappe.throw(
					"Catatan kendala wajib diisi jika jumlah barang yang diterima kurang dari pesanan.",
					frappe.ValidationError,
				)
			po_updates = {"receipt_status": new_receipt_status}
			if new_receipt_status == "Penuh":
				po_updates["status"] = "Completed"
			for item in po_doc.get("items") or []:
				if item.get("_received_qty_updated"):
					frappe.db.set_value("POS 2 Purchase Order Item", item.name, "received_qty", item.received_qty)
			frappe.db.set_value("POS 2 Purchase Order", po_doc.name, po_updates)
			po_doc.update(po_updates)
		else:
			if not spec["supplier"]:
				frappe.throw("Supplier wajib diisi untuk penerimaan tanpa PO.", frappe.ValidationError)
			supplier_row = _require_outlet_supplier(clean_outlet, spec["supplier"])
			supplier_name = supplier_row.name
			child_items, movements, grand_total = _build_standalone_receipt_items(clean_outlet, spec["items"])

		rcpt_doc = frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Receipt",
				"receipt_no": receipt_no,
				"outlet": clean_outlet,
				"supplier": supplier_name,
				"purchase_order": po_doc.name if po_doc else None,
				"receipt_date": spec["receipt_date"],
				"status": "Posted",
				"payment_status": "Belum Dibayar",
				"grand_total": float(grand_total),
				"paid_amount": 0.0,
				"outstanding_amount": float(grand_total),
				"proof_file": proof_url,
				"skip_stock_update": 0 if inventory_enabled else 1,
				"notes": spec["notes"],
				"created_by": frappe.session.user,
				"items": child_items,
			}
		).insert()
		if proof_url:
			reattach_outlet_file(
				clean_outlet,
				proof_url,
				"POS 2 Purchase Receipt",
				rcpt_doc.name,
				purpose="proof",
			)
		if inventory_enabled:
			posting_dt = (
				now_datetime()
				if spec["receipt_date"] == getdate(today())
				else get_datetime(f"{spec['receipt_date'].isoformat()} 00:00:00")
			)
			apply_stock_movements(
				clean_outlet,
				movements,
				voucher_type="POS 2 Purchase Receipt",
				voucher_no=rcpt_doc.name,
				posting_datetime=posting_dt,
				allow_negative=False,
				update_hpp=True,
				hpp_source="Purchase Receipt",
				notes=spec["notes"],
				created_by=frappe.session.user,
			)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	return _serialize_purchase_receipt(rcpt_doc)


@frappe.whitelist(methods=["GET", "POST"])
def list_purchase_payments(
	outlet: str,
	supplier: str | None = None,
	purchase_order: str | None = None,
	purchase_receipt: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
	limit: bool | int | str = 50,
) -> list:
	clean_outlet = _require_manager_outlet(outlet)
	clean_supplier = _validate_optional_outlet_supplier(clean_outlet, supplier)
	clean_po = _validate_optional_outlet_doc(
		clean_outlet, "POS 2 Purchase Order", purchase_order, "Purchase Order"
	)
	clean_rcpt = _validate_optional_outlet_doc(
		clean_outlet, "POS 2 Purchase Receipt", purchase_receipt, "Purchase Receipt"
	)
	parsed_from, parsed_to = _parse_date_range(date_from, date_to)
	clamped_limit = max(1, min(200, parse_optional_int(limit, "Batas data", default=50)))

	table = frappe.qb.DocType("POS 2 Purchase Payment")
	query = (
		frappe.qb.from_(table)
		.select(*(table[field] for field in PAYMENT_FIELDS))
		.where(table.outlet == clean_outlet)
	)
	if clean_supplier:
		query = query.where(table.supplier == clean_supplier)
	if clean_po:
		query = query.where(table.purchase_order == clean_po)
	if clean_rcpt:
		query = query.where(table.purchase_receipt == clean_rcpt)
	query = _apply_date_range(query, table.payment_date, parsed_from, parsed_to)
	rows = (
		query.orderby(table.payment_date, order=Order.desc)
		.orderby(table.creation, order=Order.desc)
		.orderby(table.name, order=Order.desc)
		.limit(clamped_limit)
		.run(as_dict=True)
	)

	supplier_names = _fetch_supplier_names(clean_outlet, [row.supplier for row in rows])
	po_nos = _fetch_label_map("POS 2 Purchase Order", clean_outlet, [row.purchase_order for row in rows], "po_no")
	rcpt_nos = _fetch_label_map(
		"POS 2 Purchase Receipt", clean_outlet, [row.purchase_receipt for row in rows], "receipt_no"
	)
	user_names = _fetch_user_full_names([row.created_by for row in rows])
	return [_serialize_payment_row(row, supplier_names, po_nos, rcpt_nos, user_names) for row in rows]


@frappe.whitelist(methods=["POST"])
def create_purchase_payment(outlet: str, data: dict | str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	payload = parse_dict_arg(data, "Data pembayaran pembelian")
	spec = _parse_payment_payload(payload)

	savepoint = "pos2_purchase_payment"
	frappe.db.savepoint(savepoint)
	try:
		# Global lock order: Outlet -> PO -> Receipt.
		payment_no = next_document_number(
			"POS 2 Purchase Payment", "payment_no", clean_outlet, "PAY", spec["payment_date"]
		)
		po_name = spec["purchase_order"]
		rcpt_name = spec["purchase_receipt"]
		if rcpt_name:
			peek = frappe.db.get_value(
				"POS 2 Purchase Receipt", rcpt_name, ["outlet", "purchase_order"], as_dict=True
			)
			if not peek:
				frappe.throw(f"Purchase Receipt '{rcpt_name}' tidak ditemukan.", frappe.DoesNotExistError)
			if peek.outlet != clean_outlet:
				frappe.throw(
					f"Purchase Receipt '{rcpt_name}' bukan milik outlet {clean_outlet}.",
					frappe.PermissionError,
				)
			if po_name and peek.purchase_order and peek.purchase_order != po_name:
				frappe.throw(
					"Purchase Receipt tidak sesuai dengan Purchase Order yang dipilih.",
					frappe.ValidationError,
				)
			if not po_name and peek.purchase_order:
				po_name = peek.purchase_order

		po_doc = (
			_lock_scoped_doc("POS 2 Purchase Order", clean_outlet, po_name, "Purchase Order")
			if po_name
			else None
		)
		rcpt_doc = (
			_lock_scoped_doc("POS 2 Purchase Receipt", clean_outlet, rcpt_name, "Purchase Receipt")
			if rcpt_name
			else None
		)
		supplier_name = _validate_payment_targets(clean_outlet, spec, po_doc, rcpt_doc)

		proof_url = validate_outlet_media_url(
			clean_outlet, spec["proof_file"], "Bukti pembayaran", purpose="proof"
		)
		pay_doc = frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Payment",
				"payment_no": payment_no,
				"outlet": clean_outlet,
				"supplier": supplier_name,
				"purchase_order": po_doc.name if po_doc else None,
				"purchase_receipt": rcpt_doc.name if rcpt_doc else None,
				"payment_date": spec["payment_date"],
				"amount": float(spec["amount"]),
				"payment_method_name": spec["payment_method_name"],
				"reference_no": spec["reference_no"],
				"proof_file": proof_url,
				"notes": spec["notes"],
				"created_by": frappe.session.user,
			}
		).insert()
		reattach_outlet_file(
			clean_outlet, proof_url, "POS 2 Purchase Payment", pay_doc.name, purpose="proof"
		)
		if rcpt_doc:
			_apply_payment_to_doc(rcpt_doc, spec["amount"])
		if po_doc:
			_apply_payment_to_doc(po_doc, spec["amount"])
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	supplier_names = _fetch_supplier_names(clean_outlet, [pay_doc.supplier])
	po_nos = _fetch_label_map("POS 2 Purchase Order", clean_outlet, [pay_doc.purchase_order], "po_no")
	rcpt_nos = _fetch_label_map("POS 2 Purchase Receipt", clean_outlet, [pay_doc.purchase_receipt], "receipt_no")
	user_names = _fetch_user_full_names([pay_doc.created_by])
	return _serialize_payment_row(pay_doc, supplier_names, po_nos, rcpt_nos, user_names)


@frappe.whitelist(methods=["GET", "POST"])
def list_payables(
	outlet: str,
	supplier: str | None = None,
	payment_status: str | None = None,
	include_paid: bool | int | str = 0,
	limit: bool | int | str = 100,
) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_supplier = _validate_optional_outlet_supplier(clean_outlet, supplier)
	clean_payment_status = _validate_optional_enum(
		payment_status, VALID_PAYMENT_STATUSES, "Status pembayaran"
	)
	show_paid = bool(parse_flag(include_paid, "Tampilkan yang sudah lunas"))
	clamped_limit = max(1, min(500, parse_optional_int(limit, "Batas data", default=100)))

	po_rows = _query_payable_pos(clean_outlet, clean_supplier)
	# Standalone receipts only so PO-linked receipts are never double-counted.
	rcpt_rows = _query_payable_standalone_receipts(clean_outlet, clean_supplier)

	supplier_names = _fetch_supplier_names(
		clean_outlet,
		[row.supplier for row in po_rows] + [row.supplier for row in rcpt_rows],
	)
	all_items = [_serialize_payable_po(row, supplier_names) for row in po_rows] + [
		_serialize_payable_receipt(row, supplier_names) for row in rcpt_rows
	]
	all_items.sort(
		key=lambda row: (str(row["doc_date"] or ""), row["doc_no"] or "", row["name"] or ""),
		reverse=True,
	)

	summary = _summarize_payables(all_items)
	filtered = [
		row
		for row in all_items
		if (show_paid or row["outstanding_amount"] > 0)
		and (not clean_payment_status or row["payment_status"] == clean_payment_status)
	]
	return {"items": filtered[:clamped_limit], "summary": summary}


@frappe.whitelist(methods=["GET", "POST"])
def list_hq_warehouses(outlet: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	outlet_doc = frappe.get_doc("POS 2 Outlet", clean_outlet)
	mode = (outlet_doc.hq_bridge_mode or "Off").strip()
	if mode not in ALLOWED_BRIDGE_MODES:
		return {"available": False, "warehouses": [], "error": ""}
	try:
		rows = hq_bridge.list_hq_warehouses(outlet_doc)
	except (HQBridgeError, frappe.ValidationError) as exc:
		secrets = _extract_outlet_hq_secrets(outlet_doc)
		return {
			"available": False,
			"warehouses": [],
			"error": scrub_hq_error(str(exc), secrets=secrets),
		}
	return {"available": True, "warehouses": rows, "error": ""}


def _attempt_auto_sync_hq(clean_outlet: str, po_doc, *, outlet_doc=None) -> None:
	outlet_doc = outlet_doc or frappe.get_doc("POS 2 Outlet", clean_outlet)
	if (outlet_doc.hq_bridge_mode or "Off").strip() not in ALLOWED_BRIDGE_MODES:
		return
	codes_before = {row.name: (row.hq_item_code or "").strip() for row in (po_doc.get("items") or [])}
	try:
		result = sync_purchase_order_to_hq(outlet_doc, po_doc)
	except (HQBridgeError, frappe.ValidationError) as exc:
		_persist_backfilled_hq_item_codes(po_doc.get("items") or [], codes_before)
		secrets = _extract_outlet_hq_secrets(outlet_doc)
		safe_error = scrub_hq_error(str(exc), secrets=secrets)
		updates = {"hq_sync_status": "Failed", "hq_sync_error": safe_error}
		if isinstance(exc, HQBridgeError):
			if exc.hq_sales_order:
				updates["hq_sales_order"] = exc.hq_sales_order
			if exc.hq_so_status is not None:
				updates["hq_so_status"] = exc.hq_so_status
		frappe.db.set_value("POS 2 Purchase Order", po_doc.name, updates)
		po_doc.update(updates)
		return

	_persist_backfilled_hq_item_codes(po_doc.get("items") or [], codes_before)
	updates = {
		"hq_sync_status": "Synced",
		"hq_sales_order": result["hq_sales_order"],
		"hq_so_status": result["hq_so_status"],
		"hq_delivery_status": result["hq_delivery_status"],
		"hq_invoice_status": result["hq_invoice_status"],
		"hq_last_synced_at": result["hq_last_synced_at"],
		"hq_sync_error": "",
	}
	frappe.db.set_value("POS 2 Purchase Order", po_doc.name, updates)
	po_doc.update(updates)


def _assert_po_has_no_local_receipt_or_payment(clean_outlet: str, po_doc, action_label: str) -> None:
	# FOR UPDATE avoids stale REPEATABLE READ checks against concurrent receipts/payments.
	posted_receipt = frappe.db.sql(
		"SELECT name FROM `tabPOS 2 Purchase Receipt` "
		"WHERE outlet = %s AND purchase_order = %s AND status = 'Posted' LIMIT 1 FOR UPDATE",
		(clean_outlet, po_doc.name),
	)
	if posted_receipt:
		frappe.throw(
			f"Purchase Order tidak dapat {action_label} karena sudah memiliki penerimaan barang.",
			frappe.ValidationError,
		)
	existing_payment = frappe.db.sql(
		"SELECT name FROM `tabPOS 2 Purchase Payment` "
		"WHERE outlet = %s AND purchase_order = %s LIMIT 1 FOR UPDATE",
		(clean_outlet, po_doc.name),
	)
	if _to_decimal(po_doc.paid_amount, "Nominal dibayar") > _ZERO or existing_payment:
		frappe.throw(
			f"Purchase Order tidak dapat {action_label} karena sudah memiliki pembayaran.",
			frappe.ValidationError,
		)


@frappe.whitelist(methods=["POST"])
def sync_po_to_hq(outlet: str, name: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	po_doc = _lock_scoped_doc("POS 2 Purchase Order", clean_outlet, name, "Purchase Order")
	outlet_doc = frappe.get_doc("POS 2 Outlet", clean_outlet)
	codes_before = {row.name: (row.hq_item_code or "").strip() for row in (po_doc.get("items") or [])}

	try:
		result = sync_purchase_order_to_hq(outlet_doc, po_doc)
	except HQBridgeError as exc:
		_persist_backfilled_hq_item_codes(po_doc.get("items") or [], codes_before)
		secrets = _extract_outlet_hq_secrets(outlet_doc)
		safe_error = scrub_hq_error(str(exc), secrets=secrets)
		# Update only HQ columns so concurrent financial/status mutations are never clobbered.
		updates = {"hq_sync_status": "Failed", "hq_sync_error": safe_error}
		if exc.hq_sales_order:
			updates["hq_sales_order"] = exc.hq_sales_order
		if exc.hq_so_status is not None:
			updates["hq_so_status"] = exc.hq_so_status
		frappe.db.set_value("POS 2 Purchase Order", po_doc.name, updates)
		po_doc.update(updates)
		return {
			"po": _serialize_purchase_order(po_doc),
			"synced": False,
			"already_existed": False,
			"error": safe_error,
		}

	_persist_backfilled_hq_item_codes(po_doc.get("items") or [], codes_before)
	updates = {
		"hq_sync_status": "Synced",
		"hq_sales_order": result["hq_sales_order"],
		"hq_so_status": result["hq_so_status"],
		"hq_delivery_status": result["hq_delivery_status"],
		"hq_invoice_status": result["hq_invoice_status"],
		"hq_last_synced_at": result["hq_last_synced_at"],
		"hq_sync_error": "",
	}
	frappe.db.set_value("POS 2 Purchase Order", po_doc.name, updates)
	po_doc.update(updates)
	return {
		"po": _serialize_purchase_order(po_doc),
		"synced": True,
		"already_existed": result["already_existed"],
	}


@frappe.whitelist(methods=["POST"])
def pull_hq_po_status(outlet: str, name: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	po_doc = _lock_scoped_doc("POS 2 Purchase Order", clean_outlet, name, "Purchase Order")
	if not (po_doc.hq_sales_order or "").strip():
		frappe.throw("Purchase Order belum memiliki nomor Sales Order HQ.", frappe.ValidationError)
	outlet_doc = frappe.get_doc("POS 2 Outlet", clean_outlet)

	try:
		result = pull_purchase_order_hq_status(outlet_doc, po_doc)
	except HQBridgeError as exc:
		secrets = _extract_outlet_hq_secrets(outlet_doc)
		safe_error = scrub_hq_error(str(exc), secrets=secrets)
		updates = {"hq_sync_error": safe_error}
		frappe.db.set_value("POS 2 Purchase Order", po_doc.name, updates)
		po_doc.update(updates)
		return {
			"po": _serialize_purchase_order(po_doc),
			"synced": False,
			"error": safe_error,
		}

	updates = {
		"hq_so_status": result["hq_so_status"],
		"hq_delivery_status": result["hq_delivery_status"],
		"hq_invoice_status": result["hq_invoice_status"],
		"hq_last_synced_at": result["hq_last_synced_at"],
		"hq_sync_error": "",
	}
	frappe.db.set_value("POS 2 Purchase Order", po_doc.name, updates)
	po_doc.update(updates)
	return {
		"po": _serialize_purchase_order(po_doc),
		"synced": True,
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def receive_hq_so_webhook(outlet: str, sales_order: str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	clean_so = require_str(sales_order, "Sales Order HQ")
	if not frappe.db.exists("POS 2 Outlet", clean_outlet):
		frappe.throw("Secret webhook HQ tidak valid.", frappe.PermissionError)

	outlet_doc = frappe.get_doc("POS 2 Outlet", clean_outlet)
	expected_secret = (outlet_doc.get_password("hq_webhook_secret", raise_exception=False) or "").strip()
	provided_secret = (frappe.get_request_header("X-POS2-Webhook-Secret") or "").strip()
	if not expected_secret or not provided_secret or not hmac.compare_digest(provided_secret, expected_secret):
		frappe.throw("Secret webhook HQ tidak valid.", frappe.PermissionError)

	po_rows = frappe.get_all(
		"POS 2 Purchase Order",
		filters={
			"outlet": clean_outlet,
			"is_hq_order": 1,
			"hq_sales_order": clean_so,
			"status": "Ordered",
		},
		fields=["name", "outlet", "po_no", "hq_sales_order"],
		limit=10,
		ignore_permissions=True,
	)
	updated = 0
	for po_row in po_rows:
		try:
			result = pull_purchase_order_hq_status(outlet_doc, po_row)
		except HQBridgeError as exc:
			secrets = _extract_outlet_hq_secrets(outlet_doc)
			safe_error = scrub_hq_error(str(exc), secrets=secrets)
			frappe.db.set_value("POS 2 Purchase Order", po_row.name, "hq_sync_error", safe_error)
			return {"synced": False, "updated": updated, "sales_order": clean_so, "error": safe_error}
		frappe.db.set_value(
			"POS 2 Purchase Order",
			po_row.name,
			{
				"hq_so_status": result["hq_so_status"],
				"hq_delivery_status": result["hq_delivery_status"],
				"hq_invoice_status": result["hq_invoice_status"],
				"hq_last_synced_at": result["hq_last_synced_at"],
				"hq_sync_error": "",
			},
		)
		updated += 1
	return {"synced": True, "updated": updated, "sales_order": clean_so}


_PO_TAG_GENERIC_WORDS = frozenset(
	{"CUST", "OUT", "OUTLET", "FRC", "POS", "ROPI", "ROTI", "STORE", "CABANG", "TOKO", "PT", "CV", "KOTA"}
)
_PO_TAG_VOWELS = frozenset("AEIOU")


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


def next_po_number(outlet: str, order_date) -> str:
	"""Generate compact globally-unique PO number: PO-<TAG>-<YYMMDD>-<NN>."""
	clean_outlet = require_str(outlet, "Outlet")
	locked = frappe.db.sql(
		"SELECT name, outlet_name FROM `tabPOS 2 Outlet` WHERE name = %s FOR UPDATE",
		(clean_outlet,),
		as_dict=True,
	)
	if not locked:
		frappe.throw(f"Outlet '{clean_outlet}' tidak ditemukan.", frappe.DoesNotExistError)
	row = locked[0]
	tag = derive_outlet_short_tag(row.name, row.outlet_name)
	date_token = getdate(order_date).strftime("%y%m%d")
	pattern_prefix = f"PO-{tag}-{date_token}-"
	escaped_prefix = pattern_prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
	# Scan globally across all outlets so two outlets sharing a 3-letter tag never collide on unique po_no.
	rows = frappe.db.sql(
		"SELECT `po_no` FROM `tabPOS 2 Purchase Order` "
		"WHERE `po_no` LIKE %s ESCAPE '\\\\' FOR UPDATE",
		(f"{escaped_prefix}%",),
	)
	max_seq = 0
	for (po_no,) in rows:
		if not po_no or not po_no.startswith(pattern_prefix):
			continue
		suffix = po_no[len(pattern_prefix):]
		if suffix.isascii() and suffix.isdigit():
			max_seq = max(max_seq, int(suffix))
	return f"{pattern_prefix}{max_seq + 1:02d}"


def _parse_po_payload(payload: dict) -> dict:
	name = optional_str(payload.get("name"), "Purchase Order")
	supplier = require_str(payload.get("supplier"), "Supplier")
	order_date = _parse_required_date(payload.get("order_date"), "Tanggal pesanan", default=today())
	expected_date = _parse_optional_date(payload.get("expected_date"), "Tanggal perkiraan terima")
	if expected_date and expected_date < order_date:
		frappe.throw(
			"Tanggal perkiraan terima tidak boleh lebih awal dari tanggal pesanan.",
			frappe.ValidationError,
		)
	notes = optional_str(payload.get("notes"), "Catatan") or ""
	hq_warehouse = optional_str(payload.get("hq_warehouse"), "Gudang HQ") or ""
	raw_items = parse_list_arg(payload.get("items"), "Daftar item Purchase Order")
	if not raw_items:
		frappe.throw("Daftar item Purchase Order tidak boleh kosong.", frappe.ValidationError)

	items = []
	for idx, raw in enumerate(raw_items, start=1):
		if not isinstance(raw, dict):
			frappe.throw(f"Baris item ke-{idx} harus berupa objek JSON.", frappe.ValidationError)
		product = optional_str(raw.get("product"), f"Produk baris ke-{idx}")
		hq_item_code = optional_str(raw.get("hq_item_code"), f"Kode item HQ baris ke-{idx}")
		if not product and not hq_item_code:
			frappe.throw(f"Produk baris ke-{idx} wajib diisi.", frappe.ValidationError)
		qty = _parse_qty_decimal(raw.get("qty"), f"Qty baris ke-{idx}")
		unit_cost = _parse_cost_decimal(raw.get("unit_cost"), f"Harga satuan baris ke-{idx}")
		items.append(
			{
				"product": product,
				"hq_item_code": hq_item_code,
				"qty": qty,
				"unit_cost": unit_cost,
			}
		)

	submit = bool(parse_flag(payload.get("submit", 0), "Ajukan PO"))
	return {
		"name": name,
		"supplier": supplier,
		"order_date": order_date,
		"expected_date": expected_date,
		"notes": notes,
		"hq_warehouse": hq_warehouse,
		"submit": submit,
		"items": items,
	}


def _build_po_items(items: list[dict], products_by_key: dict[str, dict]) -> tuple[list[dict], Decimal]:
	child_items = []
	grand_total = _ZERO
	for idx, row in enumerate(items, start=1):
		prod = products_by_key[row["product"].lower()]
		line_total = _validate_db_bounds(
			_round_idr(row["qty"] * row["unit_cost"], f"Subtotal baris ke-{idx}"),
			f"Subtotal baris ke-{idx}",
		)
		grand_total = _validate_db_bounds(grand_total + line_total, "Grand total PO")
		child_items.append(
			{
				"product": prod.name,
				"item_name_snapshot": prod.product_name,
				"hq_item_code": (prod.hq_item_code or "").strip(),
				"qty": float(row["qty"]),
				"received_qty": 0.0,
				"unit_cost": float(row["unit_cost"]),
				"line_total": float(line_total),
			}
		)
	return child_items, grand_total


def _parse_receipt_payload(payload: dict) -> dict:
	purchase_order = optional_str(payload.get("purchase_order"), "Purchase Order")
	supplier = optional_str(payload.get("supplier"), "Supplier")
	receipt_date = _parse_required_date(payload.get("receipt_date"), "Tanggal penerimaan", default=today())
	proof_file = optional_str(payload.get("proof_file"), "Bukti penerimaan")
	notes = optional_str(payload.get("notes"), "Catatan") or ""
	raw_items = parse_list_arg(payload.get("items"), "Daftar item penerimaan")
	if not raw_items:
		frappe.throw("Daftar item penerimaan tidak boleh kosong.", frappe.ValidationError)

	items = []
	for idx, raw in enumerate(raw_items, start=1):
		if not isinstance(raw, dict):
			frappe.throw(f"Baris item ke-{idx} harus berupa objek JSON.", frappe.ValidationError)
		po_item_ref = optional_str(raw.get("po_item_ref"), f"Referensi item PO baris ke-{idx}")
		product = optional_str(raw.get("product"), f"Produk baris ke-{idx}")
		qty = _parse_qty_decimal(raw.get("qty"), f"Qty baris ke-{idx}")
		raw_cost = raw.get("unit_cost")
		unit_cost = (
			None
			if raw_cost is None or (isinstance(raw_cost, str) and not raw_cost.strip())
			else _parse_cost_decimal(raw_cost, f"Biaya satuan baris ke-{idx}")
		)
		items.append(
			{
				"po_item_ref": po_item_ref,
				"product": product,
				"qty": qty,
				"unit_cost": unit_cost,
			}
		)

	return {
		"purchase_order": purchase_order,
		"supplier": supplier,
		"receipt_date": receipt_date,
		"proof_file": proof_file,
		"notes": notes,
		"items": items,
	}


def _resolve_receipt_supplier_from_po(outlet: str, po_doc, supplier_input: str | None) -> str:
	if not supplier_input:
		return po_doc.supplier
	supplier_row = _require_outlet_supplier(
		outlet, supplier_input, allow_revoked_global=(supplier_input == po_doc.supplier)
	)
	if supplier_row.name != po_doc.supplier:
		frappe.throw(
			"Supplier penerimaan harus sama dengan supplier pada Purchase Order.",
			frappe.ValidationError,
		)
	return supplier_row.name


def _build_po_receipt_items(outlet: str, po_doc, items: list[dict]) -> tuple[list[dict], list[dict], Decimal]:
	po_items = po_doc.get("items") or []
	by_ref = {row.name: row for row in po_items}
	by_product: dict[str, list] = {}
	for row in po_items:
		by_product.setdefault(row.product.lower(), []).append(row)
	uom_map = _fetch_product_uom_conversion_map(outlet, [row.product for row in po_items if row.product])

	pending_by_ref: dict[str, Decimal] = {}
	child_items = []
	movements = []
	grand_total = _ZERO

	for idx, row in enumerate(items, start=1):
		po_item = _match_po_item(po_doc.po_no, row, idx, by_ref, by_product)
		ordered = _to_qty_decimal(po_item.qty, "Qty pesanan")
		already_received = _to_qty_decimal(po_item.received_qty, "Qty diterima")
		pending = pending_by_ref.get(po_item.name, _ZERO)
		new_received = _validate_db_bounds(already_received + pending + row["qty"], f"Qty diterima baris ke-{idx}")
		if new_received > ordered:
			frappe.throw(
				f"Qty penerimaan baris ke-{idx} melebihi sisa pesanan PO {po_doc.po_no}.",
				frappe.ValidationError,
			)
		pending_by_ref[po_item.name] = pending + row["qty"]

		unit_cost = (
			row["unit_cost"]
			if row["unit_cost"] is not None
			else _to_decimal(po_item.unit_cost, "Biaya satuan PO")
		)
		line_total = _validate_db_bounds(
			_round_idr(row["qty"] * unit_cost, f"Subtotal baris ke-{idx}"),
			f"Subtotal baris ke-{idx}",
		)
		grand_total = _validate_db_bounds(grand_total + line_total, "Grand total penerimaan")
		conv = uom_map.get(po_item.product) or _default_uom_conv()
		stock_qty, stock_unit_cost = _compute_converted_stock_movement(
			row["qty"], line_total, conv["conversion_factor"], idx
		)
		child_items.append(
			{
				"product": po_item.product,
				"po_item_ref": po_item.name,
				"qty": float(row["qty"]),
				"purchase_uom": conv["purchase_uom"],
				"conversion_factor": float(conv["conversion_factor"]),
				"stock_qty": float(stock_qty),
				"unit_cost": float(unit_cost),
				"line_total": float(line_total),
			}
		)
		movements.append(
			{"product": po_item.product, "qty_change": stock_qty, "unit_cost": stock_unit_cost}
		)

	for po_item in po_items:
		if po_item.name in pending_by_ref:
			updated = _to_qty_decimal(po_item.received_qty, "Qty diterima") + pending_by_ref[po_item.name]
			po_item.received_qty = float(updated)
			po_item["_received_qty_updated"] = True

	return child_items, movements, grand_total


def _match_po_item(po_no: str, row: dict, idx: int, by_ref: dict, by_product: dict):
	if row["po_item_ref"]:
		po_item = by_ref.get(row["po_item_ref"])
		if not po_item:
			frappe.throw(
				f"Referensi item PO '{row['po_item_ref']}' tidak ditemukan pada PO {po_no}.",
				frappe.ValidationError,
			)
		if row["product"] and row["product"].lower() != po_item.product.lower():
			frappe.throw(
				f"Produk baris ke-{idx} tidak sesuai dengan item PO '{row['po_item_ref']}'.",
				frappe.ValidationError,
			)
		return po_item

	if not row["product"]:
		frappe.throw(f"Produk atau po_item_ref pada baris ke-{idx} wajib diisi.", frappe.ValidationError)
	matches = by_product.get(row["product"].lower(), [])
	if not matches:
		frappe.throw(
			f"Produk '{row['product']}' tidak terdapat pada PO {po_no}.",
			frappe.ValidationError,
		)
	if len(matches) > 1:
		frappe.throw(
			f"Produk '{row['product']}' muncul lebih dari sekali pada PO {po_no}. Wajib sertakan po_item_ref.",
			frappe.ValidationError,
		)
	return matches[0]


def _build_standalone_receipt_items(outlet: str, items: list[dict]) -> tuple[list[dict], list[dict], Decimal]:
	product_names = []
	for idx, row in enumerate(items, start=1):
		if not row["product"]:
			frappe.throw(f"Produk baris ke-{idx} wajib diisi.", frappe.ValidationError)
		if row["unit_cost"] is None:
			frappe.throw(f"Biaya satuan baris ke-{idx} wajib diisi.", frappe.ValidationError)
		product_names.append(row["product"])
	products_by_key = _fetch_outlet_products_map(outlet, product_names)
	uom_map = _fetch_product_uom_conversion_map(outlet, [p.name for p in products_by_key.values()])

	child_items = []
	movements = []
	grand_total = _ZERO
	for idx, row in enumerate(items, start=1):
		prod = products_by_key[row["product"].lower()]
		unit_cost = row["unit_cost"]
		line_total = _validate_db_bounds(
			_round_idr(row["qty"] * unit_cost, f"Subtotal baris ke-{idx}"),
			f"Subtotal baris ke-{idx}",
		)
		grand_total = _validate_db_bounds(grand_total + line_total, "Grand total penerimaan")
		conv = uom_map.get(prod.name) or _default_uom_conv()
		stock_qty, stock_unit_cost = _compute_converted_stock_movement(
			row["qty"], line_total, conv["conversion_factor"], idx
		)
		child_items.append(
			{
				"product": prod.name,
				"po_item_ref": None,
				"qty": float(row["qty"]),
				"purchase_uom": conv["purchase_uom"],
				"conversion_factor": float(conv["conversion_factor"]),
				"stock_qty": float(stock_qty),
				"unit_cost": float(unit_cost),
				"line_total": float(line_total),
			}
		)
		movements.append({"product": prod.name, "qty_change": stock_qty, "unit_cost": stock_unit_cost})
	return child_items, movements, grand_total


def _parse_payment_payload(payload: dict) -> dict:
	purchase_order = optional_str(payload.get("purchase_order"), "Purchase Order")
	purchase_receipt = optional_str(payload.get("purchase_receipt"), "Purchase Receipt")
	if not purchase_order and not purchase_receipt:
		frappe.throw(
			"Pembayaran harus dikaitkan ke Purchase Order atau Purchase Receipt.",
			frappe.ValidationError,
		)
	raw_amount = _parse_cost_decimal(payload.get("amount"), "Nominal pembayaran")
	amount = _validate_db_bounds(_round_idr(raw_amount, "Nominal pembayaran"), "Nominal pembayaran")
	if amount <= _ZERO:
		frappe.throw("Nominal pembayaran harus lebih besar dari 0.", frappe.ValidationError)
	return {
		"supplier": optional_str(payload.get("supplier"), "Supplier"),
		"purchase_order": purchase_order,
		"purchase_receipt": purchase_receipt,
		"payment_date": _parse_required_date(payload.get("payment_date"), "Tanggal pembayaran", default=today()),
		"amount": amount,
		"payment_method_name": require_str(payload.get("payment_method_name"), "Metode pembayaran"),
		"reference_no": optional_str(payload.get("reference_no"), "Nomor referensi") or "",
		"proof_file": optional_str(payload.get("proof_file"), "Bukti pembayaran"),
		"notes": optional_str(payload.get("notes"), "Catatan") or "",
	}


def _validate_payment_targets(outlet: str, spec: dict, po_doc, rcpt_doc) -> str:
	if po_doc and po_doc.status not in ("Ordered", "Completed"):
		frappe.throw(
			"Pembayaran hanya dapat dicatat untuk Purchase Order berstatus Ordered atau Completed.",
			frappe.ValidationError,
		)
	if rcpt_doc and rcpt_doc.status != "Posted":
		frappe.throw(
			"Pembayaran tidak dapat dicatat untuk Purchase Receipt yang sudah dibatalkan.",
			frappe.ValidationError,
		)
	if rcpt_doc and po_doc and rcpt_doc.purchase_order != po_doc.name:
		frappe.throw(
			"Purchase Receipt tidak sesuai dengan Purchase Order yang dipilih.",
			frappe.ValidationError,
		)
	if rcpt_doc and not po_doc and rcpt_doc.purchase_order:
		frappe.throw(
			"Status keterkaitan Purchase Receipt berubah. Silakan ulangi pembayaran.",
			frappe.ValidationError,
		)

	expected_supplier = rcpt_doc.supplier if rcpt_doc else po_doc.supplier
	if po_doc and rcpt_doc and po_doc.supplier != rcpt_doc.supplier:
		frappe.throw(
			"Supplier pada Purchase Receipt dan Purchase Order tidak cocok.",
			frappe.ValidationError,
		)
	if spec["supplier"]:
		supplier_row = _require_outlet_supplier(
			outlet, spec["supplier"], allow_revoked_global=(spec["supplier"] == expected_supplier)
		)
		if supplier_row.name != expected_supplier:
			frappe.throw(
				"Supplier pembayaran harus sama dengan supplier pada dokumen pembelian.",
				frappe.ValidationError,
			)
		supplier_name = supplier_row.name
	else:
		supplier_name = expected_supplier

	amount = spec["amount"]
	if rcpt_doc and amount > _round_idr(_to_decimal(rcpt_doc.outstanding_amount, "Sisa tagihan penerimaan")):
		frappe.throw(
			"Nominal pembayaran melebihi sisa tagihan Purchase Receipt.",
			frappe.ValidationError,
		)
	if po_doc and amount > _round_idr(_to_decimal(po_doc.outstanding_amount, "Sisa tagihan PO")):
		frappe.throw(
			"Nominal pembayaran melebihi sisa tagihan Purchase Order.",
			frappe.ValidationError,
		)
	return supplier_name


def _apply_payment_to_doc(doc, amount: Decimal) -> None:
	doctype = doc.get("doctype")
	new_paid = _validate_db_bounds(
		_round_idr(_to_decimal(doc.paid_amount, "Nominal dibayar") + amount, "Nominal dibayar"),
		"Nominal dibayar",
	)
	new_outstanding = max(
		_ZERO,
		_round_idr(_to_decimal(doc.outstanding_amount, "Sisa tagihan") - amount, "Sisa tagihan"),
	)
	updates = {
		"paid_amount": float(new_paid),
		"outstanding_amount": float(new_outstanding),
		"payment_status": "Lunas" if new_outstanding <= _ZERO else "Sebagian",
	}
	frappe.db.set_value(doctype, doc.name, updates)
	doc.update(updates)


def _compute_po_receipt_status(items: list) -> str:
	if not items:
		return "Belum"
	total_received = _ZERO
	all_full = True
	for row in items:
		ordered = _to_qty_decimal(row.qty, "Qty pesanan")
		received = _to_qty_decimal(row.received_qty, "Qty diterima")
		total_received += received
		if received < ordered:
			all_full = False
	if all_full and total_received > _ZERO:
		return "Penuh"
	if total_received > _ZERO:
		return "Sebagian"
	return "Belum"


def _query_payable_pos(outlet: str, supplier: str | None) -> list:
	table = frappe.qb.DocType("POS 2 Purchase Order")
	query = (
		frappe.qb.from_(table)
		.select(
			table.name,
			table.po_no,
			table.supplier,
			table.order_date,
			table.status,
			table.payment_status,
			table.grand_total,
			table.paid_amount,
			table.outstanding_amount,
			table.is_hq_order,
		)
		.where(table.outlet == outlet)
		.where(table.status.isin(["Ordered", "Completed"]))
	)
	if supplier:
		query = query.where(table.supplier == supplier)
	return query.run(as_dict=True)


def _query_payable_standalone_receipts(outlet: str, supplier: str | None) -> list:
	table = frappe.qb.DocType("POS 2 Purchase Receipt")
	query = (
		frappe.qb.from_(table)
		.select(
			table.name,
			table.receipt_no,
			table.supplier,
			table.receipt_date,
			table.status,
			table.payment_status,
			table.grand_total,
			table.paid_amount,
			table.outstanding_amount,
		)
		.where(table.outlet == outlet)
		.where(table.status == "Posted")
		.where(table.purchase_order.isnull() | (table.purchase_order == ""))
	)
	if supplier:
		query = query.where(table.supplier == supplier)
	return query.run(as_dict=True)


def _serialize_payable_po(row, supplier_names: dict[str, str]) -> dict:
	return {
		"doctype": "POS 2 Purchase Order",
		"name": row.name,
		"doc_no": row.po_no,
		"supplier": row.supplier,
		"supplier_name": supplier_names.get(row.supplier, row.supplier),
		"doc_date": row.order_date,
		"status": row.status,
		"payment_status": row.payment_status,
		"grand_total": float(_round_idr(_to_decimal(row.grand_total, "Grand total"))),
		"paid_amount": float(_round_idr(_to_decimal(row.paid_amount, "Nominal dibayar"))),
		"outstanding_amount": float(_round_idr(_to_decimal(row.outstanding_amount, "Sisa tagihan"))),
		"is_hq_order": cint(row.is_hq_order),
	}


def _serialize_payable_receipt(row, supplier_names: dict[str, str]) -> dict:
	return {
		"doctype": "POS 2 Purchase Receipt",
		"name": row.name,
		"doc_no": row.receipt_no,
		"supplier": row.supplier,
		"supplier_name": supplier_names.get(row.supplier, row.supplier),
		"doc_date": row.receipt_date,
		"status": row.status,
		"payment_status": row.payment_status,
		"grand_total": float(_round_idr(_to_decimal(row.grand_total, "Grand total"))),
		"paid_amount": float(_round_idr(_to_decimal(row.paid_amount, "Nominal dibayar"))),
		"outstanding_amount": float(_round_idr(_to_decimal(row.outstanding_amount, "Sisa tagihan"))),
		"is_hq_order": 0,
	}


def _summarize_payables(items: list[dict]) -> dict:
	total_billed = _ZERO
	total_paid = _ZERO
	total_outstanding = _ZERO
	unpaid_count = 0
	for row in items:
		total_billed += _to_decimal(row["grand_total"], "Grand total")
		total_paid += _to_decimal(row["paid_amount"], "Nominal dibayar")
		outstanding = _to_decimal(row["outstanding_amount"], "Sisa tagihan")
		total_outstanding += outstanding
		if outstanding > _ZERO:
			unpaid_count += 1
	return {
		"total_billed": float(_round_idr(total_billed)),
		"total_paid": float(_round_idr(total_paid)),
		"total_outstanding": float(_round_idr(total_outstanding)),
		"unpaid_count": unpaid_count,
	}


def _serialize_po_header(row, supplier_names: dict[str, str], user_names: dict[str, str]) -> dict:
	data = {field: row.get(field) for field in PO_HEADER_FIELDS}
	data["notes"] = data["notes"] or ""
	data["shortage_closed"] = cint(data.get("shortage_closed"))
	data["shortage_close_reason"] = data.get("shortage_close_reason") or ""
	data["shortage_closed_by"] = data.get("shortage_closed_by") or None
	data["shortage_closed_at"] = data.get("shortage_closed_at") or None
	data["hq_warehouse"] = data.get("hq_warehouse") or ""
	data["hq_sales_order"] = data["hq_sales_order"] or ""
	data["hq_so_status"] = data["hq_so_status"] or ""
	data["hq_delivery_status"] = data["hq_delivery_status"] or ""
	data["hq_invoice_status"] = data["hq_invoice_status"] or ""
	data["hq_sync_error"] = data["hq_sync_error"] or ""
	data["is_hq_order"] = cint(data["is_hq_order"])
	data["grand_total"] = float(_round_idr(_to_decimal(data["grand_total"], "Grand total PO")))
	data["paid_amount"] = float(_round_idr(_to_decimal(data["paid_amount"], "Nominal dibayar")))
	data["outstanding_amount"] = float(_round_idr(_to_decimal(data["outstanding_amount"], "Sisa tagihan")))
	data["supplier_name"] = supplier_names.get(data["supplier"], data["supplier"])
	data["created_by_name"] = (
		user_names.get(data["created_by"], data["created_by"]) if data["created_by"] else None
	)
	return data


def _serialize_purchase_order(po_doc) -> dict:
	supplier_names = _fetch_supplier_names(po_doc.outlet, [po_doc.supplier])
	user_names = _fetch_user_full_names([po_doc.created_by])
	po_rows = po_doc.get("items") or []
	uom_map = _fetch_product_uom_conversion_map(po_doc.outlet, [row.product for row in po_rows if row.product])
	data = _serialize_po_header(po_doc, supplier_names, user_names)
	data["items"] = [
		{
			"name": row.name,
			"product": row.product,
			"item_name_snapshot": row.item_name_snapshot or row.product,
			"hq_item_code": row.hq_item_code or "",
			"unit_name": (uom_map.get(row.product) or {}).get("unit_name", ""),
			"purchase_uom": (uom_map.get(row.product) or {}).get("purchase_uom", ""),
			"conversion_factor": float((uom_map.get(row.product) or _default_uom_conv())["conversion_factor"]),
			"qty": float(_to_qty_decimal(row.qty, "Qty")),
			"received_qty": float(_to_qty_decimal(row.received_qty, "Qty diterima")),
			"unit_cost": float(_to_decimal(row.unit_cost, "Harga satuan")),
			"line_total": float(_round_idr(_to_decimal(row.line_total, "Subtotal baris"))),
		}
		for row in po_rows
	]
	receipts = frappe.get_all(
		"POS 2 Purchase Receipt",
		filters={"outlet": po_doc.outlet, "purchase_order": po_doc.name},
		fields=[
			"name",
			"receipt_no",
			"receipt_date",
			"status",
			"payment_status",
			"grand_total",
			"paid_amount",
			"outstanding_amount",
			"proof_file",
			"skip_stock_update",
			"notes",
			"created_by",
		],
		order_by="receipt_date desc, creation desc",
	)
	receipt_users = _fetch_user_full_names([r.created_by for r in receipts])
	data["receipts"] = [
		{
			**row,
			"proof_file": row.proof_file or None,
			"skip_stock_update": cint(row.skip_stock_update),
			"notes": row.notes or "",
			"created_by_name": receipt_users.get(row.created_by, row.created_by) if row.created_by else None,
			"grand_total": float(_round_idr(_to_decimal(row.grand_total, "Grand total penerimaan"))),
			"paid_amount": float(_round_idr(_to_decimal(row.paid_amount, "Nominal dibayar"))),
			"outstanding_amount": float(_round_idr(_to_decimal(row.outstanding_amount, "Sisa tagihan"))),
		}
		for row in receipts
	]
	payments = frappe.get_all(
		"POS 2 Purchase Payment",
		filters={"outlet": po_doc.outlet, "purchase_order": po_doc.name},
		fields=["name", "payment_no", "purchase_receipt", "payment_date", "amount", "payment_method_name", "reference_no"],
		order_by="payment_date desc, creation desc",
	)
	data["payments"] = [
		{
			**row,
			"amount": float(_round_idr(_to_decimal(row.amount, "Nominal pembayaran"))),
		}
		for row in payments
	]
	return data


def _serialize_receipt_header(
	row,
	supplier_names: dict[str, str],
	po_nos: dict[str, str],
	user_names: dict[str, str],
) -> dict:
	data = {field: row.get(field) for field in RECEIPT_HEADER_FIELDS}
	data["proof_file"] = data.get("proof_file") or None
	data["skip_stock_update"] = cint(data.get("skip_stock_update"))
	data["notes"] = data["notes"] or ""
	data["grand_total"] = float(_round_idr(_to_decimal(data["grand_total"], "Grand total penerimaan")))
	data["paid_amount"] = float(_round_idr(_to_decimal(data["paid_amount"], "Nominal dibayar")))
	data["outstanding_amount"] = float(_round_idr(_to_decimal(data["outstanding_amount"], "Sisa tagihan")))
	data["supplier_name"] = supplier_names.get(data["supplier"], data["supplier"])
	data["po_no"] = po_nos.get(data["purchase_order"], data["purchase_order"]) if data["purchase_order"] else None
	data["created_by_name"] = (
		user_names.get(data["created_by"], data["created_by"]) if data["created_by"] else None
	)
	return data


def _serialize_purchase_receipt(rcpt_doc) -> dict:
	rows = rcpt_doc.get("items") or []
	product_names = _fetch_label_map("POS 2 Product", rcpt_doc.outlet, [r.product for r in rows], "product_name")
	uom_map = _fetch_product_uom_conversion_map(rcpt_doc.outlet, [r.product for r in rows if r.product])
	supplier_names = _fetch_supplier_names(rcpt_doc.outlet, [rcpt_doc.supplier])
	po_nos = _fetch_label_map("POS 2 Purchase Order", rcpt_doc.outlet, [rcpt_doc.purchase_order], "po_no")
	user_names = _fetch_user_full_names([rcpt_doc.created_by])
	data = _serialize_receipt_header(rcpt_doc, supplier_names, po_nos, user_names)
	data["items"] = []
	for row in rows:
		conv = uom_map.get(row.product) or _default_uom_conv()
		qty_dec = _to_qty_decimal(row.qty, "Qty")
		cf_val = float(row.get("conversion_factor") or 0) or 1.0
		stock_qty_val = float(row.get("stock_qty") or 0) or float(qty_dec)
		data["items"].append(
			{
				"name": row.name,
				"product": row.product,
				"product_name": product_names.get(row.product, row.product),
				"po_item_ref": row.po_item_ref or None,
				"qty": float(qty_dec),
				"purchase_uom": (row.get("purchase_uom") or "").strip() or conv["purchase_uom"],
				"conversion_factor": cf_val,
				"stock_qty": stock_qty_val,
				"unit_name": conv["unit_name"],
				"unit_cost": float(_to_decimal(row.unit_cost, "Biaya satuan")),
				"line_total": float(_round_idr(_to_decimal(row.line_total, "Subtotal baris"))),
			}
		)
	return data


def _serialize_payment_row(
	row,
	supplier_names: dict[str, str],
	po_nos: dict[str, str],
	rcpt_nos: dict[str, str],
	user_names: dict[str, str],
) -> dict:
	data = {field: row.get(field) for field in PAYMENT_FIELDS}
	data["reference_no"] = data["reference_no"] or ""
	data["proof_file"] = data["proof_file"] or None
	data["notes"] = data["notes"] or ""
	data["amount"] = float(_round_idr(_to_decimal(data["amount"], "Nominal pembayaran")))
	data["supplier_name"] = supplier_names.get(data["supplier"], data["supplier"])
	data["po_no"] = po_nos.get(data["purchase_order"], data["purchase_order"]) if data["purchase_order"] else None
	data["receipt_no"] = (
		rcpt_nos.get(data["purchase_receipt"], data["purchase_receipt"]) if data["purchase_receipt"] else None
	)
	data["created_by_name"] = (
		user_names.get(data["created_by"], data["created_by"]) if data["created_by"] else None
	)
	return data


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


def _query_suppliers(
	*,
	is_global: int,
	outlet: str | None,
	allowed_names: list[str] | None,
	search: str,
	show_inactive: bool,
) -> list:
	table = frappe.qb.DocType("POS 2 Supplier")
	query = (
		frappe.qb.from_(table)
		.select(*(table[field] for field in SUPPLIER_FIELDS))
		.where(table.is_global == is_global)
	)
	if outlet is not None:
		query = query.where(table.outlet == outlet)
	if allowed_names is not None:
		query = query.where(table.name.isin(allowed_names))
	if not show_inactive:
		query = query.where(table.is_active == 1)
	if search:
		pattern = f"%{_escape_like(search)}%"
		query = query.where(table.supplier_name.like(pattern) | table.phone.like(pattern))
	return (
		query.orderby(table.supplier_name, order=Order.asc)
		.orderby(table.name, order=Order.asc)
		.limit(LIST_LIMIT)
		.run(as_dict=True)
	)


def _serialize_supplier_row(
	row,
	*,
	outlet: str,
	is_admin: bool,
	allowed_map: dict[str, list[str]],
) -> dict:
	data = {field: row.get(field) for field in SUPPLIER_FIELDS}
	is_global = 1 if cint(data.get("is_global")) else 0
	is_hq = 1 if cint(data.get("is_hq_supplier")) else 0
	data["is_global"] = is_global
	data["applies_to_all_frc"] = 1 if (is_global and is_hq) else 0
	data["can_edit"] = 1 if is_admin else 0
	if is_global:
		if is_admin:
			outlets = list(allowed_map.get(data["name"], []))
			data["allowed_outlets"] = outlets
			data["allowed_outlet_count"] = len(outlets)
		else:
			data["allowed_outlets"] = [outlet]
			data["allowed_outlet_count"] = 1
	else:
		data["allowed_outlets"] = []
		data["allowed_outlet_count"] = 0
	return data


def _load_or_new_supplier_doc(outlet: str, payload: dict):
	raw_name = payload.get("name")
	if raw_name:
		clean_name = require_str(raw_name, "Supplier")
		existing = frappe.db.get_value(
			"POS 2 Supplier", clean_name, ["name", "outlet", "is_global"], as_dict=True
		)
		if not existing:
			frappe.throw(f"Supplier '{clean_name}' tidak ditemukan.", frappe.DoesNotExistError)
		if cint(existing.is_global):
			require_global_admin()
			if "is_global" in payload and not _parse_flag(payload["is_global"], "Supplier global"):
				frappe.throw(
					"Cakupan supplier (Global/Lokal) tidak dapat diubah setelah dibuat.",
					frappe.ValidationError,
				)
			return frappe.get_doc("POS 2 Supplier", existing.name)
		if "is_global" in payload and _parse_flag(payload["is_global"], "Supplier global"):
			frappe.throw(
				"Cakupan supplier (Global/Lokal) tidak dapat diubah setelah dibuat.",
				frappe.ValidationError,
			)
		return _get_or_new_doc("POS 2 Supplier", outlet, existing.name, "Supplier")

	want_global = (
		bool(_parse_flag(payload["is_global"], "Supplier global")) if "is_global" in payload else False
	)
	if want_global:
		require_global_admin()
		doc = frappe.new_doc("POS 2 Supplier")
		doc.is_global = 1
		return doc
	doc = _get_or_new_doc("POS 2 Supplier", outlet, None, "Supplier")
	doc.is_global = 0
	return doc


def _parse_allowed_outlets(raw_value) -> list[str]:
	if raw_value is None:
		return []
	items = parse_list_arg(raw_value, "Daftar outlet yang diizinkan")
	cleaned: list[str] = []
	seen: set[str] = set()
	for raw in items:
		code = require_str(raw, "Outlet")
		if code in seen:
			continue
		if not frappe.db.exists("POS 2 Outlet", code):
			frappe.throw(f"Outlet '{code}' tidak ditemukan.", frappe.DoesNotExistError)
		seen.add(code)
		cleaned.append(code)
	return cleaned


def _require_outlet_supplier(outlet: str, supplier: str, *, allow_revoked_global: bool = False):
	clean_name = require_str(supplier, "Supplier")
	row = frappe.db.get_value(
		"POS 2 Supplier",
		clean_name,
		["name", "outlet", "supplier_name", "is_hq_supplier", "is_global"],
		as_dict=True,
	)
	if not row:
		frappe.throw(f"Supplier '{clean_name}' tidak ditemukan.", frappe.DoesNotExistError)
	if is_supplier_allowed_for_outlet(row, outlet, allow_revoked_global=allow_revoked_global):
		return row
	if cint(row.is_global):
		frappe.throw(
			f"Supplier global ini tidak diizinkan bertransaksi dengan outlet {outlet}.",
			frappe.ValidationError,
		)
	frappe.throw(f"Supplier '{row.name}' bukan milik outlet {outlet}.", frappe.PermissionError)


def _validate_optional_outlet_supplier(outlet: str, supplier: str | None) -> str | None:
	clean_name = optional_str(supplier, "Supplier")
	if not clean_name:
		return None
	row = frappe.db.get_value("POS 2 Supplier", clean_name, ["name", "outlet", "is_global"], as_dict=True)
	if not row:
		frappe.throw(f"Supplier '{clean_name}' tidak ditemukan.", frappe.DoesNotExistError)
	if not cint(row.is_global):
		if row.outlet != outlet:
			frappe.throw(f"Supplier '{clean_name}' bukan milik outlet {outlet}.", frappe.PermissionError)
		return row.name
	if is_supplier_allowed_for_outlet(row, outlet):
		return row.name
	has_history = any(
		frappe.db.exists(doctype, {"outlet": outlet, "supplier": row.name})
		for doctype in ("POS 2 Purchase Order", "POS 2 Purchase Receipt", "POS 2 Purchase Payment")
	)
	if has_history:
		return row.name
	frappe.throw(f"Supplier '{clean_name}' bukan milik outlet {outlet}.", frappe.PermissionError)


def _fetch_supplier_names(outlet: str, names: list[str | None]) -> dict[str, str]:
	unique_names = list(dict.fromkeys(name for name in names if name))
	if not unique_names:
		return {}
	rows = frappe.get_all(
		"POS 2 Supplier",
		filters={"name": ["in", unique_names]},
		fields=["name", "outlet", "is_global", "supplier_name"],
		limit=len(unique_names),
		ignore_permissions=True,
	)
	return {
		row.name: row.supplier_name or row.name
		for row in rows
		if row.outlet == outlet or cint(row.is_global)
	}


def _resolve_po_item_products(
	outlet: str,
	*,
	is_hq_order: int,
	items: list[dict],
	fail_closed_hq_prices: bool = False,
) -> tuple[list[dict], dict[str, dict]]:
	hq_only_rows = [row for row in items if not row.get("product") and row.get("hq_item_code")]
	if hq_only_rows and not is_hq_order:
		frappe.throw(
			"Pemilihan item HQ otomatis hanya berlaku untuk Purchase Order ke Supplier HQ.",
			frappe.ValidationError,
		)

	explicit_product_ids = [row["product"] for row in items if row.get("product")]
	products_by_key = _fetch_outlet_products_map(outlet, explicit_product_ids) if explicit_product_ids else {}
	if hq_only_rows:
		hq_products_by_code = _resolve_hq_codes_to_outlet_products(outlet, hq_only_rows)
		resolved_items = []
		for row in items:
			if row.get("product"):
				resolved_items.append(row)
				continue
			code_key = row["hq_item_code"].lower()
			prod_row = hq_products_by_code[code_key]
			products_by_key[prod_row.name.lower()] = prod_row
			resolved_items.append({**row, "product": prod_row.name})
	else:
		resolved_items = list(items)

	if is_hq_order:
		resolved_items = _apply_authoritative_hq_prices(
			outlet,
			resolved_items,
			products_by_key,
			fail_closed=fail_closed_hq_prices,
		)
	return resolved_items, products_by_key


def _apply_authoritative_hq_prices(
	outlet: str,
	items: list[dict],
	products_by_key: dict[str, dict],
	*,
	fail_closed: bool = False,
) -> list[dict]:
	"""Lock HQ PO unit costs to ERPNext Price List rates for Same-Site and configured Remote REST API outlets."""
	outlet_doc = frappe.get_doc("POS 2 Outlet", outlet)
	mode = (outlet_doc.hq_bridge_mode or "Off").strip()
	if mode not in ALLOWED_BRIDGE_MODES:
		return items
	if mode == "Remote REST API" and not (outlet_doc.hq_price_list or "").strip():
		return items

	codes: list[str] = []
	for row in items:
		prod = products_by_key.get((row.get("product") or "").lower())
		code = (row.get("hq_item_code") or (prod.hq_item_code if prod else None) or "").strip()
		if code:
			codes.append(code)
	if not codes:
		return items

	try:
		hq_meta_by_code = hq_bridge.fetch_hq_items_by_codes(outlet_doc, codes)
	except HQBridgeError as exc:
		if fail_closed:
			secrets = _extract_outlet_hq_secrets(outlet_doc)
			frappe.throw(
				scrub_hq_error(f"Gagal memverifikasi harga resmi HQ: {exc}", secrets=secrets),
				frappe.ValidationError,
			)
		return items

	locked_items = []
	for row in items:
		prod = products_by_key.get((row.get("product") or "").lower())
		code = (row.get("hq_item_code") or (prod.hq_item_code if prod else None) or "").strip()
		meta = hq_meta_by_code.get(code.lower()) if code else None
		hq_rate = float(meta.get("hq_rate") or 0) if meta else 0.0
		if hq_rate > 0:
			locked_items.append({**row, "unit_cost": Decimal(str(hq_rate))})
		else:
			locked_items.append(row)
	return locked_items


def _resolve_hq_codes_to_outlet_products(outlet: str, hq_rows: list[dict]) -> dict[str, dict]:
	existing_rows = frappe.get_all(
		"POS 2 Product",
		filters={"outlet": outlet},
		fields=["name", "outlet", "product_name", "hq_item_code", "is_active"],
		limit=0,
	)
	active_by_code: dict[str, dict] = {}
	inactive_by_code: dict[str, dict] = {}
	used_names: set[str] = set()
	for row in existing_rows:
		used_names.add((row.product_name or "").strip().lower())
		code_key = (row.hq_item_code or "").strip().lower()
		if not code_key:
			continue
		if cint(row.is_active):
			active_by_code.setdefault(code_key, row)
		else:
			inactive_by_code.setdefault(code_key, row)

	resolved: dict[str, dict] = {}
	missing_codes: list[str] = []
	unit_cost_by_code: dict[str, Decimal] = {}
	for row in hq_rows:
		raw_code = row["hq_item_code"].strip()
		code_key = raw_code.lower()
		if code_key in active_by_code:
			resolved[code_key] = active_by_code[code_key]
			continue
		if code_key in inactive_by_code:
			archived = inactive_by_code[code_key]
			frappe.throw(
				f"Produk '{archived.product_name}' ({archived.hq_item_code}) berstatus arsip/nonaktif. "
				"Aktifkan kembali di Katalog → Produk, Harga & HPP sebelum memesan ulang.",
				frappe.ValidationError,
			)
		if code_key not in unit_cost_by_code:
			missing_codes.append(raw_code)
			unit_cost_by_code[code_key] = row["unit_cost"]

	if not missing_codes:
		return resolved

	outlet_doc = frappe.get_doc("POS 2 Outlet", outlet)
	hq_meta_by_code = hq_bridge.fetch_hq_items_by_codes(outlet_doc, missing_codes)
	for raw_code in missing_codes:
		code_key = raw_code.lower()
		meta = hq_meta_by_code.get(code_key)
		if not meta:
			frappe.throw(
				f"Item HQ '{raw_code}' tidak ditemukan atau tidak aktif pada server HQ.",
				frappe.ValidationError,
			)
		canonical_code = meta["hq_item_code"]
		base_name = (meta.get("item_name") or canonical_code).strip()
		product_name = (
			f"{base_name} ({canonical_code})" if base_name.lower() in used_names else base_name
		)
		used_names.add(product_name.lower())
		base_stock_uom = (meta.get("base_stock_uom") or meta.get("stock_uom") or "").strip()
		purchasing_uom = (meta.get("stock_uom") or base_stock_uom).strip()
		has_distinct_purchase_uom = bool(
			purchasing_uom and base_stock_uom and purchasing_uom.lower() != base_stock_uom.lower()
		)
		raw_cf = float(meta.get("conversion_factor") or 1.0)
		conversion_factor = raw_cf if (has_distinct_purchase_uom and raw_cf > 0) else 1.0
		purchase_uom_field = purchasing_uom if has_distinct_purchase_uom else ""
		unit_id = ensure_outlet_unit(outlet, base_stock_uom)
		hq_rate = float(meta.get("hq_rate") or 0)
		is_samesite = (outlet_doc.hq_bridge_mode or "Off").strip() == "Same-Site"
		initial_purchase_rate = (
			hq_rate if (is_samesite and hq_rate > 0) else (float(unit_cost_by_code[code_key]) or hq_rate)
		)
		initial_hpp = (
			round(initial_purchase_rate / conversion_factor, 4)
			if conversion_factor > 0
			else initial_purchase_rate
		)
		new_prod = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": outlet,
				"product_name": product_name,
				"unit": unit_id,
				"purchase_uom": purchase_uom_field,
				"purchase_conversion_factor": conversion_factor,
				"price": 0,
				"hpp": initial_hpp,
				"track_stock": 1,
				"show_in_pos": 0,
				"current_stock": 0,
				"hq_item_code": canonical_code,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		resolved[code_key] = frappe._dict(
			name=new_prod.name,
			outlet=outlet,
			product_name=new_prod.product_name,
			hq_item_code=new_prod.hq_item_code,
		)
	return resolved


def _default_uom_conv() -> dict:
	return {"unit_name": "", "purchase_uom": "", "conversion_factor": Decimal("1")}


def _fetch_product_uom_conversion_map(outlet: str, product_ids: list[str]) -> dict[str, dict]:
	unique_ids = list(dict.fromkeys(pid for pid in product_ids if pid))
	if not unique_ids:
		return {}
	prod_rows = frappe.get_all(
		"POS 2 Product",
		filters={"outlet": outlet, "name": ["in", unique_ids]},
		fields=["name", "unit", "purchase_uom", "purchase_conversion_factor"],
		limit=len(unique_ids),
	)
	unit_ids = list(dict.fromkeys(r.unit for r in prod_rows if r.unit))
	unit_names: dict[str, str] = {}
	if unit_ids:
		unit_rows = frappe.get_all(
			"POS 2 Unit",
			filters={"outlet": outlet, "name": ["in", unit_ids]},
			fields=["name", "unit_name"],
			limit=len(unit_ids),
		)
		unit_names = {u.name: (u.unit_name or "").strip() for u in unit_rows}

	result: dict[str, dict] = {}
	for row in prod_rows:
		stock_unit = unit_names.get(row.unit, "") if row.unit else ""
		raw_purchase_uom = (row.purchase_uom or "").strip()
		if raw_purchase_uom and (not stock_unit or raw_purchase_uom.lower() != stock_unit.lower()):
			raw_cf = _to_decimal(row.purchase_conversion_factor or 1, "Faktor konversi")
			cf = raw_cf if raw_cf > _ZERO else Decimal("1")
			purchase_uom = raw_purchase_uom
		else:
			cf = Decimal("1")
			purchase_uom = stock_unit
		result[row.name] = {
			"unit_name": stock_unit,
			"purchase_uom": purchase_uom,
			"conversion_factor": cf,
		}
	return result


def _compute_converted_stock_movement(
	purchase_qty: Decimal,
	line_total: Decimal,
	conversion_factor: Decimal,
	idx: int,
) -> tuple[Decimal, Decimal]:
	cf = conversion_factor if conversion_factor > _ZERO else Decimal("1")
	stock_qty = _validate_db_bounds(
		(purchase_qty * cf).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
		f"Qty stok baris ke-{idx}",
	)
	if stock_qty <= _ZERO:
		frappe.throw(f"Qty stok hasil konversi baris ke-{idx} tidak valid.", frappe.ValidationError)
	stock_unit_cost = _validate_db_bounds(
		(line_total / stock_qty).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
		f"Biaya satuan stok baris ke-{idx}",
	)
	return stock_qty, stock_unit_cost


def _fetch_outlet_products_map(outlet: str, product_names: list[str]) -> dict[str, dict]:
	unique_names = sorted(set(product_names))
	rows = frappe.get_all(
		"POS 2 Product",
		filters={"name": ["in", unique_names]},
		fields=["name", "outlet", "product_name", "hq_item_code"],
		limit=len(unique_names),
	)
	by_key = {row.name.lower(): row for row in rows}
	for name in unique_names:
		row = by_key.get(name.lower())
		if not row:
			frappe.throw(f"Produk '{name}' tidak ditemukan.", frappe.DoesNotExistError)
		if row.outlet != outlet:
			frappe.throw(f"Produk '{row.name}' bukan milik outlet {outlet}.", frappe.PermissionError)
	return by_key


def _validate_optional_outlet_doc(outlet: str, doctype: str, name: str | None, label: str) -> str | None:
	clean_name = optional_str(name, label)
	if not clean_name:
		return None
	row = frappe.db.get_value(doctype, clean_name, ["name", "outlet"], as_dict=True)
	if not row:
		frappe.throw(f"{label} '{clean_name}' tidak ditemukan.", frappe.DoesNotExistError)
	if row.outlet != outlet:
		frappe.throw(f"{label} '{row.name}' bukan milik outlet {outlet}.", frappe.PermissionError)
	return row.name


def _get_scoped_doc(doctype: str, outlet: str, name: str, label: str):
	clean_name = require_str(name, label)
	doc_outlet = frappe.db.get_value(doctype, clean_name, "outlet")
	if not doc_outlet:
		frappe.throw(f"{label} '{clean_name}' tidak ditemukan.", frappe.DoesNotExistError)
	if doc_outlet != outlet:
		frappe.throw(f"{label} '{clean_name}' bukan milik outlet {outlet}.", frappe.PermissionError)
	doc = frappe.get_doc(doctype, clean_name)
	if doc.outlet != outlet:
		frappe.throw(f"{label} '{clean_name}' bukan milik outlet {outlet}.", frappe.PermissionError)
	return doc


def _lock_scoped_doc(doctype: str, outlet: str, name: str, label: str):
	clean_name = require_str(name, label)
	if doctype == "POS 2 Purchase Order":
		columns = _LOCKED_PO_COLUMNS
	elif doctype == "POS 2 Purchase Receipt":
		columns = _LOCKED_RECEIPT_COLUMNS
	else:
		frappe.throw(f"Tipe dokumen kunci tidak didukung: {doctype}.", frappe.ValidationError)

	cols_sql = ", ".join(f"`{col}`" for col in columns)
	# Fetch full row under FOR UPDATE so callers never act on a stale REPEATABLE READ snapshot.
	rows = frappe.db.sql(
		f"SELECT {cols_sql} FROM `tab{doctype}` WHERE name = %s FOR UPDATE",
		(clean_name,),
		as_dict=True,
	)
	if not rows:
		frappe.throw(f"{label} '{clean_name}' tidak ditemukan.", frappe.DoesNotExistError)
	row = rows[0]
	if row.outlet != outlet:
		frappe.throw(f"{label} '{row.name}' bukan milik outlet {outlet}.", frappe.PermissionError)
	row["doctype"] = doctype

	if doctype == "POS 2 Purchase Order":
		item_cols_sql = ", ".join(f"`{col}`" for col in _LOCKED_PO_ITEM_COLUMNS)
		row["items"] = frappe.db.sql(
			f"SELECT {item_cols_sql} FROM `tabPOS 2 Purchase Order Item` "
			"WHERE parent = %s AND parenttype = 'POS 2 Purchase Order' AND parentfield = 'items' "
			"ORDER BY idx ASC FOR UPDATE",
			(row.name,),
			as_dict=True,
		)
	return row


def _replace_po_items(po_name: str, child_items: list[dict]) -> list:
	frappe.db.sql(
		"DELETE FROM `tabPOS 2 Purchase Order Item` "
		"WHERE parent = %s AND parenttype = 'POS 2 Purchase Order' AND parentfield = 'items'",
		(po_name,),
	)
	inserted = []
	for idx, item in enumerate(child_items, start=1):
		child = frappe.new_doc("POS 2 Purchase Order Item")
		child.update(
			{
				**item,
				"parent": po_name,
				"parenttype": "POS 2 Purchase Order",
				"parentfield": "items",
				"idx": idx,
			}
		)
		child.db_insert()
		inserted.append(frappe._dict(child.as_dict()))
	return inserted


def _persist_backfilled_hq_item_codes(items: list, codes_before: dict[str, str]) -> None:
	for row in items:
		new_code = (row.hq_item_code or "").strip()
		if new_code and new_code != codes_before.get(row.name, ""):
			frappe.db.set_value("POS 2 Purchase Order Item", row.name, "hq_item_code", new_code)


def _extract_outlet_hq_secrets(outlet_doc) -> tuple[str, ...]:
	api_key = (outlet_doc.hq_api_key or "").strip()
	api_secret = (outlet_doc.get_password("hq_api_secret", raise_exception=False) or "").strip()
	webhook_secret = (outlet_doc.get_password("hq_webhook_secret", raise_exception=False) or "").strip()
	return (
		f"{api_key}:{api_secret}" if (api_key and api_secret) else "",
		api_key,
		api_secret,
		webhook_secret,
	)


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


def _validate_optional_enum(value: str | None, allowed: tuple[str, ...], label: str) -> str | None:
	cleaned = optional_str(value, label)
	if cleaned and cleaned not in allowed:
		frappe.throw(f"{label} tidak valid: {cleaned}.", frappe.ValidationError)
	return cleaned


def _apply_date_range(query, column, parsed_from, parsed_to):
	if parsed_from:
		query = query.where(column >= parsed_from)
	if parsed_to:
		query = query.where(column <= parsed_to)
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


def _parse_required_date(value: str | None, label: str, *, default: str, allow_future: bool = False):
	cleaned = optional_str(value, label)
	parsed = _parse_optional_date(cleaned or default, label)
	if not allow_future and parsed and parsed > getdate(today()):
		frappe.throw(f"{label} tidak boleh melewati tanggal hari ini.", frappe.ValidationError)
	return parsed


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
	if not parsed or parsed == date(1, 1, 1):
		frappe.throw(f"{field_label} tidak valid.", frappe.ValidationError)
	return parsed


def _parse_qty_decimal(value, label: str) -> Decimal:
	parsed = _parse_cost_decimal(value, label)
	if parsed <= _ZERO:
		frappe.throw(f"{label} harus lebih besar dari 0.", frappe.ValidationError)
	if parsed < _MIN_QTY:
		frappe.throw(f"{label} terlalu kecil (minimum 0.000000001).", frappe.ValidationError)
	exponent = parsed.normalize().as_tuple().exponent
	if isinstance(exponent, int) and exponent < -9:
		frappe.throw(f"{label} maksimal memiliki 9 angka di belakang koma.", frappe.ValidationError)
	return parsed


def _parse_cost_decimal(value, label: str) -> Decimal:
	parse_float(value, label)
	raw = value.strip() if isinstance(value, str) else value
	parsed = _to_decimal(raw, label)
	if parsed < _ZERO:
		frappe.throw(f"{label} tidak boleh bernilai negatif.", frappe.ValidationError)
	return _validate_db_bounds(parsed, label)


def _to_qty_decimal(value, label: str = "Qty") -> Decimal:
	return _to_decimal(value, label).quantize(_QTY_QUANT, rounding=ROUND_HALF_UP)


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
