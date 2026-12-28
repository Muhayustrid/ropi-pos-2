import frappe
from frappe.model.document import Document
from frappe.utils import cint, now_datetime

from ropi_pos_2.ropi_pos_2.doctype.pos_2_payment_method.pos_2_payment_method import (
	VALID_PAYMENT_CATEGORIES,
)
from ropi_pos_2.validation import validate_same_outlet, validate_same_outlet_batch

VALID_ORDER_STATUSES = ("Draft", "Paid", "Voided", "Returned")
VALID_DISCOUNT_SOURCES = ("None", "Promo", "Coupon", "Manual")
UNIQUE_REQUEST_INDEX = "pos2_order_outlet_req_uniq"


def on_doctype_update():
	existing = frappe.db.sql(
		"SHOW INDEX FROM `tabPOS 2 Order` WHERE Key_name = %s",
		(UNIQUE_REQUEST_INDEX,),
		as_dict=True,
	)
	if not existing:
		frappe.db.sql(
			f"CREATE UNIQUE INDEX `{UNIQUE_REQUEST_INDEX}` "
			"ON `tabPOS 2 Order` (`outlet`, `client_request_id`)"
		)
	frappe.db.add_index("POS 2 Order", ["outlet", "shift"])
	frappe.db.add_index("POS 2 Order", ["outlet", "is_return", "return_against"])
	frappe.db.add_index("POS 2 Order", ["outlet", "order_no"])
	frappe.db.add_index("POS 2 Order", ["outlet", "order_datetime"])


class POS2Order(Document):
	def validate(self):
		# Blank IDs normalize to NULL so MariaDB permits multiple orders without them.
		self.order_no = (self.order_no or "").strip() or None
		self.client_request_id = (self.client_request_id or "").strip() or None
		self.table_label = (self.table_label or "").strip()
		self.void_reason = (self.void_reason or "").strip()
		self.return_reason = (self.return_reason or "").strip()
		self.status = self.status or "Paid"
		self.discount_source = self.discount_source or "None"
		if not self.order_datetime:
			self.order_datetime = now_datetime()

		if self.status not in VALID_ORDER_STATUSES:
			frappe.throw(
				f"Status order tidak valid: {self.status}.",
				frappe.ValidationError,
			)
		if self.discount_source not in VALID_DISCOUNT_SOURCES:
			frappe.throw(
				f"Sumber diskon tidak valid: {self.discount_source}.",
				frappe.ValidationError,
			)
		if self.payment_category and self.payment_category not in VALID_PAYMENT_CATEGORIES:
			frappe.throw(
				f"Kategori pembayaran tidak valid: {self.payment_category}.",
				frappe.ValidationError,
			)

		self._validate_same_outlet_links()
		self._validate_void_and_return_reasons()

	def _validate_same_outlet_links(self):
		header_links = (
			("POS 2 Shift", self.shift, "Shift"),
			("POS 2 Shift", self.get("transferred_from_shift"), "Shift asal transfer"),
			("POS 2 Customer", self.customer, "Pelanggan"),
			("POS 2 Promo", self.promo, "Promo"),
			("POS 2 Coupon", self.coupon, "Kupon"),
			("POS 2 Payment Method", self.payment_method, "Metode pembayaran"),
			("POS 2 Order", self.return_against, "Order asal retur"),
		)
		for doctype, value, label in header_links:
			validate_same_outlet(self.outlet, doctype, value, label)

		rows = self.items or []
		validate_same_outlet_batch(
			self.outlet,
			"POS 2 Product",
			(row.product for row in rows),
			"Produk",
		)
		validate_same_outlet_batch(
			self.outlet,
			"POS 2 Package",
			(row.package for row in rows),
			"Paket",
		)

	def _validate_void_and_return_reasons(self):
		if self.return_against and self.name and self.return_against == self.name:
			frappe.throw("Order tidak boleh diretur terhadap dirinya sendiri.", frappe.ValidationError)
		is_return = bool(cint(self.is_return))
		if is_return and self.status != "Returned":
			frappe.throw("Order retur wajib berstatus 'Returned'.", frappe.ValidationError)
		if not is_return and self.status == "Returned":
			frappe.throw("Order berstatus 'Returned' wajib ditandai sebagai retur.", frappe.ValidationError)
		if self.status == "Voided" and not self.void_reason:
			frappe.throw("Alasan void wajib diisi.", frappe.ValidationError)
		if is_return:
			if not self.return_against:
				frappe.throw("Order asal retur wajib diisi.", frappe.ValidationError)
			if not self.return_reason:
				frappe.throw("Alasan retur wajib diisi.", frappe.ValidationError)
