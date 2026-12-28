from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
import ipaddress
import json
import math
import re
from typing import Any, Protocol, runtime_checkable
from urllib.parse import quote, urlparse

import frappe
from frappe import _
import requests
from frappe.utils import cint, flt, now_datetime, today

ALLOWED_BRIDGE_MODES = ("Remote REST API", "Same-Site")
_LOCAL_HTTP_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_TOKEN_RE = re.compile(r"(?i)\btoken\s+[^\s\"',;)]+")
_AUTH_HEADER_RE = re.compile(r"(?i)\bauthorization\s*:\s*[^\r\n,;]+")
_WHITESPACE_RE = re.compile(r"[\s\x00-\x1f\x7f]")
_MAX_ERROR_LEN = 500
_REQUEST_TIMEOUT_SECONDS = 15
_SO_FIELDS = ["name", "docstatus", "status", "customer", "po_no", "per_delivered", "per_billed"]
_ITEM_FIELDS = ["item_code", "item_name", "item_group", "stock_uom", "sales_uom", "standard_rate"]
_ITEM_PRICE_FIELDS = ["item_code", "uom", "price_list_rate", "customer", "valid_from", "valid_upto"]
_WAREHOUSE_FIELDS = ["name", "warehouse_name", "company"]
_PREFERRED_HQ_WAREHOUSE_NAMES = frozenset({"gudang jakarta", "gudang barang jadi"})
_PREFERRED_HQ_PRICE_LISTS = ("harga frc", "harga outlet")
_LOCKED_SO_STATUSES = frozenset({"Closed", "Completed"})
_MAX_CATALOG_LIMIT = 500


class HQBridgeError(Exception):
	"""Remote or runtime HQ sync failure persisted on the local PO."""

	def __init__(
		self,
		message: str,
		*,
		hq_sales_order: str | None = None,
		hq_so_status: str | None = None,
	):
		super().__init__(message)
		self.hq_sales_order = (hq_sales_order or "").strip() or None
		self.hq_so_status = (hq_so_status or "").strip() or None


@runtime_checkable
class HQAdapter(Protocol):
	"""Transport contract between POS 2 HQ orchestration and an ERPNext HQ backend."""

	def sync(
		self,
		po_doc: Any,
		customer: str,
		items: list[dict],
		*,
		selling_price_list: str | None = None,
	) -> tuple[dict, bool]: ...

	def pull_status(self, so_name: str) -> dict: ...

	def revise(
		self,
		so_name: str,
		live_so: dict,
		po_doc: Any,
		customer: str,
		items: list[dict],
		*,
		selling_price_list: str | None = None,
	) -> dict: ...

	def cancel(self, so_name: str, live_so: dict) -> str: ...

	def list_warehouses(self) -> list[dict]: ...

	def list_catalog_items(
		self,
		*,
		item_groups: list[str],
		price_list: str,
		customer: str = "",
		search: str,
		limit: int,
	) -> list[dict]: ...

	def fetch_items_by_codes(
		self,
		*,
		item_codes: list[str],
		price_list: str,
		customer: str = "",
	) -> list[dict]: ...


_ADAPTER_OVERRIDE: ContextVar[HQAdapter | Callable[[Any, str], HQAdapter] | None] = ContextVar(
	"pos2_hq_adapter_override",
	default=None,
)


@contextmanager
def use_hq_adapter(adapter: HQAdapter | Callable[[Any, str], HQAdapter]):
	"""Temporarily route all HQ Bridge calls in this context through a custom adapter."""
	token = _ADAPTER_OVERRIDE.set(adapter)
	try:
		yield adapter
	finally:
		_ADAPTER_OVERRIDE.reset(token)


def get_hq_adapter_override() -> HQAdapter | Callable[[Any, str], HQAdapter] | None:
	return _ADAPTER_OVERRIDE.get()


def get_hq_adapter(outlet_doc, mode: str) -> HQAdapter:
	override = _ADAPTER_OVERRIDE.get()
	if override is not None:
		return override(outlet_doc, mode) if callable(override) else override

	auto_submit = bool(cint(outlet_doc.hq_auto_submit_so))
	if mode == "Same-Site":
		return SameSiteAdapter(auto_submit=auto_submit)

	base_url = _validate_hq_base_url(outlet_doc.hq_base_url)
	api_key = (outlet_doc.hq_api_key or "").strip()
	api_secret = (outlet_doc.get_password("hq_api_secret", raise_exception=False) or "").strip()
	if not api_key or not api_secret:
		frappe.throw(
			_("API Key dan API Secret HQ wajib diisi untuk mode Remote REST API."),
			frappe.ValidationError,
		)
	return RemoteHttpAdapter(base_url, api_key, api_secret, auto_submit=auto_submit)


def extract_outlet_hq_secrets(outlet_doc) -> tuple[str, ...]:
	api_key = (getattr(outlet_doc, "hq_api_key", None) or "").strip()
	get_pwd = getattr(outlet_doc, "get_password", None)
	api_secret = (get_pwd("hq_api_secret", raise_exception=False) or "").strip() if callable(get_pwd) else ""
	webhook_secret = (
		(get_pwd("hq_webhook_secret", raise_exception=False) or "").strip() if callable(get_pwd) else ""
	)
	return (
		f"{api_key}:{api_secret}" if (api_key and api_secret) else "",
		api_key,
		api_secret,
		webhook_secret,
	)


def check_hq_connection(outlet_doc) -> dict:
	"""Verify an outlet's HQ Bridge connectivity and return sanitized diagnostics."""
	mode = (getattr(outlet_doc, "hq_bridge_mode", None) or "Off").strip()
	if mode not in ALLOWED_BRIDGE_MODES:
		return {
			"ok": False,
			"mode": mode,
			"warehouse_count": 0,
			"sample_item_count": 0,
			"price_list": "",
			"error": _("HQ Bridge belum diaktifkan pada outlet ini."),
		}
	secrets = extract_outlet_hq_secrets(outlet_doc)
	price_list = resolve_hq_price_list(outlet_doc, mode=mode)
	try:
		warehouses = list_hq_warehouses(outlet_doc)
		items = list_hq_catalog_items(outlet_doc, limit=5)
	except (HQBridgeError, frappe.ValidationError) as exc:
		return {
			"ok": False,
			"mode": mode,
			"warehouse_count": 0,
			"sample_item_count": 0,
			"price_list": price_list,
			"error": scrub_hq_error(str(exc), secrets=secrets),
		}
	return {
		"ok": True,
		"mode": mode,
		"warehouse_count": len(warehouses),
		"sample_item_count": len(items),
		"price_list": price_list,
		"error": "",
	}


def sync_purchase_order_to_hq(outlet_doc, po_doc) -> dict:
	mode = _validate_bridge_mode(outlet_doc)
	customer, items = _validate_po_for_sync(outlet_doc, po_doc)
	selling_price_list = resolve_hq_price_list(outlet_doc, mode=mode)
	adapter = get_hq_adapter(outlet_doc, mode)
	so_data, already_existed = adapter.sync(po_doc, customer, items, selling_price_list=selling_price_list)
	return {
		"hq_sales_order": so_data["name"],
		"hq_so_status": so_data.get("status") or "",
		"hq_delivery_status": _format_delivery_status(so_data.get("per_delivered")),
		"hq_invoice_status": _format_invoice_status(so_data.get("per_billed")),
		"hq_last_synced_at": now_datetime(),
		"already_existed": already_existed,
	}


def pull_purchase_order_hq_status(outlet_doc, po_doc) -> dict:
	mode = _validate_bridge_mode(outlet_doc)
	so_name = _validate_hq_sales_order_name((po_doc.hq_sales_order or "").strip())
	adapter = get_hq_adapter(outlet_doc, mode)
	so_data = adapter.pull_status(so_name)
	_validate_pulled_so_identity(so_name, so_data, outlet_doc, po_doc)
	return {
		"hq_so_status": so_data.get("status") or "",
		"hq_delivery_status": _format_delivery_status(so_data.get("per_delivered")),
		"hq_invoice_status": _format_invoice_status(so_data.get("per_billed")),
		"hq_last_synced_at": now_datetime(),
	}


def revise_purchase_order_in_hq(outlet_doc, po_doc) -> dict:
	mode = _validate_bridge_mode(outlet_doc)
	customer, items = _validate_po_for_sync(outlet_doc, po_doc)
	so_name = _validate_hq_sales_order_name((po_doc.hq_sales_order or "").strip())
	selling_price_list = resolve_hq_price_list(outlet_doc, mode=mode)
	adapter = get_hq_adapter(outlet_doc, mode)
	live_so = adapter.pull_status(so_name)
	_validate_pulled_so_identity(so_name, live_so, outlet_doc, po_doc)
	_assert_so_mutable(so_name, live_so, "direvisi")
	updated = adapter.revise(
		so_name,
		live_so,
		po_doc,
		customer,
		items,
		selling_price_list=selling_price_list,
	)
	return {
		"hq_sales_order": updated["name"],
		"hq_so_status": updated.get("status") or "",
		"hq_delivery_status": _format_delivery_status(updated.get("per_delivered")),
		"hq_invoice_status": _format_invoice_status(updated.get("per_billed")),
		"hq_last_synced_at": now_datetime(),
	}


def cancel_purchase_order_in_hq(outlet_doc, po_doc) -> dict:
	mode = _validate_bridge_mode(outlet_doc)
	so_name = _validate_hq_sales_order_name((po_doc.hq_sales_order or "").strip())
	adapter = get_hq_adapter(outlet_doc, mode)
	live_so = adapter.pull_status(so_name)
	_validate_pulled_so_identity(so_name, live_so, outlet_doc, po_doc)
	_assert_so_mutable(so_name, live_so, "dibatalkan")
	so_status = adapter.cancel(so_name, live_so)
	return {
		"hq_so_status": so_status,
		"hq_delivery_status": _format_delivery_status(0),
		"hq_invoice_status": _format_invoice_status(0),
		"hq_last_synced_at": now_datetime(),
	}


def list_hq_warehouses(outlet_doc) -> list[dict]:
	"""Read-only ERPNext Warehouse query for HQ PO fulfillment selection."""
	mode = _validate_bridge_mode(outlet_doc)
	adapter = get_hq_adapter(outlet_doc, mode)
	return adapter.list_warehouses()


def list_hq_catalog_items(outlet_doc, search: str | None = None, limit: int = 50) -> list[dict]:
	"""Read-only ERPNext Item catalog query for an outlet's configured HQ bridge."""
	mode = _validate_bridge_mode(outlet_doc)
	adapter = get_hq_adapter(outlet_doc, mode)
	item_groups = _parse_hq_item_groups(getattr(outlet_doc, "hq_item_groups", None))
	price_list = resolve_hq_price_list(outlet_doc, mode=mode)
	customer = (getattr(outlet_doc, "hq_customer_name", None) or "").strip()
	clean_search = (search or "").strip()
	clean_limit = _clamp_catalog_limit(limit)
	return adapter.list_catalog_items(
		item_groups=item_groups,
		price_list=price_list,
		customer=customer,
		search=clean_search,
		limit=clean_limit,
	)


def fetch_hq_items_by_codes(outlet_doc, item_codes: list[str]) -> dict[str, dict]:
	"""Read-only batch lookup of ERPNext HQ Items keyed by lowercase item_code."""
	clean_codes = list(dict.fromkeys((code or "").strip() for code in item_codes if (code or "").strip()))
	if not clean_codes:
		return {}
	mode = _validate_bridge_mode(outlet_doc)
	adapter = get_hq_adapter(outlet_doc, mode)
	price_list = resolve_hq_price_list(outlet_doc, mode=mode)
	customer = (getattr(outlet_doc, "hq_customer_name", None) or "").strip()
	rows = adapter.fetch_items_by_codes(item_codes=clean_codes, price_list=price_list, customer=customer)
	return {row["hq_item_code"].lower(): row for row in rows if row.get("hq_item_code")}


def list_samesite_price_lists() -> list[str]:
	"""Return enabled selling Price List names on a Same-Site ERPNext instance."""
	override = _ADAPTER_OVERRIDE.get()
	if override is not None and not callable(override) and getattr(override, "price_lists", None) is not None:
		return override.list_price_lists()
	if not frappe.db.exists("DocType", "Price List"):
		return []
	rows = frappe.get_all(
		"Price List",
		filters={"enabled": 1, "selling": 1},
		fields=["name"],
		order_by="name asc",
		limit=200,
	)
	return [row.name for row in rows if (row.get("name") or "").strip()]


def detect_default_hq_price_list(customer_name: str | None = None) -> str:
	"""Pick the best selling Price List for an FRC outlet on Same-Site ERPNext."""
	override = _ADAPTER_OVERRIDE.get()
	if override is not None and not callable(override) and getattr(override, "price_lists", None) is not None:
		enabled_lists = override.list_price_lists()
		if not enabled_lists:
			return ""
		by_lower = {name.lower(): name for name in enabled_lists}
		clean_customer = (customer_name or "").strip()
		if clean_customer and hasattr(override, "get_customer_price_list"):
			cust_pl = (override.get_customer_price_list(clean_customer) or "").strip()
			if cust_pl and cust_pl.lower() in by_lower:
				return by_lower[cust_pl.lower()]
		for preferred in _PREFERRED_HQ_PRICE_LISTS:
			if preferred in by_lower:
				return by_lower[preferred]
		return enabled_lists[0]

	if not frappe.db.exists("DocType", "Price List"):
		return ""
	enabled_lists = list_samesite_price_lists()
	if not enabled_lists:
		return ""
	by_lower = {name.lower(): name for name in enabled_lists}

	clean_customer = (customer_name or "").strip()
	if clean_customer and frappe.db.exists("DocType", "Customer"):
		cust_pl = (frappe.db.get_value("Customer", clean_customer, "default_price_list") or "").strip()
		if cust_pl and cust_pl.lower() in by_lower:
			return by_lower[cust_pl.lower()]

	for preferred in _PREFERRED_HQ_PRICE_LISTS:
		if preferred in by_lower:
			return by_lower[preferred]

	if frappe.db.exists("DocType", "Selling Settings"):
		default_pl = (frappe.db.get_single_value("Selling Settings", "selling_price_list") or "").strip()
		if default_pl and default_pl.lower() in by_lower:
			return by_lower[default_pl.lower()]

	return enabled_lists[0]


def resolve_hq_price_list(outlet_doc, *, mode: str | None = None) -> str:
	configured = (getattr(outlet_doc, "hq_price_list", None) or "").strip()
	if configured:
		return configured
	effective_mode = mode or (getattr(outlet_doc, "hq_bridge_mode", None) or "Off").strip()
	if effective_mode == "Same-Site":
		return detect_default_hq_price_list(getattr(outlet_doc, "hq_customer_name", None))
	return ""


def scrub_hq_error(message: str, secrets: tuple[str, ...] = ()) -> str:
	text = str(message or "")
	for secret in secrets:
		if not secret:
			continue
		cleaned = str(secret).strip()
		if not cleaned:
			continue
		text = text.replace(cleaned, "[REDACTED]")
		encoded = quote(cleaned, safe="")
		if encoded != cleaned:
			text = text.replace(encoded, "[REDACTED]")
	text = _AUTH_HEADER_RE.sub("Authorization: [REDACTED]", text)
	text = _TOKEN_RE.sub("token [REDACTED]", text)
	return text.strip()[:_MAX_ERROR_LEN]


class RemoteHttpAdapter:
	"""HTTP REST adapter talking to a remote ERPNext HQ site over Frappe's REST API."""

	def __init__(
		self,
		base_url: str,
		api_key: str,
		api_secret: str,
		auto_submit: bool,
		*,
		http_client: Callable[..., Any] | None = None,
	):
		self.base_url = base_url.rstrip("/")
		self.api_key = api_key
		self.api_secret = api_secret
		self.auto_submit = auto_submit
		self._http_client = http_client
		self.secrets = (f"{api_key}:{api_secret}", api_key, api_secret)

	def sync(
		self,
		po_doc,
		customer: str,
		items: list[dict],
		*,
		selling_price_list: str | None = None,
	) -> tuple[dict, bool]:
		existing = self._find_existing_so(po_doc.po_no, customer)
		if existing:
			so_name = _require_safe_remote_so_name(existing.get("name"))
			if self.auto_submit and cint(existing.get("docstatus", 0)) == 0:
				try:
					existing = self._submit_so(so_name)
				except HQBridgeError as exc:
					raise HQBridgeError(
						scrub_hq_error(
							f"Sales Order HQ '{so_name}' masih berstatus Draft namun gagal di-submit: {exc}",
							self.secrets,
						),
						hq_sales_order=so_name,
						hq_so_status=existing.get("status") or "Draft",
					) from exc
			return existing, True

		created = self._create_so(po_doc, customer, items, selling_price_list=selling_price_list)
		so_name = _require_safe_remote_so_name(created.get("name"))

		if self.auto_submit and cint(created.get("docstatus", 0)) == 0:
			try:
				created = self._submit_so(so_name)
			except HQBridgeError as exc:
				raise HQBridgeError(
					scrub_hq_error(
						f"Sales Order HQ '{so_name}' dibuat sebagai Draft namun gagal di-submit: {exc}",
						self.secrets,
					),
					hq_sales_order=so_name,
					hq_so_status=created.get("status") or "Draft",
				) from exc
		return created, False

	def pull_status(self, so_name: str) -> dict:
		safe_name = _require_safe_remote_so_name(so_name)
		payload = self._request("GET", f"/api/resource/Sales Order/{quote(safe_name, safe='')}")
		data = payload.get("data")
		if not isinstance(data, dict):
			raise HQBridgeError(f"Data Sales Order HQ '{safe_name}' tidak valid.")
		return data

	def revise(
		self,
		so_name: str,
		live_so: dict,
		po_doc,
		customer: str,
		items: list[dict],
		*,
		selling_price_list: str | None = None,
	) -> dict:
		safe_name = _require_safe_remote_so_name(so_name)
		docstatus = cint(live_so.get("docstatus", 0))
		if docstatus == 0:
			updated = self._update_draft_so(
				safe_name, po_doc, customer, items, selling_price_list=selling_price_list
			)
			if self.auto_submit and cint(updated.get("docstatus", 0)) == 0:
				try:
					updated = self._submit_so(safe_name)
				except HQBridgeError as exc:
					raise HQBridgeError(
						scrub_hq_error(
							f"Sales Order HQ '{safe_name}' diperbarui sebagai Draft namun gagal di-submit: {exc}",
							self.secrets,
						),
						hq_sales_order=safe_name,
						hq_so_status=updated.get("status") or "Draft",
					) from exc
			return updated

		if docstatus == 1:
			self._cancel_so(safe_name)

		amended = self._create_so(
			po_doc, customer, items, selling_price_list=selling_price_list, amended_from=safe_name
		)
		new_name = _require_safe_remote_so_name(amended.get("name"))
		if self.auto_submit and cint(amended.get("docstatus", 0)) == 0:
			try:
				amended = self._submit_so(new_name)
			except HQBridgeError as exc:
				raise HQBridgeError(
					scrub_hq_error(
						f"Sales Order HQ revisi '{new_name}' dibuat sebagai Draft namun gagal di-submit: {exc}",
						self.secrets,
					),
					hq_sales_order=new_name,
					hq_so_status=amended.get("status") or "Draft",
				) from exc
		return amended

	def cancel(self, so_name: str, live_so: dict) -> str:
		safe_name = _require_safe_remote_so_name(so_name)
		docstatus = cint(live_so.get("docstatus", 0))
		if docstatus == 2:
			return "Cancelled"
		if docstatus == 0:
			self._request("DELETE", f"/api/resource/Sales Order/{quote(safe_name, safe='')}")
			return "Dihapus (Draft)"
		self._cancel_so(safe_name)
		return "Cancelled"

	def list_warehouses(self) -> list[dict]:
		payload = self._request(
			"GET",
			"/api/resource/Warehouse",
			params={
				"filters": json.dumps([["is_group", "=", 0], ["disabled", "=", 0]]),
				"fields": json.dumps(_WAREHOUSE_FIELDS),
				"order_by": "warehouse_name asc",
				"limit_page_length": 200,
			},
		)
		rows = payload.get("data")
		if not isinstance(rows, list):
			raise HQBridgeError("Respons daftar gudang HQ tidak valid.")
		return _select_hq_warehouses(rows)

	def list_catalog_items(
		self,
		*,
		item_groups: list[str],
		price_list: str,
		customer: str = "",
		search: str,
		limit: int,
	) -> list[dict]:
		filters: list = [["disabled", "=", 0], ["is_sales_item", "=", 1]]
		if item_groups:
			filters.append(["item_group", "in", item_groups])
		params = {
			"filters": json.dumps(filters),
			"fields": json.dumps(_ITEM_FIELDS),
			"order_by": "item_name asc",
			"limit_page_length": limit,
		}
		if search:
			pattern = f"%{search}%"
			params["or_filters"] = json.dumps(
				[["item_code", "like", pattern], ["item_name", "like", pattern]]
			)
		payload = self._request("GET", "/api/resource/Item", params=params)
		rows = payload.get("data")
		if not isinstance(rows, list):
			raise HQBridgeError("Respons katalog item HQ tidak valid.")
		hydrated = self._hydrate_item_prices(rows, price_list, customer=customer)
		if price_list and any(item["hq_rate"] > 0 for item in hydrated):
			return [item for item in hydrated if item["hq_rate"] > 0]
		return hydrated

	def fetch_items_by_codes(
		self, *, item_codes: list[str], price_list: str, customer: str = ""
	) -> list[dict]:
		filters: list = [["disabled", "=", 0], ["item_code", "in", item_codes]]
		payload = self._request(
			"GET",
			"/api/resource/Item",
			params={
				"filters": json.dumps(filters),
				"fields": json.dumps(_ITEM_FIELDS),
				"limit_page_length": len(item_codes),
			},
		)
		rows = payload.get("data")
		if not isinstance(rows, list):
			raise HQBridgeError("Respons detail item HQ tidak valid.")
		return self._hydrate_item_prices(rows, price_list, customer=customer)

	def _hydrate_item_prices(
		self, raw_items: list, price_list: str, *, customer: str = ""
	) -> list[dict]:
		items = [row for row in raw_items if isinstance(row, dict) and (row.get("item_code") or "").strip()]
		if not items:
			return []
		price_entries: dict[str, list[dict]] = {}
		if price_list:
			codes = list(dict.fromkeys((row.get("item_code") or "").strip() for row in items))
			price_payload = self._request(
				"GET",
				"/api/resource/Item Price",
				params={
					"filters": json.dumps(
						[
							["price_list", "=", price_list],
							["selling", "=", 1],
							["item_code", "in", codes],
						]
					),
					"fields": json.dumps(_ITEM_PRICE_FIELDS),
					"limit_page_length": max(len(codes) * 3, 50),
				},
			)
			price_rows = price_payload.get("data")
			if isinstance(price_rows, list):
				price_entries = _resolve_item_price_entries(price_rows, today(), customer=customer)

		uom_cf_map: dict[str, dict[str, float]] = {}
		need_cf_codes = _items_needing_uom_conversion(items, price_entries)
		if need_cf_codes:
			try:
				cf_payload = self._request(
					"GET",
					"/api/resource/UOM Conversion Detail",
					params={
						"filters": json.dumps([["parent", "in", need_cf_codes]]),
						"fields": json.dumps(["parent", "uom", "conversion_factor"]),
						"limit_page_length": max(len(need_cf_codes) * 5, 50),
					},
				)
				cf_rows = cf_payload.get("data")
				if isinstance(cf_rows, list):
					uom_cf_map = _build_uom_conversion_map(cf_rows)
			except HQBridgeError:
				uom_cf_map = {}

		return [_normalize_catalog_item(row, price_entries, uom_cf_map) for row in items]

	def _find_existing_so(self, po_no: str, customer: str) -> dict | None:
		filters = [["po_no", "=", po_no], ["customer", "=", customer], ["docstatus", "<", 2]]
		payload = self._request(
			"GET",
			"/api/resource/Sales Order",
			params={
				"filters": json.dumps(filters),
				"fields": json.dumps(_SO_FIELDS),
				"limit_page_length": 1,
			},
		)
		rows = payload.get("data")
		if isinstance(rows, list) and rows and isinstance(rows[0], dict):
			return rows[0]
		return None

	def _create_so(
		self,
		po_doc,
		customer: str,
		items: list[dict],
		*,
		selling_price_list: str | None = None,
		amended_from: str | None = None,
	) -> dict:
		payload = self._request(
			"POST",
			"/api/resource/Sales Order",
			json_body=_build_so_payload(
				po_doc,
				customer,
				items,
				selling_price_list=selling_price_list,
				amended_from=amended_from,
			),
		)
		data = payload.get("data")
		if not isinstance(data, dict):
			raise HQBridgeError("Respons pembuatan Sales Order HQ tidak valid.")
		return data

	def _update_draft_so(
		self,
		so_name: str,
		po_doc,
		customer: str,
		items: list[dict],
		*,
		selling_price_list: str | None = None,
	) -> dict:
		payload = self._request(
			"PUT",
			f"/api/resource/Sales Order/{quote(so_name, safe='')}",
			json_body=_build_so_payload(
				po_doc, customer, items, selling_price_list=selling_price_list
			),
		)
		data = payload.get("data")
		if not isinstance(data, dict):
			raise HQBridgeError(f"Respons pembaruan Sales Order HQ '{so_name}' tidak valid.")
		return data

	def _submit_so(self, so_name: str) -> dict:
		payload = self._request(
			"PUT",
			f"/api/resource/Sales Order/{quote(so_name, safe='')}",
			json_body={"docstatus": 1},
		)
		data = payload.get("data")
		if not isinstance(data, dict):
			raise HQBridgeError(f"Respons submit Sales Order HQ '{so_name}' tidak valid.")
		return data

	def _cancel_so(self, so_name: str) -> dict:
		payload = self._request(
			"PUT",
			f"/api/resource/Sales Order/{quote(so_name, safe='')}",
			json_body={"docstatus": 2},
		)
		data = payload.get("data")
		if not isinstance(data, dict):
			raise HQBridgeError(f"Respons pembatalan Sales Order HQ '{so_name}' tidak valid.")
		return data

	def _request(
		self,
		method: str,
		path: str,
		*,
		params: dict | None = None,
		json_body: dict | None = None,
	) -> dict:
		url = f"{self.base_url}{path}"
		headers = {
			"Authorization": f"token {self.api_key}:{self.api_secret}",
			"Accept": "application/json",
			"Content-Type": "application/json",
		}
		request_fn = self._http_client or requests.request
		try:
			resp = request_fn(
				method,
				url,
				timeout=_REQUEST_TIMEOUT_SECONDS,
				# Never follow redirects so credentials are not forwarded to another origin.
				allow_redirects=False,
				headers=headers,
				params=params,
				json=json_body,
			)
		except requests.RequestException as exc:
			raise HQBridgeError(
				scrub_hq_error(f"Gagal menghubungi server HQ: {exc}", self.secrets)
			) from exc

		if 300 <= resp.status_code < 400:
			raise HQBridgeError(
				f"Server HQ mengembalikan redirect (HTTP {resp.status_code}). Periksa URL HQ."
			)
		if not (200 <= resp.status_code < 300):
			detail = _extract_http_error_detail(resp)
			raise HQBridgeError(
				scrub_hq_error(f"Server HQ menolak permintaan (HTTP {resp.status_code}): {detail}", self.secrets)
			)
		try:
			data = resp.json()
		except ValueError as exc:
			raise HQBridgeError("Respons server HQ bukan JSON yang valid.") from exc
		if not isinstance(data, dict):
			raise HQBridgeError("Respons server HQ bukan objek JSON yang valid.")
		return data


class SameSiteAdapter:
	"""Direct Frappe ORM adapter when ERPNext HQ lives on the same Frappe site."""

	def __init__(self, auto_submit: bool):
		self.auto_submit = auto_submit

	def sync(
		self,
		po_doc,
		customer: str,
		items: list[dict],
		*,
		selling_price_list: str | None = None,
	) -> tuple[dict, bool]:
		_require_samesite_sales_order()
		existing = frappe.get_all(
			"Sales Order",
			filters={"po_no": po_doc.po_no, "customer": customer, "docstatus": ["<", 2]},
			fields=_SO_FIELDS,
			limit=1,
		)
		if existing:
			so_dict = _row_to_so_dict(existing[0])
			if self.auto_submit and cint(so_dict.get("docstatus", 0)) == 0:
				actor = _resolve_samesite_actor(po_doc)
				savepoint = "pos2_samesite_so"
				frappe.db.savepoint(savepoint)
				try:
					with _samesite_bridge_user():
						so_doc = frappe.get_doc("Sales Order", so_dict["name"])
						so_doc.flags.ignore_permissions = True
						so_doc.submit()
						_stamp_samesite_so_actor(so_doc.name, actor, set_owner=False)
						so_dict = _row_to_so_dict(so_doc)
				except Exception as exc:
					frappe.db.rollback(save_point=savepoint)
					raise HQBridgeError(
						scrub_hq_error(_format_samesite_exception(exc)),
						hq_sales_order=so_dict["name"],
						hq_so_status=so_dict.get("status") or "Draft",
					) from exc
			return so_dict, True

		actor = _resolve_samesite_actor(po_doc)
		payload = {
			"doctype": "Sales Order",
			**_build_so_payload(po_doc, customer, items, selling_price_list=selling_price_list),
		}
		savepoint = "pos2_samesite_so"
		frappe.db.savepoint(savepoint)
		try:
			with _samesite_bridge_user():
				so = frappe.get_doc(payload).insert(ignore_permissions=True)
				if self.auto_submit:
					so.flags.ignore_permissions = True
					so.submit()
				_stamp_samesite_so_actor(so.name, actor, set_owner=True)
		except Exception as exc:
			frappe.db.rollback(save_point=savepoint)
			raise HQBridgeError(scrub_hq_error(_format_samesite_exception(exc))) from exc
		return _row_to_so_dict(so), False

	def pull_status(self, so_name: str) -> dict:
		_require_samesite_sales_order()
		row = frappe.db.get_value(
			"Sales Order",
			so_name,
			_SO_FIELDS,
			as_dict=True,
		)
		if not row:
			raise HQBridgeError(f"Sales Order HQ '{so_name}' tidak ditemukan.")
		return _row_to_so_dict(row)

	def revise(
		self,
		so_name: str,
		live_so: dict,
		po_doc,
		customer: str,
		items: list[dict],
		*,
		selling_price_list: str | None = None,
	) -> dict:
		_require_samesite_sales_order()
		docstatus = cint(live_so.get("docstatus", 0))
		actor = _resolve_samesite_actor(po_doc)
		savepoint = "pos2_samesite_so_revise"
		frappe.db.savepoint(savepoint)
		try:
			with _samesite_bridge_user():
				if docstatus == 0:
					so_doc = frappe.get_doc("Sales Order", so_name)
					so_payload = _build_so_payload(
						po_doc, customer, items, selling_price_list=selling_price_list
					)
					so_doc.po_date = so_payload["po_date"]
					so_doc.transaction_date = so_payload["transaction_date"]
					so_doc.delivery_date = so_payload["delivery_date"]
					if so_payload.get("selling_price_list"):
						so_doc.selling_price_list = so_payload["selling_price_list"]
					if so_payload.get("set_warehouse"):
						so_doc.set_warehouse = so_payload["set_warehouse"]
					so_doc.set("items", so_payload["items"])
					so_doc.flags.ignore_permissions = True
					so_doc.save(ignore_permissions=True)
					if self.auto_submit:
						so_doc.submit()
					_stamp_samesite_so_actor(so_doc.name, actor, set_owner=False)
					return _row_to_so_dict(so_doc)

				if docstatus == 1:
					old_so = frappe.get_doc("Sales Order", so_name)
					if _to_safe_pct(old_so.per_delivered) > 0 or _to_safe_pct(old_so.per_billed) > 0:
						raise HQBridgeError(
							f"Purchase Order tidak dapat direvisi karena Sales Order HQ '{so_name}' sudah memiliki pengiriman atau tagihan."
						)
					old_so.flags.ignore_permissions = True
					old_so.cancel()
					_stamp_samesite_so_actor(old_so.name, actor, set_owner=False)

				amended_payload = {
					"doctype": "Sales Order",
					**_build_so_payload(
						po_doc,
						customer,
						items,
						selling_price_list=selling_price_list,
						amended_from=so_name,
					),
				}
				new_so = frappe.get_doc(amended_payload).insert(ignore_permissions=True)
				if self.auto_submit:
					new_so.flags.ignore_permissions = True
					new_so.submit()
				_stamp_samesite_so_actor(new_so.name, actor, set_owner=True)
				return _row_to_so_dict(new_so)
		except HQBridgeError:
			frappe.db.rollback(save_point=savepoint)
			raise
		except Exception as exc:
			frappe.db.rollback(save_point=savepoint)
			raise HQBridgeError(scrub_hq_error(_format_samesite_exception(exc))) from exc

	def cancel(self, so_name: str, live_so: dict) -> str:
		_require_samesite_sales_order()
		docstatus = cint(live_so.get("docstatus", 0))
		if docstatus == 2:
			return "Cancelled"
		actor = _resolve_samesite_actor()
		savepoint = "pos2_samesite_so_cancel"
		frappe.db.savepoint(savepoint)
		try:
			with _samesite_bridge_user():
				if docstatus == 0:
					frappe.delete_doc("Sales Order", so_name, ignore_permissions=True)
					return "Dihapus (Draft)"
				so_doc = frappe.get_doc("Sales Order", so_name)
				if _to_safe_pct(so_doc.per_delivered) > 0 or _to_safe_pct(so_doc.per_billed) > 0:
					raise HQBridgeError(
						f"Purchase Order tidak dapat dibatalkan karena Sales Order HQ '{so_name}' sudah memiliki pengiriman atau tagihan."
					)
				so_doc.flags.ignore_permissions = True
				so_doc.cancel()
				_stamp_samesite_so_actor(so_doc.name, actor, set_owner=False)
				return "Cancelled"
		except HQBridgeError:
			frappe.db.rollback(save_point=savepoint)
			raise
		except Exception as exc:
			frappe.db.rollback(save_point=savepoint)
			raise HQBridgeError(scrub_hq_error(_format_samesite_exception(exc))) from exc

	def list_warehouses(self) -> list[dict]:
		_require_samesite_warehouse()
		filters: dict = {"is_group": 0, "disabled": 0}
		default_company = (frappe.db.get_single_value("Global Defaults", "default_company") or "").strip()
		if default_company:
			filters["company"] = default_company
		rows = frappe.get_all(
			"Warehouse",
			filters=filters,
			fields=_WAREHOUSE_FIELDS,
			order_by="warehouse_name asc, name asc",
			limit=200,
		)
		return _select_hq_warehouses(rows)

	def list_catalog_items(
		self,
		*,
		item_groups: list[str],
		price_list: str,
		customer: str = "",
		search: str,
		limit: int,
	) -> list[dict]:
		_require_samesite_item()
		preloaded_prices: dict[str, list[dict]] | None = None
		filters: dict = {"disabled": 0, "is_sales_item": 1}
		if price_list and frappe.db.exists("DocType", "Item Price"):
			price_rows = frappe.get_all(
				"Item Price",
				filters={"price_list": price_list, "selling": 1},
				fields=_ITEM_PRICE_FIELDS,
				limit=0,
			)
			preloaded_prices = _resolve_item_price_entries(price_rows, today(), customer=customer)
			if preloaded_prices:
				priced_codes = list(
					dict.fromkeys(
						(row.get("item_code") or "").strip()
						for row in price_rows
						if (row.get("item_code") or "").strip().lower() in preloaded_prices
					)
				)
				filters["item_code"] = ["in", priced_codes]
		if item_groups:
			filters["item_group"] = ["in", item_groups]
		or_filters = None
		if search:
			pattern = f"%{search}%"
			or_filters = [["Item", "item_code", "like", pattern], ["Item", "item_name", "like", pattern]]
		rows = frappe.get_all(
			"Item",
			filters=filters,
			or_filters=or_filters,
			fields=_ITEM_FIELDS,
			order_by="item_name asc",
			limit=limit,
		)
		return self._hydrate_item_prices(
			rows,
			price_list,
			customer=customer,
			preloaded_prices=preloaded_prices,
		)

	def fetch_items_by_codes(
		self, *, item_codes: list[str], price_list: str, customer: str = ""
	) -> list[dict]:
		_require_samesite_item()
		rows = frappe.get_all(
			"Item",
			filters={"disabled": 0, "item_code": ["in", item_codes]},
			fields=_ITEM_FIELDS,
			limit=len(item_codes),
		)
		return self._hydrate_item_prices(rows, price_list, customer=customer)

	def _hydrate_item_prices(
		self,
		rows: list,
		price_list: str,
		*,
		customer: str = "",
		preloaded_prices: dict[str, list[dict]] | None = None,
	) -> list[dict]:
		valid_rows = [row for row in rows if (row.get("item_code") or "").strip()]
		if not valid_rows:
			return []
		if preloaded_prices is not None:
			price_entries = preloaded_prices
		else:
			price_entries = {}
			if price_list and frappe.db.exists("DocType", "Item Price"):
				codes = list(dict.fromkeys((row.get("item_code") or "").strip() for row in valid_rows))
				price_rows = frappe.get_all(
					"Item Price",
					filters={"price_list": price_list, "selling": 1, "item_code": ["in", codes]},
					fields=_ITEM_PRICE_FIELDS,
					limit=max(len(codes) * 3, 50),
				)
				price_entries = _resolve_item_price_entries(price_rows, today(), customer=customer)

		uom_cf_map: dict[str, dict[str, float]] = {}
		need_cf_codes = _items_needing_uom_conversion(valid_rows, price_entries)
		if need_cf_codes and frappe.db.exists("DocType", "UOM Conversion Detail"):
			cf_rows = frappe.get_all(
				"UOM Conversion Detail",
				filters={"parent": ["in", need_cf_codes]},
				fields=["parent", "uom", "conversion_factor"],
				limit=0,
			)
			uom_cf_map = _build_uom_conversion_map(cf_rows)

		return [_normalize_catalog_item(row, price_entries, uom_cf_map) for row in valid_rows]


class InMemoryHQAdapter:
	"""Deterministic in-memory HQAdapter for contract tests without HTTP or live ERPNext."""

	def __init__(
		self,
		*,
		warehouses: list[dict] | None = None,
		items: list[dict] | None = None,
		item_prices: list[dict] | None = None,
		uom_conversions: list[dict] | None = None,
		frc_customers: list[dict] | None = None,
		price_lists: list[str] | None = None,
		auto_submit: bool = True,
		fail_on_submit: bool = False,
		fail_on_request: str | None = None,
	):
		self.warehouses = [dict(row) for row in (warehouses or [])]
		self.items = [dict(row) for row in (items or [])]
		self.item_prices = [dict(row) for row in (item_prices or [])]
		self.uom_conversions = [dict(row) for row in (uom_conversions or [])]
		self.frc_customers = [dict(row) for row in frc_customers] if frc_customers is not None else None
		self.price_lists = list(price_lists) if price_lists is not None else None
		self.auto_submit = bool(auto_submit)
		self.fail_on_submit = bool(fail_on_submit)
		self.fail_on_request = fail_on_request
		self.sales_orders: dict[str, dict] = {}
		self.calls: list[tuple[str, dict]] = []
		self._seq = 0

	def sync(
		self,
		po_doc,
		customer: str,
		items: list[dict],
		*,
		selling_price_list: str | None = None,
	) -> tuple[dict, bool]:
		self.calls.append(
			("sync", {"po_no": po_doc.po_no, "customer": customer, "selling_price_list": selling_price_list})
		)
		self._check_request_failure()
		existing = self._find_open_so(po_doc.po_no, customer)
		if existing is not None:
			if self.auto_submit and cint(existing.get("docstatus", 0)) == 0:
				self._submit_so_record(
					existing,
					error_prefix="masih berstatus Draft namun gagal di-submit",
				)
			return _row_to_so_dict(existing), True

		created = self._create_so_record(
			po_doc,
			customer,
			items,
			selling_price_list=selling_price_list,
		)
		if self.auto_submit:
			self._submit_so_record(
				created,
				error_prefix="dibuat sebagai Draft namun gagal di-submit",
			)
		return _row_to_so_dict(created), False

	def pull_status(self, so_name: str) -> dict:
		self.calls.append(("pull_status", {"so_name": so_name}))
		self._check_request_failure()
		so = self.sales_orders.get(so_name)
		if so is None:
			raise HQBridgeError(f"Sales Order HQ '{so_name}' tidak ditemukan.")
		return _row_to_so_dict(so)

	def revise(
		self,
		so_name: str,
		live_so: dict,
		po_doc,
		customer: str,
		items: list[dict],
		*,
		selling_price_list: str | None = None,
	) -> dict:
		self.calls.append(("revise", {"so_name": so_name, "po_no": po_doc.po_no}))
		self._check_request_failure()
		so = self.sales_orders.get(so_name)
		if so is None:
			raise HQBridgeError(f"Sales Order HQ '{so_name}' tidak ditemukan.")
		docstatus = cint(live_so.get("docstatus", so.get("docstatus", 0)))
		if docstatus == 0:
			payload = _build_so_payload(po_doc, customer, items, selling_price_list=selling_price_list)
			so.update(payload)
			if self.auto_submit:
				self._submit_so_record(
					so,
					error_prefix="diperbarui sebagai Draft namun gagal di-submit",
				)
			return _row_to_so_dict(so)

		if docstatus == 1:
			so["docstatus"] = 2
			so["status"] = "Cancelled"

		amended = self._create_so_record(
			po_doc,
			customer,
			items,
			selling_price_list=selling_price_list,
			amended_from=so_name,
		)
		if self.auto_submit:
			self._submit_so_record(
				amended,
				error_prefix="revisi dibuat sebagai Draft namun gagal di-submit",
			)
		return _row_to_so_dict(amended)

	def cancel(self, so_name: str, live_so: dict) -> str:
		self.calls.append(("cancel", {"so_name": so_name}))
		self._check_request_failure()
		so = self.sales_orders.get(so_name)
		if so is None:
			raise HQBridgeError(f"Sales Order HQ '{so_name}' tidak ditemukan.")
		docstatus = cint(live_so.get("docstatus", so.get("docstatus", 0)))
		if docstatus == 2:
			return "Cancelled"
		if docstatus == 0:
			self.sales_orders.pop(so_name, None)
			return "Dihapus (Draft)"
		so["docstatus"] = 2
		so["status"] = "Cancelled"
		return "Cancelled"

	def list_warehouses(self) -> list[dict]:
		self.calls.append(("list_warehouses", {}))
		self._check_request_failure()
		active = [
			row
			for row in self.warehouses
			if not cint(row.get("is_group", 0)) and not cint(row.get("disabled", 0))
		]
		return _select_hq_warehouses(active)

	def list_catalog_items(
		self,
		*,
		item_groups: list[str],
		price_list: str,
		customer: str = "",
		search: str,
		limit: int,
	) -> list[dict]:
		self.calls.append(
			(
				"list_catalog_items",
				{"item_groups": list(item_groups), "price_list": price_list, "search": search, "limit": limit},
			)
		)
		self._check_request_failure()
		group_set = set(item_groups)
		needle = (search or "").strip().lower()
		matched: list[dict] = []
		for row in self.items:
			if cint(row.get("disabled", 0)) == 1:
				continue
			if cint(row.get("is_sales_item", 1)) != 1:
				continue
			if group_set and (row.get("item_group") or "").strip() not in group_set:
				continue
			if needle:
				code = (row.get("item_code") or "").lower()
				name = (row.get("item_name") or "").lower()
				if needle not in code and needle not in name:
					continue
			matched.append(row)
		matched.sort(key=lambda r: ((r.get("item_name") or "").lower(), (r.get("item_code") or "").lower()))
		hydrated = self._hydrate_items(matched[:limit], price_list, customer=customer)
		if price_list and any(item["hq_rate"] > 0 for item in hydrated):
			return [item for item in hydrated if item["hq_rate"] > 0]
		return hydrated

	def fetch_items_by_codes(
		self,
		*,
		item_codes: list[str],
		price_list: str,
		customer: str = "",
	) -> list[dict]:
		self.calls.append(("fetch_items_by_codes", {"item_codes": list(item_codes), "price_list": price_list}))
		self._check_request_failure()
		wanted = {code.strip().lower() for code in item_codes if (code or "").strip()}
		matched = [
			row
			for row in self.items
			if cint(row.get("disabled", 0)) != 1 and (row.get("item_code") or "").strip().lower() in wanted
		]
		return self._hydrate_items(matched, price_list, customer=customer)

	def update_so_progress(
		self,
		so_name: str,
		*,
		per_delivered: float | None = None,
		per_billed: float | None = None,
		status: str | None = None,
	) -> dict:
		so = self.sales_orders.get(so_name)
		if so is None:
			raise KeyError(f"Unknown in-memory Sales Order: {so_name}")
		if per_delivered is not None:
			so["per_delivered"] = float(per_delivered)
		if per_billed is not None:
			so["per_billed"] = float(per_billed)
		if status is not None:
			so["status"] = status
		elif cint(so.get("docstatus", 0)) == 1:
			delivered = _to_safe_pct(so.get("per_delivered"))
			billed = _to_safe_pct(so.get("per_billed"))
			if delivered >= 100 and billed >= 100:
				so["status"] = "Completed"
			elif delivered >= 100:
				so["status"] = "To Bill"
			elif billed >= 100:
				so["status"] = "To Deliver"
			else:
				so["status"] = "To Deliver and Bill"
		return _row_to_so_dict(so)

	def get_sales_order(self, so_name: str) -> dict | None:
		so = self.sales_orders.get(so_name)
		return dict(so) if so is not None else None

	def list_price_lists(self) -> list[str]:
		if self.price_lists is None:
			return []
		return sorted({name.strip() for name in self.price_lists if (name or "").strip()})

	def get_customer_price_list(self, customer_name: str) -> str:
		if self.frc_customers is None:
			return ""
		for row in self.frc_customers:
			if (row.get("name") or "").strip() == customer_name:
				return (row.get("default_price_list") or "").strip()
		return ""

	def list_frc_customers(self, search: str = "") -> list[dict]:
		if self.frc_customers is None:
			return []
		needle = (search or "").strip().lower()
		rows: list[dict] = []
		for row in self.frc_customers:
			cust_name = (row.get("customer_name") or "").strip()
			if "FRC" not in cust_name.upper():
				continue
			haystack = " ".join(
				[str(row.get("name") or ""), cust_name, str(row.get("territory") or "")]
			).lower()
			if needle and needle not in haystack:
				continue
			rows.append(
				{
					"name": (row.get("name") or "").strip(),
					"customer_name": cust_name,
					"customer_group": (row.get("customer_group") or "").strip(),
					"territory": (row.get("territory") or "").strip(),
					"mobile_no": (row.get("mobile_no") or "").strip(),
					"disabled": cint(row.get("disabled", 0)),
				}
			)
		rows.sort(key=lambda r: (r["customer_name"].lower(), r["name"].lower()))
		return rows

	def get_frc_customer(self, customer_id: str) -> dict | None:
		if self.frc_customers is None:
			return None
		for row in self.frc_customers:
			if (row.get("name") or "").strip() == customer_id:
				return frappe._dict(
					name=(row.get("name") or "").strip(),
					customer_name=(row.get("customer_name") or "").strip(),
					mobile_no=(row.get("mobile_no") or "").strip(),
					disabled=cint(row.get("disabled", 0)),
				)
		return None

	def _check_request_failure(self) -> None:
		if self.fail_on_request:
			raise HQBridgeError(self.fail_on_request)

	def _find_open_so(self, po_no: str, customer: str) -> dict | None:
		for so in self.sales_orders.values():
			if so.get("po_no") == po_no and so.get("customer") == customer and cint(so.get("docstatus", 0)) < 2:
				return so
		return None

	def _create_so_record(
		self,
		po_doc,
		customer: str,
		items: list[dict],
		*,
		selling_price_list: str | None = None,
		amended_from: str | None = None,
	) -> dict:
		self._seq += 1
		name = f"SO-MEM-{self._seq:04d}"
		record = {
			"name": name,
			"docstatus": 0,
			"status": "Draft",
			"per_delivered": 0.0,
			"per_billed": 0.0,
			**_build_so_payload(
				po_doc,
				customer,
				items,
				selling_price_list=selling_price_list,
				amended_from=amended_from,
			),
		}
		self.sales_orders[name] = record
		return record

	def _submit_so_record(self, so: dict, *, error_prefix: str) -> None:
		if self.fail_on_submit:
			raise HQBridgeError(
				f"Sales Order HQ '{so['name']}' {error_prefix}: simulated submit failure",
				hq_sales_order=so["name"],
				hq_so_status=so.get("status") or "Draft",
			)
		so["docstatus"] = 1
		so["status"] = "To Deliver and Bill"

	def _hydrate_items(self, rows: list[dict], price_list: str, *, customer: str = "") -> list[dict]:
		valid_rows = [row for row in rows if (row.get("item_code") or "").strip()]
		if not valid_rows:
			return []
		price_entries: dict[str, list[dict]] = {}
		if price_list:
			codes = {(row.get("item_code") or "").strip().lower() for row in valid_rows}
			filtered_prices = [
				row
				for row in self.item_prices
				if (row.get("price_list") or price_list) == price_list
				and cint(row.get("selling", 1)) == 1
				and (row.get("item_code") or "").strip().lower() in codes
			]
			price_entries = _resolve_item_price_entries(filtered_prices, today(), customer=customer)

		need_cf_codes = {code.lower() for code in _items_needing_uom_conversion(valid_rows, price_entries)}
		cf_rows = [
			row
			for row in self.uom_conversions
			if (row.get("parent") or "").strip().lower() in need_cf_codes
		]
		uom_cf_map = _build_uom_conversion_map(cf_rows) if cf_rows else {}
		return [_normalize_catalog_item(row, price_entries, uom_cf_map) for row in valid_rows]


# Legacy aliases preserved for backward compatibility with older callers/tests.
_RemoteRestAdapter = RemoteHttpAdapter
_SameSiteAdapter = SameSiteAdapter
_build_adapter = get_hq_adapter


def _validate_bridge_mode(outlet_doc) -> str:
	mode = (outlet_doc.hq_bridge_mode or "Off").strip()
	if mode not in ALLOWED_BRIDGE_MODES:
		frappe.throw(
			"HQ Bridge belum diaktifkan pada outlet ini. Gunakan mode Remote REST API atau Same-Site.",
			frappe.ValidationError,
		)
	return mode


def _validate_po_for_sync(outlet_doc, po_doc) -> tuple[str, list[dict]]:
	if cint(po_doc.is_hq_order) != 1:
		frappe.throw("Purchase Order ini bukan pesanan HQ.", frappe.ValidationError)
	if po_doc.status not in ("Ordered", "Completed"):
		frappe.throw(
			"Hanya Purchase Order berstatus Ordered atau Completed yang dapat disinkronkan ke HQ.",
			frappe.ValidationError,
		)
	if not (po_doc.po_no or "").strip():
		frappe.throw(
			"Purchase Order wajib memiliki nomor PO sebelum disinkronkan ke HQ.",
			frappe.ValidationError,
		)
	customer = (outlet_doc.hq_customer_name or "").strip()
	if not customer:
		frappe.throw("Nama customer HQ pada pengaturan outlet wajib diisi.", frappe.ValidationError)

	rows = po_doc.get("items") or []
	if not rows:
		frappe.throw("Purchase Order tidak memiliki item untuk disinkronkan.", frappe.ValidationError)

	product_ids = list(dict.fromkeys(row.product for row in rows if row.product))
	products_by_id = {}
	unit_names_by_id: dict[str, str] = {}
	if product_ids:
		product_rows = frappe.get_all(
			"POS 2 Product",
			filters={"outlet": po_doc.outlet, "name": ["in", product_ids]},
			fields=["name", "product_name", "hq_item_code", "unit", "purchase_uom"],
			limit=len(product_ids),
		)
		products_by_id = {row.name: row for row in product_rows}
		unit_ids = list(dict.fromkeys(row.unit for row in product_rows if row.unit))
		if unit_ids:
			unit_rows = frappe.get_all(
				"POS 2 Unit",
				filters={"outlet": po_doc.outlet, "name": ["in", unit_ids]},
				fields=["name", "unit_name"],
				limit=len(unit_ids),
			)
			unit_names_by_id = {row.name: (row.unit_name or "").strip() for row in unit_rows}

	resolved_codes: list[str] = []
	missing_labels: list[str] = []
	for row in rows:
		code = (row.hq_item_code or "").strip()
		if not code and row.product in products_by_id:
			code = (products_by_id[row.product].hq_item_code or "").strip()
		if not code:
			product_meta = products_by_id.get(row.product)
			label = (product_meta.product_name if product_meta else None) or row.item_name_snapshot or row.product
			missing_labels.append(label)
		resolved_codes.append(code)

	if missing_labels:
		unique_labels = ", ".join(dict.fromkeys(missing_labels))
		frappe.throw(
			f"Kode item HQ belum diisi untuk produk: {unique_labels}.",
			frappe.ValidationError,
		)

	items = []
	for row, code in zip(rows, resolved_codes, strict=True):
		row.hq_item_code = code
		product_meta = products_by_id.get(row.product)
		uom_name = (
			((product_meta.get("purchase_uom") or "").strip() if product_meta else "")
			or (unit_names_by_id.get(product_meta.unit, "") if product_meta and product_meta.unit else "")
		)
		item_entry = {
			"item_code": code,
			"qty": float(row.qty),
			"rate": float(row.unit_cost),
		}
		if uom_name:
			item_entry["uom"] = uom_name
		items.append(item_entry)
	return customer, items


def _validate_hq_base_url(raw_url: str | None) -> str:
	url = (raw_url or "").strip()
	if not url or _WHITESPACE_RE.search(url):
		frappe.throw("URL HQ wajib diisi dan tidak valid.", frappe.ValidationError)

	parsed = urlparse(url)
	if parsed.scheme not in ("http", "https"):
		frappe.throw("URL HQ harus menggunakan skema http atau https.", frappe.ValidationError)
	if not parsed.hostname or parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
		frappe.throw("URL HQ tidak boleh kosong atau memuat kredensial.", frappe.ValidationError)
	if parsed.params or parsed.query or parsed.fragment:
		frappe.throw("URL HQ tidak boleh memuat query string atau fragment.", frappe.ValidationError)

	hostname = parsed.hostname.lower()
	try:
		ip = ipaddress.ip_address(hostname)
	except ValueError:
		ip = None
	# Block link-local/unspecified/multicast literals while keeping LAN/VPN RFC1918 HQ hosts allowed.
	if ip is not None and (ip.is_link_local or ip.is_unspecified or ip.is_multicast):
		frappe.throw(
			"URL HQ tidak boleh mengarah ke alamat IP link-local, unspecified, atau multicast.",
			frappe.ValidationError,
		)
	is_local_http = hostname in _LOCAL_HTTP_HOSTS or hostname.endswith(".localhost")
	if parsed.scheme == "http" and not (frappe.conf.get("developer_mode") or is_local_http):
		frappe.throw("URL HQ harus menggunakan HTTPS pada mode produksi.", frappe.ValidationError)
	return url.rstrip("/")


def _validate_hq_sales_order_name(so_name: str) -> str:
	if not so_name:
		frappe.throw(
			"Purchase Order belum memiliki nomor Sales Order HQ.",
			frappe.ValidationError,
		)
	if so_name in (".", "..") or any(ch in so_name for ch in ("/", "\\", "\x00")):
		frappe.throw("Nomor Sales Order HQ tidak valid.", frappe.ValidationError)
	return so_name


def _validate_pulled_so_identity(so_name: str, so_data: dict, outlet_doc, po_doc) -> None:
	expected_customer = (outlet_doc.hq_customer_name or "").strip()
	expected_po_no = (po_doc.po_no or "").strip()
	raw_customer = so_data.get("customer")
	raw_po_no = so_data.get("po_no")
	if (raw_customer is not None and not isinstance(raw_customer, str)) or (
		(raw_customer or "").strip() != expected_customer
	):
		raise HQBridgeError(
			f"Customer Sales Order HQ '{so_name}' tidak cocok dengan customer HQ outlet."
		)
	if (raw_po_no is not None and not isinstance(raw_po_no, str)) or (
		(raw_po_no or "").strip() != expected_po_no
	):
		raise HQBridgeError(
			f"Nomor PO Sales Order HQ '{so_name}' tidak cocok dengan nomor PO lokal."
		)


def _require_safe_remote_so_name(raw_name) -> str:
	so_name = (raw_name or "").strip() if isinstance(raw_name, str) else ""
	if not so_name or so_name in (".", "..") or any(ch in so_name for ch in ("/", "\\", "\x00")):
		raise HQBridgeError("Respons Sales Order HQ memuat nomor dokumen yang tidak valid.")
	return so_name


def _require_samesite_sales_order() -> None:
	if not frappe.db.exists("DocType", "Sales Order"):
		frappe.throw(
			"ERPNext tidak terinstall pada site ini. Gunakan mode Off atau Remote REST API.",
			frappe.ValidationError,
		)


def _require_samesite_item() -> None:
	if not frappe.db.exists("DocType", "Item"):
		frappe.throw(
			"Mode Same-Site membutuhkan DocType Item (ERPNext) pada site ini.",
			frappe.ValidationError,
		)


def _parse_hq_item_groups(raw: str | None) -> list[str]:
	if not raw:
		return []
	return list(dict.fromkeys(part.strip() for part in str(raw).split(",") if part.strip()))


def _clamp_catalog_limit(limit: int) -> int:
	parsed = cint(limit)
	if parsed <= 0:
		return 50
	return min(parsed, _MAX_CATALOG_LIMIT)


def _resolve_item_price_entries(
	price_rows: list, today_str: str, *, customer: str = ""
) -> dict[str, list[dict]]:
	customer_key = (customer or "").strip().lower()
	resolved: dict[str, list[dict]] = {}
	for row in price_rows:
		if not isinstance(row, dict):
			continue
		code = (row.get("item_code") or "").strip()
		if not code:
			continue
		row_customer = (row.get("customer") or "").strip()
		if row_customer and row_customer.lower() != customer_key:
			continue
		valid_from = str(row.get("valid_from") or "").strip()
		valid_upto = str(row.get("valid_upto") or "").strip()
		if valid_from and valid_from > today_str:
			continue
		if valid_upto and valid_upto < today_str:
			continue
		rate = flt(row.get("price_list_rate"))
		if rate < 0:
			continue
		resolved.setdefault(code.lower(), []).append(
			{
				"uom": (row.get("uom") or "").strip(),
				"rate": float(rate),
				"is_customer_specific": bool(row_customer),
			}
		)
	return resolved


def _items_needing_uom_conversion(items: list[dict], price_entries: dict[str, list[dict]]) -> list[str]:
	need_codes: list[str] = []
	seen: set[str] = set()
	for row in items:
		code = (row.get("item_code") or "").strip()
		if not code:
			continue
		code_key = code.lower()
		if code_key in seen:
			continue
		stock_uom = (row.get("stock_uom") or "").strip().lower()
		sales_uom = (row.get("sales_uom") or "").strip().lower()
		entries = price_entries.get(code_key) or []
		target_uom = _pick_target_uom(stock_uom, sales_uom, entries).lower()
		if not target_uom:
			continue
		if (stock_uom and target_uom != stock_uom) or any(
			e["uom"] and e["uom"].lower() != stock_uom for e in entries
		):
			seen.add(code_key)
			need_codes.append(code)
	return need_codes


def _build_uom_conversion_map(cf_rows: list) -> dict[str, dict[str, float]]:
	result: dict[str, dict[str, float]] = {}
	for row in cf_rows:
		if not isinstance(row, dict):
			continue
		parent = (row.get("parent") or "").strip().lower()
		uom = (row.get("uom") or "").strip().lower()
		factor = flt(row.get("conversion_factor"))
		if parent and uom and factor > 0:
			result.setdefault(parent, {})[uom] = float(factor)
	return result


def _pick_target_uom(stock_uom: str, sales_uom: str, entries: list[dict]) -> str:
	if sales_uom:
		return sales_uom
	for prefer_customer in (True, False):
		for entry in entries:
			if entry["is_customer_specific"] == prefer_customer and entry["uom"]:
				return entry["uom"]
	return stock_uom


def _resolve_converted_rate(
	*,
	stock_uom: str,
	target_uom: str,
	entries: list[dict],
	cf_map: dict[str, float],
	fallback_rate: float,
) -> float:
	if not entries:
		return fallback_rate

	target_key = target_uom.lower()
	stock_key = stock_uom.lower()
	ordered = sorted(entries, key=lambda e: not e["is_customer_specific"])

	# 1. Exact UOM match on Item Price (no conversion needed).
	for entry in ordered:
		if entry["uom"].lower() == target_key:
			return round(entry["rate"], 2)

	# 2. Convert from stock_uom/generic price first, then any UOM with a known conversion factor.
	target_cf = 1.0 if (not target_key or target_key == stock_key) else cf_map.get(target_key, 0.0)
	base_first = sorted(
		ordered,
		key=lambda e: (not e["is_customer_specific"], bool(e["uom"] and e["uom"].lower() != stock_key)),
	)
	for entry in base_first:
		price_key = entry["uom"].lower()
		price_cf = 1.0 if (not price_key or price_key == stock_key) else cf_map.get(price_key, 0.0)
		if price_cf > 0 and target_cf > 0:
			return round(entry["rate"] * (target_cf / price_cf), 2)

	return round(base_first[0]["rate"], 2)


def _normalize_catalog_item(
	row: dict,
	price_entries: dict[str, list[dict]],
	uom_cf_map: dict[str, dict[str, float]] | None = None,
) -> dict:
	code = (row.get("item_code") or "").strip()
	code_key = code.lower()
	stock_uom = (row.get("stock_uom") or "").strip()
	sales_uom = (row.get("sales_uom") or "").strip()
	entries = price_entries.get(code_key) or []
	# Keep the existing stock_uom response key populated with the ERPNext purchasing/sales UOM.
	target_uom = _pick_target_uom(stock_uom, sales_uom, entries)
	fallback_rate = max(flt(row.get("standard_rate")), 0.0)
	cf_map = (uom_cf_map or {}).get(code_key) or {}
	hq_rate = _resolve_converted_rate(
		stock_uom=stock_uom,
		target_uom=target_uom,
		entries=entries,
		cf_map=cf_map,
		fallback_rate=fallback_rate,
	)
	base_stock_uom = stock_uom or target_uom
	if target_uom and base_stock_uom and target_uom.lower() != base_stock_uom.lower():
		raw_cf = flt(cf_map.get(target_uom.lower()))
		conversion_factor = float(raw_cf) if raw_cf > 0 else 1.0
	else:
		conversion_factor = 1.0
	return {
		"hq_item_code": code,
		"item_name": (row.get("item_name") or code).strip(),
		"item_group": (row.get("item_group") or "").strip(),
		"stock_uom": target_uom,
		"base_stock_uom": base_stock_uom,
		"conversion_factor": conversion_factor,
		"hq_rate": float(hq_rate),
	}


def _resolve_samesite_actor(po_doc=None) -> str | None:
	"""Return the real POS 2 user performing the Same-Site SO action for audit attribution."""
	session_user = (getattr(getattr(frappe, "session", None), "user", None) or "").strip()
	po_creator = (getattr(po_doc, "created_by", None) or "").strip() if po_doc is not None else ""
	for candidate in (session_user, po_creator):
		if candidate and candidate not in ("Guest", "Administrator") and frappe.db.exists("User", candidate):
			return candidate
	return None


def _stamp_samesite_so_actor(so_name: str, actor: str | None, *, set_owner: bool) -> None:
	"""Preserve the real FRC user as owner/modified_by after elevated Same-Site SO writes."""
	if not so_name or not actor or not frappe.db.table_exists("Sales Order"):
		return
	so_table = frappe.qb.DocType("Sales Order")
	so_query = frappe.qb.update(so_table).set(so_table.modified_by, actor)
	if set_owner:
		so_query = so_query.set(so_table.owner, actor)
	so_query.where(so_table.name == so_name).run()

	if frappe.db.table_exists("Sales Order Item"):
		item_table = frappe.qb.DocType("Sales Order Item")
		item_query = frappe.qb.update(item_table).set(item_table.modified_by, actor)
		if set_owner:
			item_query = item_query.set(item_table.owner, actor)
		item_query.where(item_table.parent == so_name).run()


@contextmanager
def _samesite_bridge_user():
	"""Run Same-Site ERPNext Sales Order writes with system privileges after POS 2 auth checks."""
	orig_user = getattr(getattr(frappe, "session", None), "user", None)
	if not orig_user or orig_user == "Administrator":
		yield
		return
	frappe.set_user("Administrator")
	try:
		yield
	finally:
		frappe.set_user(orig_user)


def _format_samesite_exception(exc: Exception) -> str:
	text = str(exc or "").strip()
	if text:
		return text
	msg_log = getattr(getattr(frappe, "local", None), "message_log", None) or []
	if msg_log:
		last = msg_log.pop()
		if isinstance(last, dict):
			return str(last.get("message") or "").strip() or exc.__class__.__name__
		return str(last).strip() or exc.__class__.__name__
	return exc.__class__.__name__


def _assert_so_mutable(so_name: str, so_data: dict, action_label: str) -> None:
	per_delivered = _to_safe_pct(so_data.get("per_delivered"))
	per_billed = _to_safe_pct(so_data.get("per_billed"))
	if per_delivered > 0 or per_billed > 0:
		raise HQBridgeError(
			f"Purchase Order tidak dapat {action_label} karena Sales Order HQ '{so_name}' sudah memiliki pengiriman atau tagihan."
		)
	status = (so_data.get("status") or "").strip()
	if status in _LOCKED_SO_STATUSES:
		raise HQBridgeError(
			f"Purchase Order tidak dapat {action_label} karena Sales Order HQ '{so_name}' berstatus {status}."
		)


def _require_samesite_warehouse() -> None:
	if not frappe.db.exists("DocType", "Warehouse"):
		frappe.throw(
			"Mode Same-Site membutuhkan DocType Warehouse (ERPNext) pada site ini.",
			frappe.ValidationError,
		)


def _select_hq_warehouses(rows: list) -> list[dict]:
	normalized: list[dict] = []
	for row in rows:
		if not isinstance(row, dict):
			continue
		name = (row.get("name") or "").strip()
		if not name:
			continue
		warehouse_name = (row.get("warehouse_name") or name).strip()
		normalized.append({"name": name, "warehouse_name": warehouse_name})

	preferred = [
		row for row in normalized if row["warehouse_name"].lower() in _PREFERRED_HQ_WAREHOUSE_NAMES
	]
	chosen = preferred if preferred else normalized
	return sorted(chosen, key=lambda row: (row["warehouse_name"].lower(), row["name"].lower()))


def _build_so_payload(
	po_doc,
	customer: str,
	items: list[dict],
	*,
	selling_price_list: str | None = None,
	amended_from: str | None = None,
) -> dict:
	order_date = str(po_doc.order_date)
	delivery_date = str(po_doc.expected_date or po_doc.order_date)
	warehouse = (getattr(po_doc, "hq_warehouse", None) or "").strip()
	payload = {
		"customer": customer,
		"po_no": po_doc.po_no,
		"po_date": order_date,
		"transaction_date": order_date,
		"delivery_date": delivery_date,
		"items": [
			{
				"item_code": item["item_code"],
				"qty": item["qty"],
				"rate": item["rate"],
				"delivery_date": delivery_date,
				**({"uom": item["uom"]} if item.get("uom") else {}),
				**({"warehouse": warehouse} if warehouse else {}),
			}
			for item in items
		],
	}
	if selling_price_list:
		payload["selling_price_list"] = selling_price_list
	if warehouse:
		payload["set_warehouse"] = warehouse
	if amended_from:
		payload["amended_from"] = amended_from
	return payload


def _extract_http_error_detail(resp) -> str:
	try:
		body = resp.json()
	except ValueError:
		return (resp.text or "").strip()
	if isinstance(body, dict):
		for key in ("exception", "message", "_server_messages"):
			value = body.get(key)
			if value:
				return str(value)
	return (resp.text or "").strip()


def _row_to_so_dict(row) -> dict:
	getter = row.get if isinstance(row, dict) else lambda key, default=None: getattr(row, key, default)
	return {
		"name": getter("name", "") or "",
		"docstatus": cint(getter("docstatus", 0)),
		"status": getter("status", "") or "",
		"customer": getter("customer", "") or "",
		"po_no": getter("po_no", "") or "",
		"per_delivered": getter("per_delivered", 0),
		"per_billed": getter("per_billed", 0),
	}


def _format_delivery_status(per_delivered) -> str:
	pct = _to_safe_pct(per_delivered)
	if pct <= 0:
		return "Belum Dikirim"
	if pct >= 100:
		return "Terkirim Penuh"
	return f"Dikirim Sebagian ({_format_pct(pct)}%)"


def _format_invoice_status(per_billed) -> str:
	pct = _to_safe_pct(per_billed)
	if pct <= 0:
		return "Belum Ditagih"
	if pct >= 100:
		return "Sudah Ditagih"
	return f"Ditagih Sebagian ({_format_pct(pct)}%)"


def _to_safe_pct(value) -> float:
	try:
		parsed = float(0 if value is None else value)
	except (TypeError, ValueError):
		return 0.0
	return parsed if math.isfinite(parsed) else 0.0


def _format_pct(pct: float) -> str:
	if pct.is_integer():
		return str(int(pct))
	return f"{pct:.1f}".rstrip("0").rstrip(".")
