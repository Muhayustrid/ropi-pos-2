import { describe, expect, test } from "vitest"
import { mount } from "@vue/test-utils"
import ErpFilterPopover from "@/components/ui/ErpFilterPopover.vue"
import PeriodBar from "@/components/ui/PeriodBar.vue"
import { applyErpFilters, getOperatorsForField } from "@/utils/erpFilters"
import { dateRangeOverlaps, resolvePresetRange } from "@/utils/periodPresets"

describe("periodPresets utilities", () => {
	const fixedNow = new Date(2026, 11, 22, 10, 0, 0)

	test("resolves today, 7d, 30d, monthly, and custom ranges accurately", () => {
		expect(resolvePresetRange("today", { now: fixedNow })).toEqual({
			dateFrom: "2026-12-22",
			dateTo: "2026-12-22",
		})
		expect(resolvePresetRange("7d", { now: fixedNow })).toEqual({
			dateFrom: "2026-12-16",
			dateTo: "2026-12-22",
		})
		expect(resolvePresetRange("30d", { now: fixedNow })).toEqual({
			dateFrom: "2026-11-23",
			dateTo: "2026-12-22",
		})
		expect(resolvePresetRange("monthly", { month: "2026-02", now: fixedNow })).toEqual({
			dateFrom: "2026-02-01",
			dateTo: "2026-02-28",
		})
		expect(
			resolvePresetRange("custom", {
				customFrom: "2026-12-01",
				customTo: "2026-12-10",
				now: fixedNow,
			}),
		).toEqual({
			dateFrom: "2026-12-01",
			dateTo: "2026-12-10",
		})
	})

	test("evaluates dateRangeOverlaps for evergreen, open-ended, overlapping, and out-of-range windows", () => {
		expect(dateRangeOverlaps(null, null, "2026-12-01", "2026-12-22")).toBe(true)
		expect(dateRangeOverlaps("2026-12-05", null, "2026-12-01", "2026-12-22")).toBe(true)
		expect(dateRangeOverlaps("2026-12-25", null, "2026-12-01", "2026-12-22")).toBe(false)
		expect(dateRangeOverlaps(null, "2026-11-30", "2026-12-01", "2026-12-22")).toBe(false)
		expect(dateRangeOverlaps("2026-11-20", "2026-12-02", "2026-12-01", "2026-12-22")).toBe(true)
		expect(dateRangeOverlaps("2026-11-01", "2026-11-15", "2026-12-01", "2026-12-22")).toBe(false)
	})
})

describe("erpFilters utilities", () => {
	const fields = [
		{ key: "status", label: "Status", type: "select" },
		{ key: "customer", label: "Pelanggan", type: "text" },
		{ key: "total", label: "Total", type: "number" },
	]
	const rows = [
		{ id: 1, status: "Paid", customer: "Budi Santoso", total: 25000 },
		{ id: 2, status: "Voided", customer: "Walk-in Customer", total: 10000 },
		{ id: 3, status: "Paid", customer: "Siti Aminah", total: "75000" },
	]

	test("returns operators per field type and evaluates conditions ignoring incomplete rows", () => {
		expect(getOperatorsForField(fields[0]).map((o) => o.value)).toEqual(["=", "!="])
		expect(getOperatorsForField(fields[1]).map((o) => o.value)).toEqual(["like", "=", "!="])
		expect(getOperatorsForField(fields[2]).map((o) => o.value)).toEqual([">=", "<=", "=", "!="])

		// Incomplete row (empty value) is ignored.
		expect(
			applyErpFilters(
				rows,
				[{ field: "status", operator: "=", value: "" }],
				fields,
			),
		).toHaveLength(3)

		expect(
			applyErpFilters(
				rows,
				[
					{ field: "status", operator: "=", value: "Paid" },
					{ field: "total", operator: ">=", value: "50000" },
				],
				fields,
			).map((r) => r.id),
		).toEqual([3])

		expect(
			applyErpFilters(
				rows,
				[{ field: "customer", operator: "like", value: "budi" }],
				fields,
			).map((r) => r.id),
		).toEqual([1])

		expect(
			applyErpFilters(
				rows,
				[{ field: "status", operator: "!=", value: "Voided" }],
				fields,
			).map((r) => r.id),
		).toEqual([1, 3])
	})
})

describe("PeriodBar & ErpFilterPopover components", () => {
	test("PeriodBar switches presets and emits updated range", async () => {
		const wrapper = mount(PeriodBar, {
			props: {
				preset: "30d",
				dateFrom: "2026-11-23",
				dateTo: "2026-12-22",
			},
		})
		expect(wrapper.find('[data-period-preset="30d"]').classes()).toContain("is-active")

		await wrapper.find('[data-period-preset="today"]').trigger("click")
		const changeEvents = wrapper.emitted("change")
		expect(changeEvents).toHaveLength(1)
		expect(changeEvents[0][0].preset).toBe("today")
		expect(changeEvents[0][0].dateFrom).toBe(changeEvents[0][0].dateTo)
	})

	test("ErpFilterPopover adds conditions, applies them with badge count, and clears all", async () => {
		const fields = [
			{
				key: "status",
				label: "Status",
				type: "select",
				options: [
					{ value: "Paid", label: "Lunas" },
					{ value: "Voided", label: "Void" },
				],
			},
			{ key: "total", label: "Total", type: "number" },
		]
		const wrapper = mount(ErpFilterPopover, {
			props: {
				search: "",
				conditions: [],
				fields,
				placeholder: "Cari transaksi...",
			},
		})

		await wrapper.find("[data-erp-filter-toggle]").trigger("click")
		expect(wrapper.find("[data-erp-filter-popover]").exists()).toBe(true)

		// Opening with 0 conditions seeds 1 editable row automatically.
		expect(wrapper.findAll("[data-erp-filter-row]")).toHaveLength(1)
		await wrapper.find("[data-erp-filter-field='0']").setValue("status")
		await wrapper.find("[data-erp-filter-op='0']").setValue("=")
		await wrapper.find("[data-erp-filter-val='0']").setValue("Paid")

		await wrapper.find("[data-erp-filter-add]").trigger("click")
		expect(wrapper.findAll("[data-erp-filter-row]")).toHaveLength(2)
		await wrapper.find("[data-erp-filter-field='1']").setValue("total")
		await wrapper.find("[data-erp-filter-op='1']").setValue(">=")
		await wrapper.find("[data-erp-filter-val='1']").setValue("20000")

		await wrapper.find("[data-erp-filter-apply]").trigger("click")
		const applied = wrapper.emitted("update:conditions")
		expect(applied).toBeTruthy()
		expect(applied[applied.length - 1][0]).toEqual([
			{ field: "status", operator: "=", value: "Paid" },
			{ field: "total", operator: ">=", value: "20000" },
		])

		// Update prop to reflect parent state and verify badge + clear-all.
		await wrapper.setProps({ conditions: applied[applied.length - 1][0] })
		expect(wrapper.find("[data-erp-filter-badge]").text()).toBe("2")

		await wrapper.find("[data-erp-filter-toggle]").trigger("click")
		await wrapper.find("[data-erp-filter-clear]").trigger("click")
		const afterClear = wrapper.emitted("update:conditions")
		expect(afterClear[afterClear.length - 1][0]).toEqual([])
	})
})
