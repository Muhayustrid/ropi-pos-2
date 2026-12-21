import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { nextTick } from "vue"

vi.mock("@/utils/print/printService", () => ({
	getDevicePrintSettings: vi.fn(() => ({
		adapter: "browser",
		paper_width: "58mm",
		auto_print_receipt: false,
		auto_print_kitchen_slip: false,
		show_queue_on_slip: true,
	})),
	printCustomerReceipt: vi.fn(() => Promise.resolve({ ok: true })),
	printKitchenSlip: vi.fn(() => Promise.resolve({ ok: true })),
}))

import CashierPage from "@/pages/CashierPage.vue"
import { useAuthStore } from "@/stores/auth"
import { PENDING_ATTEMPT_KEY, useCartStore } from "@/stores/cart"

function jsonResponse(body, status = 200) {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json" },
	})
}

function makeDeferred() {
	let resolve
	let reject
	const promise = new Promise((res, rej) => {
		resolve = res
		reject = rej
	})
	return { promise, resolve, reject }
}

function makeContext(roleLevel = "POS 2 Cashier", overrides = {}) {
	const outlets = overrides.outlets ?? [
		{ name: "OUT-1", outlet_name: "Outlet Utama", is_training: 0 },
		{ name: "OUT-2", outlet_name: "Outlet Cabang", is_training: 0 },
	]
	return {
		user: {
			name: "kasir@example.com",
			full_name: "Siti Kasir",
			email: "kasir@example.com",
			role_level: roleLevel,
			all_outlets: roleLevel === "POS 2 Admin",
			is_global_admin: roleLevel === "POS 2 Admin",
			...overrides.user,
		},
		branding: { app_name: "ROPI POS 2", app_logo: null },
		outlets,
		active_outlet:
			overrides.active_outlet === undefined ? outlets[0] : overrides.active_outlet,
		active_shift: overrides.active_shift ?? null,
		csrf_token: "csrf-cashier-page",
	}
}

function makeCatalog(outlet = "OUT-1", overrides = {}) {
	return {
		outlet: {
			name: outlet,
			outlet_name: outlet === "OUT-1" ? "Outlet Utama" : "Outlet Cabang",
			require_shift: 0,
			allow_negative_stock: 0,
			allow_cashier_manual_discount: 0,
			max_cashier_discount_pct: 0,
			enable_tax: 1,
			tax_label: "PB1",
			tax_pct: 10,
			enable_service_charge: 0,
			service_charge_label: "Service",
			service_charge_pct: 0,
			rounding_step: 100,
			is_training: 0,
			is_active: 1,
			...overrides.outlet,
		},
		categories: overrides.categories ?? [
			{
				name: "CAT-ROTI",
				outlet,
				category_name: "Roti Manis",
				color: "#0070cc",
				icon: "bakery_dining",
				sort_order: 1,
				is_active: 1,
			},
			{
				name: "CAT-UNSAFE",
				outlet,
				category_name: "Minuman",
				color: "#0f766e",
				icon: "evil_unknown_icon",
				sort_order: 2,
				is_active: 1,
			},
		],
		products: overrides.products ?? [
			{
				name: "PROD-COKLAT",
				outlet,
				product_name: "Roti Coklat",
				sku: "RC-01",
				barcode: "8991001",
				category: "CAT-ROTI",
				unit: "UNIT-PCS",
				unit_name: "Pcs",
				price: 12000,
				hpp: 5500,
				track_stock: 1,
				current_stock: 2,
				image: null,
				description: "Roti lembut isi coklat",
				sort_order: 1,
				is_active: 1,
			},
			{
				name: "PROD-KOPI",
				outlet,
				product_name: "Kopi Susu",
				sku: "KS-01",
				barcode: "8992002",
				category: "CAT-UNSAFE",
				unit: "UNIT-CUP",
				unit_name: "Cup",
				price: 18000,
				track_stock: 0,
				current_stock: 0,
				image: null,
				description: "",
				sort_order: 2,
				is_active: 1,
			},
			{
				name: "PROD-HABIS",
				outlet,
				product_name: "Roti Keju",
				sku: "RK-01",
				barcode: "8993003",
				category: "CAT-ROTI",
				unit: "UNIT-PCS",
				unit_name: "Pcs",
				price: 15000,
				track_stock: 1,
				current_stock: 0,
				image: null,
				description: "",
				sort_order: 3,
				is_active: 1,
			},
		],
		packages: overrides.packages ?? [
			{
				name: "PKG-1",
				outlet,
				package_name: "Paket Sarapan",
				category: "CAT-ROTI",
				base_price: 25000,
				image: null,
				description: "Roti + Kopi",
				is_active: 1,
				items: [{ name: "PI-1", product: "PROD-COKLAT", product_name: "Roti Coklat", qty: 1 }],
				groups: [
					{
						name: "PG-1",
						group_title: "Pilih Minuman",
						min_select: 1,
						max_select: 1,
						sort_order: 1,
					},
				],
				options: [
					{
						name: "PO-1",
						group_title: "Pilih Minuman",
						product: "PROD-KOPI",
						product_name: "Kopi Susu",
						extra_price: 3000,
						is_active: 1,
					},
				],
			},
		],
		payment_methods: overrides.payment_methods ?? [
			{
				name: "PM-TUNAI",
				outlet,
				method_name: "Tunai",
				payment_category: "Tunai",
				is_default: 1,
				icon: "payments",
				sort_order: 1,
				is_active: 1,
			},
			{
				name: "PM-QRIS",
				outlet,
				method_name: "QRIS",
				payment_category: "QRIS",
				is_default: 0,
				icon: "qr_code_2",
				sort_order: 2,
				is_active: 1,
			},
		],
		active_promos: overrides.active_promos ?? [],
		active_shift: overrides.active_shift ?? null,
	}
}

function makePreview(overrides = {}) {
	return {
		items: [],
		subtotal: 12000,
		discount_source: "None",
		promo: null,
		coupon: null,
		discount_label: "",
		discount_amount: 0,
		after_discount: 12000,
		service_charge_label: "Service",
		service_charge_pct: 5,
		service_charge_amount: 600,
		tax_label: "PB1",
		tax_pct: 10,
		tax_amount: 1260,
		pre_round_total: 13860,
		rounding_step: 100,
		rounding_adjustment: 40,
		grand_total: 13900,
		stock_warnings: [],
		...overrides,
	}
}

function parseCallArgs(call) {
	return JSON.parse(call[1].body)
}

function methodCalls(methodName) {
	return fetch.mock.calls.filter(([url]) => url === `/api/method/${methodName}`)
}

const mountedWrappers = []

async function mountCashier({ role = "POS 2 Cashier", contextOverrides = {}, handler } = {}) {
	const pinia = createPinia()
	setActivePinia(pinia)
	const auth = useAuthStore()
	auth.applyContext(makeContext(role, contextOverrides))
	const cart = useCartStore()

	fetch.mockImplementation(async (url, init) => {
		const args = init?.body ? JSON.parse(init.body) : {}
		if (handler) {
			const handled = await handler(url, args)
			if (handled !== undefined) {
				return handled
			}
		}
		if (url === "/api/method/ropi_pos_2.api.cashier.get_catalog") {
			return jsonResponse({ message: makeCatalog(args.outlet) })
		}
		if (url === "/api/method/ropi_pos_2.api.cashier.preview_checkout") {
			return jsonResponse({ message: makePreview() })
		}
		if (url === "/api/method/ropi_pos_2.api.catalog.list_customers") {
			return jsonResponse({ message: [] })
		}
		return jsonResponse({ message: {} })
	})

	const wrapper = mount(CashierPage, {
		global: {
			plugins: [pinia],
			stubs: { Teleport: true },
		},
		attachTo: document.body,
	})
	mountedWrappers.push(wrapper)
	await flushPromises()
	return { wrapper, auth, cart, pinia }
}

describe("CashierPage", () => {
	beforeEach(() => {
		localStorage.clear()
		globalThis.__ropiPos2DialogStack = []
		window.boot = { csrf_token: "csrf-cashier-page", user: "kasir@example.com" }
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		while (mountedWrappers.length) {
			mountedWrappers.pop()?.unmount()
		}
		globalThis.__ropiPos2DialogStack = []
		vi.useRealTimers()
		vi.unstubAllGlobals()
		document.body.innerHTML = ""
		delete window.boot
		localStorage.clear()
	})

	test("renders empty outlet state without fetching catalog when no active outlet", async () => {
		const { wrapper } = await mountCashier({
			contextOverrides: { outlets: [], active_outlet: null },
		})

		expect(methodCalls("ropi_pos_2.api.cashier.get_catalog")).toHaveLength(0)
		expect(wrapper.find("[data-cashier-empty-outlet]").exists()).toBe(true)
	})

	test("loads catalog, syncs activeShift, initializes cart, hides HPP, and clears cart synchronously on failed outlet switch", async () => {
		vi.useFakeTimers()
		const { wrapper, auth, cart } = await mountCashier({
			handler: (url, args) => {
				if (url === "/api/method/ropi_pos_2.api.cashier.get_catalog") {
					if (args.outlet === "OUT-1") {
						return jsonResponse({
							message: makeCatalog("OUT-1", {
								active_shift: {
									name: "SHIFT-OUT1",
									shift_label: "Pagi",
									status: "Open",
								},
							}),
						})
					}
					return jsonResponse(
						{ exc_type: "PermissionError", message: "Akses outlet ditolak." },
						403,
					)
				}
				return undefined
			},
		})

		expect(methodCalls("ropi_pos_2.api.cashier.get_catalog")).toHaveLength(1)
		expect(auth.activeShift?.name).toBe("SHIFT-OUT1")
		expect(cart.outletCode).toBe("OUT-1")
		expect(wrapper.text()).toContain("Roti Coklat")
		expect(wrapper.text()).not.toContain("5.500")
		expect(wrapper.text()).not.toContain("5500")

		// Add item to OUT-1 cart, then switch to OUT-2 before preview debounce fires.
		await wrapper.find('[data-product-card="PROD-COKLAT"]').trigger("click")
		expect(cart.items).toHaveLength(1)

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Cabang" }
		await nextTick()
		expect(cart.outletCode).toBe("OUT-2")
		expect(cart.items).toHaveLength(0)

		await flushPromises()
		await vi.advanceTimersByTimeAsync(500)
		await flushPromises()

		expect(methodCalls("ropi_pos_2.api.cashier.preview_checkout")).toHaveLength(0)
		expect(wrapper.text()).not.toContain("Roti Coklat")
		expect(wrapper.find('[role="alert"]').text()).toContain("Akses outlet ditolak.")
	})

	test("ignores stale get_catalog responses during rapid outlet switching", async () => {
		const out1 = makeDeferred()
		const out2 = makeDeferred()

		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(makeContext())

		fetch.mockImplementation((url, init) => {
			const args = JSON.parse(init.body)
			if (url === "/api/method/ropi_pos_2.api.cashier.get_catalog") {
				return args.outlet === "OUT-1" ? out1.promise : out2.promise
			}
			return Promise.resolve(jsonResponse({ message: {} }))
		})

		const wrapper = mount(CashierPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await nextTick()

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Cabang" }
		await nextTick()

		out2.resolve(
			jsonResponse({
				message: makeCatalog("OUT-2", {
					products: [
						{
							name: "PROD-OUT2",
							product_name: "Produk Cabang Dua",
							price: 9000,
							track_stock: 0,
							current_stock: 0,
							is_active: 1,
						},
					],
					packages: [],
					active_shift: { name: "SHIFT-OUT2", status: "Open" },
				}),
			}),
		)
		await flushPromises()

		out1.resolve(
			jsonResponse({
				message: makeCatalog("OUT-1", {
					active_shift: { name: "SHIFT-STALE", status: "Open" },
				}),
			}),
		)
		await flushPromises()

		expect(wrapper.text()).toContain("Produk Cabang Dua")
		expect(wrapper.text()).not.toContain("Roti Coklat")
		expect(auth.activeShift?.name).toBe("SHIFT-OUT2")
	})

	test("enforces shift gate when require_shift is 1 and unlocks after opening shift", async () => {
		const { wrapper, auth, cart } = await mountCashier({
			handler: (url) => {
				if (url === "/api/method/ropi_pos_2.api.cashier.get_catalog") {
					return jsonResponse({
						message: makeCatalog("OUT-1", {
							outlet: { require_shift: 1 },
							active_shift: null,
						}),
					})
				}
				if (url === "/api/method/ropi_pos_2.api.shifts.open_shift") {
					return jsonResponse({
						message: {
							name: "SHIFT-NEW",
							outlet: "OUT-1",
							shift_label: "Pagi",
							status: "Open",
						},
					})
				}
				return undefined
			},
		})

		expect(wrapper.find("[data-shift-gate]").exists()).toBe(true)
		await wrapper.find('[data-product-card="PROD-COKLAT"]').trigger("click")
		await nextTick()
		expect(cart.items).toHaveLength(1)
		expect(wrapper.find("[data-cashier-pay-btn]").attributes("disabled")).toBeDefined()

		await wrapper.find("[data-shift-gate-open]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-shift-form]").exists()).toBe(true)

		await wrapper.find("[data-shift-submit]").trigger("click")
		await flushPromises()

		expect(auth.activeShift?.name).toBe("SHIFT-NEW")
		expect(wrapper.find("[data-shift-gate]").exists()).toBe(false)
		expect(wrapper.find("[data-cashier-pay-btn]").attributes("disabled")).toBeUndefined()
	})

	test("shows stock badge only when track_stock is 1 and enforces negative stock policy", async () => {
		const { wrapper, cart } = await mountCashier()

		const tracked = wrapper.find('[data-product-card="PROD-COKLAT"]')
		const untracked = wrapper.find('[data-product-card="PROD-KOPI"]')
		const outOfStock = wrapper.find('[data-product-card="PROD-HABIS"]')

		expect(tracked.find("[data-stock-badge]").text()).toContain("Stok: 2")
		expect(untracked.find("[data-stock-badge]").exists()).toBe(false)
		expect(outOfStock.find("[data-stock-badge]").text()).toContain("Habis")
		expect(outOfStock.attributes("disabled")).toBeDefined()

		await outOfStock.trigger("click")
		expect(cart.items).toHaveLength(0)

		await tracked.trigger("click")
		await tracked.trigger("click")
		await nextTick()
		expect(cart.items[0].qty).toBe(2)
		expect(wrapper.find('[data-product-card="PROD-COKLAT"]').attributes("disabled")).toBeDefined()

		// Stepper + button must also disable once cart qty hits availableStock.
		const incBtn = wrapper.find(`[data-cart-inc="${cart.items[0].lineKey}"]`)
		expect(incBtn.attributes("disabled")).toBeDefined()

		// Also allow adding out-of-stock item when allow_negative_stock is 1.
		wrapper.unmount()
		const allowed = await mountCashier({
			handler: (url) => {
				if (url === "/api/method/ropi_pos_2.api.cashier.get_catalog") {
					return jsonResponse({
						message: makeCatalog("OUT-1", {
							outlet: { allow_negative_stock: 1 },
						}),
					})
				}
				return undefined
			},
		})
		const habisAllowed = allowed.wrapper.find('[data-product-card="PROD-HABIS"]')
		expect(habisAllowed.attributes("disabled")).toBeUndefined()
		await habisAllowed.trigger("click")
		expect(allowed.cart.items[0].product).toBe("PROD-HABIS")
		expect(allowed.cart.items[0].qty).toBe(1)
	})

	test("supports search filtering, exact barcode/SKU Enter instant-add, view/sort toggles, and category validation", async () => {
		const { wrapper, cart } = await mountCashier()

		// Unknown category icon falls back to "category".
		const unsafePill = wrapper.find('[data-category-pill="CAT-UNSAFE"]')
		expect(unsafePill.find(".ms").text()).toBe("category")
		expect(wrapper.find('[data-category-pill="CAT-ROTI"] .ms').text()).toBe("bakery_dining")

		// Category filter: Paket
		await wrapper.find('[data-category-pill="PACKAGE"]').trigger("click")
		expect(wrapper.find('[data-package-card="PKG-1"]').exists()).toBe(true)
		expect(wrapper.find('[data-product-card="PROD-COKLAT"]').exists()).toBe(false)

		// Back to Semua + search filter
		await wrapper.find('[data-category-pill="ALL"]').trigger("click")
		const searchInput = wrapper.find("[data-cashier-search]")
		await searchInput.setValue("kopi")
		expect(wrapper.find('[data-product-card="PROD-KOPI"]').exists()).toBe(true)
		expect(wrapper.find('[data-product-card="PROD-COKLAT"]').exists()).toBe(false)

		// Exact case-insensitive barcode instant-add clears search input.
		await searchInput.setValue("rc-01")
		await searchInput.trigger("keydown", { key: "Enter" })
		await nextTick()
		expect(cart.items.some((item) => item.product === "PROD-COKLAT" && item.qty === 1)).toBe(true)
		expect(searchInput.element.value).toBe("")

		// Out-of-stock exact barcode warns and clears search input.
		await searchInput.setValue("8993003")
		await searchInput.trigger("keydown", { key: "Enter" })
		await nextTick()
		expect(cart.items.some((item) => item.product === "PROD-HABIS")).toBe(false)
		expect(searchInput.element.value).toBe("")
		expect(wrapper.text()).toContain("Stok")

		// Grid/List toggle aria-pressed
		const listBtn = wrapper.find("[data-view-list]")
		const gridBtn = wrapper.find("[data-view-grid]")
		expect(gridBtn.attributes("aria-pressed")).toBe("true")
		await listBtn.trigger("click")
		expect(listBtn.attributes("aria-pressed")).toBe("true")
		expect(wrapper.find("[data-catalog-items]").classes()).toContain("is-list")

		// Sort A-Z / Z-A toggle
		const sortBtn = wrapper.find("[data-sort-toggle]")
		await sortBtn.trigger("click")
		const namesDesc = wrapper
			.findAll("[data-product-name]")
			.map((node) => node.text())
		expect(namesDesc[0]).toBe("Roti Keju")
	})

	test("opens PackageBuilderDialog from package card and adds configured package to cart", async () => {
		const { wrapper, cart } = await mountCashier()

		await wrapper.find('[data-package-card="PKG-1"]').trigger("click")
		await flushPromises()
		await wrapper.find('[data-pkg-option="PO-1"]').trigger("click")
		await wrapper.find("[data-pkg-note]").setValue("Tanpa es")
		await wrapper.find("[data-pkg-confirm]").trigger("click")
		await flushPromises()

		expect(cart.items).toHaveLength(1)
		expect(cart.items[0].is_package).toBe(1)
		expect(cart.items[0].package).toBe("PKG-1")
		expect(cart.items[0].unit_price).toBe(28000)
		expect(wrapper.text()).toContain("Kopi Susu")
		expect(wrapper.text()).toContain("Tanpa es")
	})

	test("supports customer picker search, inline create with data wrapper, reset to Walk-in, and buyer_name", async () => {
		const { wrapper, cart } = await mountCashier({
			handler: (url, args) => {
				if (url === "/api/method/ropi_pos_2.api.catalog.list_customers") {
					return jsonResponse({
						message: [
							{ name: "CUST-1", customer_name: "Budi Santoso", phone: "0811111111" },
						],
					})
				}
				if (url === "/api/method/ropi_pos_2.api.catalog.save_customer") {
					return jsonResponse({
						message: {
							name: "CUST-NEW",
							customer_name: args.data.customer_name,
							phone: args.data.phone,
						},
					})
				}
				return undefined
			},
		})

		expect(wrapper.find("[data-selected-customer]").text()).toContain("Walk-in")
		await wrapper.find("[data-buyer-name-input]").setValue("Meja 4")
		expect(cart.buyerName).toBe("Meja 4")

		await wrapper.find("[data-open-customer-picker]").trigger("click")
		await flushPromises()
		expect(methodCalls("ropi_pos_2.api.catalog.list_customers")).toHaveLength(1)

		await wrapper.find('[data-customer-option="CUST-1"]').trigger("click")
		await flushPromises()
		expect(cart.customer).toBe("CUST-1")
		expect(cart.customerName).toBe("Budi Santoso")

		await wrapper.find("[data-clear-customer]").trigger("click")
		expect(cart.customer).toBeNull()
		expect(wrapper.find("[data-selected-customer]").text()).toContain("Walk-in")

		// Inline create customer
		await wrapper.find("[data-open-customer-picker]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-toggle-create-customer]").trigger("click")
		await wrapper.find("[data-new-customer-name]").setValue("Rina Wijaya")
		await wrapper.find("[data-new-customer-phone]").setValue("0822222222")
		await wrapper.find("[data-save-new-customer]").trigger("click")
		await flushPromises()

		const saveCall = methodCalls("ropi_pos_2.api.catalog.save_customer")[0]
		expect(parseCallArgs(saveCall)).toEqual({
			outlet: "OUT-1",
			data: { customer_name: "Rina Wijaya", phone: "0822222222" },
		})
		expect(cart.customer).toBe("CUST-NEW")
		expect(cart.customerName).toBe("Rina Wijaya")
	})

	test("enforces manual discount visibility rules and non-stackable coupon/manual mutual exclusivity", async () => {
		// Cashier with disallowed manual discount (default)
		const restricted = await mountCashier()
		expect(restricted.wrapper.find("[data-manual-discount-section]").exists()).toBe(false)
		restricted.wrapper.unmount()

		// Cashier with allow_cashier_manual_discount=1 and max_cashier_discount_pct=0 -> still hidden
		const zeroCap = await mountCashier({
			handler: (url) => {
				if (url === "/api/method/ropi_pos_2.api.cashier.get_catalog") {
					return jsonResponse({
						message: makeCatalog("OUT-1", {
							outlet: { allow_cashier_manual_discount: 1, max_cashier_discount_pct: 0 },
						}),
					})
				}
				return undefined
			},
		})
		expect(zeroCap.wrapper.find("[data-manual-discount-section]").exists()).toBe(false)
		zeroCap.wrapper.unmount()

		// Cashier with allow=1 and max=10 -> visible
		const allowed = await mountCashier({
			handler: (url) => {
				if (url === "/api/method/ropi_pos_2.api.cashier.get_catalog") {
					return jsonResponse({
						message: makeCatalog("OUT-1", {
							outlet: { allow_cashier_manual_discount: 1, max_cashier_discount_pct: 10 },
						}),
					})
				}
				if (url === "/api/method/ropi_pos_2.api.cashier.preview_checkout") {
					return jsonResponse({
						message: makePreview({
							discount_source: "Promo",
							discount_label: "Promo Pagi",
							discount_amount: 1200,
						}),
					})
				}
				return undefined
			},
		})
		expect(allowed.wrapper.find("[data-manual-discount-section]").exists()).toBe(true)

		await allowed.wrapper.find('[data-product-card="PROD-COKLAT"]').trigger("click")
		await allowed.cart.refreshPreview("OUT-1")
		await flushPromises()
		expect(allowed.wrapper.find("[data-auto-promo-pill]").text()).toContain("Promo Pagi")

		// Apply coupon clears manual discount
		await allowed.wrapper.find("[data-coupon-input]").setValue("hemat10")
		await allowed.wrapper.find("[data-coupon-apply]").trigger("click")
		await flushPromises()
		expect(allowed.cart.discountMode).toBe("coupon")
		expect(allowed.cart.couponCode).toBe("HEMAT10")

		// Apply manual discount clears coupon
		await allowed.wrapper.find("[data-manual-type-amount]").trigger("click")
		await allowed.wrapper.find("[data-manual-value-input]").setValue("2.000")
		await allowed.wrapper.find("[data-manual-apply]").trigger("click")
		await flushPromises()
		expect(allowed.cart.discountMode).toBe("manual")
		expect(allowed.cart.couponCode).toBe("")
		expect(allowed.cart.manualDiscountType).toBe("amount")
		expect(allowed.cart.manualDiscountValue).toBe(2000)

		// Remove manual discount resets to auto
		await allowed.wrapper.find("[data-manual-clear]").trigger("click")
		await flushPromises()
		expect(allowed.cart.discountMode).toBe("auto")
		allowed.wrapper.unmount()

		// Manager sees manual discount even when cashier flag is 0
		const manager = await mountCashier({ role: "POS 2 Manager" })
		expect(manager.wrapper.find("[data-manual-discount-section]").exists()).toBe(true)
	})

	test("debounces preview_checkout by 180ms, shows totals and previewError, and clears timer on unmount", async () => {
		vi.useFakeTimers()
		const { wrapper } = await mountCashier({
			handler: (url, args) => {
				if (url === "/api/method/ropi_pos_2.api.cashier.preview_checkout") {
					if (args.payload?.coupon_code === "BAD") {
						return jsonResponse(
							{ exc_type: "ValidationError", message: "Kupon tidak valid." },
							417,
						)
					}
					return jsonResponse({ message: makePreview() })
				}
				return undefined
			},
		})

		await wrapper.find('[data-product-card="PROD-COKLAT"]').trigger("click")
		await nextTick()
		expect(methodCalls("ropi_pos_2.api.cashier.preview_checkout")).toHaveLength(0)

		await vi.advanceTimersByTimeAsync(180)
		await flushPromises()
		expect(methodCalls("ropi_pos_2.api.cashier.preview_checkout")).toHaveLength(1)
		expect(wrapper.find("[data-cart-grand-total]").text()).toContain("13.900")
		expect(wrapper.text()).toContain("PB1")
		expect(wrapper.text()).toContain("Rp 40")

		// Invalid coupon shows previewError notice
		await wrapper.find("[data-coupon-input]").setValue("BAD")
		await wrapper.find("[data-coupon-apply]").trigger("click")
		await flushPromises()
		expect(wrapper.find('[data-cart-preview-error]').text()).toContain("Kupon tidak valid.")

		// Unmount before debounce fires must cancel pending call
		await wrapper.find('[data-product-card="PROD-KOPI"]').trigger("click")
		await nextTick()
		const callsBeforeUnmount = methodCalls("ropi_pos_2.api.cashier.preview_checkout").length
		wrapper.unmount()
		await vi.advanceTimersByTimeAsync(500)
		await flushPromises()
		expect(methodCalls("ropi_pos_2.api.cashier.preview_checkout")).toHaveLength(callsBeforeUnmount)
	})

	test("auto-opens PendingRecoveryDialog, keeps 4xx rejection visible after pendingAttempt clears, and opens CheckoutDialog Success View on @recovered", async () => {
		const pending = {
			outlet: "OUT-1",
			client_request_id: "req-abc-123",
			created_at: "2026-12-21T08:00:00Z",
			payload: { client_request_id: "req-abc-123", items: [{ product: "PROD-COKLAT", qty: 1 }] },
			total: 12000,
			item_count: 1,
			payment_method_name: "Tunai",
		}
		localStorage.setItem(PENDING_ATTEMPT_KEY, JSON.stringify({ "OUT-1": pending }))

		// Case 1: 4xx retry rejection clears cart.pendingAttempt, but dialog MUST stay open.
		const rejected = await mountCashier({
			handler: (url) => {
				if (url === "/api/method/ropi_pos_2.api.cashier.submit_order") {
					return jsonResponse(
						{ exc_type: "ValidationError", message: "Stok sudah habis di server." },
						417,
					)
				}
				return undefined
			},
		})
		expect(rejected.wrapper.find("[data-recovery-retry]").exists()).toBe(true)
		await rejected.wrapper.find("[data-recovery-retry]").trigger("click")
		await flushPromises()

		expect(rejected.cart.pendingAttempt).toBeNull()
		expect(rejected.wrapper.find("[data-recovery-dismiss]").exists()).toBe(true)
		expect(rejected.wrapper.text()).toContain("Stok sudah habis di server.")
		await rejected.wrapper.find("[data-recovery-dismiss]").trigger("click")
		await flushPromises()
		expect(rejected.wrapper.find("[data-recovery-dismiss]").exists()).toBe(false)
		rejected.wrapper.unmount()

		// Case 2: @recovered opens CheckoutDialog Success View and refreshes catalog silently.
		localStorage.setItem(PENDING_ATTEMPT_KEY, JSON.stringify({ "OUT-1": pending }))
		let catalogCalls = 0
		const recovered = await mountCashier({
			handler: (url) => {
				if (url === "/api/method/ropi_pos_2.api.cashier.get_catalog") {
					catalogCalls += 1
					return jsonResponse({
						message: makeCatalog("OUT-1", {
							products: [
								{
									name: "PROD-COKLAT",
									product_name: "Roti Coklat",
									price: 12000,
									track_stock: 1,
									current_stock: catalogCalls === 1 ? 2 : 1,
									is_active: 1,
								},
							],
						}),
					})
				}
				if (url === "/api/method/ropi_pos_2.api.cashier.check_order_attempt") {
					return jsonResponse({
						message: {
							found: true,
							order: {
								name: "ORD-REC-1",
								order_no: "OUT-1-0001",
								grand_total: 12000,
								payment_category: "Tunai",
								payment_method_name: "Tunai",
								tender_amount: 20000,
								change_amount: 8000,
								queue_number: 5,
							},
						},
					})
				}
				return undefined
			},
		})

		await recovered.wrapper.find("[data-recovery-check]").trigger("click")
		await flushPromises()

		expect(recovered.wrapper.find("[data-checkout-success]").exists()).toBe(true)
		expect(recovered.wrapper.text()).toContain("OUT-1-0001")
		expect(catalogCalls).toBe(2)
		expect(recovered.wrapper.find('[data-product-card="PROD-COKLAT"] [data-stock-badge]').text()).toContain("Stok: 1")
	})

	test("switches CheckoutDialog to PendingRecoveryDialog on ambiguous failure and refreshes catalog on completed order", async () => {
		let submitCount = 0
		let catalogCount = 0
		const { wrapper } = await mountCashier({
			handler: (url) => {
				if (url === "/api/method/ropi_pos_2.api.cashier.get_catalog") {
					catalogCount += 1
					return jsonResponse({
						message: makeCatalog("OUT-1", {
							products: [
								{
									name: "PROD-COKLAT",
									product_name: "Roti Coklat",
									price: 12000,
									track_stock: 1,
									current_stock: catalogCount === 1 ? 2 : 1,
									is_active: 1,
								},
							],
						}),
					})
				}
				if (url === "/api/method/ropi_pos_2.api.cashier.submit_order") {
					submitCount += 1
					if (submitCount === 1) {
						return jsonResponse({ message: "Gateway error" }, 502)
					}
					return jsonResponse({
						message: {
							order: {
								name: "ORD-OK-1",
								order_no: "OUT-1-0002",
								grand_total: 13900,
								payment_category: "QRIS",
								payment_method_name: "QRIS",
							},
						},
					})
				}
				return undefined
			},
		})

		await wrapper.find('[data-product-card="PROD-COKLAT"]').trigger("click")
		await wrapper.find("[data-cashier-pay-btn]").trigger("click")
		await flushPromises()

		await wrapper.find('[data-payment-method="PM-QRIS"]').trigger("click")
		await wrapper.find("[data-checkout-submit]").trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-recovery-retry]").exists()).toBe(true)
		await wrapper.find("[data-recovery-retry]").trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-checkout-success]").exists()).toBe(true)
		expect(catalogCount).toBe(2)

		// Close and complete a fresh order directly via CheckoutDialog @completed
		await wrapper.find("[data-checkout-new-order]").trigger("click")
		await flushPromises()
		await wrapper.find('[data-product-card="PROD-COKLAT"]').trigger("click")
		await wrapper.find("[data-cashier-pay-btn]").trigger("click")
		await flushPromises()
		await wrapper.find('[data-payment-method="PM-QRIS"]').trigger("click")
		await wrapper.find("[data-checkout-submit]").trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-checkout-success]").exists()).toBe(true)
		expect(catalogCount).toBe(3)
	})

	test("toggles mobile cart bottom sheet via summary bar, backdrop, close button, and Escape", async () => {
		const { wrapper } = await mountCashier()
		await wrapper.find('[data-product-card="PROD-COKLAT"]').trigger("click")
		await nextTick()

		const bar = wrapper.find("[data-mobile-cart-bar]")
		expect(bar.exists()).toBe(true)
		expect(bar.text()).toContain("1 item")

		await bar.trigger("click")
		expect(wrapper.find("[data-cashier-cart-pane]").classes()).toContain("is-mobile-open")

		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
		await nextTick()
		expect(wrapper.find("[data-cashier-cart-pane]").classes()).not.toContain("is-mobile-open")

		await bar.trigger("click")
		await wrapper.find("[data-mobile-cart-backdrop]").trigger("click")
		expect(wrapper.find("[data-cashier-cart-pane]").classes()).not.toContain("is-mobile-open")

		await bar.trigger("click")
		await wrapper.find("[data-mobile-cart-close]").trigger("click")
		expect(wrapper.find("[data-cashier-cart-pane]").classes()).not.toContain("is-mobile-open")
	})

	test("does not overwrite auth.activeShift modified while get_catalog is in flight", async () => {
		const catalogDef = makeDeferred()
		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(makeContext("POS 2 Cashier", { active_shift: null }))

		fetch.mockImplementation((url) => {
			if (url === "/api/method/ropi_pos_2.api.cashier.get_catalog") {
				return catalogDef.promise
			}
			return Promise.resolve(jsonResponse({ message: {} }))
		})

		const wrapper = mount(CashierPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await nextTick()

		// Simulate AppShell opening a shift while get_catalog is still in flight.
		auth.activeShift = { name: "SHIFT-APPSHELL", status: "Open" }
		catalogDef.resolve(jsonResponse({ message: makeCatalog("OUT-1", { active_shift: null }) }))
		await flushPromises()
		expect(auth.activeShift?.name).toBe("SHIFT-APPSHELL")

		// Also cover open-then-close back to null while get_catalog is in flight.
		const pinia2 = createPinia()
		setActivePinia(pinia2)
		const auth2 = useAuthStore()
		auth2.applyContext(makeContext("POS 2 Cashier", { active_shift: null }))
		const catalogDef2 = makeDeferred()
		fetch.mockImplementation((url) => {
			if (url === "/api/method/ropi_pos_2.api.cashier.get_catalog") {
				return catalogDef2.promise
			}
			return Promise.resolve(jsonResponse({ message: {} }))
		})
		const w2 = mount(CashierPage, {
			global: { plugins: [pinia2], stubs: { Teleport: true } },
		})
		await nextTick()
		auth2.activeShift = { name: "SHIFT-TEMP", status: "Open" }
		auth2.activeShift = null
		catalogDef2.resolve(
			jsonResponse({
				message: makeCatalog("OUT-1", {
					active_shift: { name: "SHIFT-STALE", status: "Open" },
				}),
			}),
		)
		await flushPromises()
		expect(auth2.activeShift).toBeNull()
		wrapper.unmount()
		w2.unmount()
	})

	test("handles customer picker search-to-create race, mid-save outlet switch, and missing created.name", async () => {
		vi.useFakeTimers()
		const saveDef = makeDeferred()
		let saveMode = "ok"
		const { wrapper, auth, cart } = await mountCashier({
			handler: (url, args) => {
				if (url === "/api/method/ropi_pos_2.api.catalog.list_customers") {
					return jsonResponse({ message: [] })
				}
				if (url === "/api/method/ropi_pos_2.api.catalog.save_customer") {
					if (saveMode === "missing-name") {
						return jsonResponse({ message: { customer_name: "Tanpa ID" } })
					}
					if (saveMode === "deferred") {
						return saveDef.promise
					}
					return jsonResponse({
						message: {
							name: "CUST-FAST",
							customer_name: args.data.customer_name,
						},
					})
				}
				return undefined
			},
		})

		// Search then switch to create form and save within 180ms: debounced search must not fire.
		await wrapper.find("[data-open-customer-picker]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-customer-search-input]").setValue("Sari")
		await wrapper.find("[data-toggle-create-customer]").trigger("click")
		await wrapper.find("[data-save-new-customer]").trigger("click")
		await vi.advanceTimersByTimeAsync(250)
		await flushPromises()

		expect(methodCalls("ropi_pos_2.api.catalog.list_customers")).toHaveLength(1)
		expect(cart.customer).toBe("CUST-FAST")
		expect(cart.customerName).toBe("Sari")

		// Missing created.name keeps dialog open and displays error without overwriting existing customer.
		saveMode = "missing-name"
		await wrapper.find("[data-open-customer-picker]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-toggle-create-customer]").trigger("click")
		await wrapper.find("[data-new-customer-name]").setValue("Tanpa ID")
		await wrapper.find("[data-save-new-customer]").trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-save-new-customer]").exists()).toBe(true)
		expect(wrapper.find('[role="alert"]').exists()).toBe(true)
		expect(cart.customer).toBe("CUST-FAST")

		// Outlet switch mid-save_customer resets saving state and drops stale response.
		saveMode = "deferred"
		await wrapper.find("[data-save-new-customer]").trigger("click")
		await nextTick()
		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Cabang" }
		await flushPromises()
		saveDef.resolve(jsonResponse({ message: { name: "CUST-STALE", customer_name: "Stale" } }))
		await flushPromises()

		expect(cart.customer).toBeNull()
		await wrapper.find("[data-open-customer-picker]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-toggle-create-customer]").trigger("click")
		expect(wrapper.find("[data-save-new-customer]").attributes("disabled")).toBeUndefined()
	})

	test("ignores Escape on mobile cart sheet when a nested aria-modal dialog is open", async () => {
		const { wrapper } = await mountCashier()
		await wrapper.find("[data-mobile-cart-bar]").trigger("click")
		await nextTick()
		expect(wrapper.find("[data-cashier-cart-pane]").classes()).toContain("is-mobile-open")

		const modal = document.createElement("div")
		modal.setAttribute("aria-modal", "true")
		document.body.appendChild(modal)

		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
		await nextTick()
		expect(wrapper.find("[data-cashier-cart-pane]").classes()).toContain("is-mobile-open")

		modal.remove()
		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
		await nextTick()
		expect(wrapper.find("[data-cashier-cart-pane]").classes()).not.toContain("is-mobile-open")
	})

	test("blocks +1 on fractional stock, renders negative rounding, and ignores inactive or ambiguous barcode Enter", async () => {
		const { wrapper, cart } = await mountCashier({
			handler: (url) => {
				if (url === "/api/method/ropi_pos_2.api.cashier.get_catalog") {
					return jsonResponse({
						message: makeCatalog("OUT-1", {
							products: [
								{
									name: "PROD-FRAC",
									product_name: "Kue Basah",
									sku: "DUP-1",
									barcode: "111",
									price: 10000,
									track_stock: 1,
									current_stock: 1.5,
									is_active: 1,
								},
								{
									name: "PROD-DUP",
									product_name: "Kue Kering",
									sku: "DUP-1",
									barcode: "222",
									price: 12000,
									track_stock: 0,
									current_stock: 0,
									is_active: 1,
								},
								{
									name: "PROD-INACT",
									product_name: "Produk Nonaktif",
									sku: "OFF-1",
									barcode: "999",
									price: 8000,
									track_stock: 0,
									current_stock: 0,
									is_active: 0,
								},
							],
							packages: [],
						}),
					})
				}
				if (url === "/api/method/ropi_pos_2.api.cashier.preview_checkout") {
					return jsonResponse({
						message: makePreview({
							rounding_adjustment: -40,
							grand_total: 9960,
						}),
					})
				}
				return undefined
			},
		})

		const searchInput = wrapper.find("[data-cashier-search]")
		// Ambiguous SKU match (2 active products share DUP-1) must be ignored.
		await searchInput.setValue("dup-1")
		await searchInput.trigger("keydown", { key: "Enter" })
		await nextTick()
		expect(cart.items).toHaveLength(0)

		// Inactive barcode match must be ignored.
		await searchInput.setValue("999")
		await searchInput.trigger("keydown", { key: "Enter" })
		await nextTick()
		expect(cart.items).toHaveLength(0)

		// Clear search before clicking PROD-FRAC card.
		await searchInput.setValue("")
		await nextTick()

		// Fractional stock 1.5: adding 1 succeeds, then +1 must be blocked (1 + 1 > 1.5).
		await wrapper.find('[data-product-card="PROD-FRAC"]').trigger("click")
		await cart.refreshPreview("OUT-1")
		await flushPromises()
		expect(cart.items).toHaveLength(1)
		expect(wrapper.find('[data-product-card="PROD-FRAC"]').attributes("disabled")).toBeDefined()
		expect(wrapper.find(`[data-cart-inc="${cart.items[0].lineKey}"]`).attributes("disabled")).toBeDefined()
		expect(wrapper.text()).toContain("-Rp 40")
	})
})
