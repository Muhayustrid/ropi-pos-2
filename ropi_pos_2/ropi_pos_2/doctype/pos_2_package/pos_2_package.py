import frappe
from frappe.model.document import Document
from frappe.utils import cint, flt

from ropi_pos_2.validation import (
	validate_date_range,
	validate_non_negative,
	validate_same_outlet,
	validate_same_outlet_batch,
)


class POS2Package(Document):
	def validate(self):
		self.package_name = (self.package_name or "").strip()
		validate_same_outlet(self.outlet, "POS 2 Category", self.category, "Kategori")
		validate_non_negative(self.base_price, "Harga dasar paket")
		validate_date_range(self.valid_from, self.valid_upto)
		self._validate_items()
		group_titles = self._validate_groups()
		self._validate_options(group_titles)

	def _validate_items(self):
		items = self.items or []
		validate_same_outlet_batch(
			self.outlet,
			"POS 2 Product",
			[row.product for row in items],
			"Produk komponen paket",
		)
		for row in items:
			if flt(row.qty) <= 0:
				frappe.throw(
					"Qty komponen paket harus lebih besar dari 0.",
					frappe.ValidationError,
				)

	def _validate_groups(self) -> set[str]:
		titles = set()
		for row in self.groups or []:
			title = (row.group_title or "").strip()
			if not title:
				frappe.throw("Judul grup pilihan paket wajib diisi.", frappe.ValidationError)
			if title in titles:
				frappe.throw(
					f"Judul grup '{title}' duplikat di dalam paket.",
					frappe.ValidationError,
				)
			row.group_title = title
			min_select = cint(row.min_select)
			max_select = cint(row.max_select)
			if min_select < 0 or max_select < 0:
				frappe.throw(
					f"Batas pilihan grup '{title}' tidak boleh negatif.",
					frappe.ValidationError,
				)
			if min_select > 0 and max_select == 0:
				max_select = min_select
				row.max_select = min_select
			if max_select > 0 and min_select > max_select:
				frappe.throw(
					f"Min pilihan grup '{title}' tidak boleh melebihi max pilihan.",
					frappe.ValidationError,
				)
			titles.add(title)
		return titles

	def _validate_options(self, group_titles: set[str]):
		options = self.options or []
		for row in options:
			title = (row.group_title or "").strip()
			row.group_title = title
			if title not in group_titles:
				frappe.throw(
					f"Grup '{title}' pada opsi paket tidak ditemukan.",
					frappe.ValidationError,
				)
			validate_non_negative(row.extra_price, "Harga tambahan opsi")
		validate_same_outlet_batch(
			self.outlet,
			"POS 2 Product",
			[row.product for row in options],
			"Produk opsi paket",
		)
