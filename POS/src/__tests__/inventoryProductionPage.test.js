import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { createMemoryHistory, createRouter } from "vue-router"
import InventoryProductionPage from "@/pages/InventoryProductionPage.vue"
import { useAuthStore } from "@/stores/auth"

function jsonResponse(body, status = 200) {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json" },
	})
}

function parseMethodFromUrl(url) {
	return String(url).split("/api/method/")[1] || ""
}

function parseJsonBody(options) {
	return JSON.parse(options?.body || "{}")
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

function seedOutlet(overrides = {}) {
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: "manager@example.com",
			full_name: "Manajer Uji",
			role_level: "POS 2 Manager",
		},
		outlets: [{ name: "OUT-1", outlet_name: "Outlet Satu", enable_inventory: 1, allow_negative_stock: 0 }],
		active_outlet: {
			name: "OUT-1",
			outlet_name: "Outlet Satu",
			enable_inventory: 1,
			allow_negative_stock: 0,
			...overrides,
		},
		csrf_token: "csrf-prod-1",
	})
	return auth
}

async function makeRouter() {
	const router = createRouter({
		history: createMemoryHistory(),
		routes: [
			{ path: "/inventory/production", component: InventoryProductionPage },
			{ path: "/catalog/products", component: { template: "<div />" } },
		],
	})
	await router.push("/inventory/production")
	await router.isReady()
	return router
}

const SAMPLE_PRODUCTS = [
	{
		name: "PROD-BATCH",
		product_name: "Roti Ropi Coklat",
		unit: "U-PCS",
		unit_name: "Pcs",
		track_stock: 1,
		show_in_pos: 1,
		is_active: 1,
		component_mode: "Batch",
		has_components: 1,
		components: [
			{
				ingredient: "PROD-DOUGH",
				ingredient_name: "Dough Ropi",
				unit_name: "Pcs",
				qty: 1,
				current_stock: 12,
				hpp: 2667,
			},
			{
				ingredient: "PROD-KRIM",
				ingredient_name: "Krim Kopi",
				unit_name: "gram",
				qty: 25,
				current_stock: 500,
				hpp: 39,
			},
		],
	},
	{
		name: "PROD-AUTO",
		product_name: "Es Kopi Auto",
		unit: "U-CUP",
		unit_name: "Cup",
		track_stock: 1,
		show_in_pos: 1,
		is_active: 1,
		component_mode: "Auto",
		has_components: 1,
		components: [
			{
				ingredient: "PROD-DOUGH",
				ingredient_name: "Dough Ropi",
				unit_name: "Pcs",
				qty: 1,
				current_stock: 12,
				hpp: 2667,
			},
		],
	},
]

const SAMPLE_RUN = {
	name: "SE-PRD-1",
	entry_no: "OUT-1-PRD-20261223-0001",
	posting_datetime: "2026-12-23 08:30:00",
	output_product: "PROD-BATCH",
	output_product_name: "Roti Ropi Coklat",
	output_unit_name: "Pcs",
	output_qty: 10,
	unit_cost: 3642,
	total_amount: 36420,
	notes: "Batch pagi",
	status: "Posted",
	created_by: "manager@example.com",
	created_by_name: "Manajer Uji",
	ingredients: [
		{
			product: "PROD-DOUGH",
			product_name: "Dough Ropi",
			unit_name: "Pcs",
			qty_used: 10,
			unit_cost: 2667,
			total_cost: 26670,
		},
		{
			product: "PROD-KRIM",
			product_name: "Krim Kopi",
			unit_name: "gram",
			qty_used: 250,
			unit_cost: 39,
			total_cost: 9750,
		},
	],
}

describe("InventoryProductionPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		vi.unstubAllGlobals()
	})

	test("lists production entries, opens detail sheet on row click, and submits a batch run with live shortage guard", async () => {
		seedOutlet({ allow_negative_stock: 0 })
		const calls = []
		let entries = [SAMPLE_RUN]

		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.inventory.list_production_entries") {
				return jsonResponse({ message: { items: entries } })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.inventory.create_production_entry") {
				const created = {
					...SAMPLE_RUN,
					name: "SE-PRD-2",
					entry_no: "OUT-1-PRD-20261223-0002",
					output_qty: body.data.qty,
					notes: body.data.notes || "",
				}
				entries = [created, ...entries]
				return jsonResponse({ message: created })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const router = await makeRouter()
		const wrapper = mount(InventoryProductionPage, {
			global: { plugins: [router], stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find('[data-production-row="SE-PRD-1"]').text()).toContain("OUT-1-PRD-20261223-0001")
		expect(wrapper.find('[data-production-row="SE-PRD-1"]').text()).toContain("Roti Ropi Coklat")

		// Row click opens detail sheet showing ingredients.
		await wrapper.find('[data-production-row="SE-PRD-1"]').trigger("click")
		expect(wrapper.find("[data-production-detail]").text()).toContain("Dough Ropi")
		expect(wrapper.find("[data-production-detail]").text()).toContain("Krim Kopi")
		await wrapper.find("[data-sheet-back]").trigger("click")

		// Open create sheet: only Batch product appears in picker (not Auto).
		await wrapper.find("[data-create-production]").trigger("click")
		await wrapper.find("[data-production-product]").trigger("focus")
		const optionTexts = wrapper.findAll("[data-combobox-option]").map((o) => o.text())
		expect(optionTexts.some((txt) => txt.includes("Roti Ropi Coklat"))).toBe(true)
		expect(optionTexts.some((txt) => txt.includes("Es Kopi Auto"))).toBe(false)

		await pickCombobox(wrapper, "[data-production-product]", "PROD-BATCH")
		await wrapper.find("[data-production-qty]").setValue("20")
		await flushPromises()

		// 20 > 12 Dough -> shortage warning shown and submit disabled.
		expect(wrapper.find("[data-production-shortage]").exists()).toBe(true)
		expect(wrapper.find("[data-production-submit]").attributes("disabled")).toBeDefined()

		// Lower qty to 10 -> shortage clears, live HPP preview displays, submit succeeds.
		await wrapper.find("[data-production-qty]").setValue("10")
		await wrapper.find("[data-production-notes]").setValue("Batch siang")
		await flushPromises()

		expect(wrapper.find("[data-production-shortage]").exists()).toBe(false)
		expect(wrapper.find("[data-production-preview]").text()).toContain("36.420")
		expect(wrapper.find("[data-production-submit]").attributes("disabled")).toBeUndefined()

		await wrapper.find("[data-production-form]").trigger("submit.prevent")
		await flushPromises()

		const createCall = calls.find((c) => c.method === "ropi_pos_2.api.inventory.create_production_entry")
		expect(createCall).toBeTruthy()
		expect(createCall.body.data.product).toBe("PROD-BATCH")
		expect(createCall.body.data.qty).toBe(10)
		expect(createCall.body.data.notes).toBe("Batch siang")
		expect(wrapper.find('[data-production-row="SE-PRD-2"]').exists()).toBe(true)
	})
})
