from pathlib import Path

import frappe
from frappe.sessions import clear_sessions
from frappe.utils import cint, validate_email_address
from frappe.utils.password import remove_encrypted_password, update_password

from ropi_pos_2.api.catalog import (
	_PACKAGE_CHILD_SPECS,
	_fetch_package_children,
	_parse_flag,
	_parse_float,
	_parse_optional_int,
)
from ropi_pos_2.api.common import (
	MAX_UPLOAD_BYTES,
	clone_private_file_for_outlet,
	optional_str,
	parse_dict_arg,
	parse_list_arg,
	reattach_outlet_file,
	require_str,
	save_public_site_logo,
	validate_outlet_media_url,
)
from ropi_pos_2.frc_sync import (
	derive_frc_outlet_code,
	fetch_frc_customers,
	has_erpnext_customer_doctype,
	is_frc_customer_name,
)
from ropi_pos_2 import hq_bridge
from ropi_pos_2.install import ALL_ROLES, ROLE_ADMIN, ROLE_MANAGER
from ropi_pos_2.suppliers import ensure_default_hq_supplier
from ropi_pos_2.security import (
	ROLE_RANK,
	get_user_access,
	require_global_admin,
	require_outlet_access,
	validate_user_access_actor,
)
from ropi_pos_2.validation import normalize_code

OUTLET_OPERATIONAL_READ_FIELDS = (
	"name",
	"outlet_code",
	"outlet_name",
	"address",
	"phone",
	"logo",
	"is_active",
	"is_training",
	"receipt_header",
	"receipt_footer",
	"receipt_paper_width",
	"enable_queue_number",
	"enable_kitchen_slip",
	"require_shift",
	"enable_inventory",
	"allow_negative_stock",
	"allow_cashier_void",
	"allow_cashier_manual_discount",
	"max_cashier_discount_pct",
	"enable_tax",
	"tax_label",
	"tax_pct",
	"enable_service_charge",
	"service_charge_label",
	"service_charge_pct",
	"rounding_step",
)
OUTLET_HQ_READ_FIELDS = (
	"hq_bridge_mode",
	"hq_base_url",
	"hq_customer_name",
	"hq_auto_submit_so",
	"hq_item_groups",
	"hq_price_list",
)
OUTLET_TEXT_FIELDS = (
	("address", "Alamat"),
	("phone", "Telepon"),
	("receipt_header", "Header struk"),
	("receipt_footer", "Footer struk"),
	("tax_label", "Label pajak"),
	("service_charge_label", "Label service charge"),
)
OUTLET_FLAG_FIELDS = (
	("enable_queue_number", "Nomor antrian"),
	("enable_kitchen_slip", "Slip dapur"),
	("require_shift", "Wajib shift"),
	("enable_inventory", "Aktifkan Inventory"),
	("allow_negative_stock", "Izinkan stok negatif"),
	("allow_cashier_void", "Izinkan kasir void"),
	("allow_cashier_manual_discount", "Izinkan diskon manual kasir"),
	("enable_tax", "Aktifkan pajak"),
	("enable_service_charge", "Aktifkan service charge"),
)
OUTLET_PCT_FIELDS = (
	("max_cashier_discount_pct", "Batas diskon kasir (%)"),
	("tax_pct", "Pajak (%)"),
	("service_charge_pct", "Service charge (%)"),
)
GLOBAL_ONLY_OUTLET_FIELDS = frozenset({"is_training", "is_active", "enable_inventory"})
HQ_MUTABLE_KEYS = frozenset(
	{
		"hq_bridge_mode",
		"hq_base_url",
		"hq_customer_name",
		"hq_auto_submit_so",
		"hq_item_groups",
		"hq_price_list",
		"hq_api_key",
		"hq_api_secret",
		"hq_webhook_secret",
		"clear_hq_credentials",
		"clear_hq_webhook_secret",
	}
)
FUTURE_TRANSACTION_DOCTYPES = (
	"POS 2 Purchase Payment",
	"POS 2 Purchase Receipt",
	"POS 2 Purchase Order",
	"POS 2 Stock Entry",
	"POS 2 Stock Ledger",
	"POS 2 HPP History",
	"POS 2 Expense",
)
TRANSACTION_PROOF_DOCTYPES = ("POS 2 Purchase Receipt", "POS 2 Purchase Payment", "POS 2 Expense")
CATALOG_MEDIA_DOCTYPES = (
	"POS 2 Product",
	"POS 2 Package",
	"POS 2 Supplier",
	"POS 2 Expense Category",
)
CATALOG_RESET_DOCTYPES = (
	"POS 2 Price List",
	"POS 2 Promo",
	"POS 2 Coupon",
	"POS 2 Package",
	"POS 2 Product",
	"POS 2 Category",
	"POS 2 Unit",
	"POS 2 Payment Method",
	"POS 2 Supplier",
	"POS 2 Expense Category",
	"POS 2 Customer",
)
SITE_SETTINGS_FIELDS = (
	"app_name",
	"app_logo",
	"default_receipt_footer",
	"min_supported_apk_version_code",
)
MIN_PASSWORD_LEN = 8
VALID_ROUNDING_STEPS = ("0", "100", "500", "1000")
VALID_FRC_STATUS_FILTERS = ("all", "active", "inactive", "unregistered")
_ALLOWED_SITE_LOGO_PREFIXES = ("/files/", "/assets/", "https://", "http://")
_EXCLUDED_COEXISTENCE_ROLES = frozenset({"All", "Guest", *ALL_ROLES})

_TRAINING_UNITS = (
	("pcs", 10),
	("box", 20),
	("cup", 30),
	("loyang", 40),
)
_TRAINING_CATEGORIES = (
	("Roti Manis", "#0070cc", "bakery_dining", 10),
	("Kue & Pastry", "#d97706", "restaurant", 20),
	("Minuman & Kopi", "#059669", "shopping_bag", 30),
	("Paket & Bingkisan", "#7c3aed", "card_giftcard", 40),
)
_TRAINING_PRODUCTS = (
	("Roti Kopi Signature", "TRN-RK-01", "Roti Manis", "pcs", 14000, 6000, 1, 10),
	("Roti Cokelat Lumer", "TRN-RC-02", "Roti Manis", "pcs", 12000, 5200, 1, 20),
	("Roti Keju Susu", "TRN-RK-03", "Roti Manis", "pcs", 13000, 5800, 1, 30),
	("Roti Sosis Panggang", "TRN-RS-04", "Roti Manis", "pcs", 15000, 6800, 1, 40),
	("Croissant Butter", "TRN-CB-05", "Kue & Pastry", "pcs", 18000, 8200, 1, 50),
	("Danish Blueberry", "TRN-DB-06", "Kue & Pastry", "pcs", 20000, 9000, 1, 60),
	("Brownies Panggang", "TRN-BP-07", "Kue & Pastry", "loyang", 65000, 32000, 1, 70),
	("Box Roti Mix 6", "TRN-BX-08", "Kue & Pastry", "box", 72000, 34000, 1, 80),
	("Es Kopi Susu Aren", "TRN-KS-09", "Minuman & Kopi", "cup", 22000, 9000, 0, 90),
	("Caffe Latte Panas", "TRN-CL-10", "Minuman & Kopi", "cup", 24000, 10000, 0, 100),
	("Matcha Latte", "TRN-ML-11", "Minuman & Kopi", "cup", 26000, 11500, 0, 110),
	("Teh Tarik Segar", "TRN-TT-12", "Minuman & Kopi", "cup", 16000, 6500, 0, 120),
)
_TRAINING_PACKAGES = (
	(
		"Paket Sarapan Hemat",
		"Paket & Bingkisan",
		32000,
		(("Roti Kopi Signature", 1), ("Es Kopi Susu Aren", 1)),
	),
	(
		"Paket Camilan Berdua",
		"Paket & Bingkisan",
		58000,
		(("Croissant Butter", 2), ("Teh Tarik Segar", 2)),
	),
)
_TRAINING_PAYMENTS = (
	("Tunai", "Tunai", 1, "payments", 10),
	("QRIS", "QRIS", 0, "qr_code_2", 20),
	("Transfer BCA", "Transfer", 0, "account_balance", 30),
)


@frappe.whitelist(methods=["GET", "POST"])
def list_outlets(include_inactive: int = 0) -> list:
	access = _require_min_role(ROLE_ADMIN)
	show_inactive = bool(_parse_flag(include_inactive, "Tampilkan nonaktif"))
	filters: dict = {}
	if not show_inactive:
		filters["is_active"] = 1
	if not access["is_global_admin"]:
		if not access["outlets"]:
			return []
		filters["name"] = ["in", access["outlets"]]

	include_hq = access["role_level"] == ROLE_ADMIN
	fields = list(OUTLET_OPERATIONAL_READ_FIELDS)
	if include_hq:
		fields.extend((*OUTLET_HQ_READ_FIELDS, "hq_api_key"))

	rows = frappe.get_all(
		"POS 2 Outlet",
		filters=filters,
		fields=fields,
		order_by="outlet_name asc, name asc",
		limit=0,
	)
	secret_names = (
		_fetch_outlet_names_with_hq_secret([row.name for row in rows], "hq_api_secret")
		if include_hq and rows
		else set()
	)
	webhook_secret_names = (
		_fetch_outlet_names_with_hq_secret([row.name for row in rows], "hq_webhook_secret")
		if include_hq and rows
		else set()
	)
	return [
		_serialize_outlet_row(
			row,
			include_hq=include_hq,
			has_hq_secret=row.name in secret_names,
			has_hq_webhook_secret=row.name in webhook_secret_names,
		)
		for row in rows
	]


@frappe.whitelist(methods=["GET", "POST"])
def get_outlet(outlet: str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_outlet_access(clean_outlet, min_role=ROLE_ADMIN)
	doc = _get_existing_outlet(clean_outlet)
	return _serialize_outlet_doc(doc, include_hq=(access["role_level"] == ROLE_ADMIN))


@frappe.whitelist(methods=["POST"])
def create_outlet(data: dict | str) -> dict:
	require_global_admin()
	payload = parse_dict_arg(data, "Data outlet")
	clean_code = normalize_code(require_str(payload.get("outlet_code"), "Kode outlet"))
	doc = frappe.new_doc("POS 2 Outlet")
	doc.outlet_code = clean_code
	_apply_outlet_operational_fields(doc, clean_code, payload)
	_apply_outlet_global_fields(doc, payload)
	_apply_outlet_hq_fields(doc, payload)
	doc.insert()
	return _serialize_outlet_doc(doc, include_hq=True)


@frappe.whitelist(methods=["POST"])
def update_outlet(outlet: str, data: dict | str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_outlet_access(clean_outlet, min_role=ROLE_ADMIN)
	payload = parse_dict_arg(data, "Data outlet")

	is_global = bool(access["is_global_admin"])
	is_admin = access["role_level"] == ROLE_ADMIN
	_assert_outlet_update_keys(payload, is_admin=is_admin, is_global=is_global)

	doc = _get_existing_outlet(clean_outlet)
	_apply_outlet_operational_fields(doc, doc.name, payload)
	remove_secret, remove_webhook_secret = _apply_outlet_hq_fields(doc, payload) if is_admin else (False, False)
	if is_global:
		_apply_outlet_global_fields(doc, payload)

	doc.save()
	if remove_secret:
		# Frappe keeps the previous __Auth row when a Password field is saved as blank.
		remove_encrypted_password("POS 2 Outlet", doc.name, "hq_api_secret")
	if remove_webhook_secret:
		remove_encrypted_password("POS 2 Outlet", doc.name, "hq_webhook_secret")
	if doc.logo:
		reattach_outlet_file(doc.name, doc.logo, "POS 2 Outlet", doc.name)
	return _serialize_outlet_doc(doc, include_hq=is_admin)


@frappe.whitelist(methods=["POST"])
def archive_outlet(outlet: str, is_active: int = 0) -> dict:
	require_global_admin()
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	active_flag = _parse_flag(is_active, "Status aktif")
	doc = _get_existing_outlet(clean_outlet)
	doc.is_active = active_flag
	doc.save()
	return _serialize_outlet_doc(doc, include_hq=True)


@frappe.whitelist(methods=["GET", "POST"])
def list_frc_customers(search: str | None = None, status: str | None = None) -> dict:
	require_global_admin()
	clean_status = (optional_str(status, "Filter status FRC") or "all").lower()
	if clean_status not in VALID_FRC_STATUS_FILTERS:
		frappe.throw("Filter status FRC tidak valid.", frappe.ValidationError)

	empty_summary = {"total": 0, "active": 0, "inactive": 0, "unregistered": 0}
	if not has_erpnext_customer_doctype():
		return {"available": False, "items": [], "summary": empty_summary}

	clean_search = (optional_str(search, "Pencarian FRC") or "").lower()
	customers = fetch_frc_customers()
	linked_by_customer = _resolve_linked_outlet_map()

	summary = dict(empty_summary)
	items: list[dict] = []
	for cust in customers:
		linked = linked_by_customer.get(cust["name"])
		if linked is None:
			pos_status = "unregistered"
		elif cint(linked.is_active) == 1:
			pos_status = "active"
		else:
			pos_status = "inactive"

		summary["total"] += 1
		summary[pos_status] += 1

		if clean_status != "all" and pos_status != clean_status:
			continue
		if clean_search and not _matches_frc_item_search(cust, linked, clean_search):
			continue

		items.append(
			{
				"customer_id": cust["name"],
				"customer_name": cust["customer_name"],
				"customer_group": cust["customer_group"],
				"territory": cust["territory"],
				"mobile_no": cust["mobile_no"],
				"erpnext_disabled": cust["disabled"],
				"pos_status": pos_status,
				"outlet": (
					{
						"name": linked.name,
						"outlet_code": linked.outlet_code or linked.name,
						"outlet_name": linked.outlet_name or "",
						"is_active": cint(linked.is_active),
						"hq_bridge_mode": linked.hq_bridge_mode or "Off",
					}
					if linked is not None
					else None
				),
			}
		)

	return {"available": True, "items": items, "summary": summary}


@frappe.whitelist(methods=["POST"])
def set_frc_outlet_access(customer: str, enabled: int) -> dict:
	require_global_admin()
	if not has_erpnext_customer_doctype():
		frappe.throw(
			"Integrasi Customer ERPNext tidak tersedia di site ini.",
			frappe.ValidationError,
		)

	clean_customer = require_str(customer, "Customer FRC")
	want_enabled = bool(_parse_flag(enabled, "Status akses FRC"))

	cust = frappe.db.get_value(
		"Customer",
		clean_customer,
		["name", "customer_name", "mobile_no", "disabled"],
		as_dict=True,
	)
	if not cust:
		frappe.throw(f"Customer ERPNext '{clean_customer}' tidak ditemukan.", frappe.DoesNotExistError)
	if not is_frc_customer_name(cust.customer_name):
		frappe.throw(
			"Hanya Customer ERPNext dengan label FRC yang dapat dikelola sebagai outlet FRC.",
			frappe.ValidationError,
		)

	existing = _resolve_linked_outlet_map().get(cust.name)
	if want_enabled:
		if cint(cust.disabled) == 1:
			frappe.throw(
				"Customer FRC berstatus nonaktif di ERPNext dan tidak dapat diaktifkan.",
				frappe.ValidationError,
			)
		if existing:
			doc = _get_existing_outlet(existing.name)
			doc.is_active = 1
			if not (doc.outlet_name or "").strip():
				doc.outlet_name = (cust.customer_name or "").strip()
			if not (doc.hq_price_list or "").strip():
				doc.hq_price_list = hq_bridge.detect_default_hq_price_list(cust.name)
			doc.save()
			return {
				"action": "activated",
				"customer_id": cust.name,
				"outlet": _serialize_outlet_doc(doc, include_hq=True),
			}

		outlet_code = derive_frc_outlet_code(cust.name, cust.customer_name or cust.name)
		doc = frappe.new_doc("POS 2 Outlet")
		doc.outlet_code = outlet_code
		doc.outlet_name = (cust.customer_name or cust.name).strip()
		doc.phone = (cust.mobile_no or "").strip()
		doc.is_active = 1
		doc.is_training = 0
		doc.hq_bridge_mode = "Same-Site"
		doc.hq_auto_submit_so = 1
		doc.hq_customer_name = cust.name
		doc.hq_price_list = hq_bridge.detect_default_hq_price_list(cust.name)
		doc.insert()
		ensure_default_hq_supplier(auto_allow_outlet=doc.name)
		return {
			"action": "created",
			"customer_id": cust.name,
			"outlet": _serialize_outlet_doc(doc, include_hq=True),
		}

	if not existing:
		return {"action": "noop", "customer_id": cust.name, "outlet": None}

	doc = _get_existing_outlet(existing.name)
	doc.is_active = 0
	doc.save()
	return {
		"action": "deactivated",
		"customer_id": cust.name,
		"outlet": _serialize_outlet_doc(doc, include_hq=True),
	}


@frappe.whitelist(methods=["GET", "POST"])
def list_hq_price_lists() -> dict:
	_require_min_role(ROLE_ADMIN)
	items = hq_bridge.list_samesite_price_lists()
	return {
		"available": bool(items),
		"items": items,
		"default_price_list": hq_bridge.detect_default_hq_price_list() if items else "",
	}


@frappe.whitelist(methods=["POST"])
def test_hq_connection(outlet: str) -> dict:
	require_global_admin()
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	doc = _get_existing_outlet(clean_outlet)
	mode = (doc.hq_bridge_mode or "Off").strip()
	if mode not in hq_bridge.ALLOWED_BRIDGE_MODES:
		return {
			"ok": False,
			"mode": mode,
			"warehouse_count": 0,
			"sample_item_count": 0,
			"price_list": "",
			"error": "HQ Bridge belum diaktifkan pada outlet ini.",
		}
	api_key = (doc.hq_api_key or "").strip()
	api_secret = (doc.get_password("hq_api_secret", raise_exception=False) or "").strip()
	webhook_secret = (doc.get_password("hq_webhook_secret", raise_exception=False) or "").strip()
	secrets = (
		f"{api_key}:{api_secret}" if (api_key and api_secret) else "",
		api_key,
		api_secret,
		webhook_secret,
	)
	price_list = hq_bridge.resolve_hq_price_list(doc, mode=mode)
	try:
		warehouses = hq_bridge.list_hq_warehouses(doc)
		items = hq_bridge.list_hq_catalog_items(doc, limit=5)
	except (hq_bridge.HQBridgeError, frappe.ValidationError) as exc:
		return {
			"ok": False,
			"mode": mode,
			"warehouse_count": 0,
			"sample_item_count": 0,
			"price_list": price_list,
			"error": hq_bridge.scrub_hq_error(str(exc), secrets=secrets),
		}
	return {
		"ok": True,
		"mode": mode,
		"warehouse_count": len(warehouses),
		"sample_item_count": len(items),
		"price_list": price_list,
		"error": "",
	}


@frappe.whitelist(methods=["POST"])
def duplicate_outlet_catalog(
	source_outlet: str,
	target_outlet: str,
	include_suppliers: int = 0,
	include_promos: int = 0,
) -> dict:
	src = normalize_code(require_str(source_outlet, "Outlet sumber"))
	dst = normalize_code(require_str(target_outlet, "Outlet tujuan"))
	require_outlet_access(src, min_role=ROLE_ADMIN)
	require_outlet_access(dst, min_role=ROLE_ADMIN)
	if src == dst:
		frappe.throw("Outlet sumber dan outlet tujuan tidak boleh sama.", frappe.ValidationError)
	src = _get_existing_outlet(src).name
	dst = _get_existing_outlet(dst).name

	copy_suppliers = bool(_parse_flag(include_suppliers, "Sertakan supplier"))
	copy_promos = bool(_parse_flag(include_promos, "Sertakan promo"))
	copied: dict[str, int] = {}
	skipped: dict[str, int] = {}
	cloned_paths: list[Path] = []

	savepoint = "pos2_duplicate_catalog"
	frappe.db.savepoint(savepoint)
	try:
		unit_map = _copy_simple_masters(
			"POS 2 Unit", src, dst, "unit_name", ("sort_order", "is_active"), "units", copied, skipped
		)
		category_map = _copy_simple_masters(
			"POS 2 Category",
			src,
			dst,
			"category_name",
			("color", "icon", "sort_order", "is_active"),
			"categories",
			copied,
			skipped,
		)
		prod_map = _copy_products(src, dst, category_map, unit_map, copied, skipped, cloned_paths)
		_copy_packages(src, dst, category_map, prod_map, copied, skipped, cloned_paths)
		_copy_payment_methods(src, dst, copied, skipped)
		_copy_simple_masters(
			"POS 2 Expense Category",
			src,
			dst,
			"category_name",
			("sort_order", "is_active"),
			"expense_categories",
			copied,
			skipped,
		)
		if copy_suppliers:
			_copy_simple_masters(
				"POS 2 Supplier",
				src,
				dst,
				"supplier_name",
				("phone", "address", "notes", "is_hq_supplier", "is_active"),
				"suppliers",
				copied,
				skipped,
			)
		if copy_promos:
			_copy_promos(src, dst, category_map, prod_map, copied, skipped)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		_cleanup_paths(cloned_paths)
		raise

	return {"copied": copied, "skipped": skipped, "files_cloned": len(cloned_paths)}


@frappe.whitelist(methods=["POST"])
def seed_training_data(outlet: str) -> dict:
	require_global_admin()
	clean_outlet = _require_training_outlet(outlet)
	created: dict[str, int] = {}
	skipped: dict[str, int] = {}

	unit_map = _seed_units(clean_outlet, created, skipped)
	cat_map = _seed_categories(clean_outlet, created, skipped)
	prod_map = _seed_products(clean_outlet, unit_map, cat_map, created, skipped)
	_seed_packages(clean_outlet, cat_map, prod_map, created, skipped)
	_seed_payment_methods(clean_outlet, created, skipped)
	_seed_named_doc(
		"POS 2 Supplier",
		clean_outlet,
		"supplier_name",
		"Pemasok Tepung Nusantara",
		{"phone": "081200001122", "address": "Jl. Industri Bakery No. 1"},
		"suppliers",
		created,
		skipped,
	)
	for idx, exp_name in enumerate(("Bahan Baku", "Operasional Toko"), start=1):
		_seed_named_doc(
			"POS 2 Expense Category",
			clean_outlet,
			"category_name",
			exp_name,
			{"sort_order": idx * 10},
			"expense_categories",
			created,
			skipped,
		)
	_seed_named_doc(
		"POS 2 Promo",
		clean_outlet,
		"promo_name",
		"Diskon Kenalan 5%",
		{
			"discount_type": "Percentage",
			"discount_value": 5,
			"max_discount_amount": 10000,
			"scope": "Order",
			"min_order_amount": 50000,
			"auto_apply": 1,
		},
		"promos",
		created,
		skipped,
	)
	_seed_named_doc(
		"POS 2 Coupon",
		clean_outlet,
		"coupon_code",
		"LATIHAN10",
		{
			"description": "Kupon latihan kasir diskon 10%",
			"discount_type": "Percentage",
			"discount_value": 10,
			"max_discount_amount": 20000,
			"min_order_amount": 30000,
			"max_uses": 100,
		},
		"coupons",
		created,
		skipped,
	)
	return {"created": created, "skipped": skipped}


@frappe.whitelist(methods=["POST"])
def reset_training_data(outlet: str, confirm_outlet_code: str, reset_catalog: int = 0) -> dict:
	require_global_admin()
	clean_outlet = _require_training_outlet(outlet)
	confirm = normalize_code(require_str(confirm_outlet_code, "Kode konfirmasi outlet"))
	if confirm != clean_outlet:
		frappe.throw("Kode konfirmasi outlet tidak cocok.", frappe.ValidationError)
	should_reset_catalog = bool(_parse_flag(reset_catalog, "Reset katalog"))

	deleted: dict[str, int] = {}
	# Collect proof files before deleting payment/expense docs so ownership stays resolvable.
	file_names = set(
		_collect_outlet_private_file_names(
			clean_outlet,
			include_outlet=False,
			doctypes=TRANSACTION_PROOF_DOCTYPES,
		)
	)
	had_reset_flag = "in_pos2_training_reset" in frappe.flags
	prev_reset_flag = frappe.flags.get("in_pos2_training_reset")
	frappe.flags.in_pos2_training_reset = True
	try:
		for doctype in FUTURE_TRANSACTION_DOCTYPES:
			if frappe.db.table_exists(doctype):
				deleted[doctype] = _delete_outlet_docs(doctype, clean_outlet)

		# Delete return orders first so return_against links never block parent deletion.
		deleted["POS 2 Order (returns)"] = _delete_outlet_docs(
			"POS 2 Order", clean_outlet, extra_filters={"is_return": 1}
		)
		deleted["POS 2 Order"] = _delete_outlet_docs("POS 2 Order", clean_outlet)
		deleted["POS 2 Shift"] = _delete_outlet_docs("POS 2 Shift", clean_outlet)
		deleted["POS 2 Queue Counter"] = _delete_outlet_docs("POS 2 Queue Counter", clean_outlet)
	finally:
		if had_reset_flag:
			frappe.flags.in_pos2_training_reset = prev_reset_flag
		else:
			frappe.flags.pop("in_pos2_training_reset", None)

	coupon = frappe.qb.DocType("POS 2 Coupon")
	frappe.qb.update(coupon).set(coupon.used_count, 0).where(coupon.outlet == clean_outlet).run()
	product = frappe.qb.DocType("POS 2 Product")
	frappe.qb.update(product).set(product.current_stock, 0).where(product.outlet == clean_outlet).run()

	seeded = None
	if should_reset_catalog:
		# Collect private File rows before deleting masters so ownership stays resolvable.
		file_names.update(
			_collect_outlet_private_file_names(
				clean_outlet,
				include_outlet=True,
				doctypes=CATALOG_MEDIA_DOCTYPES,
			)
		)
		if frappe.db.get_value("POS 2 Outlet", clean_outlet, "logo"):
			frappe.db.set_value("POS 2 Outlet", clean_outlet, "logo", None, update_modified=False)
		if frappe.db.get_value("POS 2 Outlet", clean_outlet, "active_price_list"):
			frappe.db.set_value(
				"POS 2 Outlet",
				clean_outlet,
				"active_price_list",
				None,
				update_modified=False,
			)
		for doctype in CATALOG_RESET_DOCTYPES:
			deleted[doctype] = _delete_outlet_docs(doctype, clean_outlet)

	for file_name in sorted(file_names):
		if frappe.db.exists("File", file_name):
			frappe.delete_doc("File", file_name, ignore_permissions=True, force=True)
	# Count files removed either by parent-doc cascade or explicit File deletion above.
	files_deleted = sum(1 for file_name in file_names if not frappe.db.exists("File", file_name))

	if should_reset_catalog:
		seeded = seed_training_data(clean_outlet)

	return {
		"outlet": clean_outlet,
		"deleted": deleted,
		"catalog_reset": should_reset_catalog,
		"files_deleted": files_deleted,
		"seeded": seeded,
	}


@frappe.whitelist(methods=["GET", "POST"])
def list_users(outlet: str | None = None, include_inactive: int = 0) -> list:
	_require_min_role(ROLE_ADMIN)
	show_inactive = bool(_parse_flag(include_inactive, "Tampilkan nonaktif"))
	clean_outlet = optional_str(outlet, "Outlet")
	if clean_outlet:
		clean_outlet = normalize_code(clean_outlet)
		require_outlet_access(clean_outlet, min_role=ROLE_ADMIN)

	filters: dict = {} if show_inactive else {"is_active": 1}
	# get_list applies security._user_access_query_condition via permission_query_conditions.
	rows = frappe.get_list(
		"POS 2 User Access",
		filters=filters,
		fields=["name", "user", "role_level", "all_outlets", "is_active"],
		order_by="user asc",
		limit=0,
	)
	if not rows:
		return []

	outlets_map = _fetch_user_access_outlets([row.name for row in rows])
	if clean_outlet:
		rows = [
			row for row in rows if row.all_outlets or clean_outlet in outlets_map.get(row.name, [])
		]
	if not rows:
		return []

	users_map = _fetch_user_summaries([row.user for row in rows])
	sys_mgr_users = _fetch_system_manager_users([row.user for row in rows])
	return [
		_format_user_summary(
			row,
			users_map.get(row.user),
			outlets_map.get(row.name, []),
			is_system_manager=row.user in sys_mgr_users,
		)
		for row in rows
	]


@frappe.whitelist(methods=["POST"])
def create_user(
	email: str,
	full_name: str,
	password: str,
	role_level: str,
	outlets: list | str | None = None,
	all_outlets: int = 0,
) -> dict:
	try:
		access = _require_min_role(ROLE_ADMIN)
		clean_email = require_str(email, "Email").lower()
		validate_email_address(clean_email, throw=True)
		clean_full_name = require_str(full_name, "Nama lengkap")
		_validate_password(password)
		clean_role = _validate_role_level(role_level)
		all_outlets_flag = _parse_flag(all_outlets, "Akses semua outlet")
		clean_outlets = _normalize_user_outlets(clean_role, all_outlets_flag, outlets)

		candidate = frappe.get_doc(
			{
				"doctype": "POS 2 User Access",
				"user": clean_email,
				"role_level": clean_role,
				"all_outlets": all_outlets_flag,
				"is_active": 1,
				"outlets": [{"outlet": code} for code in clean_outlets],
			}
		)
		validate_user_access_actor(candidate)

		if frappe.db.exists("User", clean_email):
			if not access["is_global_admin"]:
				frappe.throw("Email sudah terdaftar — hubungi Admin.", frappe.PermissionError)
			if frappe.db.exists("POS 2 User Access", clean_email):
				frappe.throw("Pengguna sudah terdaftar di POS 2.", frappe.DuplicateEntryError)
			frappe.throw(
				"Email sudah terdaftar sebagai akun sistem lain dan tidak dapat diambil alih.",
				frappe.ValidationError,
			)

		savepoint = "pos2_create_user"
		frappe.db.savepoint(savepoint)
		try:
			frappe.get_doc(
				{
					"doctype": "User",
					"email": clean_email,
					"first_name": clean_full_name,
					"user_type": "Website User",
					"send_welcome_email": 0,
					"enabled": 1,
				}
			).insert(ignore_permissions=True)
			update_password(clean_email, password)
			ua_doc = candidate.insert()
		except Exception:
			frappe.db.rollback(save_point=savepoint)
			raise

		user_row = _fetch_user_summaries([clean_email]).get(clean_email)
		return _format_user_summary(ua_doc, user_row, clean_outlets)
	finally:
		frappe.local.form_dict.pop("password", None)


@frappe.whitelist(methods=["POST"])
def update_user(
	user: str,
	full_name: str | None = None,
	role_level: str | None = None,
	outlets: list | str | None = None,
	all_outlets: int | None = None,
	is_active: int | None = None,
) -> dict:
	access = _require_min_role(ROLE_ADMIN)
	clean_user = require_str(user, "Pengguna")
	precheck_user = frappe.db.get_value("User", clean_user, "name") or clean_user
	_block_protected_target(access, precheck_user)
	if not frappe.db.exists("POS 2 User Access", clean_user):
		frappe.throw(f"Akses pengguna POS 2 '{clean_user}' tidak ditemukan.", frappe.DoesNotExistError)

	ua_doc = frappe.get_doc("POS 2 User Access", clean_user)
	canonical_user = ua_doc.user
	_block_protected_target(access, canonical_user)
	validate_user_access_actor(ua_doc)

	if role_level is not None:
		ua_doc.role_level = _validate_role_level(role_level)
	if all_outlets is not None:
		ua_doc.all_outlets = _parse_flag(all_outlets, "Akses semua outlet")
	if ua_doc.all_outlets and ua_doc.role_level != ROLE_ADMIN:
		frappe.throw("Akses semua outlet hanya diizinkan untuk POS 2 Admin.", frappe.ValidationError)
	if outlets is not None:
		clean_outlets = _parse_and_validate_outlets(outlets)
		ua_doc.set("outlets", [{"outlet": code} for code in clean_outlets])
	if not ua_doc.all_outlets and not ua_doc.outlets:
		frappe.throw("Minimal satu outlet wajib dipilih.", frappe.ValidationError)
	clean_full_name = require_str(full_name, "Nama lengkap") if full_name is not None else None
	active_flag = None
	if is_active is not None:
		active_flag = _parse_flag(is_active, "Status aktif")
		if (
			not access["is_system_manager"]
			and canonical_user.lower() == frappe.session.user.lower()
			and active_flag == 0
		):
			frappe.throw("Anda tidak dapat menonaktifkan akun Anda sendiri.", frappe.PermissionError)
		ua_doc.is_active = active_flag

	validate_user_access_actor(ua_doc)
	ua_doc.save()

	if clean_full_name is not None:
		user_doc = frappe.get_doc("User", canonical_user)
		user_doc.first_name = clean_full_name
		user_doc.middle_name = ""
		user_doc.last_name = ""
		user_doc.save(ignore_permissions=True)

	if active_flag == 0:
		# Disable User before clear_sessions commits so logins cannot race past revocation.
		if _is_pure_pos2_website_user(canonical_user):
			frappe.db.set_value("User", canonical_user, "enabled", 0, update_modified=False)
		clear_sessions(user=canonical_user, force=True)
	elif active_flag == 1 and _is_pure_pos2_website_user(canonical_user):
		if not cint(frappe.db.get_value("User", canonical_user, "enabled")):
			frappe.db.set_value("User", canonical_user, "enabled", 1, update_modified=False)

	user_row = _fetch_user_summaries([canonical_user]).get(canonical_user)
	sys_mgr_users = _fetch_system_manager_users([canonical_user])
	current_outlets = [row.outlet for row in (ua_doc.outlets or []) if row.outlet]
	return _format_user_summary(
		ua_doc,
		user_row,
		current_outlets,
		is_system_manager=canonical_user in sys_mgr_users,
	)


@frappe.whitelist(methods=["POST"])
def reset_user_password(user: str, new_password: str) -> dict:
	try:
		access = _require_min_role(ROLE_ADMIN)
		clean_user = require_str(user, "Pengguna")
		precheck_user = frappe.db.get_value("User", clean_user, "name") or clean_user
		_block_protected_target(access, precheck_user)
		if not frappe.db.exists("POS 2 User Access", clean_user):
			frappe.throw(f"Akses pengguna POS 2 '{clean_user}' tidak ditemukan.", frappe.DoesNotExistError)
		ua_doc = frappe.get_doc("POS 2 User Access", clean_user)
		canonical_user = ua_doc.user
		_block_protected_target(access, canonical_user)
		validate_user_access_actor(ua_doc)
		_validate_password(new_password)
		update_password(canonical_user, new_password)
		clear_sessions(user=canonical_user, force=True)
		return {"ok": True, "user": canonical_user}
	finally:
		frappe.local.form_dict.pop("new_password", None)


@frappe.whitelist(methods=["GET", "POST"])
def get_site_settings() -> dict:
	require_global_admin()
	settings = frappe.get_single("POS 2 Settings")
	return _serialize_site_settings(settings)


@frappe.whitelist(methods=["POST"])
def update_site_settings(data: dict | str) -> dict:
	require_global_admin()
	payload = parse_dict_arg(data, "Pengaturan situs")
	settings = frappe.get_single("POS 2 Settings")
	if "app_name" in payload:
		settings.app_name = require_str(payload["app_name"], "Nama aplikasi")
	if "app_logo" in payload:
		logo_url = optional_str(payload["app_logo"], "Logo aplikasi") or ""
		if logo_url and not logo_url.startswith(_ALLOWED_SITE_LOGO_PREFIXES):
			frappe.throw(
				"URL logo aplikasi harus diawali /files/, /assets/, https://, atau http://.",
				frappe.ValidationError,
			)
		settings.app_logo = logo_url
	if "default_receipt_footer" in payload:
		settings.default_receipt_footer = (
			optional_str(payload["default_receipt_footer"], "Footer struk default") or ""
		)
	if "min_supported_apk_version_code" in payload:
		version_code = _parse_optional_int(
			payload["min_supported_apk_version_code"],
			"Versi minimum APK",
			default=1,
		)
		if version_code < 1:
			frappe.throw("Versi minimum APK harus minimal 1.", frappe.ValidationError)
		settings.min_supported_apk_version_code = version_code
	settings.save()
	return _serialize_site_settings(settings)


@frappe.whitelist(methods=["POST"])
def upload_site_logo() -> dict:
	require_global_admin()
	request = getattr(frappe, "request", None)
	upload = request.files.get("file") if request and getattr(request, "files", None) else None
	if upload is None:
		frappe.throw("File logo wajib dikirim pada field 'file'.", frappe.ValidationError)
	content = upload.read(MAX_UPLOAD_BYTES + 1)
	saved = save_public_site_logo(upload.filename or "", content)
	settings = frappe.get_single("POS 2 Settings")
	settings.app_logo = saved["file_url"]
	settings.save()
	return saved


def _require_min_role(min_role: str) -> dict:
	access = get_user_access()
	if not access or ROLE_RANK[access["role_level"]] < ROLE_RANK[min_role]:
		frappe.throw("Role Anda tidak mencukupi untuk aksi ini.", frappe.PermissionError)
	return access


def _get_existing_outlet(outlet_code: str):
	if not frappe.db.exists("POS 2 Outlet", outlet_code):
		frappe.throw(f"Outlet '{outlet_code}' tidak ditemukan.", frappe.DoesNotExistError)
	return frappe.get_doc("POS 2 Outlet", outlet_code)


def _require_training_outlet(outlet: str) -> str:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	row = frappe.db.get_value(
		"POS 2 Outlet", clean_outlet, ["name", "is_training"], as_dict=True
	)
	if not row:
		frappe.throw(f"Outlet '{clean_outlet}' tidak ditemukan.", frappe.DoesNotExistError)
	if cint(row.is_training or 0) != 1:
		frappe.throw(
			"Aksi seed/reset hanya diizinkan pada outlet mode training.",
			frappe.PermissionError,
		)
	return row.name


def _assert_outlet_update_keys(payload: dict, *, is_admin: bool, is_global: bool) -> None:
	if not is_admin:
		for key in payload:
			if key in GLOBAL_ONLY_OUTLET_FIELDS or key in HQ_MUTABLE_KEYS or str(key).startswith("hq_"):
				frappe.throw(
					"Manager tidak memiliki izin untuk mengubah pengaturan HQ atau status outlet.",
					frappe.PermissionError,
				)
	elif not is_global:
		if GLOBAL_ONLY_OUTLET_FIELDS & set(payload.keys()):
			frappe.throw(
				"Hanya Admin global POS 2 yang dapat mengubah status training atau aktif outlet.",
				frappe.PermissionError,
			)


def _apply_outlet_operational_fields(doc, outlet_code: str, payload: dict) -> None:
	if doc.is_new() or "outlet_name" in payload:
		doc.outlet_name = require_str(payload.get("outlet_name"), "Nama outlet")
	for fieldname, label in OUTLET_TEXT_FIELDS:
		if fieldname in payload:
			doc.set(fieldname, optional_str(payload[fieldname], label) or "")
	if "receipt_paper_width" in payload:
		doc.receipt_paper_width = require_str(payload["receipt_paper_width"], "Lebar kertas struk")
	if "rounding_step" in payload:
		doc.rounding_step = _parse_rounding_step(payload["rounding_step"])
	for fieldname, label in OUTLET_FLAG_FIELDS:
		if fieldname in payload:
			doc.set(fieldname, _parse_flag(payload[fieldname], label))
	for fieldname, label in OUTLET_PCT_FIELDS:
		if fieldname in payload:
			doc.set(fieldname, _parse_float(payload[fieldname], label))
	if "logo" in payload:
		doc.logo = validate_outlet_media_url(outlet_code, payload["logo"], "Logo outlet")


def _apply_outlet_global_fields(doc, payload: dict) -> None:
	for fieldname, label in (("is_training", "Mode training"), ("is_active", "Status aktif")):
		if fieldname in payload:
			doc.set(fieldname, _parse_flag(payload[fieldname], label))


def _apply_outlet_hq_fields(doc, payload: dict) -> tuple[bool, bool]:
	if "hq_bridge_mode" in payload:
		doc.hq_bridge_mode = require_str(payload["hq_bridge_mode"], "Mode HQ Bridge")
	if "hq_base_url" in payload:
		doc.hq_base_url = optional_str(payload["hq_base_url"], "HQ Base URL") or ""
	if "hq_customer_name" in payload:
		doc.hq_customer_name = optional_str(payload["hq_customer_name"], "HQ Customer Name") or ""
	if "hq_auto_submit_so" in payload:
		doc.hq_auto_submit_so = _parse_flag(payload["hq_auto_submit_so"], "HQ Auto Submit SO")
	if "hq_item_groups" in payload:
		doc.hq_item_groups = optional_str(payload["hq_item_groups"], "Filter Item Group HQ") or ""
	if "hq_price_list" in payload:
		doc.hq_price_list = optional_str(payload["hq_price_list"], "Price List HQ") or ""

	clear_creds = (
		bool(_parse_flag(payload["clear_hq_credentials"], "Hapus kredensial HQ"))
		if "clear_hq_credentials" in payload
		else False
	)
	if clear_creds:
		doc.hq_api_key = ""
		doc.hq_api_secret = ""

	clear_webhook = (
		bool(_parse_flag(payload["clear_hq_webhook_secret"], "Hapus secret webhook HQ"))
		if "clear_hq_webhook_secret" in payload
		else False
	)
	if clear_webhook:
		doc.hq_webhook_secret = ""

	new_api_key = _optional_non_empty_secret(payload, "hq_api_key", "HQ API Key")
	if new_api_key is not None:
		doc.hq_api_key = new_api_key

	new_api_secret = _optional_non_empty_secret(payload, "hq_api_secret", "HQ API Secret")
	if new_api_secret is not None:
		doc.hq_api_secret = new_api_secret

	new_webhook_secret = _optional_non_empty_secret(payload, "hq_webhook_secret", "HQ Webhook Secret")
	if new_webhook_secret is not None:
		doc.hq_webhook_secret = new_webhook_secret

	return (clear_creds and new_api_secret is None), (clear_webhook and new_webhook_secret is None)


def _optional_non_empty_secret(payload: dict, key: str, label: str) -> str | None:
	if key not in payload or payload[key] is None:
		return None
	value = payload[key]
	if not isinstance(value, str):
		frappe.throw(f"{label} harus berupa teks.", frappe.ValidationError)
	cleaned = value.strip()
	return cleaned or None


def _fetch_outlet_names_with_hq_secret(outlet_names: list[str], fieldname: str = "hq_api_secret") -> set[str]:
	auth = frappe.qb.DocType("__Auth")
	rows = (
		frappe.qb.from_(auth)
		.select(auth.name)
		.where(
			(auth.doctype == "POS 2 Outlet")
			& (auth.fieldname == fieldname)
			& (auth.name.isin(outlet_names))
			& (auth.encrypted == 1)
			& (auth.password.isnotnull())
			& (auth.password != "")
		)
		.run(pluck=True)
	)
	return set(rows)


def _serialize_outlet_row(
	row,
	*,
	include_hq: bool,
	has_hq_secret: bool,
	has_hq_webhook_secret: bool = False,
) -> dict:
	data = {field: row.get(field) for field in OUTLET_OPERATIONAL_READ_FIELDS}
	if include_hq:
		for field in OUTLET_HQ_READ_FIELDS:
			data[field] = row.get(field)
		data["has_hq_api_key"] = bool((row.get("hq_api_key") or "").strip())
		data["has_hq_api_secret"] = bool(has_hq_secret)
		data["has_hq_webhook_secret"] = bool(has_hq_webhook_secret)
	return data


def _serialize_outlet_doc(doc, *, include_hq: bool) -> dict:
	has_secret = (
		bool(doc.get_password("hq_api_secret", raise_exception=False))
		if include_hq and not doc.is_new()
		else False
	)
	has_webhook_secret = (
		bool(doc.get_password("hq_webhook_secret", raise_exception=False))
		if include_hq and not doc.is_new()
		else False
	)
	return _serialize_outlet_row(
		doc,
		include_hq=include_hq,
		has_hq_secret=has_secret,
		has_hq_webhook_secret=has_webhook_secret,
	)


def _resolve_linked_outlet_map() -> dict:
	rows = frappe.get_all(
		"POS 2 Outlet",
		filters={"hq_customer_name": ["!=", ""]},
		fields=["name", "outlet_code", "outlet_name", "is_active", "is_training", "hq_bridge_mode", "hq_customer_name"],
		order_by="is_active desc, is_training asc, name asc",
		limit=0,
	)
	mapping: dict = {}
	for row in rows:
		key = (row.hq_customer_name or "").strip()
		if key and key not in mapping:
			mapping[key] = row
	return mapping


def _matches_frc_item_search(cust: dict, linked, needle: str) -> bool:
	parts = [
		cust.get("name") or "",
		cust.get("customer_name") or "",
		cust.get("territory") or "",
	]
	if linked is not None:
		parts.extend([linked.name or "", linked.outlet_code or "", linked.outlet_name or ""])
	return needle in " ".join(parts).lower()


def _copy_simple_masters(
	doctype: str,
	src: str,
	dst: str,
	key_field: str,
	extra_fields: tuple[str, ...],
	stat_key: str,
	copied: dict[str, int],
	skipped: dict[str, int],
) -> dict[str, str]:
	existing = {
		_norm_key(row[key_field]): row["name"]
		for row in frappe.get_all(doctype, filters={"outlet": dst}, fields=["name", key_field], limit=0)
	}
	src_rows = frappe.get_all(
		doctype,
		filters={"outlet": src},
		fields=["name", key_field, *extra_fields],
		order_by="creation asc, name asc",
		limit=0,
	)
	mapping: dict[str, str] = {}
	copied[stat_key] = 0
	skipped[stat_key] = 0
	for row in src_rows:
		key_val = row[key_field]
		key_lookup = _norm_key(key_val)
		if key_lookup in existing:
			mapping[_norm_key(row["name"])] = existing[key_lookup]
			skipped[stat_key] += 1
			continue
		payload = {"doctype": doctype, "outlet": dst, key_field: key_val}
		for fieldname in extra_fields:
			payload[fieldname] = row[fieldname]
		new_doc = frappe.get_doc(payload).insert()
		existing[key_lookup] = new_doc.name
		mapping[_norm_key(row["name"])] = new_doc.name
		copied[stat_key] += 1
	return mapping


def _copy_products(
	src: str,
	dst: str,
	category_map: dict[str, str],
	unit_map: dict[str, str],
	copied: dict[str, int],
	skipped: dict[str, int],
	cloned_paths: list[Path],
) -> dict[str, str]:
	dst_rows = frappe.get_all(
		"POS 2 Product", filters={"outlet": dst}, fields=["name", "product_name", "sku"], limit=0
	)
	by_name = {_norm_key(row.product_name): row.name for row in dst_rows}
	by_sku = {_norm_key(row.sku): row.name for row in dst_rows if (row.sku or "").strip()}
	src_rows = frappe.get_all(
		"POS 2 Product",
		filters={"outlet": src},
		fields=[
			"name",
			"product_name",
			"sku",
			"barcode",
			"category",
			"unit",
			"price",
			"hpp",
			"track_stock",
			"show_in_pos",
			"hq_item_code",
			"image",
			"description",
			"sort_order",
			"is_active",
		],
		order_by="sort_order asc, product_name asc",
		limit=0,
	)
	mapping: dict[str, str] = {}
	copied["products"] = 0
	skipped["products"] = 0
	for row in src_rows:
		name_key = _norm_key(row.product_name)
		clean_sku = (row.sku or "").strip() or None
		sku_key = _norm_key(clean_sku) if clean_sku else ""
		if name_key in by_name:
			mapping[_norm_key(row.name)] = by_name[name_key]
			skipped["products"] += 1
			continue
		if sku_key and sku_key in by_sku:
			mapping[_norm_key(row.name)] = by_sku[sku_key]
			skipped["products"] += 1
			continue
		new_doc = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": dst,
				"product_name": row.product_name,
				"sku": clean_sku,
				"barcode": row.barcode,
				"category": category_map.get(_norm_key(row.category)) if row.category else None,
				"unit": unit_map.get(_norm_key(row.unit)) if row.unit else None,
				"price": row.price,
				"hpp": row.hpp,
				"track_stock": row.track_stock,
				"show_in_pos": cint(row.show_in_pos),
				"current_stock": 0,
				"hq_item_code": row.hq_item_code,
				"image": None,
				"description": row.description,
				"sort_order": row.sort_order,
				"is_active": row.is_active,
			}
		).insert()
		if row.image:
			_clone_and_attach_image(
				row.image, src, dst, "POS 2 Product", new_doc.name, cloned_paths
			)
		by_name[name_key] = new_doc.name
		if sku_key:
			by_sku[sku_key] = new_doc.name
		mapping[_norm_key(row.name)] = new_doc.name
		copied["products"] += 1
	return mapping


def _copy_packages(
	src: str,
	dst: str,
	category_map: dict[str, str],
	prod_map: dict[str, str],
	copied: dict[str, int],
	skipped: dict[str, int],
	cloned_paths: list[Path],
) -> None:
	dst_names = {
		_norm_key(name)
		for name in frappe.get_all("POS 2 Package", filters={"outlet": dst}, pluck="package_name", limit=0)
	}
	src_rows = frappe.get_all(
		"POS 2 Package",
		filters={"outlet": src},
		fields=[
			"name",
			"package_name",
			"category",
			"base_price",
			"image",
			"description",
			"valid_from",
			"valid_upto",
			"is_active",
		],
		order_by="package_name asc, name asc",
		limit=0,
	)
	copied["packages"] = 0
	skipped["packages"] = 0
	if not src_rows:
		return

	parents = [row.name for row in src_rows]
	children = {
		key: _fetch_package_children(doctype, fields, key, parents)
		for key, doctype, fields in _PACKAGE_CHILD_SPECS
	}
	for row in src_rows:
		pkg_key = _norm_key(row.package_name)
		if pkg_key in dst_names:
			skipped["packages"] += 1
			continue
		items = children["items"].get(row.name, [])
		groups = children["groups"].get(row.name, [])
		options = children["options"].get(row.name, [])
		if any(_norm_key(r["product"]) not in prod_map for r in items) or any(
			_norm_key(r["product"]) not in prod_map for r in options
		):
			skipped["packages"] += 1
			continue
		new_doc = frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": dst,
				"package_name": row.package_name,
				"category": category_map.get(_norm_key(row.category)) if row.category else None,
				"base_price": row.base_price,
				"image": None,
				"description": row.description,
				"valid_from": row.valid_from,
				"valid_upto": row.valid_upto,
				"is_active": row.is_active,
				"items": [{"product": prod_map[_norm_key(r["product"])], "qty": r["qty"]} for r in items],
				"groups": [
					{
						"group_title": r["group_title"],
						"min_select": r["min_select"],
						"max_select": r["max_select"],
						"sort_order": r["sort_order"],
					}
					for r in groups
				],
				"options": [
					{
						"group_title": r["group_title"],
						"product": prod_map[_norm_key(r["product"])],
						"extra_price": r["extra_price"],
					}
					for r in options
				],
			}
		).insert()
		if row.image:
			_clone_and_attach_image(
				row.image, src, dst, "POS 2 Package", new_doc.name, cloned_paths
			)
		dst_names.add(pkg_key)
		copied["packages"] += 1


def _copy_payment_methods(src: str, dst: str, copied: dict[str, int], skipped: dict[str, int]) -> None:
	dst_names = {
		_norm_key(name)
		for name in frappe.get_all(
			"POS 2 Payment Method", filters={"outlet": dst}, pluck="method_name", limit=0
		)
	}
	has_default = bool(
		frappe.db.exists("POS 2 Payment Method", {"outlet": dst, "is_active": 1, "is_default": 1})
	)
	src_rows = frappe.get_all(
		"POS 2 Payment Method",
		filters={"outlet": src},
		fields=["method_name", "payment_category", "is_default", "icon", "sort_order", "is_active"],
		order_by="sort_order asc, method_name asc",
		limit=0,
	)
	copied["payment_methods"] = 0
	skipped["payment_methods"] = 0
	for row in src_rows:
		method_key = _norm_key(row.method_name)
		if method_key in dst_names:
			skipped["payment_methods"] += 1
			continue
		is_default = 1 if (row.is_default and row.is_active and not has_default) else 0
		frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": dst,
				"method_name": row.method_name,
				"payment_category": row.payment_category,
				"is_default": is_default,
				"icon": row.icon,
				"sort_order": row.sort_order,
				"is_active": row.is_active,
			}
		).insert()
		if is_default:
			has_default = True
		dst_names.add(method_key)
		copied["payment_methods"] += 1


def _copy_promos(
	src: str,
	dst: str,
	category_map: dict[str, str],
	prod_map: dict[str, str],
	copied: dict[str, int],
	skipped: dict[str, int],
) -> None:
	dst_names = {
		_norm_key(name)
		for name in frappe.get_all("POS 2 Promo", filters={"outlet": dst}, pluck="promo_name", limit=0)
	}
	src_rows = frappe.get_all(
		"POS 2 Promo",
		filters={"outlet": src},
		fields=[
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
		],
		order_by="promo_name asc, name asc",
		limit=0,
	)
	copied["promos"] = 0
	skipped["promos"] = 0
	for row in src_rows:
		promo_key = _norm_key(row.promo_name)
		if promo_key in dst_names:
			skipped["promos"] += 1
			continue
		target_category = None
		target_product = None
		if row.scope == "Category":
			target_category = category_map.get(_norm_key(row.target_category))
			if not target_category:
				skipped["promos"] += 1
				continue
		elif row.scope == "Product":
			target_product = prod_map.get(_norm_key(row.target_product))
			if not target_product:
				skipped["promos"] += 1
				continue
		frappe.get_doc(
			{
				"doctype": "POS 2 Promo",
				"outlet": dst,
				"promo_name": row.promo_name,
				"discount_type": row.discount_type,
				"discount_value": row.discount_value,
				"max_discount_amount": row.max_discount_amount,
				"scope": row.scope,
				"target_category": target_category,
				"target_product": target_product,
				"min_order_amount": row.min_order_amount,
				"auto_apply": row.auto_apply,
				"valid_from": row.valid_from,
				"valid_upto": row.valid_upto,
				"is_active": row.is_active,
			}
		).insert()
		dst_names.add(promo_key)
		copied["promos"] += 1


def _clone_and_attach_image(
	source_url: str,
	src_outlet: str,
	dst_outlet: str,
	doctype: str,
	docname: str,
	cloned_paths: list[Path],
) -> None:
	cloned_url = clone_private_file_for_outlet(
		source_url, dst_outlet, doctype, docname, source_outlet=src_outlet
	)
	if not cloned_url:
		return
	filename = cloned_url.removeprefix("/private/files/")
	cloned_paths.append(Path(frappe.get_site_path("private", "files", filename)))
	frappe.db.set_value(doctype, docname, "image", cloned_url, update_modified=False)


def _cleanup_paths(paths: list[Path]) -> None:
	for path in paths:
		if path.exists() or path.is_symlink():
			path.unlink()


def _seed_units(outlet: str, created: dict[str, int], skipped: dict[str, int]) -> dict[str, str]:
	existing = {
		row.unit_name: row.name
		for row in frappe.get_all("POS 2 Unit", filters={"outlet": outlet}, fields=["name", "unit_name"], limit=0)
	}
	created["units"] = 0
	skipped["units"] = 0
	for unit_name, sort_order in _TRAINING_UNITS:
		if unit_name in existing:
			skipped["units"] += 1
			continue
		doc = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": outlet, "unit_name": unit_name, "sort_order": sort_order}
		).insert()
		existing[unit_name] = doc.name
		created["units"] += 1
	return existing


def _seed_categories(outlet: str, created: dict[str, int], skipped: dict[str, int]) -> dict[str, str]:
	existing = {
		row.category_name: row.name
		for row in frappe.get_all(
			"POS 2 Category", filters={"outlet": outlet}, fields=["name", "category_name"], limit=0
		)
	}
	created["categories"] = 0
	skipped["categories"] = 0
	for cat_name, color, icon, sort_order in _TRAINING_CATEGORIES:
		if cat_name in existing:
			skipped["categories"] += 1
			continue
		doc = frappe.get_doc(
			{
				"doctype": "POS 2 Category",
				"outlet": outlet,
				"category_name": cat_name,
				"color": color,
				"icon": icon,
				"sort_order": sort_order,
			}
		).insert()
		existing[cat_name] = doc.name
		created["categories"] += 1
	return existing


def _seed_products(
	outlet: str,
	unit_map: dict[str, str],
	cat_map: dict[str, str],
	created: dict[str, int],
	skipped: dict[str, int],
) -> dict[str, str]:
	rows = frappe.get_all(
		"POS 2 Product", filters={"outlet": outlet}, fields=["name", "product_name", "sku"], limit=0
	)
	by_name = {row.product_name: row.name for row in rows}
	by_sku = {row.sku.strip(): row.name for row in rows if (row.sku or "").strip()}
	created["products"] = 0
	skipped["products"] = 0
	for product_name, sku, cat_name, unit_name, price, hpp, track_stock, sort_order in _TRAINING_PRODUCTS:
		if product_name in by_name or sku in by_sku:
			skipped["products"] += 1
			continue
		doc = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": outlet,
				"product_name": product_name,
				"sku": sku,
				"category": cat_map.get(cat_name),
				"unit": unit_map.get(unit_name),
				"price": price,
				"hpp": hpp,
				"track_stock": track_stock,
				"sort_order": sort_order,
			}
		).insert()
		if track_stock:
			frappe.db.set_value("POS 2 Product", doc.name, "current_stock", 50, update_modified=False)
		by_name[product_name] = doc.name
		by_sku[sku] = doc.name
		created["products"] += 1
	return by_name


def _seed_packages(
	outlet: str,
	cat_map: dict[str, str],
	prod_map: dict[str, str],
	created: dict[str, int],
	skipped: dict[str, int],
) -> None:
	existing = set(
		frappe.get_all("POS 2 Package", filters={"outlet": outlet}, pluck="package_name", limit=0)
	)
	created["packages"] = 0
	skipped["packages"] = 0
	for pkg_name, cat_name, base_price, components in _TRAINING_PACKAGES:
		if pkg_name in existing or any(name not in prod_map for name, _ in components):
			skipped["packages"] += 1
			continue
		frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": outlet,
				"package_name": pkg_name,
				"category": cat_map.get(cat_name),
				"base_price": base_price,
				"items": [{"product": prod_map[name], "qty": qty} for name, qty in components],
			}
		).insert()
		existing.add(pkg_name)
		created["packages"] += 1


def _seed_payment_methods(outlet: str, created: dict[str, int], skipped: dict[str, int]) -> None:
	existing = set(
		frappe.get_all("POS 2 Payment Method", filters={"outlet": outlet}, pluck="method_name", limit=0)
	)
	has_default = bool(
		frappe.db.exists("POS 2 Payment Method", {"outlet": outlet, "is_active": 1, "is_default": 1})
	)
	created["payment_methods"] = 0
	skipped["payment_methods"] = 0
	for method_name, category, want_default, icon, sort_order in _TRAINING_PAYMENTS:
		if method_name in existing:
			skipped["payment_methods"] += 1
			continue
		is_default = 1 if (want_default and not has_default) else 0
		frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": outlet,
				"method_name": method_name,
				"payment_category": category,
				"is_default": is_default,
				"icon": icon,
				"sort_order": sort_order,
			}
		).insert()
		if is_default:
			has_default = True
		existing.add(method_name)
		created["payment_methods"] += 1


def _seed_named_doc(
	doctype: str,
	outlet: str,
	key_field: str,
	key_value: str,
	extra: dict,
	stat_key: str,
	created: dict[str, int],
	skipped: dict[str, int],
) -> None:
	created.setdefault(stat_key, 0)
	skipped.setdefault(stat_key, 0)
	if frappe.db.exists(doctype, {"outlet": outlet, key_field: key_value}):
		skipped[stat_key] += 1
		return
	frappe.get_doc({"doctype": doctype, "outlet": outlet, key_field: key_value, **extra}).insert()
	created[stat_key] += 1


def _delete_outlet_docs(doctype: str, outlet: str, extra_filters: dict | None = None) -> int:
	filters = {"outlet": outlet, **(extra_filters or {})}
	names = frappe.get_all(doctype, filters=filters, pluck="name", limit=0)
	for name in names:
		frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)
	return len(names)


def _collect_outlet_private_file_names(
	outlet: str,
	*,
	include_outlet: bool = True,
	doctypes: tuple[str, ...] = (*CATALOG_MEDIA_DOCTYPES, *TRANSACTION_PROOF_DOCTYPES),
) -> list[str]:
	names: set[str] = set()
	if include_outlet:
		names.update(
			frappe.get_all(
				"File",
				filters={"is_private": 1, "attached_to_doctype": "POS 2 Outlet", "attached_to_name": outlet},
				pluck="name",
				limit=0,
			)
		)
	for doctype in doctypes:
		if not frappe.db.table_exists(doctype):
			continue
		doc_names = frappe.get_all(doctype, filters={"outlet": outlet}, pluck="name", limit=0)
		if not doc_names:
			continue
		names.update(
			frappe.get_all(
				"File",
				filters={
					"is_private": 1,
					"attached_to_doctype": doctype,
					"attached_to_name": ["in", doc_names],
				},
				pluck="name",
				limit=0,
			)
		)
	return sorted(names)


def _fetch_user_access_outlets(parent_names: list[str]) -> dict[str, list[str]]:
	rows = frappe.get_all(
		"POS 2 User Access Outlet",
		filters={
			"parent": ["in", parent_names],
			"parenttype": "POS 2 User Access",
			"parentfield": "outlets",
		},
		fields=["parent", "outlet"],
		order_by="parent asc, idx asc",
		limit=0,
	)
	grouped: dict[str, list[str]] = {}
	for row in rows:
		if row.outlet:
			grouped.setdefault(row.parent, []).append(row.outlet)
	return grouped


def _fetch_user_summaries(user_names: list[str]) -> dict[str, dict]:
	rows = frappe.get_all(
		"User",
		filters={"name": ["in", user_names]},
		fields=["name", "full_name", "email", "enabled"],
		limit=0,
	)
	return {row.name: row for row in rows}


def _fetch_system_manager_users(user_names: list[str]) -> set[str]:
	if not user_names:
		return set()
	rows = frappe.get_all(
		"Has Role",
		filters={
			"parent": ["in", user_names],
			"parenttype": "User",
			"role": "System Manager",
		},
		pluck="parent",
		limit=0,
	)
	return set(rows)


def _format_user_summary(
	ua_row,
	user_row,
	outlets: list[str],
	*,
	is_system_manager: bool = False,
) -> dict:
	user_name = ua_row.get("user") if hasattr(ua_row, "get") else ua_row.user
	return {
		"user": user_name,
		"full_name": (user_row.full_name if user_row else user_name) or user_name,
		"email": (user_row.email if user_row else user_name) or user_name,
		"enabled": bool(cint(user_row.enabled)) if user_row else False,
		"role_level": ua_row.role_level,
		"all_outlets": bool(cint(ua_row.all_outlets)),
		"outlets": list(dict.fromkeys(outlets)),
		"is_active": bool(cint(ua_row.is_active)),
		"is_self": user_name == frappe.session.user,
		"is_system_manager": bool(is_system_manager or str(user_name).lower() == "administrator"),
	}


def _norm_key(value: str | None) -> str:
	return (value or "").strip().casefold()


def _validate_password(password) -> None:
	if not isinstance(password, str) or not password.strip() or len(password) < MIN_PASSWORD_LEN:
		frappe.throw(
			f"Kata sandi minimal {MIN_PASSWORD_LEN} karakter dan tidak boleh hanya spasi.",
			frappe.ValidationError,
		)


def _validate_role_level(role_level) -> str:
	clean_role = require_str(role_level, "Role")
	if clean_role not in ALL_ROLES:
		frappe.throw(f"Role tidak valid: {clean_role}.", frappe.ValidationError)
	return clean_role


def _normalize_user_outlets(role_level: str, all_outlets_flag: int, raw_outlets) -> list[str]:
	if all_outlets_flag:
		if role_level != ROLE_ADMIN:
			frappe.throw("Akses semua outlet hanya diizinkan untuk POS 2 Admin.", frappe.ValidationError)
		return []
	clean_outlets = _parse_and_validate_outlets(raw_outlets)
	if not clean_outlets:
		frappe.throw("Minimal satu outlet wajib dipilih.", frappe.ValidationError)
	return clean_outlets


def _parse_and_validate_outlets(raw_outlets) -> list[str]:
	if raw_outlets is None:
		return []
	items = parse_list_arg(raw_outlets, "Daftar outlet")
	unique = list(dict.fromkeys(normalize_code(require_str(item, "Outlet")) for item in items))
	if unique:
		existing = set(
			frappe.get_all("POS 2 Outlet", filters={"name": ["in", unique]}, pluck="name", limit=0)
		)
		missing = [code for code in unique if code not in existing]
		if missing:
			frappe.throw(f"Outlet tidak ditemukan: {', '.join(missing)}.", frappe.ValidationError)
	return unique


def _parse_rounding_step(value) -> str:
	if isinstance(value, bool) or not isinstance(value, (int, str)):
		frappe.throw(
			"Langkah pembulatan harus salah satu dari: 0, 100, 500, 1000.",
			frappe.ValidationError,
		)
	cleaned = str(value).strip()
	if cleaned not in VALID_ROUNDING_STEPS:
		frappe.throw(
			"Langkah pembulatan harus salah satu dari: 0, 100, 500, 1000.",
			frappe.ValidationError,
		)
	return cleaned


def _block_protected_target(access: dict, target_user: str) -> None:
	target_lower = target_user.lower()
	if not access["is_global_admin"] and target_lower == frappe.session.user.lower():
		frappe.throw("Anda tidak dapat mengubah akun Anda sendiri.", frappe.PermissionError)
	if not access["is_system_manager"] and (
		target_lower == "administrator" or "System Manager" in frappe.get_roles(target_user)
	):
		frappe.throw("Anda tidak memiliki izin untuk mengubah akun ini.", frappe.PermissionError)


def _is_pure_pos2_website_user(user_name: str) -> bool:
	if user_name in ("Administrator", "Guest"):
		return False
	if frappe.db.get_value("User", user_name, "user_type") != "Website User":
		return False
	# Inspect persisted Has Role rows because frappe.get_roles() injects implicit roles.
	roles = set(
		frappe.get_all("Has Role", filters={"parent": user_name, "parenttype": "User"}, pluck="role")
	)
	return not (roles - _EXCLUDED_COEXISTENCE_ROLES)


def _serialize_site_settings(settings) -> dict:
	return {field: settings.get(field) for field in SITE_SETTINGS_FIELDS}
