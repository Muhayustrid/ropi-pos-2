import frappe
from frappe.model.document import Document

from ropi_pos_2.validation import validate_unique_per_outlet


def on_doctype_update():
	frappe.db.add_unique("POS 2 Unit", ["outlet", "unit_name"])


class POS2Unit(Document):
	def validate(self):
		self.unit_name = (self.unit_name or "").strip()
		validate_unique_per_outlet(self, "unit_name", "Nama satuan")

	def on_trash(self):
		if frappe.db.exists("POS 2 Product", {"unit": self.name}):
			frappe.throw(
				"Satuan tidak dapat dihapus karena masih digunakan oleh produk.",
				frappe.ValidationError,
			)
