import inspect
import io
import json
from pathlib import Path

import frappe
import openpyxl
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from ropi_pos_2.api import finance
from ropi_pos_2.api.common import save_private_outlet_file
from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_master_helpers import PDF_BYTES, PNG_BYTES, make_product
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


def _disk_path(file_url: str) -> Path:
	if file_url.startswith("/private/files/"):
		return Path(frappe.get_site_path("private", "files", file_url.removeprefix("/private/files/")))
	return Path(frappe.get_site_path("public", "files", file_url.removeprefix("/files/")))


def _has_queued_file_delete(file_name: str) -> bool:
	# Frappe v16 schedules File._delete_file_on_disk via after_commit instead of unlinking pre-commit.
	return any(
		getattr(fn, "__name__", None) == "_delete_file_on_disk"
		and getattr(getattr(fn, "__self__", None), "name", None) == file_name
		for fn in frappe.db.after_commit._functions
	)


class TestFinanceApi(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")
		self._created_file_paths: list[Path] = []

		self.outlet_a = make_outlet("FIN-A", "Finance Outlet A")
		self.outlet_b = make_outlet("FIN-B", "Finance Outlet B")

		self.cashier_a = make_user("pos2-fin-cashier-a@example.com")
		self.manager_a = make_user("pos2-fin-manager-a@example.com")
		self.manager_b = make_user("pos2-fin-manager-b@example.com")
		self.global_admin = make_user("pos2-fin-gadmin@example.com")

		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(self.manager_b.name, ROLE_MANAGER, [self.outlet_b.name])
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)

		for user_doc, display_name in (
			(self.cashier_a, "Kasir Keuangan A"),
			(self.manager_a, "Manajer Keuangan A"),
			(self.manager_b, "Manajer Keuangan B"),
		):
			frappe.db.set_value(
				"User",
				user_doc.name,
				{"first_name": display_name, "full_name": display_name},
			)

		self.cat_util_a = frappe.get_doc(
			{
				"doctype": "POS 2 Expense Category",
				"outlet": self.outlet_a.name,
				"category_name": "Listrik & Air",
				"sort_order": 1,
			}
		).insert(ignore_permissions=True)
		self.cat_ops_a = frappe.get_doc(
			{
				"doctype": "POS 2 Expense Category",
				"outlet": self.outlet_a.name,
				"category_name": "Operasional",
				"sort_order": 2,
			}
		).insert(ignore_permissions=True)
		self.cat_b = frappe.get_doc(
			{
				"doctype": "POS 2 Expense Category",
				"outlet": self.outlet_b.name,
				"category_name": "Kategori B",
				"sort_order": 1,
			}
		).insert(ignore_permissions=True)

		self.prod_a1 = make_product(
			self.outlet_a.name,
			"Roti Coklat",
			sku="RC-01",
			price=10000,
			hpp=4000,
			track_stock=1,
			current_stock=50,
		)
		self.prod_a2 = make_product(
			self.outlet_a.name,
			"Kopi Susu",
			sku="KS-02",
			price=15000,
			hpp=6000,
			track_stock=1,
			current_stock=20,
		)
		self.sup_a = frappe.get_doc(
			{
				"doctype": "POS 2 Supplier",
				"outlet": self.outlet_a.name,
				"supplier_name": "Supplier Tepung",
			}
		).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()
		for path in self._created_file_paths:
			if path.exists() or path.is_symlink():
				path.unlink()
		super().tearDown()

	def _track(self, file_url: str | None) -> None:
		if file_url:
			self._created_file_paths.append(_disk_path(file_url))

	def _upload_proof(self, outlet: str, category_name: str, filename: str, content: bytes) -> dict:
		saved = save_private_outlet_file(
			outlet,
			filename,
			content,
			purpose="proof",
			attached_to_doctype="POS 2 Expense Category",
			attached_to_name=category_name,
		)
		self._track(saved["file_url"])
		return saved

	def _make_order(
		self,
		*,
		order_no: str,
		order_datetime: str,
		status: str = "Paid",
		is_return: int = 0,
		return_against: str | None = None,
		subtotal: float = 0,
		discount_amount: float = 0,
		service_charge_amount: float = 0,
		tax_amount: float = 0,
		rounding_adjustment: float = 0,
		grand_total: float = 0,
		total_hpp: float = 0,
		gross_profit: float | None = None,
		payment_method_name: str = "Tunai",
		payment_category: str = "Tunai",
		buyer_name: str = "",
		order_note: str = "",
		items: list[dict] | None = None,
		outlet: str | None = None,
	):
		computed_gp = (subtotal - discount_amount - total_hpp) if gross_profit is None else gross_profit
		doc = frappe.get_doc(
			{
				"doctype": "POS 2 Order",
				"order_no": order_no,
				"outlet": outlet or self.outlet_a.name,
				"cashier": self.cashier_a.name,
				"order_datetime": order_datetime,
				"status": status,
				"is_return": is_return,
				"return_against": return_against,
				"subtotal": subtotal,
				"discount_amount": discount_amount,
				"service_charge_amount": service_charge_amount,
				"tax_amount": tax_amount,
				"rounding_adjustment": rounding_adjustment,
				"grand_total": grand_total,
				"total_hpp": total_hpp,
				"gross_profit": computed_gp,
				"payment_method_name": payment_method_name,
				"payment_category": payment_category,
				"buyer_name": buyer_name,
				"order_note": order_note,
				"void_reason": "Alasan void test" if status == "Voided" else "",
				"return_reason": "Alasan retur test" if (is_return or status == "Returned") else "",
				"items": items or [],
			}
		).insert(ignore_permissions=True)
		return doc

	def test_whitelist_hardening_all_endpoints(self):
		expected = {
			finance.list_expense_categories: ({"GET", "POST", "QUERY"}, list),
			finance.save_expense_category: ({"POST"}, dict),
			finance.delete_expense_category: ({"POST"}, dict),
			finance.list_expenses: ({"GET", "POST", "QUERY"}, dict),
			finance.save_expense: ({"POST"}, dict),
			finance.delete_expense: ({"POST"}, dict),
			finance.get_pnl_report: ({"GET", "POST", "QUERY"}, dict),
			finance.get_cashflow_summary: ({"GET", "POST", "QUERY"}, dict),
			finance.export_report_xlsx: ({"GET", "POST", "QUERY"}, None),
		}
		self.assertEqual(len(expected), 9)
		for fn, (methods, return_type) in expected.items():
			self.assertIn(fn, frappe.whitelisted)
			self.assertNotIn(fn, frappe.guest_methods)
			self.assertEqual(set(frappe.allowed_http_methods_for_whitelisted_func[fn]), methods)
			sig = inspect.signature(fn)
			self.assertIs(sig.return_annotation, return_type)
			for param in sig.parameters.values():
				self.assertIsNot(param.annotation, inspect.Parameter.empty)

	def test_permissions_and_idor_all_endpoints(self):
		frappe.set_user(self.manager_a.name)
		exp_a = finance.save_expense(
			self.outlet_a.name,
			{
				"category": self.cat_util_a.name,
				"expense_date": today(),
				"description": "Token listrik A",
				"amount": 100000,
				"payment_method_name": "Tunai",
			},
		)

		frappe.set_user(self.cashier_a.name)
		for call in (
			lambda: finance.list_expenses(self.outlet_a.name),
			lambda: finance.save_expense(
				self.outlet_a.name,
				{
					"category": self.cat_util_a.name,
					"expense_date": today(),
					"description": "Ilegal",
					"amount": 1000,
					"payment_method_name": "Tunai",
				},
			),
			lambda: finance.delete_expense(self.outlet_a.name, exp_a["name"]),
			lambda: finance.get_pnl_report(self.outlet_a.name, today(), today()),
			lambda: finance.get_cashflow_summary(self.outlet_a.name, today(), today()),
			lambda: finance.export_report_xlsx(self.outlet_a.name, today(), today()),
		):
			with self.assertRaises(frappe.PermissionError):
				call()

		frappe.set_user(self.manager_b.name)
		for call in (
			lambda: finance.list_expenses(self.outlet_a.name),
			lambda: finance.list_expenses(self.outlet_b.name, category=self.cat_util_a.name),
			lambda: finance.save_expense(
				self.outlet_a.name,
				{
					"category": self.cat_util_a.name,
					"expense_date": today(),
					"description": "Cross outlet",
					"amount": 5000,
					"payment_method_name": "Tunai",
				},
			),
			lambda: finance.save_expense(
				self.outlet_b.name,
				{
					"category": self.cat_util_a.name,
					"expense_date": today(),
					"description": "Cross cat",
					"amount": 5000,
					"payment_method_name": "Tunai",
				},
			),
			lambda: finance.save_expense(
				self.outlet_b.name,
				{
					"name": exp_a["name"],
					"category": self.cat_b.name,
					"expense_date": today(),
					"description": "Hijack",
					"amount": 5000,
					"payment_method_name": "Tunai",
				},
			),
			lambda: finance.delete_expense(self.outlet_b.name, exp_a["name"]),
			lambda: finance.get_pnl_report(self.outlet_a.name, today(), today()),
			lambda: finance.get_cashflow_summary(self.outlet_a.name, today(), today()),
			lambda: finance.export_report_xlsx(self.outlet_a.name, today(), today()),
		):
			with self.assertRaises(frappe.PermissionError):
				call()

	def test_expense_crud_validation_search_and_summary(self):
		frappe.set_user(self.manager_a.name)
		d1 = "2026-12-01"
		d2 = "2026-12-05"

		exp1 = finance.save_expense(
			self.outlet_a.name.lower(),
			json.dumps(
				{
					"category": self.cat_util_a.name,
					"expense_date": d1,
					"description": "Diskon 100%_token",
					"amount": 120000,
					"payment_method_name": "Transfer BCA",
				}
			),
		)
		self.assertEqual(exp1["outlet"], self.outlet_a.name)
		self.assertTrue(exp1["expense_no"].startswith(f"{self.outlet_a.name}-EXP-20261201-"))
		self.assertEqual(exp1["category_name"], "Listrik & Air")
		self.assertEqual(exp1["created_by_name"], "Manajer Keuangan A")
		self.assertEqual(exp1["amount"], 120000.0)

		exp2 = finance.save_expense(
			self.outlet_a.name,
			{
				"category": self.cat_ops_a.name,
				"expense_date": d2,
				"description": "Beli sabun lantai",
				"amount": 30000.5,
				"payment_method_name": "Tunai",
			},
		)
		self.assertEqual(exp2["amount"], 30000.5)

		# Summary spans all matching rows even when limit=1.
		capped = finance.list_expenses(self.outlet_a.name, limit=1)
		self.assertEqual(len(capped["items"]), 1)
		self.assertEqual(capped["items"][0]["name"], exp2["name"])
		self.assertEqual(capped["summary"], {"count": 2, "total_amount": 150000.5})

		# Search escapes LIKE wildcards '%' and '_'.
		wild = finance.list_expenses(self.outlet_a.name, search="%_token")
		self.assertEqual([r["name"] for r in wild["items"]], [exp1["name"]])
		self.assertEqual(wild["summary"], {"count": 1, "total_amount": 120000.0})

		no_match = finance.list_expenses(self.outlet_a.name, search="100Xtoken")
		self.assertEqual(no_match["items"], [])
		self.assertEqual(no_match["summary"], {"count": 0, "total_amount": 0.0})

		# Edit preserves expense_no and updates values.
		updated = finance.save_expense(
			self.outlet_a.name,
			{
				"name": exp1["name"],
				"category": self.cat_ops_a.name,
				"expense_date": d1,
				"description": "Listrik bulan Des",
				"amount": 150000,
				"payment_method_name": "QRIS",
			},
		)
		self.assertEqual(updated["expense_no"], exp1["expense_no"])
		self.assertEqual(updated["category_name"], "Operasional")
		self.assertEqual(updated["amount"], 150000.0)

		# Invalid inputs rejected.
		for bad_payload in (
			{"category": self.cat_util_a.name, "expense_date": "0001-01-01", "description": "x", "amount": 1000, "payment_method_name": "Tunai"},
			{"category": self.cat_util_a.name, "expense_date": "2026-13-01", "description": "x", "amount": 1000, "payment_method_name": "Tunai"},
			{"category": self.cat_util_a.name, "expense_date": "", "description": "x", "amount": 1000, "payment_method_name": "Tunai"},
			{"category": self.cat_util_a.name, "expense_date": d1, "description": "   ", "amount": 1000, "payment_method_name": "Tunai"},
			{"category": self.cat_util_a.name, "expense_date": d1, "description": "x", "amount": 0, "payment_method_name": "Tunai"},
			{"category": self.cat_util_a.name, "expense_date": d1, "description": "x", "amount": -500, "payment_method_name": "Tunai"},
			{"category": self.cat_util_a.name, "expense_date": d1, "description": "x", "amount": 1000000000000, "payment_method_name": "Tunai"},
			{"category": self.cat_util_a.name, "expense_date": d1, "description": "x", "amount": 0.001, "payment_method_name": "Tunai"},
			{"category": self.cat_util_a.name, "expense_date": d1, "description": "x", "amount": True, "payment_method_name": "Tunai"},
			{"category": self.cat_util_a.name, "expense_date": d1, "description": "x", "amount": False, "payment_method_name": "Tunai"},
			{"category": self.cat_util_a.name, "expense_date": d1, "description": "x", "amount": "NaN", "payment_method_name": "Tunai"},
			{"category": self.cat_util_a.name, "expense_date": d1, "description": "x", "amount": "Inf", "payment_method_name": "Tunai"},
			{"category": self.cat_util_a.name, "expense_date": d1, "description": "x", "amount": 1000, "payment_method_name": "  "},
		):
			with self.assertRaises(frappe.ValidationError):
				finance.save_expense(self.outlet_a.name, bad_payload)

		# Archived category rejected on create and when switching category, allowed if retained on edit.
		archived_cat = frappe.get_doc(
			{
				"doctype": "POS 2 Expense Category",
				"outlet": self.outlet_a.name,
				"category_name": "Arsip",
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		exp_archived = finance.save_expense(
			self.outlet_a.name,
			{
				"category": archived_cat.name,
				"expense_date": d1,
				"description": "Sebelum arsip",
				"amount": 10000,
				"payment_method_name": "Tunai",
			},
		)
		frappe.db.set_value("POS 2 Expense Category", archived_cat.name, "is_active", 0)
		with self.assertRaises(frappe.ValidationError):
			finance.save_expense(
				self.outlet_a.name,
				{
					"category": archived_cat.name,
					"expense_date": d1,
					"description": "Baru di arsip",
					"amount": 10000,
					"payment_method_name": "Tunai",
				},
			)
		with self.assertRaises(frappe.ValidationError):
			finance.save_expense(
				self.outlet_a.name,
				{
					"name": exp1["name"],
					"category": archived_cat.name,
					"expense_date": d1,
					"description": "Pindah ke arsip",
					"amount": 150000,
					"payment_method_name": "QRIS",
				},
			)
		kept_archived = finance.save_expense(
			self.outlet_a.name,
			{
				"name": exp_archived["name"],
				"category": archived_cat.name,
				"expense_date": d1,
				"description": "Edit tetap arsip",
				"amount": 12000,
				"payment_method_name": "Tunai",
			},
		)
		self.assertEqual(kept_archived["category"], archived_cat.name)
		self.assertEqual(kept_archived["amount"], 12000.0)

		with self.assertRaises(frappe.ValidationError):
			finance.list_expenses(self.outlet_a.name, date_from="0001-01-01")
		with self.assertRaises(frappe.ValidationError):
			finance.list_expenses(self.outlet_a.name, date_from=d2, date_to=d1)
		with self.assertRaises(frappe.ValidationError):
			finance.list_expenses(self.outlet_a.name, limit=True)

	def test_expense_crud_proof_reattach_reuse_block_and_delete_cleanup(self):
		frappe.set_user(self.manager_a.name)
		proof1 = self._upload_proof(self.outlet_a.name, self.cat_util_a.name, "nota1.pdf", PDF_BYTES + b"1")
		proof2 = self._upload_proof(self.outlet_a.name, self.cat_util_a.name, "nota2.png", PNG_BYTES + b"2")
		proof_b = self._upload_proof(self.outlet_b.name, self.cat_b.name, "notab.pdf", PDF_BYTES + b"B")

		# Foreign outlet proof rejected.
		with self.assertRaises(frappe.PermissionError):
			finance.save_expense(
				self.outlet_a.name,
				{
					"category": self.cat_util_a.name,
					"expense_date": "2026-12-01",
					"description": "Proof B",
					"amount": 50000,
					"payment_method_name": "Tunai",
					"proof_file": proof_b["file_url"],
				},
			)

		# Create with proof1 reattaches File to the created expense.
		exp1 = finance.save_expense(
			self.outlet_a.name,
			{
				"category": self.cat_util_a.name,
				"expense_date": "2026-12-01",
				"description": "Nota 1",
				"amount": 50000,
				"payment_method_name": "Tunai",
				"proof_file": proof1["file_url"],
			},
		)
		self.assertEqual(exp1["proof_file"], proof1["file_url"])
		f1_row = frappe.db.get_value(
			"File",
			proof1["name"],
			["attached_to_doctype", "attached_to_name"],
			as_dict=True,
		)
		self.assertEqual(f1_row.attached_to_doctype, "POS 2 Expense")
		self.assertEqual(f1_row.attached_to_name, exp1["name"])

		# Reusing proof1 on a second expense is rejected.
		with self.assertRaises(frappe.PermissionError):
			finance.save_expense(
				self.outlet_a.name,
				{
					"category": self.cat_util_a.name,
					"expense_date": "2026-12-02",
					"description": "Reuse proof1",
					"amount": 25000,
					"payment_method_name": "Tunai",
					"proof_file": proof1["file_url"],
				},
			)

		# Editing exp1 without proof_file keeps proof1 intact.
		kept = finance.save_expense(
			self.outlet_a.name,
			{
				"name": exp1["name"],
				"category": self.cat_util_a.name,
				"expense_date": "2026-12-01",
				"description": "Nota 1 edited",
				"amount": 55000,
				"payment_method_name": "Tunai",
			},
		)
		self.assertEqual(kept["proof_file"], proof1["file_url"])
		self.assertTrue(frappe.db.exists("File", proof1["name"]))

		# Editing exp1 with same proof1 is a safe no-op.
		same_proof = finance.save_expense(
			self.outlet_a.name,
			{
				"name": exp1["name"],
				"category": self.cat_util_a.name,
				"expense_date": "2026-12-01",
				"description": "Nota 1 same proof",
				"amount": 55000,
				"payment_method_name": "Tunai",
				"proof_file": proof1["file_url"],
			},
		)
		self.assertEqual(same_proof["proof_file"], proof1["file_url"])
		self.assertTrue(frappe.db.exists("File", proof1["name"]))

		# Replacing proof1 with proof2 deletes old orphan File record and disk file.
		replaced = finance.save_expense(
			self.outlet_a.name,
			{
				"name": exp1["name"],
				"category": self.cat_util_a.name,
				"expense_date": "2026-12-01",
				"description": "Nota 2",
				"amount": 55000,
				"payment_method_name": "Tunai",
				"proof_file": proof2["file_url"],
			},
		)
		self.assertEqual(replaced["proof_file"], proof2["file_url"])
		self.assertFalse(frappe.db.exists("File", proof1["name"]))
		self.assertTrue(_has_queued_file_delete(proof1["name"]))
		f2_row = frappe.db.get_value(
			"File",
			proof2["name"],
			["attached_to_doctype", "attached_to_name"],
			as_dict=True,
		)
		self.assertEqual(f2_row.attached_to_doctype, "POS 2 Expense")
		self.assertEqual(f2_row.attached_to_name, exp1["name"])

		# Failed replacement attempt (using proof_b) leaves proof2 intact.
		with self.assertRaises(frappe.PermissionError):
			finance.save_expense(
				self.outlet_a.name,
				{
					"name": exp1["name"],
					"category": self.cat_util_a.name,
					"expense_date": "2026-12-01",
					"description": "Bad replace",
					"amount": 55000,
					"payment_method_name": "Tunai",
					"proof_file": proof_b["file_url"],
				},
			)
		self.assertTrue(frappe.db.exists("File", proof2["name"]))
		self.assertTrue(_disk_path(proof2["file_url"]).exists())

		# delete_expense removes attached File record and disk file.
		del_res = finance.delete_expense(self.outlet_a.name, exp1["name"])
		self.assertEqual(del_res, {"deleted": True, "name": exp1["name"]})
		self.assertFalse(frappe.db.exists("POS 2 Expense", exp1["name"]))
		self.assertFalse(frappe.db.exists("File", proof2["name"]))
		self.assertTrue(_has_queued_file_delete(proof2["name"]))

		# Clearing proof on edit also deletes orphan File.
		proof3 = self._upload_proof(self.outlet_a.name, self.cat_util_a.name, "nota3.pdf", PDF_BYTES + b"3")
		exp2 = finance.save_expense(
			self.outlet_a.name,
			{
				"category": self.cat_util_a.name,
				"expense_date": "2026-12-03",
				"description": "Nota 3",
				"amount": 40000,
				"payment_method_name": "Tunai",
				"proof_file": proof3["file_url"],
			},
		)
		cleared = finance.save_expense(
			self.outlet_a.name,
			{
				"name": exp2["name"],
				"category": self.cat_util_a.name,
				"expense_date": "2026-12-03",
				"description": "Nota 3 cleared",
				"amount": 40000,
				"payment_method_name": "Tunai",
				"proof_file": "",
			},
		)
		self.assertIsNone(cleared["proof_file"])
		self.assertFalse(frappe.db.exists("File", proof3["name"]))
		self.assertTrue(_has_queued_file_delete(proof3["name"]))

		# Shared proof on delete_expense (another Expense) reattaches File instead of deleting.
		shared_exp_proof = self._upload_proof(
			self.outlet_a.name, self.cat_util_a.name, "shared-exp.pdf", PDF_BYTES + b"SE"
		)
		exp_owner = finance.save_expense(
			self.outlet_a.name,
			{
				"category": self.cat_util_a.name,
				"expense_date": "2026-12-04",
				"description": "Owner shared",
				"amount": 20000,
				"payment_method_name": "Tunai",
				"proof_file": shared_exp_proof["file_url"],
			},
		)
		exp_sibling = frappe.get_doc(
			{
				"doctype": "POS 2 Expense",
				"expense_no": "FIN-A-EXP-SHARED-1",
				"outlet": self.outlet_a.name,
				"expense_date": "2026-12-04",
				"category": self.cat_util_a.name,
				"description": "Legacy shared ref",
				"amount": 21000,
				"payment_method_name": "Tunai",
				"proof_file": shared_exp_proof["file_url"],
			}
		).insert(ignore_permissions=True)
		finance.delete_expense(self.outlet_a.name, exp_owner["name"])
		self.assertFalse(frappe.db.exists("POS 2 Expense", exp_owner["name"]))
		self.assertTrue(frappe.db.exists("File", shared_exp_proof["name"]))
		reattached_exp = frappe.db.get_value(
			"File",
			shared_exp_proof["name"],
			["attached_to_doctype", "attached_to_name"],
			as_dict=True,
		)
		self.assertEqual(reattached_exp.attached_to_doctype, "POS 2 Expense")
		self.assertEqual(reattached_exp.attached_to_name, exp_sibling.name)

		# Shared proof on proof replacement reattaches old File to sibling Expense.
		replacement_proof = self._upload_proof(
			self.outlet_a.name, self.cat_util_a.name, "replace-new.pdf", PDF_BYTES + b"RN"
		)
		exp_rep_owner = finance.save_expense(
			self.outlet_a.name,
			{
				"category": self.cat_util_a.name,
				"expense_date": "2026-12-04",
				"description": "Replace shared owner",
				"amount": 22000,
				"payment_method_name": "Tunai",
				"proof_file": self._upload_proof(
					self.outlet_a.name, self.cat_util_a.name, "replace-old.pdf", PDF_BYTES + b"RO"
				)["file_url"],
			},
		)
		old_shared_url = exp_rep_owner["proof_file"]
		old_shared_file = frappe.db.get_value("File", {"file_url": old_shared_url}, "name")
		exp_rep_sibling = frappe.get_doc(
			{
				"doctype": "POS 2 Expense",
				"expense_no": "FIN-A-EXP-SHARED-2",
				"outlet": self.outlet_a.name,
				"expense_date": "2026-12-04",
				"category": self.cat_util_a.name,
				"description": "Replace shared sibling",
				"amount": 23000,
				"payment_method_name": "Tunai",
				"proof_file": old_shared_url,
			}
		).insert(ignore_permissions=True)
		finance.save_expense(
			self.outlet_a.name,
			{
				"name": exp_rep_owner["name"],
				"category": self.cat_util_a.name,
				"expense_date": "2026-12-04",
				"description": "Replaced away from shared",
				"amount": 22000,
				"payment_method_name": "Tunai",
				"proof_file": replacement_proof["file_url"],
			},
		)
		self.assertTrue(frappe.db.exists("File", old_shared_file))
		reattached_rep = frappe.db.get_value(
			"File",
			old_shared_file,
			["attached_to_doctype", "attached_to_name"],
			as_dict=True,
		)
		self.assertEqual(reattached_rep.attached_to_doctype, "POS 2 Expense")
		self.assertEqual(reattached_rep.attached_to_name, exp_rep_sibling.name)

		# Shared proof on delete_expense (Purchase Payment) reattaches File instead of deleting.
		shared_pay_proof = self._upload_proof(
			self.outlet_a.name, self.cat_util_a.name, "shared-pay.pdf", PDF_BYTES + b"SP"
		)
		exp_pay_owner = finance.save_expense(
			self.outlet_a.name,
			{
				"category": self.cat_util_a.name,
				"expense_date": "2026-12-04",
				"description": "Shared with payment",
				"amount": 24000,
				"payment_method_name": "Tunai",
				"proof_file": shared_pay_proof["file_url"],
			},
		)
		po_shared = frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Order",
				"po_no": "FIN-PO-SHARED-PAY",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"order_date": "2026-12-04",
				"status": "Ordered",
				"grand_total": 10000,
				"outstanding_amount": 10000,
			}
		).insert(ignore_permissions=True)
		pay_shared = frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Payment",
				"payment_no": "FIN-PAY-SHARED",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"purchase_order": po_shared.name,
				"payment_date": "2026-12-04",
				"amount": 10000,
				"payment_method_name": "Transfer",
				"proof_file": shared_pay_proof["file_url"],
			}
		).insert(ignore_permissions=True)
		finance.delete_expense(self.outlet_a.name, exp_pay_owner["name"])
		self.assertTrue(frappe.db.exists("File", shared_pay_proof["name"]))
		reattached_pay = frappe.db.get_value(
			"File",
			shared_pay_proof["name"],
			["attached_to_doctype", "attached_to_name"],
			as_dict=True,
		)
		self.assertEqual(reattached_pay.attached_to_doctype, "POS 2 Purchase Payment")
		self.assertEqual(reattached_pay.attached_to_name, pay_shared.name)

	def test_get_pnl_report_spec_6_9_and_include_expenses_toggle(self):
		# Paid order: subtotal 100k, discount 10k (after=90k), service 4.5k, tax 9.45k, rounding 50, grand 104k, HPP 40k.
		paid = self._make_order(
			order_no="FIN-ORD-1",
			order_datetime="2026-12-01 10:00:00",
			status="Paid",
			subtotal=100000,
			discount_amount=10000,
			service_charge_amount=4500,
			tax_amount=9450,
			rounding_adjustment=50,
			grand_total=104000,
			total_hpp=40000,
			payment_method_name="Tunai",
			payment_category="Tunai",
		)
		# Voided order: ignored from net sales/HPP, counted in total_voids & void_count.
		self._make_order(
			order_no="FIN-ORD-VOID",
			order_datetime="2026-12-02 11:00:00",
			status="Voided",
			subtotal=20000,
			grand_total=20000,
			total_hpp=8000,
		)
		# Partial return (half of paid): negative amounts per orders.py convention.
		self._make_order(
			order_no="FIN-RET-1",
			order_datetime="2026-12-02 15:00:00",
			status="Returned",
			is_return=1,
			return_against=paid.name,
			subtotal=-50000,
			discount_amount=-5000,
			service_charge_amount=-2250,
			tax_amount=-4725,
			rounding_adjustment=-25,
			grand_total=-52000,
			total_hpp=-20000,
		)
		# Out-of-range order excluded.
		self._make_order(
			order_no="FIN-ORD-OUT",
			order_datetime="2026-12-10 09:00:00",
			status="Paid",
			subtotal=500000,
			grand_total=500000,
			total_hpp=100000,
		)

		frappe.set_user(self.manager_a.name)
		finance.save_expense(
			self.outlet_a.name,
			{
				"category": self.cat_util_a.name,
				"expense_date": "2026-12-01",
				"description": "Listrik",
				"amount": 7000,
				"payment_method_name": "Transfer",
			},
		)
		finance.save_expense(
			self.outlet_a.name,
			{
				"category": self.cat_ops_a.name,
				"expense_date": "2026-12-03",
				"description": "Kebersihan",
				"amount": 3000,
				"payment_method_name": "Tunai",
			},
		)
		finance.save_expense(
			self.outlet_a.name,
			{
				"category": self.cat_ops_a.name,
				"expense_date": "2026-12-15",
				"description": "Out of range",
				"amount": 99999,
				"payment_method_name": "Tunai",
			},
		)

		pnl_with = finance.get_pnl_report(self.outlet_a.name, "2026-12-01", "2026-12-03", include_expenses=1)
		self.assertEqual(pnl_with["order_count"], 1)
		self.assertEqual(pnl_with["void_count"], 1)
		self.assertEqual(pnl_with["return_count"], 1)
		self.assertEqual(pnl_with["gross_sales"], 100000.0)
		self.assertEqual(pnl_with["total_discounts"], 10000.0)
		self.assertEqual(pnl_with["total_service_charge"], 4500.0)
		self.assertEqual(pnl_with["total_tax"], 9450.0)
		self.assertEqual(pnl_with["total_rounding"], 50.0)
		self.assertEqual(pnl_with["total_voids"], 20000.0)
		self.assertEqual(pnl_with["total_returns"], 52000.0)
		self.assertEqual(pnl_with["net_sales_excl_tax"], 45000.0)
		self.assertEqual(pnl_with["net_sales_incl_tax"], 52000.0)
		self.assertEqual(pnl_with["total_hpp"], 20000.0)
		self.assertEqual(pnl_with["gross_profit"], 25000.0)
		self.assertEqual(pnl_with["total_expenses"], 10000.0)
		self.assertEqual(pnl_with["raw_total_expenses"], 10000.0)
		self.assertEqual(pnl_with["applied_expenses"], 10000.0)
		self.assertEqual(pnl_with["net_profit"], 15000.0)
		self.assertEqual(pnl_with["gross_margin_pct"], 55.56)
		self.assertEqual(pnl_with["net_margin_pct"], 33.33)
		self.assertEqual(
			pnl_with["expense_breakdown"],
			[
				{"category": self.cat_util_a.name, "category_name": "Listrik & Air", "count": 1, "total_amount": 7000.0},
				{"category": self.cat_ops_a.name, "category_name": "Operasional", "count": 1, "total_amount": 3000.0},
			],
		)
		self.assertEqual(
			pnl_with["daily_series"],
			[
				{
					"date": "2026-12-01",
					"order_count": 1,
					"net_sales_excl_tax": 90000.0,
					"net_sales_incl_tax": 104000.0,
					"total_hpp": 40000.0,
					"gross_profit": 50000.0,
					"expenses": 7000.0,
					"net_profit": 43000.0,
				},
				{
					"date": "2026-12-02",
					"order_count": 0,
					"net_sales_excl_tax": -45000.0,
					"net_sales_incl_tax": -52000.0,
					"total_hpp": -20000.0,
					"gross_profit": -25000.0,
					"expenses": 0.0,
					"net_profit": -25000.0,
				},
				{
					"date": "2026-12-03",
					"order_count": 0,
					"net_sales_excl_tax": 0.0,
					"net_sales_incl_tax": 0.0,
					"total_hpp": 0.0,
					"gross_profit": 0.0,
					"expenses": 3000.0,
					"net_profit": -3000.0,
				},
			],
		)

		pnl_without = finance.get_pnl_report(
			self.outlet_a.name, "2026-12-01", "2026-12-03", include_expenses=False
		)
		self.assertEqual(pnl_without["raw_total_expenses"], 10000.0)
		self.assertEqual(pnl_without["applied_expenses"], 0.0)
		self.assertEqual(pnl_without["net_profit"], 25000.0)
		self.assertEqual(pnl_without["net_margin_pct"], 55.56)
		self.assertEqual(pnl_without["daily_series"][0]["net_profit"], 50000.0)
		self.assertEqual(pnl_without["daily_series"][2]["net_profit"], 0.0)

		# Sparse series when range > 93 days + safe 9999-12-31 upper bound.
		sparse = finance.get_pnl_report(self.outlet_a.name, "2026-01-01", "9999-12-31")
		self.assertEqual([r["date"] for r in sparse["daily_series"]], ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-10", "2026-12-15"])

		# Zero-sales window yields 0.0 margins without ZeroDivisionError.
		empty = finance.get_pnl_report(self.outlet_a.name, "2026-11-01", "2026-11-02")
		self.assertEqual(empty["gross_margin_pct"], 0.0)
		self.assertEqual(empty["net_margin_pct"], 0.0)

		# Microsecond upper bound includes 23:59:59.999999 and excludes next day 00:00:00.
		self._make_order(
			order_no="FIN-ORD-EDGE-IN",
			order_datetime="2026-12-20 23:59:59.999999",
			status="Paid",
			subtotal=10000,
			grand_total=10000,
			total_hpp=4000,
		)
		self._make_order(
			order_no="FIN-ORD-EDGE-OUT",
			order_datetime="2026-12-21 00:00:00",
			status="Paid",
			subtotal=77000,
			grand_total=77000,
			total_hpp=10000,
		)
		edge = finance.get_pnl_report(self.outlet_a.name, "2026-12-20", "2026-12-20")
		self.assertEqual(edge["order_count"], 1)
		self.assertEqual(edge["net_sales_excl_tax"], 10000.0)

		# Negative net_sales_excl_tax yields 0.0 margins.
		self._make_order(
			order_no="FIN-RET-ONLY",
			order_datetime="2026-12-22 10:00:00",
			status="Returned",
			is_return=1,
			return_against=paid.name,
			subtotal=-15000,
			grand_total=-15000,
			total_hpp=-5000,
		)
		neg_pnl = finance.get_pnl_report(self.outlet_a.name, "2026-12-22", "2026-12-22")
		self.assertEqual(neg_pnl["net_sales_excl_tax"], -15000.0)
		self.assertEqual(neg_pnl["gross_margin_pct"], 0.0)
		self.assertEqual(neg_pnl["net_margin_pct"], 0.0)

	def test_get_cashflow_summary_and_non_double_counted_payables(self):
		# Orders: Tunai 100k, QRIS 60k, Voided 50k, Returned Tunai -20k.
		paid_tunai = self._make_order(
			order_no="CF-ORD-1",
			order_datetime="2026-12-01 09:00:00",
			status="Paid",
			subtotal=100000,
			grand_total=100000,
			total_hpp=40000,
			payment_method_name="Tunai",
			payment_category="Tunai",
		)
		self._make_order(
			order_no="CF-ORD-2",
			order_datetime="2026-12-02 10:00:00",
			status="Paid",
			subtotal=60000,
			grand_total=60000,
			total_hpp=25000,
			payment_method_name="QRIS Statis",
			payment_category="QRIS",
		)
		self._make_order(
			order_no="CF-ORD-VOID",
			order_datetime="2026-12-02 11:00:00",
			status="Voided",
			subtotal=50000,
			grand_total=50000,
		)
		self._make_order(
			order_no="CF-RET-1",
			order_datetime="2026-12-02 12:00:00",
			status="Returned",
			is_return=1,
			return_against=paid_tunai.name,
			subtotal=-20000,
			grand_total=-20000,
			total_hpp=-8000,
			payment_method_name="Tunai",
			payment_category="Tunai",
		)

		# Payables: Ordered PO 100k (paid 30k, out 70k) + PO-linked Receipt 60k (MUST NOT double-count!)
		# + standalone Posted Receipt 40k (out 40k) + Draft PO 999k (excluded) + Cancelled PO 888k (excluded).
		po = frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Order",
				"po_no": "FIN-PO-1",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"order_date": "2026-12-01",
				"status": "Ordered",
				"grand_total": 100000,
				"paid_amount": 30000,
				"outstanding_amount": 70000,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Receipt",
				"receipt_no": "FIN-PR-LINKED",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"purchase_order": po.name,
				"receipt_date": "2026-12-01",
				"status": "Posted",
				"grand_total": 60000,
				"paid_amount": 0,
				"outstanding_amount": 60000,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Receipt",
				"receipt_no": "FIN-PR-SOLO",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"receipt_date": "2026-12-02",
				"status": "Posted",
				"grand_total": 40000,
				"paid_amount": 0,
				"outstanding_amount": 40000,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Order",
				"po_no": "FIN-PO-DRAFT",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"order_date": "2026-12-01",
				"status": "Draft",
				"grand_total": 999000,
				"outstanding_amount": 999000,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Order",
				"po_no": "FIN-PO-CANCEL",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"order_date": "2026-12-01",
				"status": "Cancelled",
				"grand_total": 888000,
				"outstanding_amount": 888000,
			}
		).insert(ignore_permissions=True)

		# Purchase payment 30k in range + expense 15k in range.
		frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Payment",
				"payment_no": "FIN-PAY-1",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"purchase_order": po.name,
				"payment_date": "2026-12-02",
				"amount": 30000,
				"payment_method_name": "Transfer BCA",
			}
		).insert(ignore_permissions=True)
		frappe.set_user(self.manager_a.name)
		finance.save_expense(
			self.outlet_a.name,
			{
				"category": self.cat_util_a.name,
				"expense_date": "2026-12-02",
				"description": "Air galon",
				"amount": 15000,
				"payment_method_name": "Tunai",
			},
		)

		cf = finance.get_cashflow_summary(self.outlet_a.name, "2026-12-01", "2026-12-03")
		self.assertEqual(cf["cash_in_total"], 160000.0)
		self.assertEqual(
			cf["cash_in_by_method"],
			[
				{"payment_method_name": "Tunai", "payment_category": "Tunai", "order_count": 1, "amount": 100000.0},
				{"payment_method_name": "QRIS Statis", "payment_category": "QRIS", "order_count": 1, "amount": 60000.0},
			],
		)
		self.assertEqual(
			cf["returns_by_method"],
			[
				{"payment_method_name": "Tunai", "payment_category": "Tunai", "order_count": 1, "amount": 20000.0},
			],
		)
		self.assertEqual(cf["cash_out_returns"], 20000.0)
		self.assertEqual(cf["cash_out_purchases"], 30000.0)
		self.assertEqual(cf["cash_out_expenses"], 15000.0)
		self.assertEqual(cf["cash_out_total"], 65000.0)
		self.assertEqual(cf["net_cashflow"], 95000.0)
		self.assertEqual(cf["total_outstanding_payables"], 110000.0)

	def test_export_report_xlsx_six_sheets_values_and_formula_escape(self):
		# Seed Paid order with formula-injection strings in buyer_name & order_note.
		paid = self._make_order(
			order_no="XLS-ORD-1",
			order_datetime="2026-12-01 10:00:00",
			status="Paid",
			subtotal=40000,
			discount_amount=2000,
			tax_amount=3800,
			grand_total=41800,
			total_hpp=16000,
			payment_method_name="Tunai",
			payment_category="Tunai",
			buyer_name="=SUM(A1)",
			order_note="\n=1+1",
			items=[
				{
					"product": self.prod_a1.name,
					"item_name_snapshot": "Roti Coklat",
					"qty": 2,
					"unit_price": 10000,
					"unit_hpp_snapshot": 4000,
					"total_hpp": 8000,
					"line_discount": 2000,
					"line_total": 20000,
				},
				{
					"product": self.prod_a2.name,
					"item_name_snapshot": "Kopi Susu",
					"qty": 1,
					"unit_price": 20000,
					"unit_hpp_snapshot": 8000,
					"total_hpp": 8000,
					"line_discount": 0,
					"line_total": 20000,
				},
			],
		)
		# Partial return for 1 Roti Coklat.
		self._make_order(
			order_no="XLS-RET-1",
			order_datetime="2026-12-02 11:00:00",
			status="Returned",
			is_return=1,
			return_against=paid.name,
			subtotal=-10000,
			discount_amount=-1000,
			tax_amount=-900,
			grand_total=-9900,
			total_hpp=-4000,
			payment_method_name="Tunai",
			payment_category="Tunai",
			buyer_name="  =1+1",
			items=[
				{
					"product": self.prod_a1.name,
					"item_name_snapshot": "Roti Coklat",
					"qty": -1,
					"unit_price": 10000,
					"unit_hpp_snapshot": 4000,
					"total_hpp": -4000,
					"line_discount": -1000,
					"line_total": -10000,
				},
			],
		)

		# PO + linked receipt (excluded from sheet 4) + standalone receipt.
		po = frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Order",
				"po_no": "XLS-PO-1",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"order_date": "2026-12-01",
				"status": "Ordered",
				"grand_total": 80000,
				"paid_amount": 0,
				"outstanding_amount": 80000,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Receipt",
				"receipt_no": "XLS-PR-LINKED",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"purchase_order": po.name,
				"receipt_date": "2026-12-01",
				"status": "Posted",
				"grand_total": 50000,
				"outstanding_amount": 50000,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Receipt",
				"receipt_no": "XLS-PR-SOLO",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"receipt_date": "2026-12-02",
				"status": "Posted",
				"grand_total": 30000,
				"outstanding_amount": 30000,
			}
		).insert(ignore_permissions=True)

		# Stock ledger entry with leading whitespace formula trigger in notes.
		stk_doc = frappe.get_doc(
			{
				"doctype": "POS 2 Stock Ledger",
				"outlet": self.outlet_a.name,
				"product": self.prod_a1.name,
				"posting_datetime": "2026-12-01 10:00:00",
				"voucher_type": "POS 2 Order",
				"voucher_no": "XLS-ORD-1",
				"qty_change": -2,
				"balance_after": 48,
				"unit_cost": 4000,
				"hpp_after": 4000,
				"notes": "placeholder",
				"created_by": self.manager_a.name,
			}
		).insert(ignore_permissions=True)
		# Bypass Document whitespace stripping so export_report_xlsx receives literal leading spaces.
		frappe.db.set_value("POS 2 Stock Ledger", stk_doc.name, "notes", "  =1+1", update_modified=False)

		frappe.set_user(self.manager_a.name)
		finance.save_expense(
			self.outlet_a.name,
			{
				"category": self.cat_util_a.name,
				"expense_date": "2026-12-02",
				"description": "+1+1",
				"amount": 5000,
				"payment_method_name": "Tunai",
			},
		)

		frappe.local.response = frappe._dict()
		finance.export_report_xlsx(self.outlet_a.name, "2026-12-01", "2026-12-03", include_expenses=1)
		resp = frappe.local.response
		self.assertEqual(resp["type"], "download")
		self.assertEqual(resp["filename"], "laporan-fin-a-2026-12-01-2026-12-03.xlsx")
		self.assertEqual(
			resp["content_type"],
			"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
		)

		wb = openpyxl.load_workbook(io.BytesIO(resp["filecontent"]))
		self.assertEqual(
			wb.sheetnames,
			["Ringkasan", "Penjualan", "Item Terjual", "Pembelian & Hutang", "Pengeluaran", "Mutasi Stok"],
		)

		# Sheet 1: Ringkasan numeric metrics.
		ws_sum = wb["Ringkasan"]
		sum_map = {ws_sum.cell(r, 1).value: ws_sum.cell(r, 2).value for r in range(1, ws_sum.max_row + 1)}
		self.assertEqual(sum_map["Penjualan Bersih (excl. Pajak)"], 29000)
		self.assertIsInstance(sum_map["Penjualan Bersih (excl. Pajak)"], (int, float))
		self.assertEqual(sum_map["Total HPP"], 12000)
		self.assertEqual(sum_map["Laba Kotor"], 17000)
		self.assertEqual(sum_map["Pengeluaran Diterapkan"], 5000)
		self.assertEqual(sum_map["Laba Bersih"], 12000)
		self.assertEqual(sum_map["Arus Kas Bersih"], 26900)
		self.assertEqual(sum_map["Hutang Belum Lunas"], 110000)

		# Sheet 2: Penjualan formula neutralization & numeric cells.
		ws_sales = wb["Penjualan"]
		sales_rows = list(ws_sales.iter_rows(min_row=2, values_only=False))
		self.assertEqual(len(sales_rows), 2)
		by_no = {row[0].value: row for row in sales_rows}
		self.assertEqual(by_no["XLS-ORD-1"][6].value, "'=SUM(A1)")
		self.assertEqual(by_no["XLS-ORD-1"][6].data_type, "s")
		self.assertEqual(by_no["XLS-ORD-1"][18].value, "'\n=1+1")
		self.assertEqual(by_no["XLS-ORD-1"][18].data_type, "s")
		self.assertEqual(by_no["XLS-RET-1"][6].value, "'  =1+1")
		self.assertEqual(by_no["XLS-RET-1"][6].data_type, "s")
		self.assertEqual(by_no["XLS-ORD-1"][15].value, 41800)
		self.assertIsInstance(by_no["XLS-ORD-1"][15].value, (int, float))

		# Sheet 3: Item Terjual signed net aggregation (Roti Coklat: qty 2-1=1, rev 18k-9k=9k, hpp 4k, profit 5k).
		ws_items = wb["Item Terjual"]
		item_rows = {row[2]: row for row in ws_items.iter_rows(min_row=2, values_only=True)}
		self.assertEqual(item_rows["Kopi Susu"][3], 1)
		self.assertEqual(item_rows["Kopi Susu"][6], 20000)
		self.assertEqual(item_rows["Kopi Susu"][8], 12000)
		self.assertEqual(item_rows["Roti Coklat"][3], 1)
		self.assertEqual(item_rows["Roti Coklat"][6], 9000)
		self.assertEqual(item_rows["Roti Coklat"][7], 4000)
		self.assertEqual(item_rows["Roti Coklat"][8], 5000)

		# Sheet 4: Pembelian & Hutang excludes PO-linked receipt.
		ws_po = wb["Pembelian & Hutang"]
		po_nos = [row[1] for row in ws_po.iter_rows(min_row=2, values_only=True)]
		self.assertEqual(set(po_nos), {"XLS-PO-1", "XLS-PR-SOLO"})
		self.assertEqual(sum(row[8] for row in ws_po.iter_rows(min_row=2, values_only=True)), 110000)

		# Sheet 5: Pengeluaran formula neutralization.
		ws_exp = wb["Pengeluaran"]
		exp_rows = list(ws_exp.iter_rows(min_row=2, values_only=False))
		self.assertEqual(len(exp_rows), 1)
		self.assertEqual(exp_rows[0][3].value, "'+1+1")
		self.assertEqual(exp_rows[0][3].data_type, "s")
		self.assertEqual(exp_rows[0][4].value, 5000)
		self.assertIsInstance(exp_rows[0][4].value, (int, float))

		# Sheet 6: Mutasi Stok formula neutralization.
		ws_stk = wb["Mutasi Stok"]
		stk_rows = list(ws_stk.iter_rows(min_row=2, values_only=False))
		self.assertEqual(len(stk_rows), 1)
		self.assertEqual(stk_rows[0][8].value, "'  =1+1")
		self.assertEqual(stk_rows[0][8].data_type, "s")
		self.assertEqual(stk_rows[0][4].value, -2)
		self.assertIsInstance(stk_rows[0][4].value, (int, float))

	def test_export_report_xlsx_edge_cases_and_xml_sanitization(self):
		# Empty single-day period (date_from == date_to) across all 6 sheets with include_expenses=0.
		frappe.set_user(self.manager_a.name)
		frappe.local.response = frappe._dict()
		finance.export_report_xlsx(self.outlet_a.name, "2026-10-01", "2026-10-01", include_expenses=0)
		empty_wb = openpyxl.load_workbook(io.BytesIO(frappe.local.response["filecontent"]))
		self.assertEqual(
			empty_wb.sheetnames,
			["Ringkasan", "Penjualan", "Item Terjual", "Pembelian & Hutang", "Pengeluaran", "Mutasi Stok"],
		)
		empty_sum = {
			empty_wb["Ringkasan"].cell(r, 1).value: empty_wb["Ringkasan"].cell(r, 2).value
			for r in range(1, empty_wb["Ringkasan"].max_row + 1)
		}
		self.assertEqual(empty_sum["Sertakan Pengeluaran"], "Tidak")
		self.assertEqual(empty_sum["Penjualan Bersih (excl. Pajak)"], 0)
		for sheet_name in ("Penjualan", "Item Terjual", "Pembelian & Hutang", "Pengeluaran", "Mutasi Stok"):
			self.assertEqual(empty_wb[sheet_name].max_row, 1)

		# Formula escaping on Ringkasan (outlet_name), Pembelian & Hutang (supplier_name), and XML control char stripping.
		frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "outlet_name", "\x00=SUM(1,2)")
		evil_sup = frappe.get_doc(
			{
				"doctype": "POS 2 Supplier",
				"outlet": self.outlet_a.name,
				"supplier_name": '=HYPERLINK("x")',
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Order",
				"po_no": "XLS-EVIL-PO",
				"outlet": self.outlet_a.name,
				"supplier": evil_sup.name,
				"order_date": "2026-10-02",
				"status": "Ordered",
				"grand_total": 10000,
				"outstanding_amount": 10000,
			}
		).insert(ignore_permissions=True)
		exp_ctrl = finance.save_expense(
			self.outlet_a.name,
			{
				"category": self.cat_util_a.name,
				"expense_date": "2026-10-02",
				"description": "placeholder",
				"amount": 5000,
				"payment_method_name": "Tunai",
			},
		)
		frappe.db.set_value("POS 2 Expense", exp_ctrl["name"], "description", "\x00=1+1")

		frappe.local.response = frappe._dict()
		finance.export_report_xlsx(self.outlet_a.name, "2026-10-02", "2026-10-02", include_expenses=0)
		wb = openpyxl.load_workbook(io.BytesIO(frappe.local.response["filecontent"]))
		sum_cells = {
			wb["Ringkasan"].cell(r, 1).value: wb["Ringkasan"].cell(r, 2)
			for r in range(1, wb["Ringkasan"].max_row + 1)
		}
		self.assertEqual(sum_cells["Nama Outlet"].value, "'=SUM(1,2)")
		self.assertEqual(sum_cells["Nama Outlet"].data_type, "s")
		self.assertEqual(sum_cells["Total Pengeluaran"].value, 5000)
		self.assertEqual(sum_cells["Pengeluaran Diterapkan"].value, 0)
		self.assertEqual(sum_cells["Laba Bersih"].value, 0)

		po_cell = list(wb["Pembelian & Hutang"].iter_rows(min_row=2, values_only=False))[0][3]
		self.assertEqual(po_cell.value, '\'=HYPERLINK("x")')
		self.assertEqual(po_cell.data_type, "s")

		exp_cell = list(wb["Pengeluaran"].iter_rows(min_row=2, values_only=False))[0][3]
		self.assertEqual(exp_cell.value, "'=1+1")
		self.assertEqual(exp_cell.data_type, "s")
