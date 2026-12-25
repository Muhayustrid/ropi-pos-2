import frappe
from frappe.model.document import Document

from ropi_pos_2.ropi_pos_2.doctype.pos_2_purchase_order.pos_2_purchase_order import (
	VALID_PAYMENT_STATUSES,
)
from ropi_pos_2.suppliers import validate_supplier_for_outlet
from ropi_pos_2.validation import (
	validate_non_negative,
	validate_positive,
	validate_same_outlet,
	validate_same_outlet_batch,
)

VALID_RECEIPT_DOC_STATUSES = ("Posted", "Cancelled")


def on_doctype_update():
	frappe.db.add_index("POS 2 Purchase Receipt", ["outlet", "receipt_date"])
	frappe.db.add_index("POS 2 Purchase Receipt", ["outlet", "purchase_order"])


class POS2PurchaseReceipt(Document):
	def validate(self):
		self.receipt_no = (self.receipt_no or "").strip() or None
		self.notes = (self.notes or "").strip()
		self.status = self.status or "Posted"
		self.payment_status = self.payment_status or "Belum Dibayar"
		if not self.created_by:
			self.created_by = frappe.session.user

		if self.status not in VALID_RECEIPT_DOC_STATUSES:
			frappe.throw(f"Status penerimaan tidak valid: {self.status}.", frappe.ValidationError)
		if self.payment_status not in VALID_PAYMENT_STATUSES:
			frappe.throw(
				f"Status pembayaran penerimaan tidak valid: {self.payment_status}.",
				frappe.ValidationError,
			)

		validate_supplier_for_outlet(
			self.outlet,
			self.supplier,
			"Supplier",
			allow_revoked_global=bool(self.purchase_order),
		)
		validate_same_outlet(self.outlet, "POS 2 Purchase Order", self.purchase_order, "Purchase Order")
		if self.purchase_order:
			po_supplier = frappe.db.get_value("POS 2 Purchase Order", self.purchase_order, "supplier")
			if po_supplier is not None and po_supplier != self.supplier:
				frappe.throw(
					"Supplier penerimaan harus sama dengan supplier pada Purchase Order.",
					frappe.ValidationError,
				)

		rows = self.items or []
		validate_same_outlet_batch(
			self.outlet,
			"POS 2 Product",
			(row.product for row in rows),
			"Produk",
		)
		for fieldname, label in (
			("grand_total", "Grand total penerimaan"),
			("paid_amount", "Nominal dibayar"),
			("outstanding_amount", "Sisa tagihan"),
		):
			validate_non_negative(self.get(fieldname), label)
		for row in rows:
			validate_positive(row.qty, "Qty penerimaan")
			validate_non_negative(row.unit_cost, "Biaya satuan")
			validate_non_negative(row.line_total, "Subtotal baris")
