import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { createMemoryHistory, createRouter } from "vue-router"
import InventoryStockPage from "@/pages/InventoryStockPage.vue"
import InventoryLedgerPage from "@/pages/InventoryLedgerPage.vue"
import InventoryEntriesPage from "@/pages/InventoryEntriesPage.vue"
import { useAuthStore } from "@/stores/auth"
import {
	computeWeightedAverageHpp,
	entryTypeMeta,
	formatQuantityWithUnit,
	formatSignedQuantityWithUnit,
	hppSourceMeta,
} from "@/utils/inventoryHelpers"

async function makeTestRouter(initialPath = "/inventory/stock") {
	const router = createRouter({
		history: createMemoryHistory(),
		routes: [
			{ path: "/inventory/stock", name: "InventoryStock", component: { template: "<div />" } },
			{ path: "/inventory/ledger", name: "InventoryLedger", component: { template: "<div />" } },
			{ path: "/inventory/entries", name: "InventoryEntries", component: { template: "<div />" } },
		],
	})
	await router.push(initialPath)
	await router.isReady()
	return router
}

function jsonResponse(body, status = 200) {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json" },
	})
}

function parseMethodFromUrl(url) {
	return String(url).split("/api/method/")[1] || ""
}

async function pickCombobox(wrapper, selector, value) {
	const input = wrapper.find(selector)
	await input.trigger("focus")
	const root = input.element.closest(".ss-root")
	const opt = root.querySelector(`[data-combobox-option="${value}"]`)
	if (!opt) throw new Error(`Combobox option not found: ${value}`)
	opt.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true }))
	await wrapper.vm.$nextTick()
}

function parseJsonBody(options) {
	return JSON.parse(options?.body || "{}")
}

function deferred() {
	let resolve
	let reject
	const promise = new Promise((res, rej) => {
		resolve = res
		reject = rej
	})
	return { promise, resolve, reject }
}

function seedOutlet(outletName = "OUT-1", displayName = "Outlet Satu", extra = {}) {
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: "manager@example.com",
			full_name: "Manajer Uji",
			role_level: "POS 2 Manager",
		},
		outlets: [
			{ name: "OUT-1", outlet_name: "Outlet Satu", allow_negative_stock: 0 },
			{ name: "OUT-2", outlet_name: "Outlet Dua", allow_negative_stock: 1 },
		],
		active_outlet: {
			name: outletName,
			outlet_name: displayName,
			allow_negative_stock: 0,
			...extra,
		},
		csrf_token: "csrf-phase4-t4",
	})
	return auth
}

const SAMPLE_CATEGORIES = [
	{ name: "CAT-1", category_name: "Roti Manis", is_active: 1 },
	{ name: "CAT-2", category_name: "Minuman", is_active: 1 },
]

const SAMPLE_PRODUCTS = [
	{
		name: "PROD-1",
		product_name: "Roti Coklat",
		sku: "RC-01",
		category: "CAT-1",
		unit_name: "Pcs",
		price: 12000,
		hpp: 5000,
		track_stock: 1,
		current_stock: 10,
		is_active: 1,
	},
	{
		name: "PROD-2",
		product_name: "Roti Keju",
		sku: "RK-01",
		category: "CAT-1",
		unit_name: "Pcs",
		price: 14000,
		hpp: 6000,
		track_stock: 1,
		current_stock: 0,
		is_active: 1,
	},
	{
		name: "PROD-3",
		product_name: "Jasa Bungkus",
		sku: "JB-01",
		category: "CAT-2",
		unit_name: "Pcs",
		price: 2000,
		hpp: 0,
		track_stock: 0,
		current_stock: 0,
		is_active: 1,
	},
]

const SAMPLE_BALANCE = {
	items: [
		{
			name: "PROD-1",
			product_name: "Roti Coklat",
			sku: "RC-01",
			barcode: "",
			category: "CAT-1",
			category_name: "Roti Manis",
			unit: "UNIT-1",
			unit_name: "Pcs",
			price: 12000,
			hpp: 5000,
			track_stock: 1,
			current_stock: 10,
			stock_value: 50000,
			is_out_of_stock: false,
			is_low_stock: false,
			is_active: 1,
		},
		{
			name: "PROD-2",
			product_name: "Roti Keju",
			sku: "RK-01",
			barcode: "",
			category: "CAT-1",
			category_name: "Roti Manis",
			unit: "UNIT-1",
			unit_name: "Pcs",
			price: 14000,
			hpp: 6000,
			track_stock: 1,
			current_stock: 3,
			stock_value: 18000,
			is_out_of_stock: false,
			is_low_stock: true,
			is_active: 1,
		},
		{
			name: "PROD-4",
			product_name: "Croissant",
			sku: "CR-01",
			barcode: "",
			category: "CAT-1",
			category_name: "Roti Manis",
			unit: "UNIT-1",
			unit_name: "Pcs",
			price: 18000,
			hpp: 8000,
			track_stock: 1,
			current_stock: 0,
			stock_value: 0,
			is_out_of_stock: true,
			is_low_stock: false,
			is_active: 1,
		},
	],
	summary: {
		tracked_count: 3,
		out_of_stock_count: 1,
		low_stock_count: 1,
		total_stock_value: 68000,
	},
}

describe("InventoryStockPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		seedOutlet()
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.useRealTimers()
		vi.unstubAllGlobals()
	})

	test("loads stock balance with units, no action column, summary cards, and applies filters", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.inventory.get_stock_balance") {
				return jsonResponse({ message: SAMPLE_BALANCE })
			}
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return jsonResponse({ message: SAMPLE_CATEGORIES })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const router = await makeTestRouter("/inventory/stock")
		const wrapper = mount(InventoryStockPage, {
			global: { plugins: [router], stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.text()).toContain("Rp 68.000")
		expect(wrapper.find("[data-stat-tracked]").text()).toContain("3")
		expect(wrapper.find("[data-stat-out]").text()).toContain("1")
		expect(wrapper.find("[data-stat-low]").text()).toContain("1")
		expect(wrapper.text()).toContain("Roti Coklat")
		expect(wrapper.text()).toContain("10 Pcs")
		expect(wrapper.text()).toContain("3 Pcs")
		expect(wrapper.text()).toContain("Aman")
		expect(wrapper.text()).toContain("Rendah")
		expect(wrapper.text()).toContain("Habis")
		expect(wrapper.findAll("th").map((th) => th.text())).not.toContain("Aksi")

		const firstBalanceCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.inventory.get_stock_balance",
		)
		expect(firstBalanceCall.body).toMatchObject({
			outlet: "OUT-1",
			tracked_only: 1,
			low_stock_threshold: 5,
		})

		await wrapper.find("[data-pn-filter-toggle]").trigger("click")
		await wrapper.find("[data-balance-category]").setValue("CAT-1")
		await wrapper.find("[data-balance-tracked-only]").setValue(false)
		await wrapper.find("[data-balance-threshold]").setValue("10")
		await wrapper.find("[data-pn-filter-apply]").trigger("click")
		await flushPromises()

		const filteredCall = calls
			.filter((c) => c.method === "ropi_pos_2.api.inventory.get_stock_balance")
			.at(-1)
		expect(filteredCall.body).toMatchObject({
			outlet: "OUT-1",
			category: "CAT-1",
			tracked_only: 0,
			low_stock_threshold: 10,
		})
	})

	test("clicking a stock row opens detail drawer with HPP history and navigates to Stock Ledger", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.inventory.get_stock_balance") {
				return jsonResponse({ message: SAMPLE_BALANCE })
			}
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return jsonResponse({ message: SAMPLE_CATEGORIES })
			}
			if (method === "ropi_pos_2.api.inventory.get_hpp_history") {
				return jsonResponse({
					message: [
						{
							name: "HPP-1",
							outlet: "OUT-1",
							product: "PROD-1",
							product_name: "Roti Coklat",
							old_hpp: 5000,
							new_hpp: 6500,
							source: "Stock In",
							reference_doctype: "POS 2 Stock Entry",
							reference_name: "SE-001",
							changed_at: "2026-12-21 12:00:00",
							changed_by: "manager@example.com",
							changed_by_name: "Manajer Uji",
							notes: "Kenaikan bahan baku",
						},
					],
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const router = await makeTestRouter("/inventory/stock")
		const wrapper = mount(InventoryStockPage, {
			global: { plugins: [router], stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-stock-row="PROD-1"]').trigger("click")
		await flushPromises()

		const hppCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.inventory.get_hpp_history",
		)
		expect(hppCall.body).toMatchObject({ outlet: "OUT-1", product: "PROD-1" })
		expect(wrapper.find("[data-stock-detail-drawer]").exists()).toBe(true)
		expect(wrapper.text()).toContain("10 Pcs")
		expect(wrapper.text()).toContain("Rp 5.000")
		expect(wrapper.text()).toContain("Rp 6.500")
		expect(wrapper.text()).toContain("+Rp 1.500")
		expect(wrapper.text()).toContain("SE-001")
		expect(wrapper.text()).toContain("Kenaikan bahan baku")

		await wrapper.find("[data-view-ledger]").trigger("click")
		await flushPromises()
		expect(router.currentRoute.value.path).toBe("/inventory/ledger")
		expect(router.currentRoute.value.query.product).toBe("PROD-1")
	})

	test("displays component-backed stock indicator instead of misleading zero raw stock", async () => {
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.inventory.get_stock_balance") {
				return jsonResponse({
					message: {
						items: [
							{
								name: "PROD-DRINK",
								product_name: "Es Coffee Latte",
								sku: "",
								category: null,
								category_name: null,
								unit: "U-CUP",
								unit_name: "Cup",
								price: 18000,
								hpp: 4550,
								track_stock: 1,
								current_stock: 0,
								has_components: 1,
								component_mode: "Auto",
								available_from_components: 20,
								stock_value: 0,
								is_out_of_stock: false,
								is_low_stock: false,
								is_active: 1,
							},
							{
								name: "PROD-BATCH",
								product_name: "Roti Batch",
								sku: "",
								category: null,
								category_name: null,
								unit: "U-PCS",
								unit_name: "Pcs",
								price: 13000,
								hpp: 4100,
								track_stock: 1,
								current_stock: 12,
								has_components: 0,
								component_mode: "Batch",
								available_from_components: null,
								stock_value: 49200,
								is_out_of_stock: false,
								is_low_stock: false,
								is_active: 1,
							},
						],
						summary: {
							tracked_count: 0,
							out_of_stock_count: 0,
							low_stock_count: 0,
							total_stock_value: 0,
						},
					},
				})
			}
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return jsonResponse({ message: [] })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const router = await makeTestRouter("/inventory/stock")
		const wrapper = mount(InventoryStockPage, {
			global: { plugins: [router], stubs: { Teleport: true } },
		})
		await flushPromises()

		const rowText = wrapper.find('[data-stock-row="PROD-DRINK"]').text()
		expect(rowText).toContain("Ikut bahan")
		expect(rowText).toContain("20 Cup")

		const batchText = wrapper.find('[data-stock-row="PROD-BATCH"]').text()
		expect(batchText).toContain("12 Pcs")
		expect(batchText).toContain("Batch")
		expect(batchText).not.toContain("Ikut bahan")
	})

	test("outlet switch clears previous rows and detail drawer synchronously and drops stale responses", async () => {
		const auth = useAuthStore()
		const staleHpp = deferred()
		const out2Balance = deferred()
		let balanceCallCount = 0

		fetch.mockImplementation((url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)

			if (method === "ropi_pos_2.api.inventory.get_stock_balance") {
				balanceCallCount += 1
				if (body.outlet === "OUT-1") {
					return Promise.resolve(jsonResponse({ message: SAMPLE_BALANCE }))
				}
				return out2Balance.promise
			}
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return Promise.resolve(jsonResponse({ message: SAMPLE_CATEGORIES }))
			}
			if (method === "ropi_pos_2.api.inventory.get_hpp_history") {
				return staleHpp.promise
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const router = await makeTestRouter("/inventory/stock")
		const wrapper = mount(InventoryStockPage, {
			global: { plugins: [router], stubs: { Teleport: true } },
		})
		await flushPromises()
		expect(wrapper.text()).toContain("Roti Coklat")

		await wrapper.find('[data-stock-row="PROD-1"]').trigger("click")
		expect(wrapper.find("[data-stock-detail-drawer]").exists()).toBe(true)

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Dua" }
		await wrapper.vm.$nextTick()

		// Cleared synchronously before OUT-2 resolves.
		expect(wrapper.find("[data-stock-detail-drawer]").exists()).toBe(false)
		expect(wrapper.text()).not.toContain("Roti Coklat")
		expect(balanceCallCount).toBe(2)

		staleHpp.resolve(
			jsonResponse({
				message: [
					{
						name: "HPP-STALE",
						product: "PROD-1",
						old_hpp: 1000,
						new_hpp: 9999,
						source: "Manual",
						changed_at: "2026-12-21 12:00:00",
					},
				],
			}),
		)
		await flushPromises()
		expect(wrapper.find("[data-stock-detail-drawer]").exists()).toBe(false)

		out2Balance.resolve(
			jsonResponse({
				message: {
					items: [
						{
							name: "PROD-OUT2",
							product_name: "Donat Outlet Dua",
							sku: "DO-02",
							category: null,
							category_name: null,
							unit: null,
							unit_name: null,
							price: 10000,
							hpp: 4000,
							track_stock: 1,
							current_stock: 20,
							stock_value: 80000,
							is_out_of_stock: false,
							is_low_stock: false,
							is_active: 1,
						},
					],
					summary: {
						tracked_count: 1,
						out_of_stock_count: 0,
						low_stock_count: 0,
						total_stock_value: 80000,
					},
				},
			}),
		)
		await flushPromises()
		expect(wrapper.text()).toContain("Donat Outlet Dua")
		expect(wrapper.text()).not.toContain("Roti Coklat")
	})

	test("search debounce timer is cleared on unmount", async () => {
		vi.useFakeTimers()
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.inventory.get_stock_balance") {
				return jsonResponse({ message: SAMPLE_BALANCE })
			}
			return jsonResponse({ message: [] })
		})

		const router = await makeTestRouter("/inventory/stock")
		const wrapper = mount(InventoryStockPage, {
			global: { plugins: [router], stubs: { Teleport: true } },
		})
		await flushPromises()
		const initialBalanceCalls = fetch.mock.calls.filter(
			([url]) => parseMethodFromUrl(url) === "ropi_pos_2.api.inventory.get_stock_balance",
		).length

		await wrapper.find(".filter-search-input").setValue("coklat")
		wrapper.unmount()
		vi.advanceTimersByTime(500)
		await flushPromises()

		const afterCalls = fetch.mock.calls.filter(
			([url]) => parseMethodFromUrl(url) === "ropi_pos_2.api.inventory.get_stock_balance",
		).length
		expect(afterCalls).toBe(initialBalanceCalls)
	})
})

describe("InventoryLedgerPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		seedOutlet()
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("loads movement summary per product, auto-opens deep-linked product drawer, and filters Stock In / Stock Out", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.inventory.get_stock_movement_summary") {
				return jsonResponse({
					message: {
						items: [
							{
								product: "PROD-1",
								product_name: "Roti Coklat",
								sku: "RC-01",
								category_name: "Roti",
								unit_name: "Pcs",
								current_stock: 8,
								hpp: 5000,
								qty_in: 10,
								qty_out: 2,
								net_change: 8,
								in_count: 1,
								out_count: 1,
								movement_count: 2,
								last_posting_datetime: "2026-12-21 11:00:00",
							},
						],
						summary: {
							product_count: 1,
							total_qty_in: 10,
							total_qty_out: 2,
							total_movements: 2,
						},
					},
				})
			}
			if (method === "ropi_pos_2.api.inventory.get_stock_ledger") {
				return jsonResponse({
					message: [
						{
							name: "LED-2",
							outlet: "OUT-1",
							product: "PROD-1",
							product_name: "Roti Coklat",
							unit_name: "Pcs",
							posting_datetime: "2026-12-21 11:00:00",
							voucher_type: "POS 2 Order",
							voucher_no: "ORD-001",
							qty_change: -2,
							balance_after: 8,
							unit_cost: 5000,
							hpp_after: 5000,
							notes: "",
							created_by: "kasir@example.com",
							created_by_name: "Kasir Uji",
						},
						{
							name: "LED-1",
							outlet: "OUT-1",
							product: "PROD-1",
							product_name: "Roti Coklat",
							unit_name: "Pcs",
							posting_datetime: "2026-12-21 10:00:00",
							voucher_type: "POS 2 Stock Entry",
							voucher_no: "SE-OUT1-20261221-001",
							qty_change: 10,
							balance_after: 10,
							unit_cost: 5000,
							hpp_after: 5000,
							notes: "Stok awal",
							created_by: "manager@example.com",
							created_by_name: "Manajer Uji",
						},
					],
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const router = await makeTestRouter("/inventory/ledger?product=PROD-1")
		const wrapper = mount(InventoryLedgerPage, {
			global: { plugins: [router], stubs: { Teleport: true } },
		})
		await flushPromises()

		const summaryCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.inventory.get_stock_movement_summary",
		)
		expect(summaryCall.body).toMatchObject({ outlet: "OUT-1", product: "PROD-1" })
		const headers = wrapper.findAll("th").map((th) => th.text())
		expect(headers).not.toContain("Aksi")
		expect(headers).toContain("Stok Saat Ini")
		expect(headers).toContain("Masuk")
		expect(headers).toContain("Keluar")
		expect(headers).toContain("Harga Jual")
		expect(headers).toContain("Nilai Stok")
		expect(headers).toContain("Status")
		expect(wrapper.text()).not.toContain("reports.stockCol")
		expect(wrapper.text()).not.toContain("inventory.statusInStock")
		expect(wrapper.find('[data-movement-row="PROD-1"]').exists()).toBe(true)

		// Auto-opened floating Stock Card modal (no date inputs, no Aktivitas, no In/Out filter tabs).
		expect(wrapper.find("[data-ledger-detail-drawer]").exists()).toBe(true)
		expect(wrapper.find("[data-ledger-detail-drawer]").classes()).not.toContain("is-fullscreen")
		expect(wrapper.find("[data-modal-date-from]").exists()).toBe(false)
		expect(wrapper.find("[data-activity-section]").exists()).toBe(false)
		expect(wrapper.find("[data-movement-direction-filter]").exists()).toBe(false)
		expect(wrapper.find("[data-movement-summary-cards]").exists()).toBe(true)
		expect(wrapper.find("[data-stock-cards-table]").exists()).toBe(true)
		await wrapper.find("[data-toggle-inventory-info]").trigger("click")
		expect(wrapper.find("[data-ledger-detail-drawer]").text()).toContain("RC-01")
		expect(wrapper.findAll("[data-movement-item]")).toHaveLength(2)
		expect(wrapper.find("[data-ledger-detail-drawer]").text()).toContain("SE-OUT1-20261221-001")
		expect(wrapper.find("[data-ledger-detail-drawer]").text()).toContain("ORD-001")
		expect(wrapper.find("[data-ledger-detail-drawer]").text()).toContain("Stok awal")

		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
		await flushPromises()
		expect(wrapper.find("[data-ledger-detail-drawer]").exists()).toBe(false)

		// Clicking a product row re-opens the movement drawer.
		await wrapper.find('[data-movement-row="PROD-1"]').trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-ledger-detail-drawer]").exists()).toBe(true)
		wrapper.unmount()
	})

	test("clears deep-linked product filter when clicking all-products button", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.inventory.get_stock_movement_summary") {
				return jsonResponse({ message: { items: [], summary: {} } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const router = await makeTestRouter("/inventory/ledger?product=PROD-4")
		const wrapper = mount(InventoryLedgerPage, {
			global: { plugins: [router], stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find("[data-clear-product-filter]").exists()).toBe(true)
		await wrapper.find("[data-clear-product-filter]").trigger("click")
		await flushPromises()
		expect(calls.at(-1).body).toEqual({ outlet: "OUT-1" })
		wrapper.unmount()
	})

	test("unit quantity formatters append unit only when present", () => {
		expect(formatQuantityWithUnit(10, "Pcs")).toBe("10 Pcs")
		expect(formatQuantityWithUnit(10, "")).toBe("10")
		expect(formatSignedQuantityWithUnit(5, "Box")).toBe("+5 Box")
		expect(formatSignedQuantityWithUnit(-2, "Pcs")).toBe("-2 Pcs")
	})
})

describe("InventoryEntriesPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		seedOutlet("OUT-1", "Outlet Satu", { allow_negative_stock: 0 })
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	const SAMPLE_ENTRIES = [
		{
			name: "SE-1",
			entry_no: "SE-OUT1-20261221-001",
			outlet: "OUT-1",
			entry_type: "Stock In",
			posting_datetime: "2026-12-21 09:00:00",
			reason: "Stok awal",
			notes: "Batch pagi",
			status: "Posted",
			total_amount: 50000,
			created_by: "manager@example.com",
			created_by_name: "Manajer Uji",
			item_count: 1,
		},
	]

	test("loads entries and opens detail dialog via get_stock_entry", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.inventory.list_stock_entries") {
				return jsonResponse({ message: SAMPLE_ENTRIES })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.inventory.get_stock_entry") {
				return jsonResponse({
					message: {
						...SAMPLE_ENTRIES[0],
						items: [
							{
								name: "SEI-1",
								product: "PROD-1",
								product_name: "Roti Coklat",
								unit_name: "Pcs",
								qty: 10,
								system_qty: 0,
								actual_qty: 0,
								unit_cost: 5000,
								total_cost: 50000,
							},
						],
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(InventoryEntriesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.text()).toContain("SE-OUT1-20261221-001")
		expect(wrapper.text()).toContain("Rp 50.000")

		const productsCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.catalog.list_products",
		)
		expect(productsCall.body).toMatchObject({
			outlet: "OUT-1",
			include_inactive: 0,
		})

		expect(wrapper.findAll("th").map((th) => th.text())).not.toContain("Aksi")

		await wrapper.find('[data-entry-row="SE-1"]').trigger("click")
		await flushPromises()

		const detailCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.inventory.get_stock_entry",
		)
		expect(detailCall.body).toEqual({ outlet: "OUT-1", name: "SE-1" })
		expect(wrapper.find("[data-entry-detail-drawer]").exists()).toBe(true)
		expect(wrapper.find("[data-activity-section]").text()).toContain("Manajer Uji")
		expect(wrapper.text()).toContain("Batch pagi")
		expect(wrapper.text()).toContain("Roti Coklat")
		expect(wrapper.text()).toContain("10 Pcs")
	})

	test("Stock In previews weighted-average HPP and submits clean numeric payload", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.inventory.list_stock_entries") {
				return jsonResponse({ message: SAMPLE_ENTRIES })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.inventory.create_stock_entry") {
				return jsonResponse({ message: { name: "SE-2", entry_no: "SE-002" } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(InventoryEntriesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-entry]").trigger("click")
		expect(wrapper.find("[data-entry-sheet]").exists()).toBe(true)
		expect(wrapper.find("[data-entry-notes]").exists()).toBe(false)
		// Deleting the last remaining row is allowed and shows empty hint.
		expect(wrapper.find('[data-remove-row="0"]').attributes("disabled")).toBeUndefined()
		await wrapper.find('[data-remove-row="0"]').trigger("click")
		expect(wrapper.find("[data-empty-items-hint]").exists()).toBe(true)
		await wrapper.find("[data-add-row]").trigger("click")
		expect(wrapper.find('[data-row-unit="0"]').text()).toBe("-")
		const productSelect = wrapper.find('[data-row-product="0"]')
		await productSelect.trigger("focus")
		const optionText = productSelect.element.closest(".ss-root").textContent || ""
		// Only tracked products appear in dropdown.
		expect(optionText).toContain("Roti Coklat")
		expect(optionText).not.toContain("Jasa Bungkus")

		await pickCombobox(wrapper, '[data-row-product="0"]', "PROD-1")
		expect(wrapper.find('[data-row-unit="0"]').text()).toBe("Pcs")
		// Product HPP (5000) is prefilled.
		await wrapper.find('[data-row-qty="0"]').setValue("10")
		await wrapper.find('[data-row-unit-cost="0"]').setValue("8000")
		// oldStock=10, oldHpp=5000, qty=10, unitCost=8000 => weighted avg HPP = 6500, total = 80000
		expect(wrapper.find('[data-row-hpp-preview="0"]').text()).toContain("Rp 6.500")
		expect(wrapper.find('[data-row-line-total="0"]').text()).toContain("Rp 80.000")

		await wrapper.find("[data-entry-reason]").setValue("Restok manual")
		await wrapper.find("[data-entry-form]").trigger("submit")
		await flushPromises()

		const createCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.inventory.create_stock_entry",
		)
		expect(createCall.body).toEqual({
			outlet: "OUT-1",
			data: {
				entry_type: "Stock In",
				reason: "Restok manual",
				notes: "",
				items: [{ product: "PROD-1", qty: 10, unit_cost: 8000 }],
			},
		})
	})

	test("Stock Out warns inline when qty exceeds stock and negative stock is disallowed", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.inventory.list_stock_entries") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.inventory.create_stock_entry") {
				return jsonResponse({ message: { name: "SE-3", entry_no: "SE-003" } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(InventoryEntriesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-entry]").trigger("click")
		await wrapper.find("[data-entry-type]").setValue("Stock Out")
		await pickCombobox(wrapper, '[data-row-product="0"]', "PROD-1")
		expect(wrapper.find('[data-row-unit="0"]').text()).toBe("Pcs")
		await wrapper.find('[data-row-qty="0"]').setValue("15")

		expect(wrapper.find('[data-row-negative-warning="0"]').exists()).toBe(true)

		await wrapper.find("[data-entry-form]").trigger("submit")
		await flushPromises()

		const createCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.inventory.create_stock_entry",
		)
		expect(createCall.body).toEqual({
			outlet: "OUT-1",
			data: {
				entry_type: "Stock Out",
				reason: "",
				notes: "",
				items: [{ product: "PROD-1", qty: 15 }],
			},
		})
	})

	test("Adjustment displays signed delta, blocks duplicate products, and submits actual_qty", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.inventory.list_stock_entries") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.inventory.create_stock_entry") {
				return jsonResponse({ message: { name: "SE-4", entry_no: "SE-004" } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(InventoryEntriesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-entry]").trigger("click")
		await wrapper.find("[data-entry-type]").setValue("Adjustment")
		await pickCombobox(wrapper, '[data-row-product="0"]', "PROD-1")
		expect(wrapper.find('[data-row-unit="0"]').text()).toBe("Pcs")
		await wrapper.find('[data-row-actual-qty="0"]').setValue("7")
		expect(wrapper.find('[data-row-delta="0"]').text()).toContain("-3 Pcs")

		await wrapper.find("[data-add-row]").trigger("click")
		await pickCombobox(wrapper, '[data-row-product="1"]', "PROD-1")
		expect(wrapper.find("[data-duplicate-error]").exists()).toBe(true)
		expect(wrapper.find("[data-submit-entry]").attributes("disabled")).toBeDefined()

		await wrapper.find("[data-entry-form]").trigger("submit")
		await flushPromises()
		expect(
			calls.some((c) => c.method === "ropi_pos_2.api.inventory.create_stock_entry"),
		).toBe(false)

		await pickCombobox(wrapper, '[data-row-product="1"]', "PROD-2")
		await wrapper.find('[data-row-actual-qty="1"]').setValue("4")
		expect(wrapper.find('[data-row-delta="1"]').text()).toContain("+4 Pcs")
		expect(wrapper.find("[data-duplicate-error]").exists()).toBe(false)

		await wrapper.find("[data-entry-form]").trigger("submit")
		await flushPromises()

		const createCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.inventory.create_stock_entry",
		)
		expect(createCall.body).toEqual({
			outlet: "OUT-1",
			data: {
				entry_type: "Adjustment",
				reason: "",
				notes: "",
				items: [
					{ product: "PROD-1", actual_qty: 7 },
					{ product: "PROD-2", actual_qty: 4 },
				],
			},
		})
	})

	test("prevents double-submit and resets dialogs synchronously on outlet switch", async () => {
		const auth = useAuthStore()
		const submitDef = deferred()
		let createCalls = 0

		fetch.mockImplementation((url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)

			if (method === "ropi_pos_2.api.inventory.list_stock_entries") {
				return Promise.resolve(
					jsonResponse({ message: body.outlet === "OUT-1" ? SAMPLE_ENTRIES : [] }),
				)
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(
					jsonResponse({
						message:
							body.outlet === "OUT-1"
								? SAMPLE_PRODUCTS
								: [
										{
											name: "PROD-OUT2",
											product_name: "Donat Outlet Dua",
											sku: "DO-02",
											track_stock: 1,
											current_stock: 20,
											hpp: 4000,
											is_active: 1,
										},
									],
					}),
				)
			}
			if (method === "ropi_pos_2.api.inventory.create_stock_entry") {
				createCalls += 1
				return submitDef.promise
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(InventoryEntriesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-entry]").trigger("click")
		await pickCombobox(wrapper, '[data-row-product="0"]', "PROD-1")
		await wrapper.find('[data-row-qty="0"]').setValue("5")
		await wrapper.find('[data-row-unit-cost="0"]').setValue("5000")

		await wrapper.find("[data-entry-form]").trigger("submit")
		await wrapper.find("[data-entry-form]").trigger("submit")
		expect(createCalls).toBe(1)

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Dua" }
		await wrapper.vm.$nextTick()
		expect(wrapper.find("[data-entry-form]").exists()).toBe(false)
		expect(wrapper.text()).not.toContain("SE-OUT1-20261221-001")

		submitDef.resolve(jsonResponse({ message: { name: "SE-STALE" } }))
		await flushPromises()
		expect(wrapper.text()).not.toContain("SE-STALE")
	})

	test("Stock In previews cumulative weighted-average HPP across duplicate rows for old_stock=10 and old_stock=0", async () => {
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.inventory.list_stock_entries") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(InventoryEntriesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-entry]").trigger("click")

		// PROD-1: old_stock=10, old_hpp=5000
		await pickCombobox(wrapper, '[data-row-product="0"]', "PROD-1")
		await wrapper.find('[data-row-qty="0"]').setValue("10")
		await wrapper.find('[data-row-unit-cost="0"]').setValue("8000")
		// Row 0 -> stock=20, hpp=6500
		await wrapper.find("[data-add-row]").trigger("click")
		await pickCombobox(wrapper, '[data-row-product="1"]', "PROD-1")
		await wrapper.find('[data-row-qty="1"]').setValue("10")
		await wrapper.find('[data-row-unit-cost="1"]').setValue("12500")
		// Row 1 -> (20*6500 + 10*12500) / 30 = 8500
		expect(wrapper.find('[data-row-hpp-preview="0"]').text()).toContain("Rp 6.500")
		expect(wrapper.find('[data-row-hpp-preview="1"]').text()).toContain("Rp 8.500")

		// PROD-2: old_stock=0, old_hpp=6000
		await pickCombobox(wrapper, '[data-row-product="0"]', "PROD-2")
		await wrapper.find('[data-row-qty="0"]').setValue("10")
		await wrapper.find('[data-row-unit-cost="0"]').setValue("7000")
		await pickCombobox(wrapper, '[data-row-product="1"]', "PROD-2")
		await wrapper.find('[data-row-qty="1"]').setValue("10")
		await wrapper.find('[data-row-unit-cost="1"]').setValue("9000")
		// Row 0 replaces HPP (7000), Row 1 averages (10*7000 + 10*9000) / 20 = 8000
		expect(wrapper.find('[data-row-hpp-preview="0"]').text()).toContain("Rp 7.000")
		expect(wrapper.find('[data-row-hpp-preview="1"]').text()).toContain("Rp 8.000")
	})

	test("Stock Out warns cumulatively across duplicate product rows", async () => {
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.inventory.list_stock_entries") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(InventoryEntriesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-entry]").trigger("click")
		await wrapper.find("[data-entry-type]").setValue("Stock Out")

		// PROD-1 starts at 10; row 0 takes 6 (4 left), row 1 takes 5 (> 4 remaining).
		await pickCombobox(wrapper, '[data-row-product="0"]', "PROD-1")
		await wrapper.find('[data-row-qty="0"]').setValue("6")
		await wrapper.find("[data-add-row]").trigger("click")
		await pickCombobox(wrapper, '[data-row-product="1"]', "PROD-1")
		await wrapper.find('[data-row-qty="1"]').setValue("5")

		expect(wrapper.find('[data-row-negative-warning="0"]').exists()).toBe(false)
		const warning = wrapper.find('[data-row-negative-warning="1"]')
		expect(warning.exists()).toBe(true)
		expect(warning.text()).toContain("5")
		expect(warning.text()).toContain("4")
	})

	test("refetches list_products after create_stock_entry succeeds, allows actual_qty=0, and rejects qty<=0", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.inventory.list_stock_entries") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.inventory.create_stock_entry") {
				return jsonResponse({ message: { name: "SE-10", entry_no: "SE-010" } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(InventoryEntriesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()
		const initialProductCalls = calls.filter(
			(c) => c.method === "ropi_pos_2.api.catalog.list_products",
		).length

		// Reject qty <= 0 in Stock In without hitting API.
		await wrapper.find("[data-create-entry]").trigger("click")
		await pickCombobox(wrapper, '[data-row-product="0"]', "PROD-1")
		await wrapper.find('[data-row-qty="0"]').setValue("0")
		await wrapper.find('[data-row-unit-cost="0"]').setValue("5000")
		await wrapper.find("[data-entry-form]").trigger("submit")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.inventory.create_stock_entry")).toBe(false)
		expect(wrapper.find('[role="alert"]').text()).toMatch(/lebih besar dari 0/i)

		// Adjustment allows actual_qty: 0 and refetches list_products after success.
		await wrapper.find("[data-entry-type]").setValue("Adjustment")
		await pickCombobox(wrapper, '[data-row-product="0"]', "PROD-1")
		await wrapper.find('[data-row-actual-qty="0"]').setValue("0")
		await wrapper.find("[data-entry-form]").trigger("submit")
		await flushPromises()

		const createCall = calls.find((c) => c.method === "ropi_pos_2.api.inventory.create_stock_entry")
		expect(createCall.body.data.items).toEqual([{ product: "PROD-1", actual_qty: 0 }])

		const afterProductCalls = calls.filter(
			(c) => c.method === "ropi_pos_2.api.catalog.list_products",
		).length
		expect(afterProductCalls).toBe(initialProductCalls + 1)
	})

	test("distinguishes productsLoadError from empty tracked products notice", async () => {
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.inventory.list_stock_entries") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ exc_type: "ServerError", exception: "Gagal akses katalog" }, 500)
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(InventoryEntriesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-entry]").trigger("click")
		expect(wrapper.find("[data-products-load-error]").exists()).toBe(true)
		expect(wrapper.text()).not.toContain("Belum ada produk aktif yang mengaktifkan pelacakan stok.")
	})
})

describe("inventoryHelpers", () => {
	test("computeWeightedAverageHpp rounds unitCost when oldStock <= 0", () => {
		expect(computeWeightedAverageHpp(0, 5000, 10, 7499.6)).toBe(7500)
		expect(computeWeightedAverageHpp(-3, 5000, 10, 7499.4)).toBe(7499)
	})

	test("entryTypeMeta and hppSourceMeta recognize Production", () => {
		expect(entryTypeMeta("Production").label).toBe("Masak / Produksi")
		expect(hppSourceMeta("Production").label).toBe("Masak / Produksi")
	})
})
