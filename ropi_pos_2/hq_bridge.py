import ipaddress
import json
import math
import re
from urllib.parse import quote, urlparse

import frappe
import requests
from frappe.utils import cint, now_datetime

ALLOWED_BRIDGE_MODES = ("Remote REST API", "Same-Site")
_LOCAL_HTTP_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_TOKEN_RE = re.compile(r"(?i)\btoken\s+[^\s\"',;)]+")
_AUTH_HEADER_RE = re.compile(r"(?i)\bauthorization\s*:\s*[^\r\n,;]+")
_WHITESPACE_RE = re.compile(r"[\s\x00-\x1f\x7f]")
_MAX_ERROR_LEN = 500
_REQUEST_TIMEOUT_SECONDS = 15
_SO_FIELDS = ["name", "docstatus", "status", "customer", "po_no", "per_delivered", "per_billed"]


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


def sync_purchase_order_to_hq(outlet_doc, po_doc) -> dict:
	mode = _validate_bridge_mode(outlet_doc)
	customer, items = _validate_po_for_sync(outlet_doc, po_doc)
	adapter = _build_adapter(outlet_doc, mode)
	so_data, already_existed = adapter.sync(po_doc, customer, items)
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
	adapter = _build_adapter(outlet_doc, mode)
	so_data = adapter.pull_status(so_name)
	_validate_pulled_so_identity(so_name, so_data, outlet_doc, po_doc)
	return {
		"hq_so_status": so_data.get("status") or "",
		"hq_delivery_status": _format_delivery_status(so_data.get("per_delivered")),
		"hq_invoice_status": _format_invoice_status(so_data.get("per_billed")),
		"hq_last_synced_at": now_datetime(),
	}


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


class _RemoteRestAdapter:
	def __init__(self, base_url: str, api_key: str, api_secret: str, auto_submit: bool):
		self.base_url = base_url
		self.api_key = api_key
		self.api_secret = api_secret
		self.auto_submit = auto_submit
		self.secrets = (f"{api_key}:{api_secret}", api_key, api_secret)

	def sync(self, po_doc, customer: str, items: list[dict]) -> tuple[dict, bool]:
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

		created = self._create_so(po_doc, customer, items)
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

	def _create_so(self, po_doc, customer: str, items: list[dict]) -> dict:
		payload = self._request(
			"POST",
			"/api/resource/Sales Order",
			json_body=_build_so_payload(po_doc, customer, items),
		)
		data = payload.get("data")
		if not isinstance(data, dict):
			raise HQBridgeError("Respons pembuatan Sales Order HQ tidak valid.")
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
		try:
			resp = requests.request(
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


class _SameSiteAdapter:
	def __init__(self, auto_submit: bool):
		self.auto_submit = auto_submit

	def sync(self, po_doc, customer: str, items: list[dict]) -> tuple[dict, bool]:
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
				savepoint = "pos2_samesite_so"
				frappe.db.savepoint(savepoint)
				try:
					so_doc = frappe.get_doc("Sales Order", so_dict["name"])
					so_doc.submit()
					so_dict = _row_to_so_dict(so_doc)
				except Exception as exc:
					frappe.db.rollback(save_point=savepoint)
					raise HQBridgeError(
						scrub_hq_error(str(exc)),
						hq_sales_order=so_dict["name"],
						hq_so_status=so_dict.get("status") or "Draft",
					) from exc
			return so_dict, True

		payload = {"doctype": "Sales Order", **_build_so_payload(po_doc, customer, items)}
		savepoint = "pos2_samesite_so"
		frappe.db.savepoint(savepoint)
		try:
			so = frappe.get_doc(payload).insert(ignore_permissions=True)
			if self.auto_submit:
				so.submit()
		except Exception as exc:
			frappe.db.rollback(save_point=savepoint)
			raise HQBridgeError(scrub_hq_error(str(exc))) from exc
		return _row_to_so_dict(so), False

	def pull_status(self, so_name: str) -> dict:
		_require_samesite_sales_order()
		row = frappe.db.get_value(
			"Sales Order",
			so_name,
			["customer", "po_no", "status", "per_delivered", "per_billed"],
			as_dict=True,
		)
		if not row:
			raise HQBridgeError(f"Sales Order HQ '{so_name}' tidak ditemukan.")
		return _row_to_so_dict(row)


def _build_adapter(outlet_doc, mode: str):
	auto_submit = bool(cint(outlet_doc.hq_auto_submit_so))
	if mode == "Same-Site":
		return _SameSiteAdapter(auto_submit=auto_submit)

	base_url = _validate_hq_base_url(outlet_doc.hq_base_url)
	api_key = (outlet_doc.hq_api_key or "").strip()
	api_secret = (outlet_doc.get_password("hq_api_secret", raise_exception=False) or "").strip()
	if not api_key or not api_secret:
		frappe.throw(
			"API Key dan API Secret HQ wajib diisi untuk mode Remote REST API.",
			frappe.ValidationError,
		)
	return _RemoteRestAdapter(base_url, api_key, api_secret, auto_submit=auto_submit)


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

	missing_ids = list(
		dict.fromkeys(row.product for row in rows if row.product and not (row.hq_item_code or "").strip())
	)
	products_by_id = {}
	if missing_ids:
		product_rows = frappe.get_all(
			"POS 2 Product",
			filters={"outlet": po_doc.outlet, "name": ["in", missing_ids]},
			fields=["name", "product_name", "hq_item_code"],
			limit=len(missing_ids),
		)
		products_by_id = {row.name: row for row in product_rows}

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
	for row, code in zip(rows, resolved_codes):
		row.hq_item_code = code
		items.append(
			{
				"item_code": code,
				"qty": float(row.qty),
				"rate": float(row.unit_cost),
			}
		)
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


def _build_so_payload(po_doc, customer: str, items: list[dict]) -> dict:
	order_date = str(po_doc.order_date)
	delivery_date = str(po_doc.expected_date or po_doc.order_date)
	return {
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
			}
			for item in items
		],
	}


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
