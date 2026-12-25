import re
from collections import defaultdict
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import frappe
from frappe.query_builder import Order
from frappe.utils import add_days, cint, getdate, now_datetime

from ropi_pos_2.api.common import (
	optional_str,
	parse_float,
	parse_optional_int,
	pos2_api_context,
	require_str,
)
from ropi_pos_2.api.refund_codes import rotate_shift_refund_code
from ropi_pos_2.ropi_pos_2.doctype.pos_2_shift.pos_2_shift import VALID_SHIFT_STATUSES
from ropi_pos_2.security import ROLE_CASHIER, ROLE_MANAGER, require_outlet_access
from ropi_pos_2.validation import normalize_code

SHIFT_HEADER_FIELDS = (
	"name",
	"outlet",
	"cashier",
	"shift_label",
	"status",
	"opened_at",
	"closed_at",
	"closed_by",
	"opening_cash",
	"expected_cash",
	"closing_cash",
	"cash_difference",
	"total_orders",
	"total_gross_sales",
	"total_discounts",
	"total_voids",
	"total_returns",
	"total_net_sales",
	"closing_notes",
)
SHIFT_MONEY_FIELDS = (
	"opening_cash",
	"expected_cash",
	"closing_cash",
	"cash_difference",
	"total_gross_sales",
	"total_discounts",
	"total_voids",
	"total_returns",
	"total_net_sales",
)
OUTLET_INFO_FIELDS = (
	"name",
	"outlet_name",
	"address",
	"phone",
	"receipt_header",
	"receipt_footer",
	"receipt_paper_width",
	"is_training",
)
SHIFT_ORDER_FIELDS = (
	"name",
	"order_no",
	"order_datetime",
	"status",
	"is_return",
	"buyer_name",
	"grand_total",
	"payment_method_name",
	"payment_category",
)
_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_ZERO = Decimal("0")
_CENT = Decimal("0.01")
_MAX_ABS_DECIMAL = Decimal("1e18")


@frappe.whitelist(methods=["GET", "POST"])
def get_active_shift(outlet: str) -> dict | None:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)

	row = frappe.db.get_value(
		"POS 2 Shift",
		{"outlet": clean_outlet, "cashier": frappe.session.user, "status": "Open"},
		list(SHIFT_HEADER_FIELDS),
		as_dict=True,
	)
	if not row:
		return None
	user_names = _fetch_user_full_names([row.cashier, row.closed_by])
	return _serialize_shift_row(row, user_names)


@frappe.whitelist(methods=["POST"])
def open_shift(
	outlet: str,
	# Include bool so Frappe's Pydantic layer does not coerce True/False to 1.0/0.0 before parse_float.
	opening_cash: bool | float | int | str = 0,
	shift_label: str | None = None,
) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)
	if not frappe.db.exists("POS 2 Outlet", clean_outlet):
		frappe.throw(f"Outlet '{clean_outlet}' tidak ditemukan.", frappe.DoesNotExistError)

	cash_amount = _parse_non_negative_cash(opening_cash, "Modal awal")
	clean_label = optional_str(shift_label, "Label shift") or ""
	user = frappe.session.user

	# Serialize concurrent open_shift calls for the same cashier account.
	frappe.db.sql("SELECT name FROM `tabUser` WHERE name = %s FOR UPDATE", (user,))
	existing = frappe.db.get_value(
		"POS 2 Shift",
		{"outlet": clean_outlet, "cashier": user, "status": "Open"},
		"name",
	)
	if existing:
		frappe.throw(
			f"Kasir {user} masih memiliki shift terbuka ({existing}) di outlet {clean_outlet}.",
			frappe.ValidationError,
		)

	with pos2_api_context():
		doc = frappe.get_doc(
			{
				"doctype": "POS 2 Shift",
				"outlet": clean_outlet,
				"cashier": user,
				"shift_label": clean_label,
				"status": "Open",
				"opened_at": now_datetime(),
				"opening_cash": cash_amount,
			}
		)
		doc.insert()

	rotate_shift_refund_code(clean_outlet, doc.name, clean_label)
	user_names = _fetch_user_full_names([doc.cashier, doc.closed_by])
	return _serialize_shift_row(doc, user_names)


@frappe.whitelist(methods=["GET", "POST"])
def get_shift_summary(outlet: str, shift: str | None = None) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)

	shift_name = optional_str(shift, "Shift")
	if not shift_name:
		shift_name = frappe.db.get_value(
			"POS 2 Shift",
			{"outlet": clean_outlet, "cashier": frappe.session.user, "status": "Open"},
			"name",
		)
		if not shift_name:
			frappe.throw("Tidak ada shift aktif.", frappe.ValidationError)

	shift_doc = _get_scoped_shift(clean_outlet, shift_name, access)
	if shift_doc.status == "Closed":
		metrics = _metrics_from_closed_shift(shift_doc)
		cash_difference = _money(_to_decimal(shift_doc.cash_difference))
	else:
		metrics = _compute_shift_metrics(shift_doc)
		cash_difference = 0.0
	return _build_shift_summary(shift_doc, metrics, cash_difference=cash_difference)


@frappe.whitelist(methods=["POST"])
def close_shift(
	outlet: str,
	shift: str,
	closing_cash: bool | float | int | str,
	closing_notes: str | None = None,
) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	clean_shift = require_str(shift, "Shift")
	require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)

	actual_cash = _parse_non_negative_cash(closing_cash, "Kas akhir")
	notes = optional_str(closing_notes, "Catatan penutupan") or ""

	shift_doc = _lock_and_load_shift(clean_outlet, clean_shift)
	if shift_doc.cashier != frappe.session.user:
		frappe.throw(
			"Anda hanya dapat menutup shift milik Anda sendiri.",
			frappe.PermissionError,
		)
	if shift_doc.status != "Open":
		frappe.throw("Shift sudah ditutup.", frappe.ValidationError)

	return _finalize_shift_close(shift_doc, actual_cash, notes)


@frappe.whitelist(methods=["POST"])
def force_close_shift(
	outlet: str,
	shift: str,
	closing_cash: bool | float | int | str,
	closing_notes: str,
) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	clean_shift = require_str(shift, "Shift")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)

	actual_cash = _parse_non_negative_cash(closing_cash, "Kas akhir")
	notes = require_str(closing_notes, "Catatan penutupan")

	shift_doc = _lock_and_load_shift(clean_outlet, clean_shift)
	if shift_doc.status != "Open":
		frappe.throw("Shift sudah ditutup.", frappe.ValidationError)

	return _finalize_shift_close(shift_doc, actual_cash, notes)


@frappe.whitelist(methods=["GET", "POST"])
def list_shifts(
	outlet: str,
	status: str | None = None,
	cashier: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
	# Include bool so Frappe's Pydantic layer does not coerce True/False before parse_optional_int.
	limit: bool | int | str = 50,
) -> list:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)

	clean_status = optional_str(status, "Status shift")
	if clean_status and clean_status not in VALID_SHIFT_STATUSES:
		frappe.throw(f"Status shift tidak valid: {clean_status}.", frappe.ValidationError)

	clean_cashier = optional_str(cashier, "Kasir")
	parsed_from = _parse_optional_date(date_from, "Tanggal mulai")
	parsed_to = _parse_optional_date(date_to, "Tanggal berakhir")
	if parsed_from and parsed_to and parsed_to < parsed_from:
		frappe.throw(
			"Tanggal berakhir tidak boleh lebih awal dari tanggal mulai.",
			frappe.ValidationError,
		)

	clamped_limit = max(1, min(200, parse_optional_int(limit, "Batas data", default=50)))

	shift_table = frappe.qb.DocType("POS 2 Shift")
	query = (
		frappe.qb.from_(shift_table)
		.select(*(shift_table[field] for field in SHIFT_HEADER_FIELDS))
		.where(shift_table.outlet == clean_outlet)
	)
	if clean_status:
		query = query.where(shift_table.status == clean_status)
	if clean_cashier:
		query = query.where(shift_table.cashier == clean_cashier)
	if parsed_from:
		query = query.where(shift_table.opened_at >= f"{parsed_from.isoformat()} 00:00:00")
	if parsed_to:
		next_day = getdate(add_days(parsed_to, 1)).isoformat()
		query = query.where(shift_table.opened_at < f"{next_day} 00:00:00")

	rows = query.orderby(shift_table.opened_at, order=Order.desc).orderby(
		shift_table.creation, order=Order.desc
	).limit(clamped_limit).run(as_dict=True)

	users: list[str | None] = []
	for row in rows:
		users.extend((row.cashier, row.closed_by))
	user_names = _fetch_user_full_names(users)
	return [_serialize_shift_row(row, user_names) for row in rows]


@frappe.whitelist(methods=["GET", "POST"])
def get_shift_report(
	outlet: str,
	status: str | None = None,
	cashier: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
	search: str | None = None,
	# Include bool so Frappe's Pydantic layer does not coerce True/False before parse_optional_int.
	limit: bool | int | str = 200,
) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)

	clean_status = optional_str(status, "Status shift")
	if clean_status and clean_status not in VALID_SHIFT_STATUSES:
		frappe.throw(f"Status shift tidak valid: {clean_status}.", frappe.ValidationError)

	clean_cashier = optional_str(cashier, "Kasir")
	clean_search = optional_str(search, "Pencarian")
	parsed_from = _parse_optional_date(date_from, "Tanggal mulai")
	parsed_to = _parse_optional_date(date_to, "Tanggal berakhir")
	if parsed_from and parsed_to and parsed_to < parsed_from:
		frappe.throw(
			"Tanggal berakhir tidak boleh lebih awal dari tanggal mulai.",
			frappe.ValidationError,
		)

	clamped_limit = max(1, min(200, parse_optional_int(limit, "Batas data", default=200)))
	shift_table = frappe.qb.DocType("POS 2 Shift")
	query = (
		frappe.qb.from_(shift_table)
		.select(*(shift_table[field] for field in SHIFT_HEADER_FIELDS))
		.where(shift_table.outlet == clean_outlet)
	)
	if clean_status:
		query = query.where(shift_table.status == clean_status)
	if clean_cashier:
		query = query.where(shift_table.cashier == clean_cashier)
	if parsed_from:
		query = query.where(shift_table.opened_at >= f"{parsed_from.isoformat()} 00:00:00")
	if parsed_to:
		next_day = getdate(add_days(parsed_to, 1)).isoformat()
		query = query.where(shift_table.opened_at < f"{next_day} 00:00:00")

	rows = query.orderby(shift_table.opened_at, order=Order.desc).orderby(
		shift_table.creation, order=Order.desc
	).limit(clamped_limit).run(as_dict=True)

	users: list[str | None] = []
	for row in rows:
		users.extend((row.cashier, row.closed_by))
	user_names = _fetch_user_full_names(users)
	shifts = [_serialize_shift_row(row, user_names) for row in rows]

	if clean_search:
		needle = clean_search.lower()
		shifts = [
			item
			for item in shifts
			if needle in (item.get("name") or "").lower()
			or needle in (item.get("shift_label") or "").lower()
			or needle in (item.get("cashier_name") or "").lower()
			or needle in (item.get("cashier") or "").lower()
		]

	return _build_shift_report_payload(clean_outlet, shifts, parsed_from, parsed_to)


@frappe.whitelist(methods=["GET", "POST"])
def get_shift_detail(outlet: str, shift: str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	clean_shift = require_str(shift, "Shift")
	access = require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)

	shift_doc = _get_scoped_shift(clean_outlet, clean_shift, access)
	if shift_doc.status == "Closed":
		metrics = _metrics_from_closed_shift(shift_doc)
		cash_difference = _money(_to_decimal(shift_doc.cash_difference))
	else:
		metrics = _compute_shift_metrics(shift_doc)
		cash_difference = 0.0

	summary = _build_shift_summary(shift_doc, metrics, cash_difference=cash_difference)
	# Never select HPP or gross_profit fields so Cashier responses remain strictly masked.
	orders = frappe.get_all(
		"POS 2 Order",
		filters={"shift": shift_doc.name, "outlet": clean_outlet},
		fields=list(SHIFT_ORDER_FIELDS),
		order_by="order_datetime asc, creation asc",
		limit=0,
	)
	for row in orders:
		row["grand_total"] = _money(_to_decimal(row["grand_total"]))
	summary["orders"] = orders
	return summary


def _compute_shift_metrics(shift_doc) -> dict:
	rows = frappe.get_all(
		"POS 2 Order",
		filters={"shift": shift_doc.name, "outlet": shift_doc.outlet},
		fields=[
			"status",
			"is_return",
			"subtotal",
			"discount_amount",
			"grand_total",
			"payment_method",
			"payment_method_name",
			"payment_category",
		],
		limit=0,
	)

	total_orders = 0
	total_gross_sales = _ZERO
	total_discounts = _ZERO
	paid_grand_total = _ZERO
	total_voids = _ZERO
	total_returns = _ZERO
	cash_in = _ZERO
	cash_out = _ZERO
	payment_buckets: dict[tuple[str | None, str, str], dict] = {}

	for row in rows:
		status = row.status
		is_return = bool(cint(row.is_return))
		subtotal = _to_decimal(row.subtotal)
		discount_amount = _to_decimal(row.discount_amount)
		grand_total = _to_decimal(row.grand_total)
		pm_key = (
			row.payment_method or None,
			row.payment_method_name or "",
			row.payment_category or "",
		)

		if status == "Paid" and not is_return:
			total_orders += 1
			total_gross_sales += subtotal
			total_discounts += discount_amount
			paid_grand_total += grand_total
			if row.payment_category == "Tunai":
				cash_in += grand_total
			bucket = payment_buckets.setdefault(
				pm_key, {"order_count": 0, "total_amount": _ZERO}
			)
			bucket["order_count"] += 1
			bucket["total_amount"] += grand_total
		elif status == "Voided":
			total_voids += grand_total
		elif status == "Returned":
			abs_grand = abs(grand_total)
			total_returns += abs_grand
			if row.payment_category == "Tunai":
				cash_out += abs_grand
			bucket = payment_buckets.setdefault(
				pm_key, {"order_count": 0, "total_amount": _ZERO}
			)
			bucket["total_amount"] -= abs_grand

	total_net_sales = paid_grand_total - total_returns
	expected_cash = _to_decimal(shift_doc.opening_cash) + cash_in - cash_out

	payments = [
		{
			"payment_method": pm_key[0],
			"payment_method_name": pm_key[1],
			"payment_category": pm_key[2],
			"order_count": bucket["order_count"],
			"total_amount": _money(bucket["total_amount"]),
		}
		for pm_key, bucket in sorted(
			payment_buckets.items(),
			key=lambda item: (item[0][2], item[0][1], item[0][0] or ""),
		)
	]

	return {
		"expected_cash": _money(expected_cash),
		"total_orders": total_orders,
		"total_gross_sales": _money(total_gross_sales),
		"total_discounts": _money(total_discounts),
		"total_voids": _money(total_voids),
		"total_returns": _money(total_returns),
		"total_net_sales": _money(total_net_sales),
		"payments": payments,
	}


def _metrics_from_closed_shift(shift_doc) -> dict:
	payments = [
		{
			"payment_method": row.payment_method or None,
			"payment_method_name": row.payment_method_name or "",
			"payment_category": row.payment_category or "",
			"order_count": cint(row.order_count),
			"total_amount": _money(_to_decimal(row.total_amount)),
		}
		for row in (shift_doc.payments or [])
	]
	return {
		"expected_cash": _money(_to_decimal(shift_doc.expected_cash)),
		"total_orders": cint(shift_doc.total_orders),
		"total_gross_sales": _money(_to_decimal(shift_doc.total_gross_sales)),
		"total_discounts": _money(_to_decimal(shift_doc.total_discounts)),
		"total_voids": _money(_to_decimal(shift_doc.total_voids)),
		"total_returns": _money(_to_decimal(shift_doc.total_returns)),
		"total_net_sales": _money(_to_decimal(shift_doc.total_net_sales)),
		"payments": payments,
	}


def _finalize_shift_close(shift_doc, actual_cash: float, closing_notes: str) -> dict:
	metrics = _compute_shift_metrics(shift_doc)
	cash_difference = _money(_to_decimal(actual_cash) - _to_decimal(metrics["expected_cash"]))

	shift_doc.status = "Closed"
	shift_doc.closed_at = now_datetime()
	shift_doc.closed_by = frappe.session.user
	shift_doc.expected_cash = metrics["expected_cash"]
	shift_doc.closing_cash = actual_cash
	shift_doc.cash_difference = cash_difference
	shift_doc.total_orders = metrics["total_orders"]
	shift_doc.total_gross_sales = metrics["total_gross_sales"]
	shift_doc.total_discounts = metrics["total_discounts"]
	shift_doc.total_voids = metrics["total_voids"]
	shift_doc.total_returns = metrics["total_returns"]
	shift_doc.total_net_sales = metrics["total_net_sales"]
	shift_doc.closing_notes = closing_notes
	shift_doc.set("payments", [])
	for row in metrics["payments"]:
		shift_doc.append(
			"payments",
			{
				"payment_method": row["payment_method"],
				"payment_method_name": row["payment_method_name"],
				"payment_category": row["payment_category"],
				"order_count": row["order_count"],
				"total_amount": row["total_amount"],
			},
		)

	with pos2_api_context():
		shift_doc.save()

	return _build_shift_summary(shift_doc, metrics, cash_difference=cash_difference)


def _get_scoped_shift(outlet: str, shift_name: str, access: dict):
	if not frappe.db.exists("POS 2 Shift", shift_name):
		frappe.throw(f"Shift '{shift_name}' tidak ditemukan.", frappe.DoesNotExistError)
	shift_doc = frappe.get_doc("POS 2 Shift", shift_name)
	if shift_doc.outlet != outlet:
		frappe.throw(
			f"Shift '{shift_name}' bukan milik outlet {outlet}.",
			frappe.PermissionError,
		)
	if access["role_level"] == ROLE_CASHIER and shift_doc.cashier != frappe.session.user:
		frappe.throw("Anda tidak memiliki akses ke shift kasir lain.", frappe.PermissionError)
	return shift_doc


def _lock_and_load_shift(outlet: str, shift_name: str):
	shift_outlet = frappe.db.get_value("POS 2 Shift", shift_name, "outlet")
	if not shift_outlet:
		frappe.throw(f"Shift '{shift_name}' tidak ditemukan.", frappe.DoesNotExistError)
	if shift_outlet != outlet:
		frappe.throw(
			f"Shift '{shift_name}' bukan milik outlet {outlet}.",
			frappe.PermissionError,
		)
	locked = frappe.db.sql(
		"SELECT name FROM `tabPOS 2 Shift` WHERE name = %s FOR UPDATE",
		(shift_name,),
	)
	if not locked:
		frappe.throw(f"Shift '{shift_name}' tidak ditemukan.", frappe.DoesNotExistError)
	shift_doc = frappe.get_doc("POS 2 Shift", shift_name)
	if shift_doc.outlet != outlet:
		frappe.throw(
			f"Shift '{shift_name}' bukan milik outlet {outlet}.",
			frappe.PermissionError,
		)
	return shift_doc


def _build_shift_report_payload(
	clean_outlet: str,
	shifts: list[dict],
	parsed_from,
	parsed_to,
) -> dict:
	outlet_name = frappe.db.get_value("POS 2 Outlet", clean_outlet, "outlet_name") or clean_outlet
	shift_names = [row["name"] for row in shifts]
	live_by_shift: dict[str, dict] = {}
	payment_buckets: dict[tuple[str, str], dict] = {}

	if shift_names:
		placeholders = ", ".join(["%s"] * len(shift_names))
		order_rows = frappe.db.sql(
			"SELECT shift, "
			"COALESCE(payment_method_name, '') AS payment_method_name, "
			"COALESCE(payment_category, '') AS payment_category, "
			"status, is_return, COUNT(*) AS order_count, "
			"COALESCE(SUM(grand_total), 0) AS grand_total "
			"FROM `tabPOS 2 Order` "
			f"WHERE outlet = %s AND shift IN ({placeholders}) "
			"AND ((status = 'Paid' AND is_return = 0) OR status = 'Returned') "
			"GROUP BY shift, COALESCE(payment_method_name, ''), COALESCE(payment_category, ''), status, is_return",
			(clean_outlet, *shift_names),
			as_dict=True,
		)
		for row in order_rows:
			amt = _to_decimal(row.grand_total)
			cnt = int(row.order_count or 0)
			shift_bucket = live_by_shift.setdefault(
				row.shift, {"orders": 0, "net_sales": _ZERO}
			)
			pm_key = (row.payment_method_name or "Lainnya", row.payment_category or "")
			pm_bucket = payment_buckets.setdefault(
				pm_key, {"order_count": 0, "net_amount": _ZERO}
			)
			if row.status == "Returned":
				abs_amt = abs(amt)
				shift_bucket["net_sales"] -= abs_amt
				pm_bucket["net_amount"] -= abs_amt
			else:
				shift_bucket["orders"] += cnt
				shift_bucket["net_sales"] += amt
				pm_bucket["order_count"] += cnt
				pm_bucket["net_amount"] += amt

	open_count = 0
	closed_count = 0
	total_orders = 0
	total_net_sales = _ZERO
	total_opening_cash = _ZERO
	total_cash_difference = _ZERO
	diff_shift_count = 0
	daily_totals: dict[str, Decimal] = defaultdict(lambda: _ZERO)
	shift_dates: list = []

	for item in shifts:
		item["outlet_name"] = outlet_name
		if item["status"] == "Open":
			open_count += 1
			live = live_by_shift.get(item["name"])
			if live:
				item["total_orders"] = live["orders"]
				item["total_net_sales"] = _money(live["net_sales"])
		else:
			closed_count += 1
			diff_dec = _to_decimal(item["cash_difference"])
			total_cash_difference += diff_dec
			if diff_dec != _ZERO:
				diff_shift_count += 1

		net_dec = _to_decimal(item["total_net_sales"])
		total_orders += cint(item["total_orders"])
		total_net_sales += net_dec
		total_opening_cash += _to_decimal(item["opening_cash"])

		if item.get("opened_at"):
			opened_day = getdate(item["opened_at"])
			shift_dates.append(opened_day)
			daily_totals[opened_day.isoformat()] += net_dec

	range_start = parsed_from or (min(shift_dates) if shift_dates else None)
	range_end = parsed_to or (max(shift_dates) if shift_dates else None)
	daily_sales: list[dict] = []
	if range_start and range_end:
		span_days = (range_end - range_start).days + 1
		if span_days <= 93:
			for offset in range(span_days):
				day_iso = (range_start + timedelta(days=offset)).isoformat()
				daily_sales.append({"date": day_iso, "net_sales": _money(daily_totals[day_iso])})
		else:
			for day_iso in sorted(daily_totals.keys()):
				daily_sales.append({"date": day_iso, "net_sales": _money(daily_totals[day_iso])})

	payment_breakdown = [
		{
			"payment_method_name": pm_key[0],
			"payment_category": pm_key[1],
			"order_count": bucket["order_count"],
			"net_amount": _money(bucket["net_amount"]),
		}
		for pm_key, bucket in sorted(
			payment_buckets.items(),
			key=lambda entry: (-entry[1]["net_amount"], entry[0][0]),
		)
	]

	return {
		"outlet": clean_outlet,
		"outlet_name": outlet_name,
		"date_from": range_start.isoformat() if range_start else None,
		"date_to": range_end.isoformat() if range_end else None,
		"summary": {
			"shift_count": len(shifts),
			"open_count": open_count,
			"closed_count": closed_count,
			"total_orders": total_orders,
			"total_net_sales": _money(total_net_sales),
			"total_opening_cash": _money(total_opening_cash),
			"total_cash_difference": _money(total_cash_difference),
			"diff_shift_count": diff_shift_count,
		},
		"daily_sales": daily_sales,
		"payment_breakdown": payment_breakdown,
		"shifts": shifts,
	}


def _build_shift_summary(shift_doc, metrics: dict, *, cash_difference: float) -> dict:
	user_names = _fetch_user_full_names([shift_doc.cashier, shift_doc.closed_by])
	data = _serialize_shift_row(shift_doc, user_names)
	data.update(metrics)
	data["cash_difference"] = cash_difference
	data["outlet_info"] = _get_outlet_info(shift_doc.outlet)
	return data


def _serialize_shift_row(row, user_names: dict[str, str]) -> dict:
	data = {field: row.get(field) for field in SHIFT_HEADER_FIELDS}
	for field in SHIFT_MONEY_FIELDS:
		data[field] = _money(_to_decimal(data[field]))
	data["total_orders"] = cint(data["total_orders"])
	data["shift_label"] = data["shift_label"] or ""
	data["closing_notes"] = data["closing_notes"] or ""
	data["cashier_name"] = user_names.get(data["cashier"], data["cashier"])
	data["closed_by_name"] = (
		user_names.get(data["closed_by"], data["closed_by"]) if data["closed_by"] else None
	)
	return data


def _get_outlet_info(outlet: str) -> dict:
	row = frappe.db.get_value("POS 2 Outlet", outlet, list(OUTLET_INFO_FIELDS), as_dict=True)
	return dict(row) if row else {}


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


def _parse_non_negative_cash(value: bool | float | int | str, field_label: str) -> float:
	amount = parse_float(value, field_label)
	if amount < 0:
		frappe.throw(f"{field_label} tidak boleh bernilai negatif.", frappe.ValidationError)
	return _money(_to_decimal(amount))


def _parse_optional_date(value: str | None, field_label: str):
	cleaned = optional_str(value, field_label)
	if not cleaned:
		return None
	if not _ISO_DATE_RE.fullmatch(cleaned):
		frappe.throw(f"{field_label} harus berformat YYYY-MM-DD.", frappe.ValidationError)
	try:
		return getdate(cleaned)
	except Exception:
		frappe.throw(f"{field_label} tidak valid.", frappe.ValidationError)


def _validate_decimal_bounds(value: Decimal, label: str = "Nominal") -> Decimal:
	if not value.is_finite() or abs(value) > _MAX_ABS_DECIMAL:
		frappe.throw(
			f"{label} melebihi batas maksimum yang diizinkan.",
			frappe.ValidationError,
		)
	return value


def _to_decimal(value, label: str = "Nominal") -> Decimal:
	if isinstance(value, Decimal):
		return _validate_decimal_bounds(value, label)
	try:
		parsed = Decimal(str(0 if (value is None or value == "") else value))
	except (InvalidOperation, OverflowError, ValueError):
		frappe.throw(f"{label} tidak valid.", frappe.ValidationError)
	return _validate_decimal_bounds(parsed, label)


def _money(value: Decimal, label: str = "Nominal") -> float:
	_validate_decimal_bounds(value, label)
	try:
		return float(value.quantize(_CENT, rounding=ROUND_HALF_UP))
	except (InvalidOperation, OverflowError, ValueError):
		frappe.throw(f"{label} tidak valid atau terlalu besar.", frappe.ValidationError)
