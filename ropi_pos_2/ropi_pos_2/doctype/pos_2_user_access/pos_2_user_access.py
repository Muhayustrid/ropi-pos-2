import frappe
from frappe.model.document import Document

from ropi_pos_2.install import ALL_ROLES, ROLE_ADMIN
from ropi_pos_2.security import validate_user_access_actor


class POS2UserAccess(Document):
	def validate(self):
		if not self.is_new():
			existing_user = frappe.db.get_value("POS 2 User Access", self.name, "user")
			if existing_user and existing_user != self.user:
				frappe.throw(
					"User pada POS 2 User Access tidak dapat diubah.",
					frappe.CannotChangeConstantError,
				)
		validate_user_access_actor(self)
		if self.role_level not in ALL_ROLES:
			frappe.throw(
				f"Role level tidak valid: {self.role_level}.",
				frappe.ValidationError,
			)
		if self.all_outlets and self.role_level != ROLE_ADMIN:
			frappe.throw(
				"Akses semua outlet hanya diizinkan untuk POS 2 Admin.",
				frappe.ValidationError,
			)
		seen = set()
		for row in self.outlets or []:
			if row.outlet in seen:
				frappe.throw(
					f"Outlet '{row.outlet}' sudah dipilih lebih dari satu kali.",
					frappe.ValidationError,
				)
			seen.add(row.outlet)

	def on_update(self):
		desired = {self.role_level} if self.is_active else set()
		_sync_pos2_roles(self.user, desired)

	def on_trash(self):
		if not (
			frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch
		):
			validate_user_access_actor(self)
		_sync_pos2_roles(self.user, set())


def _sync_pos2_roles(user_name: str, desired_roles: set[str]) -> None:
	if frappe.flags.get("in_pos2_role_sync") or not frappe.db.exists("User", user_name):
		return
	user_doc = frappe.get_doc("User", user_name)
	existing = {row.role for row in user_doc.roles if row.role in ALL_ROLES}
	if existing == desired_roles:
		return

	user_doc.roles = [row for row in user_doc.roles if row.role not in ALL_ROLES]
	for role in sorted(desired_roles):
		user_doc.append("roles", {"role": role})

	prev_flag = frappe.flags.get("in_pos2_role_sync")
	frappe.flags.in_pos2_role_sync = True
	try:
		user_doc.save(ignore_permissions=True)
	finally:
		frappe.flags.in_pos2_role_sync = prev_flag
