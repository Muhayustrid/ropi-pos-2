import frappe
from frappe.utils import cint

DEFAULT_HQ_SUPPLIER_NAME = "PT. JUARA ROTI INDONESIA"


def ensure_default_hq_supplier(
	auto_allow_outlet: str | None = None,
	*,
	seed_existing_frc: bool = False,
) -> str | None:
	"""Ensure a default global HQ supplier exists and optionally enroll a new FRC outlet."""
	if not frappe.db.exists("DocType", "POS 2 Supplier") or not frappe.db.exists(
		"DocType", "POS 2 Supplier Outlet"
	):
		return None

	existing_name = _find_default_hq_supplier_name()
	if existing_name:
		if auto_allow_outlet:
			_append_allowed_outlet_if_missing(existing_name, auto_allow_outlet)
		return existing_name

	outlets: list[str] = []
	if seed_existing_frc:
		outlets.extend(_list_active_frc_outlets())
	if auto_allow_outlet and auto_allow_outlet not in outlets:
		outlets.append(auto_allow_outlet)

	doc = frappe.get_doc(
		{
			"doctype": "POS 2 Supplier",
			"supplier_name": DEFAULT_HQ_SUPPLIER_NAME,
			"is_global": 1,
			"is_hq_supplier": 1,
			"is_active": 1,
			"allowed_outlets": [{"outlet": code} for code in outlets],
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def is_frc_outlet(outlet: str) -> bool:
	if not outlet:
		return False
	row = frappe.db.get_value(
		"POS 2 Outlet",
		outlet,
		["hq_bridge_mode", "hq_customer_name"],
		as_dict=True,
	)
	if not row:
		return False
	return bool((row.hq_customer_name or "").strip()) or (row.hq_bridge_mode or "Off").strip() != "Off"


def validate_supplier_for_outlet(
	outlet: str,
	supplier: str | None,
	field_label: str = "Supplier",
	*,
	allow_revoked_global: bool = False,
) -> None:
	if not supplier:
		return
	if not isinstance(supplier, str):
		frappe.throw(f"{field_label} tidak valid.", frappe.ValidationError)

	row = frappe.db.get_value(
		"POS 2 Supplier",
		supplier,
		["name", "outlet", "is_global", "is_hq_supplier"],
		as_dict=True,
	)
	# Missing link targets are reported by Frappe's own link validation.
	if not row:
		return
	if is_supplier_allowed_for_outlet(row, outlet, allow_revoked_global=allow_revoked_global):
		return
	if cint(row.is_global):
		frappe.throw(
			f"{field_label} global ini tidak diizinkan bertransaksi dengan outlet {outlet}.",
			frappe.ValidationError,
		)
	frappe.throw(
		f"{field_label} harus berasal dari outlet yang sama ({outlet}).",
		frappe.ValidationError,
	)


def is_supplier_allowed_for_outlet(
	supplier_row,
	outlet: str,
	*,
	allow_revoked_global: bool = False,
) -> bool:
	if not supplier_row or not outlet:
		return False
	if not cint(supplier_row.get("is_global")):
		return supplier_row.get("outlet") == outlet
	if allow_revoked_global:
		return True
	# Global HQ suppliers (e.g. PT. JUARA ROTI INDONESIA) apply automatically to all FRC outlets.
	if cint(supplier_row.get("is_hq_supplier")) and is_frc_outlet(outlet):
		return True
	return bool(
		frappe.db.exists(
			"POS 2 Supplier Outlet",
			{
				"parent": supplier_row.get("name"),
				"parenttype": "POS 2 Supplier",
				"outlet": outlet,
			},
		)
	)


def get_allowed_global_supplier_names(outlet: str) -> list[str]:
	if not outlet:
		return []
	names: list[str] = []
	if is_frc_outlet(outlet):
		hq_rows = frappe.get_all(
			"POS 2 Supplier",
			filters={"is_global": 1, "is_hq_supplier": 1},
			pluck="name",
			ignore_permissions=True,
		)
		names.extend(hq_rows)
	explicit_rows = frappe.get_all(
		"POS 2 Supplier Outlet",
		filters={"parenttype": "POS 2 Supplier", "outlet": outlet},
		pluck="parent",
		ignore_permissions=True,
	)
	names.extend(explicit_rows)
	return list(dict.fromkeys(name for name in names if name))


def get_supplier_allowed_outlets_map(supplier_names: list[str]) -> dict[str, list[str]]:
	unique_names = list(dict.fromkeys(name for name in supplier_names if name))
	if not unique_names:
		return {}
	rows = frappe.get_all(
		"POS 2 Supplier Outlet",
		filters={"parenttype": "POS 2 Supplier", "parent": ["in", unique_names]},
		fields=["parent", "outlet"],
		order_by="idx asc",
		ignore_permissions=True,
	)
	mapping: dict[str, list[str]] = {name: [] for name in unique_names}
	for row in rows:
		if row.outlet and row.outlet not in mapping[row.parent]:
			mapping[row.parent].append(row.outlet)
	return mapping


def _find_default_hq_supplier_name() -> str | None:
	rows = frappe.get_all(
		"POS 2 Supplier",
		filters={"is_global": 1, "is_hq_supplier": 1},
		fields=["name"],
		order_by="creation asc",
		limit=1,
		ignore_permissions=True,
	)
	return rows[0].name if rows else None


def _list_active_frc_outlets() -> list[str]:
	rows = frappe.get_all(
		"POS 2 Outlet",
		filters={"is_active": 1},
		fields=["name", "hq_bridge_mode", "hq_customer_name"],
		order_by="outlet_name asc, name asc",
		ignore_permissions=True,
	)
	outlets: list[str] = []
	for row in rows:
		has_hq_customer = bool((row.hq_customer_name or "").strip())
		has_bridge = (row.hq_bridge_mode or "Off").strip() != "Off"
		if has_hq_customer or has_bridge:
			outlets.append(row.name)
	return outlets


def _append_allowed_outlet_if_missing(supplier_name: str, outlet: str) -> None:
	if frappe.db.exists(
		"POS 2 Supplier Outlet",
		{"parent": supplier_name, "parenttype": "POS 2 Supplier", "outlet": outlet},
	):
		return
	doc = frappe.get_doc("POS 2 Supplier", supplier_name)
	doc.append("allowed_outlets", {"outlet": outlet})
	doc.save(ignore_permissions=True)
