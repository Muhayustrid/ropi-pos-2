import frappe
from frappe.model.document import Document

from ropi_pos_2.validation import validate_discount_rule, validate_same_outlet

VALID_SCOPES = ("Order", "Category", "Product")


class POS2Promo(Document):
	def validate(self):
		self.promo_name = (self.promo_name or "").strip()
		if self.scope not in VALID_SCOPES:
			frappe.throw(f"Cakupan promo tidak valid: {self.scope}.", frappe.ValidationError)

		if self.scope == "Order":
			self.target_category = None
			self.target_product = None
		elif self.scope == "Category":
			self.target_product = None
		elif self.scope == "Product":
			self.target_category = None

		validate_same_outlet(
			self.outlet, "POS 2 Category", self.target_category, "Target kategori promo"
		)
		validate_same_outlet(
			self.outlet, "POS 2 Product", self.target_product, "Target produk promo"
		)
		if self.scope == "Category" and not self.target_category:
			frappe.throw(
				"Target kategori wajib diisi untuk promo bercakupan Category.",
				frappe.ValidationError,
			)
		if self.scope == "Product" and not self.target_product:
			frappe.throw(
				"Target produk wajib diisi untuk promo bercakupan Product.",
				frappe.ValidationError,
			)
		validate_discount_rule(self)
