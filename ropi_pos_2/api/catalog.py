from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import frappe
from frappe.query_builder import Order
from frappe.utils import cint, flt, getdate, now_datetime

from ropi_pos_2 import erpnext_import, global_price_list, hq_bridge
from ropi_pos_2.api.common import (
	MAX_UPLOAD_BYTES,
	delete_or_archive,
	next_document_number,
	optional_str,
	parse_dict_arg,
	parse_flag,
	parse_float,
	parse_list_arg,
	parse_optional_int,
	reattach_outlet_file,
	require_str,
	save_private_outlet_file,
	validate_outlet_media_url,
)
from ropi_pos_2.inventory_engine import apply_stock_movements
from ropi_pos_2.inventory_policy import is_production_bom_enabled
from ropi_pos_2.pricing_policy import (
	get_outlet_active_price_list_meta,
	load_effective_pricing,
	load_outlet_active_price_floats,
	resolve_package_selling_price,
	resolve_product_selling_price,
)
from ropi_pos_2.access_policy import (
	ROLE_CASHIER,
	can_view_hpp as check_can_view_hpp,
	require_any_capability,
	require_capability,
	require_global_admin,
	require_outlet_access,
)
from ropi_pos_2.sku_policy import (
	add_global_sku_prefix,
	compute_next_sku_for_outlet,
	load_global_sku_prefixes,
)
from ropi_pos_2.primitives import (
	MASTER_LIST_LIMIT,
	apply_common_flags,
	apply_optional_text,
	apply_required_name,
	assert_doc_in_outlet,
	escape_like,
	get_or_new_outlet_doc,
	list_simple_master,
	require_scoped_record,
	serialize_doc_fields,
)

LIST_LIMIT = MASTER_LIST_LIMIT
UNIT_FIELDS = ("name", "outlet", "unit_name", "sort_order", "is_active")
CATEGORY_FIELDS = ("name", "outlet", "category_name", "color", "icon", "sort_order", "is_active")
PRODUCT_CASHIER_FIELDS = (
	"name",
	"outlet",
	"product_name",
	"sku",
	"barcode",
	"category",
	"unit",
	"purchase_uom",
	"purchase_conversion_factor",
	"price",
	"track_stock",
	"show_in_pos",
	"current_stock",
	"hq_item_code",
	"component_mode",
	"image",
	"description",
	"sort_order",
	"is_active",
)
PRODUCT_MANAGER_FIELDS = (*PRODUCT_CASHIER_FIELDS[:10], "hpp", *PRODUCT_CASHIER_FIELDS[10:])
PACKAGE_FIELDS = (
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
PACKAGE_CHILD_SPECS = (
	("items", "POS 2 Package Item", ["name", "parent", "product", "qty", "idx"]),
	("groups", "POS 2 Package Group", ["name", "parent", "group_title", "min_select", "max_select", "sort_order", "idx"]),
	("options", "POS 2 Package Option", ["name", "parent", "group_title", "product", "extra_price", "idx"]),
)
_PACKAGE_CHILD_SPECS = PACKAGE_CHILD_SPECS
PRICE_LIST_FIELDS = ("name", "outlet", "price_list_name", "notes", "is_active", "modified")
PRICE_LIST_ITEM_FIELDS = ("name", "item_type", "product", "package", "price", "idx")
PAYMENT_METHOD_FIELDS = (
	"name",
	"outlet",
	"method_name",
	"payment_category",
	"is_default",
	"icon",
	"sort_order",
	"is_active",
)
PROMO_FIELDS = (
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
COUPON_FIELDS = (
	"name",
	"outlet",
	"coupon_code",
	"description",
	"discount_type",
	"discount_value",
	"max_discount_amount",
	"min_order_amount",
	"max_uses",
	"used_count",
	"valid_from",
	"valid_upto",
	"is_active",
)
CUSTOMER_FIELDS = ("name", "outlet", "customer_name", "phone", "notes", "is_active")
CUSTOMER_HISTORY_FIELDS = (
	"name",
	"order_no",
	"order_datetime",
	"status",
	"is_return",
	"grand_total",
	"payment_method_name",
)


@frappe.whitelist(methods=["GET", "POST"])
def list_sku_prefixes() -> list:
	require_any_capability(None, ("can_manage_catalog", "can_manage_global_admin"))
	return load_global_sku_prefixes()


@frappe.whitelist(methods=["POST"])
def create_sku_prefix(
	prefix: str,
	label: str = "",
	separator: str = "-",
	digits: int = 4,
	is_default: int = 0,
) -> dict:
	require_global_admin()
	return add_global_sku_prefix(
		{
			"prefix": prefix,
			"label": label,
			"separator": separator,
			"digits": digits,
			"is_default": is_default,
		}
	)


@frappe.whitelist(methods=["GET", "POST"])
def generate_next_sku(outlet: str, prefix: str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_capability(clean_outlet, "can_manage_catalog")
	return compute_next_sku_for_outlet(clean_outlet, prefix)


@frappe.whitelist(methods=["GET", "POST"])
def list_units(outlet: str, include_inactive: int = 0) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	require_any_capability(clean_outlet, ("can_manage_catalog", "can_manage_inventory"))
	return _list_simple_master("POS 2 Unit", clean_outlet, include_inactive, UNIT_FIELDS, "sort_order asc, unit_name asc")


@frappe.whitelist(methods=["POST"])
def save_unit(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_capability(clean_outlet, "can_manage_catalog")
	payload = parse_dict_arg(data, "Data satuan")
	doc = _get_or_new_doc("POS 2 Unit", clean_outlet, payload.get("name"), "Satuan")
	_apply_required_name(doc, payload, "unit_name", "Nama satuan")
	_apply_common_flags(doc, payload, with_sort_order=True)
	doc.save()
	return _serialize_doc(doc, UNIT_FIELDS)


@frappe.whitelist(methods=["POST"])
def delete_unit(outlet: str, name: str) -> dict:
	clean_outlet, clean_name = _require_scoped_record("POS 2 Unit", outlet, name, "Satuan")
	return delete_or_archive("POS 2 Unit", clean_name, [("POS 2 Product", {"unit": clean_name})])


@frappe.whitelist(methods=["GET", "POST"])
def list_categories(outlet: str, include_inactive: int = 0) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	require_any_capability(clean_outlet, ("can_manage_catalog", "can_manage_inventory"))
	return _list_simple_master(
		"POS 2 Category",
		clean_outlet,
		include_inactive,
		CATEGORY_FIELDS,
		"sort_order asc, category_name asc",
	)


@frappe.whitelist(methods=["POST"])
def save_category(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_capability(clean_outlet, "can_manage_catalog")
	payload = parse_dict_arg(data, "Data kategori")
	doc = _get_or_new_doc("POS 2 Category", clean_outlet, payload.get("name"), "Kategori")
	_apply_required_name(doc, payload, "category_name", "Nama kategori")
	_apply_optional_text(doc, payload, (("color", "Warna"), ("icon", "Ikon")))
	_apply_common_flags(doc, payload, with_sort_order=True)
	doc.save()
	return _serialize_doc(doc, CATEGORY_FIELDS)


@frappe.whitelist(methods=["POST"])
def delete_category(outlet: str, name: str) -> dict:
	_, clean_name = _require_scoped_record("POS 2 Category", outlet, name, "Kategori")
	return delete_or_archive(
		"POS 2 Category",
		clean_name,
		[
			("POS 2 Product", {"category": clean_name}),
			("POS 2 Package", {"category": clean_name}),
			("POS 2 Promo", {"target_category": clean_name}),
		],
	)


@frappe.whitelist(methods=["GET", "POST"])
def list_products(
	outlet: str,
	search: str | None = None,
	category: str | None = None,
	include_inactive: int = 0,
	show_in_pos: str | int | None = None,
) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	access = require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)
	clean_search = optional_str(search, "Pencarian")
	clean_category = optional_str(category, "Kategori")
	can_view_hpp = check_can_view_hpp(access)
	fields = PRODUCT_MANAGER_FIELDS if can_view_hpp else PRODUCT_CASHIER_FIELDS

	table = frappe.qb.DocType("POS 2 Product")
	query = frappe.qb.from_(table).select(*(table[f] for f in fields)).where(table.outlet == clean_outlet)
	if not cint(include_inactive):
		query = query.where(table.is_active == 1)
	if show_in_pos is not None and str(show_in_pos).strip() != "":
		query = query.where(table.show_in_pos == parse_flag(show_in_pos, "Tampil di Kasir"))
	if clean_category:
		query = query.where(table.category == clean_category)
	if clean_search:
		pattern = f"%{_escape_like(clean_search)}%"
		query = query.where(
			(table.product_name.like(pattern))
			| (table.sku.like(pattern))
			| (table.barcode.like(pattern))
		)
	query = query.orderby(table.sort_order, order=Order.asc).orderby(table.product_name, order=Order.asc)
	rows = query.limit(LIST_LIMIT).run(as_dict=True)
	unit_ids = list(dict.fromkeys(row.unit for row in rows if row.unit))
	unit_names: dict[str, str] = {}
	if unit_ids:
		unit_rows = frappe.get_all(
			"POS 2 Unit",
			filters={"outlet": clean_outlet, "name": ["in", unit_ids]},
			fields=["name", "unit_name"],
			limit=len(unit_ids),
		)
		unit_names = {u.name: u.unit_name for u in unit_rows}
	category_ids = list(dict.fromkeys(row.category for row in rows if row.category))
	category_map: dict[str, dict] = {}
	if category_ids:
		category_rows = frappe.get_all(
			"POS 2 Category",
			filters={"outlet": clean_outlet, "name": ["in", category_ids]},
			fields=["name", "category_name", "color"],
			limit=len(category_ids),
		)
		category_map = {c.name: c for c in category_rows}
	effective_pricing = load_effective_pricing(clean_outlet)
	active_prod_overrides = effective_pricing["product_overrides"]
	active_prod_sources = effective_pricing["product_sources"]
	for row in rows:
		row["unit_name"] = unit_names.get(row.unit, row.unit) if row.unit else None
		cat = category_map.get(row.category) if row.category else None
		row["category_name"] = cat.category_name if cat else None
		row["category_color"] = (cat.color or "").strip() if cat else ""
		row["purchase_uom"] = (row.get("purchase_uom") or "").strip()
		row["purchase_conversion_factor"] = flt(row.get("purchase_conversion_factor") or 1.0) or 1.0
		resolved, price_source = resolve_product_selling_price(
			row, active_prod_overrides, active_prod_sources
		)
		row["active_price"] = float(resolved) if resolved is not None else None
		row["price_source"] = price_source
		row["price_list_label"] = (
			(active_prod_sources.get(row["name"]) or {}).get("price_list_name")
			if price_source in ("price_list", "global_price_list")
			else None
		)
	_enrich_product_rows_with_components(clean_outlet, rows, include_hpp=can_view_hpp)
	return rows


@frappe.whitelist(methods=["GET", "POST"])
def list_hq_catalog_items(outlet: str, search: str | None = None, limit: int = 50) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_any_capability(clean_outlet, ("can_manage_catalog", "can_manage_purchasing"))
	outlet_doc = frappe.get_doc("POS 2 Outlet", clean_outlet)
	mode = (outlet_doc.hq_bridge_mode or "Off").strip()
	if mode not in hq_bridge.ALLOWED_BRIDGE_MODES:
		return {"bridge_enabled": False, "items": [], "error": None}

	clean_search = optional_str(search, "Pencarian item HQ")
	try:
		hq_items = hq_bridge.list_hq_catalog_items(outlet_doc, search=clean_search, limit=limit)
	except hq_bridge.HQBridgeError as exc:
		return {"bridge_enabled": True, "items": [], "error": str(exc)}

	local_by_code = _fetch_local_products_by_hq_code(clean_outlet)
	enriched = []
	for item in hq_items:
		code_key = (item.get("hq_item_code") or "").strip().lower()
		local_match = local_by_code.get(code_key)
		enriched.append({**item, "local_product": local_match})
	return {"bridge_enabled": True, "items": enriched, "error": None}


@frappe.whitelist(methods=["GET", "POST"])
def get_erpnext_import_options(outlet: str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	access = _require_erpnext_copy_access(clean_outlet)
	outlet_doc = frappe.get_doc("POS 2 Outlet", clean_outlet)
	return erpnext_import.get_import_options(
		outlet_doc,
		include_hpp=check_can_view_hpp(access),
	)


@frappe.whitelist(methods=["GET", "POST"])
def list_erpnext_import_items(
	outlet: str,
	source_type: str = "item_master",
	item_group: str | None = None,
	item_type: str = "all",
	price_group: str | None = None,
	selling_price_list: str | None = None,
	hpp_price_list: str | None = None,
	search: str | None = None,
	limit: int = 100,
	offset: int = 0,
) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	access = _require_erpnext_copy_access(clean_outlet)
	outlet_doc = frappe.get_doc("POS 2 Outlet", clean_outlet)
	return erpnext_import.list_import_items(
		outlet_doc,
		source_type=source_type,
		item_group=item_group,
		item_type=item_type,
		price_group=price_group,
		selling_price_list=selling_price_list,
		hpp_price_list=hpp_price_list,
		search=search,
		limit=limit,
		offset=offset,
		include_hpp=check_can_view_hpp(access),
	)


@frappe.whitelist(methods=["POST"])
def copy_erpnext_items(
	outlet: str,
	item_codes: list | str,
	options: dict | str | None = None,
) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	access = _require_erpnext_copy_access(clean_outlet)
	outlet_doc = frappe.get_doc("POS 2 Outlet", clean_outlet)
	codes = parse_list_arg(item_codes, "Daftar item")
	opts = parse_dict_arg(options, "Opsi salin item") if options is not None else {}
	return erpnext_import.copy_items_to_outlet(
		outlet_doc,
		codes,
		opts,
		include_hpp=check_can_view_hpp(access),
		ensure_unit_fn=ensure_outlet_unit,
		ensure_category_fn=ensure_outlet_category,
	)


def _require_erpnext_copy_access(clean_outlet: str) -> dict:
	require_capability(clean_outlet, "can_manage_catalog")
	return require_capability(clean_outlet, "can_copy_erpnext_items")


def ensure_outlet_category(outlet: str, category_name: str | None) -> str | None:
	clean_cat = (category_name or "").strip()
	if not clean_cat:
		return None
	existing = frappe.get_all(
		"POS 2 Category",
		filters={"outlet": outlet},
		fields=["name", "category_name", "is_active"],
		limit=0,
	)
	target_key = clean_cat.lower()
	active_match = next(
		(row.name for row in existing if (row.category_name or "").strip().lower() == target_key and cint(row.is_active)),
		None,
	)
	if active_match:
		return active_match
	inactive_match = next(
		(row.name for row in existing if (row.category_name or "").strip().lower() == target_key),
		None,
	)
	if inactive_match:
		frappe.db.set_value("POS 2 Category", inactive_match, "is_active", 1)
		return inactive_match
	cat_doc = frappe.get_doc(
		{
			"doctype": "POS 2 Category",
			"outlet": outlet,
			"category_name": clean_cat,
			"sort_order": 0,
			"is_active": 1,
		}
	).insert(ignore_permissions=True)
	return cat_doc.name


def ensure_outlet_unit(outlet: str, unit_name: str | None) -> str | None:
	clean_unit_name = (unit_name or "").strip()
	if not clean_unit_name:
		return None
	existing = frappe.get_all(
		"POS 2 Unit",
		filters={"outlet": outlet},
		fields=["name", "unit_name", "is_active"],
		limit=0,
	)
	target_key = clean_unit_name.lower()
	active_match = next(
		(row.name for row in existing if (row.unit_name or "").strip().lower() == target_key and cint(row.is_active)),
		None,
	)
	if active_match:
		return active_match
	inactive_match = next(
		(row.name for row in existing if (row.unit_name or "").strip().lower() == target_key),
		None,
	)
	if inactive_match:
		frappe.db.set_value("POS 2 Unit", inactive_match, "is_active", 1)
		return inactive_match
	unit_doc = frappe.get_doc(
		{
			"doctype": "POS 2 Unit",
			"outlet": outlet,
			"unit_name": clean_unit_name,
			"sort_order": 0,
			"is_active": 1,
		}
	).insert(ignore_permissions=True)
	return unit_doc.name


@frappe.whitelist(methods=["POST"])
def save_product(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_capability(clean_outlet, "can_manage_catalog")
	payload = parse_dict_arg(data, "Data produk")
	doc = _get_or_new_doc("POS 2 Product", clean_outlet, payload.get("name"), "Produk")
	is_new = doc.is_new()

	_apply_product_fields(doc, clean_outlet, payload)
	if not is_new and not cint(doc.is_active):
		_assert_not_used_as_active_component(clean_outlet, doc.name)
	doc.save()

	if "manual_stock" in payload:
		_apply_manual_stock_adjustment(clean_outlet, doc, payload.get("manual_stock"))
	if doc.image:
		reattach_outlet_file(clean_outlet, doc.image, "POS 2 Product", doc.name)
	serialized = _serialize_doc(doc, PRODUCT_MANAGER_FIELDS)
	serialized["component_mode"] = (serialized.get("component_mode") or "Auto").strip() or "Auto"
	serialized["purchase_uom"] = (serialized.get("purchase_uom") or "").strip()
	serialized["purchase_conversion_factor"] = (
		flt(serialized.get("purchase_conversion_factor") or 1.0) or 1.0
	)
	serialized["unit_name"] = (
		frappe.db.get_value("POS 2 Unit", doc.unit, "unit_name") if doc.unit else None
	)
	effective_pricing = load_effective_pricing(clean_outlet)
	active_prod_overrides = effective_pricing["product_overrides"]
	active_prod_sources = effective_pricing["product_sources"]
	resolved, price_source = resolve_product_selling_price(
		serialized, active_prod_overrides, active_prod_sources
	)
	serialized["active_price"] = float(resolved) if resolved is not None else None
	serialized["price_source"] = price_source
	serialized["price_list_label"] = (
		(active_prod_sources.get(serialized["name"]) or {}).get("price_list_name")
		if price_source in ("price_list", "global_price_list")
		else None
	)
	_enrich_product_rows_with_components(clean_outlet, [serialized], include_hpp=True)
	return serialized


@frappe.whitelist(methods=["POST"])
def delete_product(outlet: str, name: str) -> dict:
	clean_outlet, clean_name = _require_scoped_record("POS 2 Product", outlet, name, "Produk")
	_assert_not_used_as_active_component(clean_outlet, clean_name)
	reference_checks = [
		("POS 2 Package Item", {"product": clean_name}),
		("POS 2 Package Option", {"product": clean_name}),
		("POS 2 Order Item", {"product": clean_name}),
		("POS 2 Promo", {"target_product": clean_name}),
		("POS 2 Stock Ledger", {"product": clean_name}),
		("POS 2 Stock Entry Item", {"product": clean_name}),
		("POS 2 Purchase Order Item", {"product": clean_name}),
		("POS 2 Purchase Receipt Item", {"product": clean_name}),
	]
	if not any(frappe.db.exists(dt, flt_map) for dt, flt_map in reference_checks):
		frappe.db.delete("POS 2 Price List Item", {"item_type": "Product", "product": clean_name})
	return delete_or_archive("POS 2 Product", clean_name, reference_checks)


@frappe.whitelist(methods=["GET", "POST"])
def list_packages(outlet: str, include_inactive: int = 0) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)
	packages = _list_simple_master(
		"POS 2 Package",
		clean_outlet,
		include_inactive,
		PACKAGE_FIELDS,
		"package_name asc, name asc",
	)
	if not packages:
		return []

	package_names = [row["name"] for row in packages]
	grouped = {key: _fetch_package_children(doctype, fields, key, package_names) for key, doctype, fields in _PACKAGE_CHILD_SPECS}
	effective_pricing = load_effective_pricing(clean_outlet)
	active_pkg_overrides = effective_pricing["package_overrides"]
	active_pkg_sources = effective_pricing["package_sources"]
	for row in packages:
		for key, _, _ in _PACKAGE_CHILD_SPECS:
			row[key] = grouped[key].get(row["name"], [])
		resolved, price_source = resolve_package_selling_price(
			row, active_pkg_overrides, active_pkg_sources
		)
		row["active_price"] = float(resolved) if resolved is not None else None
		row["price_source"] = price_source
		row["price_list_label"] = (
			(active_pkg_sources.get(row["name"]) or {}).get("price_list_name")
			if price_source in ("price_list", "global_price_list")
			else None
		)
	return packages


@frappe.whitelist(methods=["POST"])
def save_package(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_capability(clean_outlet, "can_manage_catalog")
	payload = parse_dict_arg(data, "Data paket")
	doc = _get_or_new_doc("POS 2 Package", clean_outlet, payload.get("name"), "Paket")

	_apply_package_fields(doc, clean_outlet, payload)
	doc.save()
	if doc.image:
		reattach_outlet_file(clean_outlet, doc.image, "POS 2 Package", doc.name)
	return _serialize_package_doc(doc)


@frappe.whitelist(methods=["POST"])
def delete_package(outlet: str, name: str) -> dict:
	_, clean_name = _require_scoped_record("POS 2 Package", outlet, name, "Paket")
	reference_checks = [("POS 2 Order Item", {"package": clean_name})]
	if not any(frappe.db.exists(dt, flt_map) for dt, flt_map in reference_checks):
		frappe.db.delete("POS 2 Price List Item", {"item_type": "Package", "package": clean_name})
	return delete_or_archive("POS 2 Package", clean_name, reference_checks)


@frappe.whitelist(methods=["GET", "POST"])
def list_price_lists(outlet: str, include_inactive: int = 0) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_capability(clean_outlet, "can_manage_catalog")
	filters = {"outlet": clean_outlet}
	if not cint(include_inactive):
		filters["is_active"] = 1
	rows = frappe.get_all(
		"POS 2 Price List",
		filters=filters,
		fields=list(PRICE_LIST_FIELDS),
		order_by="price_list_name asc, name asc",
		limit=LIST_LIMIT,
	)
	active_meta = _get_outlet_active_price_list_meta(clean_outlet)
	active_name = active_meta["name"] if active_meta else None

	counts_by_parent: dict[str, int] = {}
	if rows:
		parent_names = [row["name"] for row in rows]
		child_rows = frappe.get_all(
			"POS 2 Price List Item",
			filters={"parent": ["in", parent_names], "parenttype": "POS 2 Price List"},
			fields=["parent"],
			limit=0,
		)
		for child in child_rows:
			counts_by_parent[child.parent] = counts_by_parent.get(child.parent, 0) + 1

	reference_meta = active_meta
	if reference_meta is None:
		latest = frappe.get_all(
			"POS 2 Price List",
			filters={"outlet": clean_outlet, "is_active": 1},
			fields=["name", "price_list_name"],
			order_by="modified desc, creation desc",
			limit=1,
		)
		if latest:
			reference_meta = {"name": latest[0].name, "price_list_name": latest[0].price_list_name}

	items = [
		{
			**row,
			"item_count": counts_by_parent.get(row["name"], 0),
			"is_current": 1 if active_name and row["name"] == active_name else 0,
		}
		for row in rows
	]
	effective_pricing = load_effective_pricing(clean_outlet)
	return {
		"active_price_list": active_meta,
		"reference_price_list": reference_meta,
		"applicable_global_price_lists": effective_pricing["applicable_global_price_lists"],
		"items": items,
	}


@frappe.whitelist(methods=["GET", "POST"])
def get_price_list(outlet: str, name: str) -> dict:
	clean_outlet, clean_name = _require_scoped_record("POS 2 Price List", outlet, name, "Price list")
	doc = frappe.get_doc("POS 2 Price List", clean_name)
	active_meta = _get_outlet_active_price_list_meta(clean_outlet)
	return _serialize_price_list_doc(doc, active_meta)


@frappe.whitelist(methods=["POST"])
def save_price_list(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_capability(clean_outlet, "can_manage_catalog")
	payload = parse_dict_arg(data, "Data price list")
	doc = _get_or_new_doc("POS 2 Price List", clean_outlet, payload.get("name"), "Price list")

	if "price_list_name" in payload or doc.is_new():
		doc.price_list_name = require_str(payload.get("price_list_name"), "Nama price list")
	if "notes" in payload:
		doc.notes = optional_str(payload.get("notes"), "Catatan")
	if "is_active" in payload:
		doc.is_active = parse_flag(payload["is_active"], "Status aktif")
	elif doc.is_new():
		doc.is_active = 1

	if "items" in payload:
		raw_rows = _require_dict_rows(payload["items"], "Daftar harga")
		normalized_rows = []
		for row in raw_rows:
			raw_price = row.get("price")
			if raw_price is None or (isinstance(raw_price, str) and not raw_price.strip()):
				continue
			item_type = require_str(row.get("item_type"), "Tipe item")
			price_val = parse_float(raw_price, "Harga jual")
			if item_type == "Product":
				normalized_rows.append(
					{
						"item_type": "Product",
						"product": require_str(row.get("product"), "Produk"),
						"package": None,
						"price": price_val,
					}
				)
			elif item_type == "Package":
				normalized_rows.append(
					{
						"item_type": "Package",
						"product": None,
						"package": require_str(row.get("package"), "Paket"),
						"price": price_val,
					}
				)
			else:
				frappe.throw("Tipe item harus Product atau Package.", frappe.ValidationError)
		doc.set("items", normalized_rows)

	doc.save()

	if "activate" in payload:
		should_activate = bool(parse_flag(payload["activate"], "Aktifkan price list"))
		if should_activate:
			if not cint(doc.is_active):
				frappe.throw(
					"Price list yang nonaktif tidak dapat langsung diaktifkan di kasir.",
					frappe.ValidationError,
				)
			frappe.db.set_value(
				"POS 2 Outlet",
				clean_outlet,
				"active_price_list",
				doc.name,
				update_modified=False,
			)
		else:
			current_active = frappe.db.get_value("POS 2 Outlet", clean_outlet, "active_price_list")
			if current_active == doc.name:
				frappe.db.set_value(
					"POS 2 Outlet",
					clean_outlet,
					"active_price_list",
					None,
					update_modified=False,
				)

	active_meta = _get_outlet_active_price_list_meta(clean_outlet)
	return _serialize_price_list_doc(doc, active_meta)


@frappe.whitelist(methods=["POST"])
def set_active_price_list(outlet: str, price_list: str | None = None) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_capability(clean_outlet, "can_manage_catalog")
	clean_pl = optional_str(price_list, "Price list")

	if not clean_pl:
		frappe.db.set_value(
			"POS 2 Outlet",
			clean_outlet,
			"active_price_list",
			None,
			update_modified=False,
		)
		return {"active_price_list": None}

	pl_row = frappe.db.get_value(
		"POS 2 Price List",
		clean_pl,
		["name", "outlet", "price_list_name", "is_active"],
		as_dict=True,
	)
	if not pl_row or pl_row.outlet != clean_outlet:
		frappe.throw("Price list tidak ditemukan di outlet ini.", frappe.ValidationError)
	if not cint(pl_row.is_active):
		frappe.throw("Price list nonaktif tidak dapat digunakan di kasir.", frappe.ValidationError)

	frappe.db.set_value(
		"POS 2 Outlet",
		clean_outlet,
		"active_price_list",
		pl_row.name,
		update_modified=False,
	)
	return {
		"active_price_list": {
			"name": pl_row.name,
			"price_list_name": pl_row.price_list_name,
		}
	}


@frappe.whitelist(methods=["POST"])
def delete_price_list(outlet: str, name: str) -> dict:
	clean_outlet, clean_name = _require_scoped_record("POS 2 Price List", outlet, name, "Price list")
	current = frappe.db.get_value("POS 2 Outlet", clean_outlet, "active_price_list")
	if current == clean_name:
		frappe.db.set_value(
			"POS 2 Outlet",
			clean_outlet,
			"active_price_list",
			None,
			update_modified=False,
		)
	frappe.delete_doc("POS 2 Price List", clean_name)
	return {
		"action": "deleted",
		"name": clean_name,
		"active_price_list": _get_outlet_active_price_list_meta(clean_outlet),
	}


@frappe.whitelist(methods=["GET", "POST"])
def list_global_price_lists(include_inactive: int = 0) -> dict:
	access = require_capability(None, "can_manage_global_price_lists")
	return global_price_list.list_global_price_lists_for_actor(
		access,
		include_inactive=bool(parse_flag(include_inactive, "Tampilkan nonaktif")),
	)


@frappe.whitelist(methods=["GET", "POST"])
def get_global_price_list(name: str) -> dict:
	access = require_capability(None, "can_manage_global_price_lists")
	return global_price_list.get_global_price_list_for_actor(access, name)


@frappe.whitelist(methods=["GET", "POST"])
def list_global_price_list_catalog(
	outlets: list | str | None = None,
	apply_to_all_outlets: int = 0,
) -> dict:
	access = require_capability(None, "can_manage_global_price_lists")
	return global_price_list.list_merged_catalog_for_global_price_list(
		access,
		outlets=outlets,
		apply_to_all_outlets=apply_to_all_outlets,
	)


@frappe.whitelist(methods=["GET", "POST"])
def get_price_group_items(price_group: str) -> dict:
	require_any_capability(None, ("can_manage_global_price_lists", "can_copy_erpnext_items"))
	return erpnext_import.load_price_group_items(price_group)


@frappe.whitelist(methods=["POST"])
def save_global_price_list(data: dict | str) -> dict:
	access = require_capability(None, "can_manage_global_price_lists")
	payload = parse_dict_arg(data, "Data price list global")
	return global_price_list.save_global_price_list_for_actor(access, payload)


@frappe.whitelist(methods=["POST"])
def delete_global_price_list(name: str) -> dict:
	access = require_capability(None, "can_manage_global_price_lists")
	return global_price_list.delete_global_price_list_for_actor(access, name)


@frappe.whitelist(methods=["POST"])
def upload_media(
	outlet: str,
	purpose: str = "image",
	attached_to_doctype: str | None = None,
	attached_to_name: str | None = None,
) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_any_capability(
		clean_outlet,
		(
			"can_manage_catalog",
			"can_manage_inventory",
			"can_manage_purchasing",
			"can_manage_expenses",
			"can_manage_outlet_settings",
		),
	)
	clean_purpose = require_str(purpose, "Tujuan unggahan")
	target_doctype = optional_str(attached_to_doctype, "Tipe dokumen target")
	target_name = optional_str(attached_to_name, "Dokumen target")

	request = getattr(frappe, "request", None)
	upload = request.files.get("file") if request and getattr(request, "files", None) else None
	if upload is None:
		frappe.throw("File unggahan wajib dikirim pada field 'file'.", frappe.ValidationError)

	# Cap read at limit + 1 so oversized uploads fail without exhausting memory.
	content = upload.read(MAX_UPLOAD_BYTES + 1)
	return save_private_outlet_file(
		clean_outlet,
		upload.filename or "",
		content,
		purpose=clean_purpose,
		attached_to_doctype=target_doctype,
		attached_to_name=target_name,
	)


@frappe.whitelist(methods=["GET", "POST"])
def list_payment_methods(outlet: str, include_inactive: int = 0) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)
	return _list_simple_master(
		"POS 2 Payment Method",
		clean_outlet,
		include_inactive,
		PAYMENT_METHOD_FIELDS,
		"sort_order asc, method_name asc",
	)


@frappe.whitelist(methods=["POST"])
def save_payment_method(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_capability(clean_outlet, "can_manage_catalog")
	payload = parse_dict_arg(data, "Data metode pembayaran")
	doc = _get_or_new_doc("POS 2 Payment Method", clean_outlet, payload.get("name"), "Metode pembayaran")
	_apply_required_name(doc, payload, "method_name", "Nama metode pembayaran")
	_apply_required_name(doc, payload, "payment_category", "Kategori pembayaran")
	_apply_optional_text(doc, payload, (("icon", "Ikon"),))
	if "is_default" in payload:
		doc.is_default = _parse_flag(payload["is_default"], "Default metode pembayaran")
	_apply_common_flags(doc, payload, with_sort_order=True)
	doc.save()
	return _serialize_doc(doc, PAYMENT_METHOD_FIELDS)


@frappe.whitelist(methods=["POST"])
def reorder_payment_methods(outlet: str, ordered_names: list | str) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	require_capability(clean_outlet, "can_manage_catalog")
	clean_names = _validate_ordered_outlet_names(
		"POS 2 Payment Method",
		clean_outlet,
		ordered_names,
		"Metode pembayaran",
	)
	for idx, method_name in enumerate(clean_names, start=1):
		frappe.db.set_value("POS 2 Payment Method", method_name, "sort_order", idx * 10)
	return list_payment_methods(clean_outlet, include_inactive=1)


@frappe.whitelist(methods=["POST"])
def delete_payment_method(outlet: str, name: str) -> dict:
	_, clean_name = _require_scoped_record("POS 2 Payment Method", outlet, name, "Metode pembayaran")
	return delete_or_archive(
		"POS 2 Payment Method",
		clean_name,
		[
			("POS 2 Order", {"payment_method": clean_name}),
			("POS 2 Shift Payment", {"payment_method": clean_name}),
		],
		extra_archive_fields={"is_default": 0},
	)


@frappe.whitelist(methods=["GET", "POST"])
def list_promos(outlet: str, include_inactive: int = 0) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	require_capability(clean_outlet, "can_manage_catalog")
	return _list_simple_master(
		"POS 2 Promo",
		clean_outlet,
		include_inactive,
		PROMO_FIELDS,
		"promo_name asc, name asc",
	)


@frappe.whitelist(methods=["POST"])
def save_promo(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_capability(clean_outlet, "can_manage_catalog")
	payload = parse_dict_arg(data, "Data promo")
	doc = _get_or_new_doc("POS 2 Promo", clean_outlet, payload.get("name"), "Promo")
	_apply_required_name(doc, payload, "promo_name", "Nama promo")
	if "scope" in payload:
		doc.scope = require_str(payload.get("scope"), "Cakupan promo")
	_apply_discount_fields(doc, payload)
	_apply_optional_links(
		doc,
		payload,
		(("target_category", "Target kategori"), ("target_product", "Target produk")),
	)
	if "auto_apply" in payload:
		doc.auto_apply = _parse_flag(payload["auto_apply"], "Auto apply")
	_apply_common_flags(doc, payload)
	doc.save()
	return _serialize_doc(doc, PROMO_FIELDS)


@frappe.whitelist(methods=["POST"])
def delete_promo(outlet: str, name: str) -> dict:
	_, clean_name = _require_scoped_record("POS 2 Promo", outlet, name, "Promo")
	return delete_or_archive("POS 2 Promo", clean_name, [("POS 2 Order", {"promo": clean_name})])


@frappe.whitelist(methods=["GET", "POST"])
def list_coupons(outlet: str, include_inactive: int = 0) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	require_capability(clean_outlet, "can_manage_catalog")
	return _list_simple_master(
		"POS 2 Coupon",
		clean_outlet,
		include_inactive,
		COUPON_FIELDS,
		"coupon_code asc, name asc",
	)


@frappe.whitelist(methods=["POST"])
def save_coupon(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_capability(clean_outlet, "can_manage_catalog")
	payload = parse_dict_arg(data, "Data kupon")
	doc = _get_or_new_doc("POS 2 Coupon", clean_outlet, payload.get("name"), "Kupon")
	# Allowlist only; never permit client override of outlet or used_count.
	_apply_required_name(doc, payload, "coupon_code", "Kode kupon")
	_apply_optional_text(doc, payload, (("description", "Deskripsi"),))
	_apply_discount_fields(doc, payload)
	if "max_uses" in payload:
		doc.max_uses = _parse_optional_int(payload["max_uses"], "Maksimum pemakaian", default=0)
	_apply_common_flags(doc, payload)
	doc.save()
	return _serialize_doc(doc, COUPON_FIELDS)


@frappe.whitelist(methods=["POST"])
def delete_coupon(outlet: str, name: str) -> dict:
	_, clean_name = _require_scoped_record("POS 2 Coupon", outlet, name, "Kupon")
	if cint(frappe.db.get_value("POS 2 Coupon", clean_name, "used_count")) > 0:
		doc = frappe.get_doc("POS 2 Coupon", clean_name)
		doc.is_active = 0
		doc.save()
		return {"action": "archived", "name": clean_name}
	return delete_or_archive("POS 2 Coupon", clean_name, [("POS 2 Order", {"coupon": clean_name})])


@frappe.whitelist(methods=["GET", "POST"])
def list_customers(
	outlet: str,
	search: str | None = None,
	include_inactive: int = 0,
) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)
	return _list_searchable_master(
		"POS 2 Customer",
		clean_outlet,
		CUSTOMER_FIELDS,
		("customer_name", "phone"),
		("customer_name", "name"),
		search=search,
		include_inactive=include_inactive,
	)


@frappe.whitelist(methods=["POST"])
def save_customer(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	payload = parse_dict_arg(data, "Data pelanggan")
	name = optional_str(payload.get("name"), "ID pelanggan")
	# Cashiers may create new customers, but updating an existing customer requires catalog management.
	if name:
		require_capability(clean_outlet, "can_manage_catalog")
	else:
		require_any_capability(clean_outlet, ("can_sell", "can_manage_catalog"))
	doc = _get_or_new_doc("POS 2 Customer", clean_outlet, name, "Pelanggan")
	_apply_required_name(doc, payload, "customer_name", "Nama pelanggan")
	_apply_optional_text(doc, payload, (("phone", "Nomor telepon"), ("notes", "Catatan")))
	_apply_common_flags(doc, payload)
	doc.save()
	return _serialize_doc(doc, CUSTOMER_FIELDS)


@frappe.whitelist(methods=["POST"])
def delete_customer(outlet: str, name: str) -> dict:
	_, clean_name = _require_scoped_record("POS 2 Customer", outlet, name, "Pelanggan")
	return delete_or_archive("POS 2 Customer", clean_name, [("POS 2 Order", {"customer": clean_name})])


@frappe.whitelist(methods=["GET", "POST"])
def get_customer_history(outlet: str, customer: str, limit: int = 50) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	clean_customer = require_str(customer, "Pelanggan")
	require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)
	_assert_doc_in_outlet("POS 2 Customer", clean_customer, clean_outlet, "Pelanggan")
	parsed_limit = _parse_optional_int(limit, "Batas data", default=50)
	clamped_limit = max(1, min(200, parsed_limit))
	return frappe.get_all(
		"POS 2 Order",
		filters={"outlet": clean_outlet, "customer": clean_customer},
		fields=list(CUSTOMER_HISTORY_FIELDS),
		order_by="order_datetime desc, creation desc",
		limit=clamped_limit,
	)


_list_simple_master = list_simple_master


def _list_searchable_master(
	doctype: str,
	outlet: str,
	fields: tuple[str, ...],
	search_fields: tuple[str, ...],
	order_fields: tuple[str, ...],
	*,
	search: str | None = None,
	include_inactive: int = 0,
) -> list:
	clean_search = optional_str(search, "Pencarian")
	table = frappe.qb.DocType(doctype)
	query = frappe.qb.from_(table).select(*(table[f] for f in fields)).where(table.outlet == outlet)
	if not cint(include_inactive):
		query = query.where(table.is_active == 1)
	if clean_search:
		pattern = f"%{_escape_like(clean_search)}%"
		condition = table[search_fields[0]].like(pattern)
		for fieldname in search_fields[1:]:
			condition = condition | table[fieldname].like(pattern)
		query = query.where(condition)
	for fieldname in order_fields:
		query = query.orderby(table[fieldname], order=Order.asc)
	return query.limit(LIST_LIMIT).run(as_dict=True)


def _validate_ordered_outlet_names(
	doctype: str,
	outlet: str,
	raw_names: list | str,
	label: str,
) -> list[str]:
	items = parse_list_arg(raw_names, f"Urutan {label.lower()}")
	clean_names: list[str] = []
	seen: set[str] = set()
	for raw_name in items:
		clean_name = require_str(raw_name, f"ID {label.lower()}")
		if clean_name in seen:
			frappe.throw(
				f"Daftar {label.lower()} tidak boleh berisi duplikat.",
				frappe.ValidationError,
			)
		seen.add(clean_name)
		clean_names.append(clean_name)

	if not clean_names:
		frappe.throw(
			f"Daftar urutan {label.lower()} tidak boleh kosong.",
			frappe.ValidationError,
		)

	# Validate all names before mutating any sort_order to avoid partial updates.
	rows = frappe.get_all(
		doctype,
		filters={"name": ["in", clean_names]},
		fields=["name", "outlet"],
		limit=0,
	)
	outlet_by_name = {row.name: row.outlet for row in rows}
	for name in clean_names:
		row_outlet = outlet_by_name.get(name)
		if row_outlet is None:
			frappe.throw(f"{label} '{name}' tidak ditemukan.", frappe.DoesNotExistError)
		if row_outlet != outlet:
			frappe.throw(f"{label} '{name}' bukan milik outlet {outlet}.", frappe.PermissionError)
	return clean_names


def _apply_discount_fields(doc, payload: dict) -> None:
	if "discount_type" in payload:
		doc.discount_type = require_str(payload.get("discount_type"), "Tipe diskon")
	if "discount_value" in payload:
		doc.discount_value = _parse_float(payload["discount_value"], "Nilai diskon")
	if "max_discount_amount" in payload:
		doc.max_discount_amount = _parse_float(payload["max_discount_amount"], "Maksimum diskon")
	if "min_order_amount" in payload:
		doc.min_order_amount = _parse_float(payload["min_order_amount"], "Minimum belanja")
	_apply_optional_links(
		doc,
		payload,
		(("valid_from", "Tanggal mulai"), ("valid_upto", "Tanggal berakhir")),
	)


_require_scoped_record = require_scoped_record
_assert_doc_in_outlet = assert_doc_in_outlet
_get_or_new_doc = get_or_new_outlet_doc
_apply_required_name = apply_required_name
_apply_optional_text = apply_optional_text
_apply_common_flags = apply_common_flags


def _apply_optional_links(doc, payload: dict, specs: tuple[tuple[str, str], ...]) -> None:
	for fieldname, label in specs:
		if fieldname in payload:
			doc.set(fieldname, optional_str(payload[fieldname], label))


def _apply_product_fields(doc, outlet: str, payload: dict) -> None:
	# Allowlist only; never permit client override of outlet or current_stock.
	_apply_required_name(doc, payload, "product_name", "Nama produk")
	_apply_optional_links(doc, payload, (("sku", "SKU"), ("category", "Kategori"), ("unit", "Satuan")))
	_apply_optional_text(
		doc,
		payload,
		(
			("barcode", "Barcode"),
			("hq_item_code", "Kode item HQ"),
			("purchase_uom", "Satuan beli"),
			("description", "Deskripsi"),
		),
	)
	if "purchase_conversion_factor" in payload:
		raw_cf = payload["purchase_conversion_factor"]
		if raw_cf is None or (isinstance(raw_cf, str) and not raw_cf.strip()):
			doc.purchase_conversion_factor = 1.0
		else:
			doc.purchase_conversion_factor = _parse_float(raw_cf, "Isi per satuan beli")
	if "price" in payload:
		doc.price = _parse_float(payload["price"], "Harga jual")
	if "hpp" in payload:
		doc.hpp = _parse_float(payload["hpp"], "HPP")
	if "track_stock" in payload:
		doc.track_stock = _parse_flag(payload["track_stock"], "Lacak stok")
	if "show_in_pos" in payload:
		doc.show_in_pos = _parse_flag(payload["show_in_pos"], "Tampil di Kasir")
	elif doc.is_new():
		doc.show_in_pos = 1
	if not doc.unit and payload.get("hq_unit_name"):
		hq_unit_name = optional_str(payload.get("hq_unit_name"), "Satuan HQ")
		if hq_unit_name:
			doc.unit = ensure_outlet_unit(outlet, hq_unit_name)
	if "component_mode" in payload:
		raw_mode = optional_str(payload.get("component_mode"), "Mode komposisi") or "Auto"
		doc.component_mode = raw_mode
	elif doc.is_new():
		doc.component_mode = "Auto"
	if "components" in payload:
		raw_components = payload["components"]
		if raw_components is None:
			doc.set("components", [])
		else:
			comp_rows = _require_dict_rows(raw_components, "Bahan baku produk")
			parsed_components = []
			for idx, raw_row in enumerate(comp_rows, start=1):
				ingredient = require_str(raw_row.get("ingredient"), f"Bahan baku baris ke-{idx}")
				qty = _parse_float(raw_row.get("qty"), f"Qty bahan baris ke-{idx}")
				if qty <= 0:
					frappe.throw(
						f"Qty bahan baku baris ke-{idx} harus lebih dari 0.",
						frappe.ValidationError,
					)
				parsed_components.append({"ingredient": ingredient, "qty": qty})
			doc.set("components", parsed_components)
	if "image" in payload:
		doc.image = validate_outlet_media_url(outlet, payload["image"], "Gambar")
	_apply_common_flags(doc, payload, with_sort_order=True)
	_validate_unique_hq_item_code(outlet, doc)


def _apply_manual_stock_adjustment(outlet: str, doc, raw_manual_stock) -> None:
	if raw_manual_stock is None or (isinstance(raw_manual_stock, str) and not raw_manual_stock.strip()):
		return
	if isinstance(raw_manual_stock, bool):
		frappe.throw("Stok saat ini harus berupa angka.", frappe.ValidationError)
	try:
		target_qty = Decimal(str(raw_manual_stock).strip())
	except (InvalidOperation, TypeError, ValueError):
		frappe.throw("Stok saat ini harus berupa angka yang valid.", frappe.ValidationError)
	if not target_qty.is_finite() or target_qty < Decimal("0"):
		frappe.throw("Stok saat ini tidak boleh negatif.", frappe.ValidationError)
	target_qty = target_qty.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)

	if not cint(doc.track_stock):
		return
	has_auto_components = bool(doc.get("components")) and ((doc.component_mode or "Auto") == "Auto")
	if is_production_bom_enabled(outlet) and has_auto_components:
		frappe.throw(
			"Produk dengan pemotongan bahan otomatis tidak dapat diubah stoknya secara manual.",
			frappe.ValidationError,
		)

	current_qty = Decimal(str(doc.current_stock or 0)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
	delta = (target_qty - current_qty).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
	if delta == Decimal("0"):
		return

	unit_cost = Decimal(str(doc.hpp or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
	total_cost = (abs(delta) * unit_cost).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
	posting_dt = now_datetime()
	savepoint = "pos2_manual_product_stock"
	frappe.db.savepoint(savepoint)
	try:
		entry_no = next_document_number(
			"POS 2 Stock Entry",
			"entry_no",
			outlet,
			"SE",
			getdate(posting_dt),
		)
		entry_doc = frappe.get_doc(
			{
				"doctype": "POS 2 Stock Entry",
				"entry_no": entry_no,
				"outlet": outlet,
				"entry_type": "Adjustment",
				"posting_datetime": posting_dt,
				"reason": "Penyesuaian stok manual",
				"notes": "Input stok manual dari Katalog Produk",
				"status": "Posted",
				"total_amount": float(total_cost),
				"created_by": frappe.session.user,
				"items": [
					{
						"product": doc.name,
						"qty": float(delta),
						"system_qty": float(current_qty),
						"actual_qty": float(target_qty),
						"unit_cost": float(unit_cost),
						"total_cost": float(total_cost),
					}
				],
			}
		).insert(ignore_permissions=True)
		apply_stock_movements(
			outlet,
			[
				{
					"product": doc.name,
					"qty_change": float(delta),
					"unit_cost": float(unit_cost),
					"notes": "Penyesuaian stok manual",
				}
			],
			voucher_type="POS 2 Stock Entry",
			voucher_no=entry_doc.name,
			posting_datetime=posting_dt,
			allow_negative=False,
			update_hpp=False,
			notes="Penyesuaian stok manual",
		)
		doc.current_stock = float(target_qty)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise


def load_product_components(outlet: str, product_ids, *, auto_only: bool = False) -> dict[str, list[dict]]:
	"""Bulk-load stock components for the given outlet products, enriched with live ingredient state."""
	unique_ids = list(dict.fromkeys(pid for pid in (product_ids or []) if pid))
	if not unique_ids:
		return {}
	if auto_only:
		mode_rows = frappe.get_all(
			"POS 2 Product",
			filters={"outlet": outlet, "name": ["in", unique_ids]},
			fields=["name", "component_mode"],
			limit=len(unique_ids),
		)
		unique_ids = [
			row.name for row in mode_rows if ((row.component_mode or "Auto").strip() or "Auto") == "Auto"
		]
		if not unique_ids:
			return {}
	comp_rows = frappe.get_all(
		"POS 2 Product Component",
		filters={"parenttype": "POS 2 Product", "parent": ["in", unique_ids]},
		fields=["parent", "ingredient", "qty", "idx"],
		order_by="parent asc, idx asc",
		limit=0,
	)
	if not comp_rows:
		return {}

	ing_ids = list(dict.fromkeys(row.ingredient for row in comp_rows if row.ingredient))
	ing_rows = frappe.get_all(
		"POS 2 Product",
		filters={"outlet": outlet, "name": ["in", ing_ids]},
		fields=["name", "product_name", "unit", "hpp", "current_stock", "track_stock", "is_active"],
		limit=len(ing_ids),
	)
	ing_by_id = {row.name: row for row in ing_rows}
	unit_ids = list(dict.fromkeys(row.unit for row in ing_rows if row.unit))
	unit_names: dict[str, str] = {}
	if unit_ids:
		unit_rows = frappe.get_all(
			"POS 2 Unit",
			filters={"outlet": outlet, "name": ["in", unit_ids]},
			fields=["name", "unit_name"],
			limit=len(unit_ids),
		)
		unit_names = {u.name: (u.unit_name or "").strip() for u in unit_rows}

	grouped: dict[str, list[dict]] = {}
	for row in comp_rows:
		ing = ing_by_id.get(row.ingredient)
		if not ing:
			continue
		qty_dec = Decimal(str(row.qty or 0))
		if qty_dec <= Decimal("0"):
			continue
		grouped.setdefault(row.parent, []).append(
			{
				"ingredient": ing.name,
				"product": ing.name,
				"ingredient_name": ing.product_name,
				"product_name": ing.product_name,
				"unit": ing.unit,
				"unit_name": unit_names.get(ing.unit, "") if ing.unit else "",
				"qty": qty_dec,
				"hpp": Decimal(str(ing.hpp or 0)),
				"current_stock": Decimal(str(ing.current_stock or 0)),
				"track_stock": cint(ing.track_stock),
				"is_active": cint(ing.is_active),
			}
		)
	return grouped


def compute_component_availability(components: list[dict]) -> tuple[float | None, float]:
	if not components:
		return None, 0.0
	raw_hpp = sum((ing["qty"] * ing["hpp"] for ing in components), Decimal("0"))
	estimated_hpp = float(raw_hpp.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
	tracked = [ing for ing in components if cint(ing["track_stock"]) and ing["qty"] > Decimal("0")]
	if not tracked:
		return None, estimated_hpp
	max_units = min(int(ing["current_stock"] // ing["qty"]) for ing in tracked)
	return float(max(0, max_units)), estimated_hpp


def _enrich_product_rows_with_components(outlet: str, rows: list[dict], *, include_hpp: bool) -> None:
	if not rows:
		return
	comp_map = load_product_components(outlet, [row["name"] for row in rows])
	for row in rows:
		comps = comp_map.get(row["name"]) or []
		available, est_hpp = compute_component_availability(comps)
		row["component_mode"] = (row.get("component_mode") or "Auto").strip() or "Auto"
		row["has_components"] = 1 if comps else 0
		row["available_from_components"] = available
		if include_hpp:
			row["estimated_component_hpp"] = est_hpp
		row["components"] = [
			{
				"ingredient": c["ingredient"],
				"ingredient_name": c["ingredient_name"],
				"unit_name": c["unit_name"],
				"qty": float(c["qty"]),
				"current_stock": float(c["current_stock"]),
				**({"hpp": float(c["hpp"])} if include_hpp else {}),
			}
			for c in comps
		]


def _assert_not_used_as_active_component(outlet: str, product_name: str) -> None:
	used = frappe.db.sql(
		"""
		SELECT p.product_name
		FROM `tabPOS 2 Product Component` c
		INNER JOIN `tabPOS 2 Product` p ON p.name = c.parent
		WHERE c.parenttype = 'POS 2 Product'
		AND c.ingredient = %s
		AND p.outlet = %s
		AND p.is_active = 1
		LIMIT 1
		""",
		(product_name, outlet),
		as_dict=True,
	)
	if used:
		frappe.throw(
			f"Produk ini sedang dipakai sebagai bahan baku pada produk aktif '{used[0].product_name}'. "
			"Hapus dari daftar bahan produk tersebut terlebih dahulu.",
			frappe.ValidationError,
		)


def _validate_unique_hq_item_code(outlet: str, doc) -> None:
	code = (doc.hq_item_code or "").strip()
	if not code:
		return
	existing = frappe.get_all(
		"POS 2 Product",
		filters={"outlet": outlet, "hq_item_code": ["is", "set"]},
		fields=["name", "product_name", "hq_item_code"],
		limit=0,
	)
	target_key = code.lower()
	for row in existing:
		if row.name == doc.name:
			continue
		if (row.hq_item_code or "").strip().lower() == target_key:
			frappe.throw(
				f"Kode item HQ '{code}' sudah terhubung ke produk '{row.product_name}' pada outlet ini.",
				frappe.ValidationError,
			)


def _fetch_local_products_by_hq_code(outlet: str) -> dict[str, dict]:
	rows = frappe.get_all(
		"POS 2 Product",
		filters={"outlet": outlet, "hq_item_code": ["is", "set"]},
		fields=["name", "product_name", "price", "hpp", "show_in_pos", "is_active", "hq_item_code", "unit"],
		limit=0,
	)
	matched: dict[str, dict] = {}
	for row in rows:
		code_key = (row.hq_item_code or "").strip().lower()
		if not code_key:
			continue
		# Prefer active match if an archived duplicate ever exists.
		if code_key in matched and cint(matched[code_key]["is_active"]):
			continue
		matched[code_key] = {
			"name": row.name,
			"product_name": row.product_name,
			"price": flt(row.price),
			"hpp": flt(row.hpp),
			"show_in_pos": cint(row.show_in_pos),
			"is_active": cint(row.is_active),
			"unit": row.unit,
		}
	return matched


def _apply_package_fields(doc, outlet: str, payload: dict) -> None:
	_apply_required_name(doc, payload, "package_name", "Nama paket")
	_apply_optional_links(
		doc,
		payload,
		(("category", "Kategori"), ("valid_from", "Tanggal mulai"), ("valid_upto", "Tanggal berakhir")),
	)
	_apply_optional_text(doc, payload, (("description", "Deskripsi"),))
	if "base_price" in payload:
		doc.base_price = _parse_float(payload["base_price"], "Harga dasar paket")
	if "image" in payload:
		doc.image = validate_outlet_media_url(outlet, payload["image"], "Gambar")
	_apply_common_flags(doc, payload)

	if "items" in payload:
		rows = _require_dict_rows(payload["items"], "Komponen paket")
		doc.set(
			"items",
			[
				{
					"product": require_str(r.get("product"), "Produk komponen"),
					**({"qty": _parse_float(r["qty"], "Qty komponen paket")} if "qty" in r else {}),
				}
				for r in rows
			],
		)
	if "groups" in payload:
		rows = _require_dict_rows(payload["groups"], "Grup pilihan")
		doc.set(
			"groups",
			[
				{
					"group_title": require_str(r.get("group_title"), "Judul grup"),
					"min_select": _parse_optional_int(r.get("min_select"), "Min pilihan", default=0),
					"max_select": _parse_optional_int(r.get("max_select"), "Max pilihan", default=1),
					"sort_order": _parse_optional_int(r.get("sort_order"), "Urutan grup", default=0),
				}
				for r in rows
			],
		)
	if "options" in payload:
		rows = _require_dict_rows(payload["options"], "Opsi pilihan")
		doc.set(
			"options",
			[
				{
					"group_title": require_str(r.get("group_title"), "Judul grup opsi"),
					"product": require_str(r.get("product"), "Produk opsi"),
					"extra_price": _parse_float(r["extra_price"], "Harga tambahan opsi")
					if "extra_price" in r
					else 0.0,
				}
				for r in rows
			],
		)


def _require_dict_rows(raw_value, label: str) -> list[dict]:
	rows = parse_list_arg(raw_value, label)
	for row in rows:
		if not isinstance(row, dict):
			frappe.throw(f"Setiap baris {label.lower()} harus berupa objek JSON.", frappe.ValidationError)
	return rows


def fetch_package_children(doctype: str, fields: list[str], parentfield: str, parents: list[str]) -> dict[str, list]:
	rows = frappe.get_all(
		doctype,
		filters={"parent": ["in", parents], "parenttype": "POS 2 Package", "parentfield": parentfield},
		fields=fields,
		order_by="parent asc, idx asc",
		limit=0,
	)
	grouped: dict[str, list] = {}
	for row in rows:
		parent = row.pop("parent")
		grouped.setdefault(parent, []).append(row)
	return grouped


_fetch_package_children = fetch_package_children
_serialize_doc = serialize_doc_fields


def _serialize_package_doc(doc) -> dict:
	data = _serialize_doc(doc, PACKAGE_FIELDS)
	for key, _, fields in _PACKAGE_CHILD_SPECS:
		child_fields = [f for f in fields if f != "parent"]
		data[key] = [{f: row.get(f) for f in child_fields} for row in (doc.get(key) or [])]
	return data


def _get_outlet_active_price_list_meta(outlet: str) -> dict | None:
	return get_outlet_active_price_list_meta(outlet)


def _load_outlet_active_prices(outlet: str) -> tuple[dict[str, float], dict[str, float]]:
	_, prod_prices, pkg_prices = load_outlet_active_price_floats(outlet)
	return prod_prices, pkg_prices


def _serialize_price_list_doc(doc, active_meta: dict | None) -> dict:
	data = _serialize_doc(doc, PRICE_LIST_FIELDS)
	data["items"] = [
		{field: row.get(field) for field in PRICE_LIST_ITEM_FIELDS}
		for row in (doc.get("items") or [])
	]
	data["item_count"] = len(data["items"])
	data["is_current"] = 1 if active_meta and active_meta["name"] == doc.name else 0
	data["active_price_list"] = active_meta
	return data


_escape_like = escape_like


# Keep Phase 2 internal aliases so existing imports across api modules stay intact.
_parse_float = parse_float
_parse_optional_int = parse_optional_int
_parse_flag = parse_flag
