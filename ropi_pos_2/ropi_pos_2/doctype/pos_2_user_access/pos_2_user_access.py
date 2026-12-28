import frappe
from frappe.model.document import Document

from ropi_pos_2.provisioning import sync_user_access_lifecycle, validate_user_access_invariants
from ropi_pos_2.security import validate_user_access_actor


class POS2UserAccess(Document):
	def validate(self):
		validate_user_access_invariants(self)

	def on_update(self):
		sync_user_access_lifecycle(self, removed=False)

	def on_trash(self):
		if not (
			frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch
		):
			validate_user_access_actor(self)
		sync_user_access_lifecycle(self, removed=True)
