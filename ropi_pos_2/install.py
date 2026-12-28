ROLE_ADMIN = "POS 2 Admin"
ROLE_OUTLET_ADMIN = "POS 2 Outlet Admin"
ROLE_CASHIER = "POS 2 Cashier"
# Legacy role name retained during staged migration (removed in Phase 4).
ROLE_MANAGER = "POS 2 Manager"

ALL_ROLES = (ROLE_ADMIN, ROLE_OUTLET_ADMIN, ROLE_CASHIER)
LEGACY_AND_CURRENT_ROLES = (ROLE_ADMIN, ROLE_OUTLET_ADMIN, ROLE_CASHIER, ROLE_MANAGER)
ROLE_DESK_ACCESS = {
	ROLE_ADMIN: 1,
	ROLE_OUTLET_ADMIN: 1,
	ROLE_CASHIER: 0,
}

PROFILE_ADMIN = "Admin"
PROFILE_ADMIN_OUTLET = "Admin Outlet"
PROFILE_CASHIER = "Cashier"
DEFAULT_ROLE_PROFILES = (PROFILE_ADMIN, PROFILE_ADMIN_OUTLET, PROFILE_CASHIER)

_DEFAULT_PROFILE_SPECS = (
	{
		"role_name": PROFILE_ADMIN,
		"is_system_default": 1,
		"is_cashier_role": 0,
		"all_outlets": 1,
		"allow_desk_access": 1,
		"can_sell": 1,
		"can_join_shift": 1,
		"can_view_hpp": 1,
		"can_manage_catalog": 1,
		"can_manage_inventory": 1,
		"can_manage_purchasing": 1,
		"can_manage_expenses": 1,
		"can_view_reports": 1,
		"can_manage_outlet_settings": 1,
		"can_manage_outlet_users": 1,
		"can_manage_global_admin": 1,
		"notes": "Akses penuh seluruh outlet, FRC, HQ Bridge, Supplier, APK, dan Profil Role.",
	},
	{
		"role_name": PROFILE_ADMIN_OUTLET,
		"is_system_default": 1,
		"is_cashier_role": 0,
		"all_outlets": 0,
		"allow_desk_access": 1,
		"can_sell": 1,
		"can_join_shift": 1,
		"can_view_hpp": 1,
		"can_manage_catalog": 1,
		"can_manage_inventory": 1,
		"can_manage_purchasing": 1,
		"can_manage_expenses": 1,
		"can_view_reports": 1,
		"can_manage_outlet_settings": 1,
		"can_manage_outlet_users": 1,
		"can_manage_global_admin": 0,
		"notes": "Mengelola operasional, produk/HPP, stok, belanja HQ, laporan, dan tim pada outlet miliknya.",
	},
	{
		"role_name": PROFILE_CASHIER,
		"is_system_default": 1,
		"is_cashier_role": 1,
		"all_outlets": 0,
		"allow_desk_access": 0,
		"can_sell": 1,
		"can_join_shift": 0,
		"can_view_hpp": 0,
		"can_manage_catalog": 0,
		"can_manage_inventory": 0,
		"can_manage_purchasing": 0,
		"can_manage_expenses": 0,
		"can_view_reports": 0,
		"can_manage_outlet_settings": 0,
		"can_manage_outlet_users": 0,
		"can_manage_global_admin": 0,
		"notes": "Operasional kasir harian (buka/tutup shift, transaksi, faktur, printer) khusus di SPA.",
	},
)


def after_install() -> None:
	ensure_roles()
	ensure_default_role_profiles()
	ensure_default_settings()
	ensure_default_hq_supplier_setup()


def after_migrate() -> None:
	ensure_roles()
	ensure_default_role_profiles()
	ensure_default_settings()
	ensure_default_hq_supplier_setup()


def ensure_roles() -> None:
	# Lazy import keeps install constants testable without a Frappe site.
	import frappe
	from frappe.utils import cint

	for role_name in ALL_ROLES:
		desired_desk = ROLE_DESK_ACCESS[role_name]
		if frappe.db.exists("Role", role_name):
			current_desk = cint(frappe.db.get_value("Role", role_name, "desk_access"))
			if current_desk != desired_desk:
				frappe.db.set_value("Role", role_name, "desk_access", desired_desk, update_modified=False)
			continue
		frappe.get_doc(
			{
				"doctype": "Role",
				"role_name": role_name,
				"desk_access": desired_desk,
			}
		).insert(ignore_permissions=True)


def ensure_default_role_profiles() -> None:
	import frappe

	if not frappe.db.exists("DocType", "POS 2 Role Profile"):
		return
	for spec in _DEFAULT_PROFILE_SPECS:
		if frappe.db.exists("POS 2 Role Profile", spec["role_name"]):
			continue
		frappe.get_doc({"doctype": "POS 2 Role Profile", **spec}).insert(ignore_permissions=True)


def ensure_default_settings() -> None:
	import frappe

	if not frappe.db.exists("DocType", "POS 2 Settings"):
		return
	settings = frappe.get_single("POS 2 Settings")
	if settings.app_name:
		return
	settings.app_name = "ROPI POS 2"
	settings.save(ignore_permissions=True)


def ensure_default_hq_supplier_setup() -> None:
	from ropi_pos_2.suppliers import ensure_default_hq_supplier

	ensure_default_hq_supplier(seed_existing_frc=True)
