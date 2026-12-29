import frappe
from frappe.model.document import Document
from frappe.utils import cint, flt

VALID_GLOBAL_PRICE_ITEM_TYPES = ("Product", "Package")


class POS2GlobalPriceList(Document):
	def validate(self):
		self.price_list_name = (self.price_list_name or "").strip()
		if not self.price_list_name:
			frappe.throw("Nama price list global wajib diisi.", frappe.ValidationError)

		self.apply_to_all_outlets = 1 if cint(self.apply_to_all_outlets) else 0
		self.priority = max(0, cint(self.priority if self.priority is not None else 10))
		self.source_price_group = (self.source_price_group or "").strip()
		self.notes = (self.notes or "").strip()
		self.is_active = 1 if cint(self.is_active) else 0

		self._validate_unique_name()
		self._validate_outlets()
		self._validate_items()

	def _validate_unique_name(self):
		existing = frappe.get_all(
			"POS 2 Global Price List",
			fields=["name", "price_list_name"],
			limit=0,
		)
		target = self.price_list_name.lower()
		for row in existing:
			if row.name == self.name:
				continue
			if (row.price_list_name or "").strip().lower() == target:
				frappe.throw(
					f"Nama price list global '{self.price_list_name}' sudah digunakan.",
					frappe.ValidationError,
				)

	def _validate_outlets(self):
		if self.apply_to_all_outlets:
			self.set("outlets", [])
			return

		seen: set[str] = set()
		unique_rows = []
		for row in self.outlets or []:
			code = (row.outlet or "").strip()
			if not code:
				continue
			if code in seen:
				continue
			seen.add(code)
			unique_rows.append({"outlet": code})

		if not unique_rows:
			frappe.throw(
				"Pilih minimal satu outlet tujuan atau aktifkan 'Berlaku untuk Semua Outlet'.",
				frappe.ValidationError,
			)

		outlet_codes = [row["outlet"] for row in unique_rows]
		existing = set(
			frappe.get_all(
				"POS 2 Outlet",
				filters={"name": ["in", outlet_codes]},
				pluck="name",
				limit=len(outlet_codes),
			)
		)
		missing = [code for code in outlet_codes if code not in existing]
		if missing:
			frappe.throw(
				f"Outlet tidak ditemukan: {', '.join(missing)}.",
				frappe.ValidationError,
			)
		self.set("outlets", unique_rows)

	def _validate_items(self):
		seen_codes: set[str] = set()
		seen_names: set[tuple[str, str]] = set()
		for idx, row in enumerate(self.items or [], start=1):
			item_type = (row.item_type or "").strip()
			if item_type not in VALID_GLOBAL_PRICE_ITEM_TYPES:
				frappe.throw(
					f"Baris #{idx}: tipe item harus Product atau Package.",
					frappe.ValidationError,
				)
			row.item_type = item_type

			item_name = (row.item_name or "").strip()
			if not item_name:
				frappe.throw(f"Baris #{idx}: nama item wajib diisi.", frappe.ValidationError)
			row.item_name = item_name

			match_code = (row.match_code or "").strip() if item_type == "Product" else ""
			row.match_code = match_code
			row.uom = (row.uom or "").strip()

			price_val = flt(row.price)
			if price_val < 0:
				frappe.throw(
					f"Baris #{idx}: harga jual tidak boleh bernilai negatif.",
					frappe.ValidationError,
				)
			row.price = round(price_val, 2)

			if match_code:
				code_key = match_code.lower()
				if code_key in seen_codes:
					frappe.throw(
						f"Baris #{idx}: kode item '{match_code}' duplikat dalam price list global ini.",
						frappe.ValidationError,
					)
				seen_codes.add(code_key)

			name_key = (item_type, item_name.lower())
			if not match_code and name_key in seen_names:
				frappe.throw(
					f"Baris #{idx}: item '{item_name}' duplikat dalam price list global ini.",
					frappe.ValidationError,
				)
			seen_names.add(name_key)
