import frappe
from frappe.utils import cint

from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER

__all__ = [
	"ROLE_ADMIN",
	"ROLE_MANAGER",
	"ROLE_CASHIER",
	"ROLE_RANK",
	"has_min_role",
	"can_view_hpp",
	"OUTLET_SCOPED_DOCTYPES",
	"PROTECTED_DOCTYPES",
	"get_user_access",
	"get_allowed_outlets",
	"require_outlet_access",
	"require_global_admin",
	"validate_user_access_actor",
	"get_permission_query_conditions",
	"has_permission",
	"has_app_permission",
]

ROLE_RANK = {
	ROLE_CASHIER: 1,
	ROLE_MANAGER: 2,
	ROLE_ADMIN: 3,
}


def has_min_role(access: dict | None, min_role: str) -> bool:
	if not access or min_role not in ROLE_RANK:
		return False
	return ROLE_RANK.get(access.get("role_level"), 0) >= ROLE_RANK[min_role]


def can_view_hpp(access: dict | None) -> bool:
	return has_min_role(access, ROLE_MANAGER)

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
	"POS 2 Refund Code",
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
	"POS 2 User Access",
	"POS 2 APK Release",
	*OUTLET_SCOPED_DOCTYPES,
)

MANAGER_MIN_DOCTYPES = frozenset(
	{
		"POS 2 Refund Code",
		"POS 2 Supplier",
		"POS 2 Expense Category",
		"POS 2 Stock Ledger",
		"POS 2 HPP History",
		"POS 2 Stock Entry",
		"POS 2 Purchase Order",
		"POS 2 Purchase Receipt",
		"POS 2 Purchase Payment",
		"POS 2 Expense",
	}
)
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
			"role_level": ROLE_ADMIN,
			"all_outlets": True,
			"outlets": [],
			"is_active": True,
			"is_global_admin": True,
			"is_system_manager": True,
		}

	row = frappe.db.get_value(
		"POS 2 User Access",
		{"user": user},
		["name", "user", "role_level", "all_outlets", "is_active"],
		as_dict=True,
	)
	if not row or not row.is_active or row.role_level not in ROLE_RANK:
		return None

	all_outlets = bool(row.all_outlets) and row.role_level == ROLE_ADMIN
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
		"role_level": row.role_level,
		"all_outlets": all_outlets,
		"outlets": outlets,
		"is_active": True,
		"is_global_admin": all_outlets,
		"is_system_manager": False,
	}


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
		frappe.throw("Anda tidak memiliki akses POS 2.", frappe.PermissionError)
	if min_role not in ROLE_RANK:
		frappe.throw(f"Role tidak valid: {min_role}.", frappe.ValidationError)
	if ROLE_RANK[access["role_level"]] < ROLE_RANK[min_role]:
		frappe.throw("Role Anda tidak mencukupi untuk aksi ini.", frappe.PermissionError)
	if not outlet:
		frappe.throw("Outlet wajib ditentukan.", frappe.PermissionError)
	if not access["is_global_admin"] and outlet not in access["outlets"]:
		frappe.throw(
			f"Anda tidak memiliki akses ke outlet {outlet}.",
			frappe.PermissionError,
		)
	return access


def require_global_admin(user: str | None = None) -> dict:
	access = get_user_access(user)
	if not access or not access["is_global_admin"]:
		frappe.throw(
			"Aksi ini hanya diizinkan untuk Admin global POS 2.",
			frappe.PermissionError,
		)
	return access


def validate_user_access_actor(doc, user: str | None = None) -> None:
	"""Prevent privilege escalation when non-global actors save POS 2 User Access."""
	actor = user or frappe.session.user
	access = get_user_access(actor)
	if access and access["is_global_admin"]:
		return
	if not access or not _can_access_user_access(access, doc, "write"):
		frappe.throw(
			"Anda tidak memiliki izin untuk mengubah akses pengguna tersebut.",
			frappe.PermissionError,
		)


def has_app_permission(user: str | None = None) -> bool:
	return bool(get_user_access(user))


def get_permission_query_conditions(
	user: str | None = None,
	doctype: str | None = None,
) -> str:
	access = get_user_access(user)
	if not access:
		return "1=0"
	if not doctype or doctype not in PROTECTED_DOCTYPES:
		return "1=0"
	if access["is_global_admin"]:
		return ""
	if doctype == "POS 2 APK Release":
		return "1=0"
	if doctype == "POS 2 User Access":
		return _user_access_query_condition(access)
	if doctype == "POS 2 Outlet":
		if not access["outlets"]:
			return "1=0"
		return f"`tabPOS 2 Outlet`.name IN ({_sql_in_list(access['outlets'])})"
	if doctype in MANAGER_MIN_DOCTYPES and ROLE_RANK[access["role_level"]] < ROLE_RANK[ROLE_MANAGER]:
		return "1=0"
	if not access["outlets"]:
		return "1=0"
	if doctype == "POS 2 Supplier":
		return _supplier_query_condition(access["outlets"])
	return f"`tab{doctype}`.outlet IN ({_sql_in_list(access['outlets'])})"


def has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	doctype = _get_doctype(doc)
	if doctype == "POS 2 Settings":
		access = get_user_access(user)
		return bool(access and access["is_global_admin"])
	if not doctype or doctype not in PROTECTED_DOCTYPES:
		return False

	access = get_user_access(user)
	if not access:
		return False
	# Ledger tables stay read-only even for global POS 2 Admin; only System Manager/engine writes.
	if (
		doctype in APPEND_ONLY_LEDGER_DOCTYPES
		and ptype in WRITE_PTYPES
		and not access["is_system_manager"]
	):
		return False
	if access["is_global_admin"]:
		return True

	if doctype == "POS 2 APK Release":
		return False
	if doctype == "POS 2 User Access":
		return bool(_can_access_user_access(access, doc, ptype))
	if doctype == "POS 2 Outlet":
		return bool(_can_access_outlet(access, doc, ptype))

	if ptype not in READ_AND_WRITE_PTYPES:
		return False
	if doctype in MANAGER_MIN_DOCTYPES and ROLE_RANK[access["role_level"]] < ROLE_RANK[ROLE_MANAGER]:
		return False

	allowed = set(access["outlets"])
	if doctype == "POS 2 Supplier" and cint(doc.get("is_global")):
		if ptype in WRITE_PTYPES:
			return False
		return _can_read_global_supplier(doc, allowed)
	if not _has_outlet_scope(doc, doctype, allowed):
		return False

	if (
		doctype in CASHIER_API_ONLY_WRITE_DOCTYPES
		and ptype in WRITE_PTYPES
		and access["role_level"] == ROLE_CASHIER
		and not frappe.flags.get("in_pos2_api")
	):
		return False

	return True


def _get_doctype(doc) -> str | None:
	if not doc:
		return None
	if hasattr(doc, "doctype"):
		return doc.doctype
	if isinstance(doc, dict):
		return doc.get("doctype")
	return None


def _sql_in_list(values: list[str]) -> str:
	return ", ".join(frappe.db.escape(value) for value in values)


def _supplier_query_condition(outlets: list[str]) -> str:
	outlets_sql = _sql_in_list(outlets)
	return (
		f"((`tabPOS 2 Supplier`.is_global = 0 AND `tabPOS 2 Supplier`.outlet IN ({outlets_sql})) "
		f"OR (`tabPOS 2 Supplier`.is_global = 1 AND EXISTS ("
		f"SELECT 1 FROM `tabPOS 2 Supplier Outlet` so "
		f"WHERE so.parent = `tabPOS 2 Supplier`.name "
		f"AND so.parenttype = 'POS 2 Supplier' "
		f"AND so.outlet IN ({outlets_sql}))))"
	)


def _can_read_global_supplier(doc, allowed_outlets: set[str]) -> bool:
	if not allowed_outlets:
		return False
	doc_name = doc.get("name")
	if doc_name:
		return bool(
			frappe.db.exists(
				"POS 2 Supplier Outlet",
				{
					"parent": doc_name,
					"parenttype": "POS 2 Supplier",
					"outlet": ["in", sorted(allowed_outlets)],
				},
			)
		)
	rows = doc.get("allowed_outlets") or []
	return any((row.get("outlet") if isinstance(row, dict) else getattr(row, "outlet", None)) in allowed_outlets for row in rows)


def _has_outlet_scope(doc, doctype: str, allowed: set[str]) -> bool:
	doc_outlet = doc.get("outlet")
	if not doc_outlet or doc_outlet not in allowed:
		return False
	doc_name = doc.get("name")
	if doc_name:
		existing_outlet = frappe.db.get_value(doctype, doc_name, "outlet")
		if existing_outlet is not None and existing_outlet not in allowed:
			return False
	return True


def _can_access_outlet(access: dict, doc, ptype: str) -> bool:
	if ptype in ("create", "delete"):
		return False
	outlet_name = doc.get("name")
	if not outlet_name or outlet_name not in access["outlets"]:
		return False
	if ptype == "read":
		return True
	if ptype == "write":
		return ROLE_RANK[access["role_level"]] >= ROLE_RANK[ROLE_MANAGER]
	return False


def _user_access_query_condition(access: dict) -> str:
	escaped_user = frappe.db.escape(access["user"])
	self_cond = f"`tabPOS 2 User Access`.user = {escaped_user}"
	if access["role_level"] == ROLE_CASHIER or not access["outlets"]:
		return self_cond

	allowed_sql = _sql_in_list(access["outlets"])
	# Match only records whose assigned outlets are a non-empty subset of the actor's outlets.
	subset_cond = (
		"`tabPOS 2 User Access`.all_outlets = 0"
		" AND EXISTS ("
		"SELECT 1 FROM `tabPOS 2 User Access Outlet` uao_in"
		" WHERE uao_in.parent = `tabPOS 2 User Access`.name"
		" AND uao_in.parenttype = 'POS 2 User Access'"
		" AND uao_in.parentfield = 'outlets'"
		f" AND uao_in.outlet IN ({allowed_sql})"
		")"
		" AND NOT EXISTS ("
		"SELECT 1 FROM `tabPOS 2 User Access Outlet` uao_out"
		" WHERE uao_out.parent = `tabPOS 2 User Access`.name"
		" AND uao_out.parenttype = 'POS 2 User Access'"
		" AND uao_out.parentfield = 'outlets'"
		f" AND (uao_out.outlet IS NULL OR uao_out.outlet NOT IN ({allowed_sql}))"
		")"
	)
	if access["role_level"] == ROLE_MANAGER:
		escaped_cashier = frappe.db.escape(ROLE_CASHIER)
		return f"({self_cond} OR (`tabPOS 2 User Access`.role_level = {escaped_cashier} AND {subset_cond}))"
	escaped_managed = _sql_in_list([ROLE_CASHIER, ROLE_MANAGER])
	return f"({self_cond} OR (`tabPOS 2 User Access`.role_level IN ({escaped_managed}) AND {subset_cond}))"


def _get_existing_user_access_state(doc) -> dict | None:
	doc_name = doc.get("name")
	if not doc_name:
		return None
	existing = frappe.db.get_value(
		"POS 2 User Access",
		doc_name,
		["user", "role_level", "all_outlets"],
		as_dict=True,
	)
	if not existing:
		return None
	existing_outlets = set(
		frappe.get_all(
			"POS 2 User Access Outlet",
			filters={
				"parent": doc_name,
				"parenttype": "POS 2 User Access",
				"parentfield": "outlets",
			},
			pluck="outlet",
		)
	)
	return {
		"user": existing.user,
		"role_level": existing.role_level,
		"all_outlets": bool(existing.all_outlets),
		"outlets": existing_outlets,
	}


def _is_within_scope(
	actor_role: str,
	allowed: set[str],
	role_level: str | None,
	all_outlets: bool,
	outlets: set[str],
) -> bool:
	if all_outlets or not outlets or not outlets.issubset(allowed):
		return False
	if actor_role == ROLE_MANAGER:
		return role_level == ROLE_CASHIER
	if actor_role == ROLE_ADMIN:
		return role_level in (ROLE_CASHIER, ROLE_MANAGER)
	return False


def _can_access_user_access(access: dict, doc, ptype: str) -> bool:
	if access["is_global_admin"]:
		return True

	actor_role = access["role_level"]
	allowed = set(access["outlets"])
	target_user = doc.get("user") or doc.get("name")
	doc_role = doc.get("role_level")
	doc_all_outlets = bool(doc.get("all_outlets"))
	doc_outlets = {row.get("outlet") for row in (doc.get("outlets") or []) if row.get("outlet")}
	existing = _get_existing_user_access_state(doc)

	if ptype == "read":
		owner_user = existing["user"] if existing else target_user
		if owner_user == access["user"]:
			return True
		if actor_role == ROLE_CASHIER:
			return False
		if existing:
			check_role = existing["role_level"]
			check_all = existing["all_outlets"]
			check_outlets = existing["outlets"]
		else:
			check_role, check_all, check_outlets = doc_role, doc_all_outlets, doc_outlets
		return _is_within_scope(actor_role, allowed, check_role, check_all, check_outlets)

	if ptype not in WRITE_PTYPES or actor_role == ROLE_CASHIER:
		return False

	# Block user reassignment and validate both persisted DB state and incoming state.
	if existing:
		if doc.get("user") != existing["user"]:
			return False
		if not _is_within_scope(
			actor_role,
			allowed,
			existing["role_level"],
			existing["all_outlets"],
			existing["outlets"],
		):
			return False
	return _is_within_scope(actor_role, allowed, doc_role, doc_all_outlets, doc_outlets)
