import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { createMemoryHistory, createRouter } from "vue-router"
import PoDetailDialog from "@/components/purchasing/PoDetailDialog.vue"
import StockInPage from "@/pages/StockInPage.vue"
import StockOpnamePage from "@/pages/StockOpnamePage.vue"
import StockOutPage from "@/pages/StockOutPage.vue"
import StockReportPage from "@/pages/StockReportPage.vue"
import { useAuthStore } from "@/stores/auth"

function jsonResponse(body, status = 200) {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json" },
	})
}

function parseMethod(url) {
	return String(url).split("/api/method/")[1] || ""
}

function parseBody(options) {
	return JSON.parse(options?.body || "{}")
}

function seedOutletAdmin(extraOutlet = {}) {
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: "oadmin@example.com",
			full_name: "Admin Outlet",
			role_level: "POS 2 Outlet Admin",
		},
		outlets: [{ name: "OUT-1", outlet_name: "Outlet Satu", allow_negative_stock: 0, ...extraOutlet }],
		active_outlet: { name: "OUT-1", outlet_name: "Outlet Satu", allow_negative_stock: 0, ...extraOutlet },
		csrf_token: "csrf-freekasir-test",
	})
	return auth
}

async function pickCombobox(wrapper, selector, value) {
	const input = wrapper.find(selector)
	await input.trigger("focus")
	const root = input.element.closest(".ss-root")
	const opt = root.querySelector(`[data-combobox-option="${value}"]`)
	if (!opt) throw new Error(`Option not found: ${value}`)
	opt.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true }))
	await wrapper.vm.$nextTick()
}

describe("FreeKasir Inventory Mandiri Pages & 1-Step PO Receipt", () => {
	let pinia

	beforeEach(() => {
		pinia = createPinia()
		setActivePinia(pinia)
		seedOutletAdmin()
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		vi.unstubAllGlobals()
	})

	test("StockInPage computes live weighted avg HPP preview and posts Stock In with supplier", async () => {
		const calls = []
		fetch.mockImplementation((url, options) => {
			const method = parseMethod(url)
			const body = parseBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.inventory.list_stock_entries") {
				return Promise.resolve(
					jsonResponse({
						message: [
							{
								name: "SE-1",
								entry_no: "OUT-1-SE-001",
								supplier: "SUP-1",
								supplier_name: "Tepung Jaya",
								posting_datetime: "2026-12-28 08:00:00",
								total_amount: 60000,
								notes: "Pengiriman pagi",
								items_preview: [{ product: "P1", product_name: "Roti Kopi", unit_name: "pcs", qty: 10, unit_cost: 6000, total_cost: 60000 }],
							},
						],
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(
					jsonResponse({
						message: [
							{ name: "P1", product_name: "Roti Kopi", track_stock: 1, current_stock: 10, hpp: 5000, unit_name: "pcs", is_active: 1 },
						],
					}),
				)
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return Promise.resolve(
					jsonResponse({ message: [{ name: "SUP-1", supplier_name: "Tepung Jaya" }] }),
				)
			}
			if (method === "ropi_pos_2.api.inventory.create_stock_entry") {
				return Promise.resolve(jsonResponse({ message: { name: "SE-2", status: "Posted" } }))
			}
			return Promise.resolve(jsonResponse({ message: [] }))
		})

		const wrapper = mount(StockInPage, { global: { plugins: [pinia], stubs: { Teleport: true, RouterLink: true } } })
		await flushPromises()

		expect(wrapper.find('[data-stock-in-row="SE-1"]').text()).toContain("Tepung Jaya")
		await wrapper.find("[data-open-stock-in]").trigger("click")
		await flushPromises()

		await pickCombobox(wrapper, "[data-stock-in-product]", "P1")
		await pickCombobox(wrapper, "[data-stock-in-supplier]", "SUP-1")

		const qtyInput = wrapper.find("[data-stock-in-qty]")
		qtyInput.element.value = "10"
		await qtyInput.trigger("input")
		const costInput = wrapper.find("[data-stock-in-cost]")
		costInput.element.value = "7000"
		await costInput.trigger("input")
		await flushPromises()

		// (10*5000 + 10*7000) / 20 = 6000
		expect(wrapper.find("[data-stock-in-hpp-preview]").text()).toContain("Rp 6.000")

		await wrapper.find("[data-stock-in-form]").trigger("submit.prevent")
		await flushPromises()

		const createCall = calls.find((c) => c.method === "ropi_pos_2.api.inventory.create_stock_entry")
		expect(createCall.body.data.entry_type).toBe("Stock In")
		expect(createCall.body.data.supplier).toBe("SUP-1")
		expect(createCall.body.data.items[0]).toEqual({ product: "P1", qty: 10, unit_cost: 7000 })
	})

	test("StockOutPage guards negative stock and submits standard reason", async () => {
		const calls = []
		fetch.mockImplementation((url, options) => {
			const method = parseMethod(url)
			const body = parseBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.inventory.list_stock_entries") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(
					jsonResponse({
						message: [{ name: "P1", product_name: "Roti Keju", track_stock: 1, current_stock: 5, unit_name: "pcs", is_active: 1 }],
					}),
				)
			}
			if (method === "ropi_pos_2.api.inventory.create_stock_entry") {
				return Promise.resolve(jsonResponse({ message: { name: "SE-OUT-1", status: "Posted" } }))
			}
			return Promise.resolve(jsonResponse({ message: [] }))
		})

		const wrapper = mount(StockOutPage, { global: { plugins: [pinia], stubs: { Teleport: true, RouterLink: true } } })
		await flushPromises()

		await wrapper.find("[data-open-stock-out]").trigger("click")
		await flushPromises()
		await pickCombobox(wrapper, "[data-stock-out-product]", "P1")
		await wrapper.find("[data-stock-out-reason]").setValue("Rusak")

		const qtyInput = wrapper.find("[data-stock-out-qty]")
		qtyInput.element.value = "8"
		await qtyInput.trigger("input")
		await flushPromises()
		expect(wrapper.find("[data-stock-out-submit]").attributes("disabled")).toBeDefined()

		qtyInput.element.value = "2"
		await qtyInput.trigger("input")
		await flushPromises()
		expect(wrapper.find("[data-stock-out-preview]").text()).toContain("3")

		await wrapper.find("[data-stock-out-form]").trigger("submit.prevent")
		await flushPromises()
		const createCall = calls.find((c) => c.method === "ropi_pos_2.api.inventory.create_stock_entry")
		expect(createCall.body.data.entry_type).toBe("Stock Out")
		expect(createCall.body.data.reason).toBe("Rusak")
		expect(createCall.body.data.items[0]).toEqual({ product: "P1", qty: 2 })
	})

	test("StockOpnamePage starts draft, tracks live discrepancy, and finalizes via ConfirmDialog", async () => {
		const calls = []
		let activeDraft = null
		fetch.mockImplementation((url, options) => {
			const method = parseMethod(url)
			const body = parseBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.inventory.get_stock_opname_state") {
				return Promise.resolve(jsonResponse({ message: { active_draft: activeDraft, history: [] } }))
			}
			if (method === "ropi_pos_2.api.inventory.start_stock_opname") {
				activeDraft = {
					name: "OPN-DRAFT-1",
					status: "Draft",
					notes: "",
					items: [
						{ product: "P1", product_name: "Roti Kopi", sku: "RK-1", barcode: "", unit_name: "pcs", system_qty: 10, actual_qty: 10, difference: 0 },
					],
				}
				return Promise.resolve(jsonResponse({ message: { resumed: false, opname: activeDraft } }))
			}
			if (method === "ropi_pos_2.api.inventory.update_stock_opname_draft") {
				activeDraft = {
					...activeDraft,
					items: [{ ...activeDraft.items[0], actual_qty: body.items[0].actual_qty }],
				}
				return Promise.resolve(jsonResponse({ message: activeDraft }))
			}
			if (method === "ropi_pos_2.api.inventory.finalize_stock_opname") {
				activeDraft = null
				return Promise.resolve(jsonResponse({ message: { entry_no: "OUT-1-OPN-001", changed_count: 1 } }))
			}
			return Promise.resolve(jsonResponse({ message: {} }))
		})

		const wrapper = mount(StockOpnamePage, { global: { plugins: [pinia], stubs: { Teleport: true } } })
		await flushPromises()

		await wrapper.find("[data-start-opname]").trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-opname-sticky-bar]").exists()).toBe(true)
		const qtyEl = wrapper.find('[data-opname-qty="P1"]')
		await qtyEl.setValue("7")
		await flushPromises()
		expect(wrapper.find('[data-opname-diff="P1"]').text()).toBe("-3")
		expect(wrapper.find("[data-opname-discrepancy-count]").text()).toContain("1")

		// Quick stepper adjusts actual qty cleanly on touch/desktop.
		await wrapper.find('[aria-label="Tambah stok fisik Roti Kopi"]').trigger("click")
		expect(wrapper.find('[data-opname-diff="P1"]').text()).toBe("-2")
		await wrapper.find('[aria-label="Kurangi stok fisik Roti Kopi"]').trigger("click")
		expect(wrapper.find('[data-opname-diff="P1"]').text()).toBe("-3")

		await wrapper.find("[data-opname-finalize]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-confirm]").trigger("click")
		await flushPromises()

		expect(calls.some((c) => c.method === "ropi_pos_2.api.inventory.finalize_stock_opname")).toBe(true)
	})

	test("StockReportPage renders 3 KPIs, switches 7/30 days, and shows stock alerts", async () => {
		const calls = []
		const router = createRouter({
			history: createMemoryHistory(),
			routes: [
				{ path: "/inventory/report", component: StockReportPage },
				{ path: "/inventory/in", component: { template: "<div />" } },
			],
		})
		await router.push("/inventory/report")
		await router.isReady()

		fetch.mockImplementation((url, options) => {
			const method = parseMethod(url)
			const body = parseBody(options)
			calls.push({ method, body })
			return Promise.resolve(
				jsonResponse({
					message: {
						period_days: body.days || 7,
						summary: {
							total_stock_in: 40,
							total_stock_in_value: 200000,
							avg_stock_in_cost: 5000,
							total_stock_out: 12,
							total_current_stock: 28,
							total_inventory_value: 140000,
							tracked_product_count: 2,
							low_stock_count: 1,
							out_of_stock_count: 1,
						},
						daily_movements: [
							{ date: "2026-12-27", label: "27/12", stock_in: 20, stock_out: 5 },
							{ date: "2026-12-28", label: "28/12", stock_in: 20, stock_out: 7 },
						],
						stock_out_by_reason: [{ reason: "Rusak", qty: 4, count: 2 }],
						low_stock_products: [{ product: "P1", product_name: "Roti Kopi", current_stock: 3, unit_name: "pcs" }],
						out_of_stock_products: [{ product: "P2", product_name: "Roti Keju", current_stock: 0, unit_name: "pcs" }],
					},
				}),
			)
		})

		const wrapper = mount(StockReportPage, { global: { plugins: [pinia, router] } })
		await flushPromises()

		expect(wrapper.find("[data-stock-report-kpis]").text()).toContain("40")
		expect(wrapper.find("[data-stock-movement-chart]").exists()).toBe(true)
		expect(wrapper.find("[data-stock-out-reasons]").text()).toContain("Rusak")
		expect(wrapper.find("[data-low-stock-card]").text()).toContain("Roti Kopi")
		expect(wrapper.find("[data-out-of-stock-card]").text()).toContain("Roti Keju")

		await wrapper.find('[data-report-period="30"]').trigger("click")
		await flushPromises()
		expect(calls.some((c) => c.body.days === 30)).toBe(true)
	})

	test("PoDetailDialog exposes 1-step Konfirmasi Terima even when legacy enable_inventory=1", async () => {
		seedOutletAdmin({ enable_inventory: 1 })
		const wrapper = mount(PoDetailDialog, {
			props: {
				target: { name: "PO-1", po_no: "PO-001" },
				po: {
					name: "PO-1",
					po_no: "PO-001",
					status: "Ordered",
					receipt_status: "Belum",
					payment_status: "Belum Dibayar",
					supplier_name: "PT Juara Roti Indonesia (HQ)",
					order_date: "2026-12-28",
					grand_total: 100000,
					items: [{ name: "I1", item_name_snapshot: "Dough", qty: 10, received_qty: 0, unit_cost: 10000, line_total: 100000 }],
					receipts: [],
					payments: [],
				},
			},
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()
		expect(wrapper.find("[data-detail-confirm-receipt]").exists()).toBe(true)
	})
})
