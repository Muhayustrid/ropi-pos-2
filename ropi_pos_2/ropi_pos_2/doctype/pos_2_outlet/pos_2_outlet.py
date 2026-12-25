import frappe
from frappe.model.document import Document
from frappe.utils import cint

from ropi_pos_2.security import get_user_access
from ropi_pos_2.validation import normalize_code, validate_pct

VALID_ROUNDING_STEPS = ("0", "100", "500", "1000")
VALID_HQ_BRIDGE_MODES = ("Off", "Remote REST API", "Same-Site")


class POS2Outlet(Document):
	def before_naming(self):
		# Normalize before autoname so doc.name matches the uppercased outlet_code.
		self.outlet_code = normalize_code(self.outlet_code)

	def validate(self):
		self._validate_global_admin_fields()
		self.outlet_code = normalize_code(self.outlet_code)
		if not self.outlet_code:
			frappe.throw("Kode outlet wajib diisi.", frappe.ValidationError)
		self.outlet_name = (self.outlet_name or "").strip()

		self._validate_rounding()
		validate_pct(self.max_cashier_discount_pct, "Batas diskon kasir (%)")
		validate_pct(self.tax_pct, "Pajak (%)")
		validate_pct(self.service_charge_pct, "Service charge (%)")
		self._validate_hq_bridge()
		self._validate_active_price_list()

	def _validate_global_admin_fields(self):
		if self.is_new() or (
			frappe.flags.in_install
			or frappe.flags.in_migrate
			or frappe.flags.in_patch
			or self.flags.ignore_permissions
		):
			return
		previous = frappe.db.get_value(
			self.doctype,
			self.name,
			["is_training", "is_active"],
			as_dict=True,
		)
		if not previous:
			return
		if cint(previous.is_training) == cint(self.is_training) and cint(
			previous.is_active
		) == cint(self.is_active):
			return
		access = get_user_access(frappe.session.user)
		if not access or not access["is_global_admin"]:
			frappe.throw(
				"Hanya Admin global POS 2 yang dapat mengubah status training atau aktif outlet.",
				frappe.PermissionError,
			)

	def _validate_rounding(self):
		self.rounding_step = str(
			self.rounding_step if self.rounding_step not in (None, "") else "0"
		)
		if self.rounding_step not in VALID_ROUNDING_STEPS:
			frappe.throw(
				"Langkah pembulatan harus salah satu dari: 0, 100, 500, 1000.",
				frappe.ValidationError,
			)

	def _validate_hq_bridge(self):
		self.hq_bridge_mode = self.hq_bridge_mode or "Off"
		if self.hq_bridge_mode not in VALID_HQ_BRIDGE_MODES:
			frappe.throw(
				f"Mode HQ Bridge tidak valid: {self.hq_bridge_mode}.",
				frappe.ValidationError,
			)
		self.hq_base_url = (self.hq_base_url or "").strip()
		self.hq_customer_name = (self.hq_customer_name or "").strip()

		if self.hq_bridge_mode == "Remote REST API":
			if not self.hq_base_url:
				frappe.throw(
					"HQ Base URL wajib diisi untuk mode Remote REST API.",
					frappe.ValidationError,
				)
			if not self.hq_customer_name:
				frappe.throw(
					"HQ Customer Name wajib diisi untuk mode Remote REST API.",
					frappe.ValidationError,
				)
		elif self.hq_bridge_mode == "Same-Site" and not self.hq_customer_name:
			frappe.throw(
				"HQ Customer Name wajib diisi untuk mode Same-Site.",
				frappe.ValidationError,
			)

	def _validate_active_price_list(self):
		pl_name = (self.active_price_list or "").strip()
		if not pl_name:
			self.active_price_list = None
			return
		pl_row = frappe.db.get_value(
			"POS 2 Price List",
			pl_name,
			["name", "outlet", "is_active"],
			as_dict=True,
		)
		if not pl_row:
			frappe.throw(
				f"Price list '{pl_name}' tidak ditemukan.",
				frappe.ValidationError,
			)
		if pl_row.outlet != self.name:
			frappe.throw(
				f"Price list '{pl_name}' bukan milik outlet {self.name}.",
				frappe.ValidationError,
			)
		if not cint(pl_row.is_active):
			frappe.throw(
				"Price list yang nonaktif tidak dapat digunakan sebagai harga aktif kasir.",
				frappe.ValidationError,
			)
		self.active_price_list = pl_row.name

	def on_trash(self):
		if cint(frappe.db.get_value(self.doctype, self.name, "is_training") or 0):
			return
		if frappe.db.exists("POS 2 Order", {"outlet": self.name}) or frappe.db.exists(
			"POS 2 Shift", {"outlet": self.name}
		):
			frappe.throw(
				"Outlet non-training yang memiliki riwayat transaksi atau shift tidak dapat dihapus. Nonaktifkan outlet sebagai gantinya.",
				frappe.ValidationError,
			)
