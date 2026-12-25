import frappe
from frappe.utils import cint

from ropi_pos_2.hq_bridge import (
	ALLOWED_BRIDGE_MODES,
	HQBridgeError,
	pull_purchase_order_hq_status,
	scrub_hq_error,
)


def sync_open_hq_purchase_orders(limit: int = 50) -> dict:
	"""Scheduled fallback job: pull live HQ SO/delivery/invoice status for open HQ POs."""
	if not frappe.db.table_exists("POS 2 Purchase Order"):
		return {"checked": 0, "updated": 0, "failed": 0}

	clean_limit = max(1, min(200, cint(limit) or 50))
	po_rows = frappe.get_all(
		"POS 2 Purchase Order",
		filters={
			"status": "Ordered",
			"is_hq_order": 1,
			"hq_sync_status": "Synced",
			"hq_sales_order": ["is", "set"],
		},
		fields=["name", "outlet", "po_no", "hq_sales_order"],
		order_by="hq_last_synced_at asc, modified asc",
		limit=clean_limit,
		ignore_permissions=True,
	)

	outlet_cache: dict[str, object] = {}
	checked = 0
	updated = 0
	failed = 0

	for po_row in po_rows:
		if not (po_row.hq_sales_order or "").strip():
			continue
		outlet_doc = _get_cached_outlet(outlet_cache, po_row.outlet)
		if not outlet_doc:
			continue
		mode = (outlet_doc.hq_bridge_mode or "Off").strip()
		if mode not in ALLOWED_BRIDGE_MODES:
			continue
		checked += 1
		if _sync_single_po_status(outlet_doc, po_row):
			updated += 1
		else:
			failed += 1
		if not frappe.flags.in_test:
			frappe.db.commit()

	return {"checked": checked, "updated": updated, "failed": failed}


def on_erpnext_hq_doc_change(doc, method: str | None = None) -> None:
	"""Same-Site ERPNext hook: refresh linked POS 2 PO status on SO/DN/SI changes without blocking ERPNext."""
	if frappe.flags.in_install or frappe.flags.in_migrate:
		return
	if not frappe.db.table_exists("POS 2 Purchase Order"):
		return

	so_names = _extract_sales_order_names(doc)
	if not so_names:
		return

	po_rows = frappe.get_all(
		"POS 2 Purchase Order",
		filters={
			"is_hq_order": 1,
			"status": "Ordered",
			"hq_sales_order": ["in", so_names],
		},
		fields=["name", "outlet", "po_no", "hq_sales_order"],
		limit=50,
		ignore_permissions=True,
	)
	if not po_rows:
		return

	outlet_cache: dict[str, object] = {}
	for po_row in po_rows:
		try:
			outlet_doc = _get_cached_outlet(outlet_cache, po_row.outlet)
			if not outlet_doc or (outlet_doc.hq_bridge_mode or "Off").strip() != "Same-Site":
				continue
			_sync_single_po_status(outlet_doc, po_row)
		except Exception:
			frappe.log_error(title=f"ROPI POS 2 HQ hook sync failed ({po_row.name})")


def _sync_single_po_status(outlet_doc, po_row) -> bool:
	try:
		result = pull_purchase_order_hq_status(outlet_doc, po_row)
	except (HQBridgeError, frappe.ValidationError) as exc:
		secrets = _extract_secrets(outlet_doc)
		safe_error = scrub_hq_error(str(exc), secrets=secrets)
		frappe.db.set_value("POS 2 Purchase Order", po_row.name, "hq_sync_error", safe_error)
		return False
	except Exception as exc:
		secrets = _extract_secrets(outlet_doc)
		safe_error = scrub_hq_error(str(exc), secrets=secrets)
		frappe.db.set_value("POS 2 Purchase Order", po_row.name, "hq_sync_error", safe_error)
		frappe.log_error(title=f"ROPI POS 2 HQ sync unexpected error ({po_row.name})")
		return False

	frappe.db.set_value(
		"POS 2 Purchase Order",
		po_row.name,
		{
			"hq_so_status": result["hq_so_status"],
			"hq_delivery_status": result["hq_delivery_status"],
			"hq_invoice_status": result["hq_invoice_status"],
			"hq_last_synced_at": result["hq_last_synced_at"],
			"hq_sync_error": "",
		},
	)
	return True


def _extract_sales_order_names(doc) -> list[str]:
	doctype = getattr(doc, "doctype", "") or (doc.get("doctype") if isinstance(doc, dict) else "")
	if doctype == "Sales Order":
		name = (getattr(doc, "name", None) or "").strip()
		return [name] if name else []

	items = doc.get("items") or []
	field = "against_sales_order" if doctype == "Delivery Note" else "sales_order"
	names: list[str] = []
	for row in items:
		val = (row.get(field) if isinstance(row, dict) else getattr(row, field, None)) or ""
		cleaned = str(val).strip()
		if cleaned and cleaned not in names:
			names.append(cleaned)
	return names


def _get_cached_outlet(cache: dict, outlet_name: str):
	if not outlet_name:
		return None
	if outlet_name not in cache:
		cache[outlet_name] = (
			frappe.get_doc("POS 2 Outlet", outlet_name)
			if frappe.db.exists("POS 2 Outlet", outlet_name)
			else None
		)
	return cache[outlet_name]


def _extract_secrets(outlet_doc) -> tuple[str, ...]:
	api_key = (getattr(outlet_doc, "hq_api_key", None) or "").strip()
	api_secret = (outlet_doc.get_password("hq_api_secret", raise_exception=False) or "").strip()
	webhook_secret = (outlet_doc.get_password("hq_webhook_secret", raise_exception=False) or "").strip()
	return (
		f"{api_key}:{api_secret}" if (api_key and api_secret) else "",
		api_key,
		api_secret,
		webhook_secret,
	)
