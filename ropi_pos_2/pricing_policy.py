from decimal import Decimal, InvalidOperation

import frappe
from frappe import _
from frappe.utils import cint, flt

_ZERO = Decimal("0")


def get_outlet_active_price_list_meta(outlet: str) -> dict | None:
	"""Return active price list metadata for an outlet, or None if unset/inactive."""
	if not outlet:
		return None
	active_name = frappe.db.get_value("POS 2 Outlet", outlet, "active_price_list")
	return _resolve_price_list_meta(outlet, active_name)


def load_active_price_list_overrides(
	outlet_or_doc,
) -> tuple[dict | None, dict[str, Decimal], dict[str, Decimal]]:
	"""Load optional active price list overrides (product & package) for an outlet."""
	if isinstance(outlet_or_doc, str):
		outlet_code = outlet_or_doc
		active_name = frappe.db.get_value("POS 2 Outlet", outlet_code, "active_price_list")
	elif outlet_or_doc:
		outlet_code = outlet_or_doc.get("name") or outlet_or_doc.get("outlet_code") or ""
		active_name = outlet_or_doc.get("active_price_list")
	else:
		return None, {}, {}

	meta = _resolve_price_list_meta(outlet_code, active_name)
	if not meta:
		return None, {}, {}

	rows = frappe.get_all(
		"POS 2 Price List Item",
		filters={"parent": meta["name"], "parenttype": "POS 2 Price List"},
		fields=["item_type", "product", "package", "price"],
		limit=0,
	)
	product_overrides: dict[str, Decimal] = {}
	package_overrides: dict[str, Decimal] = {}
	for row in rows:
		price_dec = _to_price_decimal(row.price)
		if row.item_type == "Product" and row.product:
			product_overrides[row.product] = price_dec
		elif row.item_type == "Package" and row.package:
			package_overrides[row.package] = price_dec
	return meta, product_overrides, package_overrides


def resolve_product_selling_price(
	product_row: dict,
	product_overrides: dict[str, Decimal] | None = None,
) -> tuple[Decimal | None, str]:
	"""Resolve product selling price: active price list override first, then direct product.price > 0."""
	prod_name = product_row.get("name")
	if product_overrides and prod_name in product_overrides:
		return product_overrides[prod_name], "price_list"
	direct_price = _to_price_decimal(product_row.get("price"))
	if direct_price > _ZERO:
		return direct_price, "product"
	return None, "unpriced"


def resolve_package_selling_price(
	package_row: dict,
	package_overrides: dict[str, Decimal] | None = None,
) -> tuple[Decimal | None, str]:
	"""Resolve package selling price: active price list override first, then direct package.base_price > 0."""
	pkg_name = package_row.get("name")
	if package_overrides and pkg_name in package_overrides:
		return package_overrides[pkg_name], "price_list"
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
