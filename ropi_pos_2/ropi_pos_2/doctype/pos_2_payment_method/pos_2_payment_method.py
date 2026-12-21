import frappe
from frappe.model.document import Document

from ropi_pos_2.validation import validate_unique_per_outlet

VALID_PAYMENT_CATEGORIES = ("Tunai", "Transfer", "E-Wallet", "QRIS", "Kartu")


def on_doctype_update():
	frappe.db.add_unique("POS 2 Payment Method", ["outlet", "method_name"])


class POS2PaymentMethod(Document):
	def validate(self):
		self.method_name = (self.method_name or "").strip()
		if self.payment_category not in VALID_PAYMENT_CATEGORIES:
			frappe.throw(
				f"Kategori pembayaran tidak valid: {self.payment_category}.",
				frappe.ValidationError,
			)
		validate_unique_per_outlet(self, "method_name", "Nama metode pembayaran")

	def on_update(self):
		if not self.is_default:
			return
		# Direct SQL avoids triggering on_update recursion on sibling methods.
		frappe.db.sql(
			"""
			UPDATE `tabPOS 2 Payment Method`
			SET is_default = 0
			WHERE outlet = %s AND name != %s AND is_default = 1
			""",
			(self.outlet, self.name),
		)
