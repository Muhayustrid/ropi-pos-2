import re

import frappe
from frappe.utils import cint

from ropi_pos_2 import hq_bridge
from ropi_pos_2.validation import normalize_code

_CLEAN_OUTLET_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,23}$")
_FRC_TAG_RE = re.compile(r"(?i)\(?frc\)?")
_NON_ALNUM_RE = re.compile(r"[^A-Za-z0-9]+")


def _get_inmemory_frc_adapter():
	override = hq_bridge.get_hq_adapter_override()
	if (
		override is not None
		and not callable(override)
		and getattr(override, "frc_customers", None) is not None
	):
		return override
	return None


def has_erpnext_customer_doctype() -> bool:
	if _get_inmemory_frc_adapter() is not None:
		return True
	return bool(frappe.db.exists("DocType", "Customer"))


def is_frc_customer_name(customer_name: str | None) -> bool:
	return "FRC" in (customer_name or "").upper()


def get_frc_customer(customer_id: str) -> dict | None:
	adapter = _get_inmemory_frc_adapter()
	if adapter is not None:
		return adapter.get_frc_customer(customer_id)
	return frappe.db.get_value(
		"Customer",
		customer_id,
		["name", "customer_name", "mobile_no", "disabled"],
		as_dict=True,
	)


def fetch_frc_customers(search: str = "") -> list[dict]:
	if not has_erpnext_customer_doctype():
		return []
	adapter = _get_inmemory_frc_adapter()
	if adapter is not None:
		return adapter.list_frc_customers(search=search)

	rows = frappe.get_all(
		"Customer",
		filters={"customer_name": ["like", "%FRC%"]},
		fields=["name", "customer_name", "customer_group", "territory", "mobile_no", "disabled"],
		order_by="customer_name asc, name asc",
		limit=0,
	)
	needle = (search or "").strip().lower()
	result: list[dict] = []
	for row in rows:
		if not is_frc_customer_name(row.customer_name):
			continue
		if needle and not _matches_customer_search(row, needle):
			continue
		result.append(
			{
				"name": row.name,
				"customer_name": (row.customer_name or "").strip(),
				"customer_group": (row.customer_group or "").strip(),
				"territory": (row.territory or "").strip(),
				"mobile_no": (row.mobile_no or "").strip(),
				"disabled": cint(row.disabled),
			}
		)
	return result


def derive_frc_outlet_code(customer_id: str, customer_name: str) -> str:
	candidate = normalize_code(customer_id)
	if _CLEAN_OUTLET_CODE_RE.match(candidate) and not frappe.db.exists("POS 2 Outlet", candidate):
		return candidate

	base = _build_frc_slug_code(customer_name)
	if not frappe.db.exists("POS 2 Outlet", base):
		return base

	suffix = 2
	while True:
		suffix_str = f"-{suffix}"
		numbered = f"{base[: 24 - len(suffix_str)].rstrip('-')}{suffix_str}"
		if not frappe.db.exists("POS 2 Outlet", numbered):
			return numbered
		suffix += 1


def sync_linked_outlet_from_customer(doc, method: str | None = None) -> None:
	# Never block native ERPNext Customer writes during install/migrate or partial setups.
	if frappe.flags.in_install or frappe.flags.in_migrate:
		return
	if not frappe.db.table_exists("POS 2 Outlet"):
		return

	linked_outlets = frappe.get_all(
		"POS 2 Outlet",
		filters={"hq_customer_name": doc.name},
		fields=["name", "outlet_name"],
		limit=0,
	)

	new_name = (getattr(doc, "customer_name", None) or "").strip()
	if method == "on_update" and new_name:
		for outlet in linked_outlets:
			if (outlet.outlet_name or "").strip() != new_name:
				frappe.db.set_value(
					"POS 2 Outlet",
					outlet.name,
					"outlet_name",
					new_name,
					update_modified=True,
				)

	if linked_outlets or is_frc_customer_name(new_name):
		try:
			frappe.publish_realtime("pos2_frc_customers_updated", {"customer": doc.name})
		except Exception:
			frappe.log_error(title="ROPI POS 2 FRC realtime notify failed")


def _matches_customer_search(row, needle: str) -> bool:
	haystack = " ".join(
		[
			str(row.name or ""),
			str(row.customer_name or ""),
			str(row.territory or ""),
		]
	).lower()
	return needle in haystack


def _build_frc_slug_code(customer_name: str) -> str:
	cleaned = _FRC_TAG_RE.sub("", customer_name or "")
	slug = _NON_ALNUM_RE.sub("-", cleaned).strip("-").upper()
	if not slug:
		return "FRC-OUTLET"
	return f"FRC-{slug}"[:20].rstrip("-")
