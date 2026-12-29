import frappe
from frappe import _
from frappe.utils import cint
from frappe.utils.password import remove_encrypted_password

from ropi_pos_2 import hq_bridge
from ropi_pos_2.api.common import (
	MAX_UPLOAD_BYTES,
	optional_str,
	parse_dict_arg,
	parse_flag,
	parse_float,
	parse_list_arg,
	parse_optional_int,
	reattach_outlet_file,
	require_str,
	save_public_site_logo,
	validate_outlet_media_url,
)
from ropi_pos_2.frc_sync import (
	derive_frc_outlet_code,
	fetch_frc_customers,
	get_frc_customer,
	has_erpnext_customer_doctype,
	is_frc_customer_name,
)
from ropi_pos_2.naming_policy import (
	get_all_naming_rules,
	normalize_naming_rule,
	normalize_naming_series_rows,
	preview_naming_rule,
)
from ropi_pos_2.outlet_seeding import (
	_copy_packages,
	duplicate_catalog,
	seed_training_outlet,
)
from ropi_pos_2.provisioning import (
	provision_new_pos2_user,
	reset_pos2_user_password,
	update_pos2_user,
	validate_settings_logo,
)
from ropi_pos_2.access_policy import (
	has_capability,
	list_manageable_role_profiles,
	require_capability,
	require_global_admin,
)
from ropi_pos_2.shift_slot_policy import (
	fetch_outlet_shift_slots_map,
	load_global_shift_slots,
	normalize_shift_slot_rows,
	serialize_shift_slot_row,
)
from ropi_pos_2.sku_policy import normalize_sku_prefix_rows, serialize_sku_prefix_row
from ropi_pos_2.suppliers import ensure_default_hq_supplier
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
	"enable_shift_slots",
	"enable_blind_closing",
	"enable_inventory",
	"enable_production_bom",
	"enable_supplier_payables",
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
	("enable_shift_slots", "Aktifkan Slot Shift Terjadwal"),
	("enable_blind_closing", "Aktifkan Hitung Buta saat Tutup Shift"),
	("enable_inventory", "Aktifkan Inventory"),
	("enable_production_bom", "Aktifkan Produksi / Resep BOM"),
	("enable_supplier_payables", "Aktifkan Hutang / Tagihan Supplier"),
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
VALID_ROUNDING_STEPS = ("0", "100", "500", "1000")
VALID_FRC_STATUS_FILTERS = ("all", "active", "inactive", "unregistered")


@frappe.whitelist(methods=["GET", "POST"])
def list_outlets(include_inactive: int = 0) -> list:
	access = require_capability(None, "can_manage_outlet_settings")
	show_inactive = bool(parse_flag(include_inactive, "Tampilkan nonaktif"))
	filters: dict = {}
	if not show_inactive:
		filters["is_active"] = 1
	if not access["is_global_admin"]:
		if not access["outlets"]:
			return []
		filters["name"] = ["in", access["outlets"]]

	include_hq = has_capability(access, "can_manage_outlet_settings")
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
	shift_slots_map = fetch_outlet_shift_slots_map([row.name for row in rows]) if rows else {}
	global_shift_slots = load_global_shift_slots()
	return [
		_serialize_outlet_row(
			row,
			include_hq=include_hq,
			has_hq_secret=row.name in secret_names,
			has_hq_webhook_secret=row.name in webhook_secret_names,
			shift_slots=shift_slots_map.get(row.name, []),
			global_shift_slots=global_shift_slots,
		)
		for row in rows
	]


@frappe.whitelist(methods=["GET", "POST"])
def get_outlet(outlet: str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	access = require_capability(clean_outlet, "can_manage_outlet_settings")
	doc = _get_existing_outlet(clean_outlet)
	return _serialize_outlet_doc(doc, include_hq=has_capability(access, "can_manage_outlet_settings"))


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
	access = require_capability(clean_outlet, "can_manage_outlet_settings")
	payload = parse_dict_arg(data, "Data outlet")

	is_global = bool(access["is_global_admin"])
	is_outlet_admin = has_capability(access, "can_manage_outlet_settings")
	_assert_outlet_update_keys(payload, is_admin=is_outlet_admin, is_global=is_global)

	doc = _get_existing_outlet(clean_outlet)
	_apply_outlet_operational_fields(doc, doc.name, payload)
	remove_secret, remove_webhook_secret = _apply_outlet_hq_fields(doc, payload) if is_global else (False, False)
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
	return _serialize_outlet_doc(doc, include_hq=is_outlet_admin)


@frappe.whitelist(methods=["POST"])
def archive_outlet(outlet: str, is_active: int = 0) -> dict:
	require_global_admin()
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	active_flag = parse_flag(is_active, "Status aktif")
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
	want_enabled = bool(parse_flag(enabled, "Status akses FRC"))

	cust = get_frc_customer(clean_customer)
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
	require_capability(None, "can_manage_outlet_settings")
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
	return hq_bridge.check_hq_connection(doc)


@frappe.whitelist(methods=["POST"])
def duplicate_outlet_catalog(
	source_outlet: str,
	target_outlet: str,
	include_suppliers: int = 0,
	include_promos: int = 0,
) -> dict:
	src = normalize_code(require_str(source_outlet, "Outlet sumber"))
	dst = normalize_code(require_str(target_outlet, "Outlet tujuan"))
	require_capability(src, "can_manage_outlet_settings")
	require_capability(dst, "can_manage_outlet_settings")
	if src == dst:
		frappe.throw("Outlet sumber dan outlet tujuan tidak boleh sama.", frappe.ValidationError)
	src = _get_existing_outlet(src).name
	dst = _get_existing_outlet(dst).name

	copy_suppliers = bool(parse_flag(include_suppliers, "Sertakan supplier"))
	copy_promos = bool(parse_flag(include_promos, "Sertakan promo"))
	return duplicate_catalog(
		src,
		dst,
		copy_suppliers=copy_suppliers,
		copy_promos=copy_promos,
		copy_packages_fn=_copy_packages,
	)


@frappe.whitelist(methods=["POST"])
def seed_training_data(outlet: str) -> dict:
	require_global_admin()
	clean_outlet = _require_training_outlet(outlet)
	return seed_training_outlet(clean_outlet)


@frappe.whitelist(methods=["POST"])
def reset_training_data(outlet: str, confirm_outlet_code: str, reset_catalog: int = 0) -> dict:
	require_global_admin()
	clean_outlet = _require_training_outlet(outlet)
	confirm = normalize_code(require_str(confirm_outlet_code, "Kode konfirmasi outlet"))
	if confirm != clean_outlet:
		frappe.throw("Kode konfirmasi outlet tidak cocok.", frappe.ValidationError)
	should_reset_catalog = bool(parse_flag(reset_catalog, "Reset katalog"))

	deleted: dict[str, int] = {}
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
	files_deleted = sum(1 for file_name in file_names if not frappe.db.exists("File", file_name))

	if should_reset_catalog:
		seeded = seed_training_outlet(clean_outlet)

	return {
		"outlet": clean_outlet,
		"deleted": deleted,
		"catalog_reset": should_reset_catalog,
		"files_deleted": files_deleted,
		"seeded": seeded,
	}


@frappe.whitelist(methods=["GET", "POST"])
def list_role_profiles() -> list:
	access = require_capability(None, "can_manage_outlet_users")
	return list_manageable_role_profiles(access)


@frappe.whitelist(methods=["GET", "POST"])
def list_all_role_profiles() -> list:
	require_global_admin()
	return _list_role_profiles_with_counts()


@frappe.whitelist(methods=["POST"])
def save_role_profile(data: dict | str) -> dict:
	require_global_admin()
	payload = parse_dict_arg(data, "Data profil role")
	existing_name = optional_str(payload.get("name"), "Nama profil role")
	if existing_name:
		if not frappe.db.exists("POS 2 Role Profile", existing_name):
			frappe.throw(f"Profil role '{existing_name}' tidak ditemukan.", frappe.DoesNotExistError)
		doc = frappe.get_doc("POS 2 Role Profile", existing_name)
	else:
		role_name = require_str(payload.get("role_name"), "Nama role")
		if frappe.db.exists("POS 2 Role Profile", role_name):
			frappe.throw(f"Nama role '{role_name}' sudah digunakan.", frappe.DuplicateEntryError)
		doc = frappe.get_doc({"doctype": "POS 2 Role Profile", "role_name": role_name})

	if "notes" in payload or "description" in payload:
		raw_notes = payload["notes"] if "notes" in payload else payload.get("description")
		doc.notes = optional_str(raw_notes, "Catatan") or ""
	if "is_cashier_role" in payload:
		doc.is_cashier_role = parse_flag(payload["is_cashier_role"], "Role kasir dasar")
	if "allow_desk_access" in payload:
		doc.allow_desk_access = parse_flag(payload["allow_desk_access"], "Akses Frappe Desk")

	raw_caps = payload.get("capabilities") if isinstance(payload.get("capabilities"), dict) else {}
	from ropi_pos_2.access_policy import CAPABILITY_KEYS, _serialize_role_profile

	for cap in CAPABILITY_KEYS:
		if cap in raw_caps:
			doc.set(cap, parse_flag(raw_caps[cap], cap))
		elif cap in payload:
			doc.set(cap, parse_flag(payload[cap], cap))

	if "all_outlets" in payload:
		doc.all_outlets = parse_flag(payload["all_outlets"], "Akses semua outlet")
	elif cint(doc.can_manage_global_admin):
		doc.all_outlets = 1
	else:
		doc.all_outlets = 0

	doc.save()
	serialized = _serialize_role_profile(doc)
	serialized["assigned_user_count"] = cint(
		frappe.db.count("POS 2 User Access", {"role_profile": doc.name})
	)
	return serialized


@frappe.whitelist(methods=["POST"])
def delete_role_profile(name: str) -> dict:
	require_global_admin()
	clean_name = require_str(name, "Nama profil role")
	if not frappe.db.exists("POS 2 Role Profile", clean_name):
		frappe.throw(f"Profil role '{clean_name}' tidak ditemukan.", frappe.DoesNotExistError)
	frappe.delete_doc("POS 2 Role Profile", clean_name)
	return {"action": "deleted", "name": clean_name}


def _list_role_profiles_with_counts() -> list[dict]:
	if not frappe.db.table_exists("POS 2 Role Profile"):
		return []
	from ropi_pos_2.access_policy import CAPABILITY_KEYS, _serialize_role_profile

	rows = frappe.get_all(
		"POS 2 Role Profile",
		fields=[
			"name",
			"role_name",
			"is_system_default",
			"is_cashier_role",
			"all_outlets",
			"allow_desk_access",
			"notes",
			*CAPABILITY_KEYS,
		],
		order_by="is_system_default desc, role_name asc",
		limit=0,
	)
	counts: dict[str, int] = {}
	if frappe.db.has_column("POS 2 User Access", "role_profile"):
		ua_rows = frappe.get_all(
			"POS 2 User Access",
			filters={"role_profile": ["is", "set"]},
			fields=["role_profile"],
			limit=0,
		)
		for ua in ua_rows:
			key = (ua.role_profile or "").strip()
			if key:
				counts[key] = counts.get(key, 0) + 1
	result = []
	for row in rows:
		serialized = _serialize_role_profile(row)
		serialized["assigned_user_count"] = counts.get(row.name, 0)
		result.append(serialized)
	return result


@frappe.whitelist(methods=["GET", "POST"])
def list_users(outlet: str | None = None, include_inactive: int = 0) -> list:
	require_capability(None, "can_manage_outlet_users")
	show_inactive = bool(parse_flag(include_inactive, "Tampilkan nonaktif"))
	clean_outlet = optional_str(outlet, "Outlet")
	if clean_outlet:
		clean_outlet = normalize_code(clean_outlet)
		require_capability(clean_outlet, "can_manage_outlet_users")

	filters: dict = {} if show_inactive else {"is_active": 1}
	fields = ["name", "user", "role_level", "all_outlets", "is_active"]
	if frappe.db.has_column("POS 2 User Access", "role_profile"):
		fields.append("role_profile")
	rows = frappe.get_list(
		"POS 2 User Access",
		filters=filters,
		fields=fields,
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
	role_level: str | None = None,
	outlets: list | str | None = None,
	all_outlets: int = 0,
	role_profile: str | None = None,
) -> dict:
	return provision_new_pos2_user(
		email=email,
		full_name=full_name,
		password=password,
		role_profile=role_profile,
		role_level=role_level,
		outlets=outlets,
		all_outlets=all_outlets,
	)


@frappe.whitelist(methods=["POST"])
def update_user(
	user: str,
	full_name: str | None = None,
	role_level: str | None = None,
	outlets: list | str | None = None,
	all_outlets: int | None = None,
	is_active: int | None = None,
	role_profile: str | None = None,
	new_password: str | None = None,
	password: str | None = None,
) -> dict:
	effective_password = new_password if new_password is not None else password
	return update_pos2_user(
		user=user,
		full_name=full_name,
		role_level=role_level,
		outlets=outlets,
		all_outlets=all_outlets,
		is_active=is_active,
		role_profile=role_profile,
		new_password=effective_password,
	)


@frappe.whitelist(methods=["POST"])
def reset_user_password(
	user: str,
	new_password: str | None = None,
	password: str | None = None,
) -> dict:
	return reset_pos2_user_password(
		user=user,
		new_password=new_password,
		password=password,
	)


@frappe.whitelist(methods=["GET", "POST"])
def preview_naming_series(
	doc_key: str,
	series_pattern: str,
	sample_outlet: str = "OUT01",
) -> dict:
	require_global_admin()
	clean_outlet = optional_str(sample_outlet, "Outlet contoh") or "OUT01"
	rule = normalize_naming_rule(
		require_str(doc_key, "Dokumen"),
		{"doc_key": doc_key, "series_pattern": require_str(series_pattern, "Format series")},
	)
	return {
		"doc_key": rule["doc_key"],
		"series_pattern": rule["series_pattern"],
		"digits": rule["digits"],
		"preview": preview_naming_rule(rule, sample_outlet=clean_outlet),
	}


@frappe.whitelist(methods=["GET", "POST"])
def get_site_settings() -> dict:
	require_global_admin()
	settings = frappe.get_single("POS 2 Settings")
	return _serialize_site_settings(settings)


@frappe.whitelist(methods=["POST"])
def update_site_settings(
	data: dict | str | None = None,
	naming_series: str | list[dict] | None = None,
) -> dict:
	require_global_admin()
	payload = {} if data is None else parse_dict_arg(data, "Pengaturan situs")
	settings = frappe.get_single("POS 2 Settings")
	if "app_name" in payload:
		settings.app_name = require_str(payload["app_name"], "Nama aplikasi")
	if "app_logo" in payload:
		settings.app_logo = validate_settings_logo(optional_str(payload["app_logo"], "Logo aplikasi"))
	if "default_receipt_footer" in payload:
		settings.default_receipt_footer = (
			optional_str(payload["default_receipt_footer"], "Footer struk default") or ""
		)
	if "min_supported_apk_version_code" in payload:
		version_code = parse_optional_int(
			payload["min_supported_apk_version_code"],
			"Versi minimum APK",
			default=1,
		)
		if version_code < 1:
			frappe.throw("Versi minimum APK harus minimal 1.", frappe.ValidationError)
		settings.min_supported_apk_version_code = version_code
	if "sku_prefixes" in payload:
		raw_prefixes = payload["sku_prefixes"]
		parsed_prefixes = [] if raw_prefixes in (None, "") else parse_list_arg(raw_prefixes, "Daftar Prefix SKU")
		settings.set("sku_prefixes", normalize_sku_prefix_rows(parsed_prefixes))
	if "naming_series" in payload or naming_series is not None:
		raw_series = payload["naming_series"] if "naming_series" in payload else naming_series
		parsed_series = (
			[]
			if raw_series in (None, "")
			else parse_list_arg(raw_series, "Daftar Penomoran Dokumen")
		)
		settings.set("naming_series", normalize_naming_series_rows(parsed_series))
	if "shift_slots" in payload:
		raw_slots = payload["shift_slots"]
		parsed_slots = [] if raw_slots in (None, "") else parse_list_arg(raw_slots, "Daftar Shift Default")
		settings.set("shift_slots", normalize_shift_slot_rows(parsed_slots))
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
					_("Role Anda tidak memiliki izin untuk mengubah pengaturan HQ atau status outlet."),
					frappe.PermissionError,
				)
	elif not is_global:
		for key in payload:
			if key in GLOBAL_ONLY_OUTLET_FIELDS or key in HQ_MUTABLE_KEYS or str(key).startswith("hq_"):
				frappe.throw(
					_(
						"Hanya Admin global POS 2 yang dapat mengubah pengaturan HQ, status training, aktif, atau mode inventory outlet."
					),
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
			doc.set(fieldname, parse_flag(payload[fieldname], label))
	for fieldname, label in OUTLET_PCT_FIELDS:
		if fieldname in payload:
			doc.set(fieldname, parse_float(payload[fieldname], label))
	if "logo" in payload:
		doc.logo = validate_outlet_media_url(outlet_code, payload["logo"], "Logo outlet")
	if "shift_slots" in payload:
		raw_slots = payload["shift_slots"]
		parsed_slots = [] if raw_slots in (None, "") else parse_list_arg(raw_slots, "Daftar Slot Shift")
		doc.set("shift_slots", normalize_shift_slot_rows(parsed_slots))


def _apply_outlet_global_fields(doc, payload: dict) -> None:
	for fieldname, label in (("is_training", "Mode training"), ("is_active", "Status aktif")):
		if fieldname in payload:
			doc.set(fieldname, parse_flag(payload[fieldname], label))


def _apply_outlet_hq_fields(doc, payload: dict) -> tuple[bool, bool]:
	if "hq_bridge_mode" in payload:
		doc.hq_bridge_mode = require_str(payload["hq_bridge_mode"], "Mode HQ Bridge")
	if "hq_base_url" in payload:
		doc.hq_base_url = optional_str(payload["hq_base_url"], "HQ Base URL") or ""
	if "hq_customer_name" in payload:
		doc.hq_customer_name = optional_str(payload["hq_customer_name"], "HQ Customer Name") or ""
	if "hq_auto_submit_so" in payload:
		doc.hq_auto_submit_so = parse_flag(payload["hq_auto_submit_so"], "HQ Auto Submit SO")
	if "hq_item_groups" in payload:
		doc.hq_item_groups = optional_str(payload["hq_item_groups"], "Filter Item Group HQ") or ""
	if "hq_price_list" in payload:
		doc.hq_price_list = optional_str(payload["hq_price_list"], "Price List HQ") or ""

	clear_creds = (
		bool(parse_flag(payload["clear_hq_credentials"], "Hapus kredensial HQ"))
		if "clear_hq_credentials" in payload
		else False
	)
	if clear_creds:
		doc.hq_api_key = ""
		doc.hq_api_secret = ""

	clear_webhook = (
		bool(parse_flag(payload["clear_hq_webhook_secret"], "Hapus secret webhook HQ"))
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
	shift_slots: list[dict] | None = None,
	global_shift_slots: list[dict] | None = None,
) -> dict:
	data = {field: row.get(field) for field in OUTLET_OPERATIONAL_READ_FIELDS}
	if shift_slots is not None:
		data["shift_slots"] = shift_slots
	else:
		data["shift_slots"] = [
			serialize_shift_slot_row(slot)
			for slot in (row.get("shift_slots") or [])
			if (slot.get("slot_name") or "").strip()
		]
	data["global_shift_slots"] = (
		list(global_shift_slots) if global_shift_slots is not None else load_global_shift_slots()
	)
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
	role_profile = ua_row.get("role_profile") if hasattr(ua_row, "get") else getattr(ua_row, "role_profile", None)
	return {
		"user": user_name,
		"full_name": (user_row.full_name if user_row else user_name) or user_name,
		"email": (user_row.email if user_row else user_name) or user_name,
		"enabled": bool(cint(user_row.enabled)) if user_row else False,
		"role_profile": role_profile,
		"role_level": ua_row.role_level,
		"all_outlets": bool(cint(ua_row.all_outlets)),
		"outlets": list(dict.fromkeys(outlets)),
		"is_active": bool(cint(ua_row.is_active)),
		"is_self": user_name == frappe.session.user,
		"is_system_manager": bool(is_system_manager or str(user_name).lower() == "administrator"),
	}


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


def _serialize_site_settings(settings) -> dict:
	data = {field: settings.get(field) for field in SITE_SETTINGS_FIELDS}
	data["sku_prefixes"] = [
		serialize_sku_prefix_row(row)
		for row in (settings.get("sku_prefixes") or [])
		if row.get("prefix")
	]
	data["naming_series"] = get_all_naming_rules(settings)
	data["shift_slots"] = [
		serialize_shift_slot_row(row)
		for row in (settings.get("shift_slots") or [])
		if (row.get("slot_name") or "").strip()
	]
	return data
