from datetime import datetime, time, timedelta
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import cint, get_datetime, getdate, now_datetime

from ropi_pos_2.api.common import (
	next_document_number,
	optional_str,
	parse_dict_arg,
	parse_float,
	pos2_api_context,
	require_str,
)
from ropi_pos_2.api.refund_codes import rotate_shift_refund_code
from ropi_pos_2.access_policy import (
	ROLE_CASHIER,
	has_capability,
	require_capability,
	require_outlet_access,
)
from ropi_pos_2.primitives import (
	fetch_user_full_names,
	money,
	to_decimal as _to_decimal,
)
from ropi_pos_2.validation import normalize_code

SHIFT_HEADER_FIELDS = (
	"name",
	"outlet",
	"cashier",
	"shift_label",
	"shift_slot",
	"status",
	"opened_at",
	"closed_at",
	"closed_by",
	"schedule_start",
	"schedule_end",
	"schedule_deadline",
	"opening_cash",
	"handover_from",
	"handover_expected_cash",
	"handover_difference",
	"total_cash_expenses",
	"expected_cash",
	"closing_cash",
	"cash_difference",
	"total_orders",
	"total_gross_sales",
	"total_discounts",
	"total_voids",
	"total_returns",
	"total_net_sales",
	"closing_notes",
)
SHIFT_MONEY_FIELDS = (
	"opening_cash",
	"handover_expected_cash",
	"handover_difference",
	"total_cash_expenses",
	"expected_cash",
	"closing_cash",
	"cash_difference",
	"total_gross_sales",
	"total_discounts",
	"total_voids",
	"total_returns",
	"total_net_sales",
)
OUTLET_INFO_FIELDS = (
	"name",
	"outlet_name",
	"address",
	"phone",
	"receipt_header",
	"receipt_footer",
	"receipt_paper_width",
	"is_training",
	"require_shift",
	"enable_shift_slots",
	"enable_blind_closing",
)
SHIFT_ORDER_FIELDS = (
	"name",
	"order_no",
	"order_datetime",
	"status",
	"is_return",
	"buyer_name",
	"table_label",
	"grand_total",
	"payment_method_name",
	"payment_category",
)
VALID_DRAFT_ACTIONS = ("cancel_all", "transfer_next_shift")

_JOIN_CACHE_PREFIX = "ropi_pos_2:joined_shift"
_ZERO = Decimal("0")
_CENT = Decimal("0.01")
_MAX_ABS_DECIMAL = Decimal("1e18")


def get_outlet_open_shift(outlet: str) -> dict | None:
	clean_outlet = normalize_code(outlet)
	rows = frappe.get_all(
		"POS 2 Shift",
		filters={"outlet": clean_outlet, "status": "Open"},
		fields=list(SHIFT_HEADER_FIELDS),
		order_by="opened_at desc, modified desc",
		limit=1,
	)
	if not rows:
		return None
	row = rows[0]
	user_names = fetch_user_full_names([row.cashier, row.closed_by])
	return serialize_shift_row(row, user_names)


def get_active_shift_for_user(
	outlet: str,
	user: str | None = None,
	access: dict | None = None,
) -> dict | None:
	clean_outlet = normalize_code(outlet)
	actor = user or frappe.session.user
	open_shift = get_outlet_open_shift(clean_outlet)
	if not open_shift:
		return None
	if open_shift["cashier"] == actor:
		open_shift["is_owner"] = True
		open_shift["is_joined"] = False
		return open_shift
	if _is_user_joined_to_shift(clean_outlet, actor, open_shift["name"]):
		if access is None or has_capability(access, "can_join_shift"):
			open_shift["is_owner"] = False
			open_shift["is_joined"] = True
			return open_shift
	return None


def resolve_active_shift_for_checkout(
	outlet: str,
	user: str,
	access: dict,
	*,
	require_shift: bool,
) -> str | None:
	"""Resolve single-drawer shift for checkout/draft/void/return operations."""
	clean_outlet = normalize_code(outlet)
	open_row = frappe.db.get_value(
		"POS 2 Shift",
		{"outlet": clean_outlet, "status": "Open"},
		["name", "cashier"],
		as_dict=True,
	)
	if not open_row:
		if require_shift:
			frappe.throw(_("Silakan buka shift terlebih dahulu."), frappe.ValidationError)
		return None
	if open_row.cashier == user or has_capability(access, "can_join_shift"):
		return open_row.name
	cashier_name = fetch_user_full_names([open_row.cashier]).get(open_row.cashier, open_row.cashier)
	frappe.throw(
		_("Shift outlet sedang dibuka oleh {0}. Minta kasir tersebut menutup shift terlebih dahulu.").format(
			cashier_name
		),
		frappe.PermissionError,
	)


def get_opening_context(outlet: str, user: str | None = None, access: dict | None = None) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	actor = user or frappe.session.user
	resolved_access = access or require_outlet_access(clean_outlet, min_role=ROLE_CASHIER, user=actor)
	outlet_info = get_outlet_info(clean_outlet)
	if not outlet_info:
		frappe.throw(_("Outlet '{0}' tidak ditemukan.").format(clean_outlet), frappe.DoesNotExistError)

	now_dt = now_datetime()
	open_shift = get_outlet_open_shift(clean_outlet)
	is_owner = bool(open_shift and open_shift["cashier"] == actor)
	can_join_cap = has_capability(resolved_access, "can_join_shift")
	is_joined = bool(
		open_shift and not is_owner and can_join_cap and _is_user_joined_to_shift(clean_outlet, actor, open_shift["name"])
	)
	if open_shift:
		open_shift["is_owner"] = is_owner
		open_shift["is_joined"] = is_joined

	handover = _find_today_handover(clean_outlet, now_dt)
	slots = _load_outlet_shift_slots(clean_outlet, now_dt) if cint(outlet_info.get("enable_shift_slots")) else []
	pending_transferred_drafts = frappe.db.count(
		"POS 2 Order",
		{"outlet": clean_outlet, "status": "Draft", "shift": ["in", ["", None]]},
	)

	return {
		"outlet": outlet_info,
		"server_now": str(now_dt),
		"active_shift": open_shift,
		"can_open": open_shift is None,
		"can_join": bool(open_shift and (is_owner or can_join_cap)),
		"can_force_close": bool(open_shift and has_capability(resolved_access, "can_join_shift")),
		"handover": handover,
		"slots": slots,
		"pending_transferred_drafts": cint(pending_transferred_drafts),
	}


def open_or_join_shift(
	outlet: str,
	*,
	opening_cash: bool | float | int | str = 0,
	shift_label: str | None = None,
	shift_slot: str | None = None,
	join_existing: bool = False,
	user: str | None = None,
	access: dict | None = None,
) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	actor = user or frappe.session.user
	resolved_access = access or require_outlet_access(clean_outlet, min_role=ROLE_CASHIER, user=actor)

	# Lock the outlet row so two cashiers cannot concurrently open two shifts on the same drawer.
	outlet_locked = frappe.db.sql(
		"SELECT name, enable_shift_slots FROM `tabPOS 2 Outlet` WHERE name = %s FOR UPDATE",
		(clean_outlet,),
		as_dict=True,
	)
	if not outlet_locked:
		frappe.throw(_("Outlet '{0}' tidak ditemukan.").format(clean_outlet), frappe.DoesNotExistError)
	outlet_row = outlet_locked[0]

	open_rows = frappe.db.sql(
		"SELECT name, cashier FROM `tabPOS 2 Shift` WHERE outlet = %s AND status = 'Open' LIMIT 1 FOR UPDATE",
		(clean_outlet,),
		as_dict=True,
	)
	existing = open_rows[0] if open_rows else None

	if join_existing:
		if not existing:
			frappe.throw(_("Tidak ada shift aktif untuk digabung di outlet ini."), frappe.ValidationError)
		if existing.cashier != actor and not has_capability(resolved_access, "can_join_shift"):
			frappe.throw(
				_("Anda tidak memiliki izin untuk bergabung ke shift kasir lain."),
				frappe.PermissionError,
			)
		if existing.cashier != actor:
			_mark_user_joined_shift(clean_outlet, actor, existing.name)
		shift_doc = frappe.get_doc("POS 2 Shift", existing.name)
		user_names = fetch_user_full_names([shift_doc.cashier, shift_doc.closed_by])
		result = serialize_shift_row(shift_doc, user_names)
		result["is_owner"] = shift_doc.cashier == actor
		result["is_joined"] = shift_doc.cashier != actor
		result["server_now"] = str(now_datetime())
		return result

	if existing:
		if existing.cashier == actor:
			frappe.throw(
				_("Kasir {0} masih memiliki shift terbuka ({1}) di outlet {2}.").format(
					actor, existing.name, clean_outlet
				),
				frappe.ValidationError,
			)
		cashier_name = fetch_user_full_names([existing.cashier]).get(existing.cashier, existing.cashier)
		frappe.throw(
			_("Outlet {0} masih memiliki shift terbuka oleh {1} ({2}). Tutup shift tersebut terlebih dahulu.").format(
				clean_outlet, cashier_name, existing.name
			),
			frappe.ValidationError,
		)

	cash_amount = parse_non_negative_cash(opening_cash, "Modal awal")
	clean_label = optional_str(shift_label, "Label shift") or ""
	clean_slot = optional_str(shift_slot, "Slot shift") or ""
	now_dt = now_datetime()

	schedule_start = None
	schedule_end = None
	schedule_deadline = None
	if cint(outlet_row.enable_shift_slots):
		slot_meta = _resolve_shift_slot(clean_outlet, clean_slot, now_dt)
		if slot_meta:
			clean_slot = slot_meta["slot_name"]
			if not clean_label:
				clean_label = slot_meta["slot_name"]
			schedule_start = slot_meta["schedule_start"]
			schedule_end = slot_meta["schedule_end"]
			schedule_deadline = slot_meta["schedule_deadline"]
	elif clean_slot and not clean_label:
		clean_label = clean_slot

	handover = _find_today_handover(clean_outlet, now_dt)
	handover_from = handover["shift"] if handover else None
	handover_expected = _to_decimal(handover["closing_cash"]) if handover else _ZERO
	handover_diff = (_to_decimal(cash_amount) - handover_expected) if handover else _ZERO

	with pos2_api_context():
		doc = frappe.get_doc(
			{
				"doctype": "POS 2 Shift",
				"outlet": clean_outlet,
				"cashier": actor,
				"shift_label": clean_label,
				"shift_slot": clean_slot,
				"status": "Open",
				"opened_at": now_dt,
				"opening_cash": cash_amount,
				"handover_from": handover_from,
				"handover_expected_cash": money(handover_expected),
				"handover_difference": money(handover_diff),
				"schedule_start": schedule_start,
				"schedule_end": schedule_end,
				"schedule_deadline": schedule_deadline,
			}
		)
		doc.insert()

	adopted_drafts = _adopt_transferred_drafts(clean_outlet, doc.name)
	clear_joined_shifts_for_outlet(clean_outlet)
	rotate_shift_refund_code(clean_outlet, doc.name, clean_label)
	user_names = fetch_user_full_names([doc.cashier, doc.closed_by])
	result = serialize_shift_row(doc, user_names)
	result["is_owner"] = True
	result["is_joined"] = False
	result["adopted_drafts"] = adopted_drafts
	result["server_now"] = str(now_dt)
	return result


def compute_shift_metrics(shift_doc) -> dict:
	rows = frappe.get_all(
		"POS 2 Order",
		filters={"shift": shift_doc.name, "outlet": shift_doc.outlet},
		fields=[
			"name",
			"order_no",
			"order_datetime",
			"status",
			"is_return",
			"buyer_name",
			"table_label",
			"subtotal",
			"discount_amount",
			"grand_total",
			"payment_method",
			"payment_method_name",
			"payment_category",
		],
		order_by="order_datetime asc, creation asc",
		limit=0,
	)

	total_orders = 0
	total_gross_sales = _ZERO
	total_discounts = _ZERO
	paid_grand_total = _ZERO
	total_voids = _ZERO
	total_returns = _ZERO
	cash_in = _ZERO
	cash_out = _ZERO
	payment_buckets: dict[tuple[str | None, str, str], dict] = {}
	pending_drafts: list[dict] = []
	finalized_orders: list[dict] = []

	for row in rows:
		status = row.status
		is_return = bool(cint(row.is_return))
		subtotal = _to_decimal(row.subtotal)
		discount_amount = _to_decimal(row.discount_amount)
		grand_total = _to_decimal(row.grand_total)
		pm_key = (
			row.payment_method or None,
			row.payment_method_name or "",
			row.payment_category or "",
		)

		if status == "Draft":
			pending_drafts.append(
				{
					"name": row.name,
					"order_no": row.order_no or row.name,
					"order_datetime": str(row.order_datetime) if row.order_datetime else None,
					"buyer_name": row.buyer_name or "",
					"table_label": row.table_label or "",
					"grand_total": money(grand_total),
				}
			)
			continue

		finalized_orders.append(
			{
				"name": row.name,
				"order_no": row.order_no or row.name,
				"order_datetime": str(row.order_datetime) if row.order_datetime else None,
				"status": status,
				"is_return": cint(row.is_return),
				"buyer_name": row.buyer_name or "",
				"table_label": row.table_label or "",
				"grand_total": money(grand_total),
				"payment_method_name": row.payment_method_name or "",
				"payment_category": row.payment_category or "",
			}
		)

		if status == "Paid" and not is_return:
			total_orders += 1
			total_gross_sales += subtotal
			total_discounts += discount_amount
			paid_grand_total += grand_total
			if row.payment_category == "Tunai":
				cash_in += grand_total
			bucket = payment_buckets.setdefault(pm_key, {"order_count": 0, "total_amount": _ZERO})
			bucket["order_count"] += 1
			bucket["total_amount"] += grand_total
		elif status == "Voided":
			total_voids += grand_total
		elif status == "Returned":
			abs_grand = abs(grand_total)
			total_returns += abs_grand
			if row.payment_category == "Tunai":
				cash_out += abs_grand
			bucket = payment_buckets.setdefault(pm_key, {"order_count": 0, "total_amount": _ZERO})
			bucket["total_amount"] -= abs_grand

	cash_expenses, total_cash_expenses = fetch_shift_cash_expenses(shift_doc.outlet, shift_doc.name)
	total_net_sales = paid_grand_total - total_returns
	expected_cash = _to_decimal(shift_doc.opening_cash) + cash_in - cash_out - total_cash_expenses

	payments = [
		{
			"payment_method": pm_key[0],
			"payment_method_name": pm_key[1],
			"payment_category": pm_key[2],
			"order_count": bucket["order_count"],
			"total_amount": money(bucket["total_amount"]),
		}
		for pm_key, bucket in sorted(
			payment_buckets.items(),
			key=lambda item: (item[0][2], item[0][1], item[0][0] or ""),
		)
	]

	return {
		"expected_cash": money(expected_cash),
		"total_cash_expenses": money(total_cash_expenses),
		"cash_expenses": cash_expenses,
		"total_orders": total_orders,
		"total_gross_sales": money(total_gross_sales),
		"total_discounts": money(total_discounts),
		"total_voids": money(total_voids),
		"total_returns": money(total_returns),
		"total_net_sales": money(total_net_sales),
		"payments": payments,
		"pending_drafts": pending_drafts,
		"pending_draft_count": len(pending_drafts),
		"orders": finalized_orders,
	}


def metrics_from_closed_shift(shift_doc) -> dict:
	payments = [
		{
			"payment_method": row.payment_method or None,
			"payment_method_name": row.payment_method_name or "",
			"payment_category": row.payment_category or "",
			"order_count": cint(row.order_count),
			"total_amount": money(_to_decimal(row.total_amount)),
		}
		for row in (shift_doc.payments or [])
	]
	cash_expenses, _ = fetch_shift_cash_expenses(shift_doc.outlet, shift_doc.name)
	return {
		"expected_cash": money(_to_decimal(shift_doc.expected_cash)),
		"total_cash_expenses": money(_to_decimal(shift_doc.get("total_cash_expenses"))),
		"cash_expenses": cash_expenses,
		"total_orders": cint(shift_doc.total_orders),
		"total_gross_sales": money(_to_decimal(shift_doc.total_gross_sales)),
		"total_discounts": money(_to_decimal(shift_doc.total_discounts)),
		"total_voids": money(_to_decimal(shift_doc.total_voids)),
		"total_returns": money(_to_decimal(shift_doc.total_returns)),
		"total_net_sales": money(_to_decimal(shift_doc.total_net_sales)),
		"payments": payments,
		"pending_drafts": [],
		"pending_draft_count": 0,
	}


def build_closing_summary(
	shift_doc,
	access: dict,
	*,
	for_force_close: bool = False,
	include_orders: bool = True,
) -> dict:
	if shift_doc.status == "Closed":
		metrics = metrics_from_closed_shift(shift_doc)
		cash_difference = money(_to_decimal(shift_doc.cash_difference))
		if include_orders:
			metrics["orders"] = fetch_shift_orders(shift_doc.outlet, shift_doc.name)
	else:
		metrics = compute_shift_metrics(shift_doc)
		cash_difference = 0.0
		if not include_orders:
			metrics.pop("orders", None)

	outlet_info = get_outlet_info(shift_doc.outlet)
	blind_closing = bool(
		shift_doc.status == "Open"
		and not for_force_close
		and cint(outlet_info.get("enable_blind_closing"))
	)
	summary = build_shift_summary(shift_doc, metrics, cash_difference=cash_difference, outlet_info=outlet_info)
	summary["blind_closing"] = blind_closing
	summary["server_now"] = str(now_datetime())
	if blind_closing:
		summary["expected_cash"] = None
		summary["cash_difference"] = None
	return summary


def close_shift_session(
	outlet: str,
	shift_name: str,
	closing_cash: bool | float | int | str,
	closing_notes: str | None = None,
	*,
	draft_action: str | None = None,
	force: bool = False,
	access: dict | None = None,
) -> dict:
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	clean_shift = require_str(shift_name, "Shift")
	resolved_access = access or (
		require_capability(clean_outlet, "can_join_shift")
		if force
		else require_outlet_access(clean_outlet, min_role=ROLE_CASHIER)
	)

	actual_cash = parse_non_negative_cash(closing_cash, "Kas akhir")
	notes = require_str(closing_notes, "Catatan penutupan") if force else (optional_str(closing_notes, "Catatan penutupan") or "")
	clean_draft_action = optional_str(draft_action, "Tindakan draf") or ""
	if clean_draft_action and clean_draft_action not in VALID_DRAFT_ACTIONS:
		frappe.throw(
			_("Tindakan draf tidak valid. Pilih 'cancel_all' atau 'transfer_next_shift'."),
			frappe.ValidationError,
		)

	savepoint = "pos2_close_shift"
	frappe.db.savepoint(savepoint)
	try:
		shift_doc = lock_and_load_shift(clean_outlet, clean_shift)
		if not force:
			is_owner = shift_doc.cashier == frappe.session.user
			is_joined = _is_user_joined_to_shift(clean_outlet, frappe.session.user, shift_doc.name)
			if not is_owner and not (is_joined and has_capability(resolved_access, "can_join_shift")):
				frappe.throw(
					_("Anda hanya dapat menutup shift milik Anda sendiri atau shift yang sudah Anda gabungi."),
					frappe.PermissionError,
				)
			if not is_owner and not notes:
				notes = _("Ditutup oleh {0}").format(
					fetch_user_full_names([frappe.session.user]).get(frappe.session.user, frappe.session.user)
				)
		if shift_doc.status != "Open":
			frappe.throw(_("Shift sudah ditutup."), frappe.ValidationError)

		drafts_handled = _handle_pending_drafts_on_close(
			clean_outlet, shift_doc.name, clean_draft_action
		)
		metrics = compute_shift_metrics(shift_doc)
		cash_difference = money(_to_decimal(actual_cash) - _to_decimal(metrics["expected_cash"]))

		shift_doc.status = "Closed"
		shift_doc.closed_at = now_datetime()
		shift_doc.closed_by = frappe.session.user
		shift_doc.total_cash_expenses = metrics["total_cash_expenses"]
		shift_doc.expected_cash = metrics["expected_cash"]
		shift_doc.closing_cash = actual_cash
		shift_doc.cash_difference = cash_difference
		shift_doc.total_orders = metrics["total_orders"]
		shift_doc.total_gross_sales = metrics["total_gross_sales"]
		shift_doc.total_discounts = metrics["total_discounts"]
		shift_doc.total_voids = metrics["total_voids"]
		shift_doc.total_returns = metrics["total_returns"]
		shift_doc.total_net_sales = metrics["total_net_sales"]
		shift_doc.closing_notes = notes
		shift_doc.set("payments", [])
		for row in metrics["payments"]:
			shift_doc.append(
				"payments",
				{
					"payment_method": row["payment_method"],
					"payment_method_name": row["payment_method_name"],
					"payment_category": row["payment_category"],
					"order_count": row["order_count"],
					"total_amount": row["total_amount"],
				},
			)

		with pos2_api_context():
			shift_doc.save()
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	clear_joined_shifts_for_outlet(clean_outlet)
	result = build_shift_summary(shift_doc, metrics, cash_difference=cash_difference)
	result["blind_closing"] = False
	result["drafts_handled"] = drafts_handled
	result["server_now"] = str(now_datetime())
	return result


def record_shift_cash_expense(outlet: str, data: dict | str, access: dict) -> dict:
	"""Record an operational cash-drawer expense linked directly to the outlet's open shift."""
	clean_outlet = normalize_code(require_str(outlet, "Outlet"))
	payload = parse_dict_arg(data, "Data pengeluaran kas shift")
	shift_name = resolve_active_shift_for_checkout(
		clean_outlet, frappe.session.user, access, require_shift=True
	)
	category = require_str(payload.get("category"), "Kategori pengeluaran")
	description = require_str(payload.get("description"), "Deskripsi pengeluaran")
	amount = parse_float(payload.get("amount"), "Nominal pengeluaran")
	if amount <= 0:
		frappe.throw(_("Nominal pengeluaran harus lebih besar dari 0."), frappe.ValidationError)

	cat_row = frappe.db.get_value(
		"POS 2 Expense Category", category, ["name", "outlet", "category_name", "is_active"], as_dict=True
	)
	if not cat_row:
		frappe.throw(_("Kategori pengeluaran '{0}' tidak ditemukan.").format(category), frappe.DoesNotExistError)
	if cat_row.outlet != clean_outlet:
		frappe.throw(
			_("Kategori pengeluaran '{0}' bukan milik outlet {1}.").format(cat_row.name, clean_outlet),
			frappe.PermissionError,
		)
	if not cint(cat_row.is_active):
		frappe.throw(
			_("Kategori pengeluaran '{0}' sudah tidak aktif.").format(cat_row.name),
			frappe.ValidationError,
		)

	now_dt = now_datetime()
	exp_date = getdate(now_dt)
	expense_no = next_document_number("POS 2 Expense", "expense_no", clean_outlet, "EXP", exp_date)
	with pos2_api_context():
		doc = frappe.get_doc(
			{
				"doctype": "POS 2 Expense",
				"expense_no": expense_no,
				"outlet": clean_outlet,
				"shift": shift_name,
				"expense_date": exp_date,
				"category": cat_row.name,
				"description": description,
				"amount": money(_to_decimal(amount)),
				"payment_method_name": optional_str(payload.get("payment_method_name"), "Metode pembayaran") or "Tunai",
				"payment_category": "Tunai",
				"deduct_from_drawer": 1,
				"created_by": frappe.session.user,
			}
		)
		doc.insert(ignore_permissions=True)

	return {
		"name": doc.name,
		"expense_no": doc.expense_no,
		"outlet": doc.outlet,
		"shift": doc.shift,
		"expense_date": str(doc.expense_date),
		"category": doc.category,
		"category_name": cat_row.category_name or cat_row.name,
		"description": doc.description,
		"amount": money(_to_decimal(doc.amount)),
		"payment_method_name": doc.payment_method_name,
		"payment_category": doc.payment_category,
		"deduct_from_drawer": cint(doc.deduct_from_drawer),
		"created_by": doc.created_by,
	}


def fetch_shift_cash_expenses(outlet: str, shift_name: str) -> tuple[list[dict], Decimal]:
	rows = frappe.get_all(
		"POS 2 Expense",
		filters={
			"outlet": outlet,
			"shift": shift_name,
			"payment_category": "Tunai",
			"deduct_from_drawer": 1,
		},
		fields=["name", "expense_no", "expense_date", "category", "description", "amount", "created_by"],
		order_by="creation asc",
		limit=0,
	)
	if not rows:
		return [], _ZERO
	cat_ids = list(dict.fromkeys(r.category for r in rows if r.category))
	cat_map = {}
	if cat_ids:
		for c in frappe.get_all(
			"POS 2 Expense Category",
			filters={"outlet": outlet, "name": ["in", cat_ids]},
			fields=["name", "category_name"],
			limit=len(cat_ids),
		):
			cat_map[c.name] = c.category_name or c.name
	total = _ZERO
	items: list[dict] = []
	for row in rows:
		amt = _to_decimal(row.amount)
		total += amt
		items.append(
			{
				"name": row.name,
				"expense_no": row.expense_no or "",
				"expense_date": str(row.expense_date) if row.expense_date else None,
				"category": row.category,
				"category_name": cat_map.get(row.category, row.category),
				"description": row.description or "",
				"amount": money(amt),
				"created_by": row.created_by,
			}
		)
	return items, total


def fetch_shift_orders(outlet: str, shift_name: str) -> list[dict]:
	rows = frappe.get_all(
		"POS 2 Order",
		filters={"shift": shift_name, "outlet": outlet, "status": ["!=", "Draft"]},
		fields=list(SHIFT_ORDER_FIELDS),
		order_by="order_datetime asc, creation asc",
		limit=0,
	)
	for row in rows:
		row["grand_total"] = money(_to_decimal(row["grand_total"]))
		row["table_label"] = row.get("table_label") or ""
		row["buyer_name"] = row.get("buyer_name") or ""
	return rows


def lock_and_load_shift(outlet: str, shift_name: str):
	shift_outlet = frappe.db.get_value("POS 2 Shift", shift_name, "outlet")
	if not shift_outlet:
		frappe.throw(_("Shift '{0}' tidak ditemukan.").format(shift_name), frappe.DoesNotExistError)
	if shift_outlet != outlet:
		frappe.throw(
			_("Shift '{0}' bukan milik outlet {1}.").format(shift_name, outlet),
			frappe.PermissionError,
		)
	locked = frappe.db.sql(
		"SELECT name FROM `tabPOS 2 Shift` WHERE name = %s FOR UPDATE",
		(shift_name,),
	)
	if not locked:
		frappe.throw(_("Shift '{0}' tidak ditemukan.").format(shift_name), frappe.DoesNotExistError)
	shift_doc = frappe.get_doc("POS 2 Shift", shift_name)
	if shift_doc.outlet != outlet:
		frappe.throw(
			_("Shift '{0}' bukan milik outlet {1}.").format(shift_name, outlet),
			frappe.PermissionError,
		)
	return shift_doc


def get_scoped_shift(outlet: str, shift_name: str, access: dict):
	if not frappe.db.exists("POS 2 Shift", shift_name):
		frappe.throw(_("Shift '{0}' tidak ditemukan.").format(shift_name), frappe.DoesNotExistError)
	shift_doc = frappe.get_doc("POS 2 Shift", shift_name)
	if shift_doc.outlet != outlet:
		frappe.throw(
			_("Shift '{0}' bukan milik outlet {1}.").format(shift_name, outlet),
			frappe.PermissionError,
		)
	if not has_capability(access, "can_join_shift") and not has_capability(access, "can_view_reports") and shift_doc.cashier != frappe.session.user:
		frappe.throw(_("Anda tidak memiliki akses ke shift kasir lain."), frappe.PermissionError)
	return shift_doc


def build_shift_summary(
	shift_doc,
	metrics: dict,
	*,
	cash_difference: float,
	outlet_info: dict | None = None,
) -> dict:
	user_names = fetch_user_full_names([shift_doc.cashier, shift_doc.closed_by])
	data = serialize_shift_row(shift_doc, user_names)
	data.update(metrics)
	data["cash_difference"] = cash_difference
	data["outlet_info"] = outlet_info if outlet_info is not None else get_outlet_info(shift_doc.outlet)
	return data


def serialize_shift_row(row, user_names: dict[str, str]) -> dict:
	data = {field: row.get(field) for field in SHIFT_HEADER_FIELDS}
	for field in SHIFT_MONEY_FIELDS:
		data[field] = money(_to_decimal(data[field]))
	data["total_orders"] = cint(data["total_orders"])
	data["shift_label"] = data["shift_label"] or ""
	data["shift_slot"] = data["shift_slot"] or ""
	data["closing_notes"] = data["closing_notes"] or ""
	data["cashier_name"] = user_names.get(data["cashier"], data["cashier"])
	data["closed_by_name"] = (
		user_names.get(data["closed_by"], data["closed_by"]) if data["closed_by"] else None
	)
	return data


def get_outlet_info(outlet: str) -> dict:
	row = frappe.db.get_value("POS 2 Outlet", outlet, list(OUTLET_INFO_FIELDS), as_dict=True)
	return dict(row) if row else {}


def parse_non_negative_cash(value: bool | float | int | str, field_label: str) -> float:
	amount = parse_float(value, field_label)
	if amount < 0:
		frappe.throw(_("{0} tidak boleh bernilai negatif.").format(field_label), frappe.ValidationError)
	return money(_to_decimal(amount))


def clear_joined_shifts_for_outlet(outlet: str) -> None:
	clean_outlet = normalize_code(outlet)
	registry_key = f"{_JOIN_CACHE_PREFIX}:users:{clean_outlet}"
	users = frappe.cache.get_value(registry_key) or []
	for user in users:
		frappe.cache.delete_value(f"{_JOIN_CACHE_PREFIX}:{clean_outlet}:{user}")
	frappe.cache.delete_value(registry_key)


def _mark_user_joined_shift(outlet: str, user: str, shift_name: str) -> None:
	clean_outlet = normalize_code(outlet)
	frappe.cache.set_value(f"{_JOIN_CACHE_PREFIX}:{clean_outlet}:{user}", shift_name, expires_in_sec=86400)
	registry_key = f"{_JOIN_CACHE_PREFIX}:users:{clean_outlet}"
	users = set(frappe.cache.get_value(registry_key) or [])
	users.add(user)
	frappe.cache.set_value(registry_key, sorted(users), expires_in_sec=86400)


def _is_user_joined_to_shift(outlet: str, user: str, shift_name: str) -> bool:
	clean_outlet = normalize_code(outlet)
	return frappe.cache.get_value(f"{_JOIN_CACHE_PREFIX}:{clean_outlet}:{user}") == shift_name


def _find_today_handover(outlet: str, now_dt) -> dict | None:
	today_start = f"{getdate(now_dt).isoformat()} 00:00:00"
	rows = frappe.get_all(
		"POS 2 Shift",
		filters={
			"outlet": outlet,
			"status": "Closed",
			"closed_at": [">=", today_start],
		},
		fields=["name", "shift_label", "shift_slot", "cashier", "closed_at", "closing_cash"],
		order_by="closed_at desc, modified desc",
		limit=1,
	)
	if not rows:
		return None
	prev = rows[0]
	cashier_name = fetch_user_full_names([prev.cashier]).get(prev.cashier, prev.cashier)
	return {
		"shift": prev.name,
		"shift_label": prev.shift_label or prev.shift_slot or "",
		"cashier": prev.cashier,
		"cashier_name": cashier_name,
		"closed_at": str(prev.closed_at) if prev.closed_at else None,
		"closing_cash": money(_to_decimal(prev.closing_cash)),
	}


def _load_outlet_shift_slots(outlet: str, now_dt) -> list[dict]:
	rows = frappe.get_all(
		"POS 2 Shift Slot",
		filters={"parent": outlet, "parenttype": "POS 2 Outlet", "parentfield": "shift_slots"},
		fields=["slot_name", "start_time", "end_time", "require_opening_cash", "sort_order", "idx"],
		order_by="sort_order asc, idx asc",
		limit=0,
	)
	current_t = get_datetime(now_dt).time()
	slots: list[dict] = []
	for row in rows:
		start_t = _coerce_time(row.start_time)
		end_t = _coerce_time(row.end_time)
		suggested = _is_time_in_slot(current_t, start_t, end_t) if (start_t and end_t) else False
		slots.append(
			{
				"slot_name": (row.slot_name or "").strip(),
				"start_time": _format_time_hm(start_t),
				"end_time": _format_time_hm(end_t),
				"require_opening_cash": cint(row.require_opening_cash),
				"is_suggested": suggested,
			}
		)
	return slots


def _resolve_shift_slot(outlet: str, slot_name: str, now_dt) -> dict | None:
	slots = frappe.get_all(
		"POS 2 Shift Slot",
		filters={"parent": outlet, "parenttype": "POS 2 Outlet", "parentfield": "shift_slots"},
		fields=["slot_name", "start_time", "end_time", "require_opening_cash", "sort_order", "idx"],
		order_by="sort_order asc, idx asc",
		limit=0,
	)
	if not slots:
		return None
	chosen = None
	if slot_name:
		needle = slot_name.strip().lower()
		for row in slots:
			if (row.slot_name or "").strip().lower() == needle:
				chosen = row
				break
		if not chosen:
			frappe.throw(
				_("Slot shift '{0}' tidak terdaftar pada outlet {1}.").format(slot_name, outlet),
				frappe.ValidationError,
			)
	else:
		current_t = get_datetime(now_dt).time()
		for row in slots:
			if _is_time_in_slot(current_t, _coerce_time(row.start_time), _coerce_time(row.end_time)):
				chosen = row
				break
		chosen = chosen or slots[0]

	base_date = getdate(now_dt)
	start_t = _coerce_time(chosen.start_time)
	end_t = _coerce_time(chosen.end_time)
	sched_start = datetime.combine(base_date, start_t) if start_t else None
	sched_end = datetime.combine(base_date, end_t) if end_t else None
	if sched_start and sched_end and sched_end <= sched_start:
		sched_end += timedelta(days=1)
	sched_deadline = (sched_end + timedelta(minutes=30)) if sched_end else None
	return {
		"slot_name": (chosen.slot_name or "").strip(),
		"schedule_start": sched_start,
		"schedule_end": sched_end,
		"schedule_deadline": sched_deadline,
	}


def _adopt_transferred_drafts(outlet: str, new_shift_name: str) -> int:
	orphan_drafts = frappe.get_all(
		"POS 2 Order",
		filters={"outlet": outlet, "status": "Draft", "shift": ["in", ["", None]]},
		pluck="name",
		limit=0,
	)
	for order_name in orphan_drafts:
		frappe.db.set_value("POS 2 Order", order_name, "shift", new_shift_name, update_modified=False)
	return len(orphan_drafts)


def _handle_pending_drafts_on_close(outlet: str, shift_name: str, draft_action: str) -> dict:
	draft_rows = frappe.db.sql(
		"SELECT name FROM `tabPOS 2 Order` "
		"WHERE outlet = %s AND shift = %s AND status = 'Draft' FOR UPDATE",
		(outlet, shift_name),
		as_dict=True,
	)
	if not draft_rows:
		return {"action": "none", "count": 0}
	if not draft_action:
		frappe.throw(
			_(
				"Masih ada {0} draf/open bill tertunda pada shift ini. "
				"Selesaikan pembayaran, batalkan semua, atau pindahkan ke shift berikutnya."
			).format(len(draft_rows)),
			frappe.ValidationError,
		)
	if draft_action == "cancel_all":
		for row in draft_rows:
			frappe.delete_doc("POS 2 Order", row.name, ignore_permissions=True, force=True)
		return {"action": "cancel_all", "count": len(draft_rows)}
	if draft_action == "transfer_next_shift":
		for row in draft_rows:
			frappe.db.set_value(
				"POS 2 Order",
				row.name,
				{"shift": None, "transferred_from_shift": shift_name},
				update_modified=False,
			)
		return {"action": "transfer_next_shift", "count": len(draft_rows)}
	return {"action": "none", "count": 0}


def _coerce_time(raw) -> time | None:
	if raw is None or raw == "":
		return None
	if isinstance(raw, time):
		return raw
	if isinstance(raw, timedelta):
		total_sec = int(raw.total_seconds()) % 86400
		return time(total_sec // 3600, (total_sec % 3600) // 60, total_sec % 60)
	text = str(raw).strip()
	parts = text.split(":")
	if len(parts) >= 2:
		try:
			return time(int(parts[0]), int(parts[1]), int(parts[2]) if len(parts) > 2 else 0)
		except ValueError:
			return None
	return None


def _format_time_hm(value: time | None) -> str:
	if not value:
		return ""
	return f"{value.hour:02d}:{value.minute:02d}"


def _is_time_in_slot(current_t: time, start_t: time | None, end_t: time | None) -> bool:
	if not start_t or not end_t:
		return False
	if start_t <= end_t:
		return start_t <= current_t <= end_t
	return current_t >= start_t or current_t <= end_t
