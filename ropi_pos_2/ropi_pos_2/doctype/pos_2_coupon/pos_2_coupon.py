import frappe
from frappe.model.document import Document

from ropi_pos_2.validation import (
	normalize_code,
	validate_discount_rule,
	validate_non_negative,
	validate_unique_per_outlet,
)


def on_doctype_update():
	frappe.db.add_unique("POS 2 Coupon", ["outlet", "coupon_code"])


class POS2Coupon(Document):
	def validate(self):
		self.coupon_code = normalize_code(self.coupon_code)
		validate_unique_per_outlet(self, "coupon_code", "Kode kupon")
		validate_discount_rule(self)
		validate_non_negative(self.max_uses, "Maksimum pemakaian")
		validate_non_negative(self.used_count, "Jumlah pemakaian")
