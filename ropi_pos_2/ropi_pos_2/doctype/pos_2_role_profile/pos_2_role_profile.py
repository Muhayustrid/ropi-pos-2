import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from ropi_pos_2.security import require_global_admin

PROTECTED_DEFAULT_PROFILES = frozenset({"Admin", "Admin Outlet", "Cashier"})
CAPABILITY_FIELDS = (
	"can_sell",
	"can_join_shift",
	"can_view_hpp",
	"can_manage_catalog",
	"can_copy_erpnext_items",
	"can_manage_global_price_lists",
	"can_manage_inventory",
	"can_manage_purchasing",
	"can_manage_expenses",
	"can_view_reports",
	"can_manage_outlet_settings",
	"can_manage_outlet_users",
	"can_manage_global_admin",
)


class POS2RoleProfile(Document):
	def validate(self):
		self._enforce_admin_guard()
		self.role_name = (self.role_name or "").strip()
		if not self.role_name:
			frappe.throw(_("Nama Role wajib diisi."), frappe.ValidationError)

		if cint(self.can_manage_global_admin):
			self.all_outlets = 1
			self.allow_desk_access = 1
			for field in CAPABILITY_FIELDS:
				self.set(field, 1)

		if cint(self.all_outlets) and not cint(self.can_manage_global_admin):
			frappe.throw(
				_("Akses Semua Outlet hanya diizinkan untuk role dengan hak Admin Global."),
				frappe.ValidationError,
			)

		if self.role_name == "Cashier":
			self.is_cashier_role = 1
			self.all_outlets = 0
			self.can_manage_global_admin = 0
		elif self.role_name == "Admin":
			self.is_cashier_role = 0
			self.all_outlets = 1
			self.allow_desk_access = 1
			self.can_manage_global_admin = 1

	def on_update(self):
		if frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch:
			return
		from ropi_pos_2.provisioning import resync_users_for_role_profile

		resync_users_for_role_profile(self.name)

	def on_trash(self):
		self._enforce_admin_guard()
		if cint(self.is_system_default) or self.name in PROTECTED_DEFAULT_PROFILES:
			frappe.throw(
				_("Role bawaan '{0}' tidak dapat dihapus.").format(self.name),
				frappe.ValidationError,
			)
		assigned = frappe.db.count("POS 2 User Access", {"role_profile": self.name})
		if assigned:
			frappe.throw(
				_(
					"Role '{0}' masih digunakan oleh {1} akun pengguna. Ubah role pengguna tersebut terlebih dahulu."
				).format(self.name, assigned),
				frappe.ValidationError,
			)

	def _enforce_admin_guard(self):
		if (
			frappe.flags.in_install
			or frappe.flags.in_migrate
			or frappe.flags.in_patch
			or self.flags.ignore_permissions
		):
			return
		require_global_admin(frappe.session.user)
