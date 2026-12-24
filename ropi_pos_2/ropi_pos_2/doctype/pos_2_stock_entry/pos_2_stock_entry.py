import frappe
from frappe.model.document import Document
from frappe.utils import now_datetime

from ropi_pos_2.validation import validate_non_negative, validate_same_outlet, validate_same_outlet_batch

VALID_STOCK_ENTRY_TYPES = ("Stock In", "Stock Out", "Adjustment", "Production")
VALID_STOCK_ENTRY_STATUSES = ("Posted", "Cancelled")


def on_doctype_update():
	frappe.db.add_index("POS 2 Stock Entry", ["outlet", "posting_datetime"])


class POS2StockEntry(Document):
	def validate(self):
		# Blank numbers normalize to NULL so MariaDB permits multiple records without them.
		self.entry_no = (self.entry_no or "").strip() or None
		self.reason = (self.reason or "").strip()
		self.notes = (self.notes or "").strip()
		self.status = self.status or "Posted"
		if not self.posting_datetime:
			self.posting_datetime = now_datetime()
		if not self.created_by:
			self.created_by = frappe.session.user

		if self.entry_type not in VALID_STOCK_ENTRY_TYPES:
			frappe.throw(f"Tipe transaksi stok tidak valid: {self.entry_type}.", frappe.ValidationError)
		if self.status not in VALID_STOCK_ENTRY_STATUSES:
			frappe.throw(f"Status transaksi stok tidak valid: {self.status}.", frappe.ValidationError)

		validate_non_negative(self.total_amount, "Total nilai transaksi stok")
		if self.output_product:
			validate_same_outlet(self.outlet, "POS 2 Product", self.output_product, "Produk hasil produksi")
		validate_non_negative(self.output_qty, "Jumlah hasil produksi")
		rows = self.items or []
		validate_same_outlet_batch(
			self.outlet,
			"POS 2 Product",
			(row.product for row in rows),
			"Produk",
		)
		for row in rows:
			validate_non_negative(row.unit_cost, "Biaya satuan")
			validate_non_negative(row.total_cost, "Total biaya baris")
