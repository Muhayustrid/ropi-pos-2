ROLE_ADMIN = "POS 2 Admin"
ROLE_MANAGER = "POS 2 Manager"
ROLE_CASHIER = "POS 2 Cashier"
ALL_ROLES = (ROLE_ADMIN, ROLE_MANAGER, ROLE_CASHIER)


def after_install() -> None:
	ensure_roles()
	ensure_default_settings()
	ensure_default_hq_supplier_setup()


def after_migrate() -> None:
	ensure_roles()
	ensure_default_settings()
	ensure_default_hq_supplier_setup()


def ensure_roles() -> None:
	# Lazy import keeps install constants testable without a Frappe site.
	import frappe

	for role_name in ALL_ROLES:
		if frappe.db.exists("Role", role_name):
			continue
		frappe.get_doc(
			{
				"doctype": "Role",
				"role_name": role_name,
				"desk_access": 0,
			}
		).insert(ignore_permissions=True)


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
