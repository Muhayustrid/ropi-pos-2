import frappe
from frappe import _
from frappe.sessions import clear_sessions, get_sessions_to_clear
from frappe.utils import cint, validate_email_address
from frappe.utils.password import delete_login_failed_cache, update_password

from ropi_pos_2.api.common import (
	optional_str,
	parse_flag,
	parse_list_arg,
	reattach_outlet_file,
	require_str,
	validate_outlet_media_url,
)
from ropi_pos_2.install import (
	LEGACY_AND_CURRENT_ROLES,
	PROFILE_ADMIN,
	PROFILE_ADMIN_OUTLET,
	PROFILE_CASHIER,
	ROLE_ADMIN,
	ROLE_CASHIER,
	ROLE_MANAGER,
	ROLE_OUTLET_ADMIN,
)
from ropi_pos_2.access_policy import (
	CAPABILITY_KEYS,
	get_user_access,
	has_capability,
	require_outlet_access,
)
from ropi_pos_2.security import validate_user_access_actor
from ropi_pos_2.suppliers import ensure_default_hq_supplier, is_frc_outlet
from ropi_pos_2.validation import normalize_code

POS2_MODULE_NAME = "Ropi POS 2"
MIN_PASSWORD_LEN = 8
ALLOWED_SITE_LOGO_PREFIXES = ("/files/", "/assets/", "https://", "http://")
_EXCLUDED_COEXISTENCE_ROLES = frozenset({"All", "Guest", "Customer", *LEGACY_AND_CURRENT_ROLES})

DEFAULT_OUTLET_UNITS = (
	("pcs", 10),
	("box", 20),
	("cup", 30),
)
DEFAULT_OUTLET_CATEGORIES = (
	("Roti", "#0070cc", "bakery_dining", 10),
	("Minuman", "#059669", "shopping_bag", 20),
	("Lainnya", "#64748b", "restaurant", 30),
)
DEFAULT_OUTLET_PAYMENTS = (
	("Tunai", "Tunai", 1, "payments", 10),
	("QRIS", "QRIS", 0, "qr_code_2", 20),
	("Transfer", "Transfer", 0, "account_balance", 30),
)
DEFAULT_OUTLET_EXPENSE_CATEGORIES = (
	("Bahan Baku", 10),
	("Operasional Toko", 20),
)


def ensure_outlet_defaults(outlet_code: str) -> dict:
	"""Idempotently seed baseline payment methods, units, categories, and expense categories."""
	clean_outlet = normalize_code(outlet_code)
	if not clean_outlet or not frappe.db.exists("POS 2 Outlet", clean_outlet):
		return {"created": {}}

	created = {"units": 0, "categories": 0, "payment_methods": 0, "expense_categories": 0}
	for unit_name, sort_order in DEFAULT_OUTLET_UNITS:
		if not frappe.db.exists("POS 2 Unit", {"outlet": clean_outlet, "unit_name": unit_name}):
			frappe.get_doc(
				{
					"doctype": "POS 2 Unit",
					"outlet": clean_outlet,
					"unit_name": unit_name,
					"sort_order": sort_order,
					"is_active": 1,
				}
			).insert(ignore_permissions=True)
			created["units"] += 1

	for cat_name, color, icon, sort_order in DEFAULT_OUTLET_CATEGORIES:
		if not frappe.db.exists("POS 2 Category", {"outlet": clean_outlet, "category_name": cat_name}):
			frappe.get_doc(
				{
					"doctype": "POS 2 Category",
					"outlet": clean_outlet,
					"category_name": cat_name,
					"color": color,
					"icon": icon,
					"sort_order": sort_order,
					"is_active": 1,
				}
			).insert(ignore_permissions=True)
			created["categories"] += 1

	has_default_pm = bool(
		frappe.db.exists("POS 2 Payment Method", {"outlet": clean_outlet, "is_active": 1, "is_default": 1})
	)
	for method_name, category, want_default, icon, sort_order in DEFAULT_OUTLET_PAYMENTS:
		if frappe.db.exists("POS 2 Payment Method", {"outlet": clean_outlet, "method_name": method_name}):
			continue
		is_default = 1 if (want_default and not has_default_pm) else 0
		frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": clean_outlet,
				"method_name": method_name,
				"payment_category": category,
				"is_default": is_default,
				"icon": icon,
				"sort_order": sort_order,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		if is_default:
			has_default_pm = True
		created["payment_methods"] += 1

	for exp_name, sort_order in DEFAULT_OUTLET_EXPENSE_CATEGORIES:
		if not frappe.db.exists("POS 2 Expense Category", {"outlet": clean_outlet, "category_name": exp_name}):
			frappe.get_doc(
				{
					"doctype": "POS 2 Expense Category",
					"outlet": clean_outlet,
					"category_name": exp_name,
					"sort_order": sort_order,
					"is_active": 1,
				}
			).insert(ignore_permissions=True)
			created["expense_categories"] += 1

	return {"outlet": clean_outlet, "created": created}


@frappe.whitelist(methods=["GET", "POST"])
def get_outlet_readiness(outlet: str) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)
	return compute_outlet_readiness(clean_outlet)


def compute_outlet_readiness(outlet_code: str) -> dict:
	clean_outlet = normalize_code(outlet_code)
	row = frappe.db.get_value(
		"POS 2 Outlet",
		clean_outlet,
		[
			"name",
			"outlet_name",
			"address",
			"phone",
			"receipt_header",
			"receipt_footer",
			"is_active",
			"is_training",
			"enable_inventory",
			"active_price_list",
			"hq_bridge_mode",
			"hq_customer_name",
		],
		as_dict=True,
	)
	if not row:
		frappe.throw(_("Outlet '{0}' tidak ditemukan.").format(clean_outlet), frappe.DoesNotExistError)

	payment_count = frappe.db.count("POS 2 Payment Method", {"outlet": clean_outlet, "is_active": 1})
	category_count = frappe.db.count("POS 2 Category", {"outlet": clean_outlet, "is_active": 1})
	unit_count = frappe.db.count("POS 2 Unit", {"outlet": clean_outlet, "is_active": 1})
	product_count = frappe.db.count(
		"POS 2 Product",
		{"outlet": clean_outlet, "is_active": 1, "show_in_pos": 1},
	)
	direct_priced_count = frappe.db.count(
		"POS 2 Product",
		{"outlet": clean_outlet, "is_active": 1, "show_in_pos": 1, "price": [">", 0]},
	)
	price_list_items = (
		frappe.db.count(
			"POS 2 Price List Item",
			{"parent": row.active_price_list, "parenttype": "POS 2 Price List"},
		)
		if row.active_price_list
		else 0
	)
	from ropi_pos_2.pricing_policy import load_effective_pricing

	effective_pricing = load_effective_pricing(row)
	global_priced_count = len(effective_pricing["product_overrides"]) + len(
		effective_pricing["package_overrides"]
	)
	has_profile = bool(
		(row.address or "").strip()
		or (row.phone or "").strip()
		or (row.receipt_header or "").strip()
		or (row.receipt_footer or "").strip()
	)
	has_payment = payment_count > 0
	has_taxonomy = category_count > 0 and unit_count > 0
	has_products = product_count > 0
	has_sellable_price = direct_priced_count > 0 or price_list_items > 0 or global_priced_count > 0

	team_count = frappe.db.count(
		"POS 2 User Access Outlet",
		{"outlet": clean_outlet, "parenttype": "POS 2 User Access"},
	)

	checks = [
		{
			"key": "payment_method",
			"label": "Metode pembayaran aktif tersedia",
			"done": has_payment,
			"required": True,
			"count": payment_count,
			"action": "/catalog/payments",
		},
		{
			"key": "products",
			"label": "Minimal 1 produk aktif tampil di Kasir",
			"done": has_products,
			"required": True,
			"count": product_count,
			"action": "/catalog/products",
		},
		{
			"key": "pricing",
			"label": "Produk memiliki harga jual",
			"done": has_sellable_price,
			"required": True,
			"count": max(direct_priced_count, price_list_items),
			"action": "/catalog/products",
		},
		{
			"key": "taxonomy",
			"label": "Kategori & satuan produk tersedia",
			"done": has_taxonomy,
			"required": False,
			"count": min(category_count, unit_count),
			"action": "/catalog/taxonomy",
		},
		{
			"key": "outlet_profile",
			"label": "Profil & informasi struk outlet terisi",
			"done": has_profile,
			"required": False,
			"count": 1 if has_profile else 0,
			"action": "/outlets",
		},
	]

	if cint(row.enable_inventory):
		stock_entry_count = frappe.db.count("POS 2 Stock Entry", {"outlet": clean_outlet})
		stocked_products = frappe.db.count(
			"POS 2 Product",
			{"outlet": clean_outlet, "is_active": 1, "track_stock": 1, "current_stock": [">", 0]},
		)
		checks.append(
			{
				"key": "initial_stock",
				"label": "Stok awal produk sudah dicatat",
				"done": bool(stock_entry_count > 0 or stocked_products > 0),
				"required": False,
				"count": max(stock_entry_count, stocked_products),
				"action": "/inventory/in",
			}
		)

	checks.append(
		{
			"key": "team_access",
			"label": "Akun kasir / tim outlet sudah ditugaskan",
			"done": team_count > 0,
			"required": False,
			"count": team_count,
			"action": "/users",
		}
	)

	required_checks = [item for item in checks if item["required"]]
	required_completed = sum(1 for item in required_checks if item["done"])
	required_total = len(required_checks)
	completed_count = sum(1 for item in checks if item["done"])
	total_count = len(checks)
	ready = bool(cint(row.is_active) and required_completed == required_total)
	next_step = next(
		(item["key"] for item in required_checks if not item["done"]),
		next((item["key"] for item in checks if not item["done"]), None),
	)
	return {
		"outlet": clean_outlet,
		"outlet_name": row.outlet_name,
		"is_active": bool(cint(row.is_active)),
		"is_training": bool(cint(row.is_training)),
		"hq_connected": bool((row.hq_bridge_mode or "Off") != "Off" and (row.hq_customer_name or "").strip()),
		"ready": ready,
		"completed_count": completed_count,
		"total_count": total_count,
		"required_completed": required_completed,
		"required_total": required_total,
		"checks": checks,
		"next_step": next_step,
	}


def validate_outlet_invariants(doc) -> None:
	"""Enforce global-admin outlet field guards and logo ownership identically across Desk and SPA."""
	bypass = bool(
		frappe.flags.in_install
		or frappe.flags.in_migrate
		or frappe.flags.in_patch
		or doc.flags.ignore_permissions
	)
	if not doc.is_new() and not bypass:
		previous = frappe.db.get_value(
			"POS 2 Outlet",
			doc.name,
			["is_training", "is_active", "enable_inventory"],
			as_dict=True,
		)
		if previous and (
			cint(previous.is_training) != cint(doc.is_training)
			or cint(previous.is_active) != cint(doc.is_active)
			or cint(previous.enable_inventory) != cint(doc.enable_inventory)
		):
			access = get_user_access(frappe.session.user)
			if not access or not access["is_global_admin"]:
				frappe.throw(
					_(
						"Hanya Admin global POS 2 yang dapat mengubah status training, aktif, atau mode inventory outlet."
					),
					frappe.PermissionError,
				)

	if not bypass and (doc.logo or "").strip() and doc.name:
		doc.logo = validate_outlet_media_url(doc.name, doc.logo, "Logo outlet")


def after_outlet_saved(doc, *, is_new: bool) -> None:
	if is_new and not doc.flags.get("skip_default_seed"):
		ensure_outlet_defaults(doc.name)
	if is_frc_outlet(doc.name):
		ensure_default_hq_supplier(auto_allow_outlet=doc.name)
	if (doc.logo or "").strip():
		reattach_outlet_file(doc.name, doc.logo, "POS 2 Outlet", doc.name)


def validate_settings_logo(logo_url: str | None) -> str:
	clean = (logo_url or "").strip()
	if clean and not clean.startswith(ALLOWED_SITE_LOGO_PREFIXES):
		frappe.throw(
			_("URL logo aplikasi harus diawali /files/, /assets/, https://, atau http://."),
			frappe.ValidationError,
		)
	return clean


def resolve_user_access_role_profile(doc) -> None:
	"""Keep role_profile, role_level, and all_outlets synchronized for both Desk and legacy callers."""
	has_profile_table = frappe.db.table_exists("POS 2 Role Profile")
	existing = (
		frappe.db.get_value(
			"POS 2 User Access",
			doc.name,
			["role_profile", "role_level", "all_outlets"],
			as_dict=True,
		)
		if (not doc.is_new() and doc.name and frappe.db.has_column("POS 2 User Access", "role_profile"))
		else None
	)

	profile_val = (doc.get("role_profile") or "").strip() if has_profile_table else ""
	role_level_val = (doc.get("role_level") or "").strip()
	profile_changed = bool(profile_val) and (
		existing is None or profile_val != (existing.get("role_profile") or "")
	)
	legacy_role_changed = (
		existing is not None
		and not profile_changed
		and (
			role_level_val != (existing.get("role_level") or "")
			or cint(doc.all_outlets) != cint(existing.get("all_outlets"))
		)
	)

	if profile_val and not legacy_role_changed and has_profile_table:
		profile_row = frappe.db.get_value(
			"POS 2 Role Profile",
			profile_val,
			["name", "all_outlets", "allow_desk_access", *CAPABILITY_KEYS],
			as_dict=True,
		)
		if not profile_row:
			frappe.throw(_("Role Profile '{0}' tidak ditemukan.").format(profile_val), frappe.ValidationError)
		doc.role_profile = profile_row.name
		if cint(profile_row.all_outlets) and cint(profile_row.can_manage_global_admin):
			doc.all_outlets = 1
			doc.role_level = ROLE_ADMIN
		else:
			doc.all_outlets = 0
			doc.role_level = _derive_role_level_from_profile(profile_row)
		return

	if not role_level_val:
		frappe.throw(_("Role Profile wajib dipilih."), frappe.ValidationError)
	if role_level_val not in LEGACY_AND_CURRENT_ROLES:
		frappe.throw(_("Role level tidak valid: {0}.").format(role_level_val), frappe.ValidationError)
	if cint(doc.all_outlets) and role_level_val != ROLE_ADMIN:
		frappe.throw(
			_("Akses semua outlet hanya diizinkan untuk POS 2 Admin."),
			frappe.ValidationError,
		)
	if has_profile_table:
		inferred = _infer_profile_from_legacy_role(role_level_val, bool(cint(doc.all_outlets)))
		if inferred and frappe.db.exists("POS 2 Role Profile", inferred):
			doc.role_profile = inferred
		elif role_level_val == ROLE_MANAGER:
			doc.role_profile = None


def validate_user_access_invariants(doc) -> None:
	if not doc.is_new():
		existing_user = frappe.db.get_value("POS 2 User Access", doc.name, "user")
		if existing_user and existing_user != doc.user:
			frappe.throw(
				_("User pada POS 2 User Access tidak dapat diubah."),
				frappe.CannotChangeConstantError,
			)

	resolve_user_access_role_profile(doc)

	if not (frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch):
		validate_user_access_actor(doc)

	seen: set[str] = set()
	for row in doc.outlets or []:
		if row.outlet in seen:
			frappe.throw(
				_("Outlet '{0}' sudah dipilih lebih dari satu kali.").format(row.outlet),
				frappe.ValidationError,
			)
		if row.outlet:
			seen.add(row.outlet)

	if not cint(doc.all_outlets) and not seen:
		frappe.throw(_("Minimal satu outlet wajib dipilih."), frappe.ValidationError)


def sync_user_access_lifecycle(doc, *, removed: bool = False) -> None:
	"""Sync Frappe roles, module-scoped Desk access, User.enabled, and active sessions."""
	if frappe.flags.get("in_pos2_role_sync") or not frappe.db.exists("User", doc.user):
		return

	is_active = bool(cint(doc.is_active)) and not removed
	desired_role = _desired_frappe_role(doc) if is_active else None
	allow_desk = _doc_allows_desk_access(doc) if is_active else False
	desired_roles = {desired_role} if desired_role else set()

	user_doc = frappe.get_doc("User", doc.user)
	is_pure = _is_pure_pos2_user_doc(user_doc)
	existing_pos2_roles = {row.role for row in user_doc.roles if row.role in LEGACY_AND_CURRENT_ROLES}

	changed = False
	if existing_pos2_roles != desired_roles:
		user_doc.roles = [row for row in user_doc.roles if row.role not in LEGACY_AND_CURRENT_ROLES]
		for role in sorted(desired_roles):
			user_doc.append("roles", {"role": role})
		changed = True

	if is_pure:
		if is_active:
			desired_user_type = "System User" if allow_desk else "Website User"
			if user_doc.user_type != desired_user_type:
				user_doc.user_type = desired_user_type
				changed = True
			if allow_desk:
				if _apply_pos2_only_module_blocks(user_doc):
					changed = True
			elif user_doc.block_modules:
				user_doc.set("block_modules", [])
				changed = True
			if not cint(user_doc.enabled):
				user_doc.enabled = 1
				changed = True
		else:
			if user_doc.user_type != "Website User":
				user_doc.user_type = "Website User"
				changed = True
			if user_doc.block_modules:
				user_doc.set("block_modules", [])
				changed = True
			if cint(user_doc.enabled):
				user_doc.enabled = 0
				changed = True

	if changed:
		prev_flag = frappe.flags.get("in_pos2_role_sync")
		frappe.flags.in_pos2_role_sync = True
		try:
			user_doc.save(ignore_permissions=True)
		finally:
			frappe.flags.in_pos2_role_sync = prev_flag

	frappe.clear_cache(user=doc.user)
	if not is_active and get_sessions_to_clear(doc.user, force=True):
		clear_sessions(user=doc.user, force=True)


def resync_users_for_role_profile(profile_name: str) -> int:
	if not profile_name or not frappe.db.has_column("POS 2 User Access", "role_profile"):
		return 0
	names = frappe.get_all(
		"POS 2 User Access",
		filters={"role_profile": profile_name},
		pluck="name",
		limit=0,
	)
	for name in names:
		ua_doc = frappe.get_doc("POS 2 User Access", name)
		resolve_user_access_role_profile(ua_doc)
		frappe.db.set_value(
			"POS 2 User Access",
			ua_doc.name,
			{"role_level": ua_doc.role_level, "all_outlets": cint(ua_doc.all_outlets)},
			update_modified=False,
		)
		sync_user_access_lifecycle(ua_doc)
	return len(names)


@frappe.whitelist(methods=["POST"])
def provision_new_pos2_user(
	email: str,
	full_name: str,
	password: str,
	role_profile: str | None = None,
	role_level: str | None = None,
	outlets: list | str | None = None,
	all_outlets: int = 0,
) -> dict:
	"""Atomically create Frappe User + POS 2 User Access; shared by Desk dialog and SPA."""
	try:
		access = _require_user_manager()
		clean_email = require_str(email, "Email").lower()
		validate_email_address(clean_email, throw=True)
		clean_full_name = require_str(full_name, "Nama lengkap")
		validated_password = validate_pos2_password(password)

		clean_profile = optional_str(role_profile, "Role Profile")
		clean_role = optional_str(role_level, "Role")
		all_outlets_flag = parse_flag(all_outlets, "Akses semua outlet")

		payload: dict = {
			"doctype": "POS 2 User Access",
			"user": clean_email,
			"is_active": 1,
		}
		if clean_profile:
			payload["role_profile"] = clean_profile
		elif clean_role:
			payload["role_level"] = clean_role
			payload["all_outlets"] = all_outlets_flag
		else:
			frappe.throw(_("Role Profile wajib dipilih."), frappe.ValidationError)

		candidate = frappe.get_doc(payload)
		resolve_user_access_role_profile(candidate)
		if not cint(candidate.all_outlets):
			clean_outlets = parse_and_validate_outlets(outlets)
			if not clean_outlets:
				frappe.throw(_("Minimal satu outlet wajib dipilih."), frappe.ValidationError)
			candidate.set("outlets", [{"outlet": code} for code in clean_outlets])
		else:
			clean_outlets = []

		validate_user_access_actor(candidate)

		if frappe.db.exists("User", clean_email):
			if not access["is_global_admin"]:
				frappe.throw(_("Email sudah terdaftar — hubungi Admin."), frappe.PermissionError)
			if frappe.db.exists("POS 2 User Access", clean_email):
				frappe.throw(_("Pengguna sudah terdaftar di POS 2."), frappe.DuplicateEntryError)
			frappe.throw(
				_("Email sudah terdaftar sebagai akun sistem lain dan tidak dapat diambil alih."),
				frappe.ValidationError,
			)

		savepoint = "pos2_create_user"
		frappe.db.savepoint(savepoint)
		try:
			user_doc = frappe.get_doc(
				{
					"doctype": "User",
					"email": clean_email,
					"first_name": clean_full_name,
					"user_type": "Website User",
					"send_welcome_email": 0,
					"enabled": 1,
				}
			).insert(ignore_permissions=True)
			canonical_user = user_doc.name
			candidate.user = canonical_user
			_apply_user_password(canonical_user, validated_password, revoke_sessions=False)
			ua_doc = candidate.insert(ignore_permissions=True)
		except Exception:
			frappe.db.rollback(save_point=savepoint)
			raise

		user_row = frappe.db.get_value(
			"User", canonical_user, ["name", "full_name", "email", "enabled"], as_dict=True
		)
		return {
			"user": ua_doc.user,
			"full_name": (user_row.full_name if user_row else canonical_user) or canonical_user,
			"email": (user_row.email if user_row else canonical_user) or canonical_user,
			"enabled": bool(cint(user_row.enabled)) if user_row else True,
			"role_profile": ua_doc.get("role_profile"),
			"role_level": ua_doc.role_level,
			"all_outlets": bool(cint(ua_doc.all_outlets)),
			"outlets": clean_outlets,
			"is_active": bool(cint(ua_doc.is_active)),
			"is_self": ua_doc.user == frappe.session.user,
			"is_system_manager": False,
		}
	finally:
		frappe.local.form_dict.pop("password", None)
		frappe.local.form_dict.pop("new_password", None)


@frappe.whitelist(methods=["POST"])
def update_pos2_user(
	user: str,
	full_name: str | None = None,
	role_level: str | None = None,
	outlets: list | str | None = None,
	all_outlets: int | None = None,
	is_active: int | None = None,
	role_profile: str | None = None,
	new_password: str | None = None,
) -> dict:
	"""Update POS 2 User Access, optional full_name, and optional password; shared by Desk and SPA."""
	try:
		access = _require_user_manager()
		clean_user = require_str(user, "Pengguna")
		precheck_user = frappe.db.get_value("User", clean_user, "name") or clean_user
		block_protected_target(access, precheck_user)
		if not frappe.db.exists("POS 2 User Access", clean_user):
			frappe.throw(
				_("Akses pengguna POS 2 '{0}' tidak ditemukan.").format(clean_user),
				frappe.DoesNotExistError,
			)

		ua_doc = frappe.get_doc("POS 2 User Access", clean_user)
		canonical_user = ua_doc.user
		block_protected_target(access, canonical_user)
		validate_user_access_actor(ua_doc)

		if role_profile is not None:
			ua_doc.role_profile = require_str(role_profile, "Role Profile")
		if role_level is not None:
			clean_role = require_str(role_level, "Role")
			if clean_role not in LEGACY_AND_CURRENT_ROLES:
				frappe.throw(_("Role tidak valid: {0}.").format(clean_role), frappe.ValidationError)
			ua_doc.role_level = clean_role
		if all_outlets is not None:
			ua_doc.all_outlets = parse_flag(all_outlets, "Akses semua outlet")
		if outlets is not None:
			clean_outlets = parse_and_validate_outlets(outlets)
			ua_doc.set("outlets", [{"outlet": code} for code in clean_outlets])
		clean_full_name = require_str(full_name, "Nama lengkap") if full_name is not None else None
		validated_password: str | None = None
		if new_password is not None and str(new_password) != "":
			validated_password = validate_pos2_password(new_password)
		if is_active is not None:
			active_flag = parse_flag(is_active, "Status aktif")
			if (
				not access["is_system_manager"]
				and canonical_user.lower() == frappe.session.user.lower()
				and active_flag == 0
			):
				frappe.throw(
					_("Anda tidak dapat menonaktifkan akun Anda sendiri."),
					frappe.PermissionError,
				)
			ua_doc.is_active = active_flag

		# POS2UserAccess.validate & on_update enforce role_profile sync, outlet requirement,
		# actor scope authorization, User.enabled toggle, Desk isolation, and session revocation.
		ua_doc.save(ignore_permissions=True)

		if clean_full_name is not None:
			user_doc = frappe.get_doc("User", canonical_user)
			user_doc.first_name = clean_full_name
			user_doc.middle_name = ""
			user_doc.last_name = ""
			user_doc.save(ignore_permissions=True)

		if validated_password is not None:
			_apply_user_password(canonical_user, validated_password, revoke_sessions=True)

		user_row = frappe.db.get_value(
			"User", canonical_user, ["name", "full_name", "email", "enabled"], as_dict=True
		)
		is_sys_mgr = canonical_user.lower() == "administrator" or bool(
			frappe.db.exists(
				"Has Role",
				{"parent": canonical_user, "parenttype": "User", "role": "System Manager"},
			)
		)
		current_outlets = [row.outlet for row in (ua_doc.outlets or []) if row.outlet]
		return {
			"user": canonical_user,
			"full_name": (user_row.full_name if user_row else canonical_user) or canonical_user,
			"email": (user_row.email if user_row else canonical_user) or canonical_user,
			"enabled": bool(cint(user_row.enabled)) if user_row else False,
			"role_profile": ua_doc.get("role_profile"),
			"role_level": ua_doc.role_level,
			"all_outlets": bool(cint(ua_doc.all_outlets)),
			"outlets": list(dict.fromkeys(current_outlets)),
			"is_active": bool(cint(ua_doc.is_active)),
			"is_self": canonical_user == frappe.session.user,
			"is_system_manager": is_sys_mgr,
		}
	finally:
		frappe.local.form_dict.pop("new_password", None)
		frappe.local.form_dict.pop("password", None)


@frappe.whitelist(methods=["POST"])
def reset_pos2_user_password(
	user: str,
	new_password: str | None = None,
	password: str | None = None,
) -> dict:
	"""Reset password and revoke active sessions (keeping current if self); shared by Desk and SPA."""
	try:
		access = _require_user_manager()
		clean_user = require_str(user, "Pengguna")
		precheck_user = frappe.db.get_value("User", clean_user, "name") or clean_user
		block_protected_target(access, precheck_user)
		if not frappe.db.exists("POS 2 User Access", clean_user):
			frappe.throw(
				_("Akses pengguna POS 2 '{0}' tidak ditemukan.").format(clean_user),
				frappe.DoesNotExistError,
			)
		ua_doc = frappe.get_doc("POS 2 User Access", clean_user)
		canonical_user = ua_doc.user
		block_protected_target(access, canonical_user)
		validate_user_access_actor(ua_doc)
		raw_password = new_password if (new_password is not None and new_password != "") else password
		if raw_password is None and new_password == "":
			raw_password = ""
		validated_password = validate_pos2_password(raw_password)
		_apply_user_password(canonical_user, validated_password, revoke_sessions=True)
		return {"ok": True, "user": canonical_user}
	finally:
		frappe.local.form_dict.pop("new_password", None)
		frappe.local.form_dict.pop("password", None)


def migrate_existing_user_access_profiles() -> dict:
	"""Migrate legacy POS 2 User Access rows (including POS 2 Manager -> Admin Outlet)."""
	if not frappe.db.table_exists("POS 2 User Access") or not frappe.db.has_column(
		"POS 2 User Access", "role_profile"
	):
		return {"migrated": 0}
	rows = frappe.get_all(
		"POS 2 User Access",
		fields=["name", "user", "role_profile", "role_level", "all_outlets", "is_active"],
		limit=0,
	)
	migrated = 0
	for row in rows:
		target_profile = (row.role_profile or "").strip()
		if not target_profile or row.role_level == ROLE_MANAGER:
			if row.role_level == ROLE_ADMIN and cint(row.all_outlets):
				target_profile = PROFILE_ADMIN
			elif row.role_level in (ROLE_ADMIN, ROLE_OUTLET_ADMIN, ROLE_MANAGER):
				target_profile = PROFILE_ADMIN_OUTLET
			else:
				target_profile = PROFILE_CASHIER
			ua_doc = frappe.get_doc("POS 2 User Access", row.name)
			ua_doc.role_profile = target_profile
			resolve_user_access_role_profile(ua_doc)
			frappe.db.set_value(
				"POS 2 User Access",
				ua_doc.name,
				{
					"role_profile": ua_doc.role_profile,
					"role_level": ua_doc.role_level,
					"all_outlets": cint(ua_doc.all_outlets),
				},
				update_modified=False,
			)
			sync_user_access_lifecycle(ua_doc)
			migrated += 1
	return {"migrated": migrated}


def validate_password_strength(password: object) -> str:
	if not isinstance(password, str) or not password.strip() or len(password) < MIN_PASSWORD_LEN:
		frappe.throw(
			_("Kata sandi minimal {0} karakter dan tidak boleh hanya spasi.").format(MIN_PASSWORD_LEN),
			frappe.ValidationError,
		)
	return password


def validate_pos2_password(password: object) -> str:
	return validate_password_strength(password)


def _clear_login_failed_cache(canonical_user: str) -> None:
	try:
		delete_login_failed_cache(canonical_user)
	except Exception:
		pass
	try:
		frappe.cache.hdel("login_failed_time", canonical_user)
	except Exception:
		pass


def _reset_user_password_metadata(canonical_user: str) -> None:
	updates: dict[str, object] = {
		"last_password_reset_date": frappe.utils.today(),
		"reset_password_key": "",
	}
	for col in ("last_reset_password_key_generated_on", "reset_password_key_generated_on"):
		if frappe.db.has_column("User", col):
			updates[col] = None
	frappe.db.set_value("User", canonical_user, updates, update_modified=False)
	_clear_login_failed_cache(canonical_user)


def _apply_user_password(
	canonical_user: str,
	validated_password: str,
	*,
	revoke_sessions: bool = True,
) -> None:
	update_password(canonical_user, validated_password, logout_all_sessions=False)
	_reset_user_password_metadata(canonical_user)
	frappe.clear_cache(user=canonical_user)
	if revoke_sessions:
		is_self = canonical_user.lower() == (frappe.session.user or "").lower()
		clear_sessions(user=canonical_user, keep_current=is_self, force=True)


def parse_and_validate_outlets(raw_outlets) -> list[str]:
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
			frappe.throw(
				_("Outlet tidak ditemukan: {0}.").format(", ".join(missing)),
				frappe.ValidationError,
			)
	return unique


def block_protected_target(access: dict, target_user: str) -> None:
	target_lower = target_user.lower()
	if not access["is_global_admin"] and target_lower == frappe.session.user.lower():
		frappe.throw(_("Anda tidak dapat mengubah akun Anda sendiri."), frappe.PermissionError)
	if not access["is_system_manager"] and (
		target_lower == "administrator" or "System Manager" in frappe.get_roles(target_user)
	):
		frappe.throw(_("Anda tidak memiliki izin untuk mengubah akun ini."), frappe.PermissionError)


def _require_user_manager() -> dict:
	access = get_user_access()
	if not access or not has_capability(access, "can_manage_outlet_users"):
		frappe.throw(_("Role Anda tidak mencukupi untuk aksi ini."), frappe.PermissionError)
	return access


def _derive_role_level_from_profile(profile_row) -> str:
	if cint(profile_row.can_manage_global_admin) and cint(profile_row.all_outlets):
		return ROLE_ADMIN
	if cint(profile_row.can_manage_outlet_settings) or cint(profile_row.can_manage_outlet_users):
		return ROLE_OUTLET_ADMIN
	if any(
		cint(profile_row.get(key))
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
		return ROLE_MANAGER
	return ROLE_CASHIER


def _infer_profile_from_legacy_role(role_level: str, all_outlets: bool) -> str | None:
	if role_level == ROLE_ADMIN and all_outlets:
		return PROFILE_ADMIN
	if role_level in (ROLE_ADMIN, ROLE_OUTLET_ADMIN):
		return PROFILE_ADMIN_OUTLET
	if role_level == ROLE_CASHIER:
		return PROFILE_CASHIER
	return None


def _desired_frappe_role(doc) -> str:
	if doc.get("role_profile") and frappe.db.table_exists("POS 2 Role Profile"):
		row = frappe.db.get_value(
			"POS 2 Role Profile",
			doc.role_profile,
			["can_manage_global_admin", "allow_desk_access"],
			as_dict=True,
		)
		if row:
			if cint(row.can_manage_global_admin):
				return ROLE_ADMIN
			if cint(row.allow_desk_access):
				return ROLE_OUTLET_ADMIN
			return ROLE_CASHIER
	return doc.role_level


def _doc_allows_desk_access(doc) -> bool:
	if doc.get("role_profile") and frappe.db.table_exists("POS 2 Role Profile"):
		val = frappe.db.get_value("POS 2 Role Profile", doc.role_profile, "allow_desk_access")
		if val is not None:
			return bool(cint(val))
	return doc.role_level in (ROLE_ADMIN, ROLE_OUTLET_ADMIN)


def _is_pure_pos2_user_doc(user_doc) -> bool:
	if user_doc.name in ("Administrator", "Guest"):
		return False
	persisted_roles = {row.role for row in (user_doc.roles or []) if row.role}
	excluded = set(_EXCLUDED_COEXISTENCE_ROLES)
	default_portal_role = (
		frappe.db.get_single_value("Portal Settings", "default_role")
		if frappe.db.exists("DocType", "Portal Settings")
		else None
	)
	if default_portal_role:
		excluded.add(default_portal_role)
	return not (persisted_roles - excluded)


def _apply_pos2_only_module_blocks(user_doc) -> bool:
	all_modules = frappe.get_all("Module Def", pluck="name", limit=0)
	desired_blocked = sorted(mod for mod in all_modules if mod != POS2_MODULE_NAME)
	current_blocked = sorted(row.module for row in (user_doc.block_modules or []) if row.module)
	if current_blocked == desired_blocked:
		return False
	user_doc.set("block_modules", [{"module": mod} for mod in desired_blocked])
	return True
