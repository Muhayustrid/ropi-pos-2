import frappe
from frappe.model.document import Document

from ropi_pos_2.validation import (
	validate_non_negative,
	validate_same_outlet,
	validate_unique_per_outlet,
)


def on_doctype_update():
	frappe.db.add_index("POS 2 Product", ["outlet", "barcode"])
	# Blank SKUs are stored as NULL so MariaDB permits multiple SKU-less products per outlet.
	frappe.db.add_unique("POS 2 Product", ["outlet", "sku"])


class POS2Product(Document):
	def validate(self):
		self.product_name = (self.product_name or "").strip()
		self.sku = (self.sku or "").strip() or None
		self.barcode = (self.barcode or "").strip()
		self.hq_item_code = (self.hq_item_code or "").strip()

		validate_same_outlet(self.outlet, "POS 2 Category", self.category, "Kategori")
		validate_same_outlet(self.outlet, "POS 2 Unit", self.unit, "Satuan")
		validate_unique_per_outlet(self, "sku", "SKU", allow_blank=True)
		validate_non_negative(self.price, "Harga jual")
		validate_non_negative(self.hpp, "HPP")
