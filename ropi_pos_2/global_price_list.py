import frappe
from frappe import _
from frappe.utils import cint, flt

from ropi_pos_2 import erpnext_import
from ropi_pos_2.api.common import (
	optional_str,
	parse_flag,
	parse_float,
	parse_list_arg,
	parse_optional_int,
	require_str,
)
from ropi_pos_2.validation import normalize_code


def list_global_price_lists_for_actor(access: dict, *, include_inactive: bool = False) -> dict:
	if not frappe.db.table_exists("POS 2 Global Price List"):
		return {
			"items": [],
			"is_global_admin": bool(access["is_global_admin"]),
			"allowed_outlets": _load_actor_outlet_options(access),
			"price_groups": erpnext_import.list_available_price_groups(),
		}

	filters = {} if include_inactive else {"is_active": 1}
	rows = frappe.get_all(
		"POS 2 Global Price List",
		filters=filters,
		fields=[
			"name",
			"price_list_name",
			"apply_to_all_outlets",
			"priority",
			"source_price_group",
			"notes",
			"is_active",
			"modified",
		],
		order_by="apply_to_all_outlets asc, priority desc, price_list_name asc",
		limit=0,
	)

	parent_names = [row.name for row in rows]
	outlets_by_parent = _fetch_child_outlets(parent_names)
	item_counts = _fetch_child_item_counts(parent_names)
	allowed_set = set(access["outlets"])

	visible: list[dict] = []
	for row in rows:
		target_outlets = outlets_by_parent.get(row.name, [])
		is_all = bool(cint(row.apply_to_all_outlets))
		if not access["is_global_admin"]:
			if is_all:
				continue
			if not target_outlets or not set(target_outlets).issubset(allowed_set):
				continue
		visible.append(
			{
				"name": row.name,
				"price_list_name": row.price_list_name,
				"apply_to_all_outlets": 1 if is_all else 0,
				"priority": cint(row.priority),
				"source_price_group": row.source_price_group or "",
				"notes": row.notes or "",
				"is_active": 1 if cint(row.is_active) else 0,
				"outlets": target_outlets,
				"outlet_count": len(target_outlets),
				"item_count": item_counts.get(row.name, 0),
			}
		)

	return {
		"items": visible,
		"is_global_admin": bool(access["is_global_admin"]),
		"allowed_outlets": _load_actor_outlet_options(access),
		"price_groups": erpnext_import.list_available_price_groups(),
	}


def get_global_price_list_for_actor(access: dict, name: str) -> dict:
	clean_name = require_str(name, "Price list global")
	if not frappe.db.exists("POS 2 Global Price List", clean_name):
		frappe.throw(
			_("Price list global '{0}' tidak ditemukan.").format(clean_name),
			frappe.DoesNotExistError,
		)
	doc = frappe.get_doc("POS 2 Global Price List", clean_name)
	_assert_actor_can_manage_doc(access, doc)
	return serialize_global_price_list(doc)


def list_merged_catalog_for_global_price_list(
	access: dict,
	*,
	outlets: list | str | None = None,
	apply_to_all_outlets: int = 0,
) -> dict:
	is_all = bool(parse_flag(apply_to_all_outlets, "Berlaku untuk semua outlet"))
	if is_all and not access["is_global_admin"]:
		frappe.throw(
			_("Hanya Admin Global yang dapat mengatur Price List untuk Semua Outlet."),
			frappe.PermissionError,
		)

	actor_outlets = _load_actor_outlet_options(access)
	allowed_codes = [row["name"] for row in actor_outlets]
	allowed_set = set(allowed_codes)

	if is_all:
		target_codes = allowed_codes
	elif outlets is not None:
		raw = parse_list_arg(outlets, "Daftar outlet")
		requested = list(dict.fromkeys(normalize_code(require_str(code, "Outlet")) for code in raw))
		if not access["is_global_admin"] and not set(requested).issubset(allowed_set):
			frappe.throw(
				_("Anda tidak memiliki izin mengelola sebagian outlet yang dipilih."),
				frappe.PermissionError,
			)
		target_codes = requested or allowed_codes
	else:
		target_codes = allowed_codes

	products = _merge_products_across_outlets(target_codes)
	packages = _merge_packages_across_outlets(target_codes)
	return {
		"products": products,
		"packages": packages,
		"allowed_outlets": actor_outlets,
		"price_groups": erpnext_import.list_available_price_groups(),
	}


def save_global_price_list_for_actor(access: dict, payload: dict) -> dict:
	existing_name = optional_str(payload.get("name"), "Price list global")
	if existing_name:
		if not frappe.db.exists("POS 2 Global Price List", existing_name):
			frappe.throw(
				_("Price list global '{0}' tidak ditemukan.").format(existing_name),
				frappe.DoesNotExistError,
			)
		doc = frappe.get_doc("POS 2 Global Price List", existing_name)
		_assert_actor_can_manage_doc(access, doc)
	else:
		doc = frappe.get_doc({"doctype": "POS 2 Global Price List"})

	if "price_list_name" in payload or doc.is_new():
		doc.price_list_name = require_str(payload.get("price_list_name"), "Nama price list global")
	if "notes" in payload:
		doc.notes = optional_str(payload.get("notes"), "Catatan") or ""
	if "source_price_group" in payload:
		doc.source_price_group = optional_str(payload.get("source_price_group"), "Sumber Price Group") or ""
	if "priority" in payload:
		doc.priority = max(0, parse_optional_int(payload.get("priority"), "Prioritas", default=10))
	elif doc.is_new():
		doc.priority = 10
	if "is_active" in payload:
		doc.is_active = parse_flag(payload["is_active"], "Status aktif")
	elif doc.is_new():
		doc.is_active = 1

	if "apply_to_all_outlets" in payload:
		apply_all = parse_flag(payload["apply_to_all_outlets"], "Berlaku untuk semua outlet")
	elif doc.is_new():
		apply_all = 1 if access["is_global_admin"] else 0
	else:
		apply_all = cint(doc.apply_to_all_outlets)

	if apply_all and not access["is_global_admin"]:
		frappe.throw(
			_("Hanya Admin Global yang dapat mengatur Price List untuk Semua Outlet."),
			frappe.PermissionError,
		)
	doc.apply_to_all_outlets = apply_all

	if apply_all:
		doc.set("outlets", [])
	elif "outlets" in payload or doc.is_new():
		raw_outlets = payload.get("outlets")
		if raw_outlets is None:
			frappe.throw(_("Pilih minimal satu outlet tujuan."), frappe.ValidationError)
		outlet_codes = list(
			dict.fromkeys(
				normalize_code(require_str(item, "Outlet"))
				for item in parse_list_arg(raw_outlets, "Outlet terpilih")
			)
		)
		if not outlet_codes:
			frappe.throw(_("Pilih minimal satu outlet tujuan."), frappe.ValidationError)
		if not access["is_global_admin"] and not set(outlet_codes).issubset(set(access["outlets"])):
			frappe.throw(
				_("Anda hanya dapat memilih outlet yang masuk cakupan akses Anda."),
				frappe.PermissionError,
			)
		doc.set("outlets", [{"outlet": code} for code in outlet_codes])

	if "items" in payload:
		raw_items = parse_list_arg(payload["items"], "Daftar harga item")
		normalized = []
		for row in raw_items:
			if not isinstance(row, dict):
				frappe.throw(_("Setiap baris daftar harga harus berupa objek."), frappe.ValidationError)
			raw_price = row.get("price")
			if raw_price is None or (isinstance(raw_price, str) and not raw_price.strip()):
				continue
			item_type = require_str(row.get("item_type") or "Product", "Tipe item")
			if item_type not in ("Product", "Package"):
				frappe.throw(_("Tipe item harus Product atau Package."), frappe.ValidationError)
			item_name = require_str(row.get("item_name"), "Nama item")
			match_code = (
				optional_str(row.get("match_code"), "Kode item / SKU") or ""
				if item_type == "Product"
				else ""
			)
			uom = optional_str(row.get("uom"), "Satuan") or ""
			price_val = parse_float(raw_price, "Harga jual")
			if price_val < 0:
				frappe.throw(_("Harga jual tidak boleh negatif."), frappe.ValidationError)
			normalized.append(
				{
					"item_type": item_type,
					"match_code": match_code,
					"item_name": item_name,
					"uom": uom,
					"price": round(price_val, 2),
				}
			)
		doc.set("items", normalized)

	doc.save(ignore_permissions=True)
	return serialize_global_price_list(doc)


def delete_global_price_list_for_actor(access: dict, name: str) -> dict:
	clean_name = require_str(name, "Price list global")
	if not frappe.db.exists("POS 2 Global Price List", clean_name):
		frappe.throw(
			_("Price list global '{0}' tidak ditemukan.").format(clean_name),
			frappe.DoesNotExistError,
		)
	doc = frappe.get_doc("POS 2 Global Price List", clean_name)
	_assert_actor_can_manage_doc(access, doc)
	frappe.delete_doc("POS 2 Global Price List", clean_name, ignore_permissions=True)
	return {"action": "deleted", "name": clean_name}


def serialize_global_price_list(doc) -> dict:
	outlets = [row.outlet for row in (doc.outlets or []) if row.outlet]
	items = [
		{
			"item_type": row.item_type,
			"match_code": row.match_code or "",
			"item_name": row.item_name or "",
			"uom": row.uom or "",
			"price": float(flt(row.price)),
		}
		for row in (doc.items or [])
	]
	return {
		"name": doc.name,
		"price_list_name": doc.price_list_name,
		"apply_to_all_outlets": 1 if cint(doc.apply_to_all_outlets) else 0,
		"priority": cint(doc.priority),
		"source_price_group": doc.source_price_group or "",
		"notes": doc.notes or "",
		"is_active": 1 if cint(doc.is_active) else 0,
		"outlets": outlets,
		"outlet_count": len(outlets),
		"items": items,
		"item_count": len(items),
	}


def _assert_actor_can_manage_doc(access: dict, doc) -> None:
	if access["is_global_admin"]:
		return
	if cint(doc.apply_to_all_outlets):
		frappe.throw(
			_("Hanya Admin Global yang dapat mengelola Price List untuk Semua Outlet."),
			frappe.PermissionError,
		)
	doc_outlets = {row.outlet for row in (doc.outlets or []) if row.outlet}
	if not doc_outlets or not doc_outlets.issubset(set(access["outlets"])):
		frappe.throw(
			_("Anda tidak memiliki izin untuk mengelola Price List Global ini."),
			frappe.PermissionError,
		)


def _load_actor_outlet_options(access: dict) -> list[dict]:
	filters: dict = {"is_active": 1}
	if not access["is_global_admin"]:
		if not access["outlets"]:
			return []
		filters["name"] = ["in", access["outlets"]]
	return frappe.get_all(
		"POS 2 Outlet",
		filters=filters,
		fields=["name", "outlet_code", "outlet_name", "is_active"],
		order_by="outlet_name asc, name asc",
		limit=0,
	)


def _fetch_child_outlets(parent_names: list[str]) -> dict[str, list[str]]:
	if not parent_names or not frappe.db.table_exists("POS 2 Global Price List Outlet"):
		return {}
	rows = frappe.get_all(
		"POS 2 Global Price List Outlet",
		filters={"parent": ["in", parent_names], "parenttype": "POS 2 Global Price List"},
		fields=["parent", "outlet"],
		order_by="idx asc",
		limit=0,
	)
	grouped: dict[str, list[str]] = {}
	for row in rows:
		if row.outlet:
			grouped.setdefault(row.parent, []).append(row.outlet)
	return grouped


def _fetch_child_item_counts(parent_names: list[str]) -> dict[str, int]:
	if not parent_names or not frappe.db.table_exists("POS 2 Global Price List Item"):
		return {}
	rows = frappe.get_all(
		"POS 2 Global Price List Item",
		filters={"parent": ["in", parent_names], "parenttype": "POS 2 Global Price List"},
		fields=["parent"],
		limit=0,
	)
	counts: dict[str, int] = {}
	for row in rows:
		counts[row.parent] = counts.get(row.parent, 0) + 1
	return counts


def _merge_products_across_outlets(outlet_codes: list[str]) -> list[dict]:
	if not outlet_codes:
		return []
	rows = frappe.get_all(
		"POS 2 Product",
		filters={"outlet": ["in", outlet_codes], "is_active": 1, "show_in_pos": 1},
		fields=["name", "outlet", "product_name", "sku", "hq_item_code", "unit", "price"],
		order_by="product_name asc, name asc",
		limit=0,
	)
	unit_ids = list(dict.fromkeys(row.unit for row in rows if row.unit))
	unit_names: dict[str, str] = {}
	if unit_ids:
		u_rows = frappe.get_all(
			"POS 2 Unit",
			filters={"name": ["in", unit_ids]},
			fields=["name", "unit_name"],
			limit=len(unit_ids),
		)
		unit_names = {u.name: u.unit_name for u in u_rows}

	merged: dict[str, dict] = {}
	for row in rows:
		hq = (row.hq_item_code or "").strip()
		sku = (row.sku or "").strip()
		name = (row.product_name or "").strip()
		match_code = hq or sku
		key = f"code:{match_code.lower()}" if match_code else f"name:{name.lower()}"
		existing = merged.get(key)
		if existing is None:
			merged[key] = {
				"key": key,
				"item_type": "Product",
				"match_code": match_code,
				"hq_item_code": hq,
				"sku": sku,
				"item_name": name,
				"uom": unit_names.get(row.unit, "") if row.unit else "",
				"outlets": {row.outlet},
				"sample_price": float(flt(row.price)),
			}
		else:
			existing["outlets"].add(row.outlet)
			if not existing["uom"] and row.unit:
				existing["uom"] = unit_names.get(row.unit, "")
			if not existing["sample_price"] and flt(row.price) > 0:
				existing["sample_price"] = float(flt(row.price))

	result = []
	for entry in merged.values():
		outlets_set = entry.pop("outlets")
		entry["outlet_count"] = len(outlets_set)
		result.append(entry)
	result.sort(key=lambda item: (item["item_name"].lower(), item["match_code"].lower()))
	return result


def _merge_packages_across_outlets(outlet_codes: list[str]) -> list[dict]:
	if not outlet_codes:
		return []
	rows = frappe.get_all(
		"POS 2 Package",
		filters={"outlet": ["in", outlet_codes], "is_active": 1},
		fields=["name", "outlet", "package_name", "base_price"],
		order_by="package_name asc, name asc",
		limit=0,
	)
	merged: dict[str, dict] = {}
	for row in rows:
		name = (row.package_name or "").strip()
		if not name:
			continue
		key = f"pkg:{name.lower()}"
		existing = merged.get(key)
		if existing is None:
			merged[key] = {
				"key": key,
				"item_type": "Package",
				"match_code": "",
				"item_name": name,
				"uom": "Paket",
				"outlets": {row.outlet},
				"sample_price": float(flt(row.base_price)),
			}
		else:
			existing["outlets"].add(row.outlet)
			if not existing["sample_price"] and flt(row.base_price) > 0:
				existing["sample_price"] = float(flt(row.base_price))

	result = []
	for entry in merged.values():
		outlets_set = entry.pop("outlets")
		entry["outlet_count"] = len(outlets_set)
		result.append(entry)
	result.sort(key=lambda item: item["item_name"].lower())
	return result
