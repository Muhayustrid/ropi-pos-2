import frappe
from frappe import _
from frappe.utils import cint, flt, today

from ropi_pos_2 import hq_bridge
from ropi_pos_2.api.common import clone_local_image_for_outlet, parse_flag

MAX_IMPORT_LIST_LIMIT = 200
MAX_COPY_BATCH_SIZE = 200
_ITEM_FIELDS = [
	"item_code",
	"item_name",
	"item_group",
	"stock_uom",
	"sales_uom",
	"purchase_uom",
	"is_sales_item",
	"is_stock_item",
	"standard_rate",
	"valuation_rate",
	"last_purchase_rate",
	"image",
	"description",
]
_ITEM_PRICE_FIELDS = ["item_code", "uom", "price_list_rate", "customer", "valid_from", "valid_upto"]
_PREFERRED_HPP_LIST_KEYS = ("harga frc", "harga outlet", "standard buying")


def has_local_erpnext_items() -> bool:
	return bool(frappe.db.exists("DocType", "Item"))


def has_local_price_groups() -> bool:
	return bool(
		frappe.db.exists("DocType", "Price Group")
		and frappe.db.exists("DocType", "Price Group Item")
	)


def resolve_import_source_mode(outlet_doc) -> str:
	if has_local_erpnext_items():
		return "same_site"
	mode = (getattr(outlet_doc, "hq_bridge_mode", None) or "Off").strip()
	if mode == "Remote REST API":
		return "remote"
	return "unavailable"


def list_available_price_groups() -> list[dict]:
	if not has_local_price_groups():
		return []
	groups = frappe.get_all(
		"Price Group",
		filters={"enabled": 1},
		fields=["name", "price_group_name", "short_name", "price_list"],
		order_by="price_group_name asc, name asc",
		limit=0,
	)
	if not groups:
		return []
	names = [row.name for row in groups]
	item_rows = frappe.get_all(
		"Price Group Item",
		filters={"parent": ["in", names], "parenttype": "Price Group"},
		fields=["parent"],
		limit=0,
	)
	counts: dict[str, int] = {}
	for row in item_rows:
		counts[row.parent] = counts.get(row.parent, 0) + 1
	return [
		{
			"name": row.name,
			"price_group_name": (row.price_group_name or row.name or "").strip(),
			"short_name": (row.short_name or "").strip(),
			"price_list": (row.price_list or "").strip(),
			"item_count": counts.get(row.name, 0),
		}
		for row in groups
	]


def load_price_group_items(price_group_name: str) -> dict:
	clean_name = (price_group_name or "").strip()
	if not clean_name:
		frappe.throw(_("Price Group wajib dipilih."), frappe.ValidationError)
	if not has_local_price_groups():
		frappe.throw(_("DocType Price Group tidak tersedia pada site ini."), frappe.ValidationError)
	group_row = frappe.db.get_value(
		"Price Group",
		clean_name,
		["name", "price_group_name", "short_name", "price_list", "enabled"],
		as_dict=True,
	)
	if not group_row:
		frappe.throw(
			_("Price Group '{0}' tidak ditemukan.").format(clean_name),
			frappe.DoesNotExistError,
		)
	rows = frappe.get_all(
		"Price Group Item",
		filters={"parent": group_row.name, "parenttype": "Price Group"},
		fields=["item_code", "item_name", "uom", "rate", "idx"],
		order_by="idx asc",
		limit=0,
	)
	item_codes = [row.item_code for row in rows if (row.item_code or "").strip()]
	meta_by_code: dict[str, dict] = {}
	if item_codes and has_local_erpnext_items():
		item_rows = frappe.get_all(
			"Item",
			filters={"item_code": ["in", item_codes]},
			fields=["item_code", "item_name", "item_group", "stock_uom"],
			limit=len(item_codes),
		)
		meta_by_code = {row.item_code: dict(row) for row in item_rows}

	items = []
	for row in rows:
		code = (row.item_code or "").strip()
		if not code:
			continue
		meta = meta_by_code.get(code) or {}
		items.append(
			{
				"item_code": code,
				"item_name": (row.item_name or meta.get("item_name") or code).strip(),
				"item_group": (meta.get("item_group") or "").strip(),
				"uom": (row.uom or meta.get("stock_uom") or "").strip(),
				"rate": round(max(0.0, flt(row.rate)), 2),
			}
		)
	return {
		"name": group_row.name,
		"price_group_name": (group_row.price_group_name or group_row.name).strip(),
		"short_name": (group_row.short_name or "").strip(),
		"price_list": (group_row.price_list or "").strip(),
		"items": items,
	}


def get_import_options(outlet_doc, *, include_hpp: bool) -> dict:
	source_mode = resolve_import_source_mode(outlet_doc)
	enable_inventory = bool(cint(getattr(outlet_doc, "enable_inventory", 0)))
	if source_mode == "unavailable":
		return {
			"available": False,
			"source_mode": "unavailable",
			"item_groups": [],
			"selling_price_lists": [],
			"hpp_price_lists": [],
			"price_groups": [],
			"default_hpp_price_list": "",
			"can_view_hpp": include_hpp,
			"enable_inventory": enable_inventory,
		}

	if source_mode == "remote":
		default_hpp = (getattr(outlet_doc, "hq_price_list", None) or "").strip()
		return {
			"available": True,
			"source_mode": "remote",
			"item_groups": [],
			"selling_price_lists": [],
			"hpp_price_lists": [default_hpp] if default_hpp else [],
			"price_groups": [],
			"default_hpp_price_list": default_hpp,
			"can_view_hpp": include_hpp,
			"enable_inventory": enable_inventory,
		}

	raw_groups = frappe.get_all(
		"Item",
		filters={"disabled": 0},
		pluck="item_group",
		limit=0,
	)
	group_counts: dict[str, int] = {}
	for raw_group in raw_groups:
		cleaned = (raw_group or "").strip()
		if cleaned:
			group_counts[cleaned] = group_counts.get(cleaned, 0) + 1
	item_groups = [
		{"name": name, "count": count}
		for name, count in sorted(group_counts.items(), key=lambda pair: (-pair[1], pair[0].lower()))
	]

	selling_price_lists: list[str] = []
	hpp_price_lists: list[str] = []
	if frappe.db.exists("DocType", "Price List"):
		pl_rows = frappe.get_all(
			"Price List",
			filters={"enabled": 1},
			fields=["name", "selling", "buying"],
			order_by="name asc",
			limit=0,
		)
		selling_price_lists = [row.name for row in pl_rows if cint(row.selling)]
		hpp_price_lists = _sort_hpp_price_lists([row.name for row in pl_rows])

	raw_default_hpp = (getattr(outlet_doc, "hq_price_list", None) or "").strip()
	default_hpp = raw_default_hpp if raw_default_hpp in hpp_price_lists else ""
	if not default_hpp and include_hpp:
		for candidate in hpp_price_lists:
			if candidate.lower() in _PREFERRED_HPP_LIST_KEYS:
				default_hpp = candidate
				break

	return {
		"available": True,
		"source_mode": "same_site",
		"item_groups": item_groups,
		"selling_price_lists": selling_price_lists,
		"hpp_price_lists": hpp_price_lists if include_hpp else [],
		"price_groups": list_available_price_groups(),
		"default_hpp_price_list": default_hpp if include_hpp else "",
		"can_view_hpp": include_hpp,
		"enable_inventory": enable_inventory,
	}


def list_import_items(
	outlet_doc,
	*,
	source_type: str = "item_master",
	item_group: str | None = None,
	item_type: str = "all",
	price_group: str | None = None,
	selling_price_list: str | None = None,
	hpp_price_list: str | None = None,
	search: str | None = None,
	limit: int = 100,
	offset: int = 0,
	include_hpp: bool = False,
) -> dict:
	source_mode = resolve_import_source_mode(outlet_doc)
	if source_mode == "unavailable":
		return {
			"available": False,
			"source_mode": "unavailable",
			"items": [],
			"total_count": 0,
			"has_more": False,
			"error": None,
		}

	clean_limit = max(1, min(cint(limit) or 100, MAX_IMPORT_LIST_LIMIT))
	clean_offset = max(0, cint(offset))
	clean_search = (search or "").strip()
	clean_group = (item_group or "").strip()
	clean_source = (source_type or "item_master").strip().lower()
	clean_type = (item_type or "all").strip().lower()
	clean_selling_pl = (selling_price_list or "").strip()
	clean_hpp_pl = (hpp_price_list or "").strip() if include_hpp else ""
	existing_lookup = _load_outlet_existing_products(outlet_doc.name)

	if source_mode == "remote":
		return _list_remote_import_items(
			outlet_doc,
			search=clean_search,
			limit=clean_limit,
			offset=clean_offset,
			include_hpp=include_hpp,
			existing_lookup=existing_lookup,
		)

	if clean_source == "price_group":
		return _list_price_group_import_items(
			price_group_name=(price_group or "").strip(),
			item_group=clean_group,
			item_type=clean_type,
			selling_price_list=clean_selling_pl,
			hpp_price_list=clean_hpp_pl,
			search=clean_search,
			limit=clean_limit,
			offset=clean_offset,
			include_hpp=include_hpp,
			existing_lookup=existing_lookup,
		)

	filters: dict = {"disabled": 0}
	if clean_group:
		filters["item_group"] = clean_group
	if clean_type == "sales":
		filters["is_sales_item"] = 1
	elif clean_type == "raw":
		filters["is_sales_item"] = 0

	or_filters = None
	if clean_search:
		pattern = f"%{clean_search}%"
		or_filters = [
			["Item", "item_code", "like", pattern],
			["Item", "item_name", "like", pattern],
		]

	if or_filters:
		all_matching = frappe.get_all(
			"Item",
			filters=filters,
			or_filters=or_filters,
			fields=["name"],
			limit=0,
		)
		total_count = len(all_matching)
	else:
		total_count = cint(frappe.db.count("Item", filters))

	rows = frappe.get_all(
		"Item",
		filters=filters,
		or_filters=or_filters,
		fields=_ITEM_FIELDS,
		order_by="item_name asc, item_code asc",
		start=clean_offset,
		limit=clean_limit,
	)
	hydrated = _hydrate_samesite_items(
		rows,
		selling_price_list=clean_selling_pl,
		hpp_price_list=clean_hpp_pl,
		include_hpp=include_hpp,
		existing_lookup=existing_lookup,
	)
	return {
		"available": True,
		"source_mode": "same_site",
		"items": hydrated,
		"total_count": total_count,
		"has_more": (clean_offset + len(rows)) < total_count,
		"error": None,
	}


def copy_items_to_outlet(
	outlet_doc,
	item_codes: list[str],
	options: dict,
	*,
	include_hpp: bool,
	ensure_unit_fn,
	ensure_category_fn,
) -> dict:
	source_mode = resolve_import_source_mode(outlet_doc)
	if source_mode == "unavailable":
		frappe.throw(
			_("Sumber Item ERPNext tidak tersedia untuk outlet ini."),
			frappe.ValidationError,
		)

	unique_codes = list(
		dict.fromkeys((code or "").strip() for code in item_codes if isinstance(code, str) and code.strip())
	)
	if not unique_codes:
		frappe.throw(_("Pilih minimal satu item untuk disalin."), frappe.ValidationError)
	if len(unique_codes) > MAX_COPY_BATCH_SIZE:
		frappe.throw(
			_("Maksimal {0} item per proses salin.").format(MAX_COPY_BATCH_SIZE),
			frappe.ValidationError,
		)

	clean_source = (options.get("source_type") or "item_master").strip().lower()
	clean_pg = (options.get("price_group") or "").strip()
	clean_selling_pl = (options.get("selling_price_list") or "").strip()
	clean_hpp_pl = (options.get("hpp_price_list") or "").strip() if include_hpp else ""
	enable_inventory = bool(cint(getattr(outlet_doc, "enable_inventory", 0)))
	show_in_pos = 1 if not enable_inventory else parse_flag(options.get("show_in_pos", 1), "Tampil di kasir")
	track_stock = parse_flag(options.get("track_stock", 1), "Lacak stok")

	hydrated_by_code = _fetch_items_for_copy(
		outlet_doc,
		source_mode=source_mode,
		source_type=clean_source,
		item_codes=unique_codes,
		price_group=clean_pg,
		selling_price_list=clean_selling_pl,
		hpp_price_list=clean_hpp_pl,
		include_hpp=include_hpp,
	)

	existing_lookup = _load_outlet_existing_products(outlet_doc.name)
	created: list[dict] = []
	skipped: list[dict] = []

	for code in unique_codes:
		item = hydrated_by_code.get(code.lower())
		if not item:
			skipped.append({"item_code": code, "item_name": code, "reason": "not_found"})
			continue

		dup = _find_existing_match(existing_lookup, item["item_code"], item["item_name"])
		if dup:
			skipped.append(
				{
					"item_code": item["item_code"],
					"item_name": item["item_name"],
					"reason": "already_exists",
					"existing_product": dup.get("name"),
				}
			)
			continue

		category_id = ensure_category_fn(outlet_doc.name, item.get("item_group"))
		unit_id = ensure_unit_fn(outlet_doc.name, item.get("stock_uom"))
		purchase_uom = (item.get("purchase_uom") or "").strip()
		purchase_cf = flt(item.get("purchase_conversion_factor") or 1.0) or 1.0
		if purchase_uom.lower() == (item.get("stock_uom") or "").strip().lower():
			purchase_uom = ""
			purchase_cf = 1.0

		prod_doc = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": outlet_doc.name,
				"product_name": item["item_name"],
				"sku": item["item_code"],
				"hq_item_code": item["item_code"],
				"barcode": item.get("barcode") or None,
				"category": category_id,
				"unit": unit_id,
				"purchase_uom": purchase_uom or None,
				"purchase_conversion_factor": purchase_cf,
				"price": round(max(0.0, flt(item.get("selling_price"))), 2),
				"hpp": round(max(0.0, flt(item.get("hpp_price"))), 2) if include_hpp else 0.0,
				"track_stock": track_stock,
				"show_in_pos": show_in_pos,
				"description": _clean_description(item.get("description")),
				"is_active": 1,
			}
		).insert(ignore_permissions=True)

		if item.get("image") and source_mode == "same_site":
			cloned_url = clone_local_image_for_outlet(
				item["image"],
				outlet_doc.name,
				"POS 2 Product",
				prod_doc.name,
			)
			if cloned_url:
				frappe.db.set_value("POS 2 Product", prod_doc.name, "image", cloned_url, update_modified=False)
				prod_doc.image = cloned_url

		match_entry = {
			"name": prod_doc.name,
			"product_name": prod_doc.product_name,
			"sku": prod_doc.sku,
			"hq_item_code": prod_doc.hq_item_code,
		}
		existing_lookup["by_hq"][item["item_code"].lower()] = match_entry
		existing_lookup["by_sku"][item["item_code"].lower()] = match_entry
		existing_lookup["by_name"][item["item_name"].lower()] = match_entry

		created.append(
			{
				"name": prod_doc.name,
				"item_code": item["item_code"],
				"product_name": prod_doc.product_name,
				"price": float(prod_doc.price or 0),
				"hpp": float(prod_doc.hpp or 0) if include_hpp else None,
			}
		)

	return {
		"created_count": len(created),
		"skipped_count": len(skipped),
		"created": created,
		"skipped": skipped,
	}


def _fetch_items_for_copy(
	outlet_doc,
	*,
	source_mode: str,
	source_type: str,
	item_codes: list[str],
	price_group: str,
	selling_price_list: str,
	hpp_price_list: str,
	include_hpp: bool,
) -> dict[str, dict]:
	if source_mode == "remote":
		try:
			remote_map = hq_bridge.fetch_hq_items_by_codes(outlet_doc, item_codes)
		except hq_bridge.HQBridgeError as exc:
			frappe.throw(str(exc), frappe.ValidationError)
		result: dict[str, dict] = {}
		for code_key, raw in remote_map.items():
			normalized = _normalize_remote_item(raw, include_hpp=include_hpp, existing_lookup=None)
			result[code_key] = normalized
		return result

	pg_rates: dict[str, float] = {}
	if source_type == "price_group" and price_group:
		pg_data = load_price_group_items(price_group)
		for row in pg_data["items"]:
			pg_rates[row["item_code"].lower()] = flt(row["rate"])

	rows = frappe.get_all(
		"Item",
		filters={"disabled": 0, "item_code": ["in", item_codes]},
		fields=_ITEM_FIELDS,
		limit=len(item_codes),
	)
	hydrated = _hydrate_samesite_items(
		rows,
		selling_price_list=selling_price_list,
		hpp_price_list=hpp_price_list,
		include_hpp=include_hpp,
		existing_lookup=None,
		price_group_rates=pg_rates or None,
	)
	return {item["item_code"].lower(): item for item in hydrated}


def _list_price_group_import_items(
	*,
	price_group_name: str,
	item_group: str,
	item_type: str,
	selling_price_list: str,
	hpp_price_list: str,
	search: str,
	limit: int,
	offset: int,
	include_hpp: bool,
	existing_lookup: dict,
) -> dict:
	if not price_group_name:
		return {
			"available": True,
			"source_mode": "same_site",
			"items": [],
			"total_count": 0,
			"has_more": False,
			"error": None,
		}
	pg_data = load_price_group_items(price_group_name)
	ordered_codes = [row["item_code"] for row in pg_data["items"]]
	pg_rates = {row["item_code"].lower(): flt(row["rate"]) for row in pg_data["items"]}
	if not ordered_codes:
		return {
			"available": True,
			"source_mode": "same_site",
			"items": [],
			"total_count": 0,
			"has_more": False,
			"error": None,
		}

	raw_rows = frappe.get_all(
		"Item",
		filters={"disabled": 0, "item_code": ["in", ordered_codes]},
		fields=_ITEM_FIELDS,
		limit=len(ordered_codes),
	)
	by_code = {row.item_code.lower(): row for row in raw_rows}
	ordered_rows = [by_code[code.lower()] for code in ordered_codes if code.lower() in by_code]

	search_lower = search.lower()
	filtered_rows = []
	for row in ordered_rows:
		if item_group and (row.item_group or "").strip() != item_group:
			continue
		if item_type == "sales" and not cint(row.is_sales_item):
			continue
		if item_type == "raw" and cint(row.is_sales_item):
			continue
		if search_lower:
			hay = f"{row.item_code or ''} {row.item_name or ''}".lower()
			if search_lower not in hay:
				continue
		filtered_rows.append(row)

	total_count = len(filtered_rows)
	page_rows = filtered_rows[offset : offset + limit]
	hydrated = _hydrate_samesite_items(
		page_rows,
		selling_price_list=selling_price_list,
		hpp_price_list=hpp_price_list,
		include_hpp=include_hpp,
		existing_lookup=existing_lookup,
		price_group_rates=pg_rates,
	)
	return {
		"available": True,
		"source_mode": "same_site",
		"items": hydrated,
		"total_count": total_count,
		"has_more": (offset + len(page_rows)) < total_count,
		"error": None,
	}


def _list_remote_import_items(
	outlet_doc,
	*,
	search: str,
	limit: int,
	offset: int,
	include_hpp: bool,
	existing_lookup: dict,
) -> dict:
	try:
		raw_items = hq_bridge.list_hq_catalog_items(outlet_doc, search=search or None, limit=500)
	except hq_bridge.HQBridgeError as exc:
		return {
			"available": True,
			"source_mode": "remote",
			"items": [],
			"total_count": 0,
			"has_more": False,
			"error": str(exc),
		}
	total_count = len(raw_items)
	page = raw_items[offset : offset + limit]
	items = [
		_normalize_remote_item(row, include_hpp=include_hpp, existing_lookup=existing_lookup)
		for row in page
	]
	return {
		"available": True,
		"source_mode": "remote",
		"items": items,
		"total_count": total_count,
		"has_more": (offset + len(page)) < total_count,
		"error": None,
	}


def _normalize_remote_item(row: dict, *, include_hpp: bool, existing_lookup: dict | None) -> dict:
	code = (row.get("hq_item_code") or "").strip()
	name = (row.get("item_name") or code).strip()
	base_uom = (row.get("base_stock_uom") or row.get("stock_uom") or "").strip()
	purchase_uom = (row.get("stock_uom") or "").strip()
	has_distinct = bool(purchase_uom and base_uom and purchase_uom.lower() != base_uom.lower())
	cf = flt(row.get("conversion_factor") or 1.0) if has_distinct else 1.0
	raw_rate = flt(row.get("hq_rate") or 0)
	hpp_val = round(raw_rate / cf, 2) if (cf > 1 and raw_rate > 0) else round(raw_rate, 2)
	dup = _find_existing_match(existing_lookup, code, name) if existing_lookup else None
	return {
		"item_code": code,
		"item_name": name,
		"item_group": (row.get("item_group") or "").strip(),
		"stock_uom": base_uom,
		"purchase_uom": purchase_uom if has_distinct else "",
		"purchase_conversion_factor": cf if has_distinct else 1.0,
		"barcode": "",
		"image": "",
		"description": "",
		"is_sales_item": 1,
		"is_stock_item": 1,
		"selling_price": 0.0,
		"hpp_price": hpp_val if include_hpp else None,
		"already_exists": bool(dup),
		"existing_product_name": dup.get("product_name") if dup else None,
	}


def _hydrate_samesite_items(
	rows: list,
	*,
	selling_price_list: str,
	hpp_price_list: str,
	include_hpp: bool,
	existing_lookup: dict | None,
	price_group_rates: dict[str, float] | None = None,
) -> list[dict]:
	valid_rows = [row for row in rows if (row.get("item_code") or "").strip()]
	if not valid_rows:
		return []
	codes = list(dict.fromkeys((row.get("item_code") or "").strip() for row in valid_rows))

	selling_entries = _load_price_list_entries(codes, selling_price_list) if selling_price_list else {}
	hpp_entries = _load_price_list_entries(codes, hpp_price_list) if (include_hpp and hpp_price_list) else {}
	barcodes = _load_item_barcodes(codes)
	uom_cf_map = _load_uom_conversions(codes)

	items: list[dict] = []
	for row in valid_rows:
		code = (row.get("item_code") or "").strip()
		code_key = code.lower()
		name = (row.get("item_name") or code).strip()
		stock_uom = (row.get("stock_uom") or "").strip()
		purchase_uom = (row.get("purchase_uom") or "").strip()
		cf = 1.0
		if purchase_uom and stock_uom and purchase_uom.lower() != stock_uom.lower():
			cf = flt((uom_cf_map.get(code_key) or {}).get(purchase_uom.lower()) or 1.0) or 1.0
		else:
			purchase_uom = ""

		if price_group_rates is not None and code_key in price_group_rates and not selling_price_list:
			selling_price = round(max(0.0, flt(price_group_rates[code_key])), 2)
		elif selling_price_list:
			selling_price = _resolve_unit_rate(
				code_key, stock_uom, selling_entries.get(code_key) or [], uom_cf_map.get(code_key) or {}
			)
		else:
			selling_price = 0.0

		hpp_price = None
		if include_hpp:
			if hpp_price_list:
				hpp_price = _resolve_unit_rate(
					code_key, stock_uom, hpp_entries.get(code_key) or [], uom_cf_map.get(code_key) or {}
				)
			if not hpp_price:
				lpr = flt(row.get("last_purchase_rate") or 0)
				val_rate = flt(row.get("valuation_rate") or 0)
				hpp_price = round(max(0.0, lpr if lpr > 0 else val_rate), 2)

		dup = _find_existing_match(existing_lookup, code, name) if existing_lookup else None
		items.append(
			{
				"item_code": code,
				"item_name": name,
				"item_group": (row.get("item_group") or "").strip(),
				"stock_uom": stock_uom,
				"purchase_uom": purchase_uom,
				"purchase_conversion_factor": cf,
				"barcode": barcodes.get(code_key, ""),
				"image": (row.get("image") or "").strip(),
				"description": row.get("description") or "",
				"is_sales_item": 1 if cint(row.get("is_sales_item")) else 0,
				"is_stock_item": 1 if cint(row.get("is_stock_item")) else 0,
				"selling_price": selling_price,
				"hpp_price": hpp_price,
				"already_exists": bool(dup),
				"existing_product_name": dup.get("product_name") if dup else None,
			}
		)
	return items


def _load_price_list_entries(codes: list[str], price_list: str) -> dict[str, list[dict]]:
	if not codes or not price_list or not frappe.db.exists("DocType", "Item Price"):
		return {}
	rows = frappe.get_all(
		"Item Price",
		filters={"price_list": price_list, "item_code": ["in", codes]},
		fields=_ITEM_PRICE_FIELDS,
		limit=0,
	)
	return hq_bridge._resolve_item_price_entries(rows, today())


def _resolve_unit_rate(
	code_key: str,
	stock_uom: str,
	entries: list[dict],
	cf_by_uom: dict[str, float],
) -> float:
	if not entries:
		return 0.0
	stock_key = stock_uom.lower()
	for entry in entries:
		uom_key = (entry.get("uom") or "").strip().lower()
		if not uom_key or uom_key == stock_key:
			return round(max(0.0, flt(entry.get("rate"))), 2)
	first = entries[0]
	rate = flt(first.get("rate"))
	uom_key = (first.get("uom") or "").strip().lower()
	cf = flt(cf_by_uom.get(uom_key) or 0)
	if cf > 0:
		return round(max(0.0, rate / cf), 2)
	return round(max(0.0, rate), 2)


def _load_item_barcodes(codes: list[str]) -> dict[str, str]:
	if not codes or not frappe.db.exists("DocType", "Item Barcode"):
		return {}
	rows = frappe.get_all(
		"Item Barcode",
		filters={"parent": ["in", codes], "parenttype": "Item"},
		fields=["parent", "barcode"],
		order_by="idx asc",
		limit=0,
	)
	result: dict[str, str] = {}
	for row in rows:
		key = (row.parent or "").strip().lower()
		bc = (row.barcode or "").strip()
		if key and bc and key not in result:
			result[key] = bc
	return result


def _load_uom_conversions(codes: list[str]) -> dict[str, dict[str, float]]:
	if not codes or not frappe.db.exists("DocType", "UOM Conversion Detail"):
		return {}
	rows = frappe.get_all(
		"UOM Conversion Detail",
		filters={"parent": ["in", codes], "parenttype": "Item"},
		fields=["parent", "uom", "conversion_factor"],
		limit=0,
	)
	return hq_bridge._build_uom_conversion_map(rows)


def _load_outlet_existing_products(outlet: str) -> dict:
	rows = frappe.get_all(
		"POS 2 Product",
		filters={"outlet": outlet},
		fields=["name", "product_name", "sku", "hq_item_code"],
		limit=0,
	)
	by_hq: dict[str, dict] = {}
	by_sku: dict[str, dict] = {}
	by_name: dict[str, dict] = {}
	for row in rows:
		entry = dict(row)
		hq = (row.hq_item_code or "").strip().lower()
		sku = (row.sku or "").strip().lower()
		name = (row.product_name or "").strip().lower()
		if hq:
			by_hq[hq] = entry
		if sku:
			by_sku[sku] = entry
		if name:
			by_name[name] = entry
	return {"by_hq": by_hq, "by_sku": by_sku, "by_name": by_name}


def _find_existing_match(existing_lookup: dict, item_code: str, item_name: str) -> dict | None:
	code_key = (item_code or "").strip().lower()
	name_key = (item_name or "").strip().lower()
	if code_key and code_key in existing_lookup["by_hq"]:
		return existing_lookup["by_hq"][code_key]
	if code_key and code_key in existing_lookup["by_sku"]:
		return existing_lookup["by_sku"][code_key]
	if name_key and name_key in existing_lookup["by_name"]:
		return existing_lookup["by_name"][name_key]
	return None


def _sort_hpp_price_lists(names: list[str]) -> list[str]:
	def sort_key(name: str) -> tuple[int, str]:
		lower = name.lower()
		if lower in _PREFERRED_HPP_LIST_KEYS:
			return (_PREFERRED_HPP_LIST_KEYS.index(lower), lower)
		return (len(_PREFERRED_HPP_LIST_KEYS), lower)

	return sorted(names, key=sort_key)


def _clean_description(raw: str | None) -> str:
	if not raw:
		return ""
	plain = frappe.utils.strip_html(str(raw)).strip()
	return plain[:500]
