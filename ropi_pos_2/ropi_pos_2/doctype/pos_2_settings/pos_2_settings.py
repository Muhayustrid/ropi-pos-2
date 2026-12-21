import frappe
from frappe.model.document import Document
from frappe.utils import cint


from ropi_pos_2.security import require_global_admin


class POS2Settings(Document):
	def validate(self):
		if not (
			frappe.flags.in_install
			or frappe.flags.in_migrate
			or frappe.flags.in_patch
			or self.flags.ignore_permissions
		):
			require_global_admin(frappe.session.user)
		self.app_name = (self.app_name or "").strip() or "ROPI POS 2"
		if cint(self.min_supported_apk_version_code) < 1:
			frappe.throw(
				"Versi minimum APK harus minimal 1.",
				frappe.ValidationError,
			)
