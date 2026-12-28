import csv
import io
from collections import defaultdict
from decimal import Decimal, InvalidOperation

import frappe
from frappe import _
from frappe.query_builder import Order
from frappe.utils import add_days, cint, flt, getdate, now_datetime, today

from ropi_pos_2.api.common import escape_spreadsheet_cell, next_document_number
from ropi_pos_2.inventory_engine import apply_stock_movements

STOCK_OUT_REASONS = (
	"Rusak",
	"Hilang",
	"Kadaluarsa",
	"Retur ke Supplier",
	"Pemakaian Sendiri",
	"Lainnya",
)
VALID_REPORT_DAYS = (7, 30)
DEFAULT_LOW_STOCK_THRESHOLD = Decimal("5")
_ZERO = Decimal("0")


def is_production_bom_enabled(outlet: str) -> bool:
	if not outlet or not frappe.db.has_column("POS 2 Outlet", "enable_production_bom"):
		return False
	return bool(cint(frappe.db.get_value("POS 2 Outlet", outlet, "enable_production_bom")))


def require_production_bom_enabled(outlet: str) -> None:
	if not is_production_bom_enabled(outlet):
		frappe.throw(
			_("Fitur Produksi / Resep BOM tidak aktif pada outlet ini."),
			frappe.ValidationError,
		)


def is_supplier_payables_enabled(outlet: str) -> bool:
	if not outlet or not frappe.db.has_column("POS 2 Outlet", "enable_supplier_payables"):
		return False
	return bool(cint(frappe.db.get_value("POS 2 Outlet", outlet, "enable_supplier_payables")))


def require_supplier_payables_enabled(outlet: str) -> None:
	if not is_supplier_payables_enabled(outlet):
		frappe.throw(
			_("Fitur Hutang / Tagihan Supplier tidak aktif pada outlet ini."),
			frappe.ValidationError,
		)


def get_active_opname_state(outlet: str, history_limit: int = 20) -> dict:
	"""Return active Draft opname (if any) and recent Posted opname history for an outlet."""
	draft_name = frappe.db.get_value(
		"POS 2 Stock Entry",
		{"outlet": outlet, "entry_type": "Adjustment", "status": "Draft"},
		"name",
		order_by="creation desc",
	)
	active_draft = _serialize_opname_doc(frappe.get_doc("POS 2 Stock Entry", draft_name)) if draft_name else None

	history_rows = frappe.get_all(
		"POS 2 Stock Entry",
		filters={"outlet": outlet, "entry_type": "Adjustment", "status": "Posted"},
		fields=["name", "entry_no", "posting_datetime", "reason", "notes", "created_by", "creation"],
		order_by="posting_datetime desc, creation desc",
		limit=max(1, min(100, cint(history_limit) or 20)),
	)
	history = _serialize_opname_history(outlet, history_rows)
	return {"active_draft": active_draft, "history": history}


def start_opname_session(outlet: str, notes: str = "") -> dict:
	"""Start a new Draft Stock Opname pre-filled with tracked products, or resume existing Draft."""
	existing_name = frappe.db.get_value(
		"POS 2 Stock Entry",
		{"outlet": outlet, "entry_type": "Adjustment", "status": "Draft"},
		"name",
		order_by="creation desc",
	)
	if existing_name:
		return {
			"resumed": True,
			"opname": _serialize_opname_doc(frappe.get_doc("POS 2 Stock Entry", existing_name)),
		}

	products = frappe.get_all(
		"POS 2 Product",
		filters={"outlet": outlet, "is_active": 1, "track_stock": 1},
		fields=["name", "product_name", "current_stock", "hpp", "component_mode"],
		order_by="sort_order asc, product_name asc, name asc",
		limit=0,
	)
	auto_comp_ids = _find_auto_component_product_ids(outlet, products)
	eligible = [p for p in products if p.name not in auto_comp_ids]
	if not eligible:
		frappe.throw(
			_("Belum ada produk aktif dengan 'Kelola Stok' untuk dilakukan Stock Opname."),
			frappe.ValidationError,
		)

	child_items = [
		{
			"product": prod.name,
			"system_qty": flt(prod.current_stock),
			"actual_qty": flt(prod.current_stock),
			"qty": 0.0,
			"unit_cost": flt(prod.hpp),
			"total_cost": 0.0,
		}
		for prod in eligible
	]
	doc = frappe.get_doc(
		{
			"doctype": "POS 2 Stock Entry",
			"outlet": outlet,
			"entry_type": "Adjustment",
			"posting_datetime": now_datetime(),
			"reason": "Stock Opname",
			"notes": (notes or "").strip(),
			"status": "Draft",
			"total_amount": 0.0,
			"created_by": frappe.session.user,
			"items": child_items,
		}
	).insert()
	return {"resumed": False, "opname": _serialize_opname_doc(doc)}


def update_opname_draft(
	outlet: str,
	name: str,
	*,
	items: list[dict] | None = None,
	notes: str | None = None,
) -> dict:
	"""Save physical stock counts and notes onto an active Draft Stock Opname."""
	doc = _load_draft_opname(outlet, name)
	if notes is not None:
		doc.notes = (notes or "").strip()

	if items is not None:
		by_product = {row.product: row for row in (doc.items or [])}
		for idx, entry in enumerate(items, start=1):
			if not isinstance(entry, dict):
				frappe.throw(_("Baris opname ke-{0} tidak valid.").format(idx), frappe.ValidationError)
			product_id = (entry.get("product") or "").strip()
			if not product_id or product_id not in by_product:
				continue
			actual = _parse_non_negative_qty(entry.get("actual_qty"), _("Stok fisik baris ke-{0}").format(idx))
			target_row = by_product[product_id]
			sys_qty = _to_dec(target_row.system_qty)
			diff = actual - sys_qty
			target_row.actual_qty = float(actual)
			target_row.qty = float(diff)
			target_row.total_cost = float(abs(diff) * _to_dec(target_row.unit_cost))

	doc.save()
	return _serialize_opname_doc(doc)


def delete_opname_draft(outlet: str, name: str) -> dict:
	doc = _load_draft_opname(outlet, name)
	frappe.delete_doc("POS 2 Stock Entry", doc.name)
	return {"deleted": True, "name": doc.name}


def finalize_opname_session(outlet: str, name: str, notes: str | None = None) -> dict:
	"""Atomically post a Draft Stock Opname against live product stock via inventory_engine."""
	doc = _load_draft_opname(outlet, name)
	posting_dt = now_datetime()

	savepoint = "pos2_finalize_opname"
	frappe.db.savepoint(savepoint)
	try:
		# Lock outlet before products to preserve global deadlock-avoidance order.
		entry_no = next_document_number("POS 2 Stock Entry", "entry_no", outlet, "OPN", getdate(posting_dt))
		product_ids = sorted({row.product for row in (doc.items or []) if row.product})
		live_state = _lock_products_for_opname(outlet, product_ids)

		movements: list[dict] = []
		total_diff_value = _ZERO
		changed_count = 0
		if notes is not None:
			doc.notes = (notes or "").strip()

		for row in doc.items or []:
			state = live_state.get(row.product)
			if not state or not state["track_stock"]:
				row.qty = 0.0
				row.total_cost = 0.0
				continue
			live_sys = state["stock"]
			actual = _parse_non_negative_qty(row.actual_qty, _("Stok fisik {0}").format(state["product_name"]))
			diff = actual - live_sys
			row.system_qty = float(live_sys)
			row.actual_qty = float(actual)
			row.qty = float(diff)
			row.unit_cost = float(state["hpp"])
			line_value = abs(diff) * state["hpp"]
			row.total_cost = float(line_value)
			if diff != _ZERO:
				changed_count += 1
				total_diff_value += line_value
				movements.append(
					{
						"product": row.product,
						"qty_change": float(diff),
						"unit_cost": float(state["hpp"]),
						"notes": doc.notes or "Stock Opname",
					}
				)

		doc.entry_no = entry_no
		doc.posting_datetime = posting_dt
		doc.status = "Posted"
		doc.total_amount = float(total_diff_value)
		doc.save()

		if movements:
			apply_stock_movements(
				outlet,
				movements,
				voucher_type="POS 2 Stock Entry",
				voucher_no=doc.name,
				posting_datetime=posting_dt,
				allow_negative=False,
				update_hpp=False,
				created_by=frappe.session.user,
			)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	result = _serialize_opname_doc(doc)
	result["changed_count"] = changed_count
	return result


def build_opname_template_csv(outlet: str, name: str) -> dict:
	"""Export active Draft Stock Opname as Excel-ready UTF-8 BOM CSV."""
	doc = _load_draft_opname(outlet, name)
	serialized = _serialize_opname_doc(doc)
	buf = io.StringIO()
	writer = csv.writer(buf)
	writer.writerow(["ID Produk", "Nama Produk", "SKU", "Barcode", "Satuan", "Stok Sistem", "Stok Fisik"])
	for item in serialized["items"]:
		writer.writerow(
			[
				escape_spreadsheet_cell(item["product"]),
				escape_spreadsheet_cell(item["product_name"]),
				escape_spreadsheet_cell(item["sku"]),
				escape_spreadsheet_cell(item["barcode"]),
				escape_spreadsheet_cell(item["unit_name"]),
				item["system_qty"],
				item["actual_qty"],
			]
		)
	filename = f"stock-opname-{outlet.lower()}-{today()}.csv"
	return {"filename": filename, "csv_content": "\ufeff" + buf.getvalue()}


def parse_and_apply_opname_csv(outlet: str, name: str, csv_text: str) -> dict:
	"""Import physical stock counts from an edited CSV template into an active Draft Stock Opname."""
	doc = _load_draft_opname(outlet, name)
	serialized = _serialize_opname_doc(doc)
	clean_text = (csv_text or "").lstrip("\ufeff").strip()
	if not clean_text:
		frappe.throw(_("Isi file template Stock Opname kosong."), frappe.ValidationError)

	first_line = clean_text.splitlines()[0]
	delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
	reader = csv.DictReader(io.StringIO(clean_text), delimiter=delimiter)
	if not reader.fieldnames:
		frappe.throw(_("Header CSV tidak ditemukan."), frappe.ValidationError)

	by_id = {item["product"].casefold(): item["product"] for item in serialized["items"]}
	by_sku = {item["sku"].casefold(): item["product"] for item in serialized["items"] if item["sku"]}
	by_barcode = {
		item["barcode"].casefold(): item["product"] for item in serialized["items"] if item["barcode"]
	}

	updates: list[dict] = []
	skipped = 0
	for raw_row in reader:
		norm_row = {(k or "").strip().casefold(): (v or "").strip() for k, v in raw_row.items()}
		raw_actual = (
			norm_row.get("stok fisik")
			or norm_row.get("stok fisik (isi di sini)")
			or norm_row.get("actual_qty")
			or norm_row.get("fisik")
		)
		if raw_actual in (None, ""):
			skipped += 1
			continue
		pid = (
			by_id.get((norm_row.get("id produk") or norm_row.get("product") or "").casefold())
			or by_sku.get((norm_row.get("sku") or "").casefold())
			or by_barcode.get((norm_row.get("barcode") or "").casefold())
		)
		if not pid:
			skipped += 1
			continue
		try:
			qty_val = _parse_non_negative_qty(raw_actual.replace(",", "."), _("Stok fisik"))
		except frappe.ValidationError:
			skipped += 1
			continue
		updates.append({"product": pid, "actual_qty": float(qty_val)})

	if not updates:
		frappe.throw(
			_("Tidak ada baris valid yang cocok dengan daftar produk Stock Opname."),
			frappe.ValidationError,
		)
	opname = update_opname_draft(outlet, name, items=updates)
	return {"updated_count": len(updates), "skipped_count": skipped, "opname": opname}


def build_stock_report(
	outlet: str,
	*,
	days: int = 7,
	low_stock_threshold: float | int = 5,
) -> dict:
	"""Build FreeKasir-style Stock Report: 3 KPIs, daily in/out series, out reasons, and stock alerts."""
	period_days = cint(days) if cint(days) in VALID_REPORT_DAYS else 7
	threshold = _parse_non_negative_qty(low_stock_threshold, _("Batas stok menipis"))
	today_date = getdate(today())
	start_date = add_days(today_date, -(period_days - 1))
	start_dt = f"{start_date.isoformat()} 00:00:00"

	products = frappe.get_all(
		"POS 2 Product",
		filters={"outlet": outlet, "is_active": 1, "track_stock": 1},
		fields=["name", "product_name", "sku", "unit", "current_stock", "hpp"],
		order_by="current_stock asc, product_name asc",
		limit=0,
	)
	unit_ids = list({p.unit for p in products if p.unit})
	unit_map = (
		{
			u.name: u.unit_name
			for u in frappe.get_all(
				"POS 2 Unit",
				filters={"outlet": outlet, "name": ["in", unit_ids]},
				fields=["name", "unit_name"],
				limit=len(unit_ids),
			)
		}
		if unit_ids
		else {}
	)

	total_current_stock = _ZERO
	total_inventory_value = _ZERO
	low_stock_products: list[dict] = []
	out_of_stock_products: list[dict] = []
	for prod in products:
		stock = _to_dec(prod.current_stock)
		hpp = _to_dec(prod.hpp)
		total_current_stock += stock
		if stock > _ZERO:
			total_inventory_value += stock * hpp
		row_payload = {
			"product": prod.name,
			"product_name": prod.product_name,
			"sku": prod.sku or "",
			"unit_name": unit_map.get(prod.unit, "") if prod.unit else "",
			"current_stock": float(stock),
			"hpp": float(hpp),
		}
		if stock <= _ZERO:
			out_of_stock_products.append(row_payload)
		elif stock <= threshold:
			low_stock_products.append(row_payload)

	ledger_table = frappe.qb.DocType("POS 2 Stock Ledger")
	ledger_rows = (
		frappe.qb.from_(ledger_table)
		.select(
			ledger_table.posting_datetime,
			ledger_table.qty_change,
			ledger_table.unit_cost,
			ledger_table.voucher_type,
		)
		.where(ledger_table.outlet == outlet)
		.where(ledger_table.posting_datetime >= start_dt)
		.orderby(ledger_table.posting_datetime, order=Order.asc)
		.run(as_dict=True)
	)

	daily_map: dict[str, dict[str, Decimal]] = {}
	ordered_dates: list = []
	for offset in range(period_days):
		d = add_days(start_date, offset)
		iso = d.isoformat()
		ordered_dates.append((iso, d.strftime("%d/%m")))
		daily_map[iso] = {"stock_in": _ZERO, "stock_out": _ZERO}

	total_stock_in = _ZERO
	total_stock_in_value = _ZERO
	total_stock_out = _ZERO
	for row in ledger_rows:
		day_key = getdate(row.posting_datetime).isoformat()
		qty = _to_dec(row.qty_change)
		cost = _to_dec(row.unit_cost)
		if qty > _ZERO:
			total_stock_in += qty
			total_stock_in_value += qty * cost
			if day_key in daily_map:
				daily_map[day_key]["stock_in"] += qty
		elif qty < _ZERO:
			abs_qty = abs(qty)
			total_stock_out += abs_qty
			if day_key in daily_map:
				daily_map[day_key]["stock_out"] += abs_qty

	daily_movements = [
		{
			"date": iso,
			"label": label,
			"stock_in": float(daily_map[iso]["stock_in"]),
			"stock_out": float(daily_map[iso]["stock_out"]),
		}
		for iso, label in ordered_dates
	]

	stock_out_by_reason = _aggregate_stock_out_reasons(outlet, start_dt)
	avg_cost = (total_stock_in_value / total_stock_in) if total_stock_in > _ZERO else _ZERO

	return {
		"outlet": outlet,
		"period_days": period_days,
		"date_from": start_date.isoformat(),
		"date_to": today_date.isoformat(),
		"low_stock_threshold": float(threshold),
		"summary": {
			"total_stock_in": float(total_stock_in),
			"total_stock_in_value": float(total_stock_in_value),
			"avg_stock_in_cost": float(avg_cost),
			"total_stock_out": float(total_stock_out),
			"total_current_stock": float(total_current_stock),
			"total_inventory_value": float(total_inventory_value),
			"tracked_product_count": len(products),
			"low_stock_count": len(low_stock_products),
			"out_of_stock_count": len(out_of_stock_products),
		},
		"daily_movements": daily_movements,
		"stock_out_by_reason": stock_out_by_reason,
		"low_stock_products": low_stock_products,
		"out_of_stock_products": out_of_stock_products,
		"reasons_catalog": list(STOCK_OUT_REASONS),
	}


def _find_auto_component_product_ids(outlet: str, products: list) -> set[str]:
	if not products or not is_production_bom_enabled(outlet):
		return set()
	auto_candidates = [p.name for p in products if (p.get("component_mode") or "Auto") == "Auto"]
	if not auto_candidates:
		return set()
	return set(
		frappe.get_all(
			"POS 2 Product Component",
			filters={"parenttype": "POS 2 Product", "parent": ["in", auto_candidates]},
			pluck="parent",
			limit=0,
		)
	)


def _aggregate_stock_out_reasons(outlet: str, start_dt: str) -> list[dict]:
	entry_rows = frappe.get_all(
		"POS 2 Stock Entry",
		filters={
			"outlet": outlet,
			"entry_type": "Stock Out",
			"status": "Posted",
			"posting_datetime": [">=", start_dt],
		},
		fields=["name", "reason"],
		limit=0,
	)
	if not entry_rows:
		return []
	reason_by_entry = {r.name: ((r.reason or "").strip() or "Lainnya") for r in entry_rows}
	item_rows = frappe.get_all(
		"POS 2 Stock Entry Item",
		filters={
			"parent": ["in", list(reason_by_entry.keys())],
			"parenttype": "POS 2 Stock Entry",
			"parentfield": "items",
		},
		fields=["parent", "qty"],
		limit=0,
	)
	totals: dict[str, dict] = defaultdict(lambda: {"qty": _ZERO, "entries": set()})
	for item in item_rows:
		reason = reason_by_entry.get(item.parent, "Lainnya")
		totals[reason]["qty"] += abs(_to_dec(item.qty))
		totals[reason]["entries"].add(item.parent)
	ranked = [
		{"reason": reason, "qty": float(data["qty"]), "count": len(data["entries"])}
		for reason, data in totals.items()
		if data["qty"] > _ZERO
	]
	ranked.sort(key=lambda r: (-r["qty"], r["reason"]))
	return ranked


def _load_draft_opname(outlet: str, name: str):
	clean_name = (name or "").strip()
	if not clean_name or not frappe.db.exists("POS 2 Stock Entry", clean_name):
		frappe.throw(_("Sesi Stock Opname tidak ditemukan."), frappe.DoesNotExistError)
	doc = frappe.get_doc("POS 2 Stock Entry", clean_name)
	if doc.outlet != outlet:
		frappe.throw(
			_("Sesi Stock Opname '{0}' bukan milik outlet {1}.").format(clean_name, outlet),
			frappe.PermissionError,
		)
	if doc.entry_type != "Adjustment" or doc.status != "Draft":
		frappe.throw(
			_("Sesi Stock Opname ini sudah selesai atau bukan berstatus Draf."),
			frappe.ValidationError,
		)
	return doc


def _lock_products_for_opname(outlet: str, product_ids: list[str]) -> dict[str, dict]:
	state: dict[str, dict] = {}
	for pid in sorted(set(product_ids)):
		rows = frappe.db.sql(
			"SELECT name, outlet, product_name, track_stock, current_stock, hpp "
			"FROM `tabPOS 2 Product` WHERE name = %s FOR UPDATE",
			(pid,),
			as_dict=True,
		)
		if not rows or rows[0].outlet != outlet:
			continue
		row = rows[0]
		state[pid] = {
			"product_name": row.product_name,
			"track_stock": bool(cint(row.track_stock)),
			"stock": _to_dec(row.current_stock),
			"hpp": _to_dec(row.hpp),
		}
	return state


def _serialize_opname_doc(doc) -> dict:
	product_ids = list({row.product for row in (doc.items or []) if row.product})
	prod_meta: dict[str, dict] = {}
	unit_ids: list[str] = []
	if product_ids:
		for p in frappe.get_all(
			"POS 2 Product",
			filters={"outlet": doc.outlet, "name": ["in", product_ids]},
			fields=["name", "product_name", "sku", "barcode", "unit"],
			limit=len(product_ids),
		):
			prod_meta[p.name] = p
			if p.unit:
				unit_ids.append(p.unit)
	unit_map = (
		{
			u.name: u.unit_name
			for u in frappe.get_all(
				"POS 2 Unit",
				filters={"outlet": doc.outlet, "name": ["in", list(set(unit_ids))]},
				fields=["name", "unit_name"],
				limit=len(set(unit_ids)),
			)
		}
		if unit_ids
		else {}
	)
	items = []
	discrepancy_count = 0
	for row in doc.items or []:
		meta = prod_meta.get(row.product)
		sys_qty = flt(row.system_qty)
		act_qty = flt(row.actual_qty)
		diff = flt(act_qty - sys_qty)
		if abs(diff) > 1e-9:
			discrepancy_count += 1
		items.append(
			{
				"name": row.name,
				"product": row.product,
				"product_name": meta.product_name if meta else row.product,
				"sku": (meta.sku or "") if meta else "",
				"barcode": (meta.barcode or "") if meta else "",
				"unit_name": unit_map.get(meta.unit, "") if (meta and meta.unit) else "",
				"system_qty": sys_qty,
				"actual_qty": act_qty,
				"difference": diff,
				"unit_cost": flt(row.unit_cost),
			}
		)
	return {
		"name": doc.name,
		"entry_no": doc.entry_no or "",
		"outlet": doc.outlet,
		"status": doc.status,
		"posting_datetime": str(doc.posting_datetime or ""),
		"notes": doc.notes or "",
		"created_by": doc.created_by,
		"item_count": len(items),
		"discrepancy_count": discrepancy_count,
		"items": items,
	}


def _serialize_opname_history(outlet: str, rows: list) -> list[dict]:
	if not rows:
		return []
	names = [r.name for r in rows]
	item_rows = frappe.get_all(
		"POS 2 Stock Entry Item",
		filters={"parent": ["in", names], "parenttype": "POS 2 Stock Entry", "parentfield": "items"},
		fields=["parent", "qty"],
		limit=0,
	)
	stats: dict[str, dict] = defaultdict(lambda: {"count": 0, "changed": 0})
	for item in item_rows:
		stats[item.parent]["count"] += 1
		if abs(flt(item.qty)) > 1e-9:
			stats[item.parent]["changed"] += 1
	return [
		{
			"name": r.name,
			"entry_no": r.entry_no or r.name,
			"posting_datetime": str(r.posting_datetime or ""),
			"reason": r.reason or "Stock Opname",
			"notes": r.notes or "",
			"created_by": r.created_by,
			"item_count": stats[r.name]["count"],
			"discrepancy_count": stats[r.name]["changed"],
		}
		for r in rows
	]


def _parse_non_negative_qty(value, label: str) -> Decimal:
	if isinstance(value, bool) or value is None or str(value).strip() == "":
		frappe.throw(_("{0} wajib diisi.").format(label), frappe.ValidationError)
	try:
		dec = Decimal(str(value).strip())
	except (InvalidOperation, ValueError):
		frappe.throw(_("{0} harus berupa angka yang valid.").format(label), frappe.ValidationError)
	if not dec.is_finite() or dec < _ZERO:
		frappe.throw(_("{0} tidak boleh bernilai negatif.").format(label), frappe.ValidationError)
	return dec


def _to_dec(value) -> Decimal:
	if value is None or value == "":
		return _ZERO
	try:
		dec = Decimal(str(value))
		return dec if dec.is_finite() else _ZERO
	except (InvalidOperation, ValueError):
		return _ZERO
