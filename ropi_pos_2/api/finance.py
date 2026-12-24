import io
import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import frappe
import openpyxl
from frappe.utils import cint, getdate
from openpyxl.styles import Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ropi_pos_2.api.catalog import (
	_apply_common_flags,
	_apply_required_name,
	_get_or_new_doc,
	_list_simple_master,
	_require_scoped_record,
	_serialize_doc,
)
from ropi_pos_2.api.common import (
	delete_or_archive,
	escape_spreadsheet_cell,
	next_document_number,
	optional_str,
	parse_dict_arg,
	parse_flag,
	parse_float,
	parse_optional_int,
	reattach_outlet_file,
	require_str,
	validate_outlet_media_url,
)
from ropi_pos_2.security import ROLE_MANAGER, require_outlet_access
from ropi_pos_2.validation import normalize_code

EXPENSE_CATEGORY_FIELDS = ("name", "outlet", "category_name", "sort_order", "is_active")
EXPENSE_FIELDS = (
	"name",
	"expense_no",
	"outlet",
	"expense_date",
	"category",
	"description",
	"amount",
	"payment_method_name",
	"proof_file",
	"created_by",
)

_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_MIN_DATE = date(1, 1, 1)
_ZERO = Decimal("0")
_CENT = Decimal("0.01")
_HUNDRED = Decimal("100")
_MAX_ABS_DECIMAL = Decimal("1e18")
# Cap below 1e12 so float64 values never round up to decimal(21,9) overflow.
_MAX_DB_DECIMAL = Decimal("999999999999")
_FULL_SERIES_MAX_DAYS = 93
_EXPORT_LIMIT = 5000
_XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_HEADER_FILL = PatternFill("solid", fgColor="EBF3FA")
_HEADER_FONT = Font(bold=True)
_HEADER_BORDER = Border(bottom=Side(style="thin", color="BFD3E6"))


@frappe.whitelist(methods=["GET", "POST"])
def list_expense_categories(outlet: str, include_inactive: int = 0) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
	return _list_simple_master(
		"POS 2 Expense Category",
		clean_outlet,
		include_inactive,
		EXPENSE_CATEGORY_FIELDS,
		"sort_order asc, category_name asc",
	)


@frappe.whitelist(methods=["POST"])
def save_expense_category(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
	payload = parse_dict_arg(data, "Data kategori pengeluaran")
	doc = _get_or_new_doc(
		"POS 2 Expense Category",
		clean_outlet,
		payload.get("name"),
		"Kategori pengeluaran",
	)
	_apply_required_name(doc, payload, "category_name", "Nama kategori pengeluaran")
	_apply_common_flags(doc, payload, with_sort_order=True)
	doc.save()
	return _serialize_doc(doc, EXPENSE_CATEGORY_FIELDS)


@frappe.whitelist(methods=["POST"])
def delete_expense_category(outlet: str, name: str) -> dict:
	_, clean_name = _require_scoped_record(
		"POS 2 Expense Category",
		outlet,
		name,
		"Kategori pengeluaran",
	)
	return delete_or_archive(
		"POS 2 Expense Category",
		clean_name,
		[("POS 2 Expense", {"category": clean_name})],
	)


@frappe.whitelist(methods=["GET", "POST"])
def list_expenses(
	outlet: str,
	category: str | None = None,
	date_from: str | None = None,
	date_to: str | None = None,
	search: str | None = None,
	# Include bool so Frappe's Pydantic layer does not coerce True/False before parse_optional_int.
	limit: bool | int | str = 100,
) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_category = _validate_optional_outlet_doc(
		clean_outlet, "POS 2 Expense Category", category, "Kategori pengeluaran"
	)
	parsed_from, parsed_to = _parse_optional_date_range(date_from, date_to)
	clean_search = optional_str(search, "Pencarian")
	clamped_limit = max(1, min(500, parse_optional_int(limit, "Batas data", default=100)))

	where_sql, params = _build_expense_where(clean_outlet, clean_category, parsed_from, parsed_to, clean_search)
	agg = frappe.db.sql(
		f"SELECT COUNT(*) AS count, COALESCE(SUM(amount), 0) AS total_amount "
		f"FROM `tabPOS 2 Expense` WHERE {where_sql}",
		tuple(params),
		as_dict=True,
	)[0]
	cols_sql = ", ".join(f"`{field}`" for field in EXPENSE_FIELDS)
	rows = frappe.db.sql(
		f"SELECT {cols_sql} FROM `tabPOS 2 Expense` WHERE {where_sql} "
		"ORDER BY expense_date DESC, creation DESC, name DESC LIMIT %s",
		(*params, clamped_limit),
		as_dict=True,
	)

	category_names = _fetch_outlet_label_map(
		"POS 2 Expense Category", clean_outlet, [r.category for r in rows], "category_name"
	)
	user_names = _fetch_user_full_names([r.created_by for r in rows])
	return {
		"items": [_serialize_expense_row(r, category_names, user_names) for r in rows],
		"summary": {
			"count": int(agg.count or 0),
			"total_amount": _money(_to_decimal(agg.total_amount)),
		},
	}


@frappe.whitelist(methods=["POST"])
def save_expense(outlet: str, data: dict | str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	payload = parse_dict_arg(data, "Data pengeluaran")
	spec = _parse_expense_payload(payload)

	savepoint = "pos2_save_expense"
	frappe.db.savepoint(savepoint)
	try:
		# Global lock order: POS 2 Outlet -> POS 2 Expense -> File (in reattach_outlet_file).
		_lock_outlet(clean_outlet)
		if spec["name"]:
			row = _update_expense_locked(clean_outlet, spec)
		else:
			row = _create_expense_locked(clean_outlet, spec)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	category_names = _fetch_outlet_label_map(
		"POS 2 Expense Category", clean_outlet, [row.category], "category_name"
	)
	user_names = _fetch_user_full_names([row.created_by])
	return _serialize_expense_row(row, category_names, user_names)


@frappe.whitelist(methods=["POST"])
def delete_expense(outlet: str, name: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_name = require_str(name, "Pengeluaran")

	savepoint = "pos2_delete_expense"
	frappe.db.savepoint(savepoint)
	try:
		_lock_outlet(clean_outlet)
		_lock_scoped_expense(clean_outlet, clean_name)
		# Reattach shared proofs before delete_doc so Frappe's remove_all only deletes unshared files.
		_cleanup_expense_proof_files(clean_name, outlet=clean_outlet, delete_unshared=False)
		frappe.delete_doc("POS 2 Expense", clean_name, ignore_permissions=True)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	return {"deleted": True, "name": clean_name}


@frappe.whitelist(methods=["GET", "POST"])
def get_pnl_report(
	outlet: str,
	date_from: str,
	date_to: str,
	include_expenses: bool | int | str = 1,
) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	parsed_from, parsed_to = _parse_required_date_range(date_from, date_to)
	include_exp = bool(parse_flag(include_expenses, "Sertakan pengeluaran"))
	return build_pnl_report(clean_outlet, parsed_from, parsed_to, include_expenses=include_exp)


@frappe.whitelist(methods=["GET", "POST"])
def get_cashflow_summary(outlet: str, date_from: str, date_to: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	parsed_from, parsed_to = _parse_required_date_range(date_from, date_to)
	return build_cashflow_summary(clean_outlet, parsed_from, parsed_to)


@frappe.whitelist(methods=["GET", "POST"])
def export_report_xlsx(
	outlet: str,
	date_from: str,
	date_to: str,
	include_expenses: bool | int | str = 1,
) -> None:
	clean_outlet = _require_manager_outlet(outlet)
	parsed_from, parsed_to = _parse_required_date_range(date_from, date_to)
	include_exp = bool(parse_flag(include_expenses, "Sertakan pengeluaran"))

	pnl = build_pnl_report(clean_outlet, parsed_from, parsed_to, include_expenses=include_exp)
	cashflow = build_cashflow_summary(clean_outlet, parsed_from, parsed_to)
	xlsx_bytes = _build_report_workbook(clean_outlet, parsed_from, parsed_to, pnl, cashflow)
	safe_outlet = re.sub(r"[^a-z0-9-]+", "-", clean_outlet.lower()).strip("-") or "outlet"
	frappe.local.response.update(
		{
			"filename": f"laporan-{safe_outlet}-{parsed_from.isoformat()}-{parsed_to.isoformat()}.xlsx",
			"filecontent": xlsx_bytes,
			"type": "download",
			"content_type": _XLSX_CONTENT_TYPE,
		}
	)


def build_pnl_report(
	clean_outlet: str,
	parsed_from: date,
	parsed_to: date,
	*,
	include_expenses: bool,
) -> dict:
	dt_start, dt_end = _datetime_bounds(parsed_from, parsed_to)
	orders = frappe.db.sql(
		"SELECT DATE(order_datetime) AS day_key, status, is_return, "
		"COUNT(*) AS order_count, "
		"COALESCE(SUM(subtotal), 0) AS subtotal, "
		"COALESCE(SUM(discount_amount), 0) AS discount_amount, "
		"COALESCE(SUM(service_charge_amount), 0) AS service_charge_amount, "
		"COALESCE(SUM(tax_amount), 0) AS tax_amount, "
		"COALESCE(SUM(rounding_adjustment), 0) AS rounding_adjustment, "
		"COALESCE(SUM(grand_total), 0) AS grand_total, "
		"COALESCE(SUM(total_hpp), 0) AS total_hpp "
		"FROM `tabPOS 2 Order` "
		"WHERE outlet = %s AND order_datetime >= %s AND order_datetime <= %s "
		"GROUP BY DATE(order_datetime), status, is_return",
		(clean_outlet, dt_start, dt_end),
		as_dict=True,
	)
	expenses = frappe.db.sql(
		"SELECT expense_date, category, COUNT(*) AS count, COALESCE(SUM(amount), 0) AS amount "
		"FROM `tabPOS 2 Expense` "
		"WHERE outlet = %s AND expense_date >= %s AND expense_date <= %s "
		"GROUP BY expense_date, category",
		(clean_outlet, parsed_from, parsed_to),
		as_dict=True,
	)

	totals = _empty_pnl_totals()
	daily: dict[str, dict] = defaultdict(_empty_daily_bucket)
	monthly_exp_cats: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: _ZERO))
	for row in orders:
		_accumulate_pnl_order(row, totals, daily)

	cat_totals: dict[str, dict] = defaultdict(lambda: {"count": 0, "amount": _ZERO})
	total_expenses = _ZERO
	for exp in expenses:
		cnt = int(exp.count or 0)
		amt = _to_decimal(exp.amount)
		total_expenses += amt
		bucket = cat_totals[exp.category]
		bucket["count"] += cnt
		bucket["amount"] += amt
		if exp.expense_date:
			iso_day = getdate(exp.expense_date).isoformat()
			daily[iso_day]["expenses"] += amt
			monthly_exp_cats[iso_day[:7]][exp.category] += amt

	net_sales_excl = totals["paid_after_discount"] - totals["ret_after_discount"]
	net_sales_incl = totals["paid_grand_total"] - totals["ret_grand_total"]
	total_hpp = totals["paid_hpp"] - totals["ret_hpp"]
	gross_profit = net_sales_excl - total_hpp
	applied_expenses = total_expenses if include_expenses else _ZERO
	net_profit = gross_profit - applied_expenses

	return {
		"outlet": clean_outlet,
		"date_from": parsed_from.isoformat(),
		"date_to": parsed_to.isoformat(),
		"include_expenses": 1 if include_expenses else 0,
		"order_count": totals["order_count"],
		"void_count": totals["void_count"],
		"return_count": totals["return_count"],
		"gross_sales": _money(totals["gross_sales"]),
		"total_discounts": _money(totals["total_discounts"]),
		"total_service_charge": _money(totals["total_service_charge"]),
		"total_tax": _money(totals["total_tax"]),
		"total_rounding": _money(totals["total_rounding"]),
		"total_voids": _money(totals["total_voids"]),
		"total_returns": _money(totals["ret_grand_total"]),
		"net_sales_excl_tax": _money(net_sales_excl),
		"net_sales_incl_tax": _money(net_sales_incl),
		"total_hpp": _money(total_hpp),
		"gross_profit": _money(gross_profit),
		"total_expenses": _money(total_expenses),
		"raw_total_expenses": _money(total_expenses),
		"applied_expenses": _money(applied_expenses),
		"net_profit": _money(net_profit),
		"gross_margin_pct": _margin_pct(gross_profit, net_sales_excl),
		"net_margin_pct": _margin_pct(net_profit, net_sales_excl),
		"expense_breakdown": _build_expense_breakdown(clean_outlet, cat_totals),
		"daily_series": _build_daily_series(parsed_from, parsed_to, daily, include_expenses=include_expenses),
		"monthly_series": _build_monthly_series(
			parsed_from,
			parsed_to,
			daily,
			monthly_exp_cats,
			include_expenses=include_expenses,
		),
	}


def build_cashflow_summary(clean_outlet: str, parsed_from: date, parsed_to: date) -> dict:
	dt_start, dt_end = _datetime_bounds(parsed_from, parsed_to)
	cash_in_rows = frappe.db.sql(
		"SELECT COALESCE(payment_method_name, '') AS payment_method_name, "
		"COALESCE(payment_category, '') AS payment_category, "
		"COUNT(*) AS order_count, COALESCE(SUM(grand_total), 0) AS amount "
		"FROM `tabPOS 2 Order` "
		"WHERE outlet = %s AND status = 'Paid' AND is_return = 0 "
		"AND order_datetime >= %s AND order_datetime <= %s "
		"GROUP BY COALESCE(payment_method_name, ''), COALESCE(payment_category, '')",
		(clean_outlet, dt_start, dt_end),
		as_dict=True,
	)
	return_rows = frappe.db.sql(
		"SELECT COALESCE(payment_method_name, '') AS payment_method_name, "
		"COALESCE(payment_category, '') AS payment_category, "
		"COUNT(*) AS order_count, COALESCE(SUM(ABS(grand_total)), 0) AS amount "
		"FROM `tabPOS 2 Order` "
		"WHERE outlet = %s AND status = 'Returned' "
		"AND order_datetime >= %s AND order_datetime <= %s "
		"GROUP BY COALESCE(payment_method_name, ''), COALESCE(payment_category, '')",
		(clean_outlet, dt_start, dt_end),
		as_dict=True,
	)
	purchase_sum = frappe.db.sql(
		"SELECT COALESCE(SUM(amount), 0) FROM `tabPOS 2 Purchase Payment` "
		"WHERE outlet = %s AND payment_date >= %s AND payment_date <= %s",
		(clean_outlet, parsed_from, parsed_to),
	)[0][0]
	expense_sum = frappe.db.sql(
		"SELECT COALESCE(SUM(amount), 0) FROM `tabPOS 2 Expense` "
		"WHERE outlet = %s AND expense_date >= %s AND expense_date <= %s",
		(clean_outlet, parsed_from, parsed_to),
	)[0][0]

	cash_in_by_method, cash_in_total = _serialize_method_totals(cash_in_rows)
	returns_by_method, cash_out_returns = _serialize_method_totals(return_rows)
	cash_out_purchases = _to_decimal(purchase_sum)
	cash_out_expenses = _to_decimal(expense_sum)
	cash_out_total = cash_out_returns + cash_out_purchases + cash_out_expenses

	return {
		"outlet": clean_outlet,
		"date_from": parsed_from.isoformat(),
		"date_to": parsed_to.isoformat(),
		"cash_in_by_method": cash_in_by_method,
		"cash_in_total": _money(cash_in_total),
		"returns_by_method": returns_by_method,
		"cash_out_returns": _money(cash_out_returns),
		"cash_out_purchases": _money(cash_out_purchases),
		"cash_out_expenses": _money(cash_out_expenses),
		"cash_out_total": _money(cash_out_total),
		"net_cashflow": _money(cash_in_total - cash_out_total),
		"total_outstanding_payables": _money(_fetch_outstanding_payables_total(clean_outlet)),
	}


def _create_expense_locked(clean_outlet: str, spec: dict):
	_require_outlet_category(clean_outlet, spec["category"])
	expense_no = next_document_number(
		"POS 2 Expense", "expense_no", clean_outlet, "EXP", spec["expense_date"]
	)
	proof_url = None
	if spec["proof_file"]:
		proof_url = validate_outlet_media_url(
			clean_outlet, spec["proof_file"], "Bukti pengeluaran", purpose="proof"
		)
	doc = frappe.get_doc(
		{
			"doctype": "POS 2 Expense",
			"expense_no": expense_no,
			"outlet": clean_outlet,
			"expense_date": spec["expense_date"],
			"category": spec["category"],
			"description": spec["description"],
			"amount": float(spec["amount"]),
			"payment_method_name": spec["payment_method_name"],
			"proof_file": proof_url,
			"created_by": frappe.session.user,
		}
	).insert()
	if proof_url:
		reattach_outlet_file(clean_outlet, proof_url, "POS 2 Expense", doc.name, purpose="proof")
	return frappe._dict({field: doc.get(field) for field in EXPENSE_FIELDS})


def _update_expense_locked(clean_outlet: str, spec: dict):
	row = _lock_scoped_expense(clean_outlet, spec["name"])
	_require_outlet_category(clean_outlet, spec["category"], current_category=row.category)
	old_proof_url = (row.proof_file or "").strip() or None
	new_proof_url = spec["proof_file"] if spec["has_proof_key"] else old_proof_url
	if spec["has_proof_key"] and new_proof_url:
		new_proof_url = validate_outlet_media_url(
			clean_outlet, new_proof_url, "Bukti pengeluaran", purpose="proof"
		)
	updates = {
		"expense_date": spec["expense_date"],
		"category": spec["category"],
		"description": spec["description"],
		"amount": float(spec["amount"]),
		"payment_method_name": spec["payment_method_name"],
		"proof_file": new_proof_url,
	}
	frappe.db.set_value("POS 2 Expense", row.name, updates)
	# Reattach before deleting old proof so a rejected replacement rolls back cleanly.
	if spec["has_proof_key"] and new_proof_url:
		reattach_outlet_file(clean_outlet, new_proof_url, "POS 2 Expense", row.name, purpose="proof")
	if spec["has_proof_key"] and old_proof_url and old_proof_url != new_proof_url:
		_cleanup_expense_proof_files(row.name, old_proof_url, outlet=clean_outlet, delete_unshared=True)
	row.update(updates)
	return row


def _parse_expense_payload(payload: dict) -> dict:
	has_proof_key = "proof_file" in payload
	return {
		"name": optional_str(payload.get("name"), "Pengeluaran"),
		"category": require_str(payload.get("category"), "Kategori pengeluaran"),
		"expense_date": _parse_required_date(payload.get("expense_date"), "Tanggal pengeluaran"),
		"description": require_str(payload.get("description"), "Deskripsi pengeluaran"),
		"amount": _parse_positive_amount(payload.get("amount"), "Nominal pengeluaran"),
		"payment_method_name": require_str(payload.get("payment_method_name"), "Metode pembayaran"),
		"has_proof_key": has_proof_key,
		"proof_file": optional_str(payload.get("proof_file"), "Bukti pengeluaran") if has_proof_key else None,
	}


def _build_expense_where(
	clean_outlet: str,
	clean_category: str | None,
	parsed_from: date | None,
	parsed_to: date | None,
	clean_search: str | None,
) -> tuple[str, list]:
	conditions = ["outlet = %s"]
	params: list = [clean_outlet]
	if clean_category:
		conditions.append("category = %s")
		params.append(clean_category)
	if parsed_from:
		conditions.append("expense_date >= %s")
		params.append(parsed_from)
	if parsed_to:
		conditions.append("expense_date <= %s")
		params.append(parsed_to)
	if clean_search:
		pattern = f"%{_escape_like(clean_search)}%"
		conditions.append(
			"(expense_no LIKE %s ESCAPE '\\\\' "
			"OR description LIKE %s ESCAPE '\\\\' "
			"OR payment_method_name LIKE %s ESCAPE '\\\\')"
		)
		params.extend((pattern, pattern, pattern))
	return " AND ".join(conditions), params


def _empty_pnl_totals() -> dict:
	return {
		"order_count": 0,
		"void_count": 0,
		"return_count": 0,
		"gross_sales": _ZERO,
		"total_discounts": _ZERO,
		"total_service_charge": _ZERO,
		"total_tax": _ZERO,
		"total_rounding": _ZERO,
		"paid_after_discount": _ZERO,
		"paid_grand_total": _ZERO,
		"paid_hpp": _ZERO,
		"total_voids": _ZERO,
		"ret_after_discount": _ZERO,
		"ret_grand_total": _ZERO,
		"ret_hpp": _ZERO,
	}


def _empty_daily_bucket() -> dict:
	return {
		"order_count": 0,
		"gross_sales": _ZERO,
		"total_discounts": _ZERO,
		"total_returns": _ZERO,
		"net_sales_excl_tax": _ZERO,
		"net_sales_incl_tax": _ZERO,
		"total_hpp": _ZERO,
		"expenses": _ZERO,
	}


def _accumulate_pnl_order(row, totals: dict, daily: dict[str, dict]) -> None:
	cnt = int(row.order_count or 0)
	subtotal = _to_decimal(row.subtotal)
	discount = _to_decimal(row.discount_amount)
	grand_total = _to_decimal(row.grand_total)
	hpp = _to_decimal(row.total_hpp)
	day_key = getdate(row.day_key).isoformat() if row.day_key else None

	if row.status == "Paid" and not cint(row.is_return):
		after_discount = subtotal - discount
		totals["order_count"] += cnt
		totals["gross_sales"] += subtotal
		totals["total_discounts"] += discount
		totals["total_service_charge"] += _to_decimal(row.service_charge_amount)
		totals["total_tax"] += _to_decimal(row.tax_amount)
		totals["total_rounding"] += _to_decimal(row.rounding_adjustment)
		totals["paid_after_discount"] += after_discount
		totals["paid_grand_total"] += grand_total
		totals["paid_hpp"] += hpp
		if day_key:
			bucket = daily[day_key]
			bucket["order_count"] += cnt
			bucket["gross_sales"] += subtotal
			bucket["total_discounts"] += discount
			bucket["net_sales_excl_tax"] += after_discount
			bucket["net_sales_incl_tax"] += grand_total
			bucket["total_hpp"] += hpp
	elif row.status == "Voided":
		totals["void_count"] += cnt
		totals["total_voids"] += grand_total
	elif row.status == "Returned":
		abs_after_discount = abs(subtotal - discount)
		abs_grand_total = abs(grand_total)
		abs_hpp = abs(hpp)
		totals["return_count"] += cnt
		totals["ret_after_discount"] += abs_after_discount
		totals["ret_grand_total"] += abs_grand_total
		totals["ret_hpp"] += abs_hpp
		if day_key:
			bucket = daily[day_key]
			bucket["total_returns"] += abs_after_discount
			bucket["net_sales_excl_tax"] -= abs_after_discount
			bucket["net_sales_incl_tax"] -= abs_grand_total
			bucket["total_hpp"] -= abs_hpp


def _build_expense_breakdown(clean_outlet: str, cat_totals: dict[str, dict]) -> list[dict]:
	if not cat_totals:
		return []
	cat_names = _fetch_outlet_label_map(
		"POS 2 Expense Category", clean_outlet, list(cat_totals.keys()), "category_name"
	)
	items = [
		{
			"category": cat_id,
			"category_name": cat_names.get(cat_id, cat_id),
			"count": data["count"],
			"total_amount": _money(data["amount"]),
			"_sort": data["amount"],
		}
		for cat_id, data in cat_totals.items()
	]
	items.sort(key=lambda row: (-row["_sort"], row["category_name"]))
	for item in items:
		item.pop("_sort", None)
	return items


def _build_daily_series(
	parsed_from: date,
	parsed_to: date,
	daily: dict[str, dict],
	*,
	include_expenses: bool,
) -> list[dict]:
	span_days = (parsed_to - parsed_from).days + 1
	if span_days <= _FULL_SERIES_MAX_DAYS:
		keys = [(parsed_from + timedelta(days=offset)).isoformat() for offset in range(span_days)]
	else:
		keys = sorted(daily.keys())

	series = []
	for day_key in keys:
		bucket = daily.get(day_key) or _empty_daily_bucket()
		net_excl = bucket["net_sales_excl_tax"]
		hpp = bucket["total_hpp"]
		gross_profit = net_excl - hpp
		expenses = bucket["expenses"]
		applied = expenses if include_expenses else _ZERO
		series.append(
			{
				"date": day_key,
				"order_count": bucket["order_count"],
				"net_sales_excl_tax": _money(net_excl),
				"net_sales_incl_tax": _money(bucket["net_sales_incl_tax"]),
				"total_hpp": _money(hpp),
				"gross_profit": _money(gross_profit),
				"expenses": _money(expenses),
				"net_profit": _money(gross_profit - applied),
			}
		)
	return series


def _iter_month_keys(parsed_from: date, parsed_to: date) -> list[str]:
	keys = []
	y, m = parsed_from.year, parsed_from.month
	end_y, end_m = parsed_to.year, parsed_to.month
	while (y, m) <= (end_y, end_m):
		keys.append(f"{y:04d}-{m:02d}")
		if m == 12:
			y += 1
			m = 1
		else:
			m += 1
		if len(keys) >= 24:
			break
	return keys


def _build_monthly_series(
	parsed_from: date,
	parsed_to: date,
	daily: dict[str, dict],
	monthly_exp_cats: dict[str, dict[str, Decimal]],
	*,
	include_expenses: bool,
) -> list[dict]:
	month_names = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")
	by_month: dict[str, dict] = defaultdict(_empty_daily_bucket)
	for day_key, bucket in daily.items():
		mk = day_key[:7]
		mb = by_month[mk]
		mb["order_count"] += bucket["order_count"]
		mb["gross_sales"] += bucket["gross_sales"]
		mb["total_discounts"] += bucket["total_discounts"]
		mb["total_returns"] += bucket["total_returns"]
		mb["net_sales_excl_tax"] += bucket["net_sales_excl_tax"]
		mb["net_sales_incl_tax"] += bucket["net_sales_incl_tax"]
		mb["total_hpp"] += bucket["total_hpp"]
		mb["expenses"] += bucket["expenses"]

	keys = _iter_month_keys(parsed_from, parsed_to)
	if not keys:
		keys = sorted(by_month.keys())

	series = []
	for mk in keys:
		mb = by_month.get(mk) or _empty_daily_bucket()
		net_excl = mb["net_sales_excl_tax"]
		hpp = mb["total_hpp"]
		gross_profit = net_excl - hpp
		expenses = mb["expenses"]
		applied = expenses if include_expenses else _ZERO
		year_str, mon_str = mk.split("-")
		label = f"{month_names[int(mon_str) - 1]} {year_str}"
		exp_cats = {
			cat_id: _money(amt)
			for cat_id, amt in (monthly_exp_cats.get(mk) or {}).items()
			if amt
		}
		series.append(
			{
				"month": mk,
				"label": label,
				"order_count": mb["order_count"],
				"gross_sales": _money(mb["gross_sales"]),
				"total_discounts": _money(mb["total_discounts"]),
				"total_returns": _money(mb["total_returns"]),
				"net_sales_excl_tax": _money(net_excl),
				"total_hpp": _money(hpp),
				"gross_profit": _money(gross_profit),
				"expenses": _money(expenses),
				"applied_expenses": _money(applied),
				"total_cost_and_expenses": _money(hpp + applied),
				"net_profit": _money(gross_profit - applied),
				"expense_by_category": exp_cats,
			}
		)
	return series


def _serialize_method_totals(rows: list[dict]) -> tuple[list[dict], Decimal]:
	total = _ZERO
	items = []
	for row in rows:
		amount = _to_decimal(row.amount)
		total += amount
		items.append(
			{
				"payment_method_name": row.payment_method_name or "",
				"payment_category": row.payment_category or "",
				"order_count": int(row.order_count or 0),
				"amount": _money(amount),
				"_sort": amount,
			}
		)
	items.sort(key=lambda row: (-row["_sort"], row["payment_method_name"]))
	for item in items:
		item.pop("_sort", None)
	return items, total


def _fetch_outstanding_payables_total(clean_outlet: str) -> Decimal:
	po_out = frappe.db.sql(
		"SELECT COALESCE(SUM(outstanding_amount), 0) FROM `tabPOS 2 Purchase Order` "
		"WHERE outlet = %s AND status IN ('Ordered', 'Completed')",
		(clean_outlet,),
	)[0][0]
	# Standalone receipts only so PO-linked receipts are never double-counted.
	rcpt_out = frappe.db.sql(
		"SELECT COALESCE(SUM(outstanding_amount), 0) FROM `tabPOS 2 Purchase Receipt` "
		"WHERE outlet = %s AND status = 'Posted' "
		"AND (purchase_order IS NULL OR purchase_order = '')",
		(clean_outlet,),
	)[0][0]
	return _to_decimal(po_out) + _to_decimal(rcpt_out)


def _build_report_workbook(
	clean_outlet: str,
	parsed_from: date,
	parsed_to: date,
	pnl: dict,
	cashflow: dict,
) -> bytes:
	wb = openpyxl.Workbook()
	outlet_name = frappe.db.get_value("POS 2 Outlet", clean_outlet, "outlet_name") or clean_outlet
	dt_start, dt_end = _datetime_bounds(parsed_from, parsed_to)

	_fill_summary_sheet(wb.active, clean_outlet, outlet_name, pnl, cashflow)
	_fill_sales_sheet(wb.create_sheet("Penjualan"), clean_outlet, dt_start, dt_end)
	_fill_items_sold_sheet(wb.create_sheet("Item Terjual"), clean_outlet, dt_start, dt_end)
	_fill_payables_sheet(wb.create_sheet("Pembelian & Hutang"), clean_outlet)
	_fill_expenses_sheet(wb.create_sheet("Pengeluaran"), clean_outlet, parsed_from, parsed_to)
	_fill_stock_ledger_sheet(wb.create_sheet("Mutasi Stok"), clean_outlet, dt_start, dt_end)

	buf = io.BytesIO()
	wb.save(buf)
	return buf.getvalue()


def _fill_summary_sheet(ws, clean_outlet: str, outlet_name: str, pnl: dict, cashflow: dict) -> None:
	ws.title = "Ringkasan"
	ws.append([_safe_xlsx_text("Metrik"), _safe_xlsx_text("Nilai")])
	_style_header_row(ws, 1, 2)

	rows = [
		("Kode Outlet", _safe_xlsx_text(clean_outlet), None),
		("Nama Outlet", _safe_xlsx_text(outlet_name), None),
		("Tanggal Mulai", _safe_xlsx_text(pnl["date_from"]), None),
		("Tanggal Berakhir", _safe_xlsx_text(pnl["date_to"]), None),
		("Sertakan Pengeluaran", "Ya" if pnl["include_expenses"] else "Tidak", None),
		("Jumlah Order Paid", pnl["order_count"], "#,##0"),
		("Jumlah Void", pnl["void_count"], "#,##0"),
		("Jumlah Retur", pnl["return_count"], "#,##0"),
		("Penjualan Kotor", pnl["gross_sales"], "#,##0"),
		("Total Diskon", pnl["total_discounts"], "#,##0"),
		("Service Charge", pnl["total_service_charge"], "#,##0"),
		("Pajak", pnl["total_tax"], "#,##0"),
		("Pembulatan", pnl["total_rounding"], "#,##0"),
		("Total Void", pnl["total_voids"], "#,##0"),
		("Total Retur", pnl["total_returns"], "#,##0"),
		("Penjualan Bersih (excl. Pajak)", pnl["net_sales_excl_tax"], "#,##0"),
		("Penjualan Bersih (incl. Pajak)", pnl["net_sales_incl_tax"], "#,##0"),
		("Total HPP", pnl["total_hpp"], "#,##0"),
		("Laba Kotor", pnl["gross_profit"], "#,##0"),
		("Margin Kotor (%)", pnl["gross_margin_pct"], "0.00"),
		("Total Pengeluaran", pnl["total_expenses"], "#,##0"),
		("Pengeluaran Diterapkan", pnl["applied_expenses"], "#,##0"),
		("Laba Bersih", pnl["net_profit"], "#,##0"),
		("Margin Bersih (%)", pnl["net_margin_pct"], "0.00"),
		("Kas Masuk Total", cashflow["cash_in_total"], "#,##0"),
		("Kas Keluar Retur", cashflow["cash_out_returns"], "#,##0"),
		("Kas Keluar Pembelian", cashflow["cash_out_purchases"], "#,##0"),
		("Kas Keluar Pengeluaran", cashflow["cash_out_expenses"], "#,##0"),
		("Kas Keluar Total", cashflow["cash_out_total"], "#,##0"),
		("Arus Kas Bersih", cashflow["net_cashflow"], "#,##0"),
		("Hutang Belum Lunas", cashflow["total_outstanding_payables"], "#,##0"),
	]
	for idx, (label, value, num_fmt) in enumerate(rows, start=2):
		ws.append([_safe_xlsx_text(label), value])
		if num_fmt:
			ws.cell(idx, 2).number_format = num_fmt
	ws.freeze_panes = "A2"
	_autosize_columns(ws)


def _fill_sales_sheet(ws, clean_outlet: str, dt_start: str, dt_end: str) -> None:
	headers = [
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
		"Total HPP",
		"Laba Kotor",
		"Catatan",
		"Alasan Void",
		"Alasan Retur",
	]
	rows = frappe.db.sql(
		"SELECT name, order_no, order_datetime, status, is_return, return_against, cashier, "
		"buyer_name, customer, payment_method_name, payment_category, subtotal, discount_amount, "
		"service_charge_amount, tax_amount, rounding_adjustment, grand_total, total_hpp, "
		"gross_profit, order_note, void_reason, return_reason "
		"FROM `tabPOS 2 Order` "
		"WHERE outlet = %s AND order_datetime >= %s AND order_datetime <= %s "
		"ORDER BY order_datetime DESC, creation DESC, name DESC LIMIT %s",
		(clean_outlet, dt_start, dt_end, _EXPORT_LIMIT),
		as_dict=True,
	)
	customer_names = _fetch_outlet_label_map(
		"POS 2 Customer", clean_outlet, [r.customer for r in rows], "customer_name"
	)
	user_names = _fetch_user_full_names([r.cashier for r in rows])
	data_rows = [
		[
			_safe_xlsx_text(r.order_no or r.name),
			_safe_xlsx_text(str(r.order_datetime) if r.order_datetime else ""),
			_safe_xlsx_text(r.status),
			"Ya" if cint(r.is_return) else "Tidak",
			_safe_xlsx_text(r.return_against or ""),
			_safe_xlsx_text(user_names.get(r.cashier, r.cashier) if r.cashier else ""),
			_safe_xlsx_text(r.buyer_name or ""),
			_safe_xlsx_text(customer_names.get(r.customer, "") if r.customer else ""),
			_safe_xlsx_text(r.payment_method_name or ""),
			_safe_xlsx_text(r.payment_category or ""),
			_money(_to_decimal(r.subtotal)),
			_money(_to_decimal(r.discount_amount)),
			_money(_to_decimal(r.service_charge_amount)),
			_money(_to_decimal(r.tax_amount)),
			_money(_to_decimal(r.rounding_adjustment)),
			_money(_to_decimal(r.grand_total)),
			_money(_to_decimal(r.total_hpp)),
			_money(_to_decimal(r.gross_profit)),
			_safe_xlsx_text(r.order_note or ""),
			_safe_xlsx_text(r.void_reason or ""),
			_safe_xlsx_text(r.return_reason or ""),
		]
		for r in rows
	]
	_write_table_sheet(ws, headers, data_rows, money_cols=range(11, 19))


def _fill_items_sold_sheet(ws, clean_outlet: str, dt_start: str, dt_end: str) -> None:
	headers = [
		"Tipe",
		"Kode Item",
		"Nama Item",
		"Qty Bersih",
		"Penjualan Kotor",
		"Diskon Baris",
		"Penjualan Bersih",
		"Total HPP",
		"Laba Kotor",
	]
	rows = frappe.db.sql(
		"SELECT oi.is_package, COALESCE(oi.product, '') AS product, "
		"COALESCE(oi.package, '') AS package, "
		"COALESCE(oi.item_name_snapshot, '') AS item_name_snapshot, "
		"COALESCE(SUM(oi.qty), 0) AS net_qty, "
		"COALESCE(SUM(oi.line_total), 0) AS gross_sales, "
		"COALESCE(SUM(oi.line_discount), 0) AS line_discount, "
		"COALESCE(SUM(oi.total_hpp), 0) AS total_hpp "
		"FROM `tabPOS 2 Order Item` oi "
		"INNER JOIN `tabPOS 2 Order` o ON o.name = oi.parent "
		"WHERE o.outlet = %s "
		"AND ((o.status = 'Paid' AND o.is_return = 0) OR o.status = 'Returned') "
		"AND o.order_datetime >= %s AND o.order_datetime <= %s "
		"AND oi.parenttype = 'POS 2 Order' AND oi.parentfield = 'items' "
		"GROUP BY oi.is_package, oi.product, oi.package, oi.item_name_snapshot",
		(clean_outlet, dt_start, dt_end),
		as_dict=True,
	)
	aggregated = []
	for r in rows:
		gross = _to_decimal(r.gross_sales)
		disc = _to_decimal(r.line_discount)
		net_rev = gross - disc
		hpp = _to_decimal(r.total_hpp)
		is_pkg = bool(cint(r.is_package))
		item_code = r.package if is_pkg else r.product
		aggregated.append(
			(
				net_rev,
				r.item_name_snapshot or item_code,
				[
					"Paket" if is_pkg else "Produk",
					_safe_xlsx_text(item_code),
					_safe_xlsx_text(r.item_name_snapshot or item_code),
					float(_to_decimal(r.net_qty)),
					_money(gross),
					_money(disc),
					_money(net_rev),
					_money(hpp),
					_money(net_rev - hpp),
				],
			)
		)
	aggregated.sort(key=lambda entry: (-entry[0], entry[1]))
	_write_table_sheet(ws, headers, [entry[2] for entry in aggregated], money_cols=range(5, 10))


def _fill_payables_sheet(ws, clean_outlet: str) -> None:
	headers = [
		"Jenis Dokumen",
		"No Dokumen",
		"Tanggal",
		"Supplier",
		"Status",
		"Status Bayar",
		"Total",
		"Dibayar",
		"Sisa Hutang",
		"Pesanan HQ?",
	]
	po_rows = frappe.db.sql(
		"SELECT po_no AS doc_no, order_date AS doc_date, supplier, status, payment_status, "
		"grand_total, paid_amount, outstanding_amount, is_hq_order "
		"FROM `tabPOS 2 Purchase Order` "
		"WHERE outlet = %s AND status IN ('Ordered', 'Completed')",
		(clean_outlet,),
		as_dict=True,
	)
	# Standalone receipts only so PO-linked receipts are never double-counted.
	rcpt_rows = frappe.db.sql(
		"SELECT receipt_no AS doc_no, receipt_date AS doc_date, supplier, status, payment_status, "
		"grand_total, paid_amount, outstanding_amount, 0 AS is_hq_order "
		"FROM `tabPOS 2 Purchase Receipt` "
		"WHERE outlet = %s AND status = 'Posted' "
		"AND (purchase_order IS NULL OR purchase_order = '')",
		(clean_outlet,),
		as_dict=True,
	)
	combined = [("PO", r) for r in po_rows] + [("Penerimaan Langsung", r) for r in rcpt_rows]
	combined.sort(key=lambda pair: (str(pair[1].doc_date or ""), pair[1].doc_no or ""), reverse=True)
	supplier_names = _fetch_outlet_label_map(
		"POS 2 Supplier", clean_outlet, [r.supplier for _, r in combined], "supplier_name"
	)
	data_rows = [
		[
			doc_type,
			_safe_xlsx_text(r.doc_no or ""),
			_safe_xlsx_text(str(r.doc_date) if r.doc_date else ""),
			_safe_xlsx_text(supplier_names.get(r.supplier, r.supplier)),
			_safe_xlsx_text(r.status or ""),
			_safe_xlsx_text(r.payment_status or ""),
			_money(_to_decimal(r.grand_total)),
			_money(_to_decimal(r.paid_amount)),
			_money(_to_decimal(r.outstanding_amount)),
			"Ya" if cint(r.is_hq_order) else "Tidak",
		]
		for doc_type, r in combined
	]
	_write_table_sheet(ws, headers, data_rows, money_cols=range(7, 10))


def _fill_expenses_sheet(ws, clean_outlet: str, parsed_from: date, parsed_to: date) -> None:
	headers = [
		"No Pengeluaran",
		"Tanggal",
		"Kategori",
		"Deskripsi",
		"Nominal",
		"Metode Pembayaran",
		"Dibuat Oleh",
	]
	rows = frappe.db.sql(
		"SELECT expense_no, expense_date, category, description, amount, payment_method_name, created_by "
		"FROM `tabPOS 2 Expense` "
		"WHERE outlet = %s AND expense_date >= %s AND expense_date <= %s "
		"ORDER BY expense_date DESC, creation DESC, name DESC LIMIT %s",
		(clean_outlet, parsed_from, parsed_to, _EXPORT_LIMIT),
		as_dict=True,
	)
	cat_names = _fetch_outlet_label_map(
		"POS 2 Expense Category", clean_outlet, [r.category for r in rows], "category_name"
	)
	user_names = _fetch_user_full_names([r.created_by for r in rows])
	data_rows = [
		[
			_safe_xlsx_text(r.expense_no or ""),
			_safe_xlsx_text(str(r.expense_date) if r.expense_date else ""),
			_safe_xlsx_text(cat_names.get(r.category, r.category)),
			_safe_xlsx_text(r.description or ""),
			_money(_to_decimal(r.amount)),
			_safe_xlsx_text(r.payment_method_name or ""),
			_safe_xlsx_text(user_names.get(r.created_by, r.created_by) if r.created_by else ""),
		]
		for r in rows
	]
	_write_table_sheet(ws, headers, data_rows, money_cols=(5,))


def _fill_stock_ledger_sheet(ws, clean_outlet: str, dt_start: str, dt_end: str) -> None:
	headers = [
		"Waktu Posting",
		"Produk",
		"Jenis Voucher",
		"No Voucher",
		"Perubahan Qty",
		"Saldo Akhir",
		"Biaya Satuan",
		"HPP Akhir",
		"Catatan",
		"Dibuat Oleh",
	]
	rows = frappe.db.sql(
		"SELECT posting_datetime, product, voucher_type, voucher_no, qty_change, "
		"balance_after, unit_cost, hpp_after, notes, created_by "
		"FROM `tabPOS 2 Stock Ledger` "
		"WHERE outlet = %s AND posting_datetime >= %s AND posting_datetime <= %s "
		"ORDER BY posting_datetime DESC, creation DESC, name DESC LIMIT %s",
		(clean_outlet, dt_start, dt_end, _EXPORT_LIMIT),
		as_dict=True,
	)
	product_names = _fetch_outlet_label_map(
		"POS 2 Product", clean_outlet, [r.product for r in rows], "product_name"
	)
	user_names = _fetch_user_full_names([r.created_by for r in rows])
	data_rows = [
		[
			_safe_xlsx_text(str(r.posting_datetime) if r.posting_datetime else ""),
			_safe_xlsx_text(product_names.get(r.product, r.product)),
			_safe_xlsx_text(r.voucher_type or ""),
			_safe_xlsx_text(r.voucher_no or ""),
			float(_to_decimal(r.qty_change)),
			float(_to_decimal(r.balance_after)),
			_money(_to_decimal(r.unit_cost)),
			_money(_to_decimal(r.hpp_after)),
			_safe_xlsx_text(r.notes or ""),
			_safe_xlsx_text(user_names.get(r.created_by, r.created_by) if r.created_by else ""),
		]
		for r in rows
	]
	_write_table_sheet(ws, headers, data_rows, money_cols=(7, 8))


def _write_table_sheet(ws, headers: list[str], data_rows: list[list], *, money_cols=()) -> None:
	ws.append([_safe_xlsx_text(h) for h in headers])
	_style_header_row(ws, 1, len(headers))
	for row_idx, values in enumerate(data_rows, start=2):
		ws.append(values)
		for col_idx in money_cols:
			ws.cell(row_idx, col_idx).number_format = "#,##0"
	ws.freeze_panes = "A2"
	_autosize_columns(ws)


def _safe_xlsx_text(value):
	return escape_spreadsheet_cell(value)


def _style_header_row(ws, row_idx: int, col_count: int) -> None:
	for col_idx in range(1, col_count + 1):
		cell = ws.cell(row_idx, col_idx)
		cell.font = _HEADER_FONT
		cell.fill = _HEADER_FILL
		cell.border = _HEADER_BORDER


def _autosize_columns(ws) -> None:
	for col_idx in range(1, ws.max_column + 1):
		max_len = 0
		for row_idx in range(1, ws.max_row + 1):
			val = ws.cell(row_idx, col_idx).value
			if val is None:
				continue
			max_len = max(max_len, len(str(val)))
		ws.column_dimensions[get_column_letter(col_idx)].width = min(48, max(12, max_len + 3))


def _serialize_expense_row(row, category_names: dict[str, str], user_names: dict[str, str]) -> dict:
	data = {field: row.get(field) for field in EXPENSE_FIELDS}
	data["expense_no"] = data["expense_no"] or ""
	data["description"] = data["description"] or ""
	data["payment_method_name"] = data["payment_method_name"] or ""
	data["proof_file"] = data["proof_file"] or None
	data["amount"] = _money(_to_decimal(data["amount"]))
	data["category_name"] = category_names.get(data["category"], data["category"])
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


def _lock_outlet(clean_outlet: str) -> None:
	locked = frappe.db.sql(
		"SELECT name FROM `tabPOS 2 Outlet` WHERE name = %s FOR UPDATE",
		(clean_outlet,),
	)
	if not locked:
		frappe.throw(f"Outlet '{clean_outlet}' tidak ditemukan.", frappe.DoesNotExistError)


def _lock_scoped_expense(clean_outlet: str, name: str):
	cols_sql = ", ".join(f"`{field}`" for field in EXPENSE_FIELDS)
	# Fetch full row under FOR UPDATE so edits never read a stale REPEATABLE READ snapshot.
	rows = frappe.db.sql(
		f"SELECT {cols_sql} FROM `tabPOS 2 Expense` WHERE name = %s FOR UPDATE",
		(name,),
		as_dict=True,
	)
	if not rows:
		frappe.throw(f"Pengeluaran '{name}' tidak ditemukan.", frappe.DoesNotExistError)
	row = rows[0]
	if row.outlet != clean_outlet:
		frappe.throw(f"Pengeluaran '{row.name}' bukan milik outlet {clean_outlet}.", frappe.PermissionError)
	return row


def _require_outlet_category(
	clean_outlet: str, category: str, *, current_category: str | None = None
) -> dict:
	row = frappe.db.get_value(
		"POS 2 Expense Category", category, ["name", "outlet", "is_active"], as_dict=True
	)
	if not row:
		frappe.throw(f"Kategori pengeluaran '{category}' tidak ditemukan.", frappe.DoesNotExistError)
	if row.outlet != clean_outlet:
		frappe.throw(
			f"Kategori pengeluaran '{row.name}' bukan milik outlet {clean_outlet}.",
			frappe.PermissionError,
		)
	if not cint(row.is_active) and row.name != current_category:
		frappe.throw(
			f"Kategori pengeluaran '{row.name}' sudah tidak aktif.",
			frappe.ValidationError,
		)
	return row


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


def _cleanup_expense_proof_files(
	doc_name: str, file_url: str | None = None, *, outlet: str, delete_unshared: bool
) -> None:
	if file_url:
		rows = frappe.db.sql(
			"SELECT name, file_url FROM `tabFile` "
			"WHERE attached_to_doctype = 'POS 2 Expense' AND attached_to_name = %s "
			"AND file_url = %s AND is_private = 1 FOR UPDATE",
			(doc_name, file_url),
			as_dict=True,
		)
	else:
		rows = frappe.db.sql(
			"SELECT name, file_url FROM `tabFile` "
			"WHERE attached_to_doctype = 'POS 2 Expense' AND attached_to_name = %s "
			"AND is_private = 1 FOR UPDATE",
			(doc_name,),
			as_dict=True,
		)
	for row in rows:
		ref = _find_other_proof_reference(row.file_url, doc_name, outlet)
		if ref:
			ref_dt, ref_dn = ref
			frappe.db.set_value(
				"File",
				row.name,
				{"attached_to_doctype": ref_dt, "attached_to_name": ref_dn},
				update_modified=False,
			)
			continue
		if delete_unshared:
			frappe.delete_doc("File", row.name, ignore_permissions=True, force=True)


def _find_other_proof_reference(file_url: str, expense_name: str, outlet: str) -> tuple[str, str] | None:
	if not file_url:
		return None
	other_expense = frappe.db.sql(
		"SELECT name FROM `tabPOS 2 Expense` "
		"WHERE proof_file = %s AND outlet = %s AND name != %s LIMIT 1",
		(file_url, outlet, expense_name),
	)
	if other_expense:
		return ("POS 2 Expense", other_expense[0][0])
	other_payment = frappe.db.sql(
		"SELECT name FROM `tabPOS 2 Purchase Payment` "
		"WHERE proof_file = %s AND outlet = %s LIMIT 1",
		(file_url, outlet),
	)
	if other_payment:
		return ("POS 2 Purchase Payment", other_payment[0][0])
	return None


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
	return {row.name: row.get(fieldname) or row.name for row in rows}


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


def _parse_optional_date_range(date_from: str | None, date_to: str | None) -> tuple[date | None, date | None]:
	parsed_from = _parse_optional_date(date_from, "Tanggal mulai")
	parsed_to = _parse_optional_date(date_to, "Tanggal berakhir")
	if parsed_from and parsed_to and parsed_to < parsed_from:
		frappe.throw(
			"Tanggal berakhir tidak boleh lebih awal dari tanggal mulai.",
			frappe.ValidationError,
		)
	return parsed_from, parsed_to


def _parse_required_date_range(date_from: str, date_to: str) -> tuple[date, date]:
	parsed_from = _parse_required_date(date_from, "Tanggal mulai")
	parsed_to = _parse_required_date(date_to, "Tanggal berakhir")
	if parsed_to < parsed_from:
		frappe.throw(
			"Tanggal berakhir tidak boleh lebih awal dari tanggal mulai.",
			frappe.ValidationError,
		)
	return parsed_from, parsed_to


def _parse_required_date(value: str | None, field_label: str) -> date:
	cleaned = require_str(value, field_label)
	return _parse_iso_date(cleaned, field_label)


def _parse_optional_date(value: str | None, field_label: str) -> date | None:
	cleaned = optional_str(value, field_label)
	if not cleaned:
		return None
	return _parse_iso_date(cleaned, field_label)


def _parse_iso_date(cleaned: str, field_label: str) -> date:
	if not _ISO_DATE_RE.fullmatch(cleaned):
		frappe.throw(f"{field_label} harus berformat YYYY-MM-DD.", frappe.ValidationError)
	try:
		parsed = date.fromisoformat(cleaned)
	except ValueError:
		frappe.throw(f"{field_label} tidak valid.", frappe.ValidationError)
	if parsed == _MIN_DATE:
		frappe.throw(f"{field_label} tidak valid.", frappe.ValidationError)
	return parsed


def _datetime_bounds(parsed_from: date, parsed_to: date) -> tuple[str, str]:
	# Inclusive microsecond upper bound avoids date.max overflow on 9999-12-31.
	return f"{parsed_from.isoformat()} 00:00:00", f"{parsed_to.isoformat()} 23:59:59.999999"


def _escape_like(value: str) -> str:
	return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _parse_positive_amount(value, label: str) -> Decimal:
	parse_float(value, label)
	raw = value.strip() if isinstance(value, str) else value
	raw_dec = _to_decimal(raw, label)
	if raw_dec <= _ZERO:
		frappe.throw(f"{label} harus lebih besar dari 0.", frappe.ValidationError)
	if raw_dec > _MAX_DB_DECIMAL:
		frappe.throw(f"{label} melebihi batas maksimum penyimpanan yang diizinkan.", frappe.ValidationError)
	quantized = raw_dec.quantize(_CENT, rounding=ROUND_HALF_UP)
	if quantized <= _ZERO:
		frappe.throw(f"{label} harus lebih besar dari 0.", frappe.ValidationError)
	if quantized > _MAX_DB_DECIMAL:
		frappe.throw(f"{label} melebihi batas maksimum penyimpanan yang diizinkan.", frappe.ValidationError)
	return quantized


def _margin_pct(profit: Decimal, net_sales_excl: Decimal) -> float:
	if net_sales_excl <= _ZERO:
		return 0.0
	return float((profit / net_sales_excl * _HUNDRED).quantize(_CENT, rounding=ROUND_HALF_UP))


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


def _money(value: Decimal, label: str = "Nominal") -> float:
	_validate_decimal_bounds(value, label)
	try:
		return float(value.quantize(_CENT, rounding=ROUND_HALF_UP))
	except (InvalidOperation, OverflowError, ValueError):
		frappe.throw(f"{label} tidak valid atau terlalu besar.", frappe.ValidationError)
