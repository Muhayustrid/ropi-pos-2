from collections.abc import Iterable
import math

import frappe
from frappe.utils import flt, getdate

VALID_DISCOUNT_TYPES = ("Percentage", "Amount")


def normalize_code(value: str | None) -> str:
	return (value or "").strip().upper()


def validate_same_outlet(
	parent_outlet: str,
	linked_doctype: str,
	linked_name: str | None,
	field_label: str,
) -> None:
	if not linked_name:
		return
	if not isinstance(linked_name, str):
		frappe.throw(f"{field_label} tidak valid.", frappe.ValidationError)
	linked_outlet = frappe.db.get_value(linked_doctype, linked_name, "outlet")
	# Missing link targets are reported by Frappe's own link validation.
	if linked_outlet is not None and linked_outlet != parent_outlet:
		frappe.throw(
			f"{field_label} harus berasal dari outlet yang sama ({parent_outlet}).",
			frappe.ValidationError,
		)


def validate_same_outlet_batch(
	parent_outlet: str,
	linked_doctype: str,
	linked_names: Iterable[str | None],
	field_label: str,
) -> None:
	names = []
	for name in linked_names:
		if not name:
			continue
		if not isinstance(name, str):
			frappe.throw(f"{field_label} tidak valid.", frappe.ValidationError)
		names.append(name)
	unique_names = sorted(set(names))
	if not unique_names:
		return
	# Missing link targets are omitted by get_all and reported by Frappe's link validation.
	rows = frappe.get_all(
		linked_doctype,
		filters={"name": ["in", unique_names]},
		fields=["name", "outlet"],
	)
	for row in rows:
		if row.outlet != parent_outlet:
			frappe.throw(
				f"{field_label} harus berasal dari outlet yang sama ({parent_outlet}).",
				frappe.ValidationError,
			)


def validate_pct(value: float | None, field_label: str) -> None:
	pct = flt(value)
	if pct < 0 or pct > 100:
		frappe.throw(
			f"{field_label} harus berada di antara 0 dan 100.",
			frappe.ValidationError,
		)


def validate_non_negative(value: float | None, field_label: str) -> None:
	if flt(value) < 0:
		frappe.throw(f"{field_label} tidak boleh bernilai negatif.", frappe.ValidationError)


def validate_positive(value: float | None, field_label: str) -> None:
	if isinstance(value, bool):
		frappe.throw(f"{field_label} harus berupa angka yang valid.", frappe.ValidationError)
	try:
		parsed = float(0 if value is None else value)
	except (TypeError, ValueError):
		frappe.throw(f"{field_label} harus berupa angka yang valid.", frappe.ValidationError)
	if not math.isfinite(parsed) or parsed <= 0:
		frappe.throw(f"{field_label} harus lebih besar dari 0.", frappe.ValidationError)


def validate_unique_per_outlet(
	doc,
	fieldname: str,
	field_label: str,
	*,
	allow_blank: bool = False,
) -> None:
	value = doc.get(fieldname)
	if not value:
		if allow_blank:
			return
		frappe.throw(f"{field_label} wajib diisi.", frappe.ValidationError)

	existing = frappe.db.get_value(
		doc.doctype,
		{
			"outlet": doc.outlet,
			fieldname: value,
			"name": ("!=", doc.name or ""),
		},
		"name",
	)
	if existing:
		frappe.throw(
			f"{field_label} '{value}' sudah digunakan di outlet {doc.outlet}.",
			frappe.ValidationError,
		)


def validate_date_range(valid_from, valid_upto) -> None:
	if valid_from and valid_upto and getdate(valid_upto) < getdate(valid_from):
		frappe.throw(
			"Tanggal berakhir tidak boleh lebih awal dari tanggal mulai.",
			frappe.ValidationError,
		)


def validate_discount_rule(doc) -> None:
	if doc.discount_type not in VALID_DISCOUNT_TYPES:
		frappe.throw(
			f"Tipe diskon tidak valid: {doc.discount_type}.",
			frappe.ValidationError,
		)
	validate_non_negative(doc.discount_value, "Nilai diskon")
	if doc.discount_type == "Percentage":
		validate_pct(doc.discount_value, "Nilai diskon (%)")
	validate_non_negative(doc.max_discount_amount, "Maksimum diskon")
	validate_non_negative(doc.min_order_amount, "Minimum belanja")
	validate_date_range(doc.valid_from, doc.valid_upto)
