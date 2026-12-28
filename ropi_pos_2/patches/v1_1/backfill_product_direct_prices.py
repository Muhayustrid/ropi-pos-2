import frappe
from frappe.utils import cint, flt


def execute() -> dict:
	"""Idempotently backfill direct selling prices from active price lists and preserve legacy optional features."""
	stats = {"products_updated": 0, "packages_updated": 0, "bom_enabled": 0, "payables_enabled": 0}
	if not frappe.db.table_exists("POS 2 Outlet"):
		return stats

	_backfill_direct_prices(stats)
	_backfill_optional_outlet_toggles(stats)
	return stats


def _backfill_direct_prices(stats: dict) -> None:
	if not frappe.db.table_exists("POS 2 Price List") or not frappe.db.table_exists("POS 2 Price List Item"):
		return
	outlets = frappe.get_all(
		"POS 2 Outlet",
		filters={"active_price_list": ["is", "set"]},
		fields=["name", "active_price_list"],
		limit=0,
	)
	for outlet in outlets:
		pl_name = (outlet.active_price_list or "").strip()
		if not pl_name:
			continue
		pl_row = frappe.db.get_value(
			"POS 2 Price List",
			pl_name,
			["name", "outlet", "is_active"],
			as_dict=True,
		)
		if not pl_row or pl_row.outlet != outlet.name or not cint(pl_row.is_active):
			continue
		items = frappe.get_all(
			"POS 2 Price List Item",
			filters={"parent": pl_name, "parenttype": "POS 2 Price List"},
			fields=["item_type", "product", "package", "price"],
			limit=0,
		)
		for item in items:
			pl_price = flt(item.price)
			if pl_price <= 0:
				continue
			if item.item_type == "Product" and item.product:
				current = flt(frappe.db.get_value("POS 2 Product", item.product, "price"))
				if current <= 0:
					frappe.db.set_value(
						"POS 2 Product",
						item.product,
						"price",
						pl_price,
						update_modified=False,
					)
					stats["products_updated"] += 1
			elif item.item_type == "Package" and item.package:
				current = flt(frappe.db.get_value("POS 2 Package", item.package, "base_price"))
				if current <= 0:
					frappe.db.set_value(
						"POS 2 Package",
						item.package,
						"base_price",
						pl_price,
						update_modified=False,
					)
					stats["packages_updated"] += 1


def _backfill_optional_outlet_toggles(stats: dict) -> None:
	if not frappe.db.has_column("POS 2 Outlet", "enable_production_bom"):
		return
	outlets = frappe.get_all(
		"POS 2 Outlet",
		fields=["name", "enable_inventory", "enable_production_bom", "enable_supplier_payables"],
		limit=0,
	)
	for outlet in outlets:
		if not cint(outlet.enable_production_bom) and cint(outlet.enable_inventory):
			has_bom = bool(
				frappe.db.table_exists("POS 2 Stock Entry")
				and frappe.db.exists("POS 2 Stock Entry", {"outlet": outlet.name, "entry_type": "Production"})
			)
			if not has_bom and frappe.db.table_exists("POS 2 Product Component"):
				has_bom = bool(
					frappe.db.sql(
						"""
						SELECT 1 FROM `tabPOS 2 Product Component` c
						INNER JOIN `tabPOS 2 Product` p ON p.name = c.parent
						WHERE p.outlet = %s LIMIT 1
						""",
						(outlet.name,),
					)
				)
			if has_bom:
				frappe.db.set_value(
					"POS 2 Outlet", outlet.name, "enable_production_bom", 1, update_modified=False
				)
				stats["bom_enabled"] += 1

		if not cint(outlet.enable_supplier_payables) and cint(outlet.enable_inventory):
			has_payables = bool(
				frappe.db.table_exists("POS 2 Purchase Payment")
				and frappe.db.exists("POS 2 Purchase Payment", {"outlet": outlet.name})
			)
			if has_payables:
				frappe.db.set_value(
					"POS 2 Outlet", outlet.name, "enable_supplier_payables", 1, update_modified=False
				)
				stats["payables_enabled"] += 1
