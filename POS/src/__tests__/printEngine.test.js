import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import {
	EscPosBuilder,
	columnsForPaper,
	escRaster,
	sanitizeAscii,
	toBase64,
} from "@/utils/print/escpos"
import {
	escapeHtml,
	formatCustomerReceipt,
	formatDailyThermalSummary,
	formatKitchenSlip,
	formatShiftClosingReceipt,
} from "@/utils/print/receiptFormatter"
import {
	formatProfitLossReport,
	formatShiftHistoryReport,
	formatStockReport,
} from "@/utils/print/reportFormatter"
import {
	DEVICE_SETTINGS_KEY,
	getDevicePrintSettings,
	printCustomerReceipt,
	printDailyThermalSummary,
	printDocument,
	printKitchenSlip,
	printProfitLossReport,
	printShiftClosing,
	printShiftHistoryReport,
	printStockReport,
} from "@/utils/print/printService"

function decodeBytes(bytes) {
	return new TextDecoder("latin1").decode(bytes)
}

function decodeBase64ToBytes(b64) {
	const binary = atob(b64)
	const out = new Uint8Array(binary.length)
	for (let i = 0; i < binary.length; i += 1) {
		out[i] = binary.charCodeAt(i)
	}
	return out
}

function makeOutlet(overrides = {}) {
	return {
		name: "OUT-JKT",
		outlet_name: "Roti Ropi Tebet",
		address: "Jl. Tebet Raya No. 12, Jakarta Selatan",
		phone: "081234567890",
		receipt_header: "Fresh Baked Every Day",
		receipt_footer: "Terima kasih telah berkunjung!",
		receipt_paper_width: "58mm",
		service_charge_label: "Service",
		tax_label: "PB1",
		is_training: 0,
		...overrides,
	}
}

function makeOrder(overrides = {}) {
	return {
		name: "ORD-001",
		order_no: "OUT-JKT-20261221-0007",
		order_datetime: "2026-12-21 09:15:00",
		cashier: "kasir@outlet.id",
		cashier_name: "Siti Rahma",
		queue_number: 7,
		buyer_name: "Meja 3",
		customer_name: "Budi Santoso",
		order_note: "Pisahkan kantong plastik",
		is_training_order: 0,
		items: [
			{
				item_name_snapshot: "Roti Coklat Klasik",
				qty: 2,
				unit_price: 12000,
				line_total: 24000,
				item_note: "Hangatkan",
				package_selections: [],
			},
			{
				item_name_snapshot: "Paket Sarapan Hemat",
				qty: 1,
				unit_price: 35000,
				line_total: 35000,
				item_note: "Kurangi gula",
				package_selections: [
					{ group_title: "Rasa Roti", product_name: "Roti Keju", extra_price: 2000 },
					{ group_title: "Minuman", product_name: "Kopi Susu", extra_price: 0 },
				],
			},
		],
		subtotal: 59000,
		discount_label: "Promo Pagi",
		discount_amount: 5000,
		service_charge_amount: 2700,
		tax_amount: 5670,
		rounding_adjustment: -370,
		grand_total: 62000,
		payment_method_name: "Tunai Kasir",
		payment_category: "Tunai",
		tender_amount: 100000,
		change_amount: 38000,
		...overrides,
	}
}

function makeShift(overrides = {}) {
	return {
		name: "SHIFT-2026-0001",
		shift_label: "Shift Pagi",
		status: "Closed",
		cashier: "kasir@outlet.id",
		cashier_name: "Siti Rahma",
		closed_by: "kasir@outlet.id",
		closed_by_name: "Siti Rahma",
		opened_at: "2026-12-21 08:00:00",
		closed_at: "2026-12-21 16:00:00",
		opening_cash: 200000,
		expected_cash: 550000,
		closing_cash: 545000,
		cash_difference: -5000,
		total_orders: 18,
		total_gross_sales: 600000,
		total_discounts: 25000,
		total_voids: 15000,
		total_returns: 10000,
		total_net_sales: 565000,
		closing_notes: "Selisih uang koin Rp 5.000",
		payments: [
			{
				payment_method_name: "Tunai Kasir",
				payment_category: "Tunai",
				order_count: 10,
				total_amount: 360000,
			},
			{
				payment_method_name: "QRIS BCA",
				payment_category: "QRIS",
				order_count: 8,
				total_amount: 215000,
			},
		],
		outlet_info: makeOutlet(),
		...overrides,
	}
}

describe("escpos.js", () => {
	test("columnsForPaper maps 80mm to 48 and defaults to 32", () => {
		expect(columnsForPaper("80mm")).toBe(48)
		expect(columnsForPaper("58mm")).toBe(32)
		expect(columnsForPaper(undefined)).toBe(32)
		expect(columnsForPaper("A4")).toBe(32)
	})

	test("sanitizeAscii transliterates Unicode punctuation and strips control characters", () => {
		const raw = "Halo\u00a0—\u2013·“Dunia” ‘Oke’… 2×3 café\x00\x07\x1b"
		expect(sanitizeAscii(raw)).toBe(`Halo --."Dunia" 'Oke'... 2x3 cafe`)
		expect(sanitizeAscii(null)).toBe("")
	})

	test("EscPosBuilder emits init, align, bold, doubleSize, feed, and cut commands", () => {
		const bytes = new EscPosBuilder()
			.init()
			.align("center")
			.bold(true)
			.doubleSize(true)
			.textLine("ROPI")
			.doubleSize(false)
			.bold(false)
			.align("right")
			.textLine("100")
			.align("left")
			.feed(2)
			.cut()
			.build()

		expect(bytes).toBeInstanceOf(Uint8Array)
		const arr = Array.from(bytes)
		expect(arr.slice(0, 2)).toEqual([0x1b, 0x40])
		expect(arr.slice(2, 5)).toEqual([0x1b, 0x61, 0x01])
		expect(arr.slice(5, 8)).toEqual([0x1b, 0x45, 0x01])
		expect(arr.slice(8, 11)).toEqual([0x1d, 0x21, 0x11])
		expect(arr.slice(-6)).toEqual([0x0a, 0x0a, 0x1d, 0x56, 0x42, 0x00])
	})

	test("EscPosBuilder wraps lines, formats twoColumn, and draws dividers for 32 vs 48 cols", () => {
		const narrow = decodeBytes(
			new EscPosBuilder()
				.divider("-", 32)
				.wrappedLines("Roti panggang hangat dengan keju premium pilihan", 32)
				.twoColumn("Subtotal", "Rp 59.000", 32)
				.twoColumn("Nama Produk Sangat Panjang Sekali Untuk Struk", "Rp 120.000", 32)
				.build(),
		)
		const narrowLines = narrow.trimEnd().split("\n")
		expect(narrowLines[0]).toBe("-".repeat(32))
		for (const line of narrowLines) {
			expect(line.length).toBeLessThanOrEqual(32)
		}
		expect(narrow).toContain("Subtotal" + " ".repeat(32 - 8 - 9) + "Rp 59.000")
		expect(narrow).toContain("Rp 120.000")

		const wide = decodeBytes(
			new EscPosBuilder()
				.divider("=", 48)
				.twoColumn("Total", "Rp 62.000", 48)
				.build(),
		)
		const wideLines = wide.trimEnd().split("\n")
		expect(wideLines[0]).toBe("=".repeat(48))
		expect(wideLines[1]).toBe("Total" + " ".repeat(48 - 5 - 9) + "Rp 62.000")
	})

	test("toBase64 encodes small and large byte arrays safely without stack overflow", () => {
		expect(toBase64(new Uint8Array([72, 101, 108, 108, 111]))).toBe("SGVsbG8=")

		const large = new Uint8Array(100000)
		for (let i = 0; i < large.length; i += 1) {
			large[i] = i % 251
		}
		const encoded = toBase64(large)
		const decoded = decodeBase64ToBytes(encoded)
		expect(decoded.length).toBe(large.length)
		expect(decoded[0]).toBe(large[0])
		expect(decoded[50000]).toBe(large[50000])
		expect(decoded[99999]).toBe(large[99999])
	})
})

describe("receiptFormatter.js", () => {
	test("escapeHtml escapes HTML special characters", () => {
		expect(escapeHtml(`<script>alert("1") & '2'</script>`)).toBe(
			"&lt;script&gt;alert(&quot;1&quot;) &amp; &#39;2&#39;&lt;/script&gt;",
		)
		expect(escapeHtml(null)).toBe("")
	})

	test("formatCustomerReceipt renders full Tunai receipt mirroring pos_next (logo, queue, items, totals, footer, 80mm)", () => {
		const order = makeOrder()
		const outlet = makeOutlet({ receipt_paper_width: "80mm" })
		const result = formatCustomerReceipt(order, outlet)

		expect(result.escposBytes).toBeInstanceOf(Uint8Array)
		expect(result.html).toContain("@page { size: 80mm auto; margin: 0mm; }")
		expect(result.html).toContain('class="receipt-logo"')
		expect(result.text).toContain("-".repeat(48))
		expect(result.text).toContain("NO. ANTRIAN")
		expect(result.text).toContain("007")
		expect(result.text).toContain("Roti Ropi Tebet")
		expect(result.text).toContain("Fresh Baked Every Day")
		expect(result.text).toContain("OUT-JKT-20261221-0007")
		expect(result.text).toContain("Siti Rahma")
		expect(result.text).toContain("Budi Santoso")
		expect(result.text).toContain("Meja 3")
		expect(result.text).toContain("2x Roti Coklat Klasik")
		expect(result.text).toContain("Rp24.000")
		expect(result.text).toContain("- 1x Roti Keju")
		expect(result.text).toContain("+Rp2.000")
		expect(result.text).toContain("- 1x Kopi Susu")
		expect(result.text).toContain("Hangatkan")
		expect(result.text).toContain("Pisahkan kantong plastik")
		expect(result.text).toContain("Total Qty:")
		expect(result.text).toContain("Promo Pagi")
		expect(result.text).toContain("-Rp5.000")
		expect(result.text).toContain("Service")
		expect(result.text).toContain("Rp2.700")
		expect(result.text).toContain("PB1")
		expect(result.text).toContain("Rp5.670")
		expect(result.text).toContain("Pembulatan")
		expect(result.text).toContain("-Rp370")
		expect(result.text).toContain("TOTAL")
		expect(result.text).toContain("Rp62.000")
		expect(result.text).toContain("Tunai Kasir")
		expect(result.text).toContain("Paid")
		expect(result.text).toContain("Rp100.000")
		expect(result.text).toContain("Change")
		expect(result.text).toContain("Rp38.000")
		expect(result.text).toContain("Terima kasih telah berkunjung!")
		expect(result.text).toContain("Powered by ROPI POS")
		expect(result.text).not.toContain("STRUK TRAINING")

		// Verify GS v 0 raster logo bytes are embedded when logoRaster is provided.
		const sampleRaster = {
			width: 8,
			height: 2,
			data: new Uint8ClampedArray([
				0, 0, 0, 255, 255, 255, 255, 255, 0, 0, 0, 255, 255, 255, 255, 255,
				255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255,
				255, 255, 255, 255, 0, 0, 0, 255, 255, 255, 255, 255, 255, 255, 255, 255,
				255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255,
			]),
		}
		const rasterBytes = escRaster(sampleRaster)
		expect(rasterBytes.slice(0, 8)).toEqual([0x1d, 0x76, 0x30, 0x00, 1, 0, 2, 0])
		const withLogo = formatCustomerReceipt(order, outlet, { logoRaster: sampleRaster })
		expect(withLogo.escposBytes.length).toBeGreaterThan(result.escposBytes.length)
	})

	test("formatCustomerReceipt omits Change for non-cash and honors training snapshot precedence", () => {
		const nonCash = formatCustomerReceipt(
			makeOrder({
				payment_method_name: "QRIS BCA",
				payment_category: "QRIS",
				tender_amount: 62000,
				change_amount: 0,
				is_training_order: 1,
			}),
			makeOutlet({ is_training: 0 }),
		)
		expect(nonCash.text).toContain("QRIS BCA")
		expect(nonCash.text).toContain("Paid")
		expect(nonCash.text).not.toContain("Change")
		expect(nonCash.text.split("*** STRUK TRAINING ***").length - 1).toBe(2)
		expect(nonCash.html.split("*** STRUK TRAINING ***").length - 1).toBe(2)

		const prodOrderOnTrainingOutlet = formatCustomerReceipt(
			makeOrder({ is_training_order: 0 }),
			makeOutlet({ is_training: 1 }),
		)
		expect(prodOrderOnTrainingOutlet.text).not.toContain("STRUK TRAINING")

		const fallbackTraining = formatCustomerReceipt(
			makeOrder({ is_training_order: undefined }),
			makeOutlet({ is_training: 1 }),
		)
		expect(fallbackTraining.text).toContain("*** STRUK TRAINING ***")

		const hiddenQueueCustomer = formatCustomerReceipt(makeOrder(), makeOutlet(), {
			showQueueOnSlip: false,
		})
		expect(hiddenQueueCustomer.text).not.toContain("NO. ANTRIAN")
	})

	test("formatCustomerReceipt renders RETURN receipt mirroring pos_next with signed totals and Refund line", () => {
		const returnedOrder = makeOrder({
			order_no: "OUT-JKT-RET-20261221-0001",
			status: "Returned",
			is_return: 1,
			return_against: "ORD-ORIG-001",
			return_against_order_no: "OUT-JKT-20261221-0007",
			return_reason: "Salah varian",
			items: [
				{
					item_name_snapshot: "Roti Coklat Klasik",
					qty: -2,
					unit_price: 25000,
					line_total: -50000,
					package_selections: [],
				},
			],
			subtotal: -50000,
			discount_label: "Promo Pagi",
			discount_amount: -5000,
			service_charge_amount: -2250,
			tax_amount: -4725,
			rounding_adjustment: 975,
			grand_total: -51000,
			payment_method_name: "Tunai Kasir",
			payment_category: "Tunai",
			tender_amount: -51000,
			change_amount: 0,
		})
		const result = formatCustomerReceipt(returnedOrder, makeOutlet())

		expect(result.text).toContain("RETURN")
		expect(result.html).toContain("RETURN")
		expect(result.text).toContain("Origin:")
		expect(result.text).toContain("OUT-JKT-20261221-0007")
		expect(result.text).toContain("Salah varian")
		expect(result.text).toContain("-Rp50.000")
		expect(result.text).toContain("+Rp5.000")
		expect(result.text).toContain("-Rp2.250")
		expect(result.text).toContain("-Rp4.725")
		expect(result.text).toContain("+Rp975")
		expect(result.text).toContain("-Rp51.000")
		expect(result.text).toContain("Tunai Kasir")
		expect(result.text).toContain("Refund")
		expect(result.text).toContain("Rp51.000")
		expect(result.text).not.toContain("Paid")
		expect(result.text).not.toContain("Change")

		const fallbackOrigin = formatCustomerReceipt(
			makeOrder({
				is_return: 1,
				return_against: "ORD-FALLBACK-009",
				return_against_order_no: "",
			}),
			makeOutlet(),
		)
		expect(fallbackOrigin.text).toContain("Origin:")
		expect(fallbackOrigin.text).toContain("ORD-FALLBACK-009")
	})

	test("formatKitchenSlip renders pos_next ORDER crew slip with queue, items, package breakdown, and ZERO prices or Rp", () => {
		const order = makeOrder({ is_training_order: 1 })
		const result = formatKitchenSlip(order, makeOutlet())
		const decodedEscpos = decodeBytes(result.escposBytes)

		expect(result.text).toContain("NO. ANTRIAN")
		expect(result.text).toContain("007")
		expect(result.text).toContain("ORDER")
		expect(result.text).toContain("2x Roti Coklat Klasik")
		expect(result.text).toContain("1x Paket Sarapan Hemat")
		expect(result.text).toContain("- 1x Roti Keju")
		expect(result.text).toContain("- 1x Kopi Susu")
		expect(result.text).toContain("Hangatkan")
		expect(result.text).toContain("Kurangi gula")
		expect(result.text.replace(/\s+/g, " ")).toContain("Pisahkan kantong plastik")
		expect(result.text).toContain("*** STRUK TRAINING ***")

		for (const output of [result.text, result.html, decodedEscpos]) {
			expect(output).not.toMatch(/\bRp\d|\bRp\b/)
			expect(output).not.toContain("12.000")
			expect(output).not.toContain("24.000")
			expect(output).not.toContain("35.000")
			expect(output).not.toContain("59.000")
			expect(output).not.toContain("62.000")
			expect(output).not.toContain("100.000")
			expect(output).not.toContain("2.000")
		}

		const hiddenQueueKitchen = formatKitchenSlip(order, makeOutlet(), {
			showQueueOnSlip: false,
		})
		expect(hiddenQueueKitchen.text).not.toContain("NO. ANTRIAN")
	})

	test("formatShiftClosingReceipt mirrors pos_next SALES RECAP EOD with categories, items, expenses, payments, and cash reconciliation", () => {
		const forceClosed = formatShiftClosingReceipt(
			makeShift({
				closed_by: "manager@outlet.id",
				closed_by_name: "Manajer Utama",
				eod_recap: {
					total_sales: 565000,
					total_order: 18,
					average_per_order: 31389,
					cash: {
						opening_balance: 200000,
						cash_payment: 360000,
						total_expense: 10000,
						cash_in_hand: 545000,
						expected_cash: 550000,
						cash_difference: -5000,
					},
					expenses: [{ label: "Es Batu", voucher_no: "EXP-01", amount: 10000 }],
					payment_methods: [
						{ mode_of_payment: "Tunai Kasir", amount: 360000, is_cash: true },
						{ mode_of_payment: "QRIS BCA", amount: 215000, is_cash: false },
					],
					total_cash: 360000,
					total_non_cash: 215000,
					methods_grand_total: 575000,
					service_charge: 5000,
					tax_total: 10000,
					rounding_total: 0,
					product_discount: 5000,
					package_discount: 0,
					invoice_discount: 20000,
					payment_discount: 0,
					refund_count: 1,
					refund_total: 10000,
					void_count: 1,
					void_total: 15000,
					categories: [
						{
							category: "Roti Manis",
							items: [
								{ item_name: "Roti Coklat", qty_net: 12, amount_net: 144000, is_package: false, components: [] },
							],
						},
					],
					items_net: [{ item_name: "Roti Coklat", qty_net: 12, amount_net: 144000 }],
				},
			}),
			makeOutlet({ is_training: 1 }),
		)

		expect(forceClosed.text).toContain("*** STRUK TRAINING ***")
		expect(forceClosed.text).toContain("SALES RECAP")
		expect(forceClosed.text).toContain("SHIFT-2026-0001")
		expect(forceClosed.text).toContain("Shift Pagi")
		expect(forceClosed.text).toContain("Siti Rahma")
		expect(forceClosed.text).toContain("Manajer Utama")
		expect(forceClosed.text).toContain("Closed By")
		expect(forceClosed.text).toContain("SALES SUMMARY")
		expect(forceClosed.text).toContain("Rp565.000")
		expect(forceClosed.text).toContain("CASH SUMMARY")
		expect(forceClosed.text).toContain("Modal Awal")
		expect(forceClosed.text).toContain("Rp200.000")
		expect(forceClosed.text).toContain("EXPENSES")
		expect(forceClosed.text).toContain("Es Batu")
		expect(forceClosed.text).toContain("PAYMENT METHOD")
		expect(forceClosed.text).toContain("Tunai Kasir")
		expect(forceClosed.text).toContain("QRIS BCA")
		expect(forceClosed.text).toContain("Total Cash")
		expect(forceClosed.text).toContain("Total Non Cash")
		expect(forceClosed.text).toContain("GRAND TOTAL")
		expect(forceClosed.text).toContain("CHARGE")
		expect(forceClosed.text).toContain("DISCOUNT")
		expect(forceClosed.text).toContain("REFUND")
		expect(forceClosed.text).toContain("1x Refund")
		expect(forceClosed.text).toContain("SALES BY CATEGORY")
		expect(forceClosed.text).toContain("Roti Manis")
		expect(forceClosed.text).toContain("SALES BY ITEM")
		expect(forceClosed.text).toContain("12x Roti Coklat")
		expect(forceClosed.text).toContain("Rp550.000")
		expect(forceClosed.text).toContain("Rp545.000")
		expect(forceClosed.text).toContain("-Rp5.000")
		expect(forceClosed.text).toContain("Terima Kasih")
		expect(forceClosed.text.replace(/\s+/g, " ")).toContain("Selisih uang koin Rp 5.000")

		const selfClosed = formatShiftClosingReceipt(makeShift(), null)
		expect(selfClosed.text).not.toContain("Closed By")
		expect(selfClosed.text).toContain("Roti Ropi Tebet")
		expect(selfClosed.text).toContain("SALES RECAP")

		const sameActorDifferentNames = formatShiftClosingReceipt(
			makeShift({
				cashier: "kasir@outlet.id",
				closed_by: "kasir@outlet.id",
				cashier_name: "Siti Rahma",
				closed_by_name: "Siti R. (Updated)",
			}),
			null,
		)
		expect(sameActorDifferentNames.text).not.toContain("Closed By")

		const emptyOutletOverlay = formatShiftClosingReceipt(
			makeShift({
				outlet_info: makeOutlet({
					outlet_name: "Roti Ropi Asli",
					address: "Jl. Asli No. 1",
					phone: "081111111111",
					receipt_paper_width: "80mm",
				}),
			}),
			{
				outlet_name: "",
				address: null,
				phone: undefined,
				receipt_paper_width: "",
			},
		)
		expect(emptyOutletOverlay.text).toContain("Roti Ropi Asli")
		expect(emptyOutletOverlay.text).toContain("Jl. Asli No. 1")
		expect(emptyOutletOverlay.text).toContain("081111111111")
		expect(emptyOutletOverlay.html).toContain("@page { size: 80mm auto; margin: 0mm; }")
	})

	test("all 3 formatters strictly escape XSS payloads in HTML outputs", () => {
		const xss = `<script>alert(1)</script>"><img src=x onerror=alert(2)>`
		const escaped = escapeHtml(xss)
		const outlet = makeOutlet({
			outlet_name: xss,
			address: xss,
			logo: "javascript:alert(3)",
			receipt_header: xss,
			receipt_footer: xss,
		})
		const order = makeOrder({
			order_no: xss,
			cashier_name: xss,
			buyer_name: xss,
			customer_name: xss,
			order_note: xss,
			discount_label: xss,
			payment_method_name: xss,
			items: [
				{
					item_name_snapshot: xss,
					qty: 1,
					unit_price: 10000,
					line_total: 10000,
					item_note: xss,
					package_selections: [{ product_name: xss, extra_price: 500 }],
				},
			],
		})
		const shift = makeShift({
			shift_label: xss,
			cashier_name: xss,
			closed_by: "mgr@outlet.id",
			closed_by_name: xss,
			closing_notes: xss,
			payments: [
				{
					payment_method_name: xss,
					payment_category: "Tunai",
					order_count: 1,
					total_amount: 10000,
				},
			],
		})

		const outputs = [
			formatCustomerReceipt(order, outlet).html,
			formatKitchenSlip(order, outlet).html,
			formatShiftClosingReceipt(shift, outlet).html,
		]
		for (const html of outputs) {
			expect(html).not.toContain("<script>")
			expect(html).not.toContain("<img src=x")
			expect(html).not.toMatch(/<[^>]*\bonerror\s*=/i)
			expect(html).not.toContain("javascript:")
			expect(html).toContain(escaped)
		}
	})

	test("formatDailyThermalSummary renders pos_next SALES RECAP 58mm/80mm, training watermark, top 10 slice, and escapes HTML", () => {
		const xss = `<script>alert("x")</script> & 'y'`
		const summary = {
			outlet: "OUT-JKT",
			outlet_name: `Roti Ropi ${xss}`,
			outlet_address: "Jl. Tebet No. 1",
			outlet_phone: "081234567890",
			is_training: 1,
			date: "2026-12-21",
			printed_at: "2026-12-21 18:30:00",
			order_count: 25,
			void_count: 2,
			return_count: 1,
			gross_sales: 1000000,
			total_discounts: 50000,
			total_returns: 20000,
			total_service_charge: 10000,
			total_tax: 93000,
			total_rounding: -300,
			net_sales_excl_tax: 930000,
			net_sales_incl_tax: 1032700,
			total_hpp: 400000,
			gross_profit: 530000,
			total_expenses: 130000,
			net_profit: 400000,
			payment_methods: [
				{
					payment_method_name: `QRIS ${xss}`,
					payment_category: "QRIS",
					order_count: 15,
					gross_amount: 600000,
					return_amount: 0,
					net_amount: 600000,
				},
			],
			top_items: Array.from({ length: 12 }, (_, idx) => ({
				item_name: idx === 0 ? `Item ${xss}` : `Item #${idx + 1}`,
				qty: 12 - idx,
				revenue: (12 - idx) * 10000,
			})),
			shifts: {
				shift_count: 2,
				open_count: 1,
				closed_count: 1,
				total_opening_cash: 200000,
				total_closing_cash: 550000,
				total_cash_difference: 5000,
			},
		}

		const wide = formatDailyThermalSummary(summary, makeOutlet({ receipt_paper_width: "80mm" }))
		expect(wide.escposBytes).toBeInstanceOf(Uint8Array)
		expect(wide.html).toContain("@page { size: 80mm auto; margin: 0mm; }")
		expect(wide.text).toContain("-".repeat(48))
		expect(wide.text.split("*** STRUK TRAINING ***").length - 1).toBe(2)
		expect(wide.text).toContain("SALES RECAP")
		expect(wide.text).toContain("2026-12-21")
		expect(wide.text).toContain("Rp1.032.700")
		expect(wide.text).toContain("PROFIT SUMMARY")
		expect(wide.text).toContain("Rp400.000")
		expect(wide.text).toContain("+Rp5.000")
		expect(wide.text).toContain("Item #10")
		expect(wide.text).not.toContain("Item #11")
		expect(wide.text).not.toContain("Item #12")
		expect(wide.text).toContain("Terima Kasih")
		expect(wide.html).not.toContain("<script>")
		expect(wide.html).toContain(escapeHtml(xss))

		const narrow = formatDailyThermalSummary(
			{ ...summary, is_training: 0 },
			makeOutlet({ receipt_paper_width: "58mm", is_training: 1 }),
			{ paperWidth: "58mm" },
		)
		expect(narrow.html).toContain("@page { size: 58mm auto; margin: 0mm; }")
		expect(narrow.text).toContain("-".repeat(32))
		expect(narrow.text).not.toContain("STRUK TRAINING")

		const emptyDay = formatDailyThermalSummary(
			{ date: "2026-12-22", payment_methods: [], top_items: [], shifts: {} },
			makeOutlet(),
		)
		expect(emptyDay.text).toContain("SALES RECAP")
		expect(emptyDay.text).toContain("Rp0")
		expect(emptyDay.text).not.toContain("STRUK TRAINING")

		const invalidCounts = formatDailyThermalSummary(
			{
				date: "2026-12-22",
				order_count: "invalid",
				void_count: "oops",
				return_count: {},
				payment_methods: [{ payment_method_name: "Tunai", order_count: "abc", net_amount: 0 }],
				top_items: [],
				shifts: { shift_count: "NaN", open_count: "bad", closed_count: null },
			},
			makeOutlet(),
		)
		expect(invalidCounts.text).not.toContain("NaN")
		expect(invalidCounts.text).toContain("Total Order")
	})
})

describe("printService.js", () => {
	const originalNavigatorBluetooth = navigator.bluetooth
	const originalCapacitor = window.Capacitor

	beforeEach(() => {
		localStorage.clear()
		vi.useRealTimers()
	})

	afterEach(() => {
		vi.useRealTimers()
		vi.restoreAllMocks()
		Object.defineProperty(navigator, "bluetooth", {
			configurable: true,
			value: originalNavigatorBluetooth,
		})
		window.Capacitor = originalCapacitor
		document.querySelectorAll("iframe, a").forEach((el) => el.remove())
	})

	test("getDevicePrintSettings handles missing, corrupt, and valid localStorage safely", () => {
		expect(getDevicePrintSettings(makeOutlet({ receipt_paper_width: "80mm" }))).toEqual({
			adapter: "browser",
			paper_width: "80mm",
			auto_print_receipt: false,
			auto_print_kitchen_slip: false,
			show_queue_on_slip: true,
		})

		localStorage.setItem(DEVICE_SETTINGS_KEY, "{not-valid-json")
		expect(getDevicePrintSettings(makeOutlet())).toEqual({
			adapter: "browser",
			paper_width: "58mm",
			auto_print_receipt: false,
			auto_print_kitchen_slip: false,
			show_queue_on_slip: true,
		})

		localStorage.setItem(
			DEVICE_SETTINGS_KEY,
			JSON.stringify({
				adapter: "invalid-adapter",
				paper_width: "A4",
				auto_print_receipt: 1,
				auto_print_kitchen_slip: 0,
			}),
		)
		expect(getDevicePrintSettings(makeOutlet())).toEqual({
			adapter: "browser",
			paper_width: "58mm",
			auto_print_receipt: true,
			auto_print_kitchen_slip: false,
			show_queue_on_slip: true,
		})

		localStorage.setItem(
			DEVICE_SETTINGS_KEY,
			JSON.stringify({
				adapter: "rawbt",
				paper_width: "80mm",
				auto_print_receipt: true,
				auto_print_kitchen_slip: true,
				show_queue_on_slip: false,
			}),
		)
		expect(getDevicePrintSettings(makeOutlet())).toEqual({
			adapter: "rawbt",
			paper_width: "80mm",
			auto_print_receipt: true,
			auto_print_kitchen_slip: true,
			show_queue_on_slip: false,
		})
	})

	test("browser adapter prints via hidden srcdoc iframe and cleans up on afterprint", async () => {
		const focusSpy = vi.fn()
		const printSpy = vi.fn()
		const origCreateElement = document.createElement.bind(document)

		vi.spyOn(document, "createElement").mockImplementation((tag) => {
			const el = origCreateElement(tag)
			if (tag.toLowerCase() === "iframe") {
				Object.defineProperty(el, "contentWindow", {
					configurable: true,
					value: {
						focus: focusSpy,
						print: printSpy,
						addEventListener: vi.fn((event, handler) => {
							if (event === "afterprint") {
								el._afterPrint = handler
							}
						}),
					},
				})
			}
			return el
		})

		const formatted = formatCustomerReceipt(makeOrder(), makeOutlet())
		const promise = printDocument(formatted, { adapter: "browser" })
		const iframe = document.querySelector("iframe")
		expect(iframe).not.toBeNull()
		expect(iframe.srcdoc).toContain("OUT-JKT-20261221-0007")

		iframe.dispatchEvent(new Event("load"))
		const result = await promise

		expect(result).toEqual({ ok: true, adapter: "browser" })
		expect(focusSpy).toHaveBeenCalledTimes(1)
		expect(printSpy).toHaveBeenCalledTimes(1)

		iframe._afterPrint()
		expect(document.querySelector("iframe")).toBeNull()

		document.createElement.mockImplementation((tag) => {
			const el = origCreateElement(tag)
			if (tag.toLowerCase() === "iframe") {
				Object.defineProperty(el, "contentWindow", {
					configurable: true,
					value: {
						focus: vi.fn(),
						print: vi.fn(() => {
							throw new Error("Print gagal")
						}),
						addEventListener: vi.fn(),
					},
				})
			}
			return el
		})
		const failingPromise = printDocument(formatted, { adapter: "browser" })
		document.querySelector("iframe").dispatchEvent(new Event("load"))
		await expect(failingPromise).rejects.toThrow("Print gagal")
		expect(document.querySelector("iframe")).toBeNull()

		vi.useFakeTimers()
		document.createElement.mockImplementation((tag) => {
			const el = origCreateElement(tag)
			if (tag.toLowerCase() === "iframe") {
				Object.defineProperty(el, "contentWindow", {
					configurable: true,
					value: {
						focus: vi.fn(),
						print: vi.fn(),
						addEventListener: vi.fn(),
					},
				})
			}
			return el
		})
		const fallbackPromise = printDocument(formatted, { adapter: "browser" })
		document.querySelector("iframe").dispatchEvent(new Event("load"))
		await fallbackPromise
		vi.advanceTimersByTime(1500)
		expect(document.querySelector("iframe")).not.toBeNull()
		vi.advanceTimersByTime(58499)
		expect(document.querySelector("iframe")).not.toBeNull()
		vi.advanceTimersByTime(1)
		expect(document.querySelector("iframe")).toBeNull()
	})

	test("rawbt adapter builds valid rawbt:base64 intent URL matching escposBytes", async () => {
		const formatted = formatCustomerReceipt(makeOrder(), makeOutlet())
		let capturedUrl = ""

		const res = await printDocument(formatted, {
			adapter: "rawbt",
			onRawbtIntent: (url) => {
				capturedUrl = url
			},
		})
		expect(res.ok).toBe(true)
		expect(res.adapter).toBe("rawbt")
		expect(capturedUrl.startsWith("rawbt:base64,")).toBe(true)
		const b64 = capturedUrl.slice("rawbt:base64,".length)
		expect(decodeBase64ToBytes(b64)).toEqual(formatted.escposBytes)

		const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {})
		await printDocument(formatted, { adapter: "rawbt" })
		expect(clickSpy).toHaveBeenCalledTimes(1)
		expect(document.querySelector("a")).toBeNull()

		clickSpy.mockImplementationOnce(() => {
			throw new Error("Intent blocked")
		})
		await expect(printDocument(formatted, { adapter: "rawbt" })).rejects.toThrow("Intent blocked")
		expect(document.querySelector("a")).toBeNull()
	})

	test("web-bluetooth adapter errors when unsupported and writes 100-byte chunks when connected", async () => {
		const formatted = {
			html: "<html></html>",
			text: "test",
			escposBytes: new Uint8Array(250).fill(0x41),
		}

		Object.defineProperty(navigator, "bluetooth", {
			configurable: true,
			value: undefined,
		})
		await expect(
			printDocument(formatted, { adapter: "web-bluetooth" }),
		).rejects.toThrow(/Web Bluetooth/)

		const writes = []
		const disconnect = vi.fn()
		const characteristic = {
			properties: { writeWithoutResponse: true, write: true },
			writeValueWithoutResponse: vi.fn(async (chunk) => {
				writes.push(chunk.length)
			}),
			writeValue: vi.fn(),
		}
		const server = {
			connected: true,
			disconnect,
			getPrimaryService: vi.fn(async () => ({
				getCharacteristics: vi.fn(async () => [characteristic]),
			})),
		}
		Object.defineProperty(navigator, "bluetooth", {
			configurable: true,
			value: {
				requestDevice: vi.fn(async () => ({
					gatt: {
						connect: vi.fn(async () => server),
					},
				})),
			},
		})

		const res = await printDocument(formatted, { adapter: "web-bluetooth" })
		expect(res).toEqual({ ok: true, adapter: "web-bluetooth", chunks: 3 })
		expect(writes).toEqual([100, 100, 50])
		expect(disconnect).toHaveBeenCalledTimes(1)

		let callCount = 0
		const droppingServer = {
			connected: true,
			disconnect: vi.fn(),
			getPrimaryService: vi.fn(async () => ({
				getCharacteristics: vi.fn(async () => [
					{
						properties: { write: true },
						writeValue: vi.fn(async () => {
							callCount += 1
							if (callCount === 1) {
								droppingServer.connected = false
							}
						}),
					},
				]),
			})),
		}
		Object.defineProperty(navigator, "bluetooth", {
			configurable: true,
			value: {
				requestDevice: vi.fn(async () => ({
					gatt: {
						connect: vi.fn(async () => droppingServer),
					},
				})),
			},
		})
		await expect(
			printDocument(formatted, { adapter: "web-bluetooth" }),
		).rejects.toThrow(/terputus/)
		expect(droppingServer.disconnect).toHaveBeenCalledTimes(1)

		// getCharacteristics() throwing on first UUID must continue scanning second UUID.
		const fallbackChar = {
			uuid: "49535343-8841-43f4-a8d4-ecbe34729bb3",
			properties: { write: true },
			writeValue: vi.fn(async () => {}),
		}
		const getPrimaryService = vi.fn(async (uuid) => {
			if (uuid === "000018f0-0000-1000-8000-00805f9b34fb") {
				return {
					getCharacteristics: vi.fn(async () => {
						throw new Error("GATT read failed")
					}),
				}
			}
			return {
				getCharacteristics: vi.fn(async () => [fallbackChar]),
			}
		})
		const retryServer = {
			connected: true,
			disconnect: vi.fn(),
			getPrimaryService,
		}
		Object.defineProperty(navigator, "bluetooth", {
			configurable: true,
			value: {
				requestDevice: vi.fn(async () => ({
					gatt: {
						connect: vi.fn(async () => retryServer),
					},
				})),
			},
		})
		const retryRes = await printDocument(formatted, { adapter: "web-bluetooth" })
		expect(retryRes).toEqual({ ok: true, adapter: "web-bluetooth", chunks: 3 })
		expect(getPrimaryService).toHaveBeenCalledTimes(2)
		expect(fallbackChar.writeValue).toHaveBeenCalledTimes(3)
		expect(retryServer.disconnect).toHaveBeenCalledTimes(1)
	})

	test("native adapters reject when Capacitor plugin missing and succeed when stubbed", async () => {
		const formatted = formatCustomerReceipt(makeOrder(), makeOutlet())
		window.Capacitor = undefined

		for (const adapter of ["imin", "android-bt", "android-usb"]) {
			await expect(printDocument(formatted, { adapter })).rejects.toThrow(
				`Adapter cetak ${adapter} hanya tersedia pada aplikasi Android ROPI POS 2.`,
			)
		}

		const nativePrint = vi.fn(async () => ({ printed: true }))
		window.Capacitor = {
			Plugins: {
				RopiPrinter: {
					print: nativePrint,
				},
			},
		}

		const res = await printShiftClosing(makeShift(), makeOutlet(), { adapter: "imin" })
		expect(res.ok).toBe(true)
		expect(res.adapter).toBe("imin")
		expect(nativePrint).toHaveBeenCalledTimes(1)
		expect(nativePrint.mock.calls[0][0]).toMatchObject({
			adapter: "imin",
			jobType: "shift_closing",
			paperWidth: "58mm",
		})
	})

	test("convenience helpers apply device settings and kitchen queue visibility", async () => {
		const urls = []
		localStorage.setItem(
			DEVICE_SETTINGS_KEY,
			JSON.stringify({
				adapter: "rawbt",
				paper_width: "80mm",
				auto_print_receipt: false,
				auto_print_kitchen_slip: false,
				show_queue_on_slip: false,
			}),
		)

		await printCustomerReceipt(makeOrder(), makeOutlet(), {
			onRawbtIntent: (url) => urls.push(url),
		})
		const customerText = decodeBytes(
			decodeBase64ToBytes(urls[0].slice("rawbt:base64,".length)),
		)
		expect(customerText).toContain("-".repeat(48))

		await printKitchenSlip(makeOrder(), makeOutlet(), {
			onRawbtIntent: (url) => urls.push(url),
		})
		const kitchenHiddenQueue = decodeBytes(
			decodeBase64ToBytes(urls[1].slice("rawbt:base64,".length)),
		)
		expect(kitchenHiddenQueue).not.toContain("NO. ANTRIAN")

		localStorage.clear()
		await printKitchenSlip(makeOrder(), makeOutlet(), {
			adapter: "rawbt",
			onRawbtIntent: (url) => urls.push(url),
		})
		const kitchenDefaultQueue = decodeBytes(
			decodeBase64ToBytes(urls[2].slice("rawbt:base64,".length)),
		)
		expect(kitchenDefaultQueue).toContain("NO. ANTRIAN")
		expect(kitchenDefaultQueue).toContain("007")

		await printKitchenSlip(makeOrder(), makeOutlet(), {
			adapter: "rawbt",
			showQueueOnSlip: false,
			onRawbtIntent: (url) => urls.push(url),
		})
		const kitchenOverrideHidden = decodeBytes(
			decodeBase64ToBytes(urls[3].slice("rawbt:base64,".length)),
		)
		expect(kitchenOverrideHidden).not.toContain("NO. ANTRIAN")

		const nativePrint = vi.fn(async () => ({ printed: true }))
		window.Capacitor = {
			Plugins: {
				RopiPrinter: {
					print: nativePrint,
				},
			},
		}
		const dailyRes = await printDailyThermalSummary(
			{ date: "2026-12-21", order_count: 3, net_profit: 50000, payment_methods: [], top_items: [], shifts: {} },
			makeOutlet({ receipt_paper_width: "80mm" }),
			{ adapter: "imin" },
		)
		expect(dailyRes.ok).toBe(true)
		expect(nativePrint).toHaveBeenCalledTimes(1)
		expect(nativePrint.mock.calls[0][0]).toMatchObject({
			adapter: "imin",
			jobType: "daily_thermal_summary",
			paperWidth: "80mm",
		})

		const pnlFormatted = formatProfitLossReport(
			{
				outlet_name: "Aceh (FRC)",
				date_from: "2026-12-01",
				date_to: "2026-12-29",
				pnl: {
					order_count: 15,
					gross_sales: 500000,
					total_discounts: 20000,
					total_returns: 10000,
					net_sales_excl_tax: 470000,
					total_hpp: 200000,
					gross_profit: 270000,
					gross_margin_pct: 57.4,
					total_expenses: 50000,
					net_profit: 220000,
					net_margin_pct: 46.8,
					expense_breakdown: [{ category_name: "Listrik", total_amount: 50000 }],
				},
			},
			makeOutlet(),
		)
		expect(pnlFormatted.text).toContain("LAPORAN LABA RUGI")
		expect(pnlFormatted.text).toContain("2026-12-01 s/d 2026-12-29")
		expect(pnlFormatted.text).toContain("LABA BERSIH")
		expect(pnlFormatted.escposBytes.length).toBeGreaterThan(20)

		const shiftFormatted = formatShiftHistoryReport(
			{
				outlet_name: "Aceh (FRC)",
				date_from: "2026-12-20",
				date_to: "2026-12-29",
				summary: { shift_count: 2, closed_count: 1, open_count: 1, total_orders: 10, total_net_sales: 300000, total_opening_cash: 200000, total_cash_difference: -5000, diff_shift_count: 1 },
				payment_breakdown: [{ payment_method_name: "Tunai", net_amount: 300000 }],
				shifts: [{ shift_label: "Shift 1", status: "Closed", cashier_name: "Siti", opened_at: "2026-12-29 08:00:00", total_net_sales: 300000, opening_cash: 100000, cash_difference: -5000 }],
			},
			makeOutlet(),
		)
		expect(shiftFormatted.text).toContain("RIWAYAT SHIFT")
		expect(shiftFormatted.text).toContain("Shift 1")
		expect(shiftFormatted.escposBytes.length).toBeGreaterThan(20)

		const stockFormatted = formatStockReport(
			{
				outlet_name: "Aceh (FRC)",
				summary: { total_tracked_products: 2, order_today_count: 1, order_within_3d_count: 1, stockout_within_7d_count: 2, out_count: 1 },
				items: [{ product_name: "Ropi Coklat", current_stock: 0, unit_name: "Pcs", status: "out", days_of_stock: 0 }],
			},
			makeOutlet(),
			{ lookbackDays: 7 },
		)
		expect(stockFormatted.text).toContain("LAPORAN STOK")
		expect(stockFormatted.text).toContain("Ropi Coklat")
		expect(stockFormatted.escposBytes.length).toBeGreaterThan(20)

		const pnlRes = await printProfitLossReport({ pnl: {} }, makeOutlet(), { adapter: "imin" })
		const shiftRes = await printShiftHistoryReport({ summary: {}, shifts: [] }, makeOutlet(), { adapter: "imin" })
		const stockRes = await printStockReport({ summary: {}, items: [] }, makeOutlet(), { adapter: "imin" })
		expect(pnlRes.ok).toBe(true)
		expect(shiftRes.ok).toBe(true)
		expect(stockRes.ok).toBe(true)
	})
})
