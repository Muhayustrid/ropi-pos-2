import frappe
from frappe.model.document import Document
from frappe.utils import now_datetime

from ropi_pos_2.validation import validate_non_negative, validate_same_outlet

VALID_STOCK_VOUCHER_TYPES = ("POS 2 Order", "POS 2 Purchase Receipt", "POS 2 Stock Entry")


def on_doctype_update():
	frappe.db.add_index("POS 2 Stock Ledger", ["outlet", "product", "posting_datetime"])
	frappe.db.add_index("POS 2 Stock Ledger", ["outlet", "voucher_type", "voucher_no"])
	frappe.db.add_index("POS 2 Stock Ledger", ["outlet", "posting_datetime"])


class POS2StockLedger(Document):
	def validate(self):
		if not self.is_new():
			frappe.throw("Catatan buku besar stok tidak dapat diubah.", frappe.ValidationError)
		self.voucher_no = (self.voucher_no or "").strip()
		self.notes = (self.notes or "").strip()
		if not self.posting_datetime:
			self.posting_datetime = now_datetime()
		if not self.created_by:
			self.created_by = frappe.session.user
		if self.voucher_type not in VALID_STOCK_VOUCHER_TYPES:
			frappe.throw(
				f"Tipe voucher stok tidak valid: {self.voucher_type}.",
				frappe.ValidationError,
			)
		validate_non_negative(self.unit_cost, "Biaya satuan")
		validate_non_negative(self.hpp_after, "HPP setelah perubahan")
		validate_same_outlet(self.outlet, "POS 2 Product", self.product, "Produk")

	def on_trash(self):
		if not (frappe.flags.get("in_pos2_training_reset") or frappe.session.user == "Administrator"):
			frappe.throw("Catatan buku besar stok tidak dapat dihapus.", frappe.ValidationError)
