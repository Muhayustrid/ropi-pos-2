import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from ropi_pos_2.ropi_pos_2.doctype.pos_2_payment_method.pos_2_payment_method import (
	VALID_PAYMENT_CATEGORIES,
)
from ropi_pos_2.validation import (
	validate_non_negative,
	validate_same_outlet,
	validate_same_outlet_batch,
)

VALID_SHIFT_STATUSES = ("Open", "Closed")


def on_doctype_update():
	frappe.db.add_index("POS 2 Shift", ["outlet", "cashier", "status"])
	frappe.db.add_index("POS 2 Shift", ["outlet", "status"])
	frappe.db.add_index("POS 2 Shift", ["outlet", "opened_at"])
	frappe.db.add_index("POS 2 Shift", ["outlet", "closed_at"])


class POS2Shift(Document):
	def validate(self):
		self.shift_label = (self.shift_label or "").strip()
		self.shift_slot = (self.shift_slot or "").strip()
		self.closing_notes = (self.closing_notes or "").strip()
		self.status = self.status or "Open"
		if self.status not in VALID_SHIFT_STATUSES:
			frappe.throw(
				_("Status shift tidak valid: {0}.").format(self.status),
				frappe.ValidationError,
			)
		if not self.opened_at:
			self.opened_at = now_datetime()
		if self.status == "Closed":
			if not self.closed_by:
				self.closed_by = frappe.session.user
			if not self.closed_at:
				self.closed_at = now_datetime()

		validate_non_negative(self.opening_cash, "Modal awal")
		if self.get("total_cash_expenses") is not None:
			validate_non_negative(self.total_cash_expenses, "Total pengeluaran kas shift")
		if self.get("handover_from"):
			validate_same_outlet(self.outlet, "POS 2 Shift", self.handover_from, "Shift serah terima")
		self._validate_single_open_shift()
		self._validate_force_close_notes()
		self._validate_payments()

	def _validate_single_open_shift(self):
		if self.status != "Open":
			return
		# Single-drawer model (ADR-0003): at most one Open shift per outlet at any time.
		existing = frappe.db.get_value(
			"POS 2 Shift",
			{
				"outlet": self.outlet,
				"status": "Open",
				"name": ("!=", self.name or ""),
			},
			["name", "cashier", "shift_label", "shift_slot"],
			as_dict=True,
		)
		if existing:
			existing_ref = existing.shift_label or existing.shift_slot or existing.name
			if existing.cashier == self.cashier:
				frappe.throw(
					_("Kasir {0} masih memiliki shift terbuka ({1}) di outlet {2}.").format(
						self.cashier, existing_ref, self.outlet
					),
					frappe.ValidationError,
				)
			frappe.throw(
				_("Outlet {0} masih memiliki shift terbuka oleh {1} ({2}). Tutup shift tersebut terlebih dahulu.").format(
					self.outlet, existing.cashier, existing_ref
				),
				frappe.ValidationError,
			)

	def _validate_force_close_notes(self):
		if (
			self.status == "Closed"
			and self.closed_by
			and self.closed_by != self.cashier
			and not self.closing_notes
		):
			frappe.throw(
				_("Catatan penutupan wajib diisi saat shift ditutup paksa oleh pengguna lain."),
				frappe.ValidationError,
			)

	def _validate_payments(self):
		rows = self.payments or []
		validate_same_outlet_batch(
			self.outlet,
			"POS 2 Payment Method",
			(row.payment_method for row in rows),
			"Metode pembayaran shift",
		)
		for row in rows:
			if row.payment_category and row.payment_category not in VALID_PAYMENT_CATEGORIES:
				frappe.throw(
					_("Kategori pembayaran shift tidak valid: {0}.").format(row.payment_category),
					frappe.ValidationError,
				)
