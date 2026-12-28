from datetime import time, timedelta

import frappe
from frappe import _
from frappe.utils import cint, get_datetime

MAX_SLOT_NAME_LENGTH = 80


def coerce_time(raw) -> time | None:
	if raw is None or raw == "":
		return None
	if isinstance(raw, time):
		return raw
	if isinstance(raw, timedelta):
		total_sec = int(raw.total_seconds()) % 86400
		return time(total_sec // 3600, (total_sec % 3600) // 60, total_sec % 60)
	text = str(raw).strip()
	if not text:
		return None
	parts = text.split(":")
	if len(parts) not in (2, 3):
		return None
	try:
		hour = int(parts[0])
		minute = int(parts[1])
		second = int(parts[2]) if len(parts) == 3 else 0
		return time(hour, minute, second)
	except ValueError:
		return None


def format_time_hm(value) -> str:
	parsed = coerce_time(value)
	if not parsed:
		return ""
	return f"{parsed.hour:02d}:{parsed.minute:02d}"


def format_time_hms(value) -> str | None:
	parsed = coerce_time(value)
	if not parsed:
		return None
	return f"{parsed.hour:02d}:{parsed.minute:02d}:{parsed.second:02d}"


def is_time_in_slot(current_t: time, start_t: time | None, end_t: time | None) -> bool:
	if not start_t or not end_t:
		return False
	if start_t <= end_t:
		return start_t <= current_t <= end_t
	return current_t >= start_t or current_t <= end_t


def _parse_slot_time(raw, label: str) -> str | None:
	if raw is None:
		return None
	if isinstance(raw, str) and not raw.strip():
		return None
	parsed = coerce_time(raw)
	if parsed is None:
		frappe.throw(
			_("{0} harus berupa format jam HH:MM (contoh: 08:00).").format(label),
			frappe.ValidationError,
		)
	return format_time_hms(parsed)


def normalize_shift_slot_entry(entry, *, default_order: int = 10) -> dict:
	if isinstance(entry, dict):
		raw_name = entry.get("slot_name")
		raw_start = entry.get("start_time")
		raw_end = entry.get("end_time")
		raw_require = entry.get("require_opening_cash", 1)
		raw_order = entry.get("sort_order", default_order)
	else:
		raw_name = getattr(entry, "slot_name", None)
		raw_start = getattr(entry, "start_time", None)
		raw_end = getattr(entry, "end_time", None)
		raw_require = getattr(entry, "require_opening_cash", 1)
		raw_order = getattr(entry, "sort_order", default_order)

	slot_name = str(raw_name or "").strip()
	if not slot_name:
		frappe.throw(_("Nama slot shift wajib diisi."), frappe.ValidationError)
	if len(slot_name) > MAX_SLOT_NAME_LENGTH:
		frappe.throw(
			_("Nama slot shift maksimal {0} karakter.").format(MAX_SLOT_NAME_LENGTH),
			frappe.ValidationError,
		)

	start_hms = _parse_slot_time(raw_start, _("Jam mulai"))
	end_hms = _parse_slot_time(raw_end, _("Jam selesai"))
	if bool(start_hms) != bool(end_hms):
		frappe.throw(
			_("Jam mulai dan jam selesai pada shift '{0}' harus diisi berpasangan atau dikosongkan keduanya.").format(
				slot_name
			),
			frappe.ValidationError,
		)

	if isinstance(raw_order, bool):
		frappe.throw(_("Urutan shift harus berupa angka."), frappe.ValidationError)
	try:
		sort_order = int(default_order if raw_order in (None, "") else raw_order)
	except (TypeError, ValueError):
		frappe.throw(_("Urutan shift harus berupa angka."), frappe.ValidationError)
	if sort_order < 0:
		frappe.throw(_("Urutan shift tidak boleh negatif."), frappe.ValidationError)

	require_cash = 1 if (raw_require is None or cint(raw_require)) else 0
	return {
		"slot_name": slot_name,
		"start_time": start_hms,
		"end_time": end_hms,
		"require_opening_cash": require_cash,
		"sort_order": sort_order,
	}


def normalize_shift_slot_rows(rows) -> list[dict]:
	if not rows:
		return []
	normalized: list[tuple[int, int, dict]] = []
	seen: set[str] = set()
	for idx, row in enumerate(rows):
		item = normalize_shift_slot_entry(row, default_order=(idx + 1) * 10)
		key = item["slot_name"].casefold()
		if key in seen:
			frappe.throw(
				_("Nama slot shift '{0}' tidak boleh duplikat.").format(item["slot_name"]),
				frappe.ValidationError,
			)
		seen.add(key)
		normalized.append((item["sort_order"], idx, item))
	normalized.sort(key=lambda entry: (entry[0], entry[1]))
	return [entry[2] for entry in normalized]


def serialize_shift_slot_row(row, *, current_t: time | None = None) -> dict:
	if isinstance(row, dict):
		slot_name = (row.get("slot_name") or "").strip()
		start_raw = row.get("start_time")
		end_raw = row.get("end_time")
		require_cash = cint(row.get("require_opening_cash", 1))
		sort_order = cint(row.get("sort_order", 10))
	else:
		slot_name = (getattr(row, "slot_name", None) or "").strip()
		start_raw = getattr(row, "start_time", None)
		end_raw = getattr(row, "end_time", None)
		require_cash = cint(getattr(row, "require_opening_cash", 1))
		sort_order = cint(getattr(row, "sort_order", 10))

	start_t = coerce_time(start_raw)
	end_t = coerce_time(end_raw)
	data = {
		"slot_name": slot_name,
		"start_time": format_time_hm(start_t),
		"end_time": format_time_hm(end_t),
		"require_opening_cash": 1 if require_cash else 0,
		"sort_order": sort_order,
	}
	if current_t is not None:
		data["is_suggested"] = bool(start_t and end_t and is_time_in_slot(current_t, start_t, end_t))
	return data


def load_global_shift_slots(*, current_t: time | None = None) -> list[dict]:
	if not frappe.db.table_exists("POS 2 Shift Slot"):
		return []
	rows = frappe.get_all(
		"POS 2 Shift Slot",
		filters={
			"parent": "POS 2 Settings",
			"parenttype": "POS 2 Settings",
			"parentfield": "shift_slots",
		},
		fields=["slot_name", "start_time", "end_time", "require_opening_cash", "sort_order", "idx"],
		order_by="sort_order asc, idx asc",
		limit=0,
	)
	return [
		serialize_shift_slot_row(row, current_t=current_t)
		for row in rows
		if (row.slot_name or "").strip()
	]


def load_outlet_shift_slots(outlet: str, *, current_t: time | None = None) -> list[dict]:
	if not outlet or not frappe.db.table_exists("POS 2 Shift Slot"):
		return []
	rows = frappe.get_all(
		"POS 2 Shift Slot",
		filters={
			"parent": outlet,
			"parenttype": "POS 2 Outlet",
			"parentfield": "shift_slots",
		},
		fields=["slot_name", "start_time", "end_time", "require_opening_cash", "sort_order", "idx"],
		order_by="sort_order asc, idx asc",
		limit=0,
	)
	return [
		serialize_shift_slot_row(row, current_t=current_t)
		for row in rows
		if (row.slot_name or "").strip()
	]


def fetch_outlet_shift_slots_map(outlet_names: list[str]) -> dict[str, list[dict]]:
	if not outlet_names or not frappe.db.table_exists("POS 2 Shift Slot"):
		return {}
	rows = frappe.get_all(
		"POS 2 Shift Slot",
		filters={
			"parent": ["in", outlet_names],
			"parenttype": "POS 2 Outlet",
			"parentfield": "shift_slots",
		},
		fields=["parent", "slot_name", "start_time", "end_time", "require_opening_cash", "sort_order", "idx"],
		order_by="parent asc, sort_order asc, idx asc",
		limit=0,
	)
	grouped: dict[str, list[dict]] = {}
	for row in rows:
		if (row.slot_name or "").strip():
			grouped.setdefault(row.parent, []).append(serialize_shift_slot_row(row))
	return grouped


def resolve_effective_shift_slots(
	outlet: str,
	*,
	enable_shift_slots: int | bool,
	now_dt=None,
) -> tuple[list[dict], str]:
	current_t = get_datetime(now_dt).time() if now_dt is not None else None
	if cint(enable_shift_slots):
		outlet_slots = load_outlet_shift_slots(outlet, current_t=current_t)
		if outlet_slots:
			return outlet_slots, "outlet"
	global_slots = load_global_shift_slots(current_t=current_t)
	if global_slots:
		return global_slots, "global"
	return [], "none"
