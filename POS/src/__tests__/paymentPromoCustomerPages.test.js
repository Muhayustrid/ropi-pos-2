import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import CatalogPaymentsPage from "@/pages/CatalogPaymentsPage.vue"
import PromotionsPage from "@/pages/PromotionsPage.vue"
import CustomersPage from "@/pages/CustomersPage.vue"
import PurchasingSuppliersPage from "@/pages/PurchasingSuppliersPage.vue"
import FinanceExpensesPage from "@/pages/FinanceExpensesPage.vue"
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

function seedUser(roleLevel = "POS 2 Manager", outletName = "OUT-1", displayName = "Outlet Satu") {
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: roleLevel === "POS 2 Cashier" ? "kasir@example.com" : "manager@example.com",
			full_name: roleLevel === "POS 2 Cashier" ? "Kasir Uji" : "Manajer Uji",
			role_level: roleLevel,
		},
		outlets: [
			{ name: "OUT-1", outlet_name: "Outlet Satu" },
			{ name: "OUT-2", outlet_name: "Outlet Dua" },
		],
		active_outlet: outletName ? { name: outletName, outlet_name: displayName } : null,
		csrf_token: "csrf-task6",
	})
	return auth
}

describe("CatalogPaymentsPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		seedUser("POS 2 Manager")
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("reorders payment methods up/down with full ordered_names and archives on delete", async () => {
		const methods = [
			{
				name: "PM-1",
				method_name: "Tunai",
				payment_category: "Tunai",
				icon: "payments",
				sort_order: 10,
				is_default: 1,
				is_active: 1,
			},
			{
				name: "PM-2",
				method_name: "QRIS",
				payment_category: "QRIS",
				icon: "qr_code_2",
				sort_order: 20,
				is_default: 0,
				is_active: 1,
			},
			{
				name: "PM-3",
				method_name: "Transfer BCA",
				payment_category: "Transfer",
				icon: "account_balance",
				sort_order: 30,
				is_default: 0,
				is_active: 1,
			},
		]

		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({ message: methods })
			}
			if (method === "ropi_pos_2.api.catalog.reorder_payment_methods") {
				return jsonResponse({
					message: [methods[1], methods[0], methods[2]],
				})
			}
			if (method === "ropi_pos_2.api.catalog.delete_payment_method") {
				return jsonResponse({ message: { action: "archived", name: body.name } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(CatalogPaymentsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find('[data-move-up="PM-1"]').attributes("disabled")).toBeDefined()
		expect(wrapper.find('[data-move-down="PM-3"]').attributes("disabled")).toBeDefined()

		await wrapper.find('[data-move-down="PM-1"]').trigger("click")
		await flushPromises()

		const reorderCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.catalog.reorder_payment_methods",
		)
		expect(reorderCall).toBeTruthy()
		expect(reorderCall.body).toEqual({
			outlet: "OUT-1",
			ordered_names: ["PM-2", "PM-1", "PM-3"],
		})

		// Now PM-2 is first so move-up on PM-2 is disabled and move-up on PM-1 is enabled.
		expect(wrapper.find('[data-move-up="PM-2"]').attributes("disabled")).toBeDefined()
		expect(wrapper.find('[data-move-up="PM-1"]').attributes("disabled")).toBeUndefined()

		await wrapper.find('[data-delete-payment="PM-1"]').trigger("click")
		await wrapper.find("[data-confirm]").trigger("click")
		await flushPromises()

		const deleteCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.catalog.delete_payment_method",
		)
		expect(deleteCall.body).toEqual({ outlet: "OUT-1", name: "PM-1" })
		expect(wrapper.text()).toMatch(/Diarsipkan/i)
	})

	test("disables and clears is_default when is_active is unchecked", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({
					message: [
						{
							name: "PM-1",
							method_name: "Tunai",
							payment_category: "Tunai",
							icon: "payments",
							sort_order: 10,
							is_default: 1,
							is_active: 1,
						},
					],
				})
			}
			if (method === "ropi_pos_2.api.catalog.save_payment_method") {
				return jsonResponse({ message: { name: "PM-1", ...body.data } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(CatalogPaymentsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-edit-payment="PM-1"]').trigger("click")
		expect(wrapper.find("[data-payment-default]").element.checked).toBe(true)
		expect(wrapper.find("[data-payment-default]").attributes("disabled")).toBeUndefined()

		await wrapper.find("[data-payment-active]").setValue(false)
		// Re-query because the stubbed Teleport re-renders dialog slot children on update.
		expect(wrapper.find("[data-payment-default]").element.checked).toBe(false)
		expect(wrapper.find("[data-payment-default]").attributes("disabled")).toBeDefined()

		await wrapper.find("[data-payment-form]").trigger("submit")
		await flushPromises()

		const saveCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.catalog.save_payment_method",
		)
		expect(saveCall.body.outlet).toBe("OUT-1")
		expect(saveCall.body.data.is_active).toBe(0)
		expect(saveCall.body.data.is_default).toBe(0)
	})

	test("disables include-inactive checkbox and skips reload while reorder is in flight", async () => {
		const methods = [
			{
				name: "PM-1",
				method_name: "Tunai",
				payment_category: "Tunai",
				icon: "payments",
				sort_order: 10,
				is_default: 1,
				is_active: 1,
			},
			{
				name: "PM-2",
				method_name: "QRIS",
				payment_category: "QRIS",
				icon: "qr_code_2",
				sort_order: 20,
				is_default: 0,
				is_active: 1,
			},
		]

		let resolveReorder
		let listCalls = 0
		fetch.mockImplementation((url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				listCalls += 1
				return Promise.resolve(jsonResponse({ message: methods }))
			}
			if (method === "ropi_pos_2.api.catalog.reorder_payment_methods") {
				return new Promise((resolve) => {
					resolveReorder = resolve
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(CatalogPaymentsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()
		expect(listCalls).toBe(1)

		const toggle = wrapper.find("[data-include-inactive]")
		expect(toggle.attributes("disabled")).toBeUndefined()

		await wrapper.find('[data-move-down="PM-1"]').trigger("click")
		await flushPromises()

		expect(toggle.attributes("disabled")).toBeDefined()
		await toggle.trigger("change")
		await flushPromises()
		expect(listCalls).toBe(1)

		resolveReorder(jsonResponse({ message: [methods[1], methods[0]] }))
		await flushPromises()

		expect(toggle.attributes("disabled")).toBeUndefined()
		await toggle.setValue(true)
		await flushPromises()
		expect(listCalls).toBe(2)
	})
})

describe("PromotionsPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		seedUser("POS 2 Manager")
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("toggles target dropdowns by promo scope and omits blank optional dates", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.catalog.list_promos") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.list_coupons") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return jsonResponse({
					message: [{ name: "CAT-1", category_name: "Roti Manis", is_active: 1 }],
				})
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({
					message: [{ name: "PROD-1", product_name: "Roti Coklat", is_active: 1 }],
				})
			}
			if (method === "ropi_pos_2.api.catalog.save_promo") {
				return jsonResponse({ message: { name: "PRM-1", ...body.data } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PromotionsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-add-promo]").trigger("click")
		expect(wrapper.find("[data-promo-target-category]").exists()).toBe(false)
		expect(wrapper.find("[data-promo-target-product]").exists()).toBe(false)

		await wrapper.find("[data-promo-scope]").setValue("Category")
		expect(wrapper.find("[data-promo-target-category]").exists()).toBe(true)
		expect(wrapper.find("[data-promo-target-product]").exists()).toBe(false)

		await wrapper.find("[data-promo-scope]").setValue("Product")
		expect(wrapper.find("[data-promo-target-category]").exists()).toBe(false)
		expect(wrapper.find("[data-promo-target-product]").exists()).toBe(true)

		await wrapper.find("[data-promo-name]").setValue("Diskon Coklat")
		await wrapper.find("[data-promo-target-product]").setValue("PROD-1")
		await wrapper.find("[data-promo-discount-value]").setValue("15")
		await wrapper.find("[data-promo-form]").trigger("submit")
		await flushPromises()

		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.catalog.save_promo")
		expect(saveCall.body.outlet).toBe("OUT-1")
		expect(saveCall.body.data.scope).toBe("Product")
		expect(saveCall.body.data.target_product).toBe("PROD-1")
		expect("target_category" in saveCall.body.data).toBe(false)
		expect("valid_from" in saveCall.body.data).toBe(false)
		expect("valid_upto" in saveCall.body.data).toBe(false)
		expect(saveCall.body.data.discount_value).toBe(15)
	})

	test("uppercases coupon code and never sends used_count on save_coupon", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.catalog.list_promos") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.list_coupons") {
				return jsonResponse({
					message: [
						{
							name: "CPN-1",
							coupon_code: "HEMAT10",
							description: "Kupon pembukaan",
							discount_type: "Percentage",
							discount_value: 10,
							max_discount_amount: 15000,
							min_order_amount: 50000,
							max_uses: 100,
							used_count: 7,
							is_active: 1,
						},
					],
				})
			}
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.save_coupon") {
				return jsonResponse({ message: { name: "CPN-1", ...body.data, used_count: 7 } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PromotionsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-tab="coupons"]').trigger("click")
		expect(wrapper.text()).toContain("HEMAT10")
		expect(wrapper.text()).toContain("7")

		await wrapper.find('[data-edit-coupon="CPN-1"]').trigger("click")
		await wrapper.find("[data-coupon-code]").setValue("hemat20")
		expect(wrapper.find("[data-coupon-code]").element.value).toBe("HEMAT20")
		await wrapper.find("[data-coupon-form]").trigger("submit")
		await flushPromises()

		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.catalog.save_coupon")
		expect(saveCall.body.outlet).toBe("OUT-1")
		expect(saveCall.body.data.coupon_code).toBe("HEMAT20")
		expect("used_count" in saveCall.body.data).toBe(false)
	})
})

describe("CustomersPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("cashier sees Add and History only (no Edit/Delete) and loads customer order history", async () => {
		seedUser("POS 2 Cashier")
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.catalog.list_customers") {
				return jsonResponse({
					message: [
						{
							name: "CUST-1",
							customer_name: "Budi Santoso",
							phone: "081234567890",
							notes: "Suka roti tawar",
							is_active: 1,
						},
					],
				})
			}
			if (method === "ropi_pos_2.api.catalog.get_customer_history") {
				return jsonResponse({
					message: [
						{
							name: "ORD-1",
							order_no: "INV-2026-0001",
							order_datetime: "2026-12-20 10:30:00",
							status: "Paid",
							is_return: 0,
							grand_total: 45000,
							payment_method_name: "QRIS",
						},
						{
							name: "ORD-2",
							order_no: "RET-2026-0001",
							order_datetime: "2026-12-21 09:00:00",
							status: "Returned",
							is_return: 1,
							grand_total: -15000,
							payment_method_name: "Tunai",
						},
					],
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(CustomersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find("[data-add-customer]").exists()).toBe(true)
		expect(wrapper.find('[data-customer-history="CUST-1"]').exists()).toBe(true)
		expect(wrapper.find('[data-edit-customer="CUST-1"]').exists()).toBe(false)
		expect(wrapper.find('[data-delete-customer="CUST-1"]').exists()).toBe(false)

		await wrapper.find('[data-customer-history="CUST-1"]').trigger("click")
		await flushPromises()

		const historyCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.catalog.get_customer_history",
		)
		expect(historyCall.body).toEqual({
			outlet: "OUT-1",
			customer: "CUST-1",
			limit: 50,
		})
		expect(wrapper.text()).toContain("INV-2026-0001")
		expect(wrapper.text()).toContain("Rp 45.000")
		expect(wrapper.text()).toContain("Retur")
	})

	test("manager sees Edit and Delete controls and ignores stale response after outlet clears", async () => {
		const auth = seedUser("POS 2 Manager")
		let resolveStale
		fetch.mockImplementation((url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.catalog.list_customers") {
				return new Promise((resolve) => {
					resolveStale = resolve
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(CustomersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Clear outlet while initial load is still in flight.
		auth.activeOutlet = null
		await flushPromises()

		resolveStale(
			jsonResponse({
				message: [
					{
						name: "CUST-STALE",
						customer_name: "Pelanggan Lama",
						phone: "0800",
						is_active: 1,
					},
				],
			}),
		)
		await flushPromises()

		expect(wrapper.text()).not.toContain("Pelanggan Lama")
		expect(wrapper.find("[data-add-customer]").attributes("disabled")).toBeDefined()

		// Restore outlet with real data and verify Manager sees Edit/Delete buttons.
		fetch.mockResolvedValueOnce(
			jsonResponse({
				message: [
					{
						name: "CUST-2",
						customer_name: "Siti Aminah",
						phone: "08111111111",
						is_active: 1,
					},
				],
			}),
		)
		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Dua" }
		await flushPromises()

		expect(wrapper.find('[data-customer-history="CUST-2"]').exists()).toBe(true)
		expect(wrapper.find('[data-edit-customer="CUST-2"]').exists()).toBe(true)
		expect(wrapper.find('[data-delete-customer="CUST-2"]').exists()).toBe(true)
	})
})

describe("PurchasingSuppliersPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		seedUser("POS 2 Manager")
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("renders Supplier HQ badge and submits is_hq_supplier on save", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({
					message: [
						{
							name: "SUP-HQ",
							supplier_name: "Pusat Roti Ropi",
							phone: "0215551234",
							address: "Jl. Raya Pusat No. 1",
							notes: "",
							is_hq_supplier: 1,
							is_active: 1,
						},
					],
				})
			}
			if (method === "ropi_pos_2.api.purchasing.save_supplier") {
				return jsonResponse({ message: { name: "SUP-NEW", ...body.data } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingSuppliersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find("[data-hq-badge]").text()).toBe("Supplier HQ")

		await wrapper.find("[data-add-supplier]").trigger("click")
		await wrapper.find("[data-supplier-name]").setValue("PT Tepung Sejahtera")
		await wrapper.find("[data-supplier-hq]").setValue(true)
		await wrapper.find("[data-supplier-form]").trigger("submit")
		await flushPromises()

		const saveCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.purchasing.save_supplier",
		)
		expect(saveCall.body.outlet).toBe("OUT-1")
		expect(saveCall.body.data.supplier_name).toBe("PT Tepung Sejahtera")
		expect(saveCall.body.data.is_hq_supplier).toBe(1)
	})
})

describe("FinanceExpensesPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		seedUser("POS 2 Manager")
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("handles operational expenses default tab and expense category CRUD", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.finance.list_expenses") {
				return jsonResponse({
					message: {
						items: [],
						summary: { count: 0, total_amount: 0 },
					},
				})
			}
			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({
					message: [{ name: "PM-1", method_name: "Tunai", is_active: 1, is_default: 1 }],
				})
			}
			if (method === "ropi_pos_2.api.finance.list_expense_categories") {
				return jsonResponse({
					message: [
						{
							name: "EXP-CAT-1",
							category_name: "Listrik & Air",
							sort_order: 10,
							is_active: 1,
						},
					],
				})
			}
			if (method === "ropi_pos_2.api.finance.save_expense_category") {
				return jsonResponse({ message: { name: "EXP-CAT-2", ...body.data } })
			}
			if (method === "ropi_pos_2.api.finance.delete_expense_category") {
				return jsonResponse({ message: { action: "deleted", name: body.name } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(FinanceExpensesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find('[data-tab="entries"]').attributes("aria-selected")).toBe("true")
		expect(wrapper.find("[data-add-expense]").exists()).toBe(true)
		expect(wrapper.find("[data-add-expense-category]").exists()).toBe(false)

		await wrapper.find('[data-tab="categories"]').trigger("click")
		await flushPromises()

		expect(wrapper.text()).toContain("Listrik & Air")
		expect(wrapper.find("[data-add-expense-category]").exists()).toBe(true)

		await wrapper.find("[data-add-expense-category]").trigger("click")
		await wrapper.find("[data-expense-category-name]").setValue("Gas LPG")
		await wrapper.find("[data-expense-category-form]").trigger("submit")
		await flushPromises()

		const saveCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.finance.save_expense_category",
		)
		expect(saveCall.body).toEqual({
			outlet: "OUT-1",
			data: {
				category_name: "Gas LPG",
				sort_order: 0,
				is_active: 1,
			},
		})

		await wrapper.find('[data-delete-expense-category="EXP-CAT-1"]').trigger("click")
		await wrapper.find("[data-confirm]").trigger("click")
		await flushPromises()

		const deleteCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.finance.delete_expense_category",
		)
		expect(deleteCall.body).toEqual({ outlet: "OUT-1", name: "EXP-CAT-1" })

		await wrapper.find('[data-tab="entries"]').trigger("click")
		expect(wrapper.find("[data-add-expense]").exists()).toBe(true)
		expect(wrapper.find("[data-add-expense-category]").exists()).toBe(false)
	})
})
