import re
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

import frappe
from frappe import _
from frappe.query_builder import Order
from frappe.utils import add_days, cint, getdate

from ropi_pos_2.api.common import optional_str, parse_flag, parse_optional_int, require_str
from ropi_pos_2.primitives import parse_optional_date as _parse_optional_date
from ropi_pos_2.ropi_pos_2.doctype.pos_2_shift.pos_2_shift import VALID_SHIFT_STATUSES
from ropi_pos_2.access_policy import (
	ROLE_CASHIER,
	require_any_capability,
	require_capability,
	require_outlet_access,
)
from ropi_pos_2.shift_lifecycle import (
	SHIFT_HEADER_FIELDS,
	_to_decimal,
	build_closing_summary,
	close_shift_session,
	fetch_user_full_names,
	get_active_shift_for_user,
	get_opening_context as build_opening_context,
	get_scoped_shift,
	lock_and_load_shift,
	money,
	open_or_join_shift,
	record_shift_cash_expense,
	serialize_shift_row,
)
from ropi_pos_2.validation import normalize_code

_money = money
_lock_and_load_shift = lock_and_load_shift
_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_ZERO = Decimal("0")


@frappe.whitelist(methods=["GET", "POST"])
def get_opening_context(outlet: str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)
	return build_opening_context(clean_outlet, user=frappe.session.user, access=access)


@frappe.whitelist(methods=["GET", "POST"])
def get_active_shift(outlet: str) -> dict | None:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)
	return get_active_shift_for_user(clean_outlet, user=frappe.session.user, access=access)


@frappe.whitelist(methods=["POST"])
def open_shift(
	outlet: str,
	# Include bool so Frappe's Pydantic layer does not coerce True/False to 1.0/0.0 before parse_float.
	opening_cash: bool | float | int | str = 0,
	shift_label: str | None = None,
	shift_slot: str | None = None,
) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_capability(clean_outlet, "can_sell")
	return open_or_join_shift(
		clean_outlet,
		opening_cash=opening_cash,
		shift_label=shift_label,
		shift_slot=shift_slot,
		join_existing=False,
		user=frappe.session.user,
		access=access,
	)


@frappe.whitelist(methods=["POST"])
def join_shift(outlet: str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_capability(clean_outlet, "can_join_shift")
	return open_or_join_shift(
		clean_outlet,
		join_existing=True,
		user=frappe.session.user,
		access=access,
	)


@frappe.whitelist(methods=["GET", "POST"])
def get_shift_summary(
	outlet: str,
	shift: str | None = None,
	force: bool | int | str = 0,
) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)
	is_force = bool(parse_flag(force, "Mode tutup paksa"))

	shift_name = optional_str(shift, "Shift")
	if not shift_name:
		active = get_active_shift_for_user(clean_outlet, user=frappe.session.user, access=access)
		if not active:
			frappe.throw(_("Tidak ada shift aktif."), frappe.ValidationError)
		shift_name = active["name"]

	shift_doc = get_scoped_shift(clean_outlet, shift_name, access)
	return build_closing_summary(shift_doc, access, for_force_close=is_force, include_orders=True)


@frappe.whitelist(methods=["POST"])
def close_shift(
	outlet: str,
	shift: str,
	closing_cash: bool | float | int | str,
	closing_notes: str | None = None,
	draft_action: str | None = None,
) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_any_capability(clean_outlet, ("can_sell", "can_join_shift"))
	return close_shift_session(
		clean_outlet,
		shift,
		closing_cash,
		closing_notes,
		draft_action=draft_action,
		force=False,
		access=access,
	)


@frappe.whitelist(methods=["POST"])
def force_close_shift(
	outlet: str,
	shift: str,
	closing_cash: bool | float | int | str,
	closing_notes: str,
	draft_action: str | None = None,
) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_capability(clean_outlet, "can_join_shift")
	return close_shift_session(
		clean_outlet,
		shift,
		closing_cash,
		closing_notes,
		draft_action=draft_action,
		force=True,
		access=access,
	)


@frappe.whitelist(methods=["POST"])
def record_shift_expense(outlet: str, data: dict | str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_any_capability(clean_outlet, ("can_sell", "can_join_shift", "can_manage_expenses"))
	return record_shift_cash_expense(clean_outlet, data, access)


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
	require_any_capability(clean_outlet, ("can_view_reports", "can_join_shift"))

	clean_status = optional_str(status, "Status shift")
	if clean_status and clean_status not in VALID_SHIFT_STATUSES:
		frappe.throw(_("Status shift tidak valid: {0}.").format(clean_status), frappe.ValidationError)

	clean_cashier = optional_str(cashier, "Kasir")
	parsed_from = _parse_optional_date(date_from, "Tanggal mulai")
	parsed_to = _parse_optional_date(date_to, "Tanggal berakhir")
	if parsed_from and parsed_to and parsed_to < parsed_from:
		frappe.throw(
			_("Tanggal berakhir tidak boleh lebih awal dari tanggal mulai."),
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
	user_names = fetch_user_full_names(users)
	return [serialize_shift_row(row, user_names) for row in rows]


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
	require_any_capability(clean_outlet, ("can_view_reports", "can_join_shift"))

	clean_status = optional_str(status, "Status shift")
	if clean_status and clean_status not in VALID_SHIFT_STATUSES:
		frappe.throw(_("Status shift tidak valid: {0}.").format(clean_status), frappe.ValidationError)

	clean_cashier = optional_str(cashier, "Kasir")
	clean_search = optional_str(search, "Pencarian")
	parsed_from = _parse_optional_date(date_from, "Tanggal mulai")
	parsed_to = _parse_optional_date(date_to, "Tanggal berakhir")
	if parsed_from and parsed_to and parsed_to < parsed_from:
		frappe.throw(
			_("Tanggal berakhir tidak boleh lebih awal dari tanggal mulai."),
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
	user_names = fetch_user_full_names(users)
	shifts = [serialize_shift_row(row, user_names) for row in rows]

	if clean_search:
		needle = clean_search.lower()
		shifts = [
			item
			for item in shifts
			if needle in (item.get("name") or "").lower()
			or needle in (item.get("shift_label") or "").lower()
			or needle in (item.get("shift_slot") or "").lower()
			or needle in (item.get("cashier_name") or "").lower()
			or needle in (item.get("cashier") or "").lower()
		]

	return _build_shift_report_payload(clean_outlet, shifts, parsed_from, parsed_to)


@frappe.whitelist(methods=["GET", "POST"])
def get_shift_detail(outlet: str, shift: str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	clean_shift = require_str(shift, "Shift")
	access = require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)

	shift_doc = get_scoped_shift(clean_outlet, clean_shift, access)
	return build_closing_summary(shift_doc, access, for_force_close=True, include_orders=True)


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
			shift_bucket = live_by_shift.setdefault(row.shift, {"orders": 0, "net_sales": _ZERO})
			pm_key = (row.payment_method_name or "Lainnya", row.payment_category or "")
			pm_bucket = payment_buckets.setdefault(pm_key, {"order_count": 0, "net_amount": _ZERO})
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
				item["total_net_sales"] = money(live["net_sales"])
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
				daily_sales.append({"date": day_iso, "net_sales": money(daily_totals[day_iso])})
		else:
			for day_iso in sorted(daily_totals.keys()):
				daily_sales.append({"date": day_iso, "net_sales": money(daily_totals[day_iso])})

	payment_breakdown = [
		{
			"payment_method_name": pm_key[0],
			"payment_category": pm_key[1],
			"order_count": bucket["order_count"],
			"net_amount": money(bucket["net_amount"]),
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
			"total_net_sales": money(total_net_sales),
			"total_opening_cash": money(total_opening_cash),
			"total_cash_difference": money(total_cash_difference),
			"diff_shift_count": diff_shift_count,
		},
		"daily_sales": daily_sales,
		"payment_breakdown": payment_breakdown,
		"shifts": shifts,
	}
