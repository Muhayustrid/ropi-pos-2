import frappe
from frappe.model.document import Document
from frappe.utils import cint


class POS2Settings(Document):
	def validate(self):
		self.app_name = (self.app_name or "").strip() or "ROPI POS 2"
		if cint(self.min_supported_apk_version_code) < 1:
			frappe.throw(
				"Versi minimum APK harus minimal 1.",
				frappe.ValidationError,
			)
