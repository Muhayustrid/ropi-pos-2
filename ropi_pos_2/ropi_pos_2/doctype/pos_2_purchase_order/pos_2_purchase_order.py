import frappe
from frappe.model.document import Document
from frappe.utils import getdate

from ropi_pos_2.suppliers import validate_supplier_for_outlet
from ropi_pos_2.validation import (
	validate_non_negative,
	validate_positive,
	validate_same_outlet_batch,
)

VALID_PO_STATUSES = ("Draft", "Ordered", "Completed", "Cancelled")
VALID_RECEIPT_STATUSES = ("Belum", "Sebagian", "Penuh")
VALID_PAYMENT_STATUSES = ("Belum Dibayar", "Sebagian", "Lunas")
VALID_HQ_SYNC_STATUSES = ("None", "Pending", "Synced", "Failed")


def on_doctype_update():
	frappe.db.add_index("POS 2 Purchase Order", ["outlet", "order_date"])
	frappe.db.add_index("POS 2 Purchase Order", ["outlet", "supplier"])
	frappe.db.add_index("POS 2 Purchase Order", ["outlet", "status"])


class POS2PurchaseOrder(Document):
	def validate(self):
		self.po_no = (self.po_no or "").strip() or None
		self.notes = (self.notes or "").strip()
		self.status = self.status or "Draft"
		self.receipt_status = self.receipt_status or "Belum"
		self.payment_status = self.payment_status or "Belum Dibayar"
		self.hq_sync_status = self.hq_sync_status or "None"
		if not self.created_by:
			self.created_by = frappe.session.user

		self._validate_selects()
		if self.order_date and self.expected_date and getdate(self.expected_date) < getdate(self.order_date):
			frappe.throw(
				"Tanggal perkiraan terima tidak boleh lebih awal dari tanggal pesanan.",
				frappe.ValidationError,
			)

		allow_revoked = not self.is_new() and not self.has_value_changed("supplier")
		validate_supplier_for_outlet(
			self.outlet, self.supplier, "Supplier", allow_revoked_global=allow_revoked
		)
		rows = self.items or []
		validate_same_outlet_batch(
			self.outlet,
			"POS 2 Product",
			(row.product for row in rows),
			"Produk",
		)
		for fieldname, label in (
			("grand_total", "Grand total PO"),
			("paid_amount", "Nominal dibayar"),
			("outstanding_amount", "Sisa tagihan"),
		):
			validate_non_negative(self.get(fieldname), label)
		for row in rows:
			validate_positive(row.qty, "Qty pesanan")
			validate_non_negative(row.received_qty, "Qty diterima")
			validate_non_negative(row.unit_cost, "Harga satuan")
			validate_non_negative(row.line_total, "Subtotal baris")

	def _validate_selects(self):
		checks = (
			(self.status, VALID_PO_STATUSES, "Status PO"),
			(self.receipt_status, VALID_RECEIPT_STATUSES, "Status penerimaan"),
			(self.payment_status, VALID_PAYMENT_STATUSES, "Status pembayaran"),
			(self.hq_sync_status, VALID_HQ_SYNC_STATUSES, "Status sinkronisasi HQ"),
		)
		for value, allowed, label in checks:
			if value not in allowed:
				frappe.throw(f"{label} tidak valid: {value}.", frappe.ValidationError)
