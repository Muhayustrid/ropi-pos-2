import csv
import io
import re
from collections import defaultdict
from datetime import date as date_type
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import frappe
from frappe.utils import cint, now_datetime, nowdate

from ropi_pos_2.api.common import escape_spreadsheet_cell, parse_flag
from ropi_pos_2.api.finance import (
	_datetime_bounds,
	_fetch_outlet_label_map,
	_fetch_user_full_names,
	_margin_pct,
	_money,
	_parse_optional_date_range,
	_parse_required_date,
	_parse_required_date_range,
	_require_manager_outlet,
	_to_decimal,
	_validate_optional_outlet_doc,
	build_cashflow_summary,
	build_pnl_report,
)
from ropi_pos_2.security import ROLE_ADMIN, get_user_access

_ZERO = Decimal("0")
_ONE = Decimal("1")
# Cap below 1e12 so float64 values never round up to decimal(21,9) overflow.
_MAX_DB_DECIMAL = Decimal("999999999999")
_MIN_VALID_DATE = date_type(1, 1, 2)
_DEFAULT_LOW_STOCK_THRESHOLD = Decimal("5")
_DEFAULT_STOCK_DAYS = 29
_TOP_ITEMS_SALES_LIMIT = 20
_TOP_ITEMS_THERMAL_LIMIT = 10
_HPP_HISTORY_LIMIT = 200
_UNCATEGORIZED_LABEL = "Tanpa Kategori"
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


@frappe.whitelist(methods=["GET", "POST"])
def get_sales_report(
	outlet: str,
	date_from: str,
	date_to: str,
	include_expenses: bool | int | str = 1,
) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	parsed_from, parsed_to = _parse_required_date_range(date_from, date_to)
	include_exp = bool(parse_flag(include_expenses, "Sertakan pengeluaran"))
	return _build_sales_report_payload(clean_outlet, parsed_from, parsed_to, include_expenses=include_exp)


@frappe.whitelist(methods=["GET", "POST"])
def get_daily_thermal_summary(outlet: str, date: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	parsed_date = _parse_required_date(date, "Tanggal")
	dt_start, dt_end = _datetime_bounds(parsed_date, parsed_date)

	outlet_meta = frappe.db.get_value(
		"POS 2 Outlet",
		clean_outlet,
		["outlet_name", "address", "phone", "is_training"],
		as_dict=True,
	)
	pnl = build_pnl_report(clean_outlet, parsed_date, parsed_date, include_expenses=True)
	cashflow = build_cashflow_summary(clean_outlet, parsed_date, parsed_date)
	payment_breakdown = _merge_payment_breakdown(
		cashflow["cash_in_by_method"], cashflow["returns_by_method"]
	)
	top_items = _fetch_top_items(clean_outlet, dt_start, dt_end, limit=_TOP_ITEMS_THERMAL_LIMIT)

	return {
		"outlet": clean_outlet,
		"outlet_name": (outlet_meta.outlet_name if outlet_meta else None) or clean_outlet,
		"outlet_address": (outlet_meta.address if outlet_meta else None) or "",
		"outlet_phone": (outlet_meta.phone if outlet_meta else None) or "",
		"is_training": cint(outlet_meta.is_training) if outlet_meta else 0,
		"date": parsed_date.isoformat(),
		"printed_at": now_datetime().strftime("%Y-%m-%d %H:%M:%S"),
		"order_count": pnl["order_count"],
		"void_count": pnl["void_count"],
		"return_count": pnl["return_count"],
		"gross_sales": pnl["gross_sales"],
		"total_discounts": pnl["total_discounts"],
		"total_returns": pnl["total_returns"],
		"total_service_charge": pnl["total_service_charge"],
		"total_tax": pnl["total_tax"],
		"total_rounding": pnl["total_rounding"],
		"net_sales_excl_tax": pnl["net_sales_excl_tax"],
		"net_sales_incl_tax": pnl["net_sales_incl_tax"],
		"total_hpp": pnl["total_hpp"],
		"gross_profit": pnl["gross_profit"],
		"total_expenses": pnl["total_expenses"],
		"net_profit": pnl["net_profit"],
		"payment_methods": [
			{
				"payment_method_name": row["payment_method_name"],
				"payment_category": row["payment_category"],
				"order_count": row["order_count"],
				"gross_amount": row["gross_amount"],
				"return_amount": row["return_amount"],
				"net_amount": row["net_amount"],
			}
			for row in payment_breakdown
		],
		"top_items": [
			{"item_name": row["item_name"], "qty": row["qty"], "revenue": row["revenue"]}
			for row in top_items
		],
		"shifts": _fetch_shift_day_summary(clean_outlet, dt_start, dt_end),
	}


@frappe.whitelist(methods=["GET", "POST"])
def export_sales_csv(
	outlet: str,
	date_from: str,
	date_to: str,
	include_expenses: bool | int | str = 1,
) -> None:
	clean_outlet = _require_manager_outlet(outlet)
	parsed_from, parsed_to = _parse_required_date_range(date_from, date_to)
	include_exp = bool(parse_flag(include_expenses, "Sertakan pengeluaran"))
	report = _build_sales_report_payload(clean_outlet, parsed_from, parsed_to, include_expenses=include_exp)

	safe_outlet = _safe_filename_outlet(clean_outlet)
	csv_bytes = _build_sales_csv(report)
	frappe.local.response.update(
		{
			"filename": f"laporan-penjualan-{safe_outlet}-{parsed_from.isoformat()}-{parsed_to.isoformat()}.csv",
			"filecontent": csv_bytes,
			"type": "download",
			"content_type": "text/csv; charset=utf-8",
		}
	)


@frappe.whitelist(methods=["GET", "POST"])
def get_stock_report(
	outlet: str,
	date_from: str | None = None,
	date_to: str | None = None,
	category: str | None = None,
	tracked_only: bool | int | str = 1,
) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_category = _validate_optional_outlet_doc(clean_outlet, "POS 2 Category", category, "Kategori")
	only_tracked = bool(parse_flag(tracked_only, "Filter lacak stok"))
	parsed_from, parsed_to = _resolve_stock_date_range(date_from, date_to)
	dt_start, dt_end = _datetime_bounds(parsed_from, parsed_to)

	outlet_name = frappe.db.get_value("POS 2 Outlet", clean_outlet, "outlet_name") or clean_outlet
	items, summary = _fetch_stock_report_items(
		clean_outlet, dt_start, dt_end, category=clean_category, tracked_only=only_tracked
	)
	category_valuation = _fetch_category_valuation(
		clean_outlet, category=clean_category, tracked_only=only_tracked
	)
	hpp_changes = _fetch_hpp_changes(clean_outlet, dt_start, dt_end, category=clean_category)

	return {
		"outlet": clean_outlet,
		"outlet_name": outlet_name,
		"date_from": parsed_from.isoformat(),
		"date_to": parsed_to.isoformat(),
		"category": clean_category,
		"tracked_only": 1 if only_tracked else 0,
		"summary": summary,
		"items": items,
		"category_valuation": category_valuation,
		"hpp_changes": hpp_changes,
	}


@frappe.whitelist(methods=["GET", "POST"])
def get_multi_outlet_summary(
	date_from: str,
	date_to: str,
	include_training: bool | int | str = 0,
	include_expenses: bool | int | str = 1,
) -> dict:
	access = _require_admin_access()
	parsed_from, parsed_to = _parse_required_date_range(date_from, date_to)
	include_tr = bool(parse_flag(include_training, "Sertakan outlet training"))
	include_exp = bool(parse_flag(include_expenses, "Sertakan pengeluaran"))
	outlet_rows = _fetch_scoped_outlets(access, include_training=include_tr)

	if not outlet_rows:
		return {
			"date_from": parsed_from.isoformat(),
			"date_to": parsed_to.isoformat(),
			"include_training": 1 if include_tr else 0,
			"include_expenses": 1 if include_exp else 0,
			"all_outlets": 1 if access["all_outlets"] else 0,
			"totals": _serialize_totals_payload([], _build_empty_totals(), include_expenses=include_exp),
			"outlets": [],
		}

	dt_start, dt_end = _datetime_bounds(parsed_from, parsed_to)
	batches = _fetch_multi_outlet_batches(
		[row.name for row in outlet_rows], parsed_from, parsed_to, dt_start, dt_end
	)
	outlets_payload, aggregate_raw = _aggregate_multi_outlet_rows(
		outlet_rows, batches, include_expenses=include_exp
	)
	return {
		"date_from": parsed_from.isoformat(),
		"date_to": parsed_to.isoformat(),
		"include_training": 1 if include_tr else 0,
		"include_expenses": 1 if include_exp else 0,
		"all_outlets": 1 if access["all_outlets"] else 0,
		"totals": _serialize_totals_payload(
			outlet_rows, aggregate_raw, include_expenses=include_exp
		),
		"outlets": outlets_payload,
	}


def _build_sales_report_payload(
	clean_outlet: str,
	parsed_from: date_type,
	parsed_to: date_type,
	*,
	include_expenses: bool,
) -> dict:
	dt_start, dt_end = _datetime_bounds(parsed_from, parsed_to)
	outlet_name = frappe.db.get_value("POS 2 Outlet", clean_outlet, "outlet_name") or clean_outlet
	pnl = build_pnl_report(clean_outlet, parsed_from, parsed_to, include_expenses=include_expenses)
	cashflow = build_cashflow_summary(clean_outlet, parsed_from, parsed_to)
	return {
		"outlet": clean_outlet,
		"outlet_name": outlet_name,
		"date_from": parsed_from.isoformat(),
		"date_to": parsed_to.isoformat(),
		"include_expenses": 1 if include_expenses else 0,
		"pnl": pnl,
		"cashflow": cashflow,
		"payment_breakdown": _merge_payment_breakdown(
			cashflow["cash_in_by_method"], cashflow["returns_by_method"]
		),
		"top_items": _fetch_top_items(clean_outlet, dt_start, dt_end, limit=_TOP_ITEMS_SALES_LIMIT),
		"category_breakdown": _fetch_category_breakdown(clean_outlet, dt_start, dt_end),
		"daily_series": pnl["daily_series"],
	}


def _merge_payment_breakdown(cash_in_rows: list[dict], return_rows: list[dict]) -> list[dict]:
	# Reuse cashflow's SQL-aggregated method buckets so sales & cashflow reconcile without a second scan.
	buckets: dict[tuple[str, str], dict] = {}
	for row in cash_in_rows:
		key = (row.get("payment_method_name") or "", row.get("payment_category") or "")
		bucket = buckets.setdefault(
			key,
			{"order_count": 0, "return_count": 0, "gross": _ZERO, "ret": _ZERO},
		)
		bucket["order_count"] += int(row.get("order_count") or 0)
		bucket["gross"] += _to_decimal(row.get("amount"))
	for row in return_rows:
		key = (row.get("payment_method_name") or "", row.get("payment_category") or "")
		bucket = buckets.setdefault(
			key,
			{"order_count": 0, "return_count": 0, "gross": _ZERO, "ret": _ZERO},
		)
		bucket["return_count"] += int(row.get("order_count") or 0)
		bucket["ret"] += _to_decimal(row.get("amount"))

	items = []
	for (method_name, category), data in buckets.items():
		net = data["gross"] - data["ret"]
		items.append(
			{
				"payment_method_name": method_name,
				"payment_category": category,
				"order_count": data["order_count"],
				"return_count": data["return_count"],
				"gross_amount": _money(data["gross"]),
				"return_amount": _money(data["ret"]),
				"net_amount": _money(net),
				"_sort": net,
			}
		)
	items.sort(key=lambda row: (-row["_sort"], row["payment_method_name"], row["payment_category"]))
	for item in items:
		item.pop("_sort", None)
	return items


def _fetch_top_items(clean_outlet: str, dt_start: str, dt_end: str, *, limit: int) -> list[dict]:
	rows = frappe.db.sql(
		"SELECT "
		"COALESCE(oi.is_package, 0) AS is_package, "
		"COALESCE(oi.product, '') AS product, "
		"COALESCE(oi.package, '') AS package, "
		"COALESCE(oi.item_name_snapshot, '') AS item_name, "
		"COALESCE(SUM(CASE WHEN o.status = 'Returned' THEN -ABS(oi.qty) ELSE oi.qty END), 0) AS qty, "
		"COALESCE(SUM(CASE WHEN o.status = 'Returned' "
		"THEN -ABS(COALESCE(oi.line_total, 0) - COALESCE(oi.line_discount, 0)) "
		"ELSE (COALESCE(oi.line_total, 0) - COALESCE(oi.line_discount, 0)) END), 0) AS revenue, "
		"COALESCE(SUM(CASE WHEN o.status = 'Returned' THEN -ABS(oi.total_hpp) ELSE oi.total_hpp END), 0) AS hpp "
		"FROM `tabPOS 2 Order Item` oi "
		"INNER JOIN `tabPOS 2 Order` o ON o.name = oi.parent "
		"WHERE o.outlet = %s "
		"AND ((o.status = 'Paid' AND o.is_return = 0) OR o.status = 'Returned') "
		"AND o.order_datetime >= %s AND o.order_datetime <= %s "
		"AND oi.parenttype = 'POS 2 Order' AND oi.parentfield = 'items' "
		"GROUP BY "
		"COALESCE(oi.is_package, 0), COALESCE(oi.product, ''), "
		"COALESCE(oi.package, ''), COALESCE(oi.item_name_snapshot, '') "
		"ORDER BY revenue DESC, qty DESC, item_name ASC, is_package ASC, product ASC, package ASC "
		"LIMIT %s",
		(clean_outlet, dt_start, dt_end, limit),
		as_dict=True,
	)
	items = []
	for row in rows:
		is_pkg = cint(row.is_package)
		item_code = row.package if is_pkg else row.product
		revenue = _to_decimal(row.revenue)
		hpp = _to_decimal(row.hpp)
		items.append(
			{
				"is_package": is_pkg,
				"product": row.product or None,
				"package": row.package or None,
				"item_code": item_code or "",
				"item_name": row.item_name or item_code or "",
				"qty": float(_to_decimal(row.qty)),
				"revenue": _money(revenue),
				"hpp": _money(hpp),
				"gross_profit": _money(revenue - hpp),
			}
		)
	return items


def _fetch_category_breakdown(clean_outlet: str, dt_start: str, dt_end: str) -> list[dict]:
	rows = frappe.db.sql(
		"SELECT "
		"COALESCE(c.name, '') AS category, "
		"COALESCE(NULLIF(c.category_name, ''), '') AS category_name, "
		"COALESCE(SUM(CASE WHEN o.status = 'Returned' THEN -ABS(oi.qty) ELSE oi.qty END), 0) AS qty, "
		"COALESCE(SUM(CASE WHEN o.status = 'Returned' "
		"THEN -ABS(COALESCE(oi.line_total, 0) - COALESCE(oi.line_discount, 0)) "
		"ELSE (COALESCE(oi.line_total, 0) - COALESCE(oi.line_discount, 0)) END), 0) AS revenue, "
		"COALESCE(SUM(CASE WHEN o.status = 'Returned' THEN -ABS(oi.total_hpp) ELSE oi.total_hpp END), 0) AS hpp "
		"FROM `tabPOS 2 Order Item` oi "
		"INNER JOIN `tabPOS 2 Order` o ON o.name = oi.parent "
		"LEFT JOIN `tabPOS 2 Product` p "
		"ON p.name = oi.product AND p.outlet = o.outlet AND COALESCE(oi.is_package, 0) = 0 "
		"LEFT JOIN `tabPOS 2 Package` pkg "
		"ON pkg.name = oi.package AND pkg.outlet = o.outlet AND COALESCE(oi.is_package, 0) = 1 "
		"LEFT JOIN `tabPOS 2 Category` c "
		"ON c.name = CASE WHEN COALESCE(oi.is_package, 0) = 1 THEN pkg.category ELSE p.category END "
		"AND c.outlet = o.outlet "
		"WHERE o.outlet = %s "
		"AND ((o.status = 'Paid' AND o.is_return = 0) OR o.status = 'Returned') "
		"AND o.order_datetime >= %s AND o.order_datetime <= %s "
		"AND oi.parenttype = 'POS 2 Order' AND oi.parentfield = 'items' "
		"GROUP BY COALESCE(c.name, ''), COALESCE(NULLIF(c.category_name, ''), '')",
		(clean_outlet, dt_start, dt_end),
		as_dict=True,
	)
	items = []
	for row in rows:
		revenue = _to_decimal(row.revenue)
		hpp = _to_decimal(row.hpp)
		items.append(
			{
				"category": row.category or None,
				"category_name": row.category_name or _UNCATEGORIZED_LABEL,
				"qty": float(_to_decimal(row.qty)),
				"revenue": _money(revenue),
				"hpp": _money(hpp),
				"gross_profit": _money(revenue - hpp),
				"_sort_revenue": revenue,
			}
		)
	items.sort(key=lambda row: (-row["_sort_revenue"], row["category_name"], row["category"] or ""))
	for item in items:
		item.pop("_sort_revenue", None)
	return items


def _fetch_shift_day_summary(clean_outlet: str, dt_start: str, dt_end: str) -> dict:
	row = frappe.db.sql(
		"SELECT "
		"COUNT(*) AS shift_count, "
		"SUM(CASE WHEN status = 'Open' THEN 1 ELSE 0 END) AS open_count, "
		"SUM(CASE WHEN status = 'Closed' THEN 1 ELSE 0 END) AS closed_count, "
		"COALESCE(SUM(opening_cash), 0) AS total_opening_cash, "
		"COALESCE(SUM(CASE WHEN status = 'Closed' THEN closing_cash ELSE 0 END), 0) AS total_closing_cash, "
		"COALESCE(SUM(CASE WHEN status = 'Closed' THEN cash_difference ELSE 0 END), 0) AS total_cash_difference "
		"FROM `tabPOS 2 Shift` "
		"WHERE outlet = %s "
		"AND ((opened_at >= %s AND opened_at <= %s) OR (closed_at >= %s AND closed_at <= %s))",
		(clean_outlet, dt_start, dt_end, dt_start, dt_end),
		as_dict=True,
	)[0]
	return {
		"shift_count": int(row.shift_count or 0),
		"open_count": int(row.open_count or 0),
		"closed_count": int(row.closed_count or 0),
		"total_opening_cash": _money(_to_decimal(row.total_opening_cash)),
		"total_closing_cash": _money(_to_decimal(row.total_closing_cash)),
		"total_cash_difference": _money(_to_decimal(row.total_cash_difference)),
	}


def _build_sales_csv(report: dict) -> bytes:
	buf = io.StringIO()
	writer = csv.writer(buf)
	pnl = report["pnl"]
	cashflow = report["cashflow"]

	writer.writerow(["Bagian", "Metrik", "Nilai"])
	summary_rows = [
		("Info", "Kode Outlet", _safe_csv_cell(report["outlet"])),
		("Info", "Nama Outlet", _safe_csv_cell(report["outlet_name"])),
		("Info", "Tanggal Mulai", _safe_csv_cell(report["date_from"])),
		("Info", "Tanggal Berakhir", _safe_csv_cell(report["date_to"])),
		("Info", "Sertakan Pengeluaran", "Ya" if report["include_expenses"] else "Tidak"),
		("Laba Rugi", "Jumlah Order Paid", pnl["order_count"]),
		("Laba Rugi", "Jumlah Void", pnl["void_count"]),
		("Laba Rugi", "Jumlah Retur", pnl["return_count"]),
		("Laba Rugi", "Penjualan Kotor", pnl["gross_sales"]),
		("Laba Rugi", "Total Diskon", pnl["total_discounts"]),
		("Laba Rugi", "Service Charge", pnl["total_service_charge"]),
		("Laba Rugi", "Pajak", pnl["total_tax"]),
		("Laba Rugi", "Pembulatan", pnl["total_rounding"]),
		("Laba Rugi", "Total Void", pnl["total_voids"]),
		("Laba Rugi", "Total Retur", pnl["total_returns"]),
		("Laba Rugi", "Penjualan Bersih (excl. Pajak)", pnl["net_sales_excl_tax"]),
		("Laba Rugi", "Penjualan Bersih (incl. Pajak)", pnl["net_sales_incl_tax"]),
		("Laba Rugi", "Total HPP", pnl["total_hpp"]),
		("Laba Rugi", "Laba Kotor", pnl["gross_profit"]),
		("Laba Rugi", "Margin Kotor (%)", pnl["gross_margin_pct"]),
		("Laba Rugi", "Total Pengeluaran", pnl["total_expenses"]),
		("Laba Rugi", "Pengeluaran Diterapkan", pnl["applied_expenses"]),
		("Laba Rugi", "Laba Bersih", pnl["net_profit"]),
		("Laba Rugi", "Margin Bersih (%)", pnl["net_margin_pct"]),
		("Arus Kas", "Kas Masuk Total", cashflow["cash_in_total"]),
		("Arus Kas", "Kas Keluar Retur", cashflow["cash_out_returns"]),
		("Arus Kas", "Kas Keluar Pembelian", cashflow["cash_out_purchases"]),
		("Arus Kas", "Kas Keluar Pengeluaran", cashflow["cash_out_expenses"]),
		("Arus Kas", "Kas Keluar Total", cashflow["cash_out_total"]),
		("Arus Kas", "Arus Kas Bersih", cashflow["net_cashflow"]),
		("Arus Kas", "Hutang Belum Lunas", cashflow["total_outstanding_payables"]),
	]
	for section, label, value in summary_rows:
		writer.writerow([_safe_csv_cell(section), _safe_csv_cell(label), value])

	writer.writerow([])
	writer.writerow(["Harian"])
	writer.writerow(
		[
			"Tanggal",
			"Jumlah Order",
			"Penjualan Bersih (excl. Pajak)",
			"Penjualan Bersih (incl. Pajak)",
			"Total HPP",
			"Laba Kotor",
			"Pengeluaran",
			"Laba Bersih",
		]
	)
	for row in report["daily_series"]:
		writer.writerow(
			[
				_safe_csv_cell(row["date"]),
				row["order_count"],
				row["net_sales_excl_tax"],
				row["net_sales_incl_tax"],
				row["total_hpp"],
				row["gross_profit"],
				row["expenses"],
				row["net_profit"],
			]
		)

	writer.writerow([])
	writer.writerow(["Metode Pembayaran"])
	writer.writerow(
		["Metode Pembayaran", "Kategori Bayar", "Jumlah Order", "Jumlah Retur", "Bruto", "Retur", "Bersih"]
	)
	for row in report["payment_breakdown"]:
		writer.writerow(
			[
				_safe_csv_cell(row["payment_method_name"]),
				_safe_csv_cell(row["payment_category"]),
				row["order_count"],
				row["return_count"],
				row["gross_amount"],
				row["return_amount"],
				row["net_amount"],
			]
		)

	writer.writerow([])
	writer.writerow(["Top Item"])
	writer.writerow(
		[
			"Tipe",
			"Kode Item",
			"Nama Item",
			"Qty Bersih",
			"Penjualan Item (sebelum Diskon Order)",
			"Total HPP",
			"Laba Kotor",
		]
	)
	for row in report["top_items"]:
		writer.writerow(
			[
				"Paket" if row["is_package"] else "Produk",
				_safe_csv_cell(row["item_code"]),
				_safe_csv_cell(row["item_name"]),
				row["qty"],
				row["revenue"],
				row["hpp"],
				row["gross_profit"],
			]
		)

	writer.writerow([])
	writer.writerow(["Kategori"])
	writer.writerow(
		["Kategori", "Qty Bersih", "Penjualan Item (sebelum Diskon Order)", "Total HPP", "Laba Kotor"]
	)
	for row in report["category_breakdown"]:
		writer.writerow(
			[
				_safe_csv_cell(row["category_name"]),
				row["qty"],
				row["revenue"],
				row["hpp"],
				row["gross_profit"],
			]
		)

	return buf.getvalue().encode("utf-8-sig")


def _resolve_stock_date_range(date_from: str | None, date_to: str | None) -> tuple[date_type, date_type]:
	parsed_from, parsed_to = _parse_optional_date_range(date_from, date_to)
	today_date = date_type.fromisoformat(nowdate())
	if parsed_from and parsed_to:
		return parsed_from, parsed_to
	if parsed_from and not parsed_to:
		return parsed_from, max(parsed_from, today_date)
	if parsed_to and not parsed_from:
		if parsed_to.toordinal() <= _DEFAULT_STOCK_DAYS + 1:
			return _MIN_VALID_DATE, parsed_to
		return max(_MIN_VALID_DATE, parsed_to - timedelta(days=_DEFAULT_STOCK_DAYS)), parsed_to
	return today_date - timedelta(days=_DEFAULT_STOCK_DAYS), today_date


def _fetch_stock_report_items(
	clean_outlet: str,
	dt_start: str,
	dt_end: str,
	*,
	category: str | None,
	tracked_only: bool,
) -> tuple[list[dict], dict]:
	conditions = ["p.outlet = %s"]
	params: list = [clean_outlet, dt_start, dt_end, clean_outlet]
	if tracked_only:
		conditions.append("p.track_stock = 1")
	if category:
		conditions.append("p.category = %s")
		params.append(category)

	rows = frappe.db.sql(
		"SELECT "
		"p.name, p.product_name, "
		"COALESCE(p.sku, '') AS sku, "
		"COALESCE(p.barcode, '') AS barcode, "
		"p.category, "
		"COALESCE(NULLIF(c.category_name, ''), '') AS category_name, "
		"p.unit, "
		"COALESCE(u.unit_name, '') AS unit_name, "
		"COALESCE(p.price, 0) AS price, "
		"COALESCE(p.hpp, 0) AS hpp, "
		"COALESCE(p.track_stock, 0) AS track_stock, "
		"COALESCE(p.current_stock, 0) AS current_stock, "
		"COALESCE(p.is_active, 0) AS is_active, "
		"COALESCE(sl.qty_in, 0) AS qty_in, "
		"COALESCE(sl.qty_out, 0) AS qty_out "
		"FROM `tabPOS 2 Product` p "
		"LEFT JOIN `tabPOS 2 Category` c ON c.name = p.category AND c.outlet = p.outlet "
		"LEFT JOIN `tabPOS 2 Unit` u ON u.name = p.unit AND u.outlet = p.outlet "
		"LEFT JOIN ("
		"  SELECT product, "
		"    COALESCE(SUM(CASE WHEN qty_change > 0 THEN qty_change ELSE 0 END), 0) AS qty_in, "
		"    COALESCE(SUM(CASE WHEN qty_change < 0 THEN ABS(qty_change) ELSE 0 END), 0) AS qty_out "
		"  FROM `tabPOS 2 Stock Ledger` "
		"  WHERE outlet = %s AND posting_datetime >= %s AND posting_datetime <= %s "
		"  GROUP BY product"
		") sl ON sl.product = p.name "
		f"WHERE {' AND '.join(conditions)} "
		"ORDER BY p.sort_order ASC, p.product_name ASC, p.name ASC",
		tuple(params),
		as_dict=True,
	)

	items = []
	tracked_count = 0
	low_stock_count = 0
	out_of_stock_count = 0
	total_qty_on_hand = _ZERO
	total_stock_value = _ZERO
	total_qty_in = _ZERO
	total_qty_out = _ZERO

	for row in rows:
		is_tracked = bool(cint(row.track_stock))
		current_stock = _to_decimal(row.current_stock, "Stok saat ini")
		hpp = _to_decimal(row.hpp, "HPP")
		price = _to_decimal(row.price, "Harga jual")
		qty_in = _to_decimal(row.qty_in, "Qty masuk")
		qty_out = _to_decimal(row.qty_out, "Qty keluar")
		is_out_of_stock = is_tracked and current_stock <= _ZERO
		is_low_stock = is_tracked and _ZERO < current_stock <= _DEFAULT_LOW_STOCK_THRESHOLD
		# Match inventory.py:get_stock_balance valuation (tracked positive stock only, rounded to IDR).
		stock_value = _round_idr(current_stock * hpp) if (is_tracked and current_stock > _ZERO) else _ZERO

		if is_tracked:
			tracked_count += 1
			total_qty_on_hand += current_stock
			total_stock_value += stock_value
		if is_out_of_stock:
			out_of_stock_count += 1
		if is_low_stock:
			low_stock_count += 1
		total_qty_in += qty_in
		total_qty_out += qty_out

		items.append(
			{
				"name": row.name,
				"product_name": row.product_name,
				"sku": row.sku or "",
				"barcode": row.barcode or "",
				"category": row.category,
				"category_name": row.category_name or _UNCATEGORIZED_LABEL,
				"unit": row.unit,
				"unit_name": row.unit_name or None,
				"price": _money(price),
				"hpp": _money(hpp),
				"track_stock": 1 if is_tracked else 0,
				"current_stock": float(current_stock),
				"qty_in": float(qty_in),
				"qty_out": float(qty_out),
				"stock_value": float(stock_value),
				"is_out_of_stock": is_out_of_stock,
				"is_low_stock": is_low_stock,
				"is_active": cint(row.is_active),
			}
		)

	summary = {
		"sku_count": len(items),
		"tracked_count": tracked_count,
		"low_stock_count": low_stock_count,
		"out_of_stock_count": out_of_stock_count,
		"low_stock_threshold": float(_DEFAULT_LOW_STOCK_THRESHOLD),
		"total_qty_on_hand": float(total_qty_on_hand),
		"total_qty_in": float(total_qty_in),
		"total_qty_out": float(total_qty_out),
		"total_stock_value": float(total_stock_value),
	}
	return items, summary


def _fetch_category_valuation(
	clean_outlet: str, *, category: str | None, tracked_only: bool
) -> list[dict]:
	conditions = ["p.outlet = %s"]
	params: list = [clean_outlet]
	if tracked_only:
		conditions.append("p.track_stock = 1")
	if category:
		conditions.append("p.category = %s")
		params.append(category)

	rows = frappe.db.sql(
		"SELECT "
		"COALESCE(c.name, '') AS category, "
		"COALESCE(NULLIF(c.category_name, ''), '') AS category_name, "
		"COUNT(*) AS product_count, "
		"COALESCE(SUM(CASE WHEN p.track_stock = 1 THEN p.current_stock ELSE 0 END), 0) AS total_qty, "
		"COALESCE(SUM(CASE WHEN p.track_stock = 1 AND p.current_stock > 0 "
		"THEN ROUND(p.current_stock * p.hpp, 0) ELSE 0 END), 0) AS total_stock_value "
		"FROM `tabPOS 2 Product` p "
		"LEFT JOIN `tabPOS 2 Category` c ON c.name = p.category AND c.outlet = p.outlet "
		f"WHERE {' AND '.join(conditions)} "
		"GROUP BY COALESCE(c.name, ''), COALESCE(NULLIF(c.category_name, ''), '')",
		tuple(params),
		as_dict=True,
	)
	items = []
	for row in rows:
		val = _round_idr(_to_decimal(row.total_stock_value))
		items.append(
			{
				"category": row.category or None,
				"category_name": row.category_name or _UNCATEGORIZED_LABEL,
				"product_count": int(row.product_count or 0),
				"total_qty": float(_to_decimal(row.total_qty)),
				"total_stock_value": float(val),
				"_sort_val": val,
			}
		)
	items.sort(key=lambda row: (-row["_sort_val"], row["category_name"], row["category"] or ""))
	for item in items:
		item.pop("_sort_val", None)
	return items


def _fetch_hpp_changes(
	clean_outlet: str,
	dt_start: str,
	dt_end: str,
	*,
	category: str | None,
) -> list[dict]:
	join_sql = ""
	conditions = ["h.outlet = %s", "h.changed_at >= %s", "h.changed_at <= %s"]
	params: list = [clean_outlet, dt_start, dt_end]
	if category:
		join_sql = "INNER JOIN `tabPOS 2 Product` p ON p.name = h.product AND p.outlet = h.outlet "
		conditions.append("p.category = %s")
		params.append(category)
	params.append(_HPP_HISTORY_LIMIT)

	rows = frappe.db.sql(
		"SELECT h.name, h.product, h.old_hpp, h.new_hpp, h.source, "
		"h.reference_doctype, h.reference_name, h.changed_at, h.changed_by, h.notes "
		f"FROM `tabPOS 2 HPP History` h {join_sql}"
		f"WHERE {' AND '.join(conditions)} "
		"ORDER BY h.changed_at DESC, h.creation DESC, h.name DESC LIMIT %s",
		tuple(params),
		as_dict=True,
	)
	product_names = _fetch_outlet_label_map(
		"POS 2 Product", clean_outlet, [r.product for r in rows], "product_name"
	)
	user_names = _fetch_user_full_names([r.changed_by for r in rows])
	return [
		{
			"name": row.name,
			"product": row.product,
			"product_name": product_names.get(row.product, row.product),
			"old_hpp": _money(_to_decimal(row.old_hpp)),
			"new_hpp": _money(_to_decimal(row.new_hpp)),
			"source": row.source,
			"reference_doctype": row.reference_doctype or "",
			"reference_name": row.reference_name or "",
			"changed_at": row.changed_at,
			"changed_by": row.changed_by,
			"changed_by_name": user_names.get(row.changed_by, row.changed_by) if row.changed_by else None,
			"notes": row.notes or "",
		}
		for row in rows
	]


def _fetch_scoped_outlets(access: dict, *, include_training: bool) -> list[dict]:
	filters: dict = {}
	if not include_training:
		filters["is_training"] = 0
	if not access["all_outlets"]:
		if not access["outlets"]:
			return []
		filters["name"] = ["in", list(access["outlets"])]
	return frappe.get_all(
		"POS 2 Outlet",
		filters=filters,
		fields=["name", "outlet_code", "outlet_name", "is_active", "is_training"],
		order_by="outlet_name asc, name asc",
		limit=0,
	)


def _fetch_multi_outlet_batches(
	outlet_ids: list[str],
	parsed_from: date_type,
	parsed_to: date_type,
	dt_start: str,
	dt_end: str,
) -> dict:
	ph = ", ".join(["%s"] * len(outlet_ids))
	ids = tuple(outlet_ids)

	order_rows = frappe.db.sql(
		f"SELECT outlet, status, is_return, COUNT(*) AS order_count, "
		"COALESCE(SUM(subtotal), 0) AS subtotal, "
		"COALESCE(SUM(discount_amount), 0) AS discount_amount, "
		"COALESCE(SUM(grand_total), 0) AS grand_total, "
		"COALESCE(SUM(total_hpp), 0) AS total_hpp "
		f"FROM `tabPOS 2 Order` WHERE outlet IN ({ph}) "
		"AND order_datetime >= %s AND order_datetime <= %s "
		"GROUP BY outlet, status, is_return",
		(*ids, dt_start, dt_end),
		as_dict=True,
	)
	expense_rows = frappe.db.sql(
		f"SELECT outlet, COALESCE(SUM(amount), 0) AS amount "
		f"FROM `tabPOS 2 Expense` WHERE outlet IN ({ph}) "
		"AND expense_date >= %s AND expense_date <= %s GROUP BY outlet",
		(*ids, parsed_from, parsed_to),
		as_dict=True,
	)
	purchase_rows = frappe.db.sql(
		f"SELECT outlet, COALESCE(SUM(amount), 0) AS amount "
		f"FROM `tabPOS 2 Purchase Payment` WHERE outlet IN ({ph}) "
		"AND payment_date >= %s AND payment_date <= %s GROUP BY outlet",
		(*ids, parsed_from, parsed_to),
		as_dict=True,
	)
	po_payable_rows = frappe.db.sql(
		f"SELECT outlet, COALESCE(SUM(outstanding_amount), 0) AS amount "
		f"FROM `tabPOS 2 Purchase Order` WHERE outlet IN ({ph}) "
		"AND status IN ('Ordered', 'Completed') GROUP BY outlet",
		ids,
		as_dict=True,
	)
	# Standalone receipts only so PO-linked receipts are never double-counted.
	rcpt_payable_rows = frappe.db.sql(
		f"SELECT outlet, COALESCE(SUM(outstanding_amount), 0) AS amount "
		f"FROM `tabPOS 2 Purchase Receipt` WHERE outlet IN ({ph}) "
		"AND status = 'Posted' AND (purchase_order IS NULL OR purchase_order = '') "
		"GROUP BY outlet",
		ids,
		as_dict=True,
	)
	shift_rows = frappe.db.sql(
		f"SELECT outlet, COUNT(*) AS open_shift_count "
		f"FROM `tabPOS 2 Shift` WHERE outlet IN ({ph}) AND status = 'Open' GROUP BY outlet",
		ids,
		as_dict=True,
	)

	expenses_by_outlet = {r.outlet: _to_decimal(r.amount) for r in expense_rows}
	purchases_by_outlet = {r.outlet: _to_decimal(r.amount) for r in purchase_rows}
	payables_by_outlet: dict[str, Decimal] = defaultdict(lambda: _ZERO)
	for row in (*po_payable_rows, *rcpt_payable_rows):
		payables_by_outlet[row.outlet] += _to_decimal(row.amount)
	open_shifts_by_outlet = {r.outlet: int(r.open_shift_count or 0) for r in shift_rows}

	return {
		"order_rows": order_rows,
		"expenses": expenses_by_outlet,
		"purchases": purchases_by_outlet,
		"payables": payables_by_outlet,
		"open_shifts": open_shifts_by_outlet,
	}


def _aggregate_multi_outlet_rows(
	outlet_rows: list[dict],
	batches: dict,
	*,
	include_expenses: bool,
) -> tuple[list[dict], dict]:
	buckets: dict[str, dict] = {row.name: _build_empty_totals() for row in outlet_rows}
	for row in batches["order_rows"]:
		bucket = buckets.get(row.outlet)
		if bucket is None:
			continue
		cnt = int(row.order_count or 0)
		subtotal = _to_decimal(row.subtotal)
		discount = _to_decimal(row.discount_amount)
		grand_total = _to_decimal(row.grand_total)
		hpp = _to_decimal(row.total_hpp)
		if row.status == "Paid" and not cint(row.is_return):
			bucket["order_count"] += cnt
			bucket["gross_sales"] += subtotal
			bucket["total_discounts"] += discount
			bucket["paid_after_discount"] += subtotal - discount
			bucket["paid_grand_total"] += grand_total
			bucket["paid_hpp"] += hpp
		elif row.status == "Voided":
			bucket["void_count"] += cnt
		elif row.status == "Returned":
			bucket["return_count"] += cnt
			bucket["ret_after_discount"] += abs(subtotal - discount)
			bucket["ret_grand_total"] += abs(grand_total)
			bucket["ret_hpp"] += abs(hpp)

	aggregate = _build_empty_totals()
	serialized = []
	for outlet_row in outlet_rows:
		oid = outlet_row.name
		bucket = buckets[oid]
		bucket["total_expenses"] = batches["expenses"].get(oid, _ZERO)
		bucket["cash_out_purchases"] = batches["purchases"].get(oid, _ZERO)
		bucket["outstanding_payables"] = batches["payables"].get(oid, _ZERO)
		bucket["open_shift_count"] = batches["open_shifts"].get(oid, 0)
		for key, value in bucket.items():
			aggregate[key] += value

		metrics = _compute_outlet_metrics(bucket, include_expenses=include_expenses)
		serialized.append(
			{
				"outlet": oid,
				"outlet_name": outlet_row.outlet_name or oid,
				"outlet_code": outlet_row.outlet_code or oid,
				"is_active": cint(outlet_row.is_active),
				"is_training": cint(outlet_row.is_training),
				**metrics["payload"],
				"_sort_net_sales": metrics["net_sales_excl"],
			}
		)

	serialized.sort(key=lambda row: (-row["_sort_net_sales"], row["outlet_name"].lower(), row["outlet_name"]))
	for row in serialized:
		row.pop("_sort_net_sales", None)
	return serialized, aggregate


def _build_empty_totals() -> dict:
	return {
		"order_count": 0,
		"void_count": 0,
		"return_count": 0,
		"gross_sales": _ZERO,
		"total_discounts": _ZERO,
		"paid_after_discount": _ZERO,
		"paid_grand_total": _ZERO,
		"paid_hpp": _ZERO,
		"ret_after_discount": _ZERO,
		"ret_grand_total": _ZERO,
		"ret_hpp": _ZERO,
		"total_expenses": _ZERO,
		"cash_out_purchases": _ZERO,
		"outstanding_payables": _ZERO,
		"open_shift_count": 0,
	}


def _compute_outlet_metrics(bucket: dict, *, include_expenses: bool) -> dict:
	net_sales_excl = bucket["paid_after_discount"] - bucket["ret_after_discount"]
	net_sales_incl = bucket["paid_grand_total"] - bucket["ret_grand_total"]
	total_hpp = bucket["paid_hpp"] - bucket["ret_hpp"]
	gross_profit = net_sales_excl - total_hpp
	total_expenses = bucket["total_expenses"]
	applied_expenses = total_expenses if include_expenses else _ZERO
	net_profit = gross_profit - applied_expenses
	return {
		"net_sales_excl": net_sales_excl,
		"payload": {
			"order_count": bucket["order_count"],
			"void_count": bucket["void_count"],
			"return_count": bucket["return_count"],
			"gross_sales": _money(bucket["gross_sales"]),
			"total_discounts": _money(bucket["total_discounts"]),
			"total_returns": _money(bucket["ret_grand_total"]),
			"net_sales_excl_tax": _money(net_sales_excl),
			"net_sales_incl_tax": _money(net_sales_incl),
			"total_hpp": _money(total_hpp),
			"gross_profit": _money(gross_profit),
			"total_expenses": _money(total_expenses),
			"applied_expenses": _money(applied_expenses),
			"net_profit": _money(net_profit),
			"gross_margin_pct": _margin_pct(gross_profit, net_sales_excl),
			"net_margin_pct": _margin_pct(net_profit, net_sales_excl),
			"cash_out_purchases": _money(bucket["cash_out_purchases"]),
			"outstanding_payables": _money(bucket["outstanding_payables"]),
			"open_shift_count": bucket["open_shift_count"],
		},
	}


def _serialize_totals_payload(
	outlet_rows: list[dict], aggregate: dict, *, include_expenses: bool
) -> dict:
	metrics = _compute_outlet_metrics(aggregate, include_expenses=include_expenses)
	return {
		"outlet_count": len(outlet_rows),
		"active_outlet_count": sum(1 for row in outlet_rows if cint(row.is_active)),
		**metrics["payload"],
	}


def _require_admin_access() -> dict:
	access = get_user_access()
	if not access or access["role_level"] != ROLE_ADMIN:
		frappe.throw(
			"Ringkasan lintas outlet hanya diizinkan untuk Admin POS 2.",
			frappe.PermissionError,
		)
	return access


def _safe_csv_cell(value):
	if value is None:
		return ""
	# Strip control characters before formula escaping so "\x00=1+1" cannot slip through.
	if isinstance(value, str):
		value = _CONTROL_CHARS_RE.sub("", value)
	return escape_spreadsheet_cell(value)


def _safe_filename_outlet(clean_outlet: str) -> str:
	return re.sub(r"[^a-z0-9-]+", "-", clean_outlet.lower()).strip("-") or "outlet"


def _round_idr(value: Decimal, label: str = "Nominal") -> Decimal:
	if not value.is_finite() or abs(value) > _MAX_DB_DECIMAL * _MAX_DB_DECIMAL:
		frappe.throw(f"{label} melebihi batas maksimum yang diizinkan.", frappe.ValidationError)
	try:
		return value.quantize(_ONE, rounding=ROUND_HALF_UP)
	except (InvalidOperation, OverflowError, ValueError):
		frappe.throw(f"{label} tidak valid atau terlalu besar.", frappe.ValidationError)
