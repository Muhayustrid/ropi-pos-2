import frappe
from frappe.model.document import Document
from frappe.utils import now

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
		if not self.is_active and self.is_default:
			self.is_default = 0

	def on_update(self):
		if not self.is_default:
			return
		# Query builder avoids triggering on_update recursion on sibling methods.
		pm = frappe.qb.DocType("POS 2 Payment Method")
		(
			frappe.qb.update(pm)
			.set(pm.is_default, 0)
			.set(pm.modified, now())
			.where((pm.outlet == self.outlet) & (pm.name != self.name) & (pm.is_default == 1))
		).run()
