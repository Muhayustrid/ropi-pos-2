from urllib.parse import urlparse

import frappe

from ropi_pos_2.install import ALL_ROLES

POS2_HOME_PATH = "/ropi-pos-2"
_STANDARD_DEFAULT_ROLES = frozenset({"All", "Guest", *ALL_ROLES})


def is_pos2_desk_blocked(user: str | None = None) -> bool:
	user = user or getattr(getattr(frappe, "session", None), "user", None)
	if not user or user in ("Guest", "Administrator"):
		return False
	if "System Manager" in frappe.get_roles(user):
		return False
	return bool(frappe.db.exists("POS 2 User Access", {"user": user, "is_active": 1}))


def block_desk_for_pos2_users() -> None:
	request = getattr(frappe.local, "request", None)
	if not request:
		return
	if (getattr(request, "method", None) or "").upper() != "GET":
		return

	path = getattr(request, "path", None) or ""
	if not _is_desk_path(path):
		return

	headers = getattr(request, "headers", None) or {}
	accept = (headers.get("Accept") or "").lower()
	if accept and "text/html" not in accept and "*/*" not in accept:
		return

	user = getattr(getattr(frappe, "session", None), "user", None)
	if not is_pos2_desk_blocked(user):
		return

	frappe.local.flags.redirect_location = POS2_HOME_PATH
	raise frappe.Redirect


def resolve_login_redirect(
	user: str | None = None,
	redirect_to: str | None = None,
	from_pos2_login: bool = False,
) -> str:
	sanitized = _sanitize_redirect(redirect_to)
	if from_pos2_login:
		return sanitized or POS2_HOME_PATH

	user = user or getattr(getattr(frappe, "session", None), "user", None)
	if not user or user == "Guest":
		return sanitized or "/"

	non_pos2_roles = set(frappe.get_roles(user)) - _STANDARD_DEFAULT_ROLES
	if non_pos2_roles:
		if sanitized:
			return sanitized
		return POS2_HOME_PATH if is_pos2_desk_blocked(user) else "/app"

	if is_pos2_desk_blocked(user):
		return POS2_HOME_PATH
	return sanitized or "/"


def _is_desk_path(path: str) -> bool:
	return path == "/app" or path.startswith("/app/") or path == "/desk" or path.startswith("/desk/")


def _sanitize_redirect(redirect_to: str | None) -> str | None:
	if not redirect_to or not isinstance(redirect_to, str):
		return None
	candidate = redirect_to.strip()
	if not candidate or not candidate.startswith("/") or candidate.startswith("//"):
		return None
	if "\\" in candidate or any(ord(ch) < 32 for ch in candidate):
		return None
	parsed = urlparse(candidate)
	if parsed.scheme or parsed.netloc:
		return None
	return candidate
