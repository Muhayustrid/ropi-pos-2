import csv
import io
import json
import re
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import frappe
from frappe.query_builder import Order
from frappe.utils import cint, getdate, now_datetime

from ropi_pos_2.api.common import (
	escape_spreadsheet_cell,
	next_document_number,
	optional_str,
	parse_flag,
	parse_float,
	parse_list_arg,
	parse_optional_int,
	pos2_api_context,
	require_str,
)
from ropi_pos_2.api.refund_codes import validate_and_consume_refund_code
from ropi_pos_2.inventory_engine import apply_stock_movements
from ropi_pos_2.ropi_pos_2.doctype.pos_2_order.pos_2_order import VALID_ORDER_STATUSES
from ropi_pos_2.security import ROLE_CASHIER, ROLE_MANAGER, require_outlet_access
from ropi_pos_2.validation import normalize_code

ORDER_BASE_FIELDS = (
	"name",
	"order_no",
	"outlet",
	"shift",
	"cashier",
	"order_datetime",
	"is_training_order",
	"status",
	"is_return",
	"return_against",
	"restore_stock_on_return",
	"queue_number",
	"buyer_name",
	"customer",
	"order_note",
	"subtotal",
	"discount_source",
	"promo",
	"coupon",
	"discount_label",
	"discount_amount",
	"service_charge_amount",
	"tax_amount",
	"rounding_adjustment",
	"grand_total",
	"payment_method",
	"payment_method_name",
	"payment_category",
	"tender_amount",
	"change_amount",
	"void_reason",
	"voided_by",
	"voided_at",
	"return_reason",
	"refund_code_used",
)
ORDER_HPP_FIELDS = ("total_hpp", "gross_profit")
ORDER_MONEY_FIELDS = (
	"subtotal",
	"discount_amount",
	"service_charge_amount",
	"tax_amount",
	"rounding_adjustment",
	"grand_total",
	"tender_amount",
	"change_amount",
)
ORDER_ITEM_BASE_FIELDS = (
	"name",
	"product",
	"package",
	"is_package",
	"item_name_snapshot",
	"qty",
	"unit_price",
	"line_discount",
	"line_total",
	"item_note",
	"package_selections_json",
	"recipe_deductions_json",
	"source_order_item",
)
ORDER_ITEM_HPP_FIELDS = ("unit_hpp_snapshot", "total_hpp")
REVERSIBLE_TOTAL_FIELDS = (
	"subtotal",
	"discount_amount",
	"service_charge_amount",
	"tax_amount",
	"rounding_adjustment",
	"grand_total",
	"total_hpp",
	"gross_profit",
)
_OUTLET_POLICY_FIELDS = (
	"name",
	"allow_cashier_void",
	"require_cashier_refund_code",
	"require_shift",
	"is_training",
)
_LOCKED_ORDER_FIELDS = (
	*ORDER_BASE_FIELDS,
	*ORDER_HPP_FIELDS,
)
_LOCKED_ITEM_FIELDS = (
	*ORDER_ITEM_BASE_FIELDS,
	*ORDER_ITEM_HPP_FIELDS,
	"idx",
)
_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_MIN_DATE = date(1, 1, 1)
_ZERO = Decimal("0")
_ONE = Decimal("1")
_CENT = Decimal("0.01")
_MIN_QTY = Decimal("0.000000001")
_MAX_ABS_DECIMAL = Decimal("1e18")
# Cap below 1e12 so float64 values never round up to decimal(21,9) overflow.
_MAX_DB_DECIMAL = Decimal("999999999999")
_EXPORT_LIMIT = 5000


@frappe.whitelist(methods=["GET", "POST"])
def list_orders(
	outlet: str,
	search: str | None = None,
	status: str | None = None,
	payment_method: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
	shift: str | None = None,
	# Include bool so Frappe's Pydantic layer does not coerce True/False before parse_optional_int.
	limit: bool | int | str = 50,
) -> list:
	clean_outlet, access, _ = _require_outlet(outlet, min_role=ROLE_CASHIER)
	include_hpp = access["role_level"] != ROLE_CASHIER
	clamped_limit = max(1, min(200, parse_optional_int(limit, "Batas data", default=50)))
	rows = _query_orders(
		clean_outlet=clean_outlet,
		include_hpp=include_hpp,
		search=search,
		status=status,
		payment_method=payment_method,
		date_from=date_from,
		date_to=date_to,
		shift=shift,
		limit=clamped_limit,
	)
	return _serialize_order_list(clean_outlet, rows, include_hpp=include_hpp)


@frappe.whitelist(methods=["GET", "POST"])
def get_order_detail(outlet: str, order: str) -> dict:
	clean_outlet, access, outlet_row = _require_outlet(outlet, min_role=ROLE_CASHIER)
	clean_order = require_str(order, "Order")
	return _build_order_detail(clean_outlet, clean_order, access, outlet_row)


@frappe.whitelist(methods=["POST"])
def void_order(
	outlet: str,
	order: str,
	void_reason: str,
	refund_code: str | None = None,
) -> dict:
	clean_outlet, access, _ = _require_outlet(outlet, min_role=ROLE_CASHIER)
	clean_order = require_str(order, "Order")
	clean_reason = require_str(void_reason, "Alasan void")

	savepoint = "pos2_void_order"
	frappe.db.savepoint(savepoint)
	try:
		peek = frappe.db.get_value(
			"POS 2 Order",
			clean_order,
			["name", "outlet", "shift", "payment_category"],
			as_dict=True,
		)
		if not peek:
			frappe.throw(f"Order '{clean_order}' tidak ditemukan.", frappe.DoesNotExistError)
		if peek.outlet != clean_outlet:
			frappe.throw(f"Order '{clean_order}' bukan milik outlet {clean_outlet}.", frappe.PermissionError)

		# Global lock order: Outlet -> Shift -> Order -> Coupon -> Refund Code -> Product.
		locked_outlet = _lock_outlet(clean_outlet)
		if access["role_level"] == ROLE_CASHIER and not cint(locked_outlet.allow_cashier_void):
			frappe.throw("Kasir tidak diizinkan melakukan void order.", frappe.PermissionError)

		assigned_shift = _lock_shift_for_void(clean_outlet, peek, locked_outlet)
		locked_order, locked_items = _lock_order_for_void(clean_outlet, peek)

		if locked_order.coupon:
			_lock_and_decrement_coupon(clean_outlet, locked_order.coupon)

		void_dt = now_datetime()
		consumed_refund_code = ""
		if access["role_level"] == ROLE_CASHIER and cint(locked_outlet.require_cashier_refund_code):
			consumed_refund_code = validate_and_consume_refund_code(
				clean_outlet,
				refund_code,
				order_name=locked_order.name,
				actor=frappe.session.user,
				now_dt=void_dt,
			)

		movements = _build_restore_movements(locked_items)
		if movements:
			apply_stock_movements(
				clean_outlet,
				movements,
				voucher_type="POS 2 Order",
				voucher_no=locked_order.name,
				posting_datetime=void_dt,
				allow_negative=True,
				update_hpp=False,
				notes=f"Void {locked_order.order_no or locked_order.name}: {clean_reason}",
			)

		updates = {
			"status": "Voided",
			"void_reason": clean_reason,
			"voided_by": frappe.session.user,
			"voided_at": void_dt,
			"refund_code_used": consumed_refund_code,
		}
		if assigned_shift:
			updates["shift"] = assigned_shift
		frappe.db.set_value("POS 2 Order", locked_order.name, updates)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	return _build_order_detail(clean_outlet, locked_order.name, access, locked_outlet)


@frappe.whitelist(methods=["POST"])
def create_return(
	outlet: str,
	order: str,
	items: list | str,
	return_reason: str,
	restore_stock_on_return: bool | int | str = 1,
	payment_method: str | None = None,
	refund_code: str | None = None,
) -> dict:
	clean_outlet, access, _ = _require_outlet(outlet, min_role=ROLE_CASHIER)
	clean_order = require_str(order, "Order")
	clean_reason = require_str(return_reason, "Alasan retur")
	restore_flag = bool(parse_flag(restore_stock_on_return, "Kembalikan stok"))
	requested_items = _parse_return_items(items)
	override_pm = optional_str(payment_method, "Metode pembayaran retur")

	savepoint = "pos2_create_return"
	frappe.db.savepoint(savepoint)
	try:
		peek = frappe.db.get_value("POS 2 Order", clean_order, ["name", "outlet"], as_dict=True)
		if not peek:
			frappe.throw(f"Order '{clean_order}' tidak ditemukan.", frappe.DoesNotExistError)
		if peek.outlet != clean_outlet:
			frappe.throw(f"Order '{clean_order}' bukan milik outlet {clean_outlet}.", frappe.PermissionError)

		return_dt = now_datetime()
		today_date = getdate(return_dt)

		# Global lock order: Outlet -> Shift -> Order -> Order numbering -> Product.
		locked_outlet = _lock_outlet(clean_outlet)
		active_shift_name = _lock_open_shift_for_return(clean_outlet, locked_outlet)

		orig_order, orig_items = _lock_order_for_return(clean_outlet, peek.name)
		prev_returns, prev_return_items = _lock_existing_returns(clean_outlet, orig_order.name)
		refund_pm = _resolve_refund_payment(clean_outlet, orig_order, override_pm, access)

		calc = _calculate_return_amounts(
			orig_order=orig_order,
			orig_items=orig_items,
			prev_returns=prev_returns,
			prev_return_items=prev_return_items,
			requested_items=requested_items,
		)
		# Allocate number after validation/calculation so failed returns never take sequence locks.
		order_no = next_document_number("POS 2 Order", "order_no", clean_outlet, "RET", today_date)
		ret_doc = _insert_return_order(
			clean_outlet=clean_outlet,
			order_no=order_no,
			return_dt=return_dt,
			active_shift_name=active_shift_name,
			orig_order=orig_order,
			refund_pm=refund_pm,
			return_reason=clean_reason,
			restore_flag=restore_flag,
			calc=calc,
		)
		if access["role_level"] == ROLE_CASHIER and cint(locked_outlet.require_cashier_refund_code):
			consumed_refund_code = validate_and_consume_refund_code(
				clean_outlet,
				refund_code,
				order_name=ret_doc.name,
				actor=frappe.session.user,
				now_dt=return_dt,
			)
			frappe.db.set_value("POS 2 Order", ret_doc.name, "refund_code_used", consumed_refund_code)

		if restore_flag:
			restore_items = [line["orig_item_with_ret_qty"] for line in calc["lines"]]
			movements = _build_restore_movements(restore_items)
			if movements:
				apply_stock_movements(
					clean_outlet,
					movements,
					voucher_type="POS 2 Order",
					voucher_no=ret_doc.name,
					posting_datetime=return_dt,
					allow_negative=True,
					update_hpp=False,
					notes=f"Retur {orig_order.order_no or orig_order.name}: {clean_reason}",
				)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	return _build_order_detail(clean_outlet, ret_doc.name, access, locked_outlet)


@frappe.whitelist(methods=["GET", "POST"])
def export_orders_csv(
	outlet: str,
	search: str | None = None,
	status: str | None = None,
	payment_method: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
) -> None:
	clean_outlet, access, _ = _require_outlet(outlet, min_role=ROLE_CASHIER)
	include_hpp = access["role_level"] != ROLE_CASHIER
	rows = _query_orders(
		clean_outlet=clean_outlet,
		include_hpp=include_hpp,
		search=search,
		status=status,
		payment_method=payment_method,
		date_from=date_from,
		date_to=date_to,
		shift=None,
		limit=_EXPORT_LIMIT,
	)
	serialized = _serialize_order_list(
		clean_outlet, rows, include_hpp=include_hpp, include_detail_meta=False
	)
	csv_bytes = _build_orders_csv(serialized, include_hpp=include_hpp)
	safe_outlet = re.sub(r"[^a-z0-9-]+", "-", clean_outlet.lower()).strip("-") or "outlet"
	frappe.local.response.update(
		{
			"filename": f"transaksi-{safe_outlet}.csv",
			"filecontent": csv_bytes,
			"type": "download",
			"content_type": "text/csv; charset=utf-8",
		}
	)


def _query_orders(
	*,
	clean_outlet: str,
	include_hpp: bool,
	search: str | None,
	status: str | None,
	payment_method: str | None,
	date_from: str | None,
	date_to: str | None,
	shift: str | None,
	limit: int,
) -> list[dict]:
	clean_status = optional_str(status, "Status order")
	if clean_status and clean_status not in VALID_ORDER_STATUSES:
		frappe.throw(f"Status order tidak valid: {clean_status}.", frappe.ValidationError)

	clean_pm = _validate_optional_scoped_doc(
		clean_outlet, "POS 2 Payment Method", payment_method, "Metode pembayaran"
	)
	clean_shift = _validate_optional_scoped_doc(clean_outlet, "POS 2 Shift", shift, "Shift")
	parsed_from, parsed_to = _parse_date_range(date_from, date_to)
	clean_search = optional_str(search, "Pencarian")

	fields = (*ORDER_BASE_FIELDS, *ORDER_HPP_FIELDS) if include_hpp else ORDER_BASE_FIELDS
	order_table = frappe.qb.DocType("POS 2 Order")
	query = (
		frappe.qb.from_(order_table)
		.select(*(order_table[f] for f in fields))
		.where(order_table.outlet == clean_outlet)
	)
	if clean_status:
		query = query.where(order_table.status == clean_status)
	if clean_pm:
		query = query.where(order_table.payment_method == clean_pm)
	if clean_shift:
		query = query.where(order_table.shift == clean_shift)
	if parsed_from:
		query = query.where(order_table.order_datetime >= f"{parsed_from.isoformat()} 00:00:00")
	if parsed_to:
		# Inclusive microsecond upper bound avoids date.max overflow on 9999-12-31.
		query = query.where(order_table.order_datetime <= f"{parsed_to.isoformat()} 23:59:59.999999")
	if clean_search:
		pattern = f"%{_escape_like(clean_search)}%"
		matched_customers = _find_matching_customers(clean_outlet, pattern)
		search_cond = order_table.order_no.like(pattern) | order_table.buyer_name.like(pattern)
		if matched_customers:
			search_cond = search_cond | order_table.customer.isin(matched_customers)
		query = query.where(search_cond)

	return (
		query.orderby(order_table.order_datetime, order=Order.desc)
		.orderby(order_table.creation, order=Order.desc)
		.orderby(order_table.name, order=Order.desc)
		.limit(limit)
		.run(as_dict=True)
	)


def _serialize_order_list(
	clean_outlet: str,
	rows: list[dict],
	*,
	include_hpp: bool,
	include_detail_meta: bool = True,
) -> list[dict]:
	if not rows:
		return []
	customer_names = _fetch_outlet_label_map(
		"POS 2 Customer", clean_outlet, [r.customer for r in rows], "customer_name"
	)
	if include_detail_meta:
		shift_statuses = _fetch_outlet_label_map(
			"POS 2 Shift", clean_outlet, [r.shift for r in rows], "status"
		)
		shift_labels = _fetch_outlet_label_map(
			"POS 2 Shift", clean_outlet, [r.shift for r in rows], "shift_label"
		)
		user_ids: list[str | None] = []
		for row in rows:
			user_ids.extend((row.cashier, row.voided_by))
		orders_with_returns = _fetch_orders_with_returns(clean_outlet, [r.name for r in rows])
	else:
		shift_statuses = {}
		shift_labels = {}
		user_ids = [r.cashier for r in rows]
		orders_with_returns = set()
	user_names = _fetch_user_full_names(user_ids)

	return [
		_serialize_order_header(
			row,
			include_hpp=include_hpp,
			customer_names=customer_names,
			shift_statuses=shift_statuses,
			shift_labels=shift_labels,
			user_names=user_names,
			has_returns=row.name in orders_with_returns,
		)
		for row in rows
	]


def _build_order_detail(clean_outlet: str, order_name: str, access: dict, outlet_row: dict) -> dict:
	include_hpp = access["role_level"] != ROLE_CASHIER
	order_fields = (*ORDER_BASE_FIELDS, *ORDER_HPP_FIELDS) if include_hpp else ORDER_BASE_FIELDS
	header = frappe.db.get_value("POS 2 Order", order_name, list(order_fields), as_dict=True)
	if not header:
		frappe.throw(f"Order '{order_name}' tidak ditemukan.", frappe.DoesNotExistError)
	if header.outlet != clean_outlet:
		frappe.throw(f"Order '{order_name}' bukan milik outlet {clean_outlet}.", frappe.PermissionError)

	item_fields = (*ORDER_ITEM_BASE_FIELDS, *ORDER_ITEM_HPP_FIELDS) if include_hpp else ORDER_ITEM_BASE_FIELDS
	items = frappe.get_all(
		"POS 2 Order Item",
		filters={"parent": header.name, "parenttype": "POS 2 Order", "parentfield": "items"},
		fields=list(item_fields),
		order_by="idx asc",
		limit=0,
	)

	linked_returns = _fetch_linked_returns(clean_outlet, header.name, include_hpp=include_hpp)
	return_items_by_parent = _fetch_items_for_orders([r.name for r in linked_returns], include_hpp=False)
	all_return_items = [item for grp in return_items_by_parent.values() for item in grp]

	if not cint(header.is_return):
		returned_by_item = _compute_returned_qty_by_item(items, all_return_items)
	else:
		returned_by_item = {}

	customer_names = _fetch_outlet_label_map("POS 2 Customer", clean_outlet, [header.customer], "customer_name")
	shift_statuses = _fetch_outlet_label_map("POS 2 Shift", clean_outlet, [header.shift], "status")
	shift_labels = _fetch_outlet_label_map("POS 2 Shift", clean_outlet, [header.shift], "shift_label")
	user_ids = [header.cashier, header.voided_by, *(r.cashier for r in linked_returns)]
	user_names = _fetch_user_full_names(user_ids)

	data = _serialize_order_header(
		header,
		include_hpp=include_hpp,
		customer_names=customer_names,
		shift_statuses=shift_statuses,
		shift_labels=shift_labels,
		user_names=user_names,
		has_returns=bool(linked_returns),
	)
	if header.return_against:
		data["return_against_order_no"] = frappe.db.get_value(
			"POS 2 Order",
			{"name": header.return_against, "outlet": clean_outlet},
			"order_no",
		)
	else:
		data["return_against_order_no"] = None

	serialized_items = []
	any_returnable = False
	for row in items:
		orig_qty = _to_decimal(row.qty)
		returned_qty = returned_by_item.get(row.name, _ZERO)
		remaining_qty = max(_ZERO, orig_qty - returned_qty) if not cint(header.is_return) else _ZERO
		if remaining_qty > _ZERO:
			any_returnable = True
		serialized_items.append(
			_serialize_order_item(
				row,
				include_hpp=include_hpp,
				returned_qty=returned_qty,
				remaining_qty=remaining_qty,
			)
		)

	data["items"] = serialized_items
	data["returns"] = [
		_serialize_return_summary(r, include_hpp=include_hpp, user_names=user_names) for r in linked_returns
	]
	is_cashier = access["role_level"] == ROLE_CASHIER
	data["can_void"] = bool(
		header.status == "Paid"
		and not cint(header.is_return)
		and not linked_returns
		and data["shift_status"] != "Closed"
		and (not is_cashier or bool(cint(outlet_row.allow_cashier_void)))
	)
	data["can_return"] = bool(
		header.status == "Paid" and not cint(header.is_return) and any_returnable
	)
	return data


def _serialize_order_header(
	row: dict,
	*,
	include_hpp: bool,
	customer_names: dict[str, str],
	shift_statuses: dict[str, str],
	shift_labels: dict[str, str] | None = None,
	user_names: dict[str, str],
	has_returns: bool,
) -> dict:
	data = {field: row.get(field) for field in ORDER_BASE_FIELDS}
	for field in ORDER_MONEY_FIELDS:
		data[field] = _money(_to_decimal(data[field]))
	if include_hpp:
		for field in ORDER_HPP_FIELDS:
			data[field] = _money(_to_decimal(row.get(field)))
	data["is_training_order"] = cint(data["is_training_order"])
	data["is_return"] = cint(data["is_return"])
	data["restore_stock_on_return"] = cint(data["restore_stock_on_return"])
	data["queue_number"] = cint(data["queue_number"])
	data["buyer_name"] = data["buyer_name"] or ""
	data["order_note"] = data["order_note"] or ""
	data["void_reason"] = data["void_reason"] or ""
	data["return_reason"] = data["return_reason"] or ""
	data["refund_code_used"] = data["refund_code_used"] or ""
	data["customer_name"] = customer_names.get(data["customer"], "") if data["customer"] else ""
	data["cashier_name"] = user_names.get(data["cashier"], data["cashier"]) if data["cashier"] else ""
	data["voided_by_name"] = (
		user_names.get(data["voided_by"], data["voided_by"]) if data["voided_by"] else None
	)
	data["shift_status"] = shift_statuses.get(data["shift"]) if data["shift"] else None
	data["shift_label"] = (shift_labels or {}).get(data["shift"], "") if data["shift"] else ""
	data["has_returns"] = bool(has_returns)
	return data


def _serialize_order_item(
	row: dict,
	*,
	include_hpp: bool,
	returned_qty: Decimal,
	remaining_qty: Decimal,
) -> dict:
	raw_json = row.get("package_selections_json") or ""
	item = {
		"name": row.get("name"),
		"product": row.get("product"),
		"package": row.get("package"),
		"is_package": cint(row.get("is_package")),
		"item_name_snapshot": row.get("item_name_snapshot") or "",
		"qty": float(_to_decimal(row.get("qty"))),
		"unit_price": _money(_to_decimal(row.get("unit_price"))),
		"line_discount": _money(_to_decimal(row.get("line_discount"))),
		"line_total": _money(_to_decimal(row.get("line_total"))),
		"item_note": row.get("item_note") or "",
		"package_selections_json": raw_json,
		"package_selections": _parse_package_selections(raw_json),
		"source_order_item": row.get("source_order_item") or None,
		"returned_qty": float(returned_qty),
		"remaining_returnable_qty": float(remaining_qty),
	}
	if include_hpp:
		item["unit_hpp_snapshot"] = _money(_to_decimal(row.get("unit_hpp_snapshot")))
		item["total_hpp"] = _money(_to_decimal(row.get("total_hpp")))
	return item


def _serialize_return_summary(row: dict, *, include_hpp: bool, user_names: dict[str, str]) -> dict:
	summary = {
		"name": row.name,
		"order_no": row.order_no,
		"order_datetime": row.order_datetime,
		"status": row.status,
		"cashier": row.cashier,
		"cashier_name": user_names.get(row.cashier, row.cashier) if row.cashier else "",
		"return_reason": row.return_reason or "",
		"restore_stock_on_return": cint(row.restore_stock_on_return),
		"payment_method": row.payment_method,
		"payment_method_name": row.payment_method_name or "",
		"payment_category": row.payment_category or "",
		"grand_total": _money(_to_decimal(row.grand_total)),
	}
	if include_hpp:
		summary["total_hpp"] = _money(_to_decimal(row.total_hpp))
		summary["gross_profit"] = _money(_to_decimal(row.gross_profit))
	return summary


def _lock_outlet(clean_outlet: str) -> dict:
	cols = ", ".join(f"`{f}`" for f in _OUTLET_POLICY_FIELDS)
	rows = frappe.db.sql(
		f"SELECT {cols} FROM `tabPOS 2 Outlet` WHERE name = %s FOR UPDATE",
		(clean_outlet,),
		as_dict=True,
	)
	if not rows:
		frappe.throw(f"Outlet '{clean_outlet}' tidak ditemukan.", frappe.DoesNotExistError)
	return rows[0]


def _lock_shift_for_void(clean_outlet: str, peek: dict, locked_outlet: dict) -> str | None:
	if peek.shift:
		rows = frappe.db.sql(
			"SELECT name, outlet, status FROM `tabPOS 2 Shift` WHERE name = %s FOR UPDATE",
			(peek.shift,),
			as_dict=True,
		)
		if not rows:
			frappe.throw(f"Shift '{peek.shift}' tidak ditemukan.", frappe.DoesNotExistError)
		if rows[0].outlet != clean_outlet:
			frappe.throw(f"Shift '{peek.shift}' bukan milik outlet {clean_outlet}.", frappe.PermissionError)
		if rows[0].status == "Closed":
			frappe.throw(
				"Order berasal dari shift yang sudah ditutup. Gunakan fitur Retur.",
				frappe.ValidationError,
			)
		return None

	if cint(locked_outlet.require_shift) == 1 and peek.payment_category == "Tunai":
		open_rows = frappe.db.sql(
			"SELECT name FROM `tabPOS 2 Shift` "
			"WHERE outlet = %s AND cashier = %s AND status = 'Open' LIMIT 1 FOR UPDATE",
			(clean_outlet, frappe.session.user),
			as_dict=True,
		)
		if not open_rows:
			frappe.throw("Silakan buka shift terlebih dahulu.", frappe.ValidationError)
		return open_rows[0].name
	return None


def _lock_order_for_void(clean_outlet: str, peek: dict):
	cols = ", ".join(f"`{f}`" for f in _LOCKED_ORDER_FIELDS)
	rows = frappe.db.sql(
		f"SELECT {cols} FROM `tabPOS 2 Order` WHERE name = %s FOR UPDATE",
		(peek.name,),
		as_dict=True,
	)
	if not rows:
		frappe.throw(f"Order '{peek.name}' tidak ditemukan.", frappe.DoesNotExistError)
	order = rows[0]
	if order.outlet != clean_outlet:
		frappe.throw(f"Order '{peek.name}' bukan milik outlet {clean_outlet}.", frappe.PermissionError)
	if order.shift != peek.shift:
		frappe.throw("Data shift order berubah. Silakan coba lagi.", frappe.ValidationError)
	if not peek.shift and order.payment_category != peek.payment_category:
		frappe.throw("Data pembayaran order berubah. Silakan coba lagi.", frappe.ValidationError)
	if order.status != "Paid" or cint(order.is_return):
		frappe.throw("Hanya order berstatus 'Paid' yang dapat di-void.", frappe.ValidationError)

	existing_ret = frappe.db.sql(
		"SELECT name FROM `tabPOS 2 Order` "
		"WHERE outlet = %s AND return_against = %s AND is_return = 1 LIMIT 1 FOR UPDATE",
		(clean_outlet, order.name),
	)
	if existing_ret:
		frappe.throw("Order yang sudah memiliki retur tidak dapat di-void.", frappe.ValidationError)

	item_cols = ", ".join(f"`{f}`" for f in _LOCKED_ITEM_FIELDS)
	items = frappe.db.sql(
		f"SELECT {item_cols} FROM `tabPOS 2 Order Item` "
		"WHERE parent = %s AND parenttype = 'POS 2 Order' AND parentfield = 'items' "
		"ORDER BY idx ASC FOR UPDATE",
		(order.name,),
		as_dict=True,
	)
	return order, items


def _lock_and_decrement_coupon(clean_outlet: str, coupon_name: str) -> None:
	rows = frappe.db.sql(
		"SELECT name, outlet, used_count FROM `tabPOS 2 Coupon` WHERE name = %s FOR UPDATE",
		(coupon_name,),
		as_dict=True,
	)
	if not rows or rows[0].outlet != clean_outlet:
		return
	new_count = max(0, cint(rows[0].used_count) - 1)
	coupon_table = frappe.qb.DocType("POS 2 Coupon")
	(
		frappe.qb.update(coupon_table)
		.set(coupon_table.used_count, new_count)
		.set(coupon_table.modified, now_datetime())
		.where(coupon_table.name == coupon_name)
	).run()


def _lock_open_shift_for_return(clean_outlet: str, locked_outlet: dict) -> str | None:
	rows = frappe.db.sql(
		"SELECT name, status, outlet FROM `tabPOS 2 Shift` "
		"WHERE outlet = %s AND cashier = %s AND status = 'Open' LIMIT 1 FOR UPDATE",
		(clean_outlet, frappe.session.user),
		as_dict=True,
	)
	if cint(locked_outlet.require_shift) == 1 and not rows:
		frappe.throw("Silakan buka shift terlebih dahulu.", frappe.ValidationError)
	return rows[0].name if rows else None


def _lock_order_for_return(clean_outlet: str, order_name: str):
	cols = ", ".join(f"`{f}`" for f in _LOCKED_ORDER_FIELDS)
	rows = frappe.db.sql(
		f"SELECT {cols} FROM `tabPOS 2 Order` WHERE name = %s FOR UPDATE",
		(order_name,),
		as_dict=True,
	)
	if not rows:
		frappe.throw(f"Order '{order_name}' tidak ditemukan.", frappe.DoesNotExistError)
	orig = rows[0]
	if orig.outlet != clean_outlet:
		frappe.throw(f"Order '{order_name}' bukan milik outlet {clean_outlet}.", frappe.PermissionError)
	if orig.status != "Paid" or cint(orig.is_return):
		frappe.throw("Hanya order penjualan berstatus 'Paid' yang dapat diretur.", frappe.ValidationError)

	item_cols = ", ".join(f"`{f}`" for f in _LOCKED_ITEM_FIELDS)
	items = frappe.db.sql(
		f"SELECT {item_cols} FROM `tabPOS 2 Order Item` "
		"WHERE parent = %s AND parenttype = 'POS 2 Order' AND parentfield = 'items' "
		"ORDER BY idx ASC FOR UPDATE",
		(orig.name,),
		as_dict=True,
	)
	return orig, items


def _lock_existing_returns(clean_outlet: str, orig_name: str) -> tuple[list[dict], list[dict]]:
	cols = ", ".join(f"`{f}`" for f in ("name", *REVERSIBLE_TOTAL_FIELDS))
	prev_returns = frappe.db.sql(
		f"SELECT {cols} FROM `tabPOS 2 Order` "
		"WHERE outlet = %s AND return_against = %s AND is_return = 1 FOR UPDATE",
		(clean_outlet, orig_name),
		as_dict=True,
	)
	if not prev_returns:
		return [], []
	placeholders = ", ".join(["%s"] * len(prev_returns))
	item_cols = ", ".join(f"`{f}`" for f in _LOCKED_ITEM_FIELDS)
	prev_items = frappe.db.sql(
		f"SELECT {item_cols}, parent FROM `tabPOS 2 Order Item` "
		f"WHERE parenttype = 'POS 2 Order' AND parentfield = 'items' AND parent IN ({placeholders}) "
		"ORDER BY parent ASC, idx ASC FOR UPDATE",
		tuple(r.name for r in prev_returns),
		as_dict=True,
	)
	return prev_returns, prev_items


def _resolve_refund_payment(
	clean_outlet: str,
	orig_order: dict,
	override_pm: str | None,
	access: dict,
) -> dict:
	if not override_pm or override_pm == orig_order.payment_method:
		return {
			"name": orig_order.payment_method,
			"method_name": orig_order.payment_method_name or "",
			"payment_category": orig_order.payment_category,
		}
	if access["role_level"] == ROLE_CASHIER:
		frappe.throw(
			"Kasir tidak diizinkan mengubah metode pengembalian dana.",
			frappe.PermissionError,
		)
	pm = frappe.db.get_value(
		"POS 2 Payment Method",
		override_pm,
		["name", "outlet", "method_name", "payment_category", "is_active"],
		as_dict=True,
	)
	if not pm:
		frappe.throw(f"Metode pembayaran '{override_pm}' tidak ditemukan.", frappe.DoesNotExistError)
	if pm.outlet != clean_outlet:
		frappe.throw(
			f"Metode pembayaran '{override_pm}' bukan milik outlet {clean_outlet}.",
			frappe.PermissionError,
		)
	if not cint(pm.is_active):
		frappe.throw(f"Metode pembayaran '{pm.method_name}' tidak aktif.", frappe.ValidationError)
	return {
		"name": pm.name,
		"method_name": pm.method_name,
		"payment_category": pm.payment_category,
	}


def _calculate_return_amounts(
	*,
	orig_order: dict,
	orig_items: list[dict],
	prev_returns: list[dict],
	prev_return_items: list[dict],
	requested_items: list[dict],
) -> dict:
	orig_by_name = {row.name: row for row in orig_items}
	already_qty, prev_line_total, prev_line_hpp, prev_line_discount = _aggregate_previous_return_items(
		orig_items, prev_return_items
	)

	requested_map: dict[str, Decimal] = {}
	for entry in requested_items:
		item_id = entry["order_item"]
		orig_item = orig_by_name.get(item_id)
		if not orig_item:
			frappe.throw(
				f"Item order '{item_id}' tidak ditemukan pada order asal.",
				frappe.ValidationError,
			)
		orig_qty = _to_decimal(orig_item.qty)
		already = already_qty[orig_item.name]
		if already + entry["qty"] > orig_qty:
			remaining = max(_ZERO, orig_qty - already)
			frappe.throw(
				f"Qty retur untuk '{orig_item.item_name_snapshot}' melebihi sisa ({float(remaining)}).",
				frappe.ValidationError,
			)
		requested_map[orig_item.name] = entry["qty"]

	lines: list[dict] = []
	ret_subtotal = _ZERO
	ret_hpp = _ZERO
	for orig_item in orig_items:
		ret_qty = requested_map.get(orig_item.name)
		if not ret_qty:
			continue
		orig_qty = _to_decimal(orig_item.qty)
		is_completing = already_qty[orig_item.name] + ret_qty == orig_qty
		rem_total = max(_ZERO, _to_decimal(orig_item.line_total) - prev_line_total[orig_item.name])
		rem_hpp = max(_ZERO, _to_decimal(orig_item.total_hpp) - prev_line_hpp[orig_item.name])
		rem_disc = max(_ZERO, _to_decimal(orig_item.line_discount) - prev_line_discount[orig_item.name])
		unit_price = _to_decimal(orig_item.unit_price)
		unit_hpp = _to_decimal(orig_item.unit_hpp_snapshot)

		if is_completing:
			pos_total = rem_total
			pos_hpp = rem_hpp
			pos_disc = rem_disc
		else:
			pos_total = min(_round_idr(unit_price * ret_qty), rem_total)
			pos_hpp = min(_round_idr(unit_hpp * ret_qty), rem_hpp)
			raw_disc = (
				_to_decimal(orig_item.line_discount) * ret_qty / orig_qty if orig_qty > _ZERO else _ZERO
			)
			pos_disc = min(_round_idr(raw_disc), rem_disc)

		ret_subtotal += pos_total
		ret_hpp += pos_hpp
		lines.append(
			{
				"orig_item": orig_item,
				"orig_item_with_ret_qty": {**orig_item, "qty": ret_qty, "orig_qty": orig_qty},
				"qty": ret_qty,
				"unit_price": unit_price,
				"unit_hpp_snapshot": unit_hpp,
				"line_discount": pos_disc,
				"line_total": pos_total,
				"total_hpp": pos_hpp,
			}
		)

	is_final = all(
		already_qty[row.name] + requested_map.get(row.name, _ZERO) == _to_decimal(row.qty)
		for row in orig_items
	)
	# Track signed reversals so negative rounding_adjustment or gross_profit zeroes out cleanly.
	prev_reversed = {
		field: sum((-_to_decimal(r.get(field)) for r in prev_returns), _ZERO)
		for field in REVERSIBLE_TOTAL_FIELDS
	}
	orig_vals = {field: _to_decimal(orig_order.get(field)) for field in REVERSIBLE_TOTAL_FIELDS}

	if is_final:
		reversed_totals = {field: orig_vals[field] - prev_reversed[field] for field in REVERSIBLE_TOTAL_FIELDS}
	else:
		ratio = ret_subtotal / orig_vals["subtotal"] if orig_vals["subtotal"] > _ZERO else _ZERO
		rev_subtotal = ret_subtotal
		rev_discount = _allocate_proportional(orig_vals["discount_amount"], prev_reversed["discount_amount"], ratio)
		rev_service = _allocate_proportional(
			orig_vals["service_charge_amount"], prev_reversed["service_charge_amount"], ratio
		)
		rev_tax = _allocate_proportional(orig_vals["tax_amount"], prev_reversed["tax_amount"], ratio)
		rev_rounding = _allocate_proportional(
			orig_vals["rounding_adjustment"], prev_reversed["rounding_adjustment"], ratio
		)
		rev_grand = rev_subtotal - rev_discount + rev_service + rev_tax + rev_rounding
		rem_grand = orig_vals["grand_total"] - prev_reversed["grand_total"]
		if rev_grand > rem_grand:
			diff = rev_grand - rem_grand
			rev_rounding -= diff
			rev_grand = rem_grand
		elif rev_grand < _ZERO:
			rev_rounding -= rev_grand
			rev_grand = _ZERO
		reversed_totals = {
			"subtotal": rev_subtotal,
			"discount_amount": rev_discount,
			"service_charge_amount": rev_service,
			"tax_amount": rev_tax,
			"rounding_adjustment": rev_rounding,
			"grand_total": rev_grand,
			"total_hpp": ret_hpp,
			"gross_profit": (rev_subtotal - rev_discount) - ret_hpp,
		}

	return {"lines": lines, "totals": reversed_totals}


def _insert_return_order(
	*,
	clean_outlet: str,
	order_no: str,
	return_dt,
	active_shift_name: str | None,
	orig_order: dict,
	refund_pm: dict,
	return_reason: str,
	restore_flag: bool,
	calc: dict,
):
	totals = calc["totals"]
	ret_doc = frappe.get_doc(
		{
			"doctype": "POS 2 Order",
			"order_no": order_no,
			"outlet": clean_outlet,
			"shift": active_shift_name,
			"cashier": frappe.session.user,
			"order_datetime": return_dt,
			"is_training_order": cint(orig_order.is_training_order),
			"status": "Returned",
			"is_return": 1,
			"return_against": orig_order.name,
			"restore_stock_on_return": 1 if restore_flag else 0,
			"queue_number": 0,
			"buyer_name": orig_order.buyer_name or "",
			"customer": orig_order.customer,
			"order_note": "",
			"subtotal": _neg(totals["subtotal"]),
			"discount_source": orig_order.discount_source or "None",
			"promo": orig_order.promo,
			"coupon": orig_order.coupon,
			"discount_label": orig_order.discount_label or "",
			"discount_amount": _neg(totals["discount_amount"]),
			"service_charge_amount": _neg(totals["service_charge_amount"]),
			"tax_amount": _neg(totals["tax_amount"]),
			"rounding_adjustment": _neg(totals["rounding_adjustment"]),
			"grand_total": _neg(totals["grand_total"]),
			"payment_method": refund_pm["name"],
			"payment_method_name": refund_pm["method_name"],
			"payment_category": refund_pm["payment_category"],
			"tender_amount": _neg(totals["grand_total"]),
			"change_amount": 0.0,
			"return_reason": return_reason,
			"items": [
				{
					"product": line["orig_item"].product,
					"package": line["orig_item"].package,
					"is_package": cint(line["orig_item"].is_package),
					"item_name_snapshot": line["orig_item"].item_name_snapshot or "",
					"qty": _neg(line["qty"]),
					"unit_price": float(line["unit_price"]),
					"line_discount": _neg(line["line_discount"]),
					"line_total": _neg(line["line_total"]),
					"item_note": line["orig_item"].item_note or "",
					"package_selections_json": line["orig_item"].package_selections_json or "",
					"source_order_item": line["orig_item"].name,
				}
				for line in calc["lines"]
			],
		}
	)
	with pos2_api_context():
		ret_doc.insert()

	# Cashier lacks permlevel-1 write access, so persist server-computed HPP snapshots explicitly.
	frappe.db.set_value(
		"POS 2 Order",
		ret_doc.name,
		{
			"total_hpp": _neg(totals["total_hpp"]),
			"gross_profit": _neg(totals["gross_profit"]),
		},
		update_modified=False,
	)
	for child_row, line in zip(ret_doc.items, calc["lines"]):
		frappe.db.set_value(
			"POS 2 Order Item",
			child_row.name,
			{
				"unit_hpp_snapshot": float(line["unit_hpp_snapshot"]),
				"total_hpp": _neg(line["total_hpp"]),
			},
			update_modified=False,
		)
	return ret_doc


def _build_restore_movements(items: list[dict]) -> list[dict]:
	package_ids = sorted({row.get("package") for row in items if cint(row.get("is_package")) and row.get("package")})
	pkg_fixed: dict[str, list[dict]] = defaultdict(list)
	if package_ids:
		fixed_rows = frappe.get_all(
			"POS 2 Package Item",
			filters={
				"parent": ["in", package_ids],
				"parenttype": "POS 2 Package",
				"parentfield": "items",
			},
			fields=["parent", "product", "qty"],
			limit=0,
		)
		for frow in fixed_rows:
			pkg_fixed[frow.parent].append(frow)

	restore_map: dict[str, Decimal] = defaultdict(lambda: _ZERO)
	qty_prec = Decimal("0.000001")
	for row in items:
		qty = abs(_to_decimal(row.get("qty")))
		if qty <= _ZERO:
			continue
		raw_deductions = row.get("recipe_deductions_json")
		if isinstance(raw_deductions, str) and raw_deductions.strip():
			parsed_deductions = _parse_recipe_deductions(raw_deductions)
			orig_qty_raw = row.get("orig_qty")
			if orig_qty_raw is not None:
				orig_qty_dec = abs(_to_decimal(orig_qty_raw))
				scale = (qty / orig_qty_dec) if orig_qty_dec > _ZERO else _ZERO
			else:
				scale = _ONE
			for entry in parsed_deductions:
				prod_id = entry.get("product")
				base_qty = abs(_to_decimal(entry.get("qty")))
				scaled_qty = (base_qty * scale).quantize(qty_prec, rounding=ROUND_HALF_UP)
				if prod_id and scaled_qty > _ZERO:
					restore_map[prod_id] += scaled_qty
			continue
		if cint(row.get("is_package")) and row.get("package"):
			for comp in pkg_fixed.get(row.get("package"), []):
				comp_qty = _to_decimal(comp.qty)
				if comp.product and comp_qty > _ZERO:
					restore_map[comp.product] += comp_qty * qty
			for sel in _parse_package_selections(row.get("package_selections_json") or ""):
				sel_prod = sel.get("product").strip() if isinstance(sel, dict) and isinstance(sel.get("product"), str) else ""
				if sel_prod:
					restore_map[sel_prod] += qty
		elif row.get("product"):
			restore_map[row["product"]] += qty

	return [
		{"product": product_id, "qty_change": qty}
		for product_id, qty in sorted(restore_map.items())
		if qty > _ZERO
	]


def _match_return_item_to_source(
	ret_item: dict,
	orig_by_name: dict[str, dict],
	orig_items: list[dict],
	already_qty: dict[str, Decimal],
) -> list[tuple[str, Decimal]]:
	src = ret_item.get("source_order_item")
	ret_qty = abs(_to_decimal(ret_item.get("qty")))
	if ret_qty <= _ZERO:
		return []
	if src and src in orig_by_name:
		return [(src, ret_qty)]

	# Fallback for legacy return rows created without source_order_item.
	key = (
		cint(ret_item.get("is_package")),
		ret_item.get("product") or None,
		ret_item.get("package") or None,
		ret_item.get("package_selections_json") or "",
	)
	remaining_to_assign = ret_qty
	allocations: list[tuple[str, Decimal]] = []
	for orig in orig_items:
		if remaining_to_assign <= _ZERO:
			break
		orig_key = (
			cint(orig.get("is_package")),
			orig.get("product") or None,
			orig.get("package") or None,
			orig.get("package_selections_json") or "",
		)
		if orig_key != key:
			continue
		available = max(_ZERO, _to_decimal(orig.get("qty")) - already_qty[orig["name"]])
		if available <= _ZERO:
			continue
		take = min(available, remaining_to_assign)
		allocations.append((orig["name"], take))
		remaining_to_assign -= take
	return allocations


def _iter_return_items_linked_first(orig_by_name: dict[str, dict], return_items: list[dict]):
	linked = []
	legacy = []
	for ret_item in return_items:
		src = ret_item.get("source_order_item")
		if src and src in orig_by_name:
			linked.append(ret_item)
		else:
			legacy.append(ret_item)
	return (*linked, *legacy)


def _compute_returned_qty_by_item(orig_items: list[dict], return_items: list[dict]) -> dict[str, Decimal]:
	orig_by_name = {row["name"]: row for row in orig_items}
	already_qty: dict[str, Decimal] = defaultdict(lambda: _ZERO)
	# Process linked source_order_item rows first so legacy fallbacks cannot claim them.
	for ret_item in _iter_return_items_linked_first(orig_by_name, return_items):
		for orig_name, qty in _match_return_item_to_source(ret_item, orig_by_name, orig_items, already_qty):
			already_qty[orig_name] += qty
	return already_qty


def _aggregate_previous_return_items(
	orig_items: list[dict], prev_return_items: list[dict]
) -> tuple[dict[str, Decimal], dict[str, Decimal], dict[str, Decimal], dict[str, Decimal]]:
	orig_by_name = {row["name"]: row for row in orig_items}
	already_qty: dict[str, Decimal] = defaultdict(lambda: _ZERO)
	prev_line_total: dict[str, Decimal] = defaultdict(lambda: _ZERO)
	prev_line_hpp: dict[str, Decimal] = defaultdict(lambda: _ZERO)
	prev_line_discount: dict[str, Decimal] = defaultdict(lambda: _ZERO)

	for ret_item in _iter_return_items_linked_first(orig_by_name, prev_return_items):
		full_qty = abs(_to_decimal(ret_item.get("qty")))
		if full_qty <= _ZERO:
			continue
		item_total = abs(_to_decimal(ret_item.get("line_total")))
		item_hpp = abs(_to_decimal(ret_item.get("total_hpp")))
		item_disc = abs(_to_decimal(ret_item.get("line_discount")))
		for orig_name, alloc_qty in _match_return_item_to_source(
			ret_item, orig_by_name, orig_items, already_qty
		):
			already_qty[orig_name] += alloc_qty
			share = _ONE if alloc_qty == full_qty else alloc_qty / full_qty
			prev_line_total[orig_name] += _round_idr(item_total * share)
			prev_line_hpp[orig_name] += _round_idr(item_hpp * share)
			prev_line_discount[orig_name] += _round_idr(item_disc * share)
	return already_qty, prev_line_total, prev_line_hpp, prev_line_discount


def _build_orders_csv(rows: list[dict], *, include_hpp: bool) -> bytes:
	buf = io.StringIO()
	writer = csv.writer(buf)
	header = [
		"No Order",
		"Waktu",
		"Status",
		"Retur?",
		"Order Asal",
		"Kasir",
		"Pembeli",
		"Pelanggan",
		"Metode Pembayaran",
		"Kategori Bayar",
		"Subtotal",
		"Diskon",
		"Service Charge",
		"Pajak",
		"Pembulatan",
		"Grand Total",
	]
	if include_hpp:
		header.extend(["Total HPP", "Laba Kotor"])
	header.extend(["Catatan", "Alasan Void", "Alasan Retur", "Training?"])
	writer.writerow(header)

	for row in rows:
		line = [
			escape_spreadsheet_cell(row.get("order_no") or row.get("name")),
			escape_spreadsheet_cell(row.get("order_datetime")),
			escape_spreadsheet_cell(row.get("status")),
			"Ya" if row.get("is_return") else "Tidak",
			escape_spreadsheet_cell(row.get("return_against")),
			escape_spreadsheet_cell(row.get("cashier_name")),
			escape_spreadsheet_cell(row.get("buyer_name")),
			escape_spreadsheet_cell(row.get("customer_name")),
			escape_spreadsheet_cell(row.get("payment_method_name")),
			escape_spreadsheet_cell(row.get("payment_category")),
			row.get("subtotal", 0.0),
			row.get("discount_amount", 0.0),
			row.get("service_charge_amount", 0.0),
			row.get("tax_amount", 0.0),
			row.get("rounding_adjustment", 0.0),
			row.get("grand_total", 0.0),
		]
		if include_hpp:
			line.extend([row.get("total_hpp", 0.0), row.get("gross_profit", 0.0)])
		line.extend(
			[
				escape_spreadsheet_cell(row.get("order_note")),
				escape_spreadsheet_cell(row.get("void_reason")),
				escape_spreadsheet_cell(row.get("return_reason")),
				"Ya" if row.get("is_training_order") else "Tidak",
			]
		)
		writer.writerow(line)
	return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _parse_return_items(raw_items) -> list[dict]:
	parsed = parse_list_arg(raw_items, "Daftar item retur")
	if not parsed:
		frappe.throw("Daftar item retur tidak boleh kosong.", frappe.ValidationError)

	seen: set[str] = set()
	items: list[dict] = []
	for idx, entry in enumerate(parsed, start=1):
		if not isinstance(entry, dict):
			frappe.throw(f"Baris retur ke-{idx} harus berupa objek JSON.", frappe.ValidationError)
		order_item = require_str(entry.get("order_item"), f"Item order baris ke-{idx}")
		if order_item in seen:
			frappe.throw(f"Item order '{order_item}' tidak boleh duplikat dalam satu retur.", frappe.ValidationError)
		seen.add(order_item)

		parse_float(entry.get("qty"), f"Qty retur baris ke-{idx}")
		raw_qty = entry["qty"].strip() if isinstance(entry["qty"], str) else entry["qty"]
		qty = _to_decimal(raw_qty, f"Qty retur baris ke-{idx}")
		if qty <= _ZERO:
			frappe.throw(f"Qty retur baris ke-{idx} harus lebih besar dari 0.", frappe.ValidationError)
		if qty < _MIN_QTY:
			frappe.throw(f"Qty retur baris ke-{idx} terlalu kecil (minimum 0.000000001).", frappe.ValidationError)
		if qty > _MAX_DB_DECIMAL:
			frappe.throw(f"Qty retur baris ke-{idx} melebihi batas maksimum.", frappe.ValidationError)
		exponent = qty.normalize().as_tuple().exponent
		if isinstance(exponent, int) and exponent < -9:
			frappe.throw(
				f"Qty retur baris ke-{idx} maksimal memiliki 9 angka di belakang koma.",
				frappe.ValidationError,
			)
		items.append({"order_item": order_item, "qty": qty})
	return items


def _require_outlet(outlet: str, *, min_role: str) -> tuple[str, dict, dict]:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	# Check access before querying so foreign actors cannot probe nonexistent outlets.
	access = require_outlet_access(clean_outlet, min_role=min_role)
	row = frappe.db.get_value("POS 2 Outlet", clean_outlet, list(_OUTLET_POLICY_FIELDS), as_dict=True)
	if not row:
		frappe.throw(f"Outlet '{clean_outlet}' tidak ditemukan.", frappe.DoesNotExistError)
	if row.name != clean_outlet:
		access = require_outlet_access(row.name, min_role=min_role)
	return row.name, access, row


def _validate_optional_scoped_doc(outlet: str, doctype: str, value: str | None, label: str) -> str | None:
	cleaned = optional_str(value, label)
	if not cleaned:
		return None
	row = frappe.db.get_value(doctype, cleaned, ["name", "outlet"], as_dict=True)
	if not row:
		frappe.throw(f"{label} '{cleaned}' tidak ditemukan.", frappe.DoesNotExistError)
	if row.outlet != outlet:
		frappe.throw(f"{label} '{row.name}' bukan milik outlet {outlet}.", frappe.PermissionError)
	return row.name


def _find_matching_customers(clean_outlet: str, pattern: str) -> list[str]:
	cust_table = frappe.qb.DocType("POS 2 Customer")
	return (
		frappe.qb.from_(cust_table)
		.select(cust_table.name)
		.where(cust_table.outlet == clean_outlet)
		.where(cust_table.customer_name.like(pattern))
		.run(pluck=True)
	)


def _fetch_linked_returns(clean_outlet: str, orig_name: str, *, include_hpp: bool) -> list[dict]:
	fields = [
		"name",
		"order_no",
		"order_datetime",
		"status",
		"cashier",
		"return_reason",
		"restore_stock_on_return",
		"payment_method",
		"payment_method_name",
		"payment_category",
		"grand_total",
	]
	if include_hpp:
		fields.extend(ORDER_HPP_FIELDS)
	return frappe.get_all(
		"POS 2 Order",
		filters={"outlet": clean_outlet, "return_against": orig_name, "is_return": 1},
		fields=fields,
		order_by="order_datetime asc, creation asc, name asc",
		limit=0,
	)


def _fetch_orders_with_returns(clean_outlet: str, order_names: list[str]) -> set[str]:
	if not order_names:
		return set()
	placeholders = ", ".join(["%s"] * len(order_names))
	rows = frappe.db.sql(
		f"SELECT DISTINCT return_against FROM `tabPOS 2 Order` "
		f"WHERE outlet = %s AND is_return = 1 AND return_against IN ({placeholders})",
		(clean_outlet, *order_names),
	)
	return {row[0] for row in rows if row[0]}


def _fetch_items_for_orders(order_names: list[str], *, include_hpp: bool) -> dict[str, list[dict]]:
	grouped: dict[str, list[dict]] = defaultdict(list)
	if not order_names:
		return grouped
	fields = list(ORDER_ITEM_BASE_FIELDS) + (list(ORDER_ITEM_HPP_FIELDS) if include_hpp else []) + ["parent"]
	rows = frappe.get_all(
		"POS 2 Order Item",
		filters={
			"parent": ["in", order_names],
			"parenttype": "POS 2 Order",
			"parentfield": "items",
		},
		fields=fields,
		order_by="parent asc, idx asc",
		limit=0,
	)
	for row in rows:
		grouped[row.parent].append(row)
	return grouped


def _fetch_outlet_label_map(doctype: str, outlet: str, names: list[str | None], fieldname: str) -> dict[str, str]:
	unique_names = list(dict.fromkeys(name for name in names if name))
	if not unique_names:
		return {}
	rows = frappe.get_all(
		doctype,
		filters={"outlet": outlet, "name": ["in", unique_names]},
		fields=["name", fieldname],
		limit=len(unique_names),
	)
	return {row.name: row.get(fieldname) or "" for row in rows}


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


def _parse_package_selections(raw_json: str) -> list:
	if not raw_json:
		return []
	try:
		parsed = json.loads(raw_json)
	except ValueError:
		return []
	return parsed if isinstance(parsed, list) else []


def _parse_recipe_deductions(raw_json: str) -> list[dict]:
	if not raw_json:
		return []
	try:
		parsed = json.loads(raw_json)
	except ValueError:
		return []
	if not isinstance(parsed, list):
		return []
	return [entry for entry in parsed if isinstance(entry, dict) and isinstance(entry.get("product"), str)]


def _parse_date_range(date_from: str | None, date_to: str | None) -> tuple[date | None, date | None]:
	parsed_from = _parse_optional_date(date_from, "Tanggal mulai")
	parsed_to = _parse_optional_date(date_to, "Tanggal berakhir")
	if parsed_from and parsed_to and parsed_to < parsed_from:
		frappe.throw(
			"Tanggal berakhir tidak boleh lebih awal dari tanggal mulai.",
			frappe.ValidationError,
		)
	return parsed_from, parsed_to


def _parse_optional_date(value: str | None, field_label: str) -> date | None:
	cleaned = optional_str(value, field_label)
	if not cleaned:
		return None
	if not _ISO_DATE_RE.fullmatch(cleaned):
		frappe.throw(f"{field_label} harus berformat YYYY-MM-DD.", frappe.ValidationError)
	try:
		parsed = date.fromisoformat(cleaned)
	except ValueError:
		frappe.throw(f"{field_label} tidak valid.", frappe.ValidationError)
	if parsed == _MIN_DATE:
		frappe.throw(f"{field_label} tidak valid.", frappe.ValidationError)
	return parsed


def _allocate_proportional(orig_val: Decimal, prev_reversed: Decimal, ratio: Decimal) -> Decimal:
	remaining = orig_val - prev_reversed
	candidate = _round_idr(orig_val * ratio)
	if orig_val >= _ZERO:
		return max(_ZERO, min(candidate, max(_ZERO, remaining)))
	return min(_ZERO, max(candidate, min(_ZERO, remaining)))


def _escape_like(value: str) -> str:
	return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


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


def _neg(value: Decimal) -> float:
	return 0.0 if value == _ZERO else -float(value)


def _money(value: Decimal, label: str = "Nominal") -> float:
	_validate_decimal_bounds(value, label)
	try:
		return float(value.quantize(_CENT, rounding=ROUND_HALF_UP))
	except (InvalidOperation, OverflowError, ValueError):
		frappe.throw(f"{label} tidak valid atau terlalu besar.", frappe.ValidationError)
