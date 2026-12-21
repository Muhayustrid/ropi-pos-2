import frappe
from frappe.model.document import Document

from ropi_pos_2.validation import validate_unique_per_outlet


def on_doctype_update():
	frappe.db.add_unique("POS 2 Expense Category", ["outlet", "category_name"])


class POS2ExpenseCategory(Document):
	def validate(self):
		self.category_name = (self.category_name or "").strip()
		validate_unique_per_outlet(self, "category_name", "Nama kategori pengeluaran")
