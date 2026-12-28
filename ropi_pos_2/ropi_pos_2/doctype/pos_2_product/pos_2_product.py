import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, now_datetime

from ropi_pos_2.validation import (
	validate_non_negative,
	validate_same_outlet,
	validate_unique_per_outlet,
)


def on_doctype_update():
	frappe.db.add_index("POS 2 Product", ["outlet", "barcode"])
	# Blank SKUs are stored as NULL so MariaDB permits multiple SKU-less products per outlet.
	frappe.db.add_unique("POS 2 Product", ["outlet", "sku"])


VALID_COMPONENT_MODES = ("Auto", "Batch")


class POS2Product(Document):
	def before_save(self):
		self._previous_hpp_for_log = (
			None
			if self.is_new()
			else flt(frappe.db.get_value("POS 2 Product", self.name, "hpp"))
		)

	def validate(self):
		self.product_name = (self.product_name or "").strip()
		self.sku = (self.sku or "").strip() or None
		self.barcode = (self.barcode or "").strip()
		self.hq_item_code = (self.hq_item_code or "").strip()
		self.purchase_uom = (self.purchase_uom or "").strip()
		self.component_mode = (self.component_mode or "Auto").strip() or "Auto"
		if self.component_mode not in VALID_COMPONENT_MODES:
			frappe.throw(
				f"Mode komposisi produk tidak valid: {self.component_mode}.",
				frappe.ValidationError,
			)

		validate_same_outlet(self.outlet, "POS 2 Category", self.category, "Kategori")
		validate_same_outlet(self.outlet, "POS 2 Unit", self.unit, "Satuan")
		validate_unique_per_outlet(self, "sku", "SKU", allow_blank=True)
		self._validate_unique_hq_item_code()
		validate_non_negative(self.price, "Harga jual")
		validate_non_negative(self.hpp, "HPP")
		self._validate_purchase_conversion()
		self._validate_components()

	def on_update(self):
		old_hpp = getattr(self, "_previous_hpp_for_log", None)
		if old_hpp is None:
			return
		new_hpp = flt(self.hpp)
		if new_hpp == old_hpp or not frappe.db.table_exists("POS 2 HPP History"):
			return
		frappe.get_doc(
			{
				"doctype": "POS 2 HPP History",
				"outlet": self.outlet,
				"product": self.name,
				"old_hpp": old_hpp,
				"new_hpp": new_hpp,
				"source": "Manual",
				"changed_at": now_datetime(),
				"changed_by": frappe.session.user,
			}
		).insert(ignore_permissions=True)

	def _validate_unique_hq_item_code(self):
		code = (self.hq_item_code or "").strip()
		if not code or not self.outlet:
			return
		rows = frappe.get_all(
			"POS 2 Product",
			filters={"outlet": self.outlet, "hq_item_code": ["!=", ""]},
			fields=["name", "product_name", "hq_item_code"],
			limit=0,
			ignore_permissions=True,
		)
		target = code.casefold()
		for row in rows:
			if self.name and row.name == self.name:
				continue
			if (row.hq_item_code or "").strip().casefold() == target:
				frappe.throw(
					_("Kode item HQ '{0}' sudah dipakai oleh produk '{1}'.").format(
						code, row.product_name
					),
					frappe.DuplicateEntryError,
				)

	def _validate_purchase_conversion(self):
		unit_name = ""
		if self.unit:
			unit_name = (frappe.db.get_value("POS 2 Unit", self.unit, "unit_name") or "").strip()
		if not self.purchase_uom or (unit_name and self.purchase_uom.lower() == unit_name.lower()):
			self.purchase_uom = ""
			self.purchase_conversion_factor = 1.0
			return
		factor = flt(self.purchase_conversion_factor)
		if factor <= 0:
			frappe.throw("Isi per satuan beli harus lebih dari 0.", frappe.ValidationError)
		self.purchase_conversion_factor = factor

	def _validate_components(self):
		rows = self.get("components") or []
		if not rows:
			return
		seen: set[str] = set()
		ingredient_ids: list[str] = []
		for idx, row in enumerate(rows, start=1):
			ingredient = (row.ingredient or "").strip()
			if not ingredient:
				frappe.throw(f"Bahan baku baris ke-{idx} wajib diisi.", frappe.ValidationError)
			if self.name and ingredient == self.name:
				frappe.throw(
					"Produk tidak boleh memakai dirinya sendiri sebagai bahan baku.",
					frappe.ValidationError,
				)
			if ingredient in seen:
				frappe.throw(
					"Bahan baku yang sama tidak boleh dipilih lebih dari sekali.",
					frappe.ValidationError,
				)
			seen.add(ingredient)
			validate_same_outlet(self.outlet, "POS 2 Product", ingredient, "Bahan baku")
			qty = flt(row.qty)
			if qty <= 0:
				frappe.throw(f"Qty bahan baku baris ke-{idx} harus lebih dari 0.", frappe.ValidationError)
			row.ingredient = ingredient
			row.qty = qty
			ingredient_ids.append(ingredient)

		# Prevent 2-level chaining: none of the ingredients may itself have components.
		nested = frappe.get_all(
			"POS 2 Product Component",
			filters={"parenttype": "POS 2 Product", "parent": ["in", ingredient_ids]},
			fields=["parent"],
			limit=1,
		)
		if nested:
			frappe.throw(
				"Bahan baku yang dipilih sudah memiliki komposisi bahan sendiri (tidak boleh berantai).",
				frappe.ValidationError,
			)

		# Prevent reverse chaining: this product cannot add components if already used as an active ingredient.
		if self.name:
			used_by_active = frappe.db.sql(
				"""
				SELECT p.name
				FROM `tabPOS 2 Product Component` c
				INNER JOIN `tabPOS 2 Product` p ON p.name = c.parent
				WHERE c.parenttype = 'POS 2 Product'
				AND c.ingredient = %s
				AND p.outlet = %s
				AND p.is_active = 1
				AND p.name != %s
				LIMIT 1
				""",
				(self.name, self.outlet, self.name),
			)
			if used_by_active:
				frappe.throw(
					"Produk ini sedang dipakai sebagai bahan baku produk lain sehingga tidak boleh memiliki komposisi bahan.",
					frappe.ValidationError,
				)
