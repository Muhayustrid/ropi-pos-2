import frappe
from frappe.model.document import Document


def on_doctype_update():
	frappe.db.add_index("POS 2 Customer", ["outlet", "phone"])


class POS2Customer(Document):
	def validate(self):
		self.customer_name = (self.customer_name or "").strip()
		self.phone = (self.phone or "").strip()
