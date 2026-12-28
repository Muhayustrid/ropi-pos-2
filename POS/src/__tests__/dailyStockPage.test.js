import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import DailyStockPage from "@/pages/DailyStockPage.vue"
import { useAuthStore } from "@/stores/auth"

function jsonResponse(payload, status = 200) {
	return new Response(JSON.stringify(payload), {
		status,
		headers: { "Content-Type": "application/json" },
	})
}

function makeDailyStockPayload({ canToggle = true, items, recentUpdates = [] } = {}) {
	return {
		items: items ?? [
			{
				name: "PROD-ROTI",
				product_name: "Roti Coklat",
				sku: "RC-01",
				barcode: "",
				category: "CAT-ROTI",
				category_name: "Roti",
				unit: "UNIT-PCS",
				unit_name: "Pcs",
				track_stock: 1,
				current_stock: 5,
				image: "",
			},
			{
				name: "PROD-KEJU",
				product_name: "Roti Keju",
				sku: "RK-01",
				barcode: "",
				category: "CAT-ROTI",
				category_name: "Roti",
				unit: "UNIT-PCS",
				unit_name: "Pcs",
				track_stock: 1,
				current_stock: 0,
				image: "",
			},
			{
				name: "PROD-KOPI",
				product_name: "Es Kopi Susu",
				sku: "EK-01",
				barcode: "",
				category: "CAT-MINUM",
				category_name: "Minuman",
				unit: "UNIT-CUP",
				unit_name: "Cup",
				track_stock: 0,
				current_stock: 0,
				image: "",
			},
		],
		categories: [
			{ name: "CAT-ROTI", category_name: "Roti" },
			{ name: "CAT-MINUM", category_name: "Minuman" },
		],
		can_toggle_tracking: canToggle,
		recent_updates: recentUpdates,
	}
}

describe("DailyStockPage", () => {
	let pinia

	beforeEach(() => {
		pinia = createPinia()
		setActivePinia(pinia)
	})

	afterEach(() => {
		vi.unstubAllGlobals()
	})

	test("only allows adding stock (no Set mode), saves with notes, and shows itemized stock input history", async () => {
		const calls = []
		let currentRoti = 5
		let currentKeju = 0
		const historyStore = []

		vi.stubGlobal(
			"fetch",
			vi.fn(async (url, init = {}) => {
				const method = String(url).replace("/api/method/", "")
				const body = init.body ? JSON.parse(init.body) : {}
				calls.push({ method, body })

				if (method === "ropi_pos_2.api.inventory.get_daily_stock_list") {
					return jsonResponse({
						message: makeDailyStockPayload({
							canToggle: false,
							items: [
								{
									name: "PROD-ROTI",
									product_name: "Roti Coklat",
									category: "CAT-ROTI",
									category_name: "Roti",
									unit: "UNIT-PCS",
									unit_name: "Pcs",
									track_stock: 1,
									current_stock: currentRoti,
								},
								{
									name: "PROD-KEJU",
									product_name: "Roti Keju",
									category: "CAT-ROTI",
									category_name: "Roti",
									unit: "UNIT-PCS",
									unit_name: "Pcs",
									track_stock: 1,
									current_stock: currentKeju,
								},
								{
									name: "PROD-KOPI",
									product_name: "Es Kopi Susu",
									category: "CAT-MINUM",
									category_name: "Minuman",
									unit: "UNIT-CUP",
									unit_name: "Cup",
									track_stock: 0,
									current_stock: 0,
								},
							],
						}),
					})
				}
				if (method === "ropi_pos_2.api.inventory.save_daily_stock") {
					const beforeRoti = currentRoti
					const beforeKeju = currentKeju
					currentRoti += 20
					currentKeju += 12
					const entry = {
						name: "SE-1",
						entry_no: "SE-OUT-1-0001",
						entry_type: "Stock In",
						posting_datetime: "2026-12-23 08:15:00",
						reason: "Tambah stok harian",
						notes: body.data.notes,
						created_by: "kasir@outlet.id",
						created_by_name: "Siti",
						item_count: 2,
						total_qty: 32,
						items: [
							{
								product: "PROD-ROTI",
								product_name: "Roti Coklat",
								unit_name: "Pcs",
								qty: 20,
								stock_before: beforeRoti,
								stock_after: currentRoti,
							},
							{
								product: "PROD-KEJU",
								product_name: "Roti Keju",
								unit_name: "Pcs",
								qty: 12,
								stock_before: beforeKeju,
								stock_after: currentKeju,
							},
						],
					}
					historyStore.unshift(entry)
					return jsonResponse({
						message: {
							entry,
							updated_count: 2,
							items: [],
						},
					})
				}
				if (method === "ropi_pos_2.api.inventory.get_daily_stock_history") {
					return jsonResponse({ message: { items: historyStore } })
				}
				return jsonResponse({ message: {} })
			}),
		)

		const auth = useAuthStore()
		auth.activeOutlet = { name: "OUT-1", outlet_name: "Outlet 1", enable_inventory: 0 }
		auth.user = { name: "kasir@outlet.id", role_level: "POS 2 Cashier" }

		const wrapper = mount(DailyStockPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		// No Set Stok Akhir mode, no Manage button for Cashier, only tracked products listed.
		expect(wrapper.find("[data-mode-set]").exists()).toBe(false)
		expect(wrapper.find("[data-open-manage-tracking]").exists()).toBe(false)
		expect(wrapper.find('[data-daily-stock-row="PROD-ROTI"]').exists()).toBe(true)
		expect(wrapper.find('[data-daily-stock-row="PROD-KEJU"]').exists()).toBe(true)
		expect(wrapper.find('[data-daily-stock-row="PROD-KOPI"]').exists()).toBe(false)

		// Tap +10 twice on Roti Coklat -> +20 (preview → 25 Pcs), type 12 on Roti Keju -> preview → 12 Pcs.
		await wrapper.find('[data-quick-add="PROD-ROTI:10"]').trigger("click")
		await wrapper.find('[data-quick-add="PROD-ROTI:10"]').trigger("click")
		await wrapper.find('[data-step-inc="PROD-KEJU"]').trigger("click")
		await wrapper.find('[data-step-dec="PROD-KEJU"]').trigger("click")
		await wrapper.find('[data-stock-input="PROD-KEJU"]').setValue("12")

		expect(wrapper.find('[data-stock-preview="PROD-ROTI"]').text()).toContain("25 Pcs")
		expect(wrapper.find('[data-stock-preview="PROD-KEJU"]').text()).toContain("12 Pcs")
		expect(wrapper.find("[data-sticky-save-bar]").exists()).toBe(true)
		expect(wrapper.find("[data-save-summary]").text()).toContain("2 produk")
		expect(wrapper.find("[data-save-summary]").text()).toContain("+32")

		await wrapper.find("[data-daily-stock-notes]").setValue("Batch pagi")
		await wrapper.find("[data-daily-stock-save]").trigger("click")
		await flushPromises()

		const addSave = calls.find((c) => c.method === "ropi_pos_2.api.inventory.save_daily_stock")
		expect(addSave.body).toEqual({
			outlet: "OUT-1",
			data: {
				mode: "add",
				notes: "Batch pagi",
				items: [
					{ product: "PROD-ROTI", qty: 20 },
					{ product: "PROD-KEJU", qty: 12 },
				],
			},
		})
		expect(wrapper.find('[data-current-stock="PROD-ROTI"]').text()).toContain("25 Pcs")

		// Jump to Riwayat Input via notice shortcut button and verify table summary + right-hand detail drawer.
		await wrapper.find("[data-notice-view-history]").trigger("click")
		await flushPromises()

		const historyCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.inventory.get_daily_stock_history",
		)
		expect(historyCall).toBeTruthy()
		expect(wrapper.find('[data-period-preset="today"]').exists()).toBe(true)
		expect(wrapper.find("[data-history-stat-count]").text()).toContain("1 kali")
		expect(wrapper.find("[data-history-stat-qty]").text()).toContain("+32")

		const rowEl = wrapper.find('[data-history-entry="SE-1"]')
		expect(rowEl.exists()).toBe(true)
		expect(rowEl.text()).toContain("Roti Coklat, Roti Keju")
		expect(rowEl.text()).toContain("+32 Pcs")
		expect(rowEl.text()).toContain("2 produk")
		expect(rowEl.text()).toContain("Siti")
		expect(rowEl.text()).toContain("Batch pagi")

		// Click row to open right-hand SlideOverDrawer with full itemized breakdown.
		await rowEl.trigger("click")
		const drawer = wrapper.find("[data-history-detail-drawer]")
		expect(drawer.exists()).toBe(true)
		expect(drawer.classes()).toContain("slide-drawer-backdrop")
		expect(drawer.text()).toContain("Siti")
		expect(drawer.text()).toContain("Batch pagi")
		expect(drawer.text()).toContain("SE-OUT-1-0001")
		expect(drawer.find('[data-history-item="PROD-ROTI"]').text()).toContain("Roti Coklat")
		expect(drawer.find('[data-history-item="PROD-ROTI"]').text()).toContain("+20 Pcs")
		expect(drawer.find('[data-history-item="PROD-ROTI"]').text()).toContain("25 Pcs")
		expect(drawer.find('[data-history-item="PROD-KEJU"]').text()).toContain("+12 Pcs")

		// Switching period preset reloads history with the new date range and closes drawer.
		await wrapper.find('[data-period-preset="today"]').trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-history-detail-drawer]").exists()).toBe(false)
		const historyCalls = calls.filter(
			(c) => c.method === "ropi_pos_2.api.inventory.get_daily_stock_history",
		)
		expect(historyCalls.length).toBeGreaterThanOrEqual(2)
		expect(historyCalls.at(-1).body.date_from).toBe(historyCalls.at(-1).body.date_to)
	})

	test("allows Manager to open tracking sheet and toggle track_stock cleanly", async () => {
		const calls = []
		vi.stubGlobal(
			"fetch",
			vi.fn(async (url, init = {}) => {
				const method = String(url).replace("/api/method/", "")
				const body = init.body ? JSON.parse(init.body) : {}
				calls.push({ method, body })

				if (method === "ropi_pos_2.api.inventory.get_daily_stock_list") {
					return jsonResponse({ message: makeDailyStockPayload({ canToggle: true }) })
				}
				if (method === "ropi_pos_2.api.inventory.toggle_product_track_stock") {
					return jsonResponse({
						message: {
							name: body.product,
							product_name: "Es Kopi Susu",
							track_stock: body.track_stock,
							current_stock: 0,
						},
					})
				}
				return jsonResponse({ message: {} })
			}),
		)

		const auth = useAuthStore()
		auth.activeOutlet = { name: "OUT-1", outlet_name: "Outlet 1", enable_inventory: 0 }
		auth.user = { name: "mgr@outlet.id", role_level: "POS 2 Manager" }

		const wrapper = mount(DailyStockPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find('[data-daily-stock-row="PROD-KOPI"]').exists()).toBe(false)
		await wrapper.find("[data-open-manage-tracking]").trigger("click")
		expect(wrapper.find(".slide-drawer-backdrop [data-manage-tracking-sheet]").exists()).toBe(true)

		const toggleBtn = wrapper.find('[data-toggle-track="PROD-KOPI"]')
		expect(toggleBtn.exists()).toBe(true)
		expect(toggleBtn.attributes("aria-pressed")).toBe("false")

		await toggleBtn.trigger("click")
		await flushPromises()

		const toggleCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.inventory.toggle_product_track_stock",
		)
		expect(toggleCall.body).toEqual({
			outlet: "OUT-1",
			product: "PROD-KOPI",
			track_stock: 1,
		})
		// Newly tracked product now appears directly in Input Stok list.
		expect(wrapper.find('[data-daily-stock-row="PROD-KOPI"]').exists()).toBe(true)
	})

	test("progressively reveals large tracked product lists without mounting all rows at once", async () => {
		const manyItems = Array.from({ length: 75 }, (_, i) => ({
			name: `PROD-${i + 1}`,
			product_name: `Roti Varian ${i + 1}`,
			sku: `RV-${i + 1}`,
			barcode: "",
			category: "CAT-ROTI",
			category_name: "Roti",
			unit: "UNIT-PCS",
			unit_name: "Pcs",
			track_stock: 1,
			current_stock: i,
		}))

		vi.stubGlobal(
			"fetch",
			vi.fn(async () =>
				jsonResponse({
					message: makeDailyStockPayload({ canToggle: false, items: manyItems }),
				}),
			),
		)

		const auth = useAuthStore()
		auth.activeOutlet = { name: "OUT-1", outlet_name: "Outlet 1", enable_inventory: 0 }
		auth.user = { name: "kasir@outlet.id", role_level: "POS 2 Cashier" }

		const wrapper = mount(DailyStockPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.findAll("[data-daily-stock-row]")).toHaveLength(60)
		const showMoreBtn = wrapper.find("[data-daily-stock-show-more]")
		expect(showMoreBtn.exists()).toBe(true)
		expect(showMoreBtn.text()).toContain("15")

		await showMoreBtn.trigger("click")
		expect(wrapper.findAll("[data-daily-stock-row]")).toHaveLength(75)
		expect(wrapper.find("[data-daily-stock-show-more]").exists()).toBe(false)
	})
})
