import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from ropi_pos_2.naming_policy import normalize_naming_series_rows
from ropi_pos_2.provisioning import validate_settings_logo
from ropi_pos_2.security import require_global_admin
from ropi_pos_2.shift_slot_policy import normalize_shift_slot_rows
from ropi_pos_2.sku_policy import normalize_sku_prefix_rows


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
		self.app_logo = validate_settings_logo(self.app_logo)
		if cint(self.min_supported_apk_version_code) < 1:
			frappe.throw(
				_("Versi minimum APK harus minimal 1."),
				frappe.ValidationError,
			)
		if self.get("sku_prefixes"):
			self.set("sku_prefixes", normalize_sku_prefix_rows(self.get("sku_prefixes")))
		if self.get("naming_series"):
			self.set("naming_series", normalize_naming_series_rows(self.get("naming_series")))
		if self.get("shift_slots"):
			self.set("shift_slots", normalize_shift_slot_rows(self.get("shift_slots")))
