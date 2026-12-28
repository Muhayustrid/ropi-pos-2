import frappe
from frappe.auth import LoginManager, should_run_2fa
from frappe.utils import cint, flt, getdate, now_datetime, nowdate

from ropi_pos_2.access_policy import (
	ROLE_CASHIER,
	ROLE_MANAGER,
	can_view_hpp,
	get_allowed_outlets,
	get_user_access,
	has_capability,
	has_min_role,
	require_outlet_access,
)
from ropi_pos_2.api.finance import build_pnl_report
from ropi_pos_2.desk_guard import resolve_login_redirect
from ropi_pos_2.provisioning import compute_outlet_readiness
from ropi_pos_2.shift_lifecycle import get_active_shift_for_user, get_outlet_open_shift
from ropi_pos_2.validation import normalize_code

ACTIVE_OUTLET_DEFAULT_KEY = "ropi_pos_2_active_outlet"
DEFAULT_APP_NAME = "ROPI POS 2"

OUTLET_OPERATIONAL_FIELDS = (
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
	"require_cashier_refund_code",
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

# Permlevel-1 fields for Manager/Admin only; never include hq_api_key or hq_api_secret.
OUTLET_MANAGEMENT_FIELDS = (
	*OUTLET_OPERATIONAL_FIELDS,
	"refund_code_auto_mode",
	"refund_code_length",
	"hq_bridge_mode",
	"hq_base_url",
	"hq_customer_name",
	"hq_auto_submit_so",
)

ACTIVE_SHIFT_FIELDS = (
	"name",
	"outlet",
	"cashier",
	"shift_label",
	"status",
	"opened_at",
	"opening_cash",
	"total_orders",
	"total_net_sales",
)


@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
def get_branding() -> dict:
	app_name = frappe.db.get_single_value("POS 2 Settings", "app_name") or DEFAULT_APP_NAME
	app_logo = frappe.db.get_single_value("POS 2 Settings", "app_logo") or None
	return {
		"app_name": app_name,
		"app_logo": app_logo,
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def login(usr: str, pwd: str, redirect_to: str | None = None) -> dict:
	try:
		if frappe.get_system_settings("disable_user_pass_login"):
			frappe.throw("Login dengan username dan kata sandi tidak diizinkan.", frappe.AuthenticationError)

		clean_usr = usr.strip() if isinstance(usr, str) else ""
		if not clean_usr or not isinstance(pwd, str) or not pwd:
			frappe.throw("Username dan kata sandi wajib diisi.", frappe.AuthenticationError)

		login_manager = _get_login_manager()
		login_manager.run_trigger("before_login")
		login_manager.authenticate(user=clean_usr, pwd=pwd)

		# Check POS 2 access only after authenticate() to avoid account enumeration.
		if not get_user_access(login_manager.user):
			frappe.throw("Anda tidak memiliki akses POS 2.", frappe.PermissionError)

		if should_run_2fa(login_manager.user):
			frappe.throw(
				"Akun ini memerlukan autentikasi dua faktor (2FA) yang belum didukung di halaman ini.",
				frappe.AuthenticationError,
			)

		if login_manager.force_user_to_reset_password():
			frappe.throw(
				"Kata sandi Anda telah kedaluwarsa. Silakan reset kata sandi.",
				frappe.AuthenticationError,
			)

		frappe.clear_cache(user=login_manager.user)
		frappe.local.form_dict.pop("pwd", None)
		login_manager.post_login()
		# Strip Desk redirect keys added by post_login() so clients rely on message.redirect_to.
		frappe.local.response.pop("home_page", None)
		frappe.local.response.pop("redirect_to", None)

		return {
			"user": frappe.session.user,
			"redirect_to": resolve_login_redirect(
				frappe.session.user,
				redirect_to=redirect_to,
				from_pos2_login=True,
			),
			"csrf_token": frappe.sessions.get_csrf_token(),
		}
	finally:
		frappe.local.form_dict.pop("pwd", None)


@frappe.whitelist(methods=["POST"])
def logout() -> dict:
	_get_login_manager().logout()
	return {"ok": True}


@frappe.whitelist(methods=["GET", "POST"])
def get_context(outlet: str | None = None) -> dict:
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw("Silakan masuk terlebih dahulu.", frappe.AuthenticationError)

	access = get_user_access(user)
	if not access:
		frappe.throw("Anda tidak memiliki akses POS 2.", frappe.PermissionError)

	outlets = _get_allowed_active_outlets(access)
	active_outlet = _resolve_active_outlet(user, outlet, outlets)
	active_shift = (
		get_active_shift_for_user(active_outlet["name"], user=user, access=access)
		if active_outlet
		else None
	)
	outlet_open_shift = (
		get_outlet_open_shift(active_outlet["name"])
		if active_outlet
		else None
	)

	readiness = compute_outlet_readiness(active_outlet["name"]) if active_outlet else None

	return {
		"user": _build_user_payload(user, access),
		"branding": get_branding(),
		"settings": {
			"min_supported_apk_version_code": _get_min_supported_apk_version_code(),
		},
		"outlets": outlets,
		"active_outlet": active_outlet,
		"active_shift": active_shift,
		"outlet_open_shift": outlet_open_shift,
		"readiness": readiness,
		"server_now": str(now_datetime()),
		"csrf_token": frappe.sessions.get_csrf_token(),
	}


@frappe.whitelist(methods=["GET", "POST"])
def get_dashboard_summary(outlet: str) -> dict:
	user = frappe.session.user
	clean_outlet = normalize_code(outlet.strip() if isinstance(outlet, str) else "")
	access = require_outlet_access(clean_outlet, min_role=ROLE_CASHIER, user=user)

	today_str = nowdate()
	day_start = f"{today_str} 00:00:00"
	day_end = f"{today_str} 23:59:59"

	order_rows = frappe.get_all(
		"POS 2 Order",
		filters={
			"outlet": clean_outlet,
			"status": ["in", ["Paid", "Returned"]],
			"order_datetime": ["between", [day_start, day_end]],
		},
		fields=["status", "is_return", "grand_total"],
		limit=0,
	)
	paid_sales = sum(
		flt(row.grand_total)
		for row in order_rows
		if row.status == "Paid" and not cint(row.is_return)
	)
	return_sales = sum(
		abs(flt(row.grand_total))
		for row in order_rows
		if row.status == "Returned"
	)
	today_sales = paid_sales - return_sales
	today_orders = sum(
		1 for row in order_rows if row.status == "Paid" and not cint(row.is_return)
	)
	pending_drafts = cint(
		frappe.db.count("POS 2 Order", {"outlet": clean_outlet, "status": "Draft"})
	)

	today_expenses = 0.0
	if has_capability(access, "can_manage_expenses") or has_capability(access, "can_view_reports") or has_capability(access, "can_sell"):
		exp_rows = frappe.get_all(
			"POS 2 Expense",
			filters={"outlet": clean_outlet, "expense_date": today_str},
			fields=["amount"],
			limit=0,
		)
		today_expenses = sum(flt(row.amount) for row in exp_rows)

	low_stock_products: list[dict] = []
	if (
		has_capability(access, "can_manage_inventory")
		or has_capability(access, "can_manage_catalog")
		or has_capability(access, "can_sell")
	):
		low_rows = frappe.get_all(
			"POS 2 Product",
			filters={
				"outlet": clean_outlet,
				"is_active": 1,
				"track_stock": 1,
				"current_stock": ["<=", 5],
			},
			fields=["name", "product_name", "sku", "unit", "current_stock", "price"],
			order_by="current_stock asc, product_name asc",
			limit=5,
		)
		unit_ids = list(dict.fromkeys(row.unit for row in low_rows if row.unit))
		unit_map: dict[str, str] = {}
		if unit_ids:
			for u in frappe.get_all(
				"POS 2 Unit",
				filters={"outlet": clean_outlet, "name": ["in", unit_ids]},
				fields=["name", "unit_name"],
				limit=len(unit_ids),
			):
				unit_map[u.name] = u.unit_name or u.name
		low_stock_products = [
			{
				"name": row.name,
				"product_name": row.product_name,
				"sku": row.sku or "",
				"current_stock": flt(row.current_stock),
				"unit_name": unit_map.get(row.unit, "") if row.unit else "",
				"price": flt(row.price),
			}
			for row in low_rows
		]

	show_hpp = can_view_hpp(access)
	order_fields = [
		"name",
		"order_no",
		"status",
		"is_return",
		"order_datetime",
		"customer",
		"buyer_name",
		"table_label",
		"payment_method_name",
		"grand_total",
	]
	if show_hpp:
		order_fields.extend(["total_hpp", "gross_profit"])

	recent_rows = frappe.get_all(
		"POS 2 Order",
		filters={"outlet": clean_outlet},
		fields=order_fields,
		order_by="order_datetime desc, creation desc",
		limit=5,
	)
	customer_ids = list(dict.fromkeys(row.customer for row in recent_rows if row.customer))
	customer_map: dict[str, str] = {}
	if customer_ids:
		for cust in frappe.get_all(
			"POS 2 Customer",
			filters={"outlet": clean_outlet, "name": ["in", customer_ids]},
			fields=["name", "customer_name"],
			limit=len(customer_ids),
		):
			customer_map[cust.name] = cust.customer_name or ""

	recent_orders: list[dict] = []
	for row in recent_rows:
		item = {
			"name": row.name,
			"order_no": row.order_no,
			"status": row.status,
			"is_return": cint(row.is_return),
			"order_datetime": str(row.order_datetime) if row.order_datetime else "",
			"customer_name": customer_map.get(row.customer, "") or row.buyer_name or "",
			"table_label": row.table_label or "",
			"payment_method_name": row.payment_method_name or "",
			"grand_total": flt(row.grand_total),
		}
		if show_hpp:
			item["total_hpp"] = flt(row.total_hpp)
			item["gross_profit"] = flt(row.gross_profit)
		recent_orders.append(item)

	kpis: dict = {
		"today_sales": today_sales,
		"today_orders": today_orders,
		"today_expenses": today_expenses,
		"pending_drafts": pending_drafts,
	}
	if show_hpp:
		today_date = getdate(today_str)
		pnl = build_pnl_report(clean_outlet, today_date, today_date, include_expenses=True)
		kpis.update(
			{
				"today_hpp": flt(pnl["total_hpp"]),
				"today_gross_profit": flt(pnl["gross_profit"]),
				"today_net_profit": flt(pnl["net_profit"]),
				"gross_margin_pct": flt(pnl["gross_margin_pct"]),
				"net_margin_pct": flt(pnl["net_margin_pct"]),
			}
		)

	return {
		"outlet": clean_outlet,
		"today": today_str,
		"server_now": str(now_datetime()),
		"readiness": compute_outlet_readiness(clean_outlet),
		"active_shift": get_active_shift_for_user(clean_outlet, user=user, access=access),
		"outlet_open_shift": get_outlet_open_shift(clean_outlet),
		"kpis": kpis,
		"low_stock_products": low_stock_products,
		"recent_orders": recent_orders,
	}


@frappe.whitelist(methods=["POST"])
def switch_outlet(outlet: str) -> dict:
	user = frappe.session.user
	cleaned = outlet.strip() if isinstance(outlet, str) else ""
	require_outlet_access(cleaned, min_role=ROLE_CASHIER, user=user)

	is_active = frappe.db.get_value("POS 2 Outlet", cleaned, "is_active")
	if not is_active:
		frappe.throw("Outlet tidak aktif atau tidak ditemukan.", frappe.ValidationError)

	frappe.defaults.set_user_default(ACTIVE_OUTLET_DEFAULT_KEY, cleaned, user=user)
	return get_context(outlet=cleaned)


def _get_min_supported_apk_version_code() -> int:
	raw_min = frappe.db.get_single_value("POS 2 Settings", "min_supported_apk_version_code")
	return max(1, cint(raw_min or 1))


def _get_login_manager() -> LoginManager:
	existing = getattr(frappe.local, "login_manager", None)
	if existing is not None:
		return existing
	return LoginManager()


def _get_allowed_active_outlets(access: dict) -> list[dict]:
	allowed = get_allowed_outlets(access["user"])
	filters: dict = {"is_active": 1}
	if allowed is not None:
		if not allowed:
			return []
		filters["name"] = ["in", allowed]

	is_manager_or_admin = has_capability(access, "can_manage_outlet_settings") or has_min_role(
		access, ROLE_MANAGER
	)
	fields = list(OUTLET_MANAGEMENT_FIELDS if is_manager_or_admin else OUTLET_OPERATIONAL_FIELDS)
	return frappe.get_all(
		"POS 2 Outlet",
		filters=filters,
		fields=fields,
		order_by="outlet_name asc, name asc",
	)


def _resolve_active_outlet(
	user: str,
	requested_outlet: str | None,
	outlets: list[dict],
) -> dict | None:
	outlet_map = {row["name"]: row for row in outlets}
	requested = requested_outlet.strip() if isinstance(requested_outlet, str) else None
	if requested:
		require_outlet_access(requested, min_role=ROLE_CASHIER, user=user)
		selected = outlet_map.get(requested)
		if not selected:
			frappe.throw("Outlet tidak aktif atau tidak ditemukan.", frappe.ValidationError)
		return selected

	default_outlet = frappe.defaults.get_user_default(ACTIVE_OUTLET_DEFAULT_KEY, user=user)
	if default_outlet and default_outlet in outlet_map:
		return outlet_map[default_outlet]

	return outlets[0] if outlets else None


def _get_active_shift(user: str, outlet: str) -> dict | None:
	rows = frappe.get_all(
		"POS 2 Shift",
		filters={"outlet": outlet, "cashier": user, "status": "Open"},
		fields=list(ACTIVE_SHIFT_FIELDS),
		order_by="opened_at desc, modified desc",
		limit=1,
	)
	return rows[0] if rows else None


def _build_user_payload(user: str, access: dict) -> dict:
	user_row = frappe.db.get_value(
		"User",
		user,
		["name", "full_name", "email", "user_image"],
		as_dict=True,
	)
	return {
		"name": user,
		"full_name": (user_row.full_name if user_row else user) or user,
		"email": (user_row.email if user_row else user) or user,
		"user_image": user_row.user_image if user_row else None,
		"role_profile": access.get("role_profile"),
		"role_level": access["role_level"],
		"all_outlets": access["all_outlets"],
		"is_global_admin": access["is_global_admin"],
		"is_system_manager": access["is_system_manager"],
		"allow_desk_access": bool(access.get("allow_desk_access")),
		"capabilities": dict(access.get("capabilities") or {}),
	}
