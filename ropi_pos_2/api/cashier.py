import json
from collections import Counter, defaultdict
from decimal import ROUND_HALF_UP, Decimal

import frappe
from frappe.utils import cint, getdate, now_datetime, today

from ropi_pos_2.api.auth import OUTLET_OPERATIONAL_FIELDS
from ropi_pos_2.api.catalog import (
	PACKAGE_CHILD_SPECS as _PACKAGE_CHILD_SPECS,
	compute_component_availability,
	fetch_package_children as _fetch_package_children,
	load_product_components,
)
from ropi_pos_2.api.common import (
	next_document_number,
	optional_str,
	parse_dict_arg,
	parse_flag,
	parse_float,
	pos2_api_context,
	require_str,
)
from ropi_pos_2.api.shifts import get_active_shift
from ropi_pos_2.inventory_policy import is_production_bom_enabled
from ropi_pos_2.naming_policy import (
	build_series_prefix,
	format_document_number,
	get_naming_rule,
)
from ropi_pos_2.pricing_policy import (
	load_active_price_list_overrides,
	resolve_package_selling_price,
	resolve_product_selling_price,
)
from ropi_pos_2.ropi_pos_2.doctype.pos_2_payment_method.pos_2_payment_method import (
	VALID_PAYMENT_CATEGORIES,
)
from ropi_pos_2.access_policy import ROLE_CASHIER, require_capability
from ropi_pos_2.primitives import (
	round_idr as _round_idr,
	to_decimal as _to_decimal,
	validate_decimal_bounds as _validate_decimal_bounds,
)
from ropi_pos_2.shift_lifecycle import resolve_active_shift_for_checkout
from ropi_pos_2.validation import normalize_code

MAX_CLIENT_REQUEST_ID_LEN = 128
NON_CASH_CATEGORIES = frozenset(c for c in VALID_PAYMENT_CATEGORIES if c != "Tunai")
_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_MAX_ABS_DECIMAL = Decimal("1e18")

CATEGORY_CATALOG_FIELDS = (
	"name",
	"outlet",
	"category_name",
	"color",
	"icon",
	"sort_order",
	"is_active",
)
PRODUCT_CATALOG_FIELDS = (
	"name",
	"outlet",
	"product_name",
	"sku",
	"barcode",
	"category",
	"unit",
	"price",
	"track_stock",
	"current_stock",
	"image",
	"description",
	"sort_order",
	"is_active",
)
PACKAGE_CATALOG_FIELDS = (
	"name",
	"outlet",
	"package_name",
	"category",
	"base_price",
	"image",
	"description",
	"valid_from",
	"valid_upto",
	"is_active",
)
COMPONENT_META_FIELDS = (
	"name",
	"product_name",
	"track_stock",
	"current_stock",
	"image",
	"is_active",
)
PAYMENT_METHOD_CATALOG_FIELDS = (
	"name",
	"outlet",
	"method_name",
	"payment_category",
	"is_default",
	"icon",
	"sort_order",
	"is_active",
)
PROMO_CATALOG_FIELDS = (
	"name",
	"outlet",
	"promo_name",
	"discount_type",
	"discount_value",
	"max_discount_amount",
	"scope",
	"target_category",
	"target_product",
	"min_order_amount",
	"auto_apply",
	"valid_from",
	"valid_upto",
	"is_active",
)
ORDER_HEADER_FIELDS = (
	"name",
	"order_no",
	"outlet",
	"shift",
	"cashier",
	"order_datetime",
	"client_request_id",
	"is_training_order",
	"status",
	"table_label",
	"draft_printed",
	"transferred_from_shift",
	"is_return",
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
)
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
ORDER_ITEM_CASHIER_FIELDS = (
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
)


@frappe.whitelist(methods=["GET", "POST"])
def get_catalog(outlet: str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	require_capability(clean_outlet, "can_sell")
	outlet_doc = _load_outlet(clean_outlet, require_active=True)
	today_str = today()

	categories = frappe.get_all(
		"POS 2 Category",
		filters={"outlet": clean_outlet, "is_active": 1},
		fields=list(CATEGORY_CATALOG_FIELDS),
		order_by="sort_order asc, category_name asc",
		limit=0,
	)
	active_price_list, product_price_overrides, package_price_overrides = (
		load_active_price_list_overrides(outlet_doc)
	)
	products = []
	for row in _fetch_catalog_products(clean_outlet):
		resolved_price, price_source = resolve_product_selling_price(row, product_price_overrides)
		if resolved_price is not None:
			row["price"] = float(resolved_price)
			row["price_source"] = price_source
			products.append(row)
	packages = []
	for row in _fetch_catalog_packages(clean_outlet, today_str):
		resolved_price, price_source = resolve_package_selling_price(row, package_price_overrides)
		if resolved_price is not None:
			row["base_price"] = float(resolved_price)
			row["price_source"] = price_source
			packages.append(row)
	payment_methods = frappe.get_all(
		"POS 2 Payment Method",
		filters={"outlet": clean_outlet, "is_active": 1},
		fields=list(PAYMENT_METHOD_CATALOG_FIELDS),
		order_by="sort_order asc, method_name asc",
		limit=0,
	)
	active_promos = _fetch_active_promos(clean_outlet, today_str, auto_apply=1, include_modified=False)
	manual_promos = _fetch_active_promos(clean_outlet, today_str, auto_apply=0, include_modified=False)
	active_shift = get_active_shift(clean_outlet)
	draft_count = frappe.db.count("POS 2 Order", {"outlet": clean_outlet, "status": "Draft"})

	return {
		"outlet": dict(outlet_doc),
		"active_price_list": active_price_list,
		"categories": categories,
		"products": products,
		"packages": packages,
		"payment_methods": payment_methods,
		"active_promos": active_promos,
		"manual_promos": manual_promos,
		"active_shift": active_shift,
		"draft_count": cint(draft_count),
		"server_now": str(now_datetime()),
	}


@frappe.whitelist(methods=["POST"])
def preview_checkout(outlet: str, payload: dict | str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_capability(clean_outlet, "can_sell")
	outlet_doc = _load_outlet(clean_outlet, require_active=True)
	data = parse_dict_arg(payload, "Data checkout")

	calc = _calculate_checkout(outlet_doc, data, access, strict_payment=False)
	return _serialize_checkout_preview(calc, outlet_doc)


@frappe.whitelist(methods=["POST"])
def submit_order(outlet: str, payload: dict | str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_capability(clean_outlet, "can_sell")
	outlet_doc = _load_outlet(clean_outlet, require_active=False)
	data = parse_dict_arg(payload, "Data checkout")
	req_id = _validate_client_request_id(data.get("client_request_id"))

	existing_name = _find_order_by_request_id(clean_outlet, req_id)
	if existing_name:
		return {"order": _serialize_existing_order(existing_name), "idempotent_replay": True}

	if not cint(outlet_doc.is_active):
		frappe.throw(f"Outlet '{clean_outlet}' tidak aktif.", frappe.ValidationError)

	active_shift = resolve_active_shift_for_checkout(
		clean_outlet,
		frappe.session.user,
		access,
		require_shift=bool(cint(outlet_doc.require_shift)),
	)

	# Capture timestamp once so date checks, order_no, queue counter, and order_datetime never split across midnight.
	order_dt = now_datetime()
	today_date = getdate(order_dt)
	today_str = today_date.isoformat()
	calc = _calculate_checkout(
		outlet_doc,
		data,
		access,
		strict_payment=True,
		today_str=today_str,
		today_date=today_date,
	)
	savepoint = "pos2_submit_order"
	frappe.db.savepoint(savepoint)
	try:
		# Lock shift before coupon/product/queue locks to match close_shift lock ordering.
		if active_shift:
			_lock_and_verify_shift(active_shift, clean_outlet)
		if calc["coupon"]:
			_lock_and_increment_coupon(calc["coupon"], today_date, now_dt=order_dt)
		deducted = _lock_and_deduct_stock(
			calc["tracked_deductions"],
			allow_negative=bool(cint(outlet_doc.allow_negative_stock)),
			now_dt=order_dt,
		)
		seq = _next_daily_sequence(clean_outlet, today_str, now_dt=order_dt)
		order_no = _next_paid_order_number(outlet_doc, today_date, seq)
		queue_number = seq if cint(outlet_doc.enable_queue_number) else 0

		order_doc = _insert_order_doc(
			outlet_doc=outlet_doc,
			req_id=req_id,
			order_no=order_no,
			queue_number=queue_number,
			shift_name=active_shift,
			calc=calc,
			order_dt=order_dt,
		)
		_insert_stock_ledger_rows(outlet_doc.name, order_doc.name, deducted, order_dt)
	except (frappe.DuplicateEntryError, frappe.UniqueValidationError):
		frappe.db.rollback(save_point=savepoint)
		# Locking reads bypass MariaDB REPEATABLE READ snapshot after savepoint rollback.
		existing_name = _find_order_by_request_id_locked(clean_outlet, req_id)
		if existing_name:
			return {
				"order": _serialize_existing_order(existing_name, locked=True),
				"idempotent_replay": True,
			}
		raise
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	return {
		"order": _serialize_order_doc(order_doc, customer_name=calc["customer_name"]),
		"idempotent_replay": False,
	}


@frappe.whitelist(methods=["GET", "POST"])
def check_order_attempt(outlet: str, client_request_id: str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	require_capability(clean_outlet, "can_sell")
	_load_outlet(clean_outlet, require_active=False)
	req_id = _validate_client_request_id(client_request_id)

	existing_name = _find_order_by_request_id(clean_outlet, req_id)
	if not existing_name:
		return {"found": False, "order": None}
	return {"found": True, "order": _serialize_existing_order(existing_name)}


@frappe.whitelist(methods=["POST"])
def save_draft_order(
	outlet: str,
	payload: dict | str,
	draft_order: str | None = None,
) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_capability(clean_outlet, "can_sell")
	outlet_doc = _load_outlet(clean_outlet, require_active=True)
	data = parse_dict_arg(payload, "Data draf pesanan")
	clean_draft_name = optional_str(draft_order, "Draf pesanan")

	active_shift = resolve_active_shift_for_checkout(
		clean_outlet,
		frappe.session.user,
		access,
		require_shift=bool(cint(outlet_doc.require_shift)),
	)
	order_dt = now_datetime()
	today_date = getdate(order_dt)
	today_str = today_date.isoformat()
	calc = _calculate_checkout(
		outlet_doc,
		data,
		access,
		strict_payment=False,
		today_str=today_str,
		today_date=today_date,
	)
	table_label = optional_str(data.get("table_label"), "Label meja / pesanan") or ""
	draft_printed = parse_flag(data.get("draft_printed"), "Draf dicetak") if "draft_printed" in data else 0

	savepoint = "pos2_save_draft_order"
	frappe.db.savepoint(savepoint)
	try:
		if active_shift:
			_lock_and_verify_shift(active_shift, clean_outlet)
		item_rows = _build_order_item_rows(calc["lines"])
		if clean_draft_name:
			draft_doc = _lock_and_load_draft_order(clean_outlet, clean_draft_name)
			draft_doc.shift = active_shift or draft_doc.shift
			draft_doc.order_datetime = order_dt
			draft_doc.table_label = table_label
			draft_doc.draft_printed = draft_printed
			draft_doc.buyer_name = calc["buyer_name"]
			draft_doc.customer = calc["customer"]
			draft_doc.order_note = calc["order_note"]
			draft_doc.subtotal = float(calc["subtotal"])
			draft_doc.discount_source = calc["discount_source"]
			draft_doc.promo = calc["promo"]
			draft_doc.coupon = calc["coupon"]
			draft_doc.discount_label = calc["discount_label"]
			draft_doc.discount_amount = float(calc["discount_amount"])
			draft_doc.service_charge_amount = float(calc["service_charge_amount"])
			draft_doc.tax_amount = float(calc["tax_amount"])
			draft_doc.rounding_adjustment = float(calc["rounding_adjustment"])
			draft_doc.grand_total = float(calc["grand_total"])
			draft_doc.set("items", item_rows)
			with pos2_api_context():
				draft_doc.save(ignore_permissions=True)
		else:
			draft_no = next_document_number("POS 2 Order", "order_no", clean_outlet, "DRF", today_date)
			draft_doc = frappe.get_doc(
				{
					"doctype": "POS 2 Order",
					"order_no": draft_no,
					"outlet": clean_outlet,
					"shift": active_shift,
					"cashier": frappe.session.user,
					"order_datetime": order_dt,
					"client_request_id": None,
					"is_training_order": cint(outlet_doc.is_training),
					"status": "Draft",
					"table_label": table_label,
					"draft_printed": draft_printed,
					"is_return": 0,
					"queue_number": 0,
					"buyer_name": calc["buyer_name"],
					"customer": calc["customer"],
					"order_note": calc["order_note"],
					"subtotal": float(calc["subtotal"]),
					"discount_source": calc["discount_source"],
					"promo": calc["promo"],
					"coupon": calc["coupon"],
					"discount_label": calc["discount_label"],
					"discount_amount": float(calc["discount_amount"]),
					"service_charge_amount": float(calc["service_charge_amount"]),
					"tax_amount": float(calc["tax_amount"]),
					"rounding_adjustment": float(calc["rounding_adjustment"]),
					"grand_total": float(calc["grand_total"]),
					"items": item_rows,
				}
			)
			with pos2_api_context():
				draft_doc.insert(ignore_permissions=True)
		_persist_order_hpp_snapshots(draft_doc, calc)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	return {"order": _serialize_order_doc(draft_doc, customer_name=calc["customer_name"])}


@frappe.whitelist(methods=["GET", "POST"])
def list_draft_orders(outlet: str, shift: str | None = None) -> list:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	require_capability(clean_outlet, "can_sell")
	_load_outlet(clean_outlet, require_active=False)

	filters: dict = {"outlet": clean_outlet, "status": "Draft"}
	clean_shift = optional_str(shift, "Shift")
	if clean_shift:
		filters["shift"] = clean_shift
	headers = frappe.get_all(
		"POS 2 Order",
		filters=filters,
		fields=list(ORDER_HEADER_FIELDS),
		order_by="order_datetime desc, creation desc",
		limit=200,
	)
	if not headers:
		return []

	order_names = [row.name for row in headers]
	item_rows = frappe.get_all(
		"POS 2 Order Item",
		filters={"parent": ["in", order_names], "parenttype": "POS 2 Order", "parentfield": "items"},
		fields=["parent", *ORDER_ITEM_CASHIER_FIELDS],
		order_by="parent asc, idx asc",
		limit=0,
	)
	items_by_order: dict[str, list[dict]] = defaultdict(list)
	for item in item_rows:
		items_by_order[item.parent].append(item)

	customer_ids = list(dict.fromkeys(row.customer for row in headers if row.customer))
	customer_map: dict[str, str] = {}
	if customer_ids:
		for c in frappe.get_all(
			"POS 2 Customer",
			filters={"outlet": clean_outlet, "name": ["in", customer_ids]},
			fields=["name", "customer_name"],
			limit=len(customer_ids),
		):
			customer_map[c.name] = c.customer_name or ""

	user_ids = list(dict.fromkeys(row.cashier for row in headers if row.cashier))
	user_map: dict[str, str] = {}
	if user_ids:
		for u in frappe.get_all("User", filters={"name": ["in", user_ids]}, fields=["name", "full_name"], limit=len(user_ids)):
			user_map[u.name] = u.full_name or u.name

	results: list[dict] = []
	for header in headers:
		order_items = items_by_order.get(header.name, [])
		serialized = _format_order_payload(
			header,
			order_items,
			customer_name=customer_map.get(header.customer, "") if header.customer else "",
			cashier_name=user_map.get(header.cashier, header.cashier) if header.cashier else "",
		)
		serialized["item_count"] = sum(float(i["qty"]) for i in serialized["items"])
		results.append(serialized)
	return results


@frappe.whitelist(methods=["POST"])
def delete_draft_order(outlet: str, order: str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	require_capability(clean_outlet, "can_sell")
	clean_order = require_str(order, "Draf pesanan")

	savepoint = "pos2_delete_draft_order"
	frappe.db.savepoint(savepoint)
	try:
		_lock_and_load_draft_order(clean_outlet, clean_order)
		frappe.delete_doc("POS 2 Order", clean_order, ignore_permissions=True, force=True)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	return {"deleted": True, "name": clean_order}


@frappe.whitelist(methods=["POST"])
def pay_draft_order(outlet: str, order: str, payload: dict | str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_capability(clean_outlet, "can_sell")
	outlet_doc = _load_outlet(clean_outlet, require_active=False)
	clean_order = require_str(order, "Draf pesanan")
	data = parse_dict_arg(payload, "Data pembayaran draf")
	req_id = _validate_client_request_id(data.get("client_request_id"))

	existing_name = _find_order_by_request_id(clean_outlet, req_id)
	if existing_name:
		return {"order": _serialize_existing_order(existing_name), "idempotent_replay": True}

	if not cint(outlet_doc.is_active):
		frappe.throw(frappe._("Outlet '{0}' tidak aktif.").format(clean_outlet), frappe.ValidationError)

	active_shift = resolve_active_shift_for_checkout(
		clean_outlet,
		frappe.session.user,
		access,
		require_shift=bool(cint(outlet_doc.require_shift)),
	)
	order_dt = now_datetime()
	today_date = getdate(order_dt)
	today_str = today_date.isoformat()

	savepoint = "pos2_pay_draft_order"
	frappe.db.savepoint(savepoint)
	try:
		if active_shift:
			_lock_and_verify_shift(active_shift, clean_outlet)
		draft_doc = _lock_and_load_draft_order(clean_outlet, clean_order)
		merged_payload = _merge_draft_payment_payload(draft_doc, data)
		calc = _calculate_checkout(
			outlet_doc,
			merged_payload,
			access,
			strict_payment=True,
			today_str=today_str,
			today_date=today_date,
		)
		if calc["coupon"]:
			_lock_and_increment_coupon(calc["coupon"], today_date, now_dt=order_dt)
		deducted = _lock_and_deduct_stock(
			calc["tracked_deductions"],
			allow_negative=bool(cint(outlet_doc.allow_negative_stock)),
			now_dt=order_dt,
		)
		seq = _next_daily_sequence(clean_outlet, today_str, now_dt=order_dt)
		order_no = _next_paid_order_number(outlet_doc, today_date, seq)
		queue_number = seq if cint(outlet_doc.enable_queue_number) else 0

		draft_doc.order_no = order_no
		draft_doc.shift = active_shift
		draft_doc.cashier = frappe.session.user
		draft_doc.order_datetime = order_dt
		draft_doc.client_request_id = req_id
		draft_doc.status = "Paid"
		draft_doc.queue_number = queue_number
		draft_doc.table_label = (
			optional_str(merged_payload.get("table_label"), "Label meja / pesanan")
			or draft_doc.get("table_label")
			or ""
		)
		draft_doc.buyer_name = calc["buyer_name"]
		draft_doc.customer = calc["customer"]
		draft_doc.order_note = calc["order_note"]
		draft_doc.subtotal = float(calc["subtotal"])
		draft_doc.discount_source = calc["discount_source"]
		draft_doc.promo = calc["promo"]
		draft_doc.coupon = calc["coupon"]
		draft_doc.discount_label = calc["discount_label"]
		draft_doc.discount_amount = float(calc["discount_amount"])
		draft_doc.service_charge_amount = float(calc["service_charge_amount"])
		draft_doc.tax_amount = float(calc["tax_amount"])
		draft_doc.rounding_adjustment = float(calc["rounding_adjustment"])
		draft_doc.grand_total = float(calc["grand_total"])
		draft_doc.payment_method = calc["payment_method"]
		draft_doc.payment_method_name = calc["payment_method_name"]
		draft_doc.payment_category = calc["payment_category"]
		draft_doc.tender_amount = float(calc["tender_amount"])
		draft_doc.change_amount = float(calc["change_amount"])
		draft_doc.set("items", _build_order_item_rows(calc["lines"]))
		with pos2_api_context():
			draft_doc.save(ignore_permissions=True)
		_persist_order_hpp_snapshots(draft_doc, calc)
		_insert_stock_ledger_rows(outlet_doc.name, draft_doc.name, deducted, order_dt)
	except (frappe.DuplicateEntryError, frappe.UniqueValidationError):
		frappe.db.rollback(save_point=savepoint)
		existing_name = _find_order_by_request_id_locked(clean_outlet, req_id)
		if existing_name:
			return {
				"order": _serialize_existing_order(existing_name, locked=True),
				"idempotent_replay": True,
			}
		raise
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	return {
		"order": _serialize_order_doc(draft_doc, customer_name=calc["customer_name"]),
		"idempotent_replay": False,
	}


def _calculate_checkout(
	outlet_doc,
	payload: dict,
	access: dict,
	*,
	strict_payment: bool,
	today_str: str | None = None,
	today_date=None,
) -> dict:
	outlet = outlet_doc.name
	if today_str is None or today_date is None:
		ref_dt = now_datetime()
		today_date = today_date or getdate(ref_dt)
		today_str = today_str or today_date.isoformat()

	raw_items = _validate_raw_items(payload.get("items"))
	products_map, packages_map, pkg_children = _load_checkout_entities(outlet, raw_items)
	_, product_price_overrides, package_price_overrides = (
		load_active_price_list_overrides(outlet_doc)
	)
	lines, tracked_deductions, subtotal, total_hpp = _price_checkout_lines(
		outlet=outlet,
		raw_items=raw_items,
		products_map=products_map,
		packages_map=packages_map,
		pkg_children=pkg_children,
		today_date=today_date,
		product_price_overrides=product_price_overrides,
		package_price_overrides=package_price_overrides,
	)

	discount = _resolve_discount(outlet_doc, payload, access, lines, subtotal, today_str, today_date)
	discount_amount = min(_round_idr(discount["raw_amount"]), subtotal)
	after_discount = subtotal - discount_amount

	sc_pct = _to_decimal(outlet_doc.service_charge_pct)
	service_charge_amount = (
		_round_idr(after_discount * sc_pct / _HUNDRED)
		if cint(outlet_doc.enable_service_charge) and sc_pct > _ZERO
		else _ZERO
	)
	tax_pct = _to_decimal(outlet_doc.tax_pct)
	tax_amount = (
		_round_idr((after_discount + service_charge_amount) * tax_pct / _HUNDRED)
		if cint(outlet_doc.enable_tax) and tax_pct > _ZERO
		else _ZERO
	)
	pre_round_total = after_discount + service_charge_amount + tax_amount
	rounding_step = int(outlet_doc.rounding_step or 0)
	if rounding_step > 0:
		step = Decimal(rounding_step)
		grand_total = _validate_decimal_bounds(
			_round_idr(pre_round_total / step, "Total tagihan") * step,
			"Total tagihan",
		)
		rounding_adjustment = grand_total - pre_round_total
	else:
		grand_total = pre_round_total
		rounding_adjustment = _ZERO

	payment = _resolve_payment(outlet, payload, grand_total, strict_payment=strict_payment)
	customer_doc = _resolve_customer(outlet, payload.get("customer"))
	buyer_name = optional_str(payload.get("buyer_name"), "Nama pembeli") or (
		customer_doc.customer_name if customer_doc else ""
	)
	order_note = optional_str(payload.get("order_note"), "Catatan pesanan") or ""
	stock_warnings = _build_stock_warnings(tracked_deductions, products_map)
	gross_profit = after_discount - total_hpp

	return {
		"lines": lines,
		"tracked_deductions": tracked_deductions,
		"stock_warnings": stock_warnings,
		"subtotal": subtotal,
		"discount_source": discount["source"],
		"promo": discount["promo"],
		"coupon": discount["coupon"],
		"discount_label": discount["label"],
		"discount_amount": discount_amount,
		"after_discount": after_discount,
		"service_charge_amount": service_charge_amount,
		"tax_amount": tax_amount,
		"pre_round_total": pre_round_total,
		"rounding_step": rounding_step,
		"rounding_adjustment": rounding_adjustment,
		"grand_total": grand_total,
		"total_hpp": total_hpp,
		"gross_profit": gross_profit,
		"payment_method": payment["name"],
		"payment_method_name": payment["method_name"],
		"payment_category": payment["payment_category"],
		"tender_amount": payment["tender_amount"],
		"change_amount": payment["change_amount"],
		"customer": customer_doc.name if customer_doc else None,
		"customer_name": customer_doc.customer_name if customer_doc else "",
		"buyer_name": buyer_name,
		"order_note": order_note,
	}


def _fetch_catalog_products(outlet: str) -> list[dict]:
	products = frappe.get_all(
		"POS 2 Product",
		filters={"outlet": outlet, "is_active": 1, "show_in_pos": 1},
		fields=list(PRODUCT_CATALOG_FIELDS),
		order_by="sort_order asc, product_name asc",
		limit=0,
	)
	unit_names = list({row.unit for row in products if row.unit})
	unit_map = {}
	if unit_names:
		units = frappe.get_all(
			"POS 2 Unit",
			filters={"name": ["in", unit_names], "outlet": outlet},
			fields=["name", "unit_name"],
			limit=len(unit_names),
		)
		unit_map = {row.name: row.unit_name for row in units}
	for row in products:
		row["unit_name"] = unit_map.get(row.unit, "") if row.unit else ""
	_apply_auto_recipe_catalog_stock(outlet, products)
	return products


def _fetch_catalog_packages(outlet: str, today_str: str) -> list[dict]:
	pkg_table = frappe.qb.DocType("POS 2 Package")
	packages = (
		frappe.qb.from_(pkg_table)
		.select(*(pkg_table[f] for f in PACKAGE_CATALOG_FIELDS))
		.where(pkg_table.outlet == outlet)
		.where(pkg_table.is_active == 1)
		.where(pkg_table.valid_from.isnull() | (pkg_table.valid_from <= today_str))
		.where(pkg_table.valid_upto.isnull() | (pkg_table.valid_upto >= today_str))
		.orderby(pkg_table.package_name)
		.orderby(pkg_table.name)
		.run(as_dict=True)
	)
	if not packages:
		return []

	package_names = [row["name"] for row in packages]
	grouped = {
		key: _fetch_package_children(doctype, fields, key, package_names)
		for key, doctype, fields in _PACKAGE_CHILD_SPECS
	}
	component_ids = {
		child["product"]
		for key in ("items", "options")
		for rows in grouped[key].values()
		for child in rows
		if child.get("product")
	}
	meta_map = _fetch_component_meta(outlet, component_ids)

	for row in packages:
		pkg_name = row["name"]
		items = grouped["items"].get(pkg_name, [])
		groups = sorted(
			grouped["groups"].get(pkg_name, []),
			key=lambda g: (cint(g.get("sort_order")), cint(g.get("idx"))),
		)
		options = grouped["options"].get(pkg_name, [])
		for child in (*items, *options):
			meta = meta_map.get(child.get("product"), {})
			child["product_name"] = meta.get("product_name", "")
			child["track_stock"] = cint(meta.get("track_stock"))
			child["current_stock"] = float(_to_decimal(meta.get("current_stock")))
			child["image"] = meta.get("image")
			child["is_active"] = cint(meta.get("is_active"))
		row["items"] = items
		row["groups"] = groups
		row["options"] = options
	return packages


def _fetch_component_meta(outlet: str, product_ids: set[str]) -> dict[str, dict]:
	if not product_ids:
		return {}
	rows = frappe.get_all(
		"POS 2 Product",
		filters={"name": ["in", sorted(product_ids)], "outlet": outlet},
		fields=list(COMPONENT_META_FIELDS),
		limit=len(product_ids),
	)
	_apply_auto_recipe_catalog_stock(outlet, rows)
	return {row.name: row for row in rows}


def _apply_auto_recipe_catalog_stock(outlet: str, rows: list[dict]) -> None:
	if not rows or not is_production_bom_enabled(outlet):
		return
	comp_map = load_product_components(outlet, [row["name"] for row in rows], auto_only=True)
	if not comp_map:
		return
	for row in rows:
		comps = comp_map.get(row["name"])
		if not comps:
			continue
		available, _ = compute_component_availability(comps)
		if available is None:
			row["track_stock"] = 0
			row["current_stock"] = 0.0
			continue
		row["track_stock"] = 1
		row["current_stock"] = available


def _fetch_active_promos(
	outlet: str, today_str: str, *, auto_apply: int, include_modified: bool
) -> list[dict]:
	fields = (*PROMO_CATALOG_FIELDS, "modified") if include_modified else PROMO_CATALOG_FIELDS
	promo_table = frappe.qb.DocType("POS 2 Promo")
	return (
		frappe.qb.from_(promo_table)
		.select(*(promo_table[f] for f in fields))
		.where(promo_table.outlet == outlet)
		.where(promo_table.is_active == 1)
		.where(promo_table.auto_apply == cint(auto_apply))
		.where(promo_table.valid_from.isnull() | (promo_table.valid_from <= today_str))
		.where(promo_table.valid_upto.isnull() | (promo_table.valid_upto >= today_str))
		.orderby(promo_table.modified, order=frappe.qb.desc)
		.orderby(promo_table.promo_name)
		.run(as_dict=True)
	)


def _validate_raw_items(raw_items) -> list[dict]:
	if not isinstance(raw_items, list) or not raw_items:
		frappe.throw("Keranjang belanja tidak boleh kosong.", frappe.ValidationError)

	parsed: list[dict] = []
	for idx, row in enumerate(raw_items, start=1):
		if not isinstance(row, dict):
			frappe.throw(f"Baris item ke-{idx} tidak valid.", frappe.ValidationError)
		product_id = optional_str(row.get("product"), "Produk")
		package_id = optional_str(row.get("package"), "Paket")
		if bool(product_id) == bool(package_id):
			frappe.throw(
				f"Baris item ke-{idx} harus memilih salah satu: produk atau paket.",
				frappe.ValidationError,
			)
		qty_val = parse_float(row.get("qty"), f"Qty item ke-{idx}")
		if qty_val <= 0:
			frappe.throw(f"Qty item ke-{idx} harus lebih besar dari 0.", frappe.ValidationError)

		selected_options = row.get("selected_options")
		if selected_options is None:
			selected_options = []
		elif not isinstance(selected_options, list):
			frappe.throw(f"Opsi paket pada item ke-{idx} harus berupa daftar.", frappe.ValidationError)

		parsed.append(
			{
				"product": product_id,
				"package": package_id,
				"qty": _to_decimal(qty_val, f"Qty item ke-{idx}"),
				"item_note": optional_str(row.get("item_note"), "Catatan item") or "",
				"selected_options": selected_options,
			}
		)
	return parsed


def _load_checkout_entities(outlet: str, raw_items: list[dict]) -> tuple[dict, dict, dict]:
	product_ids = {row["product"] for row in raw_items if row["product"]}
	package_ids = sorted({row["package"] for row in raw_items if row["package"]})

	packages_map: dict[str, dict] = {}
	pkg_children: dict[str, dict[str, list]] = {}
	if package_ids:
		pkg_rows = frappe.get_all(
			"POS 2 Package",
			filters={"name": ["in", package_ids]},
			fields=list(PACKAGE_CATALOG_FIELDS),
			limit=len(package_ids),
		)
		packages_map = {row.name: row for row in pkg_rows}
		for pkg_id in package_ids:
			pkg = packages_map.get(pkg_id)
			if not pkg:
				frappe.throw(f"Paket '{pkg_id}' tidak ditemukan.", frappe.DoesNotExistError)
			if pkg.outlet != outlet:
				frappe.throw(f"Paket '{pkg_id}' bukan milik outlet {outlet}.", frappe.PermissionError)
		pkg_children = {
			key: _fetch_package_children(doctype, fields, key, package_ids)
			for key, doctype, fields in _PACKAGE_CHILD_SPECS
		}
		for key in ("items", "options"):
			for rows in pkg_children[key].values():
				for child in rows:
					if child.get("product"):
						product_ids.add(child["product"])

	products_map: dict[str, dict] = {}
	if product_ids:
		sorted_pids = sorted(product_ids)
		# Read server-side HPP for order snapshots; never expose it in API responses.
		prod_rows = frappe.get_all(
			"POS 2 Product",
			filters={"name": ["in", sorted_pids]},
			fields=[
				"name",
				"outlet",
				"product_name",
				"category",
				"price",
				"hpp",
				"track_stock",
				"show_in_pos",
				"current_stock",
				"is_active",
			],
			limit=len(sorted_pids),
		)
		products_map = {row.name: row for row in prod_rows}
	return products_map, packages_map, pkg_children


def _price_checkout_lines(
	*,
	outlet: str,
	raw_items: list[dict],
	products_map: dict[str, dict],
	packages_map: dict[str, dict],
	pkg_children: dict[str, dict[str, list]],
	today_date,
	product_price_overrides: dict[str, Decimal] | None = None,
	package_price_overrides: dict[str, Decimal] | None = None,
) -> tuple[list[dict], dict[str, Decimal], Decimal, Decimal]:
	lines: list[dict] = []
	tracked_deductions: dict[str, Decimal] = defaultdict(lambda: _ZERO)
	subtotal = _ZERO
	total_hpp = _ZERO
	prod_overrides = product_price_overrides or {}
	pkg_overrides = package_price_overrides or {}
	auto_recipes = (
		load_product_components(outlet, products_map.keys(), auto_only=True)
		if is_production_bom_enabled(outlet)
		else {}
	)
	for comps in auto_recipes.values():
		for ing in comps:
			if ing["product"] not in products_map:
				products_map[ing["product"]] = frappe._dict(
					name=ing["product"],
					product_name=ing["product_name"],
					current_stock=float(ing["current_stock"]),
					track_stock=ing["track_stock"],
					hpp=float(ing["hpp"]),
					is_active=ing["is_active"],
				)

	for row in raw_items:
		qty = row["qty"]
		if row["product"]:
			prod = _require_active_outlet_product(products_map, row["product"], outlet)
			if cint(prod.get("show_in_pos", 1)) != 1:
				frappe.throw(
					f"Produk '{prod.product_name}' tidak tersedia untuk dijual di kasir.",
					frappe.ValidationError,
				)
			unit_price, _price_source = resolve_product_selling_price(prod, prod_overrides)
			if unit_price is None:
				frappe.throw(
					frappe._("Produk '{0}' belum memiliki harga jual.").format(prod.product_name),
					frappe.ValidationError,
				)
			unit_hpp, item_deductions, used_recipe = _expand_product_consumption(prod, qty, auto_recipes)
			line_total = _round_idr(unit_price * qty)
			line_hpp = _round_idr(unit_hpp * qty)
			for pid, dqty in item_deductions:
				tracked_deductions[pid] += dqty
			lines.append(
				{
					"product": prod.name,
					"package": None,
					"is_package": 0,
					"category": prod.category,
					"item_name_snapshot": prod.product_name,
					"qty": qty,
					"unit_price": unit_price,
					"unit_hpp_snapshot": unit_hpp,
					"total_hpp": line_hpp,
					"line_discount": _ZERO,
					"line_total": line_total,
					"item_note": row["item_note"],
					"package_selections": [],
					"package_selections_json": "",
					"recipe_deductions_json": _serialize_recipe_deductions(item_deductions) if used_recipe else "",
				}
			)
		else:
			pkg = packages_map[row["package"]]
			if not cint(pkg.is_active):
				frappe.throw(f"Paket '{pkg.package_name}' tidak aktif.", frappe.ValidationError)
			if not _is_date_valid(pkg.valid_from, pkg.valid_upto, today_date):
				frappe.throw(f"Paket '{pkg.package_name}' sedang tidak berlaku.", frappe.ValidationError)

			pkg_price, _pkg_price_source = resolve_package_selling_price(pkg, pkg_overrides)
			if pkg_price is None:
				frappe.throw(
					frappe._("Paket '{0}' belum memiliki harga jual.").format(pkg.package_name),
					frappe.ValidationError,
				)
			pkg_line = _build_package_line(
				outlet=outlet,
				pkg=pkg,
				raw_row=row,
				products_map=products_map,
				pkg_children=pkg_children,
				tracked_deductions=tracked_deductions,
				auto_recipes=auto_recipes,
				base_price_override=pkg_price,
			)
			line_total = pkg_line["line_total"]
			line_hpp = pkg_line["total_hpp"]
			lines.append(pkg_line)

		subtotal += line_total
		total_hpp += line_hpp

	return lines, dict(tracked_deductions), subtotal, total_hpp


def _expand_product_consumption(
	prod: dict,
	qty: Decimal,
	components_map: dict[str, list[dict]],
) -> tuple[Decimal, list[tuple[str, Decimal]], bool]:
	comps = components_map.get(prod.name)
	if not comps:
		unit_hpp = _to_decimal(prod.hpp)
		deductions = [(prod.name, qty)] if cint(prod.track_stock) else []
		return unit_hpp, deductions, False

	qty_prec = Decimal("0.000001")
	raw_unit_hpp = sum((ing["qty"] * ing["hpp"] for ing in comps), _ZERO)
	unit_hpp = _round_idr(raw_unit_hpp)
	deductions: list[tuple[str, Decimal]] = []
	for ing in comps:
		if not cint(ing["track_stock"]):
			continue
		deduct_qty = (qty * ing["qty"]).quantize(qty_prec, rounding=ROUND_HALF_UP)
		if deduct_qty > _ZERO:
			deductions.append((ing["product"], deduct_qty))
	return unit_hpp, deductions, True


def _serialize_recipe_deductions(entries) -> str:
	grouped: dict[str, Decimal] = defaultdict(lambda: _ZERO)
	for product_id, qty in entries:
		if product_id and qty > _ZERO:
			grouped[product_id] += qty
	payload = [
		{"product": pid, "qty": float(qty)}
		for pid, qty in sorted(grouped.items())
		if qty > _ZERO
	]
	return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _build_package_line(
	*,
	outlet: str,
	pkg: dict,
	raw_row: dict,
	products_map: dict[str, dict],
	pkg_children: dict[str, dict[str, list]],
	tracked_deductions: dict[str, Decimal],
	auto_recipes: dict[str, dict] | None = None,
	base_price_override: Decimal | None = None,
) -> dict:
	pkg_name = pkg.name
	fixed_items = pkg_children["items"].get(pkg_name, [])
	groups = pkg_children["groups"].get(pkg_name, [])
	options = pkg_children["options"].get(pkg_name, [])
	selected_opts = _resolve_package_options(pkg.package_name, groups, options, raw_row["selected_options"])
	qty = raw_row["qty"]
	recipes_map = auto_recipes or {}
	line_deductions: list[tuple[str, Decimal]] = []
	used_any_recipe = False

	fixed_hpp = _ZERO
	for item in fixed_items:
		comp = _require_active_outlet_product(products_map, item["product"], outlet)
		comp_qty = _to_decimal(item["qty"])
		comp_unit_hpp, comp_deductions, used_recipe = _expand_product_consumption(
			comp, comp_qty * qty, recipes_map
		)
		fixed_hpp += comp_qty * comp_unit_hpp
		used_any_recipe = used_any_recipe or used_recipe
		for pid, dqty in comp_deductions:
			tracked_deductions[pid] += dqty
			line_deductions.append((pid, dqty))

	extra_price = _ZERO
	options_hpp = _ZERO
	selections: list[dict] = []
	for opt in selected_opts:
		comp = _require_active_outlet_product(products_map, opt["product"], outlet)
		opt_extra = _to_decimal(opt.get("extra_price"))
		extra_price += opt_extra
		comp_unit_hpp, comp_deductions, used_recipe = _expand_product_consumption(
			comp, qty, recipes_map
		)
		options_hpp += comp_unit_hpp
		used_any_recipe = used_any_recipe or used_recipe
		for pid, dqty in comp_deductions:
			tracked_deductions[pid] += dqty
			line_deductions.append((pid, dqty))
		selections.append(
			{
				"group_title": opt["group_title"],
				"product": comp.name,
				"product_name": comp.product_name,
				"extra_price": float(opt_extra),
			}
		)

	base_price = base_price_override if base_price_override is not None else _to_decimal(pkg.base_price)
	unit_price = base_price + extra_price
	unit_hpp = _round_idr(fixed_hpp + options_hpp)
	return {
		"product": None,
		"package": pkg.name,
		"is_package": 1,
		"category": pkg.category,
		"item_name_snapshot": pkg.package_name,
		"qty": qty,
		"unit_price": unit_price,
		"unit_hpp_snapshot": unit_hpp,
		"total_hpp": _round_idr(unit_hpp * qty),
		"line_discount": _ZERO,
		"line_total": _round_idr(unit_price * qty),
		"item_note": raw_row["item_note"],
		"package_selections": selections,
		"package_selections_json": json.dumps(selections, ensure_ascii=False, separators=(",", ":")),
		"recipe_deductions_json": _serialize_recipe_deductions(line_deductions) if used_any_recipe else "",
	}


def _resolve_package_options(
	package_name: str,
	groups: list[dict],
	options: list[dict],
	raw_selected: list,
) -> list[dict]:
	by_name = {opt["name"]: opt for opt in options}
	by_group_product: dict[tuple[str, str], list[dict]] = defaultdict(list)
	for opt in options:
		by_group_product[(opt["group_title"], opt["product"])].append(opt)

	selected: list[dict] = []
	for entry in raw_selected:
		matched = None
		if isinstance(entry, str):
			matched = by_name.get(entry.strip())
		elif isinstance(entry, dict):
			opt_name = optional_str(entry.get("name"), "ID opsi paket")
			if opt_name:
				candidate = by_name.get(opt_name)
				group_title = optional_str(entry.get("group_title"), "Grup opsi")
				product_id = optional_str(entry.get("product"), "Produk opsi")
				if (
					candidate
					and (not group_title or candidate["group_title"] == group_title)
					and (not product_id or candidate["product"] == product_id)
				):
					matched = candidate
			else:
				group_title = require_str(entry.get("group_title"), "Grup opsi")
				product_id = require_str(entry.get("product"), "Produk opsi")
				candidates = by_group_product.get((group_title, product_id)) or []
				if len(candidates) > 1:
					frappe.throw(
						f"Opsi paket '{product_id}' pada grup '{group_title}' bersifat ambigu; sertakan ID opsi.",
						frappe.ValidationError,
					)
				matched = candidates[0] if candidates else None
		if not matched:
			frappe.throw(
				f"Opsi paket tidak valid pada paket '{package_name}'.",
				frappe.ValidationError,
			)
		selected.append(matched)

	counts = Counter(opt["group_title"] for opt in selected)
	for group in groups:
		title = group["group_title"]
		count = counts.get(title, 0)
		min_select = cint(group.get("min_select"))
		raw_max = cint(group.get("max_select"))
		max_select = raw_max if raw_max > 0 else (min_select if min_select > 0 else 0)
		if count < min_select:
			frappe.throw(
				f"Grup '{title}' pada paket '{package_name}' memerlukan minimal {min_select} pilihan.",
				frappe.ValidationError,
			)
		if max_select > 0 and count > max_select:
			frappe.throw(
				f"Grup '{title}' pada paket '{package_name}' maksimal {max_select} pilihan.",
				frappe.ValidationError,
			)
	return selected


def _resolve_discount(
	outlet_doc,
	payload: dict,
	access: dict,
	lines: list[dict],
	subtotal: Decimal,
	today_str: str,
	today_date,
) -> dict:
	raw_coupon = optional_str(payload.get("coupon_code"), "Kode kupon")
	coupon_code = normalize_code(raw_coupon) if raw_coupon else None
	selected_promo = optional_str(payload.get("promo"), "Promo")
	manual_pct = _parse_optional_non_negative_decimal(payload.get("manual_discount_pct"), "Diskon manual (%)")
	manual_amount = _parse_optional_non_negative_decimal(
		payload.get("manual_discount_amount"), "Diskon manual (Rp)"
	)
	has_manual = manual_pct > _ZERO or manual_amount > _ZERO

	if manual_pct > _ZERO and manual_amount > _ZERO:
		frappe.throw("Pilih salah satu: diskon manual persen atau nominal.", frappe.ValidationError)
	if has_manual and coupon_code:
		frappe.throw("Diskon manual dan kupon tidak dapat digabungkan.", frappe.ValidationError)
	if selected_promo and coupon_code:
		frappe.throw("Promo dan kupon tidak dapat digabungkan.", frappe.ValidationError)
	if selected_promo and has_manual:
		frappe.throw("Promo dan diskon manual tidak dapat digabungkan.", frappe.ValidationError)

	if has_manual:
		return _apply_manual_discount(outlet_doc, access, subtotal, manual_pct, manual_amount)
	if coupon_code:
		return _apply_coupon_discount(outlet_doc.name, coupon_code, subtotal, today_date)
	if selected_promo:
		return _apply_manual_promo(outlet_doc.name, selected_promo, lines, subtotal, today_date)
	return _pick_best_auto_promo(outlet_doc.name, lines, subtotal, today_str)


def _apply_manual_discount(
	outlet_doc,
	access: dict,
	subtotal: Decimal,
	manual_pct: Decimal,
	manual_amount: Decimal,
) -> dict:
	if manual_pct > _HUNDRED:
		frappe.throw("Diskon manual (%) maksimal 100%.", frappe.ValidationError)

	is_cashier = access["role_level"] == ROLE_CASHIER
	if is_cashier:
		max_pct = _to_decimal(outlet_doc.max_cashier_discount_pct)
		if not cint(outlet_doc.allow_cashier_manual_discount) or max_pct <= _ZERO:
			frappe.throw(
				"Diskon manual kasir tidak diizinkan atau batas maksimum belum diatur.",
				frappe.ValidationError,
			)
		if manual_pct > _ZERO and manual_pct > max_pct:
			frappe.throw(
				f"Diskon manual melebihi batas kasir ({_format_pct(max_pct)}%).",
				frappe.ValidationError,
			)
		if manual_amount > _ZERO and (
			subtotal <= _ZERO or max(manual_amount, _round_idr(manual_amount)) * _HUNDRED > subtotal * max_pct
		):
			frappe.throw(
				f"Diskon manual melebihi batas kasir ({_format_pct(max_pct)}%).",
				frappe.ValidationError,
			)

	if manual_pct > _ZERO:
		raw_amount = subtotal * manual_pct / _HUNDRED
		label = f"Diskon Manual ({_format_pct(manual_pct)}%)"
	else:
		raw_amount = manual_amount
		label = "Diskon Manual"
	return {"source": "Manual", "promo": None, "coupon": None, "label": label, "raw_amount": raw_amount}


def _apply_coupon_discount(outlet: str, coupon_code: str, subtotal: Decimal, today_date) -> dict:
	coupon = frappe.db.get_value(
		"POS 2 Coupon",
		{"outlet": outlet, "coupon_code": coupon_code},
		[
			"name",
			"coupon_code",
			"discount_type",
			"discount_value",
			"max_discount_amount",
			"min_order_amount",
			"max_uses",
			"used_count",
			"valid_from",
			"valid_upto",
			"is_active",
		],
		as_dict=True,
	)
	if not coupon:
		frappe.throw(f"Kupon '{coupon_code}' tidak ditemukan.", frappe.ValidationError)
	if not cint(coupon.is_active):
		frappe.throw(f"Kupon '{coupon_code}' sudah tidak aktif.", frappe.ValidationError)
	if not _is_date_valid(coupon.valid_from, coupon.valid_upto, today_date):
		frappe.throw(f"Kupon '{coupon_code}' sedang tidak berlaku.", frappe.ValidationError)
	min_order = _to_decimal(coupon.min_order_amount)
	if subtotal < min_order:
		frappe.throw(
			f"Minimum belanja untuk kupon '{coupon_code}' belum terpenuhi.",
			frappe.ValidationError,
		)
	max_uses = cint(coupon.max_uses)
	if max_uses > 0 and cint(coupon.used_count) >= max_uses:
		frappe.throw(f"Kuota kupon '{coupon_code}' telah habis.", frappe.ValidationError)

	val = _to_decimal(coupon.discount_value)
	raw_amount = subtotal * val / _HUNDRED if coupon.discount_type == "Percentage" else val
	max_cap = _to_decimal(coupon.max_discount_amount)
	if max_cap > _ZERO:
		raw_amount = min(raw_amount, max_cap)
	return {
		"source": "Coupon",
		"promo": None,
		"coupon": coupon.name,
		"label": f"Kupon {coupon.coupon_code}",
		"raw_amount": raw_amount,
	}


def _apply_manual_promo(
	outlet: str, promo_name: str, lines: list[dict], subtotal: Decimal, today_date
) -> dict:
	promo = frappe.db.get_value(
		"POS 2 Promo",
		promo_name,
		list(PROMO_CATALOG_FIELDS),
		as_dict=True,
	)
	if not promo or promo.outlet != outlet:
		frappe.throw(f"Promo '{promo_name}' tidak ditemukan.", frappe.ValidationError)
	if not cint(promo.is_active):
		frappe.throw(f"Promo '{promo.promo_name}' sudah tidak aktif.", frappe.ValidationError)
	if not _is_date_valid(promo.valid_from, promo.valid_upto, today_date):
		frappe.throw(f"Promo '{promo.promo_name}' sedang tidak berlaku.", frappe.ValidationError)
	if subtotal < _to_decimal(promo.min_order_amount):
		frappe.throw(
			f"Minimum belanja untuk promo '{promo.promo_name}' belum terpenuhi.",
			frappe.ValidationError,
		)
	raw_amount = _compute_promo_amount(promo, lines, subtotal)
	max_cap = _to_decimal(promo.max_discount_amount)
	if max_cap > _ZERO:
		raw_amount = min(raw_amount, max_cap)
	rounded = min(_round_idr(raw_amount), subtotal)
	if rounded <= _ZERO:
		frappe.throw(
			f"Promo '{promo.promo_name}' tidak berlaku untuk item di keranjang saat ini.",
			frappe.ValidationError,
		)
	return {
		"source": "Promo",
		"promo": promo.name,
		"coupon": None,
		"label": promo.promo_name,
		"raw_amount": raw_amount,
	}


def _pick_best_auto_promo(outlet: str, lines: list[dict], subtotal: Decimal, today_str: str) -> dict:
	promos = _fetch_active_promos(outlet, today_str, auto_apply=1, include_modified=True)
	best_key = None
	best_result = None

	for promo in promos:
		if subtotal < _to_decimal(promo.min_order_amount):
			continue
		raw_amount = _compute_promo_amount(promo, lines, subtotal)
		max_cap = _to_decimal(promo.max_discount_amount)
		if max_cap > _ZERO:
			raw_amount = min(raw_amount, max_cap)
		rounded = min(_round_idr(raw_amount), subtotal)
		if rounded <= _ZERO:
			continue
		rank_key = (rounded, str(promo.modified or ""), promo.name)
		if best_key is None or rank_key > best_key:
			best_key = rank_key
			best_result = {
				"source": "Promo",
				"promo": promo.name,
				"coupon": None,
				"label": promo.promo_name,
				"raw_amount": raw_amount,
			}

	if best_result:
		return best_result
	return {"source": "None", "promo": None, "coupon": None, "label": "", "raw_amount": _ZERO}


def _compute_promo_amount(promo: dict, lines: list[dict], subtotal: Decimal) -> Decimal:
	val = _to_decimal(promo.discount_value)
	scope = promo.scope
	if scope == "Order":
		return subtotal * val / _HUNDRED if promo.discount_type == "Percentage" else val

	if scope == "Category":
		matching = [row for row in lines if row.get("category") == promo.target_category]
	elif scope == "Product":
		matching = [
			row for row in lines if not row["is_package"] and row["product"] == promo.target_product
		]
	else:
		return _ZERO

	if not matching:
		return _ZERO
	if promo.discount_type == "Percentage":
		return sum((row["line_total"] for row in matching), _ZERO) * val / _HUNDRED
	# Fixed-amount scoped promos apply once per qualifying row, capped at each row's subtotal.
	return sum((min(val, row["line_total"]) for row in matching), _ZERO)


def _resolve_payment(outlet: str, payload: dict, grand_total: Decimal, *, strict_payment: bool) -> dict:
	pm_name = optional_str(payload.get("payment_method"), "Metode pembayaran")
	raw_tender = payload.get("tender_amount")
	tender_supplied = raw_tender is not None and not (isinstance(raw_tender, str) and not raw_tender.strip())
	tender_input = _parse_optional_non_negative_decimal(raw_tender, "Nominal diterima")

	if not pm_name:
		if strict_payment:
			frappe.throw("Metode pembayaran wajib dipilih.", frappe.ValidationError)
		return {
			"name": None,
			"method_name": None,
			"payment_category": None,
			"tender_amount": _ZERO,
			"change_amount": _ZERO,
		}

	pm = frappe.db.get_value(
		"POS 2 Payment Method",
		pm_name,
		["name", "outlet", "method_name", "payment_category", "is_active"],
		as_dict=True,
	)
	if not pm:
		frappe.throw(f"Metode pembayaran '{pm_name}' tidak ditemukan.", frappe.DoesNotExistError)
	if pm.outlet != outlet:
		frappe.throw(
			f"Metode pembayaran '{pm_name}' bukan milik outlet {outlet}.",
			frappe.PermissionError,
		)
	if not cint(pm.is_active):
		frappe.throw(f"Metode pembayaran '{pm.method_name}' tidak aktif.", frappe.ValidationError)

	if pm.payment_category in NON_CASH_CATEGORIES:
		return {
			"name": pm.name,
			"method_name": pm.method_name,
			"payment_category": pm.payment_category,
			"tender_amount": grand_total,
			"change_amount": _ZERO,
		}

	if strict_payment:
		if (not tender_supplied and grand_total > _ZERO) or tender_input < grand_total:
			frappe.throw("Nominal diterima kurang dari total tagihan.", frappe.ValidationError)
		return {
			"name": pm.name,
			"method_name": pm.method_name,
			"payment_category": pm.payment_category,
			"tender_amount": tender_input,
			"change_amount": tender_input - grand_total,
		}

	change = tender_input - grand_total if tender_supplied and tender_input >= grand_total else _ZERO
	return {
		"name": pm.name,
		"method_name": pm.method_name,
		"payment_category": pm.payment_category,
		"tender_amount": tender_input if tender_supplied else _ZERO,
		"change_amount": change,
	}


def _resolve_customer(outlet: str, raw_customer):
	customer_id = optional_str(raw_customer, "Pelanggan")
	if not customer_id:
		return None
	customer = frappe.db.get_value(
		"POS 2 Customer",
		customer_id,
		["name", "outlet", "customer_name", "is_active"],
		as_dict=True,
	)
	if not customer:
		frappe.throw(f"Pelanggan '{customer_id}' tidak ditemukan.", frappe.DoesNotExistError)
	if customer.outlet != outlet:
		frappe.throw(f"Pelanggan '{customer_id}' bukan milik outlet {outlet}.", frappe.PermissionError)
	if not cint(customer.is_active):
		frappe.throw(f"Pelanggan '{customer.customer_name}' tidak aktif.", frappe.ValidationError)
	return customer


def _lock_and_verify_shift(shift_name: str, outlet: str) -> None:
	rows = frappe.db.sql(
		"SELECT status, outlet FROM `tabPOS 2 Shift` WHERE name = %s FOR UPDATE",
		(shift_name,),
		as_dict=True,
	)
	if not rows or rows[0].outlet != outlet or rows[0].status != "Open":
		frappe.throw("Shift sudah ditutup. Silakan buka shift baru.", frappe.ValidationError)


def _lock_and_increment_coupon(coupon_name: str, today_date, *, now_dt=None) -> None:
	rows = frappe.db.sql(
		"SELECT name, coupon_code, used_count, max_uses, is_active, valid_from, valid_upto "
		"FROM `tabPOS 2 Coupon` WHERE name = %s FOR UPDATE",
		(coupon_name,),
		as_dict=True,
	)
	if not rows:
		frappe.throw("Kupon tidak ditemukan.", frappe.ValidationError)
	row = rows[0]
	if not cint(row.is_active):
		frappe.throw(f"Kupon '{row.coupon_code}' sudah tidak aktif.", frappe.ValidationError)
	if not _is_date_valid(row.valid_from, row.valid_upto, today_date):
		frappe.throw(f"Kupon '{row.coupon_code}' sedang tidak berlaku.", frappe.ValidationError)
	used = cint(row.used_count)
	max_uses = cint(row.max_uses)
	if max_uses > 0 and used >= max_uses:
		frappe.throw(f"Kuota kupon '{row.coupon_code}' telah habis.", frappe.ValidationError)
	coupon_table = frappe.qb.DocType("POS 2 Coupon")
	(
		frappe.qb.update(coupon_table)
		.set(coupon_table.used_count, used + 1)
		.set(coupon_table.modified, now_dt or now_datetime())
		.where(coupon_table.name == coupon_name)
	).run()


def _lock_and_deduct_stock(
	tracked_deductions: dict[str, Decimal],
	*,
	allow_negative: bool,
	now_dt=None,
) -> list[tuple[str, Decimal, Decimal, Decimal]]:
	product_table = frappe.qb.DocType("POS 2 Product")
	deducted: list[tuple[str, Decimal, Decimal, Decimal]] = []
	modified_dt = now_dt or now_datetime()
	# Lock products in sorted order to avoid deadlocks across concurrent checkouts.
	for product_name in sorted(tracked_deductions.keys()):
		required_qty = tracked_deductions[product_name]
		rows = frappe.db.sql(
			"SELECT name, product_name, current_stock, hpp "
			"FROM `tabPOS 2 Product` WHERE name = %s FOR UPDATE",
			(product_name,),
			as_dict=True,
		)
		if not rows:
			frappe.throw(f"Produk '{product_name}' tidak ditemukan.", frappe.DoesNotExistError)
		available = _to_decimal(rows[0].current_stock)
		prod_hpp = _to_decimal(rows[0].hpp)
		new_stock = available - required_qty
		if not allow_negative and new_stock < _ZERO:
			frappe.throw(
				f"Stok '{rows[0].product_name}' tidak mencukupi (tersedia {float(available)}, butuh {float(required_qty)}).",
				frappe.ValidationError,
			)
		(
			frappe.qb.update(product_table)
			.set(product_table.current_stock, float(new_stock))
			.set(product_table.modified, modified_dt)
			.where(product_table.name == product_name)
		).run()
		deducted.append((product_name, required_qty, new_stock, prod_hpp))
	return deducted


def _insert_stock_ledger_rows(
	outlet: str,
	order_name: str,
	deducted: list[tuple[str, Decimal, Decimal, Decimal]],
	posting_datetime,
) -> None:
	for product_name, required_qty, new_stock, prod_hpp in deducted:
		frappe.get_doc(
			{
				"doctype": "POS 2 Stock Ledger",
				"outlet": outlet,
				"product": product_name,
				"posting_datetime": posting_datetime,
				"voucher_type": "POS 2 Order",
				"voucher_no": order_name,
				"qty_change": -float(required_qty),
				"balance_after": float(new_stock),
				"unit_cost": float(prod_hpp),
				"hpp_after": float(prod_hpp),
				"created_by": frappe.session.user,
			}
		).insert(ignore_permissions=True)


def _next_paid_order_number(outlet_doc, today_date, daily_seq: int) -> str:
	rule = get_naming_rule("order")
	if (
		rule["include_outlet"]
		and rule["outlet_format"] == "Full"
		and rule["date_format"] in ("YYYYMMDD", "YYMMDD")
	):
		return format_document_number(
			rule,
			outlet_doc.name,
			daily_seq,
			posting_date=today_date,
			outlet_name=outlet_doc.get("outlet_name"),
		)

	pattern_prefix, digits = build_series_prefix(
		rule,
		outlet_doc.name,
		posting_date=today_date,
		outlet_name=outlet_doc.get("outlet_name"),
	)
	escaped_prefix = pattern_prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
	if rule["include_outlet"] and rule["outlet_format"] == "Full":
		rows = frappe.db.sql(
			"SELECT `order_no` FROM `tabPOS 2 Order` "
			"WHERE outlet = %s AND `order_no` LIKE %s ESCAPE '\\\\' FOR UPDATE",
			(outlet_doc.name, f"{escaped_prefix}%"),
		)
	else:
		rows = frappe.db.sql(
			"SELECT `order_no` FROM `tabPOS 2 Order` "
			"WHERE `order_no` LIKE %s ESCAPE '\\\\' FOR UPDATE",
			(f"{escaped_prefix}%",),
		)
	max_seq = 0
	for (existing_no,) in rows:
		if not existing_no or not existing_no.startswith(pattern_prefix):
			continue
		suffix = existing_no[len(pattern_prefix):]
		if suffix.isascii() and suffix.isdigit():
			max_seq = max(max_seq, int(suffix))
	return f"{pattern_prefix}{max_seq + 1:0{digits}d}"


def _next_daily_sequence(outlet: str, queue_date: str, *, now_dt=None) -> int:
	qc_table = frappe.qb.DocType("POS 2 Queue Counter")
	saw_duplicate = False
	for _ in range(5):
		# Non-locking read avoids compatible InnoDB gap locks on the first order of the day.
		exists = saw_duplicate or frappe.db.get_value(
			"POS 2 Queue Counter",
			{"outlet": outlet, "queue_date": queue_date},
			"name",
		)
		if exists:
			rows = frappe.db.sql(
				"SELECT name, last_number FROM `tabPOS 2 Queue Counter` "
				"WHERE outlet = %s AND queue_date = %s FOR UPDATE",
				(outlet, queue_date),
				as_dict=True,
			)
			if rows:
				next_seq = cint(rows[0].last_number) + 1
				(
					frappe.qb.update(qc_table)
					.set(qc_table.last_number, next_seq)
					.set(qc_table.modified, now_dt or now_datetime())
					.where(qc_table.name == rows[0].name)
				).run()
				return next_seq
			saw_duplicate = False
			continue
		inner_sp = "pos2_queue_init"
		frappe.db.savepoint(inner_sp)
		try:
			frappe.get_doc(
				{
					"doctype": "POS 2 Queue Counter",
					"outlet": outlet,
					"queue_date": queue_date,
					"last_number": 1,
				}
			).insert(ignore_permissions=True)
			return 1
		except (frappe.DuplicateEntryError, frappe.UniqueValidationError):
			frappe.db.rollback(save_point=inner_sp)
			# Skip stale non-locking read on retry so FOR UPDATE sees the winner's committed row.
			saw_duplicate = True
	frappe.throw("Gagal membuat nomor antrean. Silakan coba lagi.", frappe.ValidationError)


def _build_order_item_rows(lines: list[dict]) -> list[dict]:
	return [
		{
			"product": line["product"],
			"package": line["package"],
			"is_package": line["is_package"],
			"item_name_snapshot": line["item_name_snapshot"],
			"qty": float(line["qty"]),
			"unit_price": float(line["unit_price"]),
			"line_discount": 0.0,
			"line_total": float(line["line_total"]),
			"item_note": line["item_note"],
			"package_selections_json": line["package_selections_json"],
			"recipe_deductions_json": line.get("recipe_deductions_json") or "",
		}
		for line in lines
	]


def _persist_order_hpp_snapshots(order_doc, calc: dict) -> None:
	frappe.db.set_value(
		"POS 2 Order",
		order_doc.name,
		{"total_hpp": float(calc["total_hpp"]), "gross_profit": float(calc["gross_profit"])},
		update_modified=False,
	)
	for child_row, line in zip(order_doc.items, calc["lines"], strict=True):
		frappe.db.set_value(
			"POS 2 Order Item",
			child_row.name,
			{
				"unit_hpp_snapshot": float(line["unit_hpp_snapshot"]),
				"total_hpp": float(line["total_hpp"]),
			},
			update_modified=False,
		)


def _lock_and_load_draft_order(clean_outlet: str, order_name: str):
	rows = frappe.db.sql(
		"SELECT name, outlet, status FROM `tabPOS 2 Order` WHERE name = %s FOR UPDATE",
		(order_name,),
		as_dict=True,
	)
	if not rows:
		frappe.throw(frappe._("Draf pesanan '{0}' tidak ditemukan.").format(order_name), frappe.DoesNotExistError)
	if rows[0].outlet != clean_outlet:
		frappe.throw(
			frappe._("Draf pesanan '{0}' bukan milik outlet {1}.").format(order_name, clean_outlet),
			frappe.PermissionError,
		)
	if rows[0].status != "Draft":
		frappe.throw(
			frappe._("Pesanan '{0}' bukan lagi berstatus Draf.").format(order_name),
			frappe.ValidationError,
		)
	return frappe.get_doc("POS 2 Order", order_name)


def _merge_draft_payment_payload(draft_doc, data: dict) -> dict:
	merged = dict(data)
	if not merged.get("items"):
		fallback_items = []
		for row in draft_doc.items or []:
			if cint(row.is_package):
				raw_sel = row.package_selections_json or ""
				try:
					parsed_sel = json.loads(raw_sel) if raw_sel else []
				except ValueError:
					parsed_sel = []
				fallback_items.append(
					{
						"package": row.package,
						"qty": float(_to_decimal(row.qty)),
						"selected_options": parsed_sel if isinstance(parsed_sel, list) else [],
						"item_note": row.item_note or "",
					}
				)
			else:
				fallback_items.append(
					{
						"product": row.product,
						"qty": float(_to_decimal(row.qty)),
						"item_note": row.item_note or "",
					}
				)
		merged["items"] = fallback_items
	if "customer" not in merged and draft_doc.customer:
		merged["customer"] = draft_doc.customer
	if "buyer_name" not in merged and draft_doc.buyer_name:
		merged["buyer_name"] = draft_doc.buyer_name
	if "order_note" not in merged and draft_doc.order_note:
		merged["order_note"] = draft_doc.order_note
	if "table_label" not in merged and draft_doc.get("table_label"):
		merged["table_label"] = draft_doc.get("table_label")
	return merged


def _insert_order_doc(
	*,
	outlet_doc,
	req_id: str,
	order_no: str,
	queue_number: int,
	shift_name: str | None,
	calc: dict,
	order_dt=None,
):
	order_doc = frappe.get_doc(
		{
			"doctype": "POS 2 Order",
			"order_no": order_no,
			"outlet": outlet_doc.name,
			"shift": shift_name,
			"cashier": frappe.session.user,
			"order_datetime": order_dt or now_datetime(),
			"client_request_id": req_id,
			"is_training_order": cint(outlet_doc.is_training),
			"status": "Paid",
			"is_return": 0,
			"queue_number": queue_number,
			"buyer_name": calc["buyer_name"],
			"customer": calc["customer"],
			"order_note": calc["order_note"],
			"subtotal": float(calc["subtotal"]),
			"discount_source": calc["discount_source"],
			"promo": calc["promo"],
			"coupon": calc["coupon"],
			"discount_label": calc["discount_label"],
			"discount_amount": float(calc["discount_amount"]),
			"service_charge_amount": float(calc["service_charge_amount"]),
			"tax_amount": float(calc["tax_amount"]),
			"rounding_adjustment": float(calc["rounding_adjustment"]),
			"grand_total": float(calc["grand_total"]),
			"payment_method": calc["payment_method"],
			"payment_method_name": calc["payment_method_name"],
			"payment_category": calc["payment_category"],
			"tender_amount": float(calc["tender_amount"]),
			"change_amount": float(calc["change_amount"]),
			"items": [
				{
					"product": line["product"],
					"package": line["package"],
					"is_package": line["is_package"],
					"item_name_snapshot": line["item_name_snapshot"],
					"qty": float(line["qty"]),
					"unit_price": float(line["unit_price"]),
					"line_discount": 0.0,
					"line_total": float(line["line_total"]),
					"item_note": line["item_note"],
					"package_selections_json": line["package_selections_json"],
					"recipe_deductions_json": line.get("recipe_deductions_json") or "",
				}
				for line in calc["lines"]
			],
		}
	)
	with pos2_api_context():
		order_doc.insert()

	# Cashier lacks permlevel-1 write access, so persist server-computed HPP snapshots explicitly.
	frappe.db.set_value(
		"POS 2 Order",
		order_doc.name,
		{"total_hpp": float(calc["total_hpp"]), "gross_profit": float(calc["gross_profit"])},
		update_modified=False,
	)
	for child_row, line in zip(order_doc.items, calc["lines"], strict=True):
		frappe.db.set_value(
			"POS 2 Order Item",
			child_row.name,
			{
				"unit_hpp_snapshot": float(line["unit_hpp_snapshot"]),
				"total_hpp": float(line["total_hpp"]),
			},
			update_modified=False,
		)
	return order_doc


def _serialize_checkout_preview(calc: dict, outlet_doc) -> dict:
	return {
		"items": [
			{
				"product": line["product"],
				"package": line["package"],
				"is_package": line["is_package"],
				"item_name_snapshot": line["item_name_snapshot"],
				"qty": float(line["qty"]),
				"unit_price": float(line["unit_price"]),
				"line_discount": 0.0,
				"line_total": float(line["line_total"]),
				"item_note": line["item_note"],
				"package_selections": line["package_selections"],
			}
			for line in calc["lines"]
		],
		"subtotal": float(calc["subtotal"]),
		"discount_source": calc["discount_source"],
		"promo": calc["promo"],
		"coupon": calc["coupon"],
		"discount_label": calc["discount_label"],
		"discount_amount": float(calc["discount_amount"]),
		"after_discount": float(calc["after_discount"]),
		"service_charge_label": outlet_doc.service_charge_label or "Service",
		"service_charge_pct": float(_to_decimal(outlet_doc.service_charge_pct)),
		"service_charge_amount": float(calc["service_charge_amount"]),
		"tax_label": outlet_doc.tax_label or "PB1",
		"tax_pct": float(_to_decimal(outlet_doc.tax_pct)),
		"tax_amount": float(calc["tax_amount"]),
		"pre_round_total": float(calc["pre_round_total"]),
		"rounding_step": calc["rounding_step"],
		"rounding_adjustment": float(calc["rounding_adjustment"]),
		"grand_total": float(calc["grand_total"]),
		"payment_method": calc["payment_method"],
		"payment_method_name": calc["payment_method_name"],
		"payment_category": calc["payment_category"],
		"tender_amount": float(calc["tender_amount"]),
		"change_amount": float(calc["change_amount"]),
		"customer": calc["customer"],
		"customer_name": calc["customer_name"],
		"buyer_name": calc["buyer_name"],
		"order_note": calc["order_note"],
		"stock_warnings": calc["stock_warnings"],
	}


def _serialize_existing_order(order_name: str, *, locked: bool = False) -> dict:
	cashier_name: str | None = None
	if locked:
		header_cols = ", ".join(f"`{field}`" for field in ORDER_HEADER_FIELDS)
		item_cols = ", ".join(f"`{field}`" for field in ORDER_ITEM_CASHIER_FIELDS)
		header_rows = frappe.db.sql(
			f"SELECT {header_cols} FROM `tabPOS 2 Order` WHERE name = %s FOR UPDATE",
			(order_name,),
			as_dict=True,
		)
		header = header_rows[0] if header_rows else None
		if not header:
			frappe.throw(f"Order '{order_name}' tidak ditemukan.", frappe.DoesNotExistError)
		items = frappe.db.sql(
			f"SELECT {item_cols} FROM `tabPOS 2 Order Item` "
			"WHERE parent = %s AND parenttype = 'POS 2 Order' AND parentfield = 'items' "
			"ORDER BY idx ASC FOR UPDATE",
			(order_name,),
			as_dict=True,
		)
		if header.customer:
			cust_rows = frappe.db.sql(
				"SELECT customer_name FROM `tabPOS 2 Customer` WHERE name = %s FOR UPDATE",
				(header.customer,),
				as_dict=True,
			)
			customer_name = (cust_rows[0].customer_name or "") if cust_rows else ""
		else:
			customer_name = ""
		if header.cashier:
			user_rows = frappe.db.sql(
				"SELECT full_name FROM `tabUser` WHERE name = %s FOR UPDATE",
				(header.cashier,),
				as_dict=True,
			)
			cashier_name = (user_rows[0].full_name or header.cashier) if user_rows else header.cashier
		else:
			cashier_name = ""
	else:
		header = frappe.db.get_value("POS 2 Order", order_name, list(ORDER_HEADER_FIELDS), as_dict=True)
		if not header:
			frappe.throw(f"Order '{order_name}' tidak ditemukan.", frappe.DoesNotExistError)
		items = frappe.get_all(
			"POS 2 Order Item",
			filters={"parent": order_name, "parenttype": "POS 2 Order", "parentfield": "items"},
			fields=list(ORDER_ITEM_CASHIER_FIELDS),
			order_by="idx asc",
			limit=0,
		)
		customer_name = (
			frappe.db.get_value("POS 2 Customer", header.customer, "customer_name") or ""
			if header.customer
			else ""
		)
	return _format_order_payload(header, items, customer_name=customer_name, cashier_name=cashier_name)


def _serialize_order_doc(order_doc, *, customer_name: str) -> dict:
	header = {field: order_doc.get(field) for field in ORDER_HEADER_FIELDS}
	items = [{field: row.get(field) for field in ORDER_ITEM_CASHIER_FIELDS} for row in (order_doc.items or [])]
	return _format_order_payload(header, items, customer_name=customer_name)


def _format_order_payload(
	header: dict,
	items: list[dict],
	*,
	customer_name: str,
	cashier_name: str | None = None,
) -> dict:
	data = {field: header.get(field) for field in ORDER_HEADER_FIELDS}
	for field in ORDER_MONEY_FIELDS:
		data[field] = float(_to_decimal(data[field]))
	data["is_training_order"] = cint(data["is_training_order"])
	data["is_return"] = cint(data["is_return"])
	data["draft_printed"] = cint(data.get("draft_printed"))
	data["table_label"] = data.get("table_label") or ""
	data["transferred_from_shift"] = data.get("transferred_from_shift") or None
	data["queue_number"] = cint(data["queue_number"])
	data["buyer_name"] = data["buyer_name"] or ""
	data["order_note"] = data["order_note"] or ""
	data["customer_name"] = customer_name
	cashier_id = data.get("cashier")
	if cashier_name is not None:
		data["cashier_name"] = cashier_name
	else:
		data["cashier_name"] = (
			frappe.db.get_value("User", cashier_id, "full_name") or cashier_id if cashier_id else ""
		)
	data["items"] = [_format_order_item(row) for row in items]
	return data


def _format_order_item(row: dict) -> dict:
	raw_json = row.get("package_selections_json") or ""
	try:
		selections = json.loads(raw_json) if raw_json else []
	except ValueError:
		selections = []
	return {
		"name": row.get("name"),
		"product": row.get("product"),
		"package": row.get("package"),
		"is_package": cint(row.get("is_package")),
		"item_name_snapshot": row.get("item_name_snapshot") or "",
		"qty": float(_to_decimal(row.get("qty"))),
		"unit_price": float(_to_decimal(row.get("unit_price"))),
		"line_discount": float(_to_decimal(row.get("line_discount"))),
		"line_total": float(_to_decimal(row.get("line_total"))),
		"item_note": row.get("item_note") or "",
		"package_selections_json": raw_json,
		"package_selections": selections if isinstance(selections, list) else [],
	}


def _build_stock_warnings(tracked_deductions: dict[str, Decimal], products_map: dict[str, dict]) -> list[dict]:
	warnings: list[dict] = []
	for product_name, required_qty in sorted(tracked_deductions.items()):
		prod = products_map[product_name]
		available = _to_decimal(prod.current_stock)
		if available < required_qty:
			warnings.append(
				{
					"product": product_name,
					"product_name": prod.product_name,
					"required_qty": float(required_qty),
					"available_qty": float(available),
				}
			)
	return warnings


def _require_active_outlet_product(products_map: dict[str, dict], product_id: str, outlet: str) -> dict:
	prod = products_map.get(product_id)
	if not prod:
		frappe.throw(f"Produk '{product_id}' tidak ditemukan.", frappe.DoesNotExistError)
	if prod.outlet != outlet:
		frappe.throw(f"Produk '{product_id}' bukan milik outlet {outlet}.", frappe.PermissionError)
	if not cint(prod.is_active):
		frappe.throw(f"Produk '{prod.product_name}' tidak aktif.", frappe.ValidationError)
	return prod


def _load_outlet(outlet: str, *, require_active: bool):
	row = frappe.db.get_value(
		"POS 2 Outlet",
		outlet,
		[*OUTLET_OPERATIONAL_FIELDS, "active_price_list"],
		as_dict=True,
	)
	if not row:
		frappe.throw(f"Outlet '{outlet}' tidak ditemukan.", frappe.DoesNotExistError)
	if require_active and not cint(row.is_active):
		frappe.throw(f"Outlet '{outlet}' tidak aktif.", frappe.ValidationError)
	return row


def _find_order_by_request_id(outlet: str, req_id: str) -> str | None:
	return frappe.db.get_value(
		"POS 2 Order",
		{"outlet": outlet, "client_request_id": req_id},
		"name",
	)


def _find_order_by_request_id_locked(outlet: str, req_id: str) -> str | None:
	rows = frappe.db.sql(
		"SELECT name FROM `tabPOS 2 Order` "
		"WHERE outlet = %s AND client_request_id = %s FOR UPDATE",
		(outlet, req_id),
		as_dict=True,
	)
	return rows[0].name if rows else None


def _validate_client_request_id(value) -> str:
	req_id = require_str(value, "ID permintaan transaksi")
	if len(req_id) > MAX_CLIENT_REQUEST_ID_LEN:
		frappe.throw(
			f"ID permintaan transaksi maksimal {MAX_CLIENT_REQUEST_ID_LEN} karakter.",
			frappe.ValidationError,
		)
	return req_id


def _is_date_valid(valid_from, valid_upto, today_date) -> bool:
	if valid_from and getdate(valid_from) > today_date:
		return False
	if valid_upto and getdate(valid_upto) < today_date:
		return False
	return True


def _parse_optional_non_negative_decimal(value, label: str) -> Decimal:
	if value is None or (isinstance(value, str) and not value.strip()):
		return _ZERO
	parsed = parse_float(value, label)
	if parsed < 0:
		frappe.throw(f"{label} tidak boleh bernilai negatif.", frappe.ValidationError)
	return _to_decimal(parsed, label)


def _format_pct(value: Decimal) -> str:
	return format(value.normalize(), "f")
