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
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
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
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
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
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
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
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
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
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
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
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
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
	# Cashiers may create new customers, but updating an existing customer requires Manager+.
	min_role = ROLE_MANAGER if name else ROLE_CASHIER
	require_outlet_access(clean_outlet, min_role=min_role)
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
		doc.sort_order = _parse_optional_int(payload["sort_order"], "Urutan", default=0)
	if "is_active" in payload:
		doc.is_active = _parse_flag(payload["is_active"], "Status aktif")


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
		doc.track_stock = _parse_flag(payload["track_stock"], "Lacak stok")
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


def _parse_flag(value, field_label: str) -> int:
	if isinstance(value, bool):
		return 1 if value else 0
	if isinstance(value, int) and value in (0, 1):
		return value
	if isinstance(value, str):
		cleaned = value.strip().lower()
		if cleaned in ("1", "true"):
			return 1
		if cleaned in ("0", "false"):
			return 0
	frappe.throw(f"{field_label} harus berupa nilai boolean yang valid.", frappe.ValidationError)
