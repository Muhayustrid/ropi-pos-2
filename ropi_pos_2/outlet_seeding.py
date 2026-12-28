from pathlib import Path

import frappe
from frappe.utils import cint

from ropi_pos_2.api.common import clone_private_file_for_outlet
from ropi_pos_2.inventory_engine import apply_stock_movements

_PACKAGE_CHILD_SPECS = (
	("items", "POS 2 Package Item", ["parent", "product", "qty"]),
	("groups", "POS 2 Package Group", ["parent", "group_title", "min_select", "max_select", "sort_order"]),
	("options", "POS 2 Package Option", ["parent", "group_title", "product", "extra_price"]),
)

_TRAINING_UNITS = (
	("pcs", 10),
	("box", 20),
	("cup", 30),
	("loyang", 40),
)
_TRAINING_CATEGORIES = (
	("Roti Manis", "#0070cc", "bakery_dining", 10),
	("Kue & Pastry", "#d97706", "restaurant", 20),
	("Minuman & Kopi", "#059669", "shopping_bag", 30),
	("Paket & Bingkisan", "#7c3aed", "card_giftcard", 40),
)
_TRAINING_PRODUCTS = (
	("Roti Kopi Signature", "TRN-RK-01", "Roti Manis", "pcs", 14000, 6000, 1, 10),
	("Roti Cokelat Lumer", "TRN-RC-02", "Roti Manis", "pcs", 12000, 5200, 1, 20),
	("Roti Keju Susu", "TRN-RK-03", "Roti Manis", "pcs", 13000, 5800, 1, 30),
	("Roti Sosis Panggang", "TRN-RS-04", "Roti Manis", "pcs", 15000, 6800, 1, 40),
	("Croissant Butter", "TRN-CB-05", "Kue & Pastry", "pcs", 18000, 8200, 1, 50),
	("Danish Blueberry", "TRN-DB-06", "Kue & Pastry", "pcs", 20000, 9000, 1, 60),
	("Brownies Panggang", "TRN-BP-07", "Kue & Pastry", "loyang", 65000, 32000, 1, 70),
	("Box Roti Mix 6", "TRN-BX-08", "Kue & Pastry", "box", 72000, 34000, 1, 80),
	("Es Kopi Susu Aren", "TRN-KS-09", "Minuman & Kopi", "cup", 22000, 9000, 0, 90),
	("Caffe Latte Panas", "TRN-CL-10", "Minuman & Kopi", "cup", 24000, 10000, 0, 100),
	("Matcha Latte", "TRN-ML-11", "Minuman & Kopi", "cup", 26000, 11500, 0, 110),
	("Teh Tarik Segar", "TRN-TT-12", "Minuman & Kopi", "cup", 16000, 6500, 0, 120),
)
_TRAINING_PACKAGES = (
	(
		"Paket Sarapan Hemat",
		"Paket & Bingkisan",
		32000,
		(("Roti Kopi Signature", 1), ("Es Kopi Susu Aren", 1)),
	),
	(
		"Paket Camilan Berdua",
		"Paket & Bingkisan",
		58000,
		(("Croissant Butter", 2), ("Teh Tarik Segar", 2)),
	),
)
_TRAINING_PAYMENTS = (
	("Tunai", "Tunai", 1, "payments", 10),
	("QRIS", "QRIS", 0, "qr_code_2", 20),
	("Transfer BCA", "Transfer", 0, "account_balance", 30),
)


def seed_training_outlet(clean_outlet: str) -> dict:
	created: dict[str, int] = {}
	skipped: dict[str, int] = {}

	unit_map = _seed_units(clean_outlet, created, skipped)
	cat_map = _seed_categories(clean_outlet, created, skipped)
	prod_map = _seed_products(clean_outlet, unit_map, cat_map, created, skipped)
	_seed_packages(clean_outlet, cat_map, prod_map, created, skipped)
	_seed_payment_methods(clean_outlet, created, skipped)
	_seed_named_doc(
		"POS 2 Supplier",
		clean_outlet,
		"supplier_name",
		"Pemasok Tepung Nusantara",
		{"phone": "081200001122", "address": "Jl. Industri Bakery No. 1"},
		"suppliers",
		created,
		skipped,
	)
	for idx, exp_name in enumerate(("Bahan Baku", "Operasional Toko"), start=1):
		_seed_named_doc(
			"POS 2 Expense Category",
			clean_outlet,
			"category_name",
			exp_name,
			{"sort_order": idx * 10},
			"expense_categories",
			created,
			skipped,
		)
	_seed_named_doc(
		"POS 2 Promo",
		clean_outlet,
		"promo_name",
		"Diskon Kenalan 5%",
		{
			"discount_type": "Percentage",
			"discount_value": 5,
			"max_discount_amount": 10000,
			"scope": "Order",
			"min_order_amount": 50000,
			"auto_apply": 1,
		},
		"promos",
		created,
		skipped,
	)
	_seed_named_doc(
		"POS 2 Coupon",
		clean_outlet,
		"coupon_code",
		"LATIHAN10",
		{
			"description": "Kupon latihan kasir diskon 10%",
			"discount_type": "Percentage",
			"discount_value": 10,
			"max_discount_amount": 20000,
			"min_order_amount": 30000,
			"max_uses": 100,
		},
		"coupons",
		created,
		skipped,
	)
	return {"created": created, "skipped": skipped}


def duplicate_catalog(
	src: str,
	dst: str,
	*,
	copy_suppliers: bool = False,
	copy_promos: bool = False,
	copy_packages_fn=None,
) -> dict:
	copied: dict[str, int] = {}
	skipped: dict[str, int] = {}
	cloned_paths: list[Path] = []
	packages_copier = copy_packages_fn or _copy_packages

	savepoint = "pos2_duplicate_catalog"
	frappe.db.savepoint(savepoint)
	try:
		unit_map = _copy_simple_masters(
			"POS 2 Unit", src, dst, "unit_name", ("sort_order", "is_active"), "units", copied, skipped
		)
		category_map = _copy_simple_masters(
			"POS 2 Category",
			src,
			dst,
			"category_name",
			("color", "icon", "sort_order", "is_active"),
			"categories",
			copied,
			skipped,
		)
		prod_map = _copy_products(src, dst, category_map, unit_map, copied, skipped, cloned_paths)
		packages_copier(src, dst, category_map, prod_map, copied, skipped, cloned_paths)
		_copy_payment_methods(src, dst, copied, skipped)
		_copy_simple_masters(
			"POS 2 Expense Category",
			src,
			dst,
			"category_name",
			("sort_order", "is_active"),
			"expense_categories",
			copied,
			skipped,
		)
		if copy_suppliers:
			_copy_simple_masters(
				"POS 2 Supplier",
				src,
				dst,
				"supplier_name",
				("phone", "address", "notes", "is_hq_supplier", "is_active"),
				"suppliers",
				copied,
				skipped,
			)
		if copy_promos:
			_copy_promos(src, dst, category_map, prod_map, copied, skipped)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		_cleanup_paths(cloned_paths)
		raise

	return {"copied": copied, "skipped": skipped, "files_cloned": len(cloned_paths)}


def _seed_units(outlet: str, created: dict[str, int], skipped: dict[str, int]) -> dict[str, str]:
	existing = {
		row.unit_name: row.name
		for row in frappe.get_all("POS 2 Unit", filters={"outlet": outlet}, fields=["name", "unit_name"], limit=0)
	}
	created["units"] = 0
	skipped["units"] = 0
	for unit_name, sort_order in _TRAINING_UNITS:
		if unit_name in existing:
			skipped["units"] += 1
			continue
		doc = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": outlet, "unit_name": unit_name, "sort_order": sort_order}
		).insert()
		existing[unit_name] = doc.name
		created["units"] += 1
	return existing


def _seed_categories(outlet: str, created: dict[str, int], skipped: dict[str, int]) -> dict[str, str]:
	existing = {
		row.category_name: row.name
		for row in frappe.get_all(
			"POS 2 Category", filters={"outlet": outlet}, fields=["name", "category_name"], limit=0
		)
	}
	created["categories"] = 0
	skipped["categories"] = 0
	for cat_name, color, icon, sort_order in _TRAINING_CATEGORIES:
		if cat_name in existing:
			skipped["categories"] += 1
			continue
		doc = frappe.get_doc(
			{
				"doctype": "POS 2 Category",
				"outlet": outlet,
				"category_name": cat_name,
				"color": color,
				"icon": icon,
				"sort_order": sort_order,
			}
		).insert()
		existing[cat_name] = doc.name
		created["categories"] += 1
	return existing


def _seed_products(
	outlet: str,
	unit_map: dict[str, str],
	cat_map: dict[str, str],
	created: dict[str, int],
	skipped: dict[str, int],
) -> dict[str, str]:
	rows = frappe.get_all(
		"POS 2 Product", filters={"outlet": outlet}, fields=["name", "product_name", "sku"], limit=0
	)
	by_name = {row.product_name: row.name for row in rows}
	by_sku = {row.sku.strip(): row.name for row in rows if (row.sku or "").strip()}
	created["products"] = 0
	skipped["products"] = 0
	stock_movements: list[dict] = []

	for product_name, sku, cat_name, unit_name, price, hpp, track_stock, sort_order in _TRAINING_PRODUCTS:
		if product_name in by_name or sku in by_sku:
			skipped["products"] += 1
			continue
		doc = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": outlet,
				"product_name": product_name,
				"sku": sku,
				"category": cat_map.get(cat_name),
				"unit": unit_map.get(unit_name),
				"price": price,
				"hpp": hpp,
				"track_stock": track_stock,
				"sort_order": sort_order,
			}
		).insert()
		if track_stock:
			stock_movements.append({"product": doc.name, "qty_change": 50, "unit_cost": hpp})
		by_name[product_name] = doc.name
		by_sku[sku] = doc.name
		created["products"] += 1

	if stock_movements:
		# Route initial training stock through inventory_engine so Stock Ledger stays consistent.
		apply_stock_movements(
			outlet,
			stock_movements,
			voucher_type="POS 2 Stock Entry",
			voucher_no=f"TRN-SEED-{outlet}",
			notes="Stok awal data latihan",
		)
	return by_name


def _seed_packages(
	outlet: str,
	cat_map: dict[str, str],
	prod_map: dict[str, str],
	created: dict[str, int],
	skipped: dict[str, int],
) -> None:
	existing = set(
		frappe.get_all("POS 2 Package", filters={"outlet": outlet}, pluck="package_name", limit=0)
	)
	created["packages"] = 0
	skipped["packages"] = 0
	for pkg_name, cat_name, base_price, components in _TRAINING_PACKAGES:
		if pkg_name in existing or any(name not in prod_map for name, _ in components):
			skipped["packages"] += 1
			continue
		frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": outlet,
				"package_name": pkg_name,
				"category": cat_map.get(cat_name),
				"base_price": base_price,
				"items": [{"product": prod_map[name], "qty": qty} for name, qty in components],
			}
		).insert()
		existing.add(pkg_name)
		created["packages"] += 1


def _seed_payment_methods(outlet: str, created: dict[str, int], skipped: dict[str, int]) -> None:
	existing = set(
		frappe.get_all("POS 2 Payment Method", filters={"outlet": outlet}, pluck="method_name", limit=0)
	)
	has_default = bool(
		frappe.db.exists("POS 2 Payment Method", {"outlet": outlet, "is_active": 1, "is_default": 1})
	)
	created["payment_methods"] = 0
	skipped["payment_methods"] = 0
	for method_name, category, want_default, icon, sort_order in _TRAINING_PAYMENTS:
		if method_name in existing:
			skipped["payment_methods"] += 1
			continue
		is_default = 1 if (want_default and not has_default) else 0
		frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": outlet,
				"method_name": method_name,
				"payment_category": category,
				"is_default": is_default,
				"icon": icon,
				"sort_order": sort_order,
			}
		).insert()
		if is_default:
			has_default = True
		existing.add(method_name)
		created["payment_methods"] += 1


def _seed_named_doc(
	doctype: str,
	outlet: str,
	key_field: str,
	key_value: str,
	extra: dict,
	stat_key: str,
	created: dict[str, int],
	skipped: dict[str, int],
) -> None:
	created.setdefault(stat_key, 0)
	skipped.setdefault(stat_key, 0)
	if frappe.db.exists(doctype, {"outlet": outlet, key_field: key_value}):
		skipped[stat_key] += 1
		return
	frappe.get_doc({"doctype": doctype, "outlet": outlet, key_field: key_value, **extra}).insert()
	created[stat_key] += 1


def _copy_simple_masters(
	doctype: str,
	src: str,
	dst: str,
	key_field: str,
	extra_fields: tuple[str, ...],
	stat_key: str,
	copied: dict[str, int],
	skipped: dict[str, int],
) -> dict[str, str]:
	existing = {
		_norm_key(row[key_field]): row["name"]
		for row in frappe.get_all(doctype, filters={"outlet": dst}, fields=["name", key_field], limit=0)
	}
	src_rows = frappe.get_all(
		doctype,
		filters={"outlet": src},
		fields=["name", key_field, *extra_fields],
		order_by="creation asc, name asc",
		limit=0,
	)
	mapping: dict[str, str] = {}
	copied[stat_key] = 0
	skipped[stat_key] = 0
	for row in src_rows:
		key_val = row[key_field]
		key_lookup = _norm_key(key_val)
		if key_lookup in existing:
			mapping[_norm_key(row["name"])] = existing[key_lookup]
			skipped[stat_key] += 1
			continue
		payload = {"doctype": doctype, "outlet": dst, key_field: key_val}
		for fieldname in extra_fields:
			payload[fieldname] = row[fieldname]
		new_doc = frappe.get_doc(payload).insert()
		existing[key_lookup] = new_doc.name
		mapping[_norm_key(row["name"])] = new_doc.name
		copied[stat_key] += 1
	return mapping


def _copy_products(
	src: str,
	dst: str,
	category_map: dict[str, str],
	unit_map: dict[str, str],
	copied: dict[str, int],
	skipped: dict[str, int],
	cloned_paths: list[Path],
) -> dict[str, str]:
	dst_rows = frappe.get_all(
		"POS 2 Product", filters={"outlet": dst}, fields=["name", "product_name", "sku"], limit=0
	)
	by_name = {_norm_key(row.product_name): row.name for row in dst_rows}
	by_sku = {_norm_key(row.sku): row.name for row in dst_rows if (row.sku or "").strip()}
	src_rows = frappe.get_all(
		"POS 2 Product",
		filters={"outlet": src},
		fields=[
			"name",
			"product_name",
			"sku",
			"barcode",
			"category",
			"unit",
			"purchase_uom",
			"purchase_conversion_factor",
			"price",
			"hpp",
			"track_stock",
			"show_in_pos",
			"hq_item_code",
			"component_mode",
			"image",
			"description",
			"sort_order",
			"is_active",
		],
		order_by="sort_order asc, product_name asc",
		limit=0,
	)
	src_components = _fetch_product_components([row.name for row in src_rows])

	mapping: dict[str, str] = {}
	copied["products"] = 0
	skipped["products"] = 0
	pending_components: list[tuple[str, str, list[dict]]] = []

	for row in src_rows:
		name_key = _norm_key(row.product_name)
		clean_sku = (row.sku or "").strip() or None
		sku_key = _norm_key(clean_sku) if clean_sku else ""
		if name_key in by_name:
			mapping[_norm_key(row.name)] = by_name[name_key]
			skipped["products"] += 1
			continue
		if sku_key and sku_key in by_sku:
			mapping[_norm_key(row.name)] = by_sku[sku_key]
			skipped["products"] += 1
			continue
		new_doc = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": dst,
				"product_name": row.product_name,
				"sku": clean_sku,
				"barcode": row.barcode,
				"category": category_map.get(_norm_key(row.category)),
				"unit": unit_map.get(_norm_key(row.unit)),
				"purchase_uom": row.purchase_uom,
				"purchase_conversion_factor": row.purchase_conversion_factor or 1.0,
				"price": row.price,
				"hpp": row.hpp,
				"track_stock": row.track_stock,
				"show_in_pos": row.show_in_pos,
				"hq_item_code": row.hq_item_code,
				"component_mode": row.component_mode or "Auto",
				"description": row.description,
				"sort_order": row.sort_order,
				"is_active": row.is_active,
			}
		).insert()
		_clone_media_image(src, dst, row.image, "POS 2 Product", new_doc.name, cloned_paths)
		by_name[name_key] = new_doc.name
		if sku_key:
			by_sku[sku_key] = new_doc.name
		mapping[_norm_key(row.name)] = new_doc.name
		copied["products"] += 1
		if src_components.get(row.name):
			pending_components.append((row.name, new_doc.name, src_components[row.name]))

	# Attach BOM components in a second pass once all ingredient IDs exist in destination outlet.
	for _, dst_prod_name, comp_rows in pending_components:
		mapped_rows = []
		for comp in comp_rows:
			dst_ing = mapping.get(_norm_key(comp.get("ingredient")))
			if dst_ing and dst_ing != dst_prod_name:
				mapped_rows.append({"ingredient": dst_ing, "qty": comp.get("qty")})
		if mapped_rows:
			prod_doc = frappe.get_doc("POS 2 Product", dst_prod_name)
			prod_doc.set("components", mapped_rows)
			prod_doc.save()

	return mapping


def _copy_packages(
	src: str,
	dst: str,
	category_map: dict[str, str],
	prod_map: dict[str, str],
	copied: dict[str, int],
	skipped: dict[str, int],
	cloned_paths: list[Path],
) -> None:
	existing = {
		_norm_key(name)
		for name in frappe.get_all("POS 2 Package", filters={"outlet": dst}, pluck="package_name", limit=0)
	}
	src_rows = frappe.get_all(
		"POS 2 Package",
		filters={"outlet": src},
		fields=[
			"name",
			"package_name",
			"category",
			"base_price",
			"image",
			"description",
			"valid_from",
			"valid_upto",
			"is_active",
		],
		order_by="package_name asc",
		limit=0,
	)
	children = _fetch_package_children_map([row.name for row in src_rows]) if src_rows else {}
	copied["packages"] = 0
	skipped["packages"] = 0
	for row in src_rows:
		pkg_key = _norm_key(row.package_name)
		if pkg_key in existing:
			skipped["packages"] += 1
			continue
		pkg_children = children.get(row.name, {})
		items = [
			{"product": prod_map[_norm_key(r["product"])], "qty": r["qty"]}
			for r in pkg_children.get("items", [])
			if _norm_key(r["product"]) in prod_map
		]
		groups = [
			{
				"group_title": r["group_title"],
				"min_select": r["min_select"],
				"max_select": r["max_select"],
				"sort_order": r["sort_order"],
			}
			for r in pkg_children.get("groups", [])
		]
		options = [
			{
				"group_title": r["group_title"],
				"product": prod_map[_norm_key(r["product"])],
				"extra_price": r["extra_price"],
			}
			for r in pkg_children.get("options", [])
			if _norm_key(r["product"]) in prod_map
		]
		new_doc = frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": dst,
				"package_name": row.package_name,
				"category": category_map.get(_norm_key(row.category)),
				"base_price": row.base_price,
				"description": row.description,
				"valid_from": row.valid_from,
				"valid_upto": row.valid_upto,
				"is_active": row.is_active,
				"items": items,
				"groups": groups,
				"options": options,
			}
		).insert()
		_clone_media_image(src, dst, row.image, "POS 2 Package", new_doc.name, cloned_paths)
		existing.add(pkg_key)
		copied["packages"] += 1


def _copy_payment_methods(src: str, dst: str, copied: dict[str, int], skipped: dict[str, int]) -> None:
	existing = {
		_norm_key(name)
		for name in frappe.get_all(
			"POS 2 Payment Method", filters={"outlet": dst}, pluck="method_name", limit=0
		)
	}
	has_default = bool(
		frappe.db.exists("POS 2 Payment Method", {"outlet": dst, "is_active": 1, "is_default": 1})
	)
	src_rows = frappe.get_all(
		"POS 2 Payment Method",
		filters={"outlet": src},
		fields=["method_name", "payment_category", "is_default", "icon", "sort_order", "is_active"],
		order_by="sort_order asc, method_name asc",
		limit=0,
	)
	copied["payment_methods"] = 0
	skipped["payment_methods"] = 0
	for row in src_rows:
		key = _norm_key(row.method_name)
		if key in existing:
			skipped["payment_methods"] += 1
			continue
		want_default = 1 if (cint(row.is_default) and cint(row.is_active) and not has_default) else 0
		frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": dst,
				"method_name": row.method_name,
				"payment_category": row.payment_category,
				"is_default": want_default,
				"icon": row.icon,
				"sort_order": row.sort_order,
				"is_active": row.is_active,
			}
		).insert()
		if want_default:
			has_default = True
		existing.add(key)
		copied["payment_methods"] += 1


def _copy_promos(
	src: str,
	dst: str,
	category_map: dict[str, str],
	prod_map: dict[str, str],
	copied: dict[str, int],
	skipped: dict[str, int],
) -> None:
	existing = {
		_norm_key(name)
		for name in frappe.get_all("POS 2 Promo", filters={"outlet": dst}, pluck="promo_name", limit=0)
	}
	src_rows = frappe.get_all(
		"POS 2 Promo",
		filters={"outlet": src},
		fields=[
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
		],
		order_by="creation asc, name asc",
		limit=0,
	)
	copied["promos"] = 0
	skipped["promos"] = 0
	for row in src_rows:
		key = _norm_key(row.promo_name)
		if key in existing:
			skipped["promos"] += 1
			continue
		target_cat = category_map.get(_norm_key(row.target_category)) if row.target_category else None
		target_prod = prod_map.get(_norm_key(row.target_product)) if row.target_product else None
		if row.scope == "Category" and not target_cat:
			skipped["promos"] += 1
			continue
		if row.scope == "Product" and not target_prod:
			skipped["promos"] += 1
			continue
		frappe.get_doc(
			{
				"doctype": "POS 2 Promo",
				"outlet": dst,
				"promo_name": row.promo_name,
				"discount_type": row.discount_type,
				"discount_value": row.discount_value,
				"max_discount_amount": row.max_discount_amount,
				"scope": row.scope,
				"target_category": target_cat,
				"target_product": target_prod,
				"min_order_amount": row.min_order_amount,
				"auto_apply": row.auto_apply,
				"valid_from": row.valid_from,
				"valid_upto": row.valid_upto,
				"is_active": row.is_active,
			}
		).insert()
		existing.add(key)
		copied["promos"] += 1


def _fetch_package_children_map(package_names: list[str]) -> dict[str, dict[str, list[dict]]]:
	if not package_names:
		return {}
	grouped: dict[str, dict[str, list[dict]]] = {
		name: {"items": [], "groups": [], "options": []} for name in package_names
	}
	for parentfield, child_doctype, fields in _PACKAGE_CHILD_SPECS:
		rows = frappe.get_all(
			child_doctype,
			filters={
				"parenttype": "POS 2 Package",
				"parentfield": parentfield,
				"parent": ["in", package_names],
			},
			fields=fields,
			order_by="parent asc, idx asc",
			limit=0,
		)
		for row in rows:
			grouped.setdefault(row.parent, {"items": [], "groups": [], "options": []})[
				parentfield
			].append(dict(row))
	return grouped


def _fetch_product_components(product_names: list[str]) -> dict[str, list[dict]]:
	if not product_names:
		return {}
	rows = frappe.get_all(
		"POS 2 Product Component",
		filters={"parenttype": "POS 2 Product", "parent": ["in", product_names]},
		fields=["parent", "ingredient", "qty"],
		order_by="parent asc, idx asc",
		limit=0,
	)
	grouped: dict[str, list[dict]] = {}
	for row in rows:
		grouped.setdefault(row.parent, []).append({"ingredient": row.ingredient, "qty": row.qty})
	return grouped


def _clone_media_image(
	src: str,
	dst: str,
	image_url: str | None,
	doctype: str,
	docname: str,
	cloned_paths: list[Path],
) -> None:
	if not image_url:
		return
	cloned_url = clone_private_file_for_outlet(
		image_url, dst, doctype, docname, source_outlet=src
	)
	if not cloned_url:
		return
	if cloned_url.startswith("/private/files/"):
		cloned_paths.append(
			Path(frappe.get_site_path("private", "files", cloned_url.removeprefix("/private/files/")))
		)
	frappe.db.set_value(doctype, docname, "image", cloned_url, update_modified=False)


def _cleanup_paths(paths: list[Path]) -> None:
	for path in paths:
		try:
			if path.exists() or path.is_symlink():
				path.unlink()
		except OSError:
			pass


def _norm_key(value: str | None) -> str:
	return (value or "").strip().casefold()
