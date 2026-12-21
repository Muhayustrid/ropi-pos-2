import math
import re

import frappe
from frappe.query_builder import Order
from frappe.utils import cint, flt, now_datetime

from ropi_pos_2.api.common import (
	MAX_UPLOAD_BYTES,
	delete_or_archive,
	optional_str,
	parse_dict_arg,
	parse_list_arg,
	reattach_outlet_file,
	require_str,
	save_private_outlet_file,
	validate_outlet_media_url,
)
from ropi_pos_2.security import ROLE_CASHIER, ROLE_MANAGER, ROLE_RANK, require_outlet_access

LIST_LIMIT = 500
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
	"price",
	"track_stock",
	"current_stock",
	"hq_item_code",
	"image",
	"description",
	"sort_order",
	"is_active",
)
PRODUCT_MANAGER_FIELDS = (*PRODUCT_CASHIER_FIELDS[:8], "hpp", *PRODUCT_CASHIER_FIELDS[8:])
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
_PACKAGE_CHILD_SPECS = (
	("items", "POS 2 Package Item", ["name", "parent", "product", "qty", "idx"]),
	("groups", "POS 2 Package Group", ["name", "parent", "group_title", "min_select", "max_select", "sort_order", "idx"]),
	("options", "POS 2 Package Option", ["name", "parent", "group_title", "product", "extra_price", "idx"]),
)


@frappe.whitelist(methods=["GET", "POST"])
def list_units(outlet: str, include_inactive: int = 0) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
	return _list_simple_master("POS 2 Unit", clean_outlet, include_inactive, UNIT_FIELDS, "sort_order asc, unit_name asc")


@frappe.whitelist(methods=["POST"])
def save_unit(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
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
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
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
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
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
) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	access = require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)
	clean_search = optional_str(search, "Pencarian")
	clean_category = optional_str(category, "Kategori")
	can_view_hpp = ROLE_RANK[access["role_level"]] >= ROLE_RANK[ROLE_MANAGER]
	fields = PRODUCT_MANAGER_FIELDS if can_view_hpp else PRODUCT_CASHIER_FIELDS

	table = frappe.qb.DocType("POS 2 Product")
	query = frappe.qb.from_(table).select(*(table[f] for f in fields)).where(table.outlet == clean_outlet)
	if not cint(include_inactive):
		query = query.where(table.is_active == 1)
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
	return query.limit(LIST_LIMIT).run(as_dict=True)


@frappe.whitelist(methods=["POST"])
def save_product(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
	payload = parse_dict_arg(data, "Data produk")
	doc = _get_or_new_doc("POS 2 Product", clean_outlet, payload.get("name"), "Produk")
	is_new = doc.is_new()
	old_hpp = flt(doc.hpp)

	_apply_product_fields(doc, clean_outlet, payload)
	doc.save()

	_record_manual_hpp_change(clean_outlet, doc, is_new=is_new, old_hpp=old_hpp)
	if doc.image:
		reattach_outlet_file(clean_outlet, doc.image, "POS 2 Product", doc.name)
	return _serialize_doc(doc, PRODUCT_MANAGER_FIELDS)


@frappe.whitelist(methods=["POST"])
def delete_product(outlet: str, name: str) -> dict:
	_, clean_name = _require_scoped_record("POS 2 Product", outlet, name, "Produk")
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
	for row in packages:
		for key, _, _ in _PACKAGE_CHILD_SPECS:
			row[key] = grouped[key].get(row["name"], [])
	return packages


@frappe.whitelist(methods=["POST"])
def save_package(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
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
	return delete_or_archive("POS 2 Package", clean_name, [("POS 2 Order Item", {"package": clean_name})])


@frappe.whitelist(methods=["POST"])
def upload_media(
	outlet: str,
	purpose: str = "image",
	attached_to_doctype: str | None = None,
	attached_to_name: str | None = None,
) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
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


def _list_simple_master(
	doctype: str,
	outlet: str,
	include_inactive: int,
	fields: tuple[str, ...],
	order_by: str,
) -> list:
	filters: dict = {"outlet": outlet}
	if not cint(include_inactive):
		filters["is_active"] = 1
	return frappe.get_all(doctype, filters=filters, fields=list(fields), order_by=order_by, limit=LIST_LIMIT)


def _require_scoped_record(doctype: str, outlet: str, name: str, label: str) -> tuple[str, str]:
	clean_outlet = require_str(outlet, "Outlet")
	clean_name = require_str(name, f"ID {label.lower()}")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
	_assert_doc_in_outlet(doctype, clean_name, clean_outlet, label)
	return clean_outlet, clean_name


def _assert_doc_in_outlet(doctype: str, name: str, outlet: str, label: str) -> None:
	doc_outlet = frappe.db.get_value(doctype, name, "outlet")
	if doc_outlet is None:
		frappe.throw(f"{label} '{name}' tidak ditemukan.", frappe.DoesNotExistError)
	if doc_outlet != outlet:
		frappe.throw(f"{label} '{name}' bukan milik outlet {outlet}.", frappe.PermissionError)


def _get_or_new_doc(doctype: str, outlet: str, raw_name, label: str):
	name = optional_str(raw_name, f"ID {label.lower()}")
	if name:
		_assert_doc_in_outlet(doctype, name, outlet, label)
		return frappe.get_doc(doctype, name)
	doc = frappe.new_doc(doctype)
	doc.outlet = outlet
	return doc


def _apply_required_name(doc, payload: dict, fieldname: str, label: str) -> None:
	if doc.is_new() or fieldname in payload:
		doc.set(fieldname, require_str(payload.get(fieldname), label))


def _apply_optional_text(doc, payload: dict, specs: tuple[tuple[str, str], ...]) -> None:
	for fieldname, label in specs:
		if fieldname in payload:
			doc.set(fieldname, optional_str(payload[fieldname], label) or "")


def _apply_optional_links(doc, payload: dict, specs: tuple[tuple[str, str], ...]) -> None:
	for fieldname, label in specs:
		if fieldname in payload:
			doc.set(fieldname, optional_str(payload[fieldname], label))


def _apply_common_flags(doc, payload: dict, *, with_sort_order: bool = False) -> None:
	if with_sort_order and "sort_order" in payload:
		doc.sort_order = cint(payload["sort_order"])
	if "is_active" in payload:
		doc.is_active = 1 if cint(payload["is_active"]) else 0


def _apply_product_fields(doc, outlet: str, payload: dict) -> None:
	# Allowlist only; never permit client override of outlet or current_stock.
	_apply_required_name(doc, payload, "product_name", "Nama produk")
	_apply_optional_links(doc, payload, (("sku", "SKU"), ("category", "Kategori"), ("unit", "Satuan")))
	_apply_optional_text(
		doc,
		payload,
		(("barcode", "Barcode"), ("hq_item_code", "Kode item HQ"), ("description", "Deskripsi")),
	)
	if "price" in payload:
		doc.price = _parse_float(payload["price"], "Harga jual")
	if "hpp" in payload:
		doc.hpp = _parse_float(payload["hpp"], "HPP")
	if "track_stock" in payload:
		doc.track_stock = 1 if cint(payload["track_stock"]) else 0
	if "image" in payload:
		doc.image = validate_outlet_media_url(outlet, payload["image"], "Gambar")
	_apply_common_flags(doc, payload, with_sort_order=True)


def _record_manual_hpp_change(outlet: str, doc, *, is_new: bool, old_hpp: float) -> None:
	new_hpp = flt(doc.hpp)
	if is_new or new_hpp == old_hpp or not frappe.db.table_exists("POS 2 HPP History"):
		return
	frappe.get_doc(
		{
			"doctype": "POS 2 HPP History",
			"outlet": outlet,
			"product": doc.name,
			"old_hpp": old_hpp,
			"new_hpp": new_hpp,
			"source": "Manual",
			"changed_at": now_datetime(),
			"changed_by": frappe.session.user,
		}
	).insert(ignore_permissions=True)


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
					"min_select": cint(r.get("min_select")),
					"max_select": _parse_optional_int(r.get("max_select"), "Max pilihan", default=1),
					"sort_order": cint(r.get("sort_order")),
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


def _fetch_package_children(doctype: str, fields: list[str], parentfield: str, parents: list[str]) -> dict[str, list]:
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


def _serialize_doc(doc, fields: tuple[str, ...]) -> dict:
	return {field: doc.get(field) for field in fields}


def _serialize_package_doc(doc) -> dict:
	data = _serialize_doc(doc, PACKAGE_FIELDS)
	for key, _, fields in _PACKAGE_CHILD_SPECS:
		child_fields = [f for f in fields if f != "parent"]
		data[key] = [{f: row.get(f) for f in child_fields} for row in (doc.get(key) or [])]
	return data


def _escape_like(value: str) -> str:
	return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


_FINITE_FLOAT_RE = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
_INT_RE = re.compile(r"[+-]?\d+")


def _parse_float(value, field_label: str) -> float:
	if isinstance(value, bool):
		frappe.throw(f"{field_label} harus berupa angka yang valid.", frappe.ValidationError)
	if isinstance(value, (int, float)):
		parsed = float(value)
	elif isinstance(value, str):
		cleaned = value.strip()
		if not _FINITE_FLOAT_RE.fullmatch(cleaned):
			frappe.throw(f"{field_label} harus berupa angka yang valid.", frappe.ValidationError)
		parsed = float(cleaned)
	else:
		frappe.throw(f"{field_label} harus berupa angka yang valid.", frappe.ValidationError)
	if not math.isfinite(parsed):
		frappe.throw(f"{field_label} harus berupa angka yang valid.", frappe.ValidationError)
	return parsed


def _parse_optional_int(value, field_label: str, *, default: int) -> int:
	if value is None or (isinstance(value, str) and not value.strip()):
		return default
	if isinstance(value, bool):
		frappe.throw(f"{field_label} harus berupa bilangan bulat yang valid.", frappe.ValidationError)
	if isinstance(value, int):
		return value
	if isinstance(value, str):
		cleaned = value.strip()
		if _INT_RE.fullmatch(cleaned):
			return int(cleaned)
	frappe.throw(f"{field_label} harus berupa bilangan bulat yang valid.", frappe.ValidationError)
