import frappe
from frappe import _
from frappe.utils import cint

from ropi_pos_2.install import (
	PROFILE_ADMIN,
	ROLE_ADMIN,
	ROLE_CASHIER,
	ROLE_MANAGER,
	ROLE_OUTLET_ADMIN,
)

__all__ = [
	"ROLE_ADMIN",
	"ROLE_OUTLET_ADMIN",
	"ROLE_MANAGER",
	"ROLE_CASHIER",
	"ROLE_RANK",
	"CAPABILITY_KEYS",
	"OPT_IN_ELEVATED_CAPABILITIES",
	"DOCTYPE_CAPABILITY_MAP",
	"OUTLET_SCOPED_DOCTYPES",
	"PROTECTED_DOCTYPES",
	"MANAGER_MIN_DOCTYPES",
	"APPEND_ONLY_LEDGER_DOCTYPES",
	"CASHIER_API_ONLY_WRITE_DOCTYPES",
	"WRITE_PTYPES",
	"READ_AND_WRITE_PTYPES",
	"get_user_access",
	"get_capabilities",
	"has_min_role",
	"has_capability",
	"has_any_capability",
	"can_view_hpp",
	"can_access_desk",
	"get_allowed_outlets",
	"require_outlet_access",
	"require_capability",
	"require_any_capability",
	"require_global_admin",
	"can_read_doctype",
	"can_write_doctype",
	"list_manageable_role_profiles",
]

ROLE_RANK = {
	ROLE_CASHIER: 1,
	ROLE_MANAGER: 2,
	ROLE_OUTLET_ADMIN: 3,
	ROLE_ADMIN: 3,
}

CAPABILITY_KEYS = (
	"can_sell",
	"can_join_shift",
	"can_view_hpp",
	"can_manage_catalog",
	"can_copy_erpnext_items",
	"can_manage_global_price_lists",
	"can_manage_inventory",
	"can_manage_purchasing",
	"can_manage_expenses",
	"can_view_reports",
	"can_manage_outlet_settings",
	"can_manage_outlet_users",
	"can_manage_global_admin",
)

OPT_IN_ELEVATED_CAPABILITIES = (
	"can_copy_erpnext_items",
	"can_manage_global_price_lists",
)

_ALL_CAPABILITIES_TRUE = {key: True for key in CAPABILITY_KEYS}

OUTLET_SCOPED_DOCTYPES = (
	"POS 2 Unit",
	"POS 2 Category",
	"POS 2 Product",
	"POS 2 Package",
	"POS 2 Price List",
	"POS 2 Payment Method",
	"POS 2 Customer",
	"POS 2 Supplier",
	"POS 2 Expense Category",
	"POS 2 Promo",
	"POS 2 Coupon",
	"POS 2 Shift",
	"POS 2 Order",
	"POS 2 Queue Counter",
	"POS 2 Stock Ledger",
	"POS 2 HPP History",
	"POS 2 Stock Entry",
	"POS 2 Purchase Order",
	"POS 2 Purchase Receipt",
	"POS 2 Purchase Payment",
	"POS 2 Expense",
)

PROTECTED_DOCTYPES = (
	"POS 2 Outlet",
	"POS 2 Role Profile",
	"POS 2 User Access",
	"POS 2 APK Release",
	"POS 2 Global Price List",
	*OUTLET_SCOPED_DOCTYPES,
)

# Maps sensitive operational DocTypes to the role capability required to access them.
DOCTYPE_CAPABILITY_MAP: dict[str, tuple[str, ...]] = {
	"POS 2 Supplier": ("can_manage_purchasing",),
	"POS 2 Expense Category": ("can_manage_expenses",),
	"POS 2 Expense": ("can_manage_expenses",),
	"POS 2 Stock Ledger": ("can_manage_inventory",),
	"POS 2 HPP History": ("can_view_hpp",),
	"POS 2 Stock Entry": ("can_manage_inventory",),
	"POS 2 Purchase Order": ("can_manage_purchasing",),
	"POS 2 Purchase Receipt": ("can_manage_purchasing",),
	"POS 2 Purchase Payment": ("can_manage_purchasing",),
}

MANAGER_MIN_DOCTYPES = frozenset(DOCTYPE_CAPABILITY_MAP.keys())
APPEND_ONLY_LEDGER_DOCTYPES = frozenset({"POS 2 Stock Ledger", "POS 2 HPP History"})
CASHIER_API_ONLY_WRITE_DOCTYPES = frozenset({"POS 2 Order", "POS 2 Shift"})
WRITE_PTYPES = frozenset({"create", "write", "delete", "submit", "cancel"})
READ_AND_WRITE_PTYPES = frozenset({"read", *WRITE_PTYPES})


def get_user_access(user: str | None = None) -> dict | None:
	user = user or frappe.session.user
	if not user or user == "Guest":
		return None

	if user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return {
			"user": user,
			"role_profile": PROFILE_ADMIN,
			"role_level": ROLE_ADMIN,
			"all_outlets": True,
			"outlets": [],
			"is_active": True,
			"is_global_admin": True,
			"is_system_manager": True,
			"allow_desk_access": True,
			"capabilities": dict(_ALL_CAPABILITIES_TRUE),
		}

	fields = ["name", "user", "role_level", "all_outlets", "is_active"]
	if frappe.db.has_column("POS 2 User Access", "role_profile"):
		fields.append("role_profile")
	row = frappe.db.get_value("POS 2 User Access", {"user": user}, fields, as_dict=True)
	if not row or not cint(row.is_active):
		return None

	profile_doc = _load_role_profile_row(row.get("role_profile"))
	role_level, all_outlets, allow_desk, capabilities = _resolve_access_policy(row, profile_doc)
	if role_level not in ROLE_RANK:
		return None

	outlets: list[str] = []
	if not all_outlets:
		raw_outlets = frappe.get_all(
			"POS 2 User Access Outlet",
			filters={
				"parent": row.name,
				"parenttype": "POS 2 User Access",
				"parentfield": "outlets",
			},
			pluck="outlet",
			order_by="idx asc",
		)
		outlets = list(dict.fromkeys(outlet for outlet in raw_outlets if outlet))

	return {
		"user": row.user,
		"role_profile": profile_doc.name if profile_doc else (row.get("role_profile") or None),
		"role_level": role_level,
		"all_outlets": all_outlets,
		"outlets": outlets,
		"is_active": True,
		"is_global_admin": all_outlets,
		"is_system_manager": False,
		"allow_desk_access": allow_desk,
		"capabilities": capabilities,
	}


def get_capabilities(user: str | None = None, outlet: str | None = None) -> dict[str, bool]:
	access = get_user_access(user)
	if not access:
		return {}
	if outlet and not access["is_global_admin"] and outlet not in access["outlets"]:
		return {}
	return {key: has_capability(access, key) for key in CAPABILITY_KEYS}


def has_min_role(access: dict | None, min_role: str) -> bool:
	if not access or min_role not in ROLE_RANK:
		return False
	return ROLE_RANK.get(access.get("role_level"), 0) >= ROLE_RANK[min_role]


def has_capability(access: dict | None, capability: str) -> bool:
	if not access:
		return False
	if access.get("is_global_admin"):
		return True
	caps = access.get("capabilities")
	if isinstance(caps, dict) and capability in caps:
		return bool(caps[capability])
	if capability in ("can_manage_global_admin", *OPT_IN_ELEVATED_CAPABILITIES):
		return bool(access.get("is_global_admin"))
	if capability in ("can_manage_outlet_settings", "can_manage_outlet_users"):
		return has_min_role(access, ROLE_OUTLET_ADMIN)
	if capability == "can_sell":
		return has_min_role(access, ROLE_CASHIER)
	return has_min_role(access, ROLE_MANAGER)


def has_any_capability(access: dict | None, capabilities: tuple[str, ...] | list[str]) -> bool:
	if not access or not capabilities:
		return False
	return any(has_capability(access, cap) for cap in capabilities)


def can_view_hpp(access: dict | None) -> bool:
	return has_capability(access, "can_view_hpp")


def can_access_desk(user: str | None = None) -> bool:
	target = user or getattr(getattr(frappe, "session", None), "user", None)
	if not target or target == "Guest":
		return False
	if target == "Administrator" or "System Manager" in frappe.get_roles(target):
		return True
	access = get_user_access(target)
	if not access:
		return False
	return bool(access.get("allow_desk_access"))


def get_allowed_outlets(user: str | None = None) -> list[str] | None:
	access = get_user_access(user)
	if not access:
		return []
	if access["is_global_admin"]:
		return None
	return list(access["outlets"])


def require_outlet_access(
	outlet: str,
	min_role: str = ROLE_CASHIER,
	user: str | None = None,
) -> dict:
	access = get_user_access(user)
	if not access:
		frappe.throw(_("Anda tidak memiliki akses POS 2."), frappe.PermissionError)
	if min_role not in ROLE_RANK:
		frappe.throw(_("Role tidak valid: {0}.").format(min_role), frappe.ValidationError)
	if ROLE_RANK[access["role_level"]] < ROLE_RANK[min_role]:
		frappe.throw(_("Role Anda tidak mencukupi untuk aksi ini."), frappe.PermissionError)
	_assert_outlet_in_scope(access, outlet)
	return access


def require_capability(
	outlet: str | None,
	capability: str,
	*,
	user: str | None = None,
) -> dict:
	if capability not in CAPABILITY_KEYS:
		frappe.throw(_("Kapabilitas tidak valid: {0}.").format(capability), frappe.ValidationError)
	access = get_user_access(user)
	if not access:
		frappe.throw(_("Anda tidak memiliki akses POS 2."), frappe.PermissionError)
	if not has_capability(access, capability):
		frappe.throw(_("Role Anda tidak memiliki izin untuk aksi ini."), frappe.PermissionError)
	if outlet is not None:
		_assert_outlet_in_scope(access, outlet)
	return access


def require_any_capability(
	outlet: str | None,
	capabilities: tuple[str, ...],
	*,
	user: str | None = None,
) -> dict:
	access = get_user_access(user)
	if not access:
		frappe.throw(_("Anda tidak memiliki akses POS 2."), frappe.PermissionError)
	if not has_any_capability(access, capabilities):
		frappe.throw(_("Role Anda tidak memiliki izin untuk aksi ini."), frappe.PermissionError)
	if outlet is not None:
		_assert_outlet_in_scope(access, outlet)
	return access


def require_global_admin(user: str | None = None) -> dict:
	access = get_user_access(user)
	if not access or not access["is_global_admin"]:
		frappe.throw(
			_("Aksi ini hanya diizinkan untuk Admin global POS 2."),
			frappe.PermissionError,
		)
	return access


def can_read_doctype(access: dict | None, doctype: str) -> bool:
	if not access:
		return False
	if access.get("is_global_admin"):
		return True
	required_caps = DOCTYPE_CAPABILITY_MAP.get(doctype)
	if required_caps:
		return has_any_capability(access, required_caps)
	return True


def can_write_doctype(access: dict | None, doctype: str) -> bool:
	if not access:
		return False
	if access.get("is_global_admin"):
		return True
	if doctype == "POS 2 Expense" and frappe.flags.get("in_pos2_api") and has_capability(access, "can_sell"):
		return True
	required_caps = DOCTYPE_CAPABILITY_MAP.get(doctype)
	if required_caps:
		return has_any_capability(access, required_caps)
	return True


def list_manageable_role_profiles(access: dict | None) -> list[dict]:
	if not access or not has_capability(access, "can_manage_outlet_users"):
		return []
	if not frappe.db.table_exists("POS 2 Role Profile"):
		return []
	filters: dict = {}
	if not access["is_global_admin"]:
		filters["all_outlets"] = 0
		filters["can_manage_global_admin"] = 0
		# Non-global Outlet Admin cannot assign peer Outlet Admin / user-manager profiles.
		filters["can_manage_outlet_users"] = 0
		filters["can_manage_outlet_settings"] = 0
		for cap in OPT_IN_ELEVATED_CAPABILITIES:
			if not has_capability(access, cap):
				filters[cap] = 0
	fields = [
		"name",
		"role_name",
		"is_system_default",
		"is_cashier_role",
		"all_outlets",
		"allow_desk_access",
		"notes",
		*CAPABILITY_KEYS,
	]
	rows = frappe.get_all(
		"POS 2 Role Profile",
		filters=filters,
		fields=fields,
		order_by="is_system_default desc, role_name asc",
		limit=0,
	)
	return [_serialize_role_profile(row) for row in rows]


def _assert_outlet_in_scope(access: dict, outlet: str) -> None:
	if not outlet:
		frappe.throw(_("Outlet wajib ditentukan."), frappe.PermissionError)
	if not access["is_global_admin"] and outlet not in access["outlets"]:
		frappe.throw(
			_("Anda tidak memiliki akses ke outlet {0}.").format(outlet),
			frappe.PermissionError,
		)


def _load_role_profile_row(profile_name: str | None):
	if not profile_name or not frappe.db.table_exists("POS 2 Role Profile"):
		return None
	return frappe.db.get_value(
		"POS 2 Role Profile",
		profile_name,
		["name", "is_cashier_role", "all_outlets", "allow_desk_access", *CAPABILITY_KEYS],
		as_dict=True,
	)


def _resolve_access_policy(row, profile_doc) -> tuple[str, bool, bool, dict[str, bool]]:
	if profile_doc:
		caps = {key: bool(cint(profile_doc.get(key))) for key in CAPABILITY_KEYS}
		is_global = bool(cint(profile_doc.all_outlets) and cint(profile_doc.can_manage_global_admin))
		allow_desk = bool(cint(profile_doc.allow_desk_access))
		if is_global:
			role_level = ROLE_ADMIN
		elif caps["can_manage_outlet_settings"] or caps["can_manage_outlet_users"]:
			role_level = ROLE_ADMIN if row.role_level == ROLE_ADMIN else ROLE_OUTLET_ADMIN
		elif any(
			caps[key]
			for key in (
				"can_join_shift",
				"can_view_hpp",
				"can_manage_catalog",
				"can_copy_erpnext_items",
				"can_manage_global_price_lists",
				"can_manage_inventory",
				"can_manage_purchasing",
				"can_manage_expenses",
				"can_view_reports",
			)
		):
			role_level = ROLE_MANAGER
		else:
			role_level = ROLE_CASHIER
		return role_level, is_global, allow_desk, caps

	role_level = row.role_level
	all_outlets = bool(cint(row.all_outlets)) and role_level == ROLE_ADMIN
	allow_desk = role_level in (ROLE_ADMIN, ROLE_OUTLET_ADMIN)
	caps = _legacy_capabilities(role_level, all_outlets)
	return role_level, all_outlets, allow_desk, caps


def _legacy_capabilities(role_level: str, all_outlets: bool) -> dict[str, bool]:
	if role_level == ROLE_ADMIN and all_outlets:
		return dict(_ALL_CAPABILITIES_TRUE)
	if role_level in (ROLE_ADMIN, ROLE_OUTLET_ADMIN):
		return {
			**{key: True for key in CAPABILITY_KEYS},
			"can_copy_erpnext_items": False,
			"can_manage_global_price_lists": False,
			"can_manage_global_admin": False,
		}
	if role_level == ROLE_MANAGER:
		return {
			**{key: True for key in CAPABILITY_KEYS},
			"can_copy_erpnext_items": False,
			"can_manage_global_price_lists": False,
			"can_manage_outlet_settings": False,
			"can_manage_outlet_users": False,
			"can_manage_global_admin": False,
		}
	return {
		**{key: False for key in CAPABILITY_KEYS},
		"can_sell": True,
	}


def _serialize_role_profile(row) -> dict:
	caps = {key: bool(cint(row.get(key))) for key in CAPABILITY_KEYS}
	is_global = bool(cint(row.all_outlets) and caps["can_manage_global_admin"])
	if is_global:
		derived_role = ROLE_ADMIN
	elif caps["can_manage_outlet_settings"] or caps["can_manage_outlet_users"]:
		derived_role = ROLE_OUTLET_ADMIN
	elif any(
		caps[key]
		for key in (
			"can_join_shift",
			"can_view_hpp",
			"can_manage_catalog",
			"can_copy_erpnext_items",
			"can_manage_global_price_lists",
			"can_manage_inventory",
			"can_manage_purchasing",
			"can_manage_expenses",
			"can_view_reports",
		)
	):
		derived_role = ROLE_MANAGER
	else:
		derived_role = ROLE_CASHIER
	return {
		"name": row.name,
		"role_name": row.role_name or row.name,
		"role_level": derived_role,
		"is_default_role": bool(cint(row.is_system_default)),
		"is_cashier_role": bool(cint(row.is_cashier_role)),
		"all_outlets": bool(cint(row.all_outlets)),
		"allow_desk_access": bool(cint(row.allow_desk_access)),
		"description": row.notes or "",
		"capabilities": caps,
	}
