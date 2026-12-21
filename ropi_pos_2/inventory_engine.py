from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import frappe
from frappe.utils import cint, now_datetime

from ropi_pos_2.ropi_pos_2.doctype.pos_2_hpp_history.pos_2_hpp_history import (
	VALID_HPP_SOURCES,
)
from ropi_pos_2.ropi_pos_2.doctype.pos_2_stock_ledger.pos_2_stock_ledger import (
	VALID_STOCK_VOUCHER_TYPES,
)

_ZERO = Decimal("0")
_ONE = Decimal("1")
_MIN_QTY = Decimal("0.000000001")
_MAX_ABS_DECIMAL = Decimal("1e18")
# Cap below 1e12 so float64 values never round up to decimal(21,9) overflow.
_MAX_DB_DECIMAL = Decimal("999999999999")


def apply_stock_movements(
	outlet: str,
	movements: list[dict],
	*,
	voucher_type: str,
	voucher_no: str,
	posting_datetime=None,
	allow_negative: bool = False,
	update_hpp: bool = False,
	hpp_source: str | None = None,
	notes: str = "",
	created_by: str | None = None,
) -> list[dict]:
	clean_outlet, clean_voucher_no = _validate_engine_args(
		outlet, voucher_type, voucher_no, update_hpp=update_hpp, hpp_source=hpp_source
	)
	parsed = _parse_movements(movements, default_notes=notes)
	if not parsed:
		return []

	dt = posting_datetime or now_datetime()
	actor = created_by or frappe.session.user
	savepoint = "pos2_apply_stock_movements"
	frappe.db.savepoint(savepoint)
	try:
		state = _lock_products(clean_outlet, [item["product"] for item in parsed])
		results = [
			_apply_single_movement(
				outlet=clean_outlet,
				item=item,
				product_state=state[item["product"]],
				voucher_type=voucher_type,
				voucher_no=clean_voucher_no,
				posting_datetime=dt,
				allow_negative=allow_negative,
				update_hpp=update_hpp,
				hpp_source=hpp_source,
				actor=actor,
			)
			for item in parsed
		]
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise
	return results


def _validate_engine_args(
	outlet: str,
	voucher_type: str,
	voucher_no: str,
	*,
	update_hpp: bool,
	hpp_source: str | None,
) -> tuple[str, str]:
	if not isinstance(outlet, str) or not outlet.strip():
		frappe.throw("Outlet wajib ditentukan.", frappe.ValidationError)
	if voucher_type not in VALID_STOCK_VOUCHER_TYPES:
		frappe.throw(f"Tipe voucher stok tidak valid: {voucher_type}.", frappe.ValidationError)
	if not isinstance(voucher_no, str) or not voucher_no.strip():
		frappe.throw("Nomor voucher stok wajib diisi.", frappe.ValidationError)
	if update_hpp and hpp_source not in VALID_HPP_SOURCES:
		frappe.throw(f"Sumber perubahan HPP tidak valid: {hpp_source}.", frappe.ValidationError)
	return outlet.strip(), voucher_no.strip()


def _parse_movements(movements: list[dict], *, default_notes: str) -> list[dict]:
	if not isinstance(movements, list):
		frappe.throw("Daftar pergerakan stok tidak valid.", frappe.ValidationError)
	if default_notes is None:
		clean_default = ""
	elif isinstance(default_notes, str):
		clean_default = default_notes.strip()
	else:
		frappe.throw("Catatan pergerakan stok harus berupa teks.", frappe.ValidationError)
	parsed: list[dict] = []
	for idx, raw in enumerate(movements, start=1):
		if not isinstance(raw, dict):
			frappe.throw(f"Baris pergerakan stok ke-{idx} tidak valid.", frappe.ValidationError)
		product = raw.get("product")
		if not isinstance(product, str) or not product.strip():
			frappe.throw(f"Produk pada baris ke-{idx} wajib diisi.", frappe.ValidationError)
		qty_change = _validate_db_bounds(
			_to_decimal(raw.get("qty_change"), f"Perubahan qty baris ke-{idx}", allow_none=False),
			f"Perubahan qty baris ke-{idx}",
		)
		if qty_change != _ZERO and abs(qty_change) < _MIN_QTY:
			frappe.throw(f"Perubahan qty baris ke-{idx} terlalu kecil.", frappe.ValidationError)
		raw_cost = raw.get("unit_cost")
		unit_cost = None
		if raw_cost is not None:
			unit_cost = _validate_db_bounds(
				_to_decimal(raw_cost, f"Biaya satuan baris ke-{idx}", allow_none=False),
				f"Biaya satuan baris ke-{idx}",
			)
			if unit_cost < _ZERO:
				frappe.throw(f"Biaya satuan baris ke-{idx} tidak boleh bernilai negatif.", frappe.ValidationError)
		row_notes = raw.get("notes")
		if row_notes is None:
			clean_notes = clean_default
		elif isinstance(row_notes, str):
			clean_notes = row_notes.strip()
		else:
			frappe.throw(f"Catatan baris ke-{idx} harus berupa teks.", frappe.ValidationError)
		parsed.append(
			{
				"product": product.strip(),
				"qty_change": qty_change,
				"unit_cost": unit_cost,
				"notes": clean_notes,
			}
		)
	return parsed


def _lock_products(outlet: str, product_ids: list[str]) -> dict[str, dict]:
	state: dict[str, dict] = {}
	# Lock distinct products in sorted order to match global deadlock-avoidance order.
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
		state[product_id] = {
			"product_name": row.product_name,
			"track_stock": bool(cint(row.track_stock)),
			"stock": _to_decimal(row.current_stock, "Stok saat ini"),
			"hpp": _to_decimal(row.hpp, "HPP saat ini"),
		}
	return state


def _apply_single_movement(
	*,
	outlet: str,
	item: dict,
	product_state: dict,
	voucher_type: str,
	voucher_no: str,
	posting_datetime,
	allow_negative: bool,
	update_hpp: bool,
	hpp_source: str | None,
	actor: str,
) -> dict:
	product_id = item["product"]
	qty_change: Decimal = item["qty_change"]
	unit_cost: Decimal | None = item["unit_cost"]
	track_stock: bool = product_state["track_stock"]
	old_stock: Decimal = product_state["stock"]
	old_hpp: Decimal = product_state["hpp"]
	new_stock = old_stock
	new_hpp = old_hpp

	if track_stock:
		new_stock = _validate_db_bounds(old_stock + qty_change, "Stok akhir")
		if not allow_negative and qty_change < _ZERO and new_stock < _ZERO:
			frappe.throw(
				f"Stok '{product_state['product_name']}' tidak mencukupi "
				f"(tersedia {float(old_stock)}, butuh {float(abs(qty_change))}).",
				frappe.ValidationError,
			)

	if update_hpp and qty_change > _ZERO and unit_cost is not None:
		new_hpp = _validate_db_bounds(
			_compute_weighted_hpp(old_stock, old_hpp, qty_change, unit_cost, track_stock=track_stock),
			"HPP baru",
		)

	stock_changed = track_stock and qty_change != _ZERO
	hpp_changed = new_hpp != old_hpp
	if stock_changed or hpp_changed:
		_update_product_row(product_id, new_stock, new_hpp, posting_datetime, stock_changed, hpp_changed)
	if track_stock:
		product_state["stock"] = new_stock
	if hpp_changed:
		product_state["hpp"] = new_hpp

	ledger_name = None
	if track_stock and qty_change != _ZERO:
		ledger_cost = unit_cost if unit_cost is not None else old_hpp
		ledger_doc = frappe.get_doc(
			{
				"doctype": "POS 2 Stock Ledger",
				"outlet": outlet,
				"product": product_id,
				"posting_datetime": posting_datetime,
				"voucher_type": voucher_type,
				"voucher_no": voucher_no,
				"qty_change": float(qty_change),
				"balance_after": float(new_stock),
				"unit_cost": float(ledger_cost),
				"hpp_after": float(new_hpp),
				"notes": item["notes"],
				"created_by": actor,
			}
		).insert(ignore_permissions=True)
		ledger_name = ledger_doc.name

	hpp_history_name = None
	if hpp_changed:
		hpp_doc = frappe.get_doc(
			{
				"doctype": "POS 2 HPP History",
				"outlet": outlet,
				"product": product_id,
				"old_hpp": float(old_hpp),
				"new_hpp": float(new_hpp),
				"source": hpp_source,
				"reference_doctype": voucher_type,
				"reference_name": voucher_no,
				"changed_at": posting_datetime,
				"changed_by": actor,
				"notes": item["notes"],
			}
		).insert(ignore_permissions=True)
		hpp_history_name = hpp_doc.name

	return {
		"product": product_id,
		"qty_change": float(qty_change),
		"balance_after": float(new_stock),
		"old_hpp": float(old_hpp),
		"hpp_after": float(new_hpp),
		"ledger_name": ledger_name,
		"hpp_history_name": hpp_history_name,
	}


def _compute_weighted_hpp(
	old_stock: Decimal,
	old_hpp: Decimal,
	qty_in: Decimal,
	unit_cost: Decimal,
	*,
	track_stock: bool,
) -> Decimal:
	# Untracked items have no meaningful stock balance, so incoming cost replaces HPP directly.
	if not track_stock or old_stock <= _ZERO:
		return _round_idr(unit_cost, "HPP baru")
	total_qty = _validate_bounds(old_stock + qty_in, "Total qty HPP")
	total_value = _validate_bounds(old_stock * old_hpp + qty_in * unit_cost, "Total nilai HPP")
	return _round_idr(total_value / total_qty, "HPP baru")


def _update_product_row(
	product_id: str,
	new_stock: Decimal,
	new_hpp: Decimal,
	posting_datetime,
	stock_changed: bool,
	hpp_changed: bool,
) -> None:
	product_table = frappe.qb.DocType("POS 2 Product")
	query = frappe.qb.update(product_table).set(product_table.modified, posting_datetime)
	if stock_changed:
		query = query.set(product_table.current_stock, float(new_stock))
	if hpp_changed:
		query = query.set(product_table.hpp, float(new_hpp))
	query.where(product_table.name == product_id).run()


def _validate_bounds(value: Decimal, label: str = "Nominal") -> Decimal:
	if not value.is_finite() or abs(value) > _MAX_ABS_DECIMAL:
		frappe.throw(f"{label} melebihi batas maksimum yang diizinkan.", frappe.ValidationError)
	return value


def _validate_db_bounds(value: Decimal, label: str = "Nominal") -> Decimal:
	if not value.is_finite() or abs(value) > _MAX_DB_DECIMAL:
		frappe.throw(f"{label} melebihi batas maksimum penyimpanan yang diizinkan.", frappe.ValidationError)
	return value


def _to_decimal(value, label: str = "Nominal", *, allow_none: bool = True) -> Decimal:
	if isinstance(value, bool):
		frappe.throw(f"{label} tidak valid.", frappe.ValidationError)
	if value is None:
		if allow_none:
			return _ZERO
		frappe.throw(f"{label} wajib diisi.", frappe.ValidationError)
	if isinstance(value, Decimal):
		return _validate_bounds(value, label)
	try:
		parsed = Decimal(str(value))
	except (InvalidOperation, OverflowError, ValueError):
		frappe.throw(f"{label} tidak valid.", frappe.ValidationError)
	return _validate_bounds(parsed, label)


def _round_idr(value: Decimal, label: str = "Nominal") -> Decimal:
	_validate_bounds(value, label)
	try:
		return value.quantize(_ONE, rounding=ROUND_HALF_UP)
	except (InvalidOperation, OverflowError, ValueError):
		frappe.throw(f"{label} tidak valid atau terlalu besar.", frappe.ValidationError)
