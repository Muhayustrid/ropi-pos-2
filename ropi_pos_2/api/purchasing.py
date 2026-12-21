import frappe
from frappe.utils import cint

from ropi_pos_2.api.catalog import (
	_apply_common_flags,
	_apply_optional_text,
	_apply_required_name,
	_get_or_new_doc,
	_list_searchable_master,
	_require_scoped_record,
	_serialize_doc,
)
from ropi_pos_2.api.common import delete_or_archive, parse_dict_arg, require_str
from ropi_pos_2.security import ROLE_MANAGER, require_outlet_access

SUPPLIER_FIELDS = (
	"name",
	"outlet",
	"supplier_name",
	"phone",
	"address",
	"notes",
	"is_hq_supplier",
	"is_active",
)


@frappe.whitelist(methods=["GET", "POST"])
def list_suppliers(
	outlet: str,
	search: str | None = None,
	include_inactive: int = 0,
) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
	return _list_searchable_master(
		"POS 2 Supplier",
		clean_outlet,
		SUPPLIER_FIELDS,
		("supplier_name", "phone"),
		("supplier_name", "name"),
		search=search,
		include_inactive=include_inactive,
	)


@frappe.whitelist(methods=["POST"])
def save_supplier(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
	payload = parse_dict_arg(data, "Data supplier")
	doc = _get_or_new_doc("POS 2 Supplier", clean_outlet, payload.get("name"), "Supplier")
	_apply_required_name(doc, payload, "supplier_name", "Nama supplier")
	_apply_optional_text(
		doc,
		payload,
		(("phone", "Nomor telepon"), ("address", "Alamat"), ("notes", "Catatan")),
	)
	if "is_hq_supplier" in payload:
		doc.is_hq_supplier = 1 if cint(payload["is_hq_supplier"]) else 0
	_apply_common_flags(doc, payload)
	doc.save()
	return _serialize_doc(doc, SUPPLIER_FIELDS)


@frappe.whitelist(methods=["POST"])
def delete_supplier(outlet: str, name: str) -> dict:
	_, clean_name = _require_scoped_record("POS 2 Supplier", outlet, name, "Supplier")
	reference_checks = [
		("POS 2 Purchase Order", {"supplier": clean_name}),
		("POS 2 Purchase Receipt", {"supplier": clean_name}),
		("POS 2 Purchase Payment", {"supplier": clean_name}),
	]
	return delete_or_archive("POS 2 Supplier", clean_name, reference_checks)
