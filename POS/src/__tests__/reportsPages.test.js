import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { createMemoryHistory } from "vue-router"
import ReportsOutletsPage from "@/pages/ReportsOutletsPage.vue"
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
	}
})

import { callMethod, downloadMethodFile } from "@/api/client"
import { printDailyThermalSummary } from "@/utils/print/printService"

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

	test("loads report, renders KPIs, pure-SVG chart without NaN, notes, and exports XLSX/CSV/thermal/A4", async () => {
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
		expect(wrapper.find("[data-stat-gross-profit]").text()).toContain("53,49%")
		expect(wrapper.find("[data-stat-net-profit]").text()).toContain("Rp 150.000")
		expect(wrapper.find("[data-stat-cashflow]").text()).toContain("Rp 279.500")
		expect(wrapper.text()).toContain("sebelum diskon level order")
		expect(wrapper.text()).toContain("Catatan rekonsiliasi")
		expect(wrapper.text()).toContain("Paket Sarapan")

		const chart = wrapper.find("[data-daily-chart]")
		expect(chart.exists()).toBe(true)
		expect(chart.attributes("role")).toBe("img")
		expect(chart.attributes("aria-label")).toContain("Rp 430.000")
		expect(chart.html()).not.toContain("NaN")

		await wrapper.find("[data-export-xlsx]").trigger("click")
		await flushPromises()
		expect(downloadMethodFile).toHaveBeenCalledWith(
			"ropi_pos_2.api.finance.export_report_xlsx",
			expect.objectContaining({ outlet: "OUT-1", include_expenses: 1 }),
			expect.stringMatching(/^laporan-out-1-.*\.xlsx$/),
		)

		await wrapper.find("[data-export-csv]").trigger("click")
		await flushPromises()
		expect(downloadMethodFile).toHaveBeenCalledWith(
			"ropi_pos_2.api.reports.export_sales_csv",
			expect.objectContaining({ outlet: "OUT-1", include_expenses: 1 }),
			expect.stringMatching(/^laporan-penjualan-out-1-.*\.csv$/),
		)

		await wrapper.find("[data-thermal-date]").setValue("2026-12-20")
		await wrapper.find("[data-print-thermal]").trigger("click")
		await flushPromises()
		expect(callMethod).toHaveBeenCalledWith("ropi_pos_2.api.reports.get_daily_thermal_summary", {
			outlet: "OUT-1",
			date: "2026-12-20",
		})
		expect(printDailyThermalSummary).toHaveBeenCalledWith(
			thermalPayload,
			expect.objectContaining({ name: "OUT-1" }),
		)

		await wrapper.find("[data-print-a4]").trigger("click")
		expect(window.print).toHaveBeenCalledTimes(1)
	})

	test("toggles preset and include_expenses, validates custom dates, and supports roving tablist", async () => {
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

		const wrapper = mount(ReportsSalesPage)
		await flushPromises()

		await wrapper.find('[data-preset="today"]').trigger("click")
		await flushPromises()
		const todayCall = callMethod.mock.calls.at(-1)
		expect(todayCall[1].date_from).toBe(todayCall[1].date_to)

		await wrapper.find("[data-include-expenses]").setValue(false)
		await flushPromises()
		expect(callMethod.mock.calls.at(-1)[1].include_expenses).toBe(0)
		expect(wrapper.find("[data-stat-expenses]").text()).toContain("Dikecualikan")

		const pnlTab = wrapper.find('[data-tab="pnl"]')
		const cfTab = wrapper.find('[data-tab="cashflow"]')
		expect(pnlTab.attributes("aria-selected")).toBe("true")
		expect(pnlTab.attributes("tabindex")).toBe("0")
		expect(cfTab.attributes("tabindex")).toBe("-1")

		await pnlTab.trigger("keydown", { key: "ArrowRight" })
		expect(cfTab.attributes("aria-selected")).toBe("true")
		expect(cfTab.attributes("tabindex")).toBe("0")
		expect(wrapper.text()).toContain("independen dari rentang tanggal laporan")
		expect(wrapper.text()).toContain("Rp 350.000")

		await cfTab.trigger("keydown", { key: "Home" })
		expect(pnlTab.attributes("aria-selected")).toBe("true")

		const callsBeforeInvalid = callMethod.mock.calls.length
		await wrapper.find("[data-date-from]").setValue("2026-12-25")
		await wrapper.find("[data-date-to]").setValue("2026-12-01")
		await wrapper.find("form.date-range-form").trigger("submit")
		await flushPromises()
		expect(callMethod.mock.calls.length).toBe(callsBeforeInvalid)
		expect(wrapper.text()).toContain("lebih awal")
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

	test("renders empty chart state when daily series has zero movement", async () => {
		seedAuth("POS 2 Manager")
		callMethod.mockResolvedValueOnce(
			makeSalesReport({
				daily_series: [
					{ date: "2026-12-20", order_count: 0, net_sales_excl_tax: 0, expenses: 0, net_profit: 0 },
				],
			}),
		)
		const wrapper = mount(ReportsSalesPage)
		await flushPromises()
		expect(wrapper.find("[data-daily-chart]").exists()).toBe(false)
		expect(wrapper.text()).toContain("Belum ada pergerakan harian")
	})

	test("keeps UI synced to loaded report.include_expenses when toggle request fails, formats negative HPP reversal, and guards invalid thermalDate sync", async () => {
		seedAuth("POS 2 Manager")
		const initialThermal = "2026-12-21"
		let calls = 0
		callMethod.mockImplementation(async () => {
			calls += 1
			if (calls === 1) {
				return makeSalesReport({
					date_to: initialThermal,
					include_expenses: 1,
					pnl: { ...makeSalesReport().pnl, total_hpp: -25000, gross_profit: 455000 },
				})
			}
			throw new Error("Koneksi terputus.")
		})

		const wrapper = mount(ReportsSalesPage)
		await flushPromises()
		expect(wrapper.text()).toContain("+Rp 25.000")
		expect(wrapper.find("[data-stat-expenses]").text()).toContain("Mengurangi laba bersih")
		expect(wrapper.find(".swatch-expenses").exists()).toBe(true)

		await wrapper.find("[data-include-expenses]").setValue(false)
		await flushPromises()
		expect(wrapper.text()).toContain("Koneksi terputus.")
		expect(wrapper.find("[data-stat-expenses]").text()).toContain("Mengurangi laba bersih")
		expect(wrapper.find("[data-stat-expenses]").text()).not.toContain("Dikecualikan")
		expect(wrapper.find(".swatch-expenses").exists()).toBe(true)

		const prevThermal = wrapper.find("[data-thermal-date]").element.value
		await wrapper.find("[data-date-from]").setValue("2026-12-30")
		await wrapper.find("[data-date-to]").setValue("2026-12-10")
		await wrapper.find("form.date-range-form").trigger("submit")
		await flushPromises()
		expect(wrapper.find("[data-thermal-date]").element.value).toBe(prevThermal)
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

		await wrapper.find("[data-print-thermal]").trigger("click")
		wrapper.unmount()
		thermalReq.resolve({ outlet: "OUT-1", date: "2026-12-21" })
		await flushPromises()

		expect(printDailyThermalSummary).not.toHaveBeenCalled()
	})
})

describe("ReportsStockPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		callMethod.mockReset()
	})

	afterEach(() => {
		delete window.boot
	})

	test("loads categories and stock report, applies filters, renders badges, and switches roving tabs", async () => {
		seedAuth("POS 2 Manager")
		callMethod.mockImplementation(async (method) => {
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return [{ name: "CAT-1", category_name: "Roti Manis", is_active: 1 }]
			}
			if (method === "ropi_pos_2.api.reports.get_stock_report") {
				return makeStockReport()
			}
			return []
		})

		const wrapper = mount(ReportsStockPage)
		await flushPromises()

		expect(callMethod).toHaveBeenCalledWith("ropi_pos_2.api.catalog.list_categories", {
			outlet: "OUT-1",
			include_inactive: 1,
		})
		expect(callMethod).toHaveBeenCalledWith(
			"ropi_pos_2.api.reports.get_stock_report",
			expect.objectContaining({ outlet: "OUT-1", tracked_only: 1 }),
		)
		expect(wrapper.find("[data-stock-stat-sku]").text()).toContain("3 / 2")
		expect(wrapper.find("[data-stock-stat-value]").text()).toContain("Rp 15.000")
		expect(wrapper.text()).toContain("Stok Menipis")
		expect(wrapper.text()).toContain("Stok Habis")
		expect(wrapper.text()).toContain("Tidak Dilacak")

		await wrapper.find("[data-pn-filter-toggle]").trigger("click")
		await wrapper.find("[data-stock-category]").setValue("CAT-1")
		await wrapper.find("[data-stock-tracked-only]").setValue(false)
		await wrapper.find("[data-stock-date-from]").setValue("2026-12-01")
		await wrapper.find("[data-stock-date-to]").setValue("2026-12-15")
		await wrapper.find("[data-pn-filter-apply]").trigger("click")
		await flushPromises()

		expect(callMethod).toHaveBeenLastCalledWith("ropi_pos_2.api.reports.get_stock_report", {
			outlet: "OUT-1",
			date_from: "2026-12-01",
			date_to: "2026-12-15",
			category: "CAT-1",
			tracked_only: 0,
		})

		const itemsTab = wrapper.find('[data-tab="items"]')
		const catTab = wrapper.find('[data-tab="categories"]')
		const hppTab = wrapper.find('[data-tab="hpp"]')

		await itemsTab.trigger("keydown", { key: "ArrowRight" })
		expect(catTab.attributes("aria-selected")).toBe("true")
		expect(wrapper.text()).toContain("Roti Manis")

		await catTab.trigger("keydown", { key: "ArrowRight" })
		expect(hppTab.attributes("aria-selected")).toBe("true")
		expect(wrapper.text()).toContain("+Rp 1.000")
		expect(wrapper.text()).toContain("Purchase Receipt")
		expect(wrapper.text()).toContain("Kenaikan tepung")

		await hppTab.trigger("keydown", { key: "Home" })
		expect(itemsTab.attributes("aria-selected")).toBe("true")
	})

	test("shows 200-entry capped notice in HPP history tab and resets category on outlet switch", async () => {
		const auth = seedAuth("POS 2 Manager")
		const capped = Array.from({ length: 200 }, (_, i) => ({
			name: `HPP-${i}`,
			product: "PRD-1",
			product_name: "Roti Coklat",
			old_hpp: 4000,
			new_hpp: 4500,
			source: "Manual",
			changed_at: "2026-12-20 09:00:00",
		}))

		callMethod.mockImplementation(async (method, args) => {
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return args.outlet === "OUT-1" ? [{ name: "CAT-1", category_name: "Roti Manis", is_active: 1 }] : []
			}
			return makeStockReport({ outlet: args.outlet, hpp_changes: args.outlet === "OUT-1" ? capped : [] })
		})

		const wrapper = mount(ReportsStockPage)
		await flushPromises()
		expect(wrapper.find("[data-hpp-capped-notice]").exists()).toBe(true)

		await wrapper.find("[data-pn-filter-toggle]").trigger("click")
		await wrapper.find("[data-stock-category]").setValue("CAT-1")

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Dua" }
		await flushPromises()
		const lastStockCall = callMethod.mock.calls.filter(([m]) => m === "ropi_pos_2.api.reports.get_stock_report").at(-1)
		expect(lastStockCall[1].outlet).toBe("OUT-2")
		expect(lastStockCall[1].category).toBeUndefined()
		expect(wrapper.find("[data-hpp-capped-notice]").exists()).toBe(false)
	})

	test("keeps FilterBar open and skips API call when applying an invalid date range", async () => {
		seedAuth("POS 2 Manager")
		callMethod.mockImplementation(async (method) => {
			if (method === "ropi_pos_2.api.catalog.list_categories") return []
			return makeStockReport()
		})

		const wrapper = mount(ReportsStockPage)
		await flushPromises()

		await wrapper.find("[data-pn-filter-toggle]").trigger("click")
		const callsBefore = callMethod.mock.calls.length
		await wrapper.find("[data-stock-date-from]").setValue("2026-12-25")
		await wrapper.find("[data-stock-date-to]").setValue("2026-12-01")
		await wrapper.find("[data-pn-filter-apply]").trigger("click")
		await flushPromises()

		expect(callMethod.mock.calls.length).toBe(callsBefore)
		expect(wrapper.find("[data-pn-filter-toggle]").attributes("aria-expanded")).toBe("true")
		expect(wrapper.text()).toContain("lebih awal")
	})
})

describe("ReportsOutletsPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		callMethod.mockReset()
	})

	afterEach(() => {
		delete window.boot
	})

	test("works without activeOutlet, toggles training/expenses, and switches outlet then navigates home", async () => {
		const auth = seedAuth("POS 2 Admin", { withActiveOutlet: false })
		const router = createAppRouter(createMemoryHistory())
		await router.push("/reports/outlets")
		await router.isReady()

		const switchSpy = vi.spyOn(auth, "switchOutlet").mockResolvedValue({
			active_outlet: { name: "OUT-TRN", outlet_name: "Outlet Latihan" },
		})
		const pushSpy = vi.spyOn(router, "push")

		callMethod.mockImplementation(async (_method, args) => {
			if (args.include_expenses === 0) {
				return makeMultiOutletSummary({
					include_expenses: 0,
					outlets: [
						{
							...makeMultiOutletSummary().outlets[1],
							applied_expenses: 0,
							total_expenses: 50000,
						},
					],
				})
			}
			return makeMultiOutletSummary({ include_training: args.include_training })
		})

		const wrapper = mount(ReportsOutletsPage, {
			global: { plugins: [router] },
		})
		await flushPromises()

		expect(auth.activeOutlet).toBeNull()
		expect(callMethod).toHaveBeenCalledWith(
			"ropi_pos_2.api.reports.get_multi_outlet_summary",
			expect.objectContaining({ include_training: 0, include_expenses: 1 }),
		)
		expect(wrapper.find("[data-outlets-stat-sales]").text()).toContain("Rp 1.500.000")
		expect(wrapper.text()).toContain("TRAINING")

		await wrapper.find("[data-include-training]").setValue(true)
		await flushPromises()
		expect(callMethod.mock.calls.at(-1)[1].include_training).toBe(1)

		await wrapper.find("[data-include-expenses]").setValue(false)
		await flushPromises()
		expect(callMethod.mock.calls.at(-1)[1].include_expenses).toBe(0)
		expect(wrapper.text()).toContain("Aktual: Rp 50.000")

		await wrapper.find('[data-switch-outlet="OUT-TRN"]').trigger("click")
		await flushPromises()
		expect(switchSpy).toHaveBeenCalledWith("OUT-TRN")
		expect(pushSpy).toHaveBeenCalledWith("/")
		await pushSpy.mock.results[0].value
		expect(router.currentRoute.value.path).toBe("/")
	})

	test("shows inline error notice when switchOutlet fails and stays on page", async () => {
		const auth = seedAuth("POS 2 Admin", { withActiveOutlet: true })
		const router = createAppRouter(createMemoryHistory())
		await router.push("/reports/outlets")
		await router.isReady()

		vi.spyOn(auth, "switchOutlet").mockRejectedValue(new Error("Outlet tidak aktif."))
		callMethod.mockResolvedValue(makeMultiOutletSummary())

		const wrapper = mount(ReportsOutletsPage, {
			global: { plugins: [router] },
		})
		await flushPromises()

		await wrapper.find('[data-switch-outlet="OUT-TRN"]').trigger("click")
		await flushPromises()
		expect(wrapper.text()).toContain("Outlet tidak aktif.")
		expect(router.currentRoute.value.path).toBe("/reports/outlets")
		expect(wrapper.find('[data-switch-outlet="OUT-TRN"]').attributes("disabled")).toBeUndefined()
	})

	test("disables switch button for inactive outlets and keeps UI synced to summaryData.include_expenses on failed toggle", async () => {
		seedAuth("POS 2 Admin", { withActiveOutlet: true })
		const router = createAppRouter(createMemoryHistory())
		await router.push("/reports/outlets")
		await router.isReady()

		callMethod
			.mockResolvedValueOnce(
				makeMultiOutletSummary({
					include_expenses: 1,
					outlets: [
						{ ...makeMultiOutletSummary().outlets[0], is_active: 0 },
						{ ...makeMultiOutletSummary().outlets[1], is_active: 1 },
					],
				}),
			)
			.mockRejectedValueOnce(new Error("Gagal memuat ulang."))

		const wrapper = mount(ReportsOutletsPage, {
			global: { plugins: [router] },
		})
		await flushPromises()

		expect(wrapper.find('[data-switch-outlet="OUT-1"]').attributes("disabled")).toBeDefined()
		expect(wrapper.find('[data-switch-outlet="OUT-TRN"]').attributes("disabled")).toBeUndefined()

		await wrapper.find("[data-include-expenses]").setValue(false)
		await flushPromises()
		expect(wrapper.text()).toContain("Gagal memuat ulang.")
		expect(wrapper.find("[data-outlets-stat-net]").text()).not.toContain("Pengeluaran dikecualikan")
		expect(wrapper.text()).not.toContain("Aktual:")
	})
})

describe("Router report route wiring", () => {
	test("contains zero PlaceholderPage routes and resolves all 3 report routes", async () => {
		const loaders = appRoutes.map((r) => r.component?.toString?.() || "")
		expect(loaders.some((src) => src.includes("PlaceholderPage"))).toBe(false)

		const salesRoute = appRoutes.find((r) => r.path === "/reports/sales")
		const stockRoute = appRoutes.find((r) => r.path === "/reports/stock")
		const outletsRoute = appRoutes.find((r) => r.path === "/reports/outlets")
		expect((await salesRoute.component()).default).toBe(ReportsSalesPage)
		expect((await stockRoute.component()).default).toBe(ReportsStockPage)
		expect((await outletsRoute.component()).default).toBe(ReportsOutletsPage)
	})
})
