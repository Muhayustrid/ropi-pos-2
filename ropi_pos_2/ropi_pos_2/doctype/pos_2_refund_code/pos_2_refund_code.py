import re

import frappe
from frappe.model.document import Document
from frappe.utils import get_datetime

from ropi_pos_2.validation import (
	normalize_code,
	validate_non_negative,
	validate_same_outlet,
	validate_unique_per_outlet,
)

REFUND_CODE_RE = re.compile(r"^[A-Z0-9_-]{4,24}$")


def on_doctype_update():
	frappe.db.add_unique("POS 2 Refund Code", ["outlet", "refund_code"])


class POS2RefundCode(Document):
	def validate(self):
		self.refund_code = normalize_code(self.refund_code)
		if not REFUND_CODE_RE.match(self.refund_code):
			frappe.throw(
				"Kode refund harus 4-24 karakter (huruf, angka, tanda hubung, atau garis bawah).",
				frappe.ValidationError,
			)
		validate_unique_per_outlet(self, "refund_code", "Kode refund")
		validate_same_outlet(self.outlet, "POS 2 Shift", self.shift, "Shift")
		validate_non_negative(self.max_uses, "Maksimum pemakaian")
		validate_non_negative(self.used_count, "Jumlah pemakaian")
		if self.valid_from and self.valid_upto:
			if get_datetime(self.valid_upto) < get_datetime(self.valid_from):
				frappe.throw(
					"Tanggal selesai berlaku harus sama atau setelah tanggal mulai berlaku.",
					frappe.ValidationError,
				)
