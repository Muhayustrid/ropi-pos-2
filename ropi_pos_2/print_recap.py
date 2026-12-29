from __future__ import annotations

import json
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

import frappe
from frappe.utils import cint, flt

_ZERO = Decimal("0")


def format_rupiah(value) -> str:
	"""Format an amount identically to pos_next thermal receipts: Rp12.000, -Rp500, Rp0."""
	try:
		amount = Decimal(str(flt(value)))
	except Exception:
		amount = _ZERO
	whole = int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
	formatted = f"{abs(whole):,}".replace(",", ".")
	return f"{'-' if whole < 0 else ''}Rp{formatted}"


def build_shift_eod_recap(
	outlet: str,
	shift_name: str,
	*,
	opening_cash: float = 0.0,
	closing_cash: float = 0.0,
	expected_cash: float | None = None,
	cash_difference: float | None = None,
	cash_expenses: list[dict] | None = None,
	total_cash_expenses: float = 0.0,
	payment_rows: list[dict] | None = None,
	blind_closing: bool = False,
) -> dict:
	"""Build a pos_next-compatible SALES RECAP structure for one POS 2 Shift."""
	order_rows = frappe.get_all(
		"POS 2 Order",
		filters={"outlet": outlet, "shift": shift_name, "status": ["!=", "Draft"]},
		fields=[
			"name",
			"status",
			"is_return",
			"subtotal",
			"discount_source",
			"discount_amount",
			"service_charge_amount",
			"tax_amount",
			"rounding_adjustment",
			"grand_total",
			"payment_method",
			"payment_method_name",
			"payment_category",
		],
		limit=0,
	)
	return build_eod_recap_from_orders(
		outlet,
		order_rows,
		opening_cash=opening_cash,
		closing_cash=closing_cash,
		expected_cash=expected_cash,
		cash_difference=cash_difference,
		cash_expenses=cash_expenses or [],
		total_cash_expenses=total_cash_expenses,
		payment_rows=payment_rows,
		blind_closing=blind_closing,
	)


def build_daily_eod_recap(
	outlet: str,
	dt_start: str,
	dt_end: str,
	*,
	opening_cash: float = 0.0,
	closing_cash: float = 0.0,
	cash_difference: float = 0.0,
	expenses: list[dict] | None = None,
	total_expenses: float = 0.0,
	payment_rows: list[dict] | None = None,
) -> dict:
	"""Build a pos_next-compatible SALES RECAP structure for a single outlet business day."""
	order_rows = frappe.get_all(
		"POS 2 Order",
		filters={
			"outlet": outlet,
			"status": ["!=", "Draft"],
			"order_datetime": ["between", [dt_start, dt_end]],
		},
		fields=[
			"name",
			"status",
			"is_return",
			"subtotal",
			"discount_source",
			"discount_amount",
			"service_charge_amount",
			"tax_amount",
			"rounding_adjustment",
			"grand_total",
			"payment_method",
			"payment_method_name",
			"payment_category",
		],
		limit=0,
	)
	return build_eod_recap_from_orders(
		outlet,
		order_rows,
		opening_cash=opening_cash,
		closing_cash=closing_cash,
		expected_cash=None,
		cash_difference=cash_difference,
		cash_expenses=expenses or [],
		total_cash_expenses=total_expenses,
		payment_rows=payment_rows,
		blind_closing=False,
	)


def build_eod_recap_from_orders(
	outlet: str,
	order_rows: list[dict],
	*,
	opening_cash: float = 0.0,
	closing_cash: float = 0.0,
	expected_cash: float | None = None,
	cash_difference: float | None = None,
	cash_expenses: list[dict] | None = None,
	total_cash_expenses: float = 0.0,
	payment_rows: list[dict] | None = None,
	blind_closing: bool = False,
) -> dict:
	"""Aggregate sales, cash, charges, discounts, refunds, categories, and items."""
	paid_order_names: list[str] = []
	return_order_names: list[str] = []
	total_orders = 0
	refund_count = 0
	void_count = 0
	paid_grand = 0.0
	refund_total = 0.0
	void_total = 0.0
	service_charge = 0.0
	tax_total = 0.0
	rounding_total = 0.0
	invoice_discount = 0.0
	cash_payment = 0.0
	derived_payments: dict[tuple[str, str], dict] = {}

	for row in order_rows:
		status = row.get("status")
		is_return = bool(cint(row.get("is_return")))
		grand = flt(row.get("grand_total"))
		pm_name = row.get("payment_method_name") or row.get("payment_category") or "-"
		pm_cat = row.get("payment_category") or ""

		if status == "Paid" and not is_return:
			paid_order_names.append(row["name"])
			total_orders += 1
			paid_grand += grand
			service_charge += flt(row.get("service_charge_amount"))
			tax_total += flt(row.get("tax_amount"))
			rounding_total += flt(row.get("rounding_adjustment"))
			invoice_discount += flt(row.get("discount_amount"))
			if pm_cat == "Tunai":
				cash_payment += grand
			bucket = derived_payments.setdefault(
				(pm_name, pm_cat),
				{"mode_of_payment": pm_name, "payment_category": pm_cat, "order_count": 0, "amount": 0.0},
			)
			bucket["order_count"] += 1
			bucket["amount"] += grand
		elif status == "Returned":
			return_order_names.append(row["name"])
			refund_count += 1
			abs_grand = abs(grand)
			refund_total += abs_grand
			service_charge += flt(row.get("service_charge_amount"))
			tax_total += flt(row.get("tax_amount"))
			rounding_total += flt(row.get("rounding_adjustment"))
			invoice_discount += flt(row.get("discount_amount"))
			if pm_cat == "Tunai":
				cash_payment -= abs_grand
			bucket = derived_payments.setdefault(
				(pm_name, pm_cat),
				{"mode_of_payment": pm_name, "payment_category": pm_cat, "order_count": 0, "amount": 0.0},
			)
			bucket["amount"] -= abs_grand
		elif status == "Voided":
			void_count += 1
			void_total += abs(grand)

	total_sales = round(paid_grand - refund_total, 2)
	average_per_order = round(total_sales / total_orders, 2) if total_orders > 0 else 0.0

	merged_payments = _merge_outlet_payment_methods(
		outlet,
		payment_rows if payment_rows is not None else list(derived_payments.values()),
	)
	total_cash = round(sum(p["amount"] for p in merged_payments if p["is_cash"]), 2)
	total_non_cash = round(sum(p["amount"] for p in merged_payments if not p["is_cash"]), 2)
	methods_grand_total = round(total_cash + total_non_cash, 2)

	if payment_rows is not None and not order_rows:
		cash_payment = total_cash

	item_detail = _aggregate_order_items(outlet, paid_order_names + return_order_names)
	expense_rows = _format_expense_rows(cash_expenses or [])

	return {
		"total_sales": total_sales,
		"total_order": total_orders,
		"average_per_order": average_per_order,
		"cash": {
			"opening_balance": round(flt(opening_cash), 2),
			"cash_payment": round(cash_payment, 2),
			"total_expense": round(flt(total_cash_expenses), 2),
			"cash_in_hand": round(flt(closing_cash), 2),
			"expected_cash": None if blind_closing else (round(flt(expected_cash), 2) if expected_cash is not None else None),
			"cash_difference": None if blind_closing else (round(flt(cash_difference), 2) if cash_difference is not None else None),
		},
		"expenses": expense_rows,
		"payment_methods": merged_payments,
		"total_cash": total_cash,
		"total_non_cash": total_non_cash,
		"methods_grand_total": methods_grand_total,
		"service_charge": round(service_charge, 2),
		"tax_total": round(tax_total, 2),
		"rounding_total": round(rounding_total, 2),
		"product_discount": round(item_detail["product_discount"], 2),
		"package_discount": round(item_detail["package_discount"], 2),
		"invoice_discount": round(invoice_discount, 2),
		"payment_discount": 0.0,
		"returns": {"count": refund_count, "total": round(refund_total, 2)},
		"refund_count": refund_count,
		"refund_total": round(refund_total, 2),
		"void_count": void_count,
		"void_total": round(void_total, 2),
		"categories": item_detail["categories"],
		"items_net": item_detail["items_net"],
	}


def get_shift_eod_recap(doc_or_name) -> dict:
	"""Jinja print-format helper for POS 2 EOD Report (permission-checked)."""
	shift_doc = _resolve_shift_doc(doc_or_name)
	if shift_doc is None:
		return _empty_recap()
	if not _can_read_shift(shift_doc):
		return _empty_recap()

	expense_rows = frappe.get_all(
		"POS 2 Expense",
		filters={"outlet": shift_doc.outlet, "shift": shift_doc.name},
		fields=["name", "expense_no", "category", "description", "amount"],
		order_by="creation asc",
		limit=200,
	)
	cat_ids = sorted({r.category for r in expense_rows if r.get("category")})
	cat_map = {}
	if cat_ids:
		for c in frappe.get_all(
			"POS 2 Expense Category",
			filters={"outlet": shift_doc.outlet, "name": ["in", cat_ids]},
			fields=["name", "category_name"],
			limit=len(cat_ids),
		):
			cat_map[c.name] = c.category_name or c.name
	cash_expenses = [
		{
			"expense_no": r.expense_no or r.name,
			"category_name": cat_map.get(r.category, r.category or ""),
			"description": r.description or "",
			"amount": flt(r.amount),
		}
		for r in expense_rows
	]
	total_exp = sum(flt(r.amount) for r in expense_rows)

	saved_payments = None
	if shift_doc.status == "Closed" and getattr(shift_doc, "payments", None):
		saved_payments = [
			{
				"payment_method_name": row.payment_method_name or row.payment_category or "-",
				"payment_category": row.payment_category or "",
				"order_count": cint(row.order_count),
				"total_amount": flt(row.total_amount),
			}
			for row in shift_doc.payments
		]

	return build_shift_eod_recap(
		shift_doc.outlet,
		shift_doc.name,
		opening_cash=flt(shift_doc.opening_cash),
		closing_cash=flt(shift_doc.closing_cash),
		expected_cash=flt(shift_doc.expected_cash),
		cash_difference=flt(shift_doc.cash_difference),
		cash_expenses=cash_expenses,
		total_cash_expenses=flt(shift_doc.get("total_cash_expenses")) or total_exp,
		payment_rows=saved_payments,
		blind_closing=False,
	)


def get_order_receipt_context(doc_or_name) -> dict:
	"""Jinja print-format helper for POS 2 Receipt on POS 2 Order (permission-checked)."""
	order_doc = _resolve_order_doc(doc_or_name)
	if order_doc is None or not _can_read_order(order_doc):
		return {
			"outlet_name": "",
			"outlet_address": "",
			"outlet_phone": "",
			"outlet_logo": "/assets/ropi_pos_2/images/ropi-receipt-logo.png",
			"receipt_header": "",
			"receipt_footer": "Thank you",
			"cashier_name": "",
			"customer_name": "",
			"return_against_order_no": "",
			"items": [],
			"total_qty": 0,
			"is_training": False,
		}

	outlet = (
		frappe.db.get_value(
			"POS 2 Outlet",
			order_doc.outlet,
			[
				"outlet_name",
				"address",
				"phone",
				"logo",
				"receipt_header",
				"receipt_footer",
				"is_training",
			],
			as_dict=True,
		)
		or {}
	)
	cashier_name = (
		frappe.db.get_value("User", order_doc.cashier, "full_name") or order_doc.cashier or ""
		if order_doc.cashier
		else ""
	)
	customer_name = (
		frappe.db.get_value("POS 2 Customer", order_doc.customer, "customer_name") or order_doc.customer
		if order_doc.customer
		else ""
	)
	return_against_no = ""
	if order_doc.return_against:
		return_against_no = (
			frappe.db.get_value("POS 2 Order", order_doc.return_against, "order_no")
			or order_doc.return_against
		)

	parsed_items = []
	total_qty = 0.0
	for item in order_doc.get("items") or []:
		qty = flt(item.qty)
		total_qty += qty
		parsed_items.append(
			{
				"item_name": item.item_name_snapshot or item.product or item.package or "-",
				"qty": qty,
				"unit_price": flt(item.unit_price),
				"line_discount": flt(item.line_discount),
				"line_total": flt(item.line_total),
				"item_note": item.item_note or "",
				"selections": _group_package_selections(item.package_selections_json),
			}
		)

	return {
		"outlet_name": outlet.get("outlet_name") or order_doc.outlet or "ROPI POS 2",
		"outlet_address": outlet.get("address") or "",
		"outlet_phone": outlet.get("phone") or "",
		"outlet_logo": outlet.get("logo") or "/assets/ropi_pos_2/images/ropi-receipt-logo.png",
		"receipt_header": outlet.get("receipt_header") or "",
		"receipt_footer": outlet.get("receipt_footer") or "Thank you",
		"cashier_name": cashier_name,
		"customer_name": customer_name,
		"return_against_order_no": return_against_no,
		"items": parsed_items,
		"total_qty": total_qty,
		"is_training": bool(cint(order_doc.is_training_order) or cint(outlet.get("is_training"))),
	}


def _merge_outlet_payment_methods(outlet: str, raw_rows: list[dict]) -> list[dict]:
	configured = frappe.get_all(
		"POS 2 Payment Method",
		filters={"outlet": outlet, "is_active": 1},
		fields=["method_name", "payment_category"],
		order_by="sort_order asc, method_name asc",
		limit=100,
	)
	by_key: dict[str, dict] = {}
	for row in raw_rows or []:
		name = row.get("mode_of_payment") or row.get("payment_method_name") or row.get("payment_category") or "-"
		cat = row.get("payment_category") or ""
		amt = flt(row.get("amount") if row.get("amount") is not None else row.get("total_amount", row.get("net_amount")))
		count = cint(row.get("order_count"))
		entry = by_key.get(name)
		if entry:
			entry["amount"] = round(entry["amount"] + amt, 2)
			entry["order_count"] += count
		else:
			by_key[name] = {
				"mode_of_payment": name,
				"payment_method_name": name,
				"payment_category": cat,
				"order_count": count,
				"amount": round(amt, 2),
				"is_cash": cat == "Tunai" or name.strip().lower() in ("tunai", "cash"),
			}

	merged: list[dict] = []
	seen: set[str] = set()
	for cfg in configured:
		name = cfg.method_name
		seen.add(name)
		if name in by_key:
			merged.append(by_key[name])
		else:
			merged.append(
				{
					"mode_of_payment": name,
					"payment_method_name": name,
					"payment_category": cfg.payment_category or "",
					"order_count": 0,
					"amount": 0.0,
					"is_cash": (cfg.payment_category or "") == "Tunai",
				}
			)
	for name, entry in by_key.items():
		if name not in seen:
			merged.append(entry)
	return merged


def _aggregate_order_items(outlet: str, order_names: list[str]) -> dict:
	if not order_names:
		return {"categories": [], "items_net": [], "product_discount": 0.0, "package_discount": 0.0}

	items = frappe.get_all(
		"POS 2 Order Item",
		filters={"parent": ["in", order_names], "parenttype": "POS 2 Order"},
		fields=[
			"product",
			"package",
			"is_package",
			"item_name_snapshot",
			"qty",
			"line_discount",
			"line_total",
			"package_selections_json",
		],
		limit=0,
	)
	if not items:
		return {"categories": [], "items_net": [], "product_discount": 0.0, "package_discount": 0.0}

	product_ids = sorted({row.product for row in items if row.get("product")})
	package_ids = sorted({row.package for row in items if row.get("package")})

	product_cat_id: dict[str, str] = {}
	if product_ids:
		for p in frappe.get_all(
			"POS 2 Product",
			filters={"outlet": outlet, "name": ["in", product_ids]},
			fields=["name", "category"],
			limit=len(product_ids),
		):
			if p.category:
				product_cat_id[p.name] = p.category

	package_cat_id: dict[str, str] = {}
	if package_ids:
		for pkg in frappe.get_all(
			"POS 2 Package",
			filters={"outlet": outlet, "name": ["in", package_ids]},
			fields=["name", "category"],
			limit=len(package_ids),
		):
			if pkg.category:
				package_cat_id[pkg.name] = pkg.category

	cat_ids = sorted(set(product_cat_id.values()) | set(package_cat_id.values()))
	cat_names: dict[str, str] = {}
	if cat_ids:
		for cat in frappe.get_all(
			"POS 2 Category",
			filters={"outlet": outlet, "name": ["in", cat_ids]},
			fields=["name", "category_name"],
			limit=len(cat_ids),
		):
			cat_names[cat.name] = cat.category_name or cat.name

	by_cat: dict[str, dict[tuple[str, bool], dict]] = defaultdict(dict)
	by_item: dict[str, dict] = {}
	product_discount = 0.0
	package_discount = 0.0

	for row in items:
		is_pkg = bool(cint(row.get("is_package")) or row.get("package"))
		item_name = row.get("item_name_snapshot") or row.get("product") or row.get("package") or "-"
		qty = flt(row.get("qty"))
		amount = flt(row.get("line_total"))
		line_disc = flt(row.get("line_discount"))

		if is_pkg:
			package_discount += line_disc
			cat_id = package_cat_id.get(row.get("package") or "")
			category = cat_names.get(cat_id, "Paket") if cat_id else "Paket"
		else:
			product_discount += line_disc
			cat_id = product_cat_id.get(row.get("product") or "")
			category = cat_names.get(cat_id, "Tanpa Kategori") if cat_id else "Tanpa Kategori"

		cat_entry = by_cat[category].setdefault(
			(item_name, is_pkg),
			{
				"item_name": item_name,
				"qty_net": 0.0,
				"amount_net": 0.0,
				"is_package": is_pkg,
				"_components": defaultdict(float),
			},
		)
		cat_entry["qty_net"] = round(cat_entry["qty_net"] + qty, 3)
		cat_entry["amount_net"] = round(cat_entry["amount_net"] + amount, 2)

		if is_pkg:
			sign = -1.0 if qty < 0 else 1.0
			for sel in _group_package_selections(row.get("package_selections_json")):
				cat_entry["_components"][sel["label"]] += sign * sel["count"]

		flat_entry = by_item.setdefault(
			item_name,
			{"item_name": item_name, "qty_net": 0.0, "amount_net": 0.0},
		)
		flat_entry["qty_net"] = round(flat_entry["qty_net"] + qty, 3)
		flat_entry["amount_net"] = round(flat_entry["amount_net"] + amount, 2)

	categories = []
	for cat_label, item_map in by_cat.items():
		cat_items = []
		cat_total = 0.0
		for entry in item_map.values():
			if abs(entry["qty_net"]) < 1e-6 and abs(entry["amount_net"]) < 0.01:
				continue
			components = [
				{"item_name": comp_name, "qty_net": round(comp_qty, 3)}
				for comp_name, comp_qty in entry["_components"].items()
				if abs(comp_qty) >= 1e-6
			]
			cat_items.append(
				{
					"item_name": entry["item_name"],
					"qty_net": entry["qty_net"],
					"amount_net": entry["amount_net"],
					"is_package": entry["is_package"],
					"components": components,
				}
			)
			cat_total += entry["amount_net"]
		if cat_items:
			cat_items.sort(key=lambda r: (-r["amount_net"], r["item_name"]))
			categories.append({"category": cat_label, "items": cat_items, "_total": cat_total})

	categories.sort(key=lambda c: (-c["_total"], c["category"]))
	for c in categories:
		c.pop("_total", None)

	items_net = [
		row
		for row in by_item.values()
		if abs(row["qty_net"]) >= 1e-6 or abs(row["amount_net"]) >= 0.01
	]
	items_net.sort(key=lambda r: (-r["amount_net"], r["item_name"]))

	return {
		"categories": categories,
		"items_net": items_net,
		"product_discount": product_discount,
		"package_discount": package_discount,
	}


def _format_expense_rows(expenses: list[dict]) -> list[dict]:
	out = []
	for row in expenses:
		desc = (row.get("description") or "").strip()
		cat = (row.get("category_name") or "").strip()
		voucher = (row.get("expense_no") or row.get("name") or "").strip()
		label = desc or cat or voucher or "-"
		if desc and cat and cat.lower() not in desc.lower():
			label = f"{cat}: {desc}"
		out.append({"label": label, "voucher_no": voucher, "amount": round(flt(row.get("amount")), 2)})
	return out


def _group_package_selections(raw_json) -> list[dict]:
	if not raw_json:
		return []
	try:
		parsed = json.loads(raw_json) if isinstance(raw_json, str) else raw_json
	except Exception:
		return []
	if not isinstance(parsed, list):
		return []
	grouped: list[dict] = []
	by_key: dict[tuple[str, float], dict] = {}
	for sel in parsed:
		if not isinstance(sel, dict):
			continue
		label = str(sel.get("product_name") or sel.get("product") or "").strip()
		if not label:
			continue
		extra = round(flt(sel.get("extra_price")), 2)
		key = (label, extra)
		if key in by_key:
			by_key[key]["count"] += 1
			by_key[key]["extra_total"] = round(by_key[key]["extra_total"] + extra, 2)
		else:
			entry = {"label": label, "count": 1, "extra_total": extra}
			by_key[key] = entry
			grouped.append(entry)
	return grouped


def _resolve_shift_doc(doc_or_name):
	if isinstance(doc_or_name, str):
		return frappe.get_doc("POS 2 Shift", doc_or_name) if frappe.db.exists("POS 2 Shift", doc_or_name) else None
	return doc_or_name


def _resolve_order_doc(doc_or_name):
	if isinstance(doc_or_name, str):
		return frappe.get_doc("POS 2 Order", doc_or_name) if frappe.db.exists("POS 2 Order", doc_or_name) else None
	return doc_or_name


def _can_read_shift(shift_doc) -> bool:
	if isinstance(shift_doc, dict):
		return True
	if frappe.has_permission("POS 2 Shift", "read", doc=shift_doc):
		return True
	return shift_doc.get("cashier") == frappe.session.user or shift_doc.get("owner") == frappe.session.user


def _can_read_order(order_doc) -> bool:
	if isinstance(order_doc, dict):
		return True
	if frappe.has_permission("POS 2 Order", "read", doc=order_doc):
		return True
	return order_doc.get("cashier") == frappe.session.user or order_doc.get("owner") == frappe.session.user


def _empty_recap() -> dict:
	return {
		"total_sales": 0.0,
		"total_order": 0,
		"average_per_order": 0.0,
		"cash": {
			"opening_balance": 0.0,
			"cash_payment": 0.0,
			"total_expense": 0.0,
			"cash_in_hand": 0.0,
			"expected_cash": None,
			"cash_difference": None,
		},
		"expenses": [],
		"payment_methods": [],
		"total_cash": 0.0,
		"total_non_cash": 0.0,
		"methods_grand_total": 0.0,
		"service_charge": 0.0,
		"tax_total": 0.0,
		"rounding_total": 0.0,
		"product_discount": 0.0,
		"package_discount": 0.0,
		"invoice_discount": 0.0,
		"payment_discount": 0.0,
		"returns": {"count": 0, "total": 0.0},
		"refund_count": 0,
		"refund_total": 0.0,
		"void_count": 0,
		"void_total": 0.0,
		"categories": [],
		"items_net": [],
	}


# Namespaced Jinja exports so ropi_pos_2 never collides with pos_next on shared sites.
pos2_format_rupiah = format_rupiah
pos2_get_shift_eod_recap = get_shift_eod_recap
pos2_get_order_receipt_context = get_order_receipt_context
