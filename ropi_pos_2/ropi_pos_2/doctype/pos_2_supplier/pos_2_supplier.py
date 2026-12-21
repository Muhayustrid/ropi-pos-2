import frappe
from frappe.model.document import Document

from ropi_pos_2.validation import validate_unique_per_outlet


def on_doctype_update():
	frappe.db.add_unique("POS 2 Supplier", ["outlet", "supplier_name"])


class POS2Supplier(Document):
	def validate(self):
		self.supplier_name = (self.supplier_name or "").strip()
		self.phone = (self.phone or "").strip()
		validate_unique_per_outlet(self, "supplier_name", "Nama supplier")
