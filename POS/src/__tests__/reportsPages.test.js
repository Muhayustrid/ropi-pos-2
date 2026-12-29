import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { createMemoryHistory } from "vue-router"
import ReportsProfitLossPage from "@/pages/ReportsProfitLossPage.vue"
import ReportsSalesPage from "@/pages/ReportsSalesPage.vue"
import ReportsStockPage from "@/pages/ReportsStockPage.vue"
import { appRoutes, createAppRouter } from "@/router"
import { useAuthStore } from "@/stores/auth"
import {
	buildDailyChartGeometry,
	computePresetDates,
	formatCompactAxisAmount,
	formatMarginPct,
	isValidIsoDate,
	stockReportStatusMeta,
	validateRequiredDateRange,
} from "@/utils/reportHelpers"

vi.mock("@/api/client", async () => {
	const actual = await vi.importActual("@/api/client")
	return {
		...actual,
		callMethod: vi.fn(),
		downloadMethodFile: vi.fn(async () => ({ filename: "file.csv", size: 100 })),
	}
})

vi.mock("@/utils/print/printService", async () => {
	const actual = await vi.importActual("@/utils/print/printService")
	return {
		...actual,
		printDailyThermalSummary: vi.fn(async () => ({ ok: true, adapter: "browser" })),
		printProfitLossReport: vi.fn(async () => ({ ok: true, adapter: "browser" })),
		printStockReport: vi.fn(async () => ({ ok: true, adapter: "browser" })),
	}
})

import { callMethod, downloadMethodFile } from "@/api/client"
import {
	printDailyThermalSummary,
	printProfitLossReport,
	printStockReport,
} from "@/utils/print/printService"

function deferred() {
	let resolve
	let reject
	const promise = new Promise((res, rej) => {
		resolve = res
		reject = rej
	})
	return { promise, resolve, reject }
}

function seedAuth(roleLevel = "POS 2 Manager", { withActiveOutlet = true } = {}) {
	window.boot = { csrf_token: "test-csrf" }
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: roleLevel === "POS 2 Admin" ? "admin@outlet.id" : "mgr@outlet.id",
			full_name: roleLevel === "POS 2 Admin" ? "Admin Ropi" : "Manajer Satu",
			role_level: roleLevel,
			all_outlets: roleLevel === "POS 2 Admin",
		},
		outlets: [
			{ name: "OUT-1", outlet_name: "Outlet Satu" },
			{ name: "OUT-2", outlet_name: "Outlet Dua" },
		],
		active_outlet: withActiveOutlet ? { name: "OUT-1", outlet_name: "Outlet Satu" } : null,
		active_shift: null,
	})
	return auth
}

function makeSalesReport(overrides = {}) {
	return {
		outlet: "OUT-1",
		outlet_name: "Outlet Satu",
		date_from: "2026-11-22",
		date_to: "2026-12-21",
		include_expenses: 1,
		pnl: {
			order_count: 10,
			void_count: 1,
			return_count: 2,
			gross_sales: 500000,
			total_discounts: 20000,
			total_service_charge: 10000,
			total_tax: 40000,
			total_rounding: -500,
			total_voids: 30000,
			total_returns: 50000,
			net_sales_excl_tax: 430000,
			net_sales_incl_tax: 479500,
			total_hpp: 200000,
			gross_profit: 230000,
			total_expenses: 80000,
			applied_expenses: 80000,
			net_profit: 150000,
			gross_margin_pct: 53.49,
			net_margin_pct: 34.88,
			expense_breakdown: [
				{ category: "EC-1", category_name: "Listrik & Air", count: 2, total_amount: 80000 },
			],
		},
		cashflow: {
			cash_in_by_method: [
				{ payment_method_name: "Tunai", payment_category: "Tunai", order_count: 6, amount: 300000 },
			],
			cash_in_total: 529500,
			returns_by_method: [
				{ payment_method_name: "Tunai", payment_category: "Tunai", order_count: 2, amount: 50000 },
			],
			cash_out_returns: 50000,
			cash_out_purchases: 120000,
			cash_out_expenses: 80000,
			cash_out_total: 250000,
			net_cashflow: 279500,
			total_outstanding_payables: 350000,
		},
		payment_breakdown: [
			{
				payment_method_name: "Tunai",
				payment_category: "Tunai",
				order_count: 6,
				return_count: 2,
				gross_amount: 300000,
				return_amount: 50000,
				net_amount: 250000,
			},
		],
		top_items: [
			{
				is_package: 1,
				item_code: "PKG-1",
				item_name: "Paket Sarapan",
				qty: 5,
				revenue: 250000,
				hpp: 100000,
				gross_profit: 150000,
			},
		],
		category_breakdown: [
			{ category: "CAT-1", category_name: "Roti Manis", qty: 12, revenue: 300000, hpp: 120000, gross_profit: 180000 },
		],
		daily_series: [
			{
				date: "2026-12-19",
				order_count: 4,
				net_sales_excl_tax: 200000,
				expenses: 30000,
				net_profit: 90000,
			},
			{
				date: "2026-12-20",
				order_count: 6,
				net_sales_excl_tax: 230000,
				expenses: 50000,
				net_profit: -15000,
			},
		],
		hourly_series: Array.from({ length: 24 }, (_, hr) => ({
			hour: hr,
			label: `${String(hr).padStart(2, "0")}:00`,
			order_count: hr === 14 ? 6 : hr === 13 ? 4 : 0,
			net_sales_excl_tax: hr === 14 ? 260000 : hr === 13 ? 170000 : 0,
			net_sales_incl_tax: hr === 14 ? 260000 : hr === 13 ? 170000 : 0,
		})),
		category_items: [
			{
				category: "CAT-1",
				category_name: "Paket",
				qty: 5,
				revenue: 250000,
				items: [
					{
						is_package: 1,
						item_code: "PKG-1",
						item_name: "Paket Sarapan",
						qty: 5,
						revenue: 250000,
						components: [{ product: "PRD-1", product_name: "Roti Coklat", qty: 5 }],
					},
				],
			},
		],
		item_sales: [
			{
				is_package: 1,
				item_code: "PKG-1",
				item_name: "Paket Sarapan",
				qty: 5,
				revenue: 250000,
			},
		],
		refund_summary: {
			invoice_count: 1,
			total_amount: 10000,
			items: [{ item_name: "Roti Keju", qty: 1, amount: 10000 }],
		},
		void_summary: {
			invoice_count: 0,
			total_amount: 0,
			items: [],
		},
		...overrides,
	}
}

function makeStockReport(overrides = {}) {
	return {
		outlet: "OUT-1",
		outlet_name: "Outlet Satu",
		date_from: "2026-11-22",
		date_to: "2026-12-21",
		category: null,
		tracked_only: 1,
		summary: {
			sku_count: 3,
			tracked_count: 2,
			low_stock_count: 1,
			out_of_stock_count: 1,
			low_stock_threshold: 5,
			total_qty_on_hand: 3,
			total_qty_in: 20,
			total_qty_out: 17,
			total_stock_value: 15000,
		},
		items: [
			{
				name: "PRD-1",
				product_name: "Roti Coklat",
				sku: "RC-01",
				category: "CAT-1",
				category_name: "Roti Manis",
				unit_name: "Pcs",
				current_stock: 3,
				qty_in: 10,
				qty_out: 7,
				hpp: 5000,
				price: 10000,
				stock_value: 15000,
				track_stock: 1,
				is_out_of_stock: false,
				is_low_stock: true,
			},
			{
				name: "PRD-2",
				product_name: "Roti Keju",
				sku: "RK-01",
				category: "CAT-1",
				category_name: "Roti Manis",
				unit_name: "Pcs",
				current_stock: 0,
				qty_in: 10,
				qty_out: 10,
				hpp: 6000,
				price: 12000,
				stock_value: 0,
				track_stock: 1,
				is_out_of_stock: true,
				is_low_stock: false,
			},
			{
				name: "PRD-3",
				product_name: "Kantong Kertas",
				sku: "",
				category: null,
				category_name: "Tanpa Kategori",
				unit_name: "Pcs",
				current_stock: 0,
				qty_in: 0,
				qty_out: 0,
				hpp: 500,
				price: 1000,
				stock_value: 0,
				track_stock: 0,
				is_out_of_stock: false,
				is_low_stock: false,
			},
		],
		category_valuation: [
			{ category: "CAT-1", category_name: "Roti Manis", product_count: 2, total_qty: 3, total_stock_value: 15000 },
		],
		hpp_changes: [
			{
				name: "HPP-1",
				product: "PRD-1",
				product_name: "Roti Coklat",
				old_hpp: 4000,
				new_hpp: 5000,
				source: "Purchase Receipt",
				reference_doctype: "POS 2 Purchase Receipt",
				reference_name: "PR-001",
				changed_at: "2026-12-20 09:00:00",
				changed_by: "mgr@outlet.id",
				changed_by_name: "Manajer Satu",
				notes: "Kenaikan tepung",
			},
		],
		...overrides,
	}
}

function makeMultiOutletSummary(overrides = {}) {
	return {
		date_from: "2026-11-22",
		date_to: "2026-12-21",
		include_training: 0,
		include_expenses: 1,
		all_outlets: 1,
		totals: {
			outlet_count: 2,
			active_outlet_count: 2,
			order_count: 25,
			net_sales_excl_tax: 1500000,
			total_hpp: 600000,
			gross_profit: 900000,
			applied_expenses: 200000,
			total_expenses: 200000,
			net_profit: 700000,
			gross_margin_pct: 60,
			net_margin_pct: 46.67,
			outstanding_payables: 450000,
			open_shift_count: 2,
		},
		outlets: [
			{
				outlet: "OUT-1",
				outlet_name: "Outlet Satu",
				outlet_code: "OUT-1",
				is_active: 1,
				is_training: 0,
				order_count: 15,
				net_sales_excl_tax: 1000000,
				total_hpp: 400000,
				gross_profit: 600000,
				applied_expenses: 150000,
				total_expenses: 150000,
				net_profit: 450000,
				gross_margin_pct: 60,
				net_margin_pct: 45,
				outstanding_payables: 300000,
				open_shift_count: 1,
			},
			{
				outlet: "OUT-TRN",
				outlet_name: "Outlet Latihan",
				outlet_code: "TRN-1",
				is_active: 1,
				is_training: 1,
				order_count: 10,
				net_sales_excl_tax: 500000,
				total_hpp: 200000,
				gross_profit: 300000,
				applied_expenses: 50000,
				total_expenses: 50000,
				net_profit: 250000,
				gross_margin_pct: 60,
				net_margin_pct: 50,
				outstanding_payables: 150000,
				open_shift_count: 1,
			},
		],
		...overrides,
	}
}

describe("reportHelpers", () => {
	test("computePresetDates handles inclusive spans and month boundaries", () => {
		expect(computePresetDates("today", "2026-03-01")).toEqual({
			dateFrom: "2026-03-01",
			dateTo: "2026-03-01",
		})
		expect(computePresetDates("last7", "2026-03-03")).toEqual({
			dateFrom: "2026-02-25",
			dateTo: "2026-03-03",
		})
		expect(computePresetDates("last30", "2026-01-15")).toEqual({
			dateFrom: "2025-12-17",
			dateTo: "2026-01-15",
		})
		expect(computePresetDates("month", "2026-12-21")).toEqual({
			dateFrom: "2026-12-01",
			dateTo: "2026-12-21",
		})
		expect(computePresetDates("custom", "2026-12-21")).toBeNull()
	})

	test("isValidIsoDate and validateRequiredDateRange reject invalid calendar and reversed dates", () => {
		expect(isValidIsoDate("2026-02-28")).toBe(true)
		expect(isValidIsoDate("2026-02-30")).toBe(false)
		expect(isValidIsoDate("21-12-2026")).toBe(false)
		expect(validateRequiredDateRange("", "2026-12-21")).toBeTruthy()
		expect(validateRequiredDateRange("2026-02-30", "2026-12-21")).toBeTruthy()
		expect(validateRequiredDateRange("2026-12-21", "2026-12-01")).toBeTruthy()
		expect(validateRequiredDateRange("2026-12-01", "2026-12-21")).toBe("")
	})

	test("formatMarginPct and formatCompactAxisAmount handle edge values safely", () => {
		expect(formatMarginPct(53.49)).toBe("53,49%")
		expect(formatMarginPct(-0)).toBe("0%")
		expect(formatMarginPct(-0.0001)).toBe("0%")
		expect(formatMarginPct(NaN)).toBe("0%")
		expect(formatCompactAxisAmount(0)).toBe("Rp 0")
		expect(formatCompactAxisAmount(250000)).toBe("250 rb")
		expect(formatCompactAxisAmount(1500000)).toBe("1,5 jt")
		expect(formatCompactAxisAmount(-2000000000)).toBe("-2 M")
	})

	test("buildDailyChartGeometry produces zero NaN for empty, zero, and negative series", () => {
		const empty = buildDailyChartGeometry([])
		expect(empty.hasData).toBe(false)
		expect(empty.hasNonZero).toBe(false)
		expect(Number.isFinite(empty.zeroY)).toBe(true)

		const zeroSeries = buildDailyChartGeometry([
			{ date: "2026-12-20", net_sales_excl_tax: 0, expenses: 0, net_profit: 0, order_count: 0 },
		])
		expect(zeroSeries.hasData).toBe(true)
		expect(zeroSeries.hasNonZero).toBe(false)
		expect(zeroSeries.bars[0].salesRect.height).toBe(0)

		const negSeries = buildDailyChartGeometry([
			{ date: "2026-12-19", net_sales_excl_tax: 200000, expenses: 50000, net_profit: -40000, order_count: 2 },
			{ date: "2026-12-20", net_sales_excl_tax: -10000, expenses: 0, net_profit: -15000, order_count: 0 },
		])
		expect(negSeries.hasNonZero).toBe(true)
		expect(negSeries.minVal).toBe(-40000)
		expect(negSeries.bars[0].profitRect.y).toBe(negSeries.zeroY)
		expect(negSeries.bars[0].profitRect.height).toBeGreaterThan(0)
		expect(negSeries.bars[0].profitRect.color).toBe("#dc2626")
		expect(negSeries.bars[1].salesRect.y).toBe(negSeries.zeroY)
		for (const bar of negSeries.bars) {
			for (const rect of [bar.salesRect, bar.expenseRect, bar.profitRect]) {
				for (const key of ["x", "y", "width", "height"]) {
					expect(Number.isFinite(rect[key])).toBe(true)
				}
			}
		}

		const noExpenses = buildDailyChartGeometry(
			[{ date: "2026-12-20", net_sales_excl_tax: 100000, expenses: 50000, net_profit: 50000 }],
			{ includeExpenses: false },
		)
		expect(noExpenses.bars[0].expenseRect).toBeNull()

		const longSeries = Array.from({ length: 260 }, (_, idx) => ({
			date: `2026-01-${String((idx % 28) + 1).padStart(2, "0")}`,
			net_sales_excl_tax: 100000 + idx * 100,
			expenses: 20000,
			net_profit: 40000,
			order_count: 1,
		}))
		const wide = buildDailyChartGeometry(longSeries, { includeExpenses: true })
		expect(wide.width).toBeGreaterThan(760)
		for (let i = 0; i < wide.bars.length; i += 1) {
			const bar = wide.bars[i]
			expect(Number((bar.salesRect.x + bar.salesRect.width).toFixed(2))).toBeLessThanOrEqual(bar.expenseRect.x)
			expect(Number((bar.expenseRect.x + bar.expenseRect.width).toFixed(2))).toBeLessThanOrEqual(bar.profitRect.x)
			if (i > 0) {
				const prev = wide.bars[i - 1]
				expect(Number((prev.profitRect.x + prev.profitRect.width).toFixed(2))).toBeLessThanOrEqual(bar.salesRect.x)
			}
		}
	})

	test("stockReportStatusMeta maps tracked/out/low/safe accurately", () => {
		expect(stockReportStatusMeta({ track_stock: 0 }).tone).toBe("gray")
		expect(stockReportStatusMeta({ track_stock: 1, is_out_of_stock: true }).label).toBe("Stok Habis")
		expect(stockReportStatusMeta({ track_stock: 1, is_low_stock: true }).label).toBe("Stok Menipis")
		expect(stockReportStatusMeta({ track_stock: 1, is_out_of_stock: false, is_low_stock: false }).tone).toBe("success")
	})
})

describe("ReportsSalesPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		callMethod.mockReset()
		downloadMethodFile.mockClear()
		printDailyThermalSummary.mockClear()
		vi.spyOn(window, "print").mockImplementation(() => {})
	})

	afterEach(() => {
		vi.restoreAllMocks()
		delete window.boot
	})

	test("loads sales report, renders 4 KPIs, Tren line chart, Jam Sibuk, payment donut + table, category/item/refund cards, and exports", async () => {
		seedAuth("POS 2 Manager")
		const thermalPayload = { outlet: "OUT-1", date: "2026-12-21", net_profit: 100000 }
		callMethod.mockImplementation(async (method) => {
			if (method === "ropi_pos_2.api.reports.get_sales_report") return makeSalesReport()
			if (method === "ropi_pos_2.api.reports.get_daily_thermal_summary") return thermalPayload
			return {}
		})

		const wrapper = mount(ReportsSalesPage)
		await flushPromises()

		expect(callMethod).toHaveBeenCalledWith(
			"ropi_pos_2.api.reports.get_sales_report",
			expect.objectContaining({ outlet: "OUT-1", include_expenses: 1 }),
		)
		expect(wrapper.find("[data-stat-net-sales]").text()).toContain("Rp 430.000")
		expect(wrapper.find("[data-stat-order-count]").text()).toContain("10")
		expect(wrapper.find("[data-stat-avg-order]").text()).toContain("Rp 43.000")
		expect(wrapper.find("[data-stat-returns]").text()).toContain("Rp 50.000")

		expect(wrapper.find("[data-report-line-chart]").exists()).toBe(true)
		expect(wrapper.find("[data-report-bar-chart]").exists()).toBe(true)
		expect(wrapper.text()).toContain("Puncak 14:00 · 6 faktur")
		expect(wrapper.find("[data-report-donut-chart]").exists()).toBe(true)
		expect(wrapper.find("[data-payment-table]").text()).toContain("Tunai")
		expect(wrapper.find("[data-category-sales-card]").text()).toContain("Paket Sarapan")
		expect(wrapper.find("[data-category-sales-card]").text()).toContain("5× Roti Coklat")
		expect(wrapper.find("[data-item-sales-card]").text()).toContain("Total Item")
		expect(wrapper.find("[data-refund-card]").text()).toContain("Roti Keju")
		expect(wrapper.find("[data-canceled-card]").text()).toContain("Tidak ada pembatalan pada periode ini.")

		await wrapper.find("[data-export-menu-toggle]").trigger("click")
		await wrapper.find("[data-export-xlsx]").trigger("click")
		await flushPromises()
		expect(downloadMethodFile).toHaveBeenCalledWith(
			"ropi_pos_2.api.finance.export_report_xlsx",
			expect.objectContaining({ outlet: "OUT-1", include_expenses: 1 }),
			expect.stringMatching(/^laporan-penjualan-OUT-1-.*\.xlsx$/),
		)

		await wrapper.find("[data-export-menu-toggle]").trigger("click")
		await wrapper.find("[data-export-csv]").trigger("click")
		await flushPromises()
		expect(downloadMethodFile).toHaveBeenCalledWith(
			"ropi_pos_2.api.reports.export_sales_csv",
			expect.objectContaining({ outlet: "OUT-1", include_expenses: 1 }),
			expect.stringMatching(/^laporan-penjualan-OUT-1-.*\.csv$/),
		)

		await wrapper.find("[data-export-menu-toggle]").trigger("click")
		expect(wrapper.find("[data-print-thermal]").exists()).toBe(false)
		expect(wrapper.find("[data-print-a4]").exists()).toBe(false)
		await wrapper.find("[data-print-report]").trigger("click")
		await flushPromises()
		expect(callMethod).toHaveBeenCalledWith(
			"ropi_pos_2.api.reports.get_daily_thermal_summary",
			expect.objectContaining({ outlet: "OUT-1", date_from: expect.any(String), date_to: expect.any(String) }),
		)
		expect(printDailyThermalSummary).toHaveBeenCalledWith(
			thermalPayload,
			expect.objectContaining({ name: "OUT-1" }),
		)
	})

	test("switches PeriodBar preset and toggles Tren Penjualan granularity", async () => {
		seedAuth("POS 2 Manager")
		callMethod.mockResolvedValue(makeSalesReport())

		const wrapper = mount(ReportsSalesPage)
		await flushPromises()

		await wrapper.find('[data-period-preset="7d"]').trigger("click")
		await flushPromises()
		const sevenDayCall = callMethod.mock.calls.at(-1)
		expect(sevenDayCall[1].date_from).not.toBe(sevenDayCall[1].date_to)
		expect(wrapper.find('[data-granularity="day"]').classes()).toContain("is-active")

		await wrapper.find('[data-granularity="week"]').trigger("click")
		expect(wrapper.find('[data-granularity="week"]').classes()).toContain("is-active")
	})

	test("ignores stale sales report responses after outlet switch and resets busy state", async () => {
		const auth = seedAuth("POS 2 Manager")
		const out1Req = deferred()
		const out2Req = deferred()

		callMethod.mockImplementation((_method, args) => {
			if (args.outlet === "OUT-1") return out1Req.promise
			return out2Req.promise
		})

		const wrapper = mount(ReportsSalesPage)
		await flushPromises()

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Dua" }
		await flushPromises()

		out2Req.resolve(
			makeSalesReport({
				outlet: "OUT-2",
				outlet_name: "Outlet Dua",
				pnl: { ...makeSalesReport().pnl, net_sales_excl_tax: 999000 },
			}),
		)
		await flushPromises()
		expect(wrapper.find("[data-stat-net-sales]").text()).toContain("Rp 999.000")

		out1Req.resolve(
			makeSalesReport({
				outlet: "OUT-1",
				pnl: { ...makeSalesReport().pnl, net_sales_excl_tax: 111000 },
			}),
		)
		await flushPromises()
		expect(wrapper.find("[data-stat-net-sales]").text()).toContain("Rp 999.000")
	})

	test("renders empty busy-hour chart state when hourly series has zero movement", async () => {
		seedAuth("POS 2 Manager")
		callMethod.mockResolvedValueOnce(
			makeSalesReport({
				hourly_series: Array.from({ length: 24 }, (_, hr) => ({
					hour: hr,
					label: `${String(hr).padStart(2, "0")}:00`,
					order_count: 0,
					net_sales_excl_tax: 0,
				})),
			}),
		)
		const wrapper = mount(ReportsSalesPage)
		await flushPromises()
		expect(wrapper.find("[data-report-bar-chart]").exists()).toBe(false)
		expect(wrapper.text()).toContain("Belum ada data jam sibuk")
	})

	test("does not invoke printDailyThermalSummary after unmount", async () => {
		seedAuth("POS 2 Manager")
		const thermalReq = deferred()
		callMethod.mockImplementation((method) => {
			if (method === "ropi_pos_2.api.reports.get_daily_thermal_summary") {
				return thermalReq.promise
			}
			return Promise.resolve(makeSalesReport())
		})

		const wrapper = mount(ReportsSalesPage)
		await flushPromises()

		await wrapper.find("[data-export-menu-toggle]").trigger("click")
		await wrapper.find("[data-print-report]").trigger("click")
		wrapper.unmount()
		thermalReq.resolve({ outlet: "OUT-1", date: "2026-12-21" })
		await flushPromises()

		expect(printDailyThermalSummary).not.toHaveBeenCalled()
	})
})

describe("ReportsProfitLossPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		callMethod.mockReset()
		downloadMethodFile.mockClear()
	})

	afterEach(() => {
		delete window.boot
	})

	test("renders Penjualan Bersih, HPP, Laba Kotor, Laba Bersih KPIs, grouped bar chart, and multi-column P&L statement", async () => {
		seedAuth("POS 2 Manager")
		callMethod.mockImplementation(async (_method, args) => {
			if (args.include_expenses === 0) {
				return makeSalesReport({
					include_expenses: 0,
					pnl: { ...makeSalesReport().pnl, applied_expenses: 0, net_profit: 230000 },
				})
			}
			return makeSalesReport()
		})

		const wrapper = mount(ReportsProfitLossPage)
		await flushPromises()

		expect(wrapper.find("[data-pnl-kpi-revenue]").text()).toContain("Rp 430.000")
		expect(wrapper.find("[data-pnl-kpi-hpp]").text()).toContain("Rp 200.000")
		expect(wrapper.find("[data-pnl-kpi-gross]").text()).toContain("Rp 230.000")
		expect(wrapper.find("[data-pnl-kpi-net]").text()).toContain("Rp 150.000")
		expect(wrapper.find("[data-report-grouped-bar-chart]").exists()).toBe(true)
		expect(wrapper.find("[data-pnl-statement]").text()).toContain("Listrik & Air")
		expect(wrapper.find("[data-pnl-statement]").text()).toContain("Rp 80.000")

		// Beban Operasional toggle lives inside the Filter popover, not as a separate toolbar button.
		expect(wrapper.find("[data-include-expenses]").exists()).toBe(false)
		await wrapper.find("[data-erp-filter-toggle]").trigger("click")
		await wrapper.find("[data-include-expenses]").setValue(false)
		await flushPromises()
		expect(callMethod.mock.calls.at(-1)[1].include_expenses).toBe(0)
		expect(wrapper.find("[data-pnl-kpi-net]").text()).toContain("Rp 230.000")
		expect(wrapper.find("[data-erp-filter-badge]").text()).toBe("1")

		// Export & Cetak are unified into a single dropdown menu, printing through printService.
		printProfitLossReport.mockClear()
		expect(wrapper.find("[data-export-xlsx]").exists()).toBe(false)
		await wrapper.find("[data-export-menu-toggle]").trigger("click")
		expect(wrapper.find("[data-print-report]").exists()).toBe(true)
		expect(wrapper.find("[data-export-xlsx]").exists()).toBe(true)
		expect(wrapper.find("[data-export-csv]").exists()).toBe(true)
		await wrapper.find("[data-print-report]").trigger("click")
		await flushPromises()
		expect(printProfitLossReport).toHaveBeenCalledTimes(1)
	})
})

describe("ReportsStockPage (Prediksi Stok)", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		callMethod.mockReset()
	})

	afterEach(() => {
		delete window.boot
	})

	function makeStockPrediction(overrides = {}) {
		return {
			outlet: "OUT-1",
			outlet_name: "Outlet Satu",
			date_from: "2026-12-16",
			date_to: "2026-12-22",
			generated_at: "14.15",
			lookback_days: 7,
			target_days: 14,
			lead_time_days: 5,
			summary: {
				total_products: 3,
				out_count: 1,
				critical_count: 1,
				reorder_count: 0,
				safe_count: 1,
				no_sales_count: 0,
				order_today_count: 2,
				overdue_count: 1,
				order_within_3d_count: 0,
				stockout_within_7d_count: 2,
				total_recommended_qty: 28,
				total_estimated_restock_cost: 140000,
			},
			items: [
				{
					name: "PRD-1",
					product_name: "Roti Coklat",
					sku: "RC-01",
					category: "CAT-1",
					category_name: "Roti Manis",
					unit_name: "Pcs",
					hpp: 5000,
					price: 10000,
					current_stock: 0,
					incoming_qty: 120,
					sold_qty: 14,
					avg_daily_sales: 2,
					trend_ratio: 1.4,
					trend_direction: "up",
					days_of_stock: 0,
					days_to_order: -5,
					predicted_stockout_date: "2026-12-22",
					order_by_date: "2026-12-22",
					recommended_restock_qty: 28,
					estimated_restock_cost: 140000,
					status: "out",
				},
			],
			...overrides,
		}
	}

	test("loads stock prediction with runway chart, status donut, velocity badges, and switches lookback/target", async () => {
		seedAuth("POS 2 Manager")
		const router = createAppRouter(createMemoryHistory())
		await router.push("/reports/stock")
		await router.isReady()

		callMethod.mockImplementation(async (method) => {
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return [{ name: "CAT-1", category_name: "Roti Manis", is_active: 1 }]
			}
			if (method === "ropi_pos_2.api.reports.get_stock_prediction") {
				return makeStockPrediction()
			}
			return []
		})

		const wrapper = mount(ReportsStockPage, { global: { plugins: [router] } })
		await flushPromises()

		expect(callMethod).toHaveBeenCalledWith("ropi_pos_2.api.reports.get_stock_prediction", {
			outlet: "OUT-1",
			lookback_days: 7,
			target_days: 14,
			lead_time_days: 5,
		})
		expect(wrapper.find("[data-pred-stat-today]").text()).toContain("2")
		expect(wrapper.find("[data-pred-stat-7d]").text()).toContain("2")
		expect(wrapper.find("[data-stock-runway-chart]").exists()).toBe(true)
		expect(wrapper.find("[data-report-donut-chart]").exists()).toBe(true)
		expect(wrapper.text()).toContain("Roti Coklat")
		expect(wrapper.text()).toContain("+120 dipesan")
		expect(wrapper.text()).toContain("Lonjakan 1,4×")

		await wrapper.find("[data-lookback-select]").setValue("14")
		await flushPromises()
		expect(callMethod).toHaveBeenLastCalledWith("ropi_pos_2.api.reports.get_stock_prediction", {
			outlet: "OUT-1",
			lookback_days: 14,
			target_days: 14,
			lead_time_days: 5,
		})

		await wrapper.find("[data-target-days]").setValue("30")
		await flushPromises()
		expect(callMethod).toHaveBeenLastCalledWith("ropi_pos_2.api.reports.get_stock_prediction", {
			outlet: "OUT-1",
			lookback_days: 14,
			target_days: 30,
			lead_time_days: 5,
		})

		printStockReport.mockClear()
		await wrapper.find("[data-export-menu-toggle]").trigger("click")
		await wrapper.find("[data-print-report]").trigger("click")
		await flushPromises()
		expect(printStockReport).toHaveBeenCalledTimes(1)
	})
})

describe("Router report route wiring", () => {
	test("contains zero PlaceholderPage routes, resolves Penjualan, Laba Rugi, Prediksi Stok, and removes Lintas Outlet", async () => {
		const loaders = appRoutes.map((r) => r.component?.toString?.() || "")
		expect(loaders.some((src) => src.includes("PlaceholderPage"))).toBe(false)

		const salesRoute = appRoutes.find((r) => r.path === "/reports/sales")
		const pnlRoute = appRoutes.find((r) => r.path === "/reports/profit-loss")
		const stockRoute = appRoutes.find((r) => r.path === "/reports/stock")
		const outletsRoute = appRoutes.find((r) => r.path === "/reports/outlets")
		expect((await salesRoute.component()).default).toBe(ReportsSalesPage)
		expect((await pnlRoute.component()).default).toBe(ReportsProfitLossPage)
		expect((await stockRoute.component()).default).toBe(ReportsStockPage)
		expect(outletsRoute).toBeUndefined()
	})
})
