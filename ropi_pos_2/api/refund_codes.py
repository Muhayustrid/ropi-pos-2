import secrets
from datetime import datetime, time

import frappe
from frappe.utils import cint, get_datetime, getdate, now_datetime

from ropi_pos_2.api.common import (
	optional_str,
	parse_flag,
	parse_optional_int,
	pos2_api_context,
	require_str,
)
from ropi_pos_2.security import ROLE_MANAGER, require_outlet_access
from ropi_pos_2.validation import normalize_code

VALID_AUTO_MODES = ("Off", "Daily", "Per Shift")
DEFAULT_CODE_LENGTH = 6
MIN_CODE_LENGTH = 4
MAX_CODE_LENGTH = 10
# Exclude 0/O and 1/I so codes read cleanly on phone screens and printouts.
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

_CODE_FIELDS = (
	"name",
	"outlet",
	"refund_code",
	"description",
	"is_auto_generated",
	"shift",
	"rotation_date",
	"max_uses",
	"used_count",
	"valid_from",
	"valid_upto",
	"is_active",
	"last_used_at",
	"last_used_by",
	"last_used_order",
	"creation",
)
_OUTLET_SETTINGS_FIELDS = (
	"name",
	"require_cashier_refund_code",
	"refund_code_auto_mode",
	"refund_code_length",
)


@frappe.whitelist(methods=["GET", "POST"])
def get_refund_code_overview(
	outlet: str,
	search: str | None = None,
	include_inactive: bool | int | str = 1,
	date_from: str | None = None,
	date_to: str | None = None,
) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	include_flag = bool(parse_flag(include_inactive, "Tampilkan nonaktif"))
	clean_search = (optional_str(search, "Pencarian") or "").strip().lower()
	parsed_from = _parse_optional_date(date_from, "Tanggal mulai")
	parsed_to = _parse_optional_date(date_to, "Tanggal selesai")
	if parsed_from and parsed_to and parsed_to < parsed_from:
		frappe.throw("Tanggal selesai harus sama atau setelah tanggal mulai.", frappe.ValidationError)

	ensure_daily_refund_code(clean_outlet)
	settings = _get_outlet_settings(clean_outlet)
	now_dt = now_datetime()

	rows = frappe.get_all(
		"POS 2 Refund Code",
		filters={"outlet": clean_outlet},
		fields=list(_CODE_FIELDS),
		order_by="is_active desc, creation desc",
		limit=200,
	)
	shift_labels = _fetch_shift_labels(clean_outlet, [row.shift for row in rows if row.shift])
	user_names = _fetch_user_names([row.last_used_by for row in rows if row.last_used_by])

	active_code = None
	serialized = []
	for row in rows:
		item = _serialize_code(row, now_dt=now_dt, shift_labels=shift_labels, user_names=user_names)
		if active_code is None and item["effective_status"] == "Active":
			active_code = item
		if parsed_from or parsed_to:
			row_date = getdate(row.creation) if row.creation else None
			if row_date is None:
				continue
			if parsed_from and row_date < parsed_from:
				continue
			if parsed_to and row_date > parsed_to:
				continue
		if not include_flag and item["effective_status"] != "Active":
			continue
		if clean_search:
			haystack = f"{item['refund_code']} {item['description']} {item['shift_label']}".lower()
			if clean_search not in haystack:
				continue
		serialized.append(item)

	return {
		"settings": settings,
		"active_code": active_code,
		"codes": serialized,
	}


@frappe.whitelist(methods=["POST"])
def update_refund_code_settings(
	outlet: str,
	require_cashier_refund_code: bool | int | str | None = None,
	refund_code_auto_mode: str | None = None,
	refund_code_length: bool | int | str | None = None,
) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	updates = {}

	if require_cashier_refund_code is not None:
		updates["require_cashier_refund_code"] = parse_flag(
			require_cashier_refund_code, "Wajibkan kode refund kasir"
		)

	if refund_code_auto_mode is not None:
		clean_mode = require_str(refund_code_auto_mode, "Mode otomatisasi")
		if clean_mode not in VALID_AUTO_MODES:
			frappe.throw(
				f"Mode otomatisasi tidak valid. Pilihan: {', '.join(VALID_AUTO_MODES)}.",
				frappe.ValidationError,
			)
		updates["refund_code_auto_mode"] = clean_mode

	if refund_code_length is not None:
		parsed_len = parse_optional_int(refund_code_length, "Panjang kode")
		if parsed_len is None or parsed_len < MIN_CODE_LENGTH or parsed_len > MAX_CODE_LENGTH:
			frappe.throw(
				f"Panjang kode refund harus antara {MIN_CODE_LENGTH} hingga {MAX_CODE_LENGTH} karakter.",
				frappe.ValidationError,
			)
		updates["refund_code_length"] = parsed_len

	if updates:
		with pos2_api_context():
			frappe.db.set_value("POS 2 Outlet", clean_outlet, updates)

	active_auto = ensure_daily_refund_code(clean_outlet)
	return {
		"settings": _get_outlet_settings(clean_outlet),
		"active_auto_code": active_auto,
	}


@frappe.whitelist(methods=["POST"])
def create_refund_code(
	outlet: str,
	refund_code: str | None = None,
	auto_generate: bool | int | str = 0,
	description: str | None = None,
	max_uses: bool | int | str = 0,
	valid_from: str | None = None,
	valid_upto: str | None = None,
) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	auto_flag = bool(parse_flag(auto_generate, "Generate otomatis"))
	clean_desc = optional_str(description, "Keterangan") or ""
	parsed_max = parse_optional_int(max_uses, "Batas pemakaian", default=0)
	if parsed_max is None or parsed_max < 0:
		frappe.throw("Batas pemakaian tidak boleh bernilai negatif.", frappe.ValidationError)

	parsed_from = _parse_optional_datetime(valid_from, "Berlaku mulai")
	parsed_upto = _parse_optional_datetime(valid_upto, "Berlaku sampai")
	if parsed_from and parsed_upto and parsed_upto < parsed_from:
		frappe.throw(
			"Tanggal selesai berlaku harus sama atau setelah tanggal mulai berlaku.",
			frappe.ValidationError,
		)

	settings = _get_outlet_settings(clean_outlet)
	if auto_flag or not (optional_str(refund_code, "Kode refund") or ""):
		if not auto_flag:
			frappe.throw("Kode refund wajib diisi.", frappe.ValidationError)
		code_value = _generate_unique_code(clean_outlet, settings["refund_code_length"])
	else:
		code_value = normalize_code(refund_code)

	with pos2_api_context():
		# Creating a new code automatically expires all previous active codes for this outlet.
		_deactivate_active_codes(clean_outlet)
		doc = frappe.get_doc(
			{
				"doctype": "POS 2 Refund Code",
				"outlet": clean_outlet,
				"refund_code": code_value,
				"description": clean_desc,
				"is_auto_generated": 0,
				"max_uses": parsed_max,
				"used_count": 0,
				"valid_from": parsed_from,
				"valid_upto": parsed_upto,
				"is_active": 1,
			}
		)
		doc.insert()

	return _serialize_code(doc, now_dt=now_datetime(), shift_labels={}, user_names={})


@frappe.whitelist(methods=["POST"])
def toggle_refund_code(outlet: str, name: str, is_active: bool | int | str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_name = require_str(name, "Kode refund")
	next_active = parse_flag(is_active, "Status aktif")

	doc = _get_scoped_code_doc(clean_outlet, clean_name)
	with pos2_api_context():
		if next_active:
			_deactivate_active_codes(clean_outlet, keep_name=doc.name)
		doc.is_active = next_active
		doc.save()

	shift_labels = _fetch_shift_labels(clean_outlet, [doc.shift] if doc.shift else [])
	user_names = _fetch_user_names([doc.last_used_by] if doc.last_used_by else [])
	return _serialize_code(doc, now_dt=now_datetime(), shift_labels=shift_labels, user_names=user_names)


@frappe.whitelist(methods=["POST"])
def delete_refund_code(outlet: str, name: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	clean_name = require_str(name, "Kode refund")

	doc = _get_scoped_code_doc(clean_outlet, clean_name)
	with pos2_api_context():
		frappe.delete_doc("POS 2 Refund Code", doc.name, ignore_permissions=True)

	return {"deleted": clean_name}


@frappe.whitelist(methods=["POST"])
def rotate_refund_code_now(outlet: str) -> dict:
	clean_outlet = _require_manager_outlet(outlet)
	settings = _get_outlet_settings(clean_outlet)
	now_dt = now_datetime()
	mode = settings["refund_code_auto_mode"]

	shift_name = None
	shift_label = ""
	rotation_date = None
	valid_upto = None
	description = "Rotasi manual"

	if mode == "Daily":
		rotation_date = getdate(now_dt)
		valid_upto = datetime.combine(rotation_date, time(23, 59, 59))
		description = f"Otomatis Harian {rotation_date.strftime('%d/%m/%Y')}"
	elif mode == "Per Shift":
		latest_shift = frappe.db.get_value(
			"POS 2 Shift",
			{"outlet": clean_outlet, "status": "Open"},
			["name", "shift_label"],
			order_by="opened_at desc",
			as_dict=True,
		)
		if latest_shift:
			shift_name = latest_shift.name
			shift_label = latest_shift.shift_label or ""
		description = f"Otomatis Shift ({shift_label})" if shift_label else "Otomatis Shift"

	return _replace_auto_code(
		clean_outlet,
		length=settings["refund_code_length"],
		description=description,
		rotation_date=rotation_date,
		valid_upto=valid_upto,
		shift=shift_name,
		shift_label=shift_label,
	)


def ensure_daily_refund_code(outlet: str) -> dict | None:
	settings = _get_outlet_settings(outlet)
	if settings["refund_code_auto_mode"] != "Daily":
		return None

	now_dt = now_datetime()
	today_date = getdate(now_dt)

	existing = frappe.get_all(
		"POS 2 Refund Code",
		filters={
			"outlet": outlet,
			"is_auto_generated": 1,
			"is_active": 1,
			"rotation_date": today_date,
		},
		fields=list(_CODE_FIELDS),
		order_by="creation desc",
		limit=1,
	)
	if existing:
		_deactivate_active_codes(outlet, keep_name=existing[0].name)
		return _serialize_code(existing[0], now_dt=now_dt, shift_labels={}, user_names={})

	return _replace_auto_code(
		outlet,
		length=settings["refund_code_length"],
		description=f"Otomatis Harian {today_date.strftime('%d/%m/%Y')}",
		rotation_date=today_date,
		valid_upto=datetime.combine(today_date, time(23, 59, 59)),
	)


def rotate_shift_refund_code(outlet: str, shift_name: str, shift_label: str = "") -> dict | None:
	settings = _get_outlet_settings(outlet)
	if settings["refund_code_auto_mode"] != "Per Shift":
		return None

	clean_label = (shift_label or "").strip()
	desc = f"Otomatis Shift ({clean_label})" if clean_label else "Otomatis Shift"
	return _replace_auto_code(
		outlet,
		length=settings["refund_code_length"],
		description=desc,
		shift=shift_name,
		shift_label=clean_label,
	)


def rotate_daily_refund_codes() -> None:
	outlets = frappe.get_all(
		"POS 2 Outlet",
		filters={"is_active": 1, "refund_code_auto_mode": "Daily"},
		pluck="name",
	)
	for outlet_name in outlets:
		ensure_daily_refund_code(outlet_name)


def validate_and_consume_refund_code(
	outlet: str,
	raw_code: str | None,
	*,
	order_name: str,
	actor: str,
	now_dt=None,
) -> str:
	clean_code = normalize_code(optional_str(raw_code, "Kode refund"))
	if not clean_code:
		frappe.throw("Kode refund wajib diisi untuk melakukan transaksi ini.", frappe.ValidationError)

	check_dt = get_datetime(now_dt) if now_dt else now_datetime()
	rows = frappe.db.sql(
		"SELECT name, refund_code, is_active, max_uses, used_count, valid_from, valid_upto "
		"FROM `tabPOS 2 Refund Code` WHERE outlet = %s AND refund_code = %s FOR UPDATE",
		(outlet, clean_code),
		as_dict=True,
	)
	if not rows:
		frappe.throw("Kode refund tidak ditemukan atau tidak valid.", frappe.ValidationError)

	row = rows[0]
	if not cint(row.is_active):
		frappe.throw("Kode refund sudah tidak aktif.", frappe.ValidationError)
	if row.valid_from and check_dt < get_datetime(row.valid_from):
		frappe.throw("Kode refund belum berlaku.", frappe.ValidationError)
	if row.valid_upto and check_dt > get_datetime(row.valid_upto):
		frappe.throw("Kode refund sudah kedaluwarsa.", frappe.ValidationError)

	max_uses = cint(row.max_uses)
	used_count = cint(row.used_count)
	if max_uses > 0 and used_count >= max_uses:
		frappe.throw("Kuota kode refund sudah habis.", frappe.ValidationError)

	next_used = used_count + 1
	updates = {
		"used_count": next_used,
		"last_used_at": check_dt,
		"last_used_by": actor,
		"last_used_order": order_name,
	}
	if max_uses > 0 and next_used >= max_uses:
		updates["is_active"] = 0

	frappe.db.set_value("POS 2 Refund Code", row.name, updates)
	return row.refund_code


def _require_manager_outlet(outlet: str) -> str:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)
	if not frappe.db.exists("POS 2 Outlet", clean_outlet):
		frappe.throw(f"Outlet '{clean_outlet}' tidak ditemukan.", frappe.DoesNotExistError)
	return clean_outlet


def _get_outlet_settings(outlet: str) -> dict:
	row = frappe.db.get_value("POS 2 Outlet", outlet, list(_OUTLET_SETTINGS_FIELDS), as_dict=True)
	if not row:
		frappe.throw(f"Outlet '{outlet}' tidak ditemukan.", frappe.DoesNotExistError)
	mode = row.refund_code_auto_mode if row.refund_code_auto_mode in VALID_AUTO_MODES else "Off"
	length = cint(row.refund_code_length) or DEFAULT_CODE_LENGTH
	length = max(MIN_CODE_LENGTH, min(MAX_CODE_LENGTH, length))
	return {
		"require_cashier_refund_code": cint(row.require_cashier_refund_code),
		"refund_code_auto_mode": mode,
		"refund_code_length": length,
	}


def _get_scoped_code_doc(clean_outlet: str, name: str):
	if not frappe.db.exists("POS 2 Refund Code", name):
		frappe.throw("Kode refund tidak ditemukan.", frappe.DoesNotExistError)
	doc = frappe.get_doc("POS 2 Refund Code", name)
	if doc.outlet != clean_outlet:
		frappe.throw(f"Kode refund bukan milik outlet {clean_outlet}.", frappe.PermissionError)
	return doc


def _deactivate_active_codes(outlet: str, *, keep_name: str | None = None) -> None:
	with pos2_api_context():
		if keep_name:
			frappe.db.sql(
				"UPDATE `tabPOS 2 Refund Code` SET is_active = 0 "
				"WHERE outlet = %s AND is_active = 1 AND name != %s",
				(outlet, keep_name),
			)
		else:
			frappe.db.sql(
				"UPDATE `tabPOS 2 Refund Code` SET is_active = 0 "
				"WHERE outlet = %s AND is_active = 1",
				(outlet,),
			)


def _replace_auto_code(
	outlet: str,
	*,
	length: int,
	description: str,
	rotation_date=None,
	valid_upto=None,
	shift: str | None = None,
	shift_label: str = "",
) -> dict:
	_deactivate_active_codes(outlet)
	code_value = _generate_unique_code(outlet, length)
	with pos2_api_context():
		doc = frappe.get_doc(
			{
				"doctype": "POS 2 Refund Code",
				"outlet": outlet,
				"refund_code": code_value,
				"description": description,
				"is_auto_generated": 1,
				"shift": shift,
				"rotation_date": rotation_date,
				"max_uses": 0,
				"used_count": 0,
				"valid_from": now_datetime(),
				"valid_upto": valid_upto,
				"is_active": 1,
			}
		)
		# System-triggered rotation may run under Cashier's open_shift session; public callers enforce ROLE_MANAGER.
		doc.insert(ignore_permissions=True)

	shift_labels = {shift: shift_label} if shift else {}
	return _serialize_code(doc, now_dt=now_datetime(), shift_labels=shift_labels, user_names={})


def _generate_unique_code(outlet: str, length: int) -> str:
	safe_len = max(MIN_CODE_LENGTH, min(MAX_CODE_LENGTH, cint(length) or DEFAULT_CODE_LENGTH))
	for _ in range(25):
		candidate = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(safe_len))
		if not frappe.db.exists("POS 2 Refund Code", {"outlet": outlet, "refund_code": candidate}):
			return candidate
	frappe.throw("Gagal membuat kode refund unik. Silakan coba lagi.", frappe.ValidationError)


def _parse_optional_date(raw: str | None, label: str):
	clean = optional_str(raw, label)
	if not clean:
		return None
	try:
		return getdate(clean)
	except Exception:
		frappe.throw(f"{label} tidak valid.", frappe.ValidationError)


def _parse_optional_datetime(raw: str | None, label: str):
	clean = optional_str(raw, label)
	if not clean:
		return None
	try:
		return get_datetime(clean)
	except Exception:
		frappe.throw(f"{label} tidak valid.", frappe.ValidationError)


def _compute_effective_status(row, now_dt) -> str:
	if not cint(row.get("is_active")):
		return "Inactive"
	max_uses = cint(row.get("max_uses"))
	used_count = cint(row.get("used_count"))
	if max_uses > 0 and used_count >= max_uses:
		return "Exhausted"
	valid_upto = row.get("valid_upto")
	if valid_upto and now_dt > get_datetime(valid_upto):
		return "Expired"
	return "Active"


def _serialize_code(row, *, now_dt, shift_labels: dict[str, str], user_names: dict[str, str]) -> dict:
	last_user = row.get("last_used_by") or ""
	shift_name = row.get("shift") or None
	return {
		"name": row.get("name"),
		"outlet": row.get("outlet"),
		"refund_code": row.get("refund_code") or "",
		"description": row.get("description") or "",
		"is_auto_generated": cint(row.get("is_auto_generated")),
		"shift": shift_name,
		"shift_label": shift_labels.get(shift_name, "") if shift_name else "",
		"rotation_date": str(row.get("rotation_date")) if row.get("rotation_date") else None,
		"max_uses": cint(row.get("max_uses")),
		"used_count": cint(row.get("used_count")),
		"valid_from": str(row.get("valid_from")) if row.get("valid_from") else None,
		"valid_upto": str(row.get("valid_upto")) if row.get("valid_upto") else None,
		"is_active": cint(row.get("is_active")),
		"effective_status": _compute_effective_status(row, now_dt),
		"last_used_at": str(row.get("last_used_at")) if row.get("last_used_at") else None,
		"last_used_by": last_user or None,
		"last_used_by_name": user_names.get(last_user, last_user) if last_user else "",
		"last_used_order": row.get("last_used_order") or None,
		"creation": str(row.get("creation")) if row.get("creation") else None,
	}


def _fetch_shift_labels(outlet: str, shift_names: list[str]) -> dict[str, str]:
	unique = sorted({name for name in shift_names if name})
	if not unique:
		return {}
	rows = frappe.get_all(
		"POS 2 Shift",
		filters={"outlet": outlet, "name": ["in", unique]},
		fields=["name", "shift_label"],
		limit=0,
	)
	return {row.name: row.shift_label or "" for row in rows}


def _fetch_user_names(user_ids: list[str]) -> dict[str, str]:
	unique = sorted({uid for uid in user_ids if uid})
	if not unique:
		return {}
	rows = frappe.get_all(
		"User",
		filters={"name": ["in", unique]},
		fields=["name", "full_name"],
		limit=0,
	)
	return {row.name: row.full_name or row.name for row in rows}
