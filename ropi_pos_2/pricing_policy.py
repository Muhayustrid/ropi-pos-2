from decimal import Decimal, InvalidOperation

import frappe
from frappe import _
from frappe.utils import cint, flt

_ZERO = Decimal("0")


def get_outlet_active_price_list_meta(outlet: str) -> dict | None:
	"""Return active local price list metadata for an outlet, or None if unset/inactive."""
	if not outlet:
		return None
	active_name = frappe.db.get_value("POS 2 Outlet", outlet, "active_price_list")
	return _resolve_price_list_meta(outlet, active_name)


def load_effective_pricing(outlet_or_doc) -> dict:
	"""Resolve 4-tier effective pricing overrides for an outlet:
	1. Active Local Price List (highest)
	2. Global Price List targeting Selected Outlets (priority asc, modified asc -> highest/latest wins)
	3. Global Price List targeting All Outlets (priority asc, modified asc -> highest/latest wins)
	4. Base product.price / package.base_price (resolved in resolve_*_selling_price)
	"""
	if isinstance(outlet_or_doc, str):
		outlet_code = outlet_or_doc
		active_name = frappe.db.get_value("POS 2 Outlet", outlet_code, "active_price_list")
	elif outlet_or_doc:
		outlet_code = outlet_or_doc.get("name") or outlet_or_doc.get("outlet_code") or ""
		active_name = outlet_or_doc.get("active_price_list")
	else:
		return _empty_effective_pricing()

	if not outlet_code:
		return _empty_effective_pricing()

	product_overrides: dict[str, Decimal] = {}
	package_overrides: dict[str, Decimal] = {}
	product_sources: dict[str, dict] = {}
	package_sources: dict[str, dict] = {}

	applicable_globals = _apply_global_price_lists(
		outlet_code,
		product_overrides,
		package_overrides,
		product_sources,
		package_sources,
	)

	meta = _resolve_price_list_meta(outlet_code, active_name)
	if meta:
		rows = frappe.get_all(
			"POS 2 Price List Item",
			filters={"parent": meta["name"], "parenttype": "POS 2 Price List"},
			fields=["item_type", "product", "package", "price"],
			limit=0,
		)
		local_source = {
			"source": "price_list",
			"price_list": meta["name"],
			"price_list_name": meta["price_list_name"],
		}
		for row in rows:
			price_dec = _to_price_decimal(row.price)
			if row.item_type == "Product" and row.product:
				product_overrides[row.product] = price_dec
				product_sources[row.product] = local_source
			elif row.item_type == "Package" and row.package:
				package_overrides[row.package] = price_dec
				package_sources[row.package] = local_source

	return {
		"active_price_list": meta,
		"applicable_global_price_lists": applicable_globals,
		"product_overrides": product_overrides,
		"package_overrides": package_overrides,
		"product_sources": product_sources,
		"package_sources": package_sources,
	}


def load_active_price_list_overrides(
	outlet_or_doc,
) -> tuple[dict | None, dict[str, Decimal], dict[str, Decimal]]:
	"""Load effective price overrides (local + applicable global price lists) for an outlet."""
	effective = load_effective_pricing(outlet_or_doc)
	return (
		effective["active_price_list"],
		effective["product_overrides"],
		effective["package_overrides"],
	)


def resolve_product_selling_price(
	product_row: dict,
	product_overrides: dict[str, Decimal] | None = None,
	product_sources: dict[str, dict] | None = None,
) -> tuple[Decimal | None, str]:
	"""Resolve product selling price: local/global price list override first, then direct product.price > 0."""
	prod_name = product_row.get("name")
	if product_overrides and prod_name in product_overrides:
		source = (product_sources or {}).get(prod_name, {}).get("source") or "price_list"
		return product_overrides[prod_name], source
	direct_price = _to_price_decimal(product_row.get("price"))
	if direct_price > _ZERO:
		return direct_price, "product"
	return None, "unpriced"


def resolve_package_selling_price(
	package_row: dict,
	package_overrides: dict[str, Decimal] | None = None,
	package_sources: dict[str, dict] | None = None,
) -> tuple[Decimal | None, str]:
	"""Resolve package selling price: local/global price list override first, then direct package.base_price > 0."""
	pkg_name = package_row.get("name")
	if package_overrides and pkg_name in package_overrides:
		source = (package_sources or {}).get(pkg_name, {}).get("source") or "price_list"
		return package_overrides[pkg_name], source
	direct_price = _to_price_decimal(package_row.get("base_price"))
	if direct_price > _ZERO:
		return direct_price, "product"
	return None, "unpriced"


def load_outlet_active_price_floats(outlet: str) -> tuple[dict | None, dict[str, float], dict[str, float]]:
	"""Convenience float projection for catalog list endpoints."""
	meta, prod_map, pkg_map = load_active_price_list_overrides(outlet)
	return (
		meta,
		{k: flt(v) for k, v in prod_map.items()},
		{k: flt(v) for k, v in pkg_map.items()},
	)


def match_global_item_to_outlet_products(
	item_row: dict,
	*,
	by_hq: dict[str, list[str]],
	by_sku: dict[str, list[str]],
	by_name: dict[str, list[str]],
) -> list[str]:
	"""Pure matcher: hq_item_code -> sku -> product_name (case-insensitive)."""
	code_key = (item_row.get("match_code") or "").strip().lower()
	name_key = (item_row.get("item_name") or "").strip().lower()
	if code_key and code_key in by_hq:
		return by_hq[code_key]
	if code_key and code_key in by_sku:
		return by_sku[code_key]
	if name_key and name_key in by_name:
		return by_name[name_key]
	return []


def _empty_effective_pricing() -> dict:
	return {
		"active_price_list": None,
		"applicable_global_price_lists": [],
		"product_overrides": {},
		"package_overrides": {},
		"product_sources": {},
		"package_sources": {},
	}


def _apply_global_price_lists(
	outlet_code: str,
	product_overrides: dict[str, Decimal],
	package_overrides: dict[str, Decimal],
	product_sources: dict[str, dict],
	package_sources: dict[str, dict],
) -> list[dict]:
	if not frappe.db.table_exists("POS 2 Global Price List"):
		return []

	all_outlet_rows = frappe.get_all(
		"POS 2 Global Price List",
		filters={"is_active": 1, "apply_to_all_outlets": 1},
		fields=["name", "price_list_name", "apply_to_all_outlets", "priority", "source_price_group", "notes"],
		order_by="priority asc, modified asc, creation asc, name asc",
		limit=0,
	)

	selected_parent_names = (
		frappe.get_all(
			"POS 2 Global Price List Outlet",
			filters={"parenttype": "POS 2 Global Price List", "outlet": outlet_code},
			pluck="parent",
			limit=0,
		)
		if frappe.db.table_exists("POS 2 Global Price List Outlet")
		else []
	)
	selected_rows = (
		frappe.get_all(
			"POS 2 Global Price List",
			filters={
				"is_active": 1,
				"apply_to_all_outlets": 0,
				"name": ["in", list(dict.fromkeys(selected_parent_names))],
			},
			fields=["name", "price_list_name", "apply_to_all_outlets", "priority", "source_price_group", "notes"],
			order_by="priority asc, modified asc, creation asc, name asc",
			limit=0,
		)
		if selected_parent_names
		else []
	)

	# Ascending precedence: All-Outlet lists first, Selected-Outlet lists second (so selected wins).
	ordered_lists = [*all_outlet_rows, *selected_rows]
	if not ordered_lists:
		return []

	parent_names = [row.name for row in ordered_lists]
	item_rows = frappe.get_all(
		"POS 2 Global Price List Item",
		filters={"parent": ["in", parent_names], "parenttype": "POS 2 Global Price List"},
		fields=["parent", "item_type", "match_code", "item_name", "price"],
		order_by="idx asc",
		limit=0,
	)
	items_by_parent: dict[str, list[dict]] = {}
	for row in item_rows:
		items_by_parent.setdefault(row.parent, []).append(dict(row))

	by_hq, by_sku, by_name = _build_outlet_product_lookups(outlet_code)
	pkg_by_name = _build_outlet_package_lookup(outlet_code)

	applicable_meta: list[dict] = []
	for gpl in ordered_lists:
		gpl_items = items_by_parent.get(gpl.name, [])
		matched_count = 0
		source_meta = {
			"source": "global_price_list",
			"price_list": gpl.name,
			"price_list_name": gpl.price_list_name,
		}
		for item in gpl_items:
			price_dec = _to_price_decimal(item.get("price"))
			if item.get("item_type") == "Product":
				matched_ids = match_global_item_to_outlet_products(
					item, by_hq=by_hq, by_sku=by_sku, by_name=by_name
				)
				for prod_id in matched_ids:
					product_overrides[prod_id] = price_dec
					product_sources[prod_id] = source_meta
				if matched_ids:
					matched_count += len(matched_ids)
			elif item.get("item_type") == "Package":
				pkg_key = (item.get("item_name") or "").strip().lower()
				matched_pkgs = pkg_by_name.get(pkg_key, []) if pkg_key else []
				for pkg_id in matched_pkgs:
					package_overrides[pkg_id] = price_dec
					package_sources[pkg_id] = source_meta
				if matched_pkgs:
					matched_count += len(matched_pkgs)

		applicable_meta.append(
			{
				"name": gpl.name,
				"price_list_name": gpl.price_list_name,
				"apply_to_all_outlets": bool(cint(gpl.apply_to_all_outlets)),
				"priority": cint(gpl.priority),
				"source_price_group": gpl.source_price_group or "",
				"notes": gpl.notes or "",
				"item_count": len(gpl_items),
				"matched_item_count": matched_count,
			}
		)

	# Present highest-precedence first for UI display.
	applicable_meta.reverse()
	return applicable_meta


def _build_outlet_product_lookups(
	outlet_code: str,
) -> tuple[dict[str, list[str]], dict[str, list[str]], dict[str, list[str]]]:
	rows = frappe.get_all(
		"POS 2 Product",
		filters={"outlet": outlet_code},
		fields=["name", "hq_item_code", "sku", "product_name"],
		limit=0,
	)
	by_hq: dict[str, list[str]] = {}
	by_sku: dict[str, list[str]] = {}
	by_name: dict[str, list[str]] = {}
	for row in rows:
		hq = (row.hq_item_code or "").strip().lower()
		sku = (row.sku or "").strip().lower()
		name = (row.product_name or "").strip().lower()
		if hq:
			by_hq.setdefault(hq, []).append(row.name)
		if sku:
			by_sku.setdefault(sku, []).append(row.name)
		if name:
			by_name.setdefault(name, []).append(row.name)
	return by_hq, by_sku, by_name


def _build_outlet_package_lookup(outlet_code: str) -> dict[str, list[str]]:
	rows = frappe.get_all(
		"POS 2 Package",
		filters={"outlet": outlet_code},
		fields=["name", "package_name"],
		limit=0,
	)
	by_name: dict[str, list[str]] = {}
	for row in rows:
		key = (row.package_name or "").strip().lower()
		if key:
			by_name.setdefault(key, []).append(row.name)
	return by_name


def _resolve_price_list_meta(outlet: str, price_list_name: str | None) -> dict | None:
	clean_name = (price_list_name or "").strip()
	if not outlet or not clean_name:
		return None
	row = frappe.db.get_value(
		"POS 2 Price List",
		clean_name,
		["name", "outlet", "price_list_name", "is_active"],
		as_dict=True,
	)
	if not row or row.outlet != outlet or not cint(row.is_active):
		return None
	return {"name": row.name, "price_list_name": row.price_list_name}


def _to_price_decimal(value) -> Decimal:
	if value is None or value == "":
		return _ZERO
	try:
		dec = Decimal(str(value))
	except (InvalidOperation, ValueError):
		frappe.throw(_("Nilai harga tidak valid."), frappe.ValidationError)
	if not dec.is_finite() or dec < _ZERO:
		frappe.throw(_("Nilai harga tidak boleh negatif."), frappe.ValidationError)
	return dec
