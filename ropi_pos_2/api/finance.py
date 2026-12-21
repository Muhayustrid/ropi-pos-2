import frappe

from ropi_pos_2.api.catalog import (
	_apply_common_flags,
	_apply_required_name,
	_get_or_new_doc,
	_list_simple_master,
	_require_scoped_record,
	_serialize_doc,
)
from ropi_pos_2.api.common import delete_or_archive, parse_dict_arg, require_str
from ropi_pos_2.security import ROLE_MANAGER, require_outlet_access

EXPENSE_CATEGORY_FIELDS = ("name", "outlet", "category_name", "sort_order", "is_active")


@frappe.whitelist(methods=["GET", "POST"])
def list_expense_categories(outlet: str, include_inactive: int = 0) -> list:
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
	return _list_simple_master(
		"POS 2 Expense Category",
		clean_outlet,
		include_inactive,
		EXPENSE_CATEGORY_FIELDS,
		"sort_order asc, category_name asc",
	)


@frappe.whitelist(methods=["POST"])
def save_expense_category(outlet: str, data: dict | str) -> dict:
	clean_outlet = require_str(outlet, "Outlet")
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
	payload = parse_dict_arg(data, "Data kategori pengeluaran")
	doc = _get_or_new_doc(
		"POS 2 Expense Category",
		clean_outlet,
		payload.get("name"),
		"Kategori pengeluaran",
	)
	_apply_required_name(doc, payload, "category_name", "Nama kategori pengeluaran")
	_apply_common_flags(doc, payload, with_sort_order=True)
	doc.save()
	return _serialize_doc(doc, EXPENSE_CATEGORY_FIELDS)


@frappe.whitelist(methods=["POST"])
def delete_expense_category(outlet: str, name: str) -> dict:
	_, clean_name = _require_scoped_record(
		"POS 2 Expense Category",
		outlet,
		name,
		"Kategori pengeluaran",
	)
	return delete_or_archive(
		"POS 2 Expense Category",
		clean_name,
		[("POS 2 Expense", {"category": clean_name})],
	)
