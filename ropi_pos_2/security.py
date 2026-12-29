import frappe
from frappe import _
from frappe.utils import cint

from ropi_pos_2.access_policy import (
	APPEND_ONLY_LEDGER_DOCTYPES,
	CAPABILITY_KEYS,
	CASHIER_API_ONLY_WRITE_DOCTYPES,
	DOCTYPE_CAPABILITY_MAP,
	MANAGER_MIN_DOCTYPES,
	OPT_IN_ELEVATED_CAPABILITIES,
	OUTLET_SCOPED_DOCTYPES,
	PROTECTED_DOCTYPES,
	READ_AND_WRITE_PTYPES,
	ROLE_ADMIN,
	ROLE_CASHIER,
	ROLE_MANAGER,
	ROLE_OUTLET_ADMIN,
	ROLE_RANK,
	WRITE_PTYPES,
	can_access_desk,
	can_read_doctype,
	can_view_hpp,
	can_write_doctype,
	get_capabilities,
	get_user_access,
	has_any_capability,
	has_capability,
	has_min_role,
	list_manageable_role_profiles,
	require_any_capability,
	require_capability,
)

__all__ = [
	"ROLE_ADMIN",
	"ROLE_OUTLET_ADMIN",
	"ROLE_MANAGER",
	"ROLE_CASHIER",
	"ROLE_RANK",
	"CAPABILITY_KEYS",
	"DOCTYPE_CAPABILITY_MAP",
	"MANAGER_MIN_DOCTYPES",
	"has_min_role",
	"has_capability",
	"has_any_capability",
	"can_view_hpp",
	"can_access_desk",
	"get_capabilities",
	"OUTLET_SCOPED_DOCTYPES",
	"PROTECTED_DOCTYPES",
	"get_user_access",
	"get_allowed_outlets",
	"require_outlet_access",
	"require_capability",
	"require_any_capability",
	"require_global_admin",
	"list_manageable_role_profiles",
	"validate_user_access_actor",
	"get_permission_query_conditions",
	"has_permission",
	"has_app_permission",
]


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
	if not outlet:
		frappe.throw(_("Outlet wajib ditentukan."), frappe.PermissionError)
	if not access["is_global_admin"] and outlet not in access["outlets"]:
		frappe.throw(
			_("Anda tidak memiliki akses ke outlet {0}.").format(outlet),
			frappe.PermissionError,
		)
	return access


def require_global_admin(user: str | None = None) -> dict:
	access = get_user_access(user)
	if not access or not access["is_global_admin"]:
		frappe.throw(
			_("Aksi ini hanya diizinkan untuk Admin global POS 2."),
			frappe.PermissionError,
		)
	return access


def validate_user_access_actor(doc, user: str | None = None) -> None:
	"""Prevent privilege escalation when non-global or non-System-Manager actors save POS 2 User Access."""
	actor = user or frappe.session.user
	access = get_user_access(actor)
	if not access:
		frappe.throw(
			_("Anda tidak memiliki izin untuk mengubah akses pengguna tersebut."),
			frappe.PermissionError,
		)
	target_user = (doc.get("user") or doc.get("name") or "").strip()
	if (
		not access["is_system_manager"]
		and target_user
		and _is_protected_system_manager(target_user)
	):
		frappe.throw(
			_("Anda tidak memiliki izin untuk mengubah akses akun System Manager."),
			frappe.PermissionError,
		)
	if access["is_global_admin"]:
		return
	if not _can_access_user_access(access, doc, "write"):
		frappe.throw(
			_("Anda tidak memiliki izin untuk mengubah akses pengguna tersebut."),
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
	if doctype == "POS 2 Role Profile":
		if has_capability(access, "can_manage_outlet_users"):
			conds = [
				"`tabPOS 2 Role Profile`.all_outlets = 0",
				"`tabPOS 2 Role Profile`.can_manage_global_admin = 0",
				"`tabPOS 2 Role Profile`.can_manage_outlet_users = 0",
				"`tabPOS 2 Role Profile`.can_manage_outlet_settings = 0",
			]
			for cap in OPT_IN_ELEVATED_CAPABILITIES:
				if not has_capability(access, cap):
					conds.append(f"`tabPOS 2 Role Profile`.{cap} = 0")
			return " AND ".join(conds)
		return "1=0"
	if doctype == "POS 2 User Access":
		return _user_access_query_condition(access)
	if doctype == "POS 2 Outlet":
		if not access["outlets"]:
			return "1=0"
		return f"`tabPOS 2 Outlet`.name IN ({_sql_in_list(access['outlets'])})"
	if doctype == "POS 2 Global Price List":
		if not access["outlets"]:
			return "1=0"
		return _global_price_list_query_condition(access["outlets"])
	if not can_read_doctype(access, doctype):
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
	if doctype == "POS 2 User Access" and ptype in WRITE_PTYPES and not access["is_system_manager"]:
		target_user = (doc.get("user") or doc.get("name") or "").strip()
		if target_user and _is_protected_system_manager(target_user):
			return False
	if access["is_global_admin"]:
		return True

	if doctype == "POS 2 APK Release":
		return False
	if doctype == "POS 2 Role Profile":
		return bool(_can_access_role_profile(access, doc, ptype))
	if doctype == "POS 2 User Access":
		return bool(_can_access_user_access(access, doc, ptype))
	if doctype == "POS 2 Outlet":
		return bool(_can_access_outlet(access, doc, ptype))
	if doctype == "POS 2 Global Price List":
		return bool(_can_access_global_price_list(access, doc, ptype))

	if ptype not in READ_AND_WRITE_PTYPES:
		return False
	if ptype in WRITE_PTYPES:
		if not can_write_doctype(access, doctype):
			return False
	elif not can_read_doctype(access, doctype):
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


def _is_protected_system_manager(user_name: str) -> bool:
	if user_name.lower() == "administrator":
		return True
	return bool(
		frappe.db.exists(
			"Has Role",
			{"parent": user_name, "parenttype": "User", "role": "System Manager"},
		)
	)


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
		f"OR (`tabPOS 2 Supplier`.is_global = 1 AND ("
		f"EXISTS (SELECT 1 FROM `tabPOS 2 Supplier Outlet` so "
		f"WHERE so.parent = `tabPOS 2 Supplier`.name "
		f"AND so.parenttype = 'POS 2 Supplier' "
		f"AND so.outlet IN ({outlets_sql})) "
		f"OR (`tabPOS 2 Supplier`.is_hq_supplier = 1 AND EXISTS ("
		f"SELECT 1 FROM `tabPOS 2 Outlet` o "
		f"WHERE o.name IN ({outlets_sql}) "
		f"AND (IFNULL(o.hq_customer_name, '') != '' OR IFNULL(o.hq_bridge_mode, 'Off') != 'Off')"
		f")))))"
	)


def _global_price_list_query_condition(outlets: list[str]) -> str:
	outlets_sql = _sql_in_list(outlets)
	return (
		f"(`tabPOS 2 Global Price List`.apply_to_all_outlets = 1 "
		f"OR EXISTS (SELECT 1 FROM `tabPOS 2 Global Price List Outlet` gplo "
		f"WHERE gplo.parent = `tabPOS 2 Global Price List`.name "
		f"AND gplo.parenttype = 'POS 2 Global Price List' "
		f"AND gplo.outlet IN ({outlets_sql})))"
	)


def _can_access_global_price_list(access: dict, doc, ptype: str) -> bool:
	allowed = set(access["outlets"])
	if not allowed:
		return False
	doc_name = doc.get("name")
	existing_all = False
	existing_outlets: set[str] = set()
	if doc_name and frappe.db.exists("POS 2 Global Price List", doc_name):
		existing_all = bool(cint(frappe.db.get_value("POS 2 Global Price List", doc_name, "apply_to_all_outlets")))
		existing_outlets = set(
			frappe.get_all(
				"POS 2 Global Price List Outlet",
				filters={"parent": doc_name, "parenttype": "POS 2 Global Price List"},
				pluck="outlet",
				limit=0,
			)
		)
	incoming_all = bool(cint(doc.get("apply_to_all_outlets")))
	incoming_outlets = {
		(row.get("outlet") if isinstance(row, dict) else getattr(row, "outlet", None))
		for row in (doc.get("outlets") or [])
	}
	incoming_outlets.discard(None)
	incoming_outlets.discard("")

	if ptype == "read":
		if existing_all or incoming_all:
			return True
		check_outlets = existing_outlets if doc_name else incoming_outlets
		return bool(check_outlets & allowed)
	if ptype not in WRITE_PTYPES:
		return False
	if not has_capability(access, "can_manage_global_price_lists"):
		return False
	if existing_all or incoming_all:
		return False
	if existing_outlets and not existing_outlets.issubset(allowed):
		return False
	target = incoming_outlets or existing_outlets
	return bool(target) and target.issubset(allowed)


def _can_read_global_supplier(doc, allowed_outlets: set[str]) -> bool:
	if not allowed_outlets:
		return False
	if cint(doc.get("is_hq_supplier")):
		from ropi_pos_2.suppliers import is_frc_outlet

		if any(is_frc_outlet(code) for code in allowed_outlets):
			return True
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
	return any(
		(row.get("outlet") if isinstance(row, dict) else getattr(row, "outlet", None)) in allowed_outlets
		for row in rows
	)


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


def _profile_exceeds_actor_privileges(access: dict, profile_row) -> bool:
	if (
		cint(profile_row.get("all_outlets"))
		or cint(profile_row.get("can_manage_global_admin"))
		or cint(profile_row.get("can_manage_outlet_users"))
		or cint(profile_row.get("can_manage_outlet_settings"))
	):
		return True
	for cap in OPT_IN_ELEVATED_CAPABILITIES:
		if cint(profile_row.get(cap)) and not has_capability(access, cap):
			return True
	return False


def _can_access_role_profile(access: dict, doc, ptype: str) -> bool:
	if ptype != "read":
		return False
	if not has_capability(access, "can_manage_outlet_users"):
		return False
	return not _profile_exceeds_actor_privileges(access, doc)


def _can_access_outlet(access: dict, doc, ptype: str) -> bool:
	if ptype in ("create", "delete"):
		return False
	outlet_name = doc.get("name")
	if not outlet_name or outlet_name not in access["outlets"]:
		return False
	if ptype == "read":
		return True
	if ptype == "write":
		if has_capability(access, "can_manage_outlet_settings"):
			return True
		return access["role_level"] == ROLE_MANAGER and not access.get("role_profile")
	return False


def _user_access_query_condition(access: dict) -> str:
	escaped_user = frappe.db.escape(access["user"])
	self_cond = f"`tabPOS 2 User Access`.user = {escaped_user}"
	if not access["outlets"]:
		return self_cond

	can_manage_users = has_capability(access, "can_manage_outlet_users")
	is_legacy_manager = access["role_level"] == ROLE_MANAGER and not access.get("role_profile")
	if not can_manage_users and not is_legacy_manager:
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
	if is_legacy_manager and not can_manage_users:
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
	access: dict,
	allowed: set[str],
	role_level: str | None,
	all_outlets: bool,
	outlets: set[str],
) -> bool:
	if all_outlets or not outlets or not outlets.issubset(allowed):
		return False
	if has_capability(access, "can_manage_outlet_users"):
		return role_level in (ROLE_CASHIER, ROLE_MANAGER)
	if access["role_level"] == ROLE_MANAGER and not access.get("role_profile"):
		return role_level == ROLE_CASHIER
	return False


def _can_access_user_access(access: dict, doc, ptype: str) -> bool:
	if access["is_global_admin"]:
		return True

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
		if existing:
			check_role = existing["role_level"]
			check_all = existing["all_outlets"]
			check_outlets = existing["outlets"]
		else:
			check_role, check_all, check_outlets = doc_role, doc_all_outlets, doc_outlets
		return _is_within_scope(access, allowed, check_role, check_all, check_outlets)

	if ptype not in WRITE_PTYPES:
		return False

	# Block user reassignment and validate both persisted DB state and incoming state.
	if existing:
		if doc.get("user") != existing["user"]:
			return False
		if not _is_within_scope(
			access,
			allowed,
			existing["role_level"],
			existing["all_outlets"],
			existing["outlets"],
		):
			return False
	if not _is_within_scope(access, allowed, doc_role, doc_all_outlets, doc_outlets):
		return False
	target_profile = (doc.get("role_profile") or "").strip()
	if target_profile and frappe.db.table_exists("POS 2 Role Profile"):
		profile_row = frappe.db.get_value(
			"POS 2 Role Profile",
			target_profile,
			["all_outlets", "can_manage_global_admin", "can_manage_outlet_users", "can_manage_outlet_settings", *OPT_IN_ELEVATED_CAPABILITIES],
			as_dict=True,
		)
		if profile_row and _profile_exceeds_actor_privileges(access, profile_row):
			return False
	return True
