import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import CatalogPaymentsPage from "@/pages/CatalogPaymentsPage.vue"
import PromotionsPage from "@/pages/PromotionsPage.vue"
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
			is_global_admin: roleLevel === "POS 2 Admin" ? 1 : 0,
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
		expect(wrapper.findAll("th").map((th) => th.text())).not.toContain("Aksi")
		// Clicking reorder must not open the edit sheet.
		expect(wrapper.find("[data-payment-sheet]").exists()).toBe(false)

		await wrapper.find('[data-payment-row="PM-1"]').trigger("click")
		expect(wrapper.find("[data-payment-sheet]").exists()).toBe(true)
		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		await wrapper.find('[data-delete-payment="PM-1"]').trigger("click")
		await wrapper.find("[data-confirm]").trigger("click")
		await flushPromises()

		const deleteCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.catalog.delete_payment_method",
		)
		expect(deleteCall.body).toEqual({ outlet: "OUT-1", name: "PM-1" })
		expect(wrapper.find("[data-payment-sheet]").exists()).toBe(false)
		expect(wrapper.text()).toMatch(/Diarsipkan/i)
		wrapper.unmount()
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

		await wrapper.find('[data-payment-row="PM-1"]').trigger("click")
		expect(wrapper.find("[data-payment-sheet]").exists()).toBe(true)
		expect(wrapper.text()).not.toContain("Urutan")
		expect(wrapper.find("[data-payment-sort]").exists()).toBe(false)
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
		expect(Object.hasOwn(saveCall.body.data, "sort_order")).toBe(false)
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
		const targetInput = wrapper.find("[data-promo-target-product]")
		await targetInput.trigger("focus")
		const targetOpt = targetInput.element
			.closest(".ss-root")
			.querySelector('[data-combobox-option="PROD-1"]')
		targetOpt.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true }))
		await wrapper.vm.$nextTick()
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

	test("supports PeriodBar filtering and ERPNext-style multi-condition filter on promos and coupons", async () => {
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.catalog.list_promos") {
				return jsonResponse({
					message: [
						{
							name: "PRM-EVERGREEN",
							promo_name: "Diskon Member",
							scope: "Order",
							discount_type: "Percentage",
							discount_value: 5,
							min_order_amount: 10000,
							valid_from: null,
							valid_upto: null,
							is_active: 1,
						},
						{
							name: "PRM-OLD",
							promo_name: "Promo Tahun Lalu",
							scope: "Order",
							discount_type: "Amount",
							discount_value: 20000,
							min_order_amount: 100000,
							valid_from: "2020-01-01",
							valid_upto: "2020-01-31",
							is_active: 1,
						},
						{
							name: "PRM-BIG",
							promo_name: "Diskon Besar",
							scope: "Category",
							discount_type: "Amount",
							discount_value: 15000,
							min_order_amount: 80000,
							valid_from: null,
							valid_upto: null,
							is_active: 1,
						},
					],
				})
			}
			if (method === "ropi_pos_2.api.catalog.list_coupons") {
				return jsonResponse({
					message: [
						{
							name: "CPN-A",
							coupon_code: "HEMAT10",
							description: "Kupon 10%",
							discount_type: "Percentage",
							discount_value: 10,
							min_order_amount: 20000,
							max_uses: 0,
							used_count: 0,
							valid_from: null,
							valid_upto: null,
							is_active: 1,
						},
						{
							name: "CPN-OLD",
							coupon_code: "LAMA2020",
							description: "Kadaluarsa",
							discount_type: "Amount",
							discount_value: 5000,
							min_order_amount: 0,
							max_uses: 10,
							used_count: 1,
							valid_from: "2020-01-01",
							valid_upto: "2020-01-10",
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
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PromotionsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Default 30d period keeps evergreen promos and hides 2020 promo.
		expect(wrapper.find('[data-period-preset="30d"]').classes()).toContain("is-active")
		expect(wrapper.text()).toContain("Diskon Member")
		expect(wrapper.text()).toContain("Diskon Besar")
		expect(wrapper.text()).not.toContain("Promo Tahun Lalu")

		// ERPNext filter: min_order_amount >= 50000 keeps only Diskon Besar.
		await wrapper.find("[data-erp-filter-toggle]").trigger("click")
		await wrapper.find("[data-erp-filter-field='0']").setValue("min_order_amount")
		await wrapper.find("[data-erp-filter-op='0']").setValue(">=")
		await wrapper.find("[data-erp-filter-val='0']").setValue("50000")
		await wrapper.find("[data-erp-filter-apply]").trigger("click")
		await flushPromises()
		expect(wrapper.text()).toContain("Diskon Besar")
		expect(wrapper.text()).not.toContain("Diskon Member")

		// Switching to Coupons tab resets/adapts and filters out 2020 coupon.
		await wrapper.find('[data-tab="coupons"]').trigger("click")
		await flushPromises()
		expect(wrapper.text()).toContain("HEMAT10")
		expect(wrapper.text()).not.toContain("LAMA2020")
	})

	test("renders full content-body sheet with promo/coupon switcher on create, fixed badge on edit, and Escape close", async () => {
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.catalog.list_promos") {
				return jsonResponse({
					message: [
						{
							name: "PRM-1",
							promo_name: "Diskon Pagi",
							scope: "Order",
							discount_type: "Percentage",
							discount_value: 10,
							min_order_amount: 0,
							is_active: 1,
						},
					],
				})
			}
			if (method === "ropi_pos_2.api.catalog.list_coupons") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: [] })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PromotionsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-add-promo]").trigger("click")
		expect(wrapper.find("[data-promo-sheet]").exists()).toBe(true)
		expect(wrapper.find("[data-promo-form]").exists()).toBe(true)
		expect(wrapper.find('[data-form-type="promo"]').classes()).toContain("is-active")

		// Switch from Promo to Kupon inside the create sheet.
		await wrapper.find('[data-form-type="coupon"]').trigger("click")
		expect(wrapper.find("[data-coupon-form]").exists()).toBe(true)
		expect(wrapper.find('[data-form-type="coupon"]').classes()).toContain("is-active")
		expect(wrapper.find('[data-tab="coupons"]').classes()).toContain("is-active")

		// Pressing Escape closes the full-body sheet.
		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
		await flushPromises()
		expect(wrapper.find("[data-promo-sheet]").exists()).toBe(false)

		// Editing an existing promo shows fixed badge instead of type switcher tabs.
		await wrapper.find('[data-tab="promos"]').trigger("click")
		await wrapper.find('[data-edit-promo="PRM-1"]').trigger("click")
		expect(wrapper.find("[data-promo-sheet]").exists()).toBe(true)
		expect(wrapper.find('[data-form-type="promo"]').exists()).toBe(false)
		expect(wrapper.find("[data-form-type-badge]").text()).toContain("Promo Otomatis")

		wrapper.unmount()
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

	test("Global Admin renders Supplier HQ badge and submits is_hq_supplier on save", async () => {
		seedUser("POS 2 Admin")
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
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: [] })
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

	test("Outlet Admin hides HQ toggle and submits local supplier without is_hq_supplier", async () => {
		seedUser("POS 2 Outlet Admin")
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.purchasing.save_supplier") {
				return jsonResponse({ message: { name: "SUP-LOC", ...body.data } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingSuppliersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-add-supplier]").trigger("click")
		expect(wrapper.find("[data-supplier-hq]").exists()).toBe(false)
		await wrapper.find("[data-supplier-name]").setValue("Supplier Tepung Lokal")
		await wrapper.find("[data-supplier-form]").trigger("submit")
		await flushPromises()

		const saveCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.purchasing.save_supplier",
		)
		expect(saveCall.body.data.supplier_name).toBe("Supplier Tepung Lokal")
		expect(saveCall.body.data).not.toHaveProperty("is_hq_supplier")
	})

	test("opens Manager global supplier in read-only sheet on row click", async () => {
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({
					message: [
						{
							name: "SUP-GLOBAL-HQ",
							supplier_name: "PT. JUARA ROTI INDONESIA",
							phone: "0215550000",
							address: "Jakarta",
							notes: "",
							is_hq_supplier: 1,
							is_global: 1,
							allowed_outlets: ["OUT-1"],
							allowed_outlet_count: 1,
							can_edit: 0,
							is_active: 1,
						},
					],
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingSuppliersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find("[data-scope-badge]").text()).toBe("Semua Outlet FRC")
		await wrapper.find('[data-supplier-row="SUP-GLOBAL-HQ"]').trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-global-readonly-notice]").exists()).toBe(true)
		expect(wrapper.find("[data-save-supplier]").exists()).toBe(false)
		expect(wrapper.find("[data-supplier-name]").attributes("disabled")).toBeDefined()
	})

	test("allows Global Admin to configure Allowed To Transact With and select all FRC outlets", async () => {
		setActivePinia(createPinia())
		seedUser("POS 2 Admin")
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({
					message: [
						{
							name: "SUP-HQ-GLOBAL",
							supplier_name: "PT. JUARA ROTI INDONESIA",
							phone: "",
							address: "",
							notes: "",
							is_hq_supplier: 1,
							is_global: 1,
							allowed_outlets: ["FRC-1"],
							allowed_outlet_count: 1,
							can_edit: 1,
							is_active: 1,
						},
					],
				})
			}
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({
					message: [
						{
							name: "FRC-1",
							outlet_code: "FRC-1",
							outlet_name: "Aceh (FRC)",
							is_active: 1,
							hq_bridge_mode: "Same-Site",
							hq_customer_name: "CUST-1",
						},
						{
							name: "FRC-2",
							outlet_code: "FRC-2",
							outlet_name: "Medan (FRC)",
							is_active: 1,
							hq_bridge_mode: "Same-Site",
							hq_customer_name: "CUST-2",
						},
						{
							name: "OUT-LOC",
							outlet_code: "OUT-LOC",
							outlet_name: "Outlet Lokal",
							is_active: 1,
							hq_bridge_mode: "Off",
							hq_customer_name: "",
						},
					],
				})
			}
			if (method === "ropi_pos_2.api.purchasing.save_supplier") {
				return jsonResponse({ message: { name: "SUP-HQ-GLOBAL", ...body.data } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingSuppliersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(
			calls.find((c) => c.method === "ropi_pos_2.api.purchasing.list_suppliers").body
				.include_all_global,
		).toBe(1)
		expect(wrapper.find("[data-scope-badge]").text()).toBe("Semua Outlet FRC")

		await wrapper.find('[data-supplier-row="SUP-HQ-GLOBAL"]').trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-all-frc-auto-hint]").exists()).toBe(true)
		expect(wrapper.find("[data-allowed-outlets-panel]").exists()).toBe(true)
		await wrapper.find("[data-select-all-frc]").trigger("click")
		await wrapper.find("[data-supplier-form]").trigger("submit")
		await flushPromises()

		const saveCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.purchasing.save_supplier",
		)
		expect(saveCall.body.data.allowed_outlets).toEqual(["FRC-1", "FRC-2"])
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
