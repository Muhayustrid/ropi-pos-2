import frappe
from frappe.model.document import Document

from ropi_pos_2.validation import validate_positive, validate_same_outlet


def on_doctype_update():
	frappe.db.add_index("POS 2 Expense", ["outlet", "expense_date"])


class POS2Expense(Document):
	def validate(self):
		self.expense_no = (self.expense_no or "").strip() or None
		self.description = (self.description or "").strip()
		self.payment_method_name = (self.payment_method_name or "").strip()
		if not self.created_by:
			self.created_by = frappe.session.user

		validate_positive(self.amount, "Nominal pengeluaran")
		validate_same_outlet(self.outlet, "POS 2 Expense Category", self.category, "Kategori pengeluaran")
