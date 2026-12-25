import frappe
from frappe.model.document import Document

from ropi_pos_2.suppliers import validate_supplier_for_outlet
from ropi_pos_2.validation import validate_positive, validate_same_outlet


def on_doctype_update():
	frappe.db.add_index("POS 2 Purchase Payment", ["outlet", "payment_date"])
	frappe.db.add_index("POS 2 Purchase Payment", ["outlet", "purchase_order"])
	frappe.db.add_index("POS 2 Purchase Payment", ["outlet", "purchase_receipt"])


class POS2PurchasePayment(Document):
	def validate(self):
		self.payment_no = (self.payment_no or "").strip() or None
		self.payment_method_name = (self.payment_method_name or "").strip()
		self.reference_no = (self.reference_no or "").strip()
		self.notes = (self.notes or "").strip()
		if not self.created_by:
			self.created_by = frappe.session.user

		validate_positive(self.amount, "Nominal pembayaran")
		if not self.purchase_order and not self.purchase_receipt:
			frappe.throw(
				"Pembayaran harus dikaitkan ke Purchase Order atau Purchase Receipt.",
				frappe.ValidationError,
			)

		validate_supplier_for_outlet(
			self.outlet,
			self.supplier,
			"Supplier",
			allow_revoked_global=bool(self.purchase_order or self.purchase_receipt),
		)
		validate_same_outlet(self.outlet, "POS 2 Purchase Order", self.purchase_order, "Purchase Order")
		validate_same_outlet(
			self.outlet, "POS 2 Purchase Receipt", self.purchase_receipt, "Purchase Receipt"
		)

		if self.purchase_order:
			po_supplier = frappe.db.get_value("POS 2 Purchase Order", self.purchase_order, "supplier")
			if po_supplier is not None and po_supplier != self.supplier:
				frappe.throw(
					"Supplier pembayaran harus sama dengan supplier pada Purchase Order.",
					frappe.ValidationError,
				)

		if self.purchase_receipt:
			receipt = frappe.db.get_value(
				"POS 2 Purchase Receipt",
				self.purchase_receipt,
				["supplier", "purchase_order"],
				as_dict=True,
			)
			if receipt:
				if receipt.supplier != self.supplier:
					frappe.throw(
						"Supplier pembayaran harus sama dengan supplier pada Purchase Receipt.",
						frappe.ValidationError,
					)
				if self.purchase_order and receipt.purchase_order != self.purchase_order:
					frappe.throw(
						"Purchase Receipt tidak sesuai dengan Purchase Order yang dipilih.",
						frappe.ValidationError,
					)
