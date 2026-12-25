import frappe
from frappe.model.document import Document
from frappe.utils import now_datetime

from ropi_pos_2.validation import validate_non_negative, validate_same_outlet

VALID_HPP_SOURCES = ("Purchase Receipt", "Stock In", "Production", "Manual")


def on_doctype_update():
	frappe.db.add_index("POS 2 HPP History", ["outlet", "product", "changed_at"])
	frappe.db.add_index("POS 2 HPP History", ["outlet", "changed_at"])


class POS2HPPHistory(Document):
	def validate(self):
		if not self.is_new():
			frappe.throw("Riwayat perubahan HPP tidak dapat diubah.", frappe.ValidationError)
		self.reference_doctype = (self.reference_doctype or "").strip()
		self.reference_name = (self.reference_name or "").strip()
		self.notes = (self.notes or "").strip()
		if not self.changed_at:
			self.changed_at = now_datetime()
		if not self.changed_by:
			self.changed_by = frappe.session.user
		if self.source not in VALID_HPP_SOURCES:
			frappe.throw(f"Sumber perubahan HPP tidak valid: {self.source}.", frappe.ValidationError)
		validate_non_negative(self.old_hpp, "HPP lama")
		validate_non_negative(self.new_hpp, "HPP baru")
		validate_same_outlet(self.outlet, "POS 2 Product", self.product, "Produk")

	def on_trash(self):
		if not (frappe.flags.get("in_pos2_training_reset") or frappe.session.user == "Administrator"):
			frappe.throw("Riwayat perubahan HPP tidak dapat dihapus.", frappe.ValidationError)
