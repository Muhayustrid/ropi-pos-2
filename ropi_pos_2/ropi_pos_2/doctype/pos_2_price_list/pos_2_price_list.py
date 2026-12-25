import frappe
from frappe.model.document import Document
from frappe.utils import cint, flt

VALID_PRICE_LIST_ITEM_TYPES = ("Product", "Package")


class POS2PriceList(Document):
	def validate(self):
		self.outlet = (self.outlet or "").strip()
		if not self.outlet:
			frappe.throw("Outlet wajib diisi.", frappe.ValidationError)

		self.price_list_name = (self.price_list_name or "").strip()
		if not self.price_list_name:
			frappe.throw("Nama price list wajib diisi.", frappe.ValidationError)

		self.notes = (self.notes or "").strip()
		self.is_active = 1 if cint(self.is_active) else 0

		self._validate_unique_name()
		self._validate_items()

	def on_update(self):
		if not cint(self.is_active):
			self._clear_outlet_pointer_if_active()

	def on_trash(self):
		self._clear_outlet_pointer_if_active()

	def _validate_unique_name(self):
		existing = frappe.get_all(
			"POS 2 Price List",
			filters={"outlet": self.outlet},
			fields=["name", "price_list_name"],
			limit=0,
		)
		target = self.price_list_name.lower()
		for row in existing:
			if row.name == self.name:
				continue
			if (row.price_list_name or "").strip().lower() == target:
				frappe.throw(
					f"Nama price list '{self.price_list_name}' sudah digunakan di outlet ini.",
					frappe.ValidationError,
				)

	def _validate_items(self):
		product_ids = []
		package_ids = []
		seen_keys: set[tuple[str, str]] = set()

		for idx, row in enumerate(self.items or [], start=1):
			item_type = (row.item_type or "").strip()
			if item_type not in VALID_PRICE_LIST_ITEM_TYPES:
				frappe.throw(
					f"Baris #{idx}: tipe item harus Product atau Package.",
					frappe.ValidationError,
				)
			row.item_type = item_type

			price_val = flt(row.price)
			if price_val < 0:
				frappe.throw(
					f"Baris #{idx}: harga jual tidak boleh bernilai negatif.",
					frappe.ValidationError,
				)
			row.price = price_val

			if item_type == "Product":
				target_id = (row.product or "").strip()
				if not target_id:
					frappe.throw(f"Baris #{idx}: produk wajib dipilih.", frappe.ValidationError)
				row.product = target_id
				row.package = None
				product_ids.append(target_id)
			else:
				target_id = (row.package or "").strip()
				if not target_id:
					frappe.throw(f"Baris #{idx}: paket wajib dipilih.", frappe.ValidationError)
				row.package = target_id
				row.product = None
				package_ids.append(target_id)

			key = (item_type, target_id)
			if key in seen_keys:
				frappe.throw(
					f"Baris #{idx}: item sudah ada di dalam price list ini.",
					frappe.ValidationError,
				)
			seen_keys.add(key)

		self._assert_targets_belong_to_outlet("POS 2 Product", product_ids, "Produk")
		self._assert_targets_belong_to_outlet("POS 2 Package", package_ids, "Paket")

	def _assert_targets_belong_to_outlet(self, doctype: str, names: list[str], label: str):
		if not names:
			return
		unique_names = list(dict.fromkeys(names))
		rows = frappe.get_all(
			doctype,
			filters={"name": ["in", unique_names]},
			fields=["name", "outlet"],
			limit=len(unique_names),
		)
		by_name = {row.name: row.outlet for row in rows}
		for name in unique_names:
			if name not in by_name:
				frappe.throw(f"{label} '{name}' tidak ditemukan.", frappe.ValidationError)
			if by_name[name] != self.outlet:
				frappe.throw(
					f"{label} '{name}' bukan milik outlet {self.outlet}.",
					frappe.ValidationError,
				)

	def _clear_outlet_pointer_if_active(self):
		if not self.outlet or not self.name:
			return
		current = frappe.db.get_value("POS 2 Outlet", self.outlet, "active_price_list")
		if current == self.name:
			frappe.db.set_value(
				"POS 2 Outlet",
				self.outlet,
				"active_price_list",
				None,
				update_modified=False,
			)
