import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from ropi_pos_2.ropi_pos_2.doctype.pos_2_payment_method.pos_2_payment_method import (
	VALID_PAYMENT_CATEGORIES,
)
from ropi_pos_2.validation import validate_positive, validate_same_outlet


def on_doctype_update():
	frappe.db.add_index("POS 2 Expense", ["outlet", "expense_date"])
	frappe.db.add_index("POS 2 Expense", ["outlet", "shift"])


class POS2Expense(Document):
	def validate(self):
		self.expense_no = (self.expense_no or "").strip() or None
		self.description = (self.description or "").strip()
		self.payment_method_name = (self.payment_method_name or "").strip()
		if not self.get("payment_category"):
			self.payment_category = _infer_payment_category(self.payment_method_name)
		if self.payment_category not in VALID_PAYMENT_CATEGORIES:
			frappe.throw(
				_("Kategori pembayaran pengeluaran tidak valid: {0}.").format(self.payment_category),
				frappe.ValidationError,
			)
		if self.payment_category != "Tunai":
			self.deduct_from_drawer = 0
		else:
			self.deduct_from_drawer = 1 if cint(self.get("deduct_from_drawer", 1)) else 0
		if not self.created_by:
			self.created_by = frappe.session.user

		validate_positive(self.amount, "Nominal pengeluaran")
		validate_same_outlet(self.outlet, "POS 2 Expense Category", self.category, "Kategori pengeluaran")
		if self.get("shift"):
			validate_same_outlet(self.outlet, "POS 2 Shift", self.shift, "Shift terkait")


def _infer_payment_category(method_name: str) -> str:
	lower = (method_name or "").strip().lower()
	if not lower or "tunai" in lower or "cash" in lower:
		return "Tunai"
	if "qris" in lower:
		return "QRIS"
	if "transfer" in lower or "bank" in lower or "bca" in lower or "mandiri" in lower or "bri" in lower:
		return "Transfer"
	if "kartu" in lower or "debit" in lower or "kredit" in lower or "card" in lower:
		return "Kartu"
	if any(k in lower for k in ("ovo", "gopay", "dana", "shopee", "wallet", "ewallet")):
		return "E-Wallet"
	return "Tunai"
