from datetime import date, datetime
import unittest

from ropi_pos_2 import naming_policy


class TestNamingPolicy(unittest.TestCase):
	def test_all_10_default_formats_match_legacy_output_byte_for_byte(self):
		sample_date = date(2026, 12, 29)
		expected = {
			"order": "OUT01-20261229-0001",
			"draft_order": "OUT01-DRF-20261229-0001",
			"return_order": "OUT01-RET-20261229-0001",
			"stock_entry": "OUT01-SE-20261229-0001",
			"production": "OUT01-PRD-20261229-0001",
			"opname": "OUT01-OPN-20261229-0001",
			"purchase_order": "PO-OUT-261229-01",
			"purchase_receipt": "OUT01-PR-20261229-0001",
			"purchase_payment": "OUT01-PAY-20261229-0001",
			"expense": "OUT01-EXP-20261229-0001",
		}
		self.assertEqual(tuple(expected.keys()), naming_policy.NAMING_DOC_KEYS)
		for doc_key, expected_no in expected.items():
			rule = naming_policy.get_naming_rule(doc_key)
			actual = naming_policy.preview_naming_rule(
				rule,
				sample_outlet="OUT01",
				posting_date=sample_date,
			)
			self.assertEqual(actual, expected_no, f"Default mismatch for {doc_key}")

	def test_purchase_order_short3_tag_parity_with_legacy_outlets(self):
		rule = naming_policy.get_naming_rule("purchase_order")
		cases = [
			("CUST-260161", "Aceh (FRC)", "ACH", "PO-ACH-261229-01"),
			("OUT-DLG", "Outlet Delanggu", "DLG", "PO-DLG-261229-01"),
			("TRN-01", "Outlet Training ROPI", "TRN", "PO-TRN-261229-01"),
			("CUST-260204", "Jambi (FRC)", "JMB", "PO-JMB-261229-01"),
		]
		for code, name, expected_tag, expected_po in cases:
			self.assertEqual(naming_policy.derive_outlet_short_tag(code, name), expected_tag)
			actual = naming_policy.format_document_number(
				rule,
				code,
				1,
				posting_date="2026-12-29",
				outlet_name=name,
			)
			self.assertEqual(actual, expected_po)

	def test_custom_prefix_outlet_date_separator_and_digits_rendering(self):
		d = datetime(2026, 12, 29, 14, 30, 0)

		inv_rule = naming_policy.normalize_naming_rule(
			"order",
			{
				"prefix": "inv",
				"include_outlet": 1,
				"outlet_format": "Full",
				"date_format": "YYYYMM",
				"separator": "/",
				"digits": 5,
			},
		)
		self.assertEqual(
			naming_policy.format_document_number(inv_rule, "OUT01", 42, posting_date=d),
			"OUT01/INV/202612/00042",
		)

		compact_rule = naming_policy.normalize_naming_rule(
			"expense",
			{
				"prefix": "BYA",
				"include_outlet": 0,
				"date_format": "YYMM",
				"separator": "",
				"digits": 3,
			},
		)
		self.assertEqual(
			naming_policy.format_document_number(compact_rule, "OUT01", 7, posting_date=d),
			"BYA2612007",
		)

		no_date_dot = naming_policy.normalize_naming_rule(
			"purchase_order",
			{
				"prefix": "PO-HQ",
				"include_outlet": 1,
				"outlet_format": "Full",
				"date_format": "None",
				"separator": ".",
				"digits": 6,
			},
		)
		self.assertEqual(
			naming_policy.format_document_number(no_date_dot, "OUT01", 9, posting_date=d),
			"PO-HQ.OUT01.000009",
		)

		bare_seq = naming_policy.normalize_naming_rule(
			"order",
			{
				"prefix": "",
				"include_outlet": 0,
				"date_format": "None",
				"separator": "-",
				"digits": 4,
			},
		)
		self.assertEqual(
			naming_policy.build_series_prefix(bare_seq, "OUT01", posting_date=d),
			("", 4),
		)
		self.assertEqual(
			naming_policy.format_document_number(bare_seq, "OUT01", 12, posting_date=d),
			"0012",
		)

	def test_resolve_doc_key_maps_expected_doctypes_and_skips_unmapped(self):
		expected_map = {
			("POS 2 Order", "DRF"): "draft_order",
			("POS 2 Order", "drf"): "draft_order",
			("POS 2 Order", "RET"): "return_order",
			("POS 2 Stock Entry", "SE"): "stock_entry",
			("POS 2 Stock Entry", "PRD"): "production",
			("POS 2 Stock Entry", "OPN"): "opname",
			("POS 2 Purchase Receipt", "PR"): "purchase_receipt",
			("POS 2 Purchase Payment", "PAY"): "purchase_payment",
			("POS 2 Expense", "EXP"): "expense",
		}
		for (doctype, prefix), expected_key in expected_map.items():
			self.assertEqual(naming_policy.resolve_doc_key(doctype, prefix), expected_key)

		# PO uses next_po_number() directly; legacy next_document_number("POS 2 Purchase Order", ..., "PO") stays unmapped.
		self.assertIsNone(naming_policy.resolve_doc_key("POS 2 Purchase Order", "PO"))
		self.assertIsNone(naming_policy.resolve_doc_key("POS 2 Order", "UNKNOWN"))
		self.assertIsNone(naming_policy.resolve_doc_key("POS 2 Product", "SE"))

	def test_normalize_naming_series_rows_orders_fills_defaults_and_rejects_invalid(self):
		partial = [
			{"doc_key": "expense", "prefix": "COST", "digits": 5},
			{"doc_key": "order", "prefix": "STRK", "separator": "/"},
		]
		normalized = naming_policy.normalize_naming_series_rows(partial)
		self.assertEqual([r["doc_key"] for r in normalized], list(naming_policy.NAMING_DOC_KEYS))
		by_key = {r["doc_key"]: r for r in normalized}
		self.assertEqual(by_key["expense"]["prefix"], "COST")
		self.assertEqual(by_key["expense"]["digits"], 5)
		self.assertEqual(by_key["order"]["prefix"], "STRK")
		self.assertEqual(by_key["order"]["separator"], "/")
		self.assertEqual(by_key["purchase_order"]["digits"], 2)

		with self.assertRaises(ValueError):
			naming_policy.normalize_naming_series_rows(
				[{"doc_key": "order"}, {"doc_key": "order"}]
			)
		with self.assertRaises(ValueError):
			naming_policy.normalize_naming_series_rows([{"doc_key": "unknown_doc"}])

	def test_validation_errors_on_invalid_prefix_digits_separator_and_formats(self):
		invalid_cases = [
			("order", {"prefix": "BAD PREFIX"}),
			("order", {"prefix": "BAD_PREFIX"}),
			("order", {"prefix": "BAD%PREFIX"}),
			("order", {"prefix": "ABCDEFGHIJKLM"}),  # 13 chars > 12
			("order", {"digits": 1}),
			("order", {"digits": 7}),
			("order", {"digits": True}),
			("order", {"digits": "abc"}),
			("order", {"separator": "_"}),
			("order", {"separator": "--"}),
			("order", {"separator": " "}),
			("order", {"outlet_format": "Medium"}),
			("order", {"date_format": "DDMMYYYY"}),
			("order", {"include_outlet": "maybe"}),
			("invalid_key", {}),
		]
		for doc_key, raw in invalid_cases:
			with self.assertRaises(ValueError, msg=f"Should reject {(doc_key, raw)!r}"):
				naming_policy.normalize_naming_rule(doc_key, raw)

	def test_get_all_naming_rules_reads_settings_doc_with_previews(self):
		fake_settings = {
			"naming_series": [
				{
					"doc_key": "order",
					"prefix": "INV",
					"include_outlet": 1,
					"outlet_format": "Short3",
					"date_format": "YYMMDD",
					"separator": "-",
					"digits": 3,
				}
			]
		}
		rules = naming_policy.get_all_naming_rules(
			fake_settings,
			sample_outlet="OUT-DLG",
			posting_date=date(2026, 12, 29),
		)
		self.assertEqual(len(rules), 10)
		order_rule = rules[0]
		self.assertEqual(order_rule["doc_key"], "order")
		self.assertEqual(order_rule["preview"], "DLG-INV-261229-001")
		po_rule = next(r for r in rules if r["doc_key"] == "purchase_order")
		self.assertEqual(po_rule["preview"], "PO-DLG-261229-01")
		self.assertEqual(order_rule["series_pattern"], ".OUT3.-INV-.YY..MM..DD.-.###")
		self.assertEqual(po_rule["series_pattern"], "PO-.OUT3.-.YY..MM..DD.-.##")

	def test_native_erpnext_series_patterns_and_tokens(self):
		d = date(2026, 12, 29)
		cases = [
			("order", "INV-.YYYY.-.MM.-.####", "OUT01", None, "INV-2026-12-0001"),
			("purchase_receipt", "PR-.ABBR.-.YY..MM..DD.###", "CUST-260161", "Aceh (FRC)", "PR-ACH-261229001"),
			("stock_entry", "MAT-STE-.YYYY.-", "OUT01", None, "MAT-STE-2026-00001"),
			("expense", "EXP/.OUT3./.WW./.###", "OUT-DLG", "Outlet Delanggu", "EXP/DLG/53/001"),
			("order", ".####", "OUT01", None, "0001"),
		]
		for doc_key, pattern, outlet_code, outlet_name, expected in cases:
			rule = naming_policy.normalize_naming_rule(
				doc_key, {"doc_key": doc_key, "series_pattern": pattern}
			)
			actual = naming_policy.preview_naming_rule(
				rule, sample_outlet=outlet_code, posting_date=d, outlet_name=outlet_name
			)
			self.assertEqual(actual, expected, f"Pattern mismatch for {pattern!r}")

	def test_invalid_series_patterns_rejected(self):
		bad_patterns = [
			"",
			"...",
			"BAD SPACE-.####",
			"BAD_UNDER-.####",
			"INV-###",
			"INV-.#",
			"INV-.#######",
			"INV-.####-.YYYY.",
			"INV-.UNKNOWN.-.####",
			"A" * 81,
		]
		for pattern in bad_patterns:
			with self.assertRaises(ValueError, msg=f"Should reject pattern {pattern!r}"):
				naming_policy.validate_series_pattern(pattern, "order")


if __name__ == "__main__":
	unittest.main()
