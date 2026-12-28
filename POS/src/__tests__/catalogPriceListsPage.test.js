import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import CatalogPriceListsPage from "@/pages/CatalogPriceListsPage.vue"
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

function seedManager(outletName = "OUT-FRC-1", displayName = "FRC Aceh") {
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: "manager@example.com",
			full_name: "Manajer FRC",
			role_level: "POS 2 Manager",
		},
		outlets: [{ name: outletName, outlet_name: displayName }],
		active_outlet: { name: outletName, outlet_name: displayName },
		csrf_token: "csrf-pl-test",
	})
	return auth
}

describe("CatalogPriceListsPage", () => {
	let pinia

	beforeEach(() => {
		pinia = createPinia()
		setActivePinia(pinia)
		seedManager()
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("displays clean active banner without Harga Dasar, uses Tersimpan status, and toggles active PL in 1 click", async () => {
		const calls = []
		let active = null
		const lists = [
			{
				name: "PL-WEEKEND",
				outlet: "OUT-FRC-1",
				price_list_name: "Harga Akhir Pekan",
				notes: "Sabtu & Minggu",
				is_active: 1,
				item_count: 2,
				is_current: 0,
			},
			{
				name: "PL-EVENT",
				outlet: "OUT-FRC-1",
				price_list_name: "Harga Event",
				notes: "",
				is_active: 1,
				item_count: 1,
				is_current: 0,
			},
		]

		fetch.mockImplementation((url, options) => {
			const method = parseMethod(url)
			const body = parseBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.catalog.list_price_lists") {
				return Promise.resolve(
					jsonResponse({
						message: {
							active_price_list: active,
							reference_price_list: active || { name: "PL-WEEKEND", price_list_name: "Harga Akhir Pekan" },
							items: lists.map((row) => ({
								...row,
								is_current: active?.name === row.name ? 1 : 0,
							})),
						},
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.set_active_price_list") {
				const target = body.price_list || ""
				const found = lists.find((row) => row.name === target)
				active = found ? { name: found.name, price_list_name: found.price_list_name } : null
				return Promise.resolve(jsonResponse({ message: { active_price_list: active } }))
			}
			return Promise.resolve(jsonResponse({ message: [] }))
		})

		const wrapper = mount(CatalogPriceListsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.text()).not.toContain("Harga Dasar")
		expect(wrapper.find("[data-filter-inactive]").exists()).toBe(false)
		const banner = wrapper.find("[data-active-price-list-banner]")
		expect(banner.text()).toContain("Belum Ada Price List Aktif")
		expect(banner.text()).toContain("Belum Aktif")
		expect(wrapper.find("[data-deactivate-price-list]").exists()).toBe(false)
		expect(wrapper.find('[data-price-list-row="PL-WEEKEND"]').text()).toContain("Tersimpan")

		// 1-click shortcut activate
		await wrapper.find('[data-activate-price-list="PL-WEEKEND"]').trigger("click")
		await flushPromises()
		expect(
			calls.find((c) => c.method === "ropi_pos_2.api.catalog.set_active_price_list").body,
		).toEqual({
			outlet: "OUT-FRC-1",
			price_list: "PL-WEEKEND",
		})
		expect(wrapper.find("[data-active-price-list-banner]").text()).toContain("Harga Akhir Pekan")
		expect(wrapper.find("[data-deactivate-price-list]").exists()).toBe(true)

		// 1-click deactivate at Cashier
		await wrapper.find("[data-deactivate-price-list]").trigger("click")
		await flushPromises()
		expect(
			calls.filter((c) => c.method === "ropi_pos_2.api.catalog.set_active_price_list").at(-1).body,
		).toEqual({
			outlet: "OUT-FRC-1",
			price_list: "",
		})
		expect(wrapper.find("[data-active-price-list-banner]").text()).toContain("Belum Ada Price List Aktif")
	})

	test("shows Harga Sebelumnya from active/reference PL on create, preserves it on copy-from, and saves blank vs 0 cleanly", async () => {
		const calls = []
		fetch.mockImplementation((url, options) => {
			const method = parseMethod(url)
			const body = parseBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.catalog.list_price_lists") {
				return Promise.resolve(
					jsonResponse({
						message: {
							active_price_list: { name: "PL-ACTIVE", price_list_name: "Harga Normal" },
							reference_price_list: { name: "PL-ACTIVE", price_list_name: "Harga Normal" },
							items: [
								{
									name: "PL-ACTIVE",
									outlet: "OUT-FRC-1",
									price_list_name: "Harga Normal",
									notes: "",
									is_active: 1,
									item_count: 1,
									is_current: 1,
								},
								{
									name: "PL-BASE",
									outlet: "OUT-FRC-1",
									price_list_name: "Harga Mall",
									notes: "",
									is_active: 1,
									item_count: 1,
									is_current: 0,
								},
							],
						},
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(
					jsonResponse({
						message: [
							{ name: "PROD-1", product_name: "Roti Butter", show_in_pos: 1, is_active: 1 },
							{ name: "PROD-2", product_name: "Air Mineral", show_in_pos: 1, is_active: 1 },
							{ name: "PROD-3", product_name: "Roti Keju", show_in_pos: 1, is_active: 1 },
						],
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.list_packages") {
				return Promise.resolve(
					jsonResponse({
						message: [{ name: "PKG-1", package_name: "Paket Sarapan", is_active: 1 }],
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.get_price_list") {
				if (body.name === "PL-ACTIVE") {
					return Promise.resolve(
						jsonResponse({
							message: {
								name: "PL-ACTIVE",
								price_list_name: "Harga Normal",
								is_active: 1,
								is_current: 1,
								items: [{ item_type: "Product", product: "PROD-1", package: null, price: 10000 }],
							},
						}),
					)
				}
				return Promise.resolve(
					jsonResponse({
						message: {
							name: "PL-BASE",
							price_list_name: "Harga Mall",
							is_active: 1,
							is_current: 0,
							items: [{ item_type: "Product", product: "PROD-1", package: null, price: 15000 }],
						},
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.save_price_list") {
				return Promise.resolve(
					jsonResponse({
						message: {
							name: "PL-NEW",
							price_list_name: body.data.price_list_name,
							is_active: 1,
							is_current: 1,
							items: body.data.items,
							active_price_list: { name: "PL-NEW", price_list_name: body.data.price_list_name },
						},
					}),
				)
			}
			return Promise.resolve(jsonResponse({ message: [] }))
		})

		const wrapper = mount(CatalogPriceListsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-add-price-list]").trigger("click")
		await flushPromises()

		expect(wrapper.text()).not.toContain("Harga Dasar")
		expect(wrapper.text()).toContain("Harga Sebelumnya")
		expect(wrapper.text()).toContain("Harga Jual (Rp)")
		expect(wrapper.find('[data-pl-prev-price="Product:PROD-1"]').text()).toContain("10.000")
		expect(wrapper.find('[data-pl-prev-price="Product:PROD-2"]').text().trim()).toBe("-")

		expect(wrapper.find("[data-sheet-back]").exists()).toBe(true)
		expect(wrapper.find("[data-pl-save]").exists()).toBe(true)
		expect(wrapper.find("[data-pl-save-activate]").exists()).toBe(false)

		// Empty name shows sticky error and blocks save.
		await wrapper.find("[data-price-list-form]").trigger("submit")
		await flushPromises()
		expect(wrapper.find(".sticky-form-error").text()).toContain("Nama price list wajib diisi")
		expect(calls.some((c) => c.method === "ropi_pos_2.api.catalog.save_price_list")).toBe(false)

		await wrapper.find("[data-pl-name]").setValue("Harga Pameran")

		// Copy from PL-BASE pre-fills PROD-1 = 15000 WITHOUT overwriting Harga Sebelumnya (10.000).
		await wrapper.find("[data-pl-copy-from]").setValue("PL-BASE")
		await flushPromises()
		expect(wrapper.find('[data-pl-item-price="Product:PROD-1"]').element.value).toBe("15.000")
		expect(wrapper.find('[data-pl-prev-price="Product:PROD-1"]').text()).toContain("10.000")

		// Set PROD-2 = 0 (free) and PKG-1 = 29000; leave PROD-3 blank (hidden in Cashier).
		const freeInput = wrapper.find('[data-pl-item-price="Product:PROD-2"]')
		freeInput.element.value = "0"
		await freeInput.trigger("input")

		const pkgInput = wrapper.find('[data-pl-item-price="Package:PKG-1"]')
		pkgInput.element.value = "29000"
		await pkgInput.trigger("input")

		await wrapper.find("[data-pl-activate-check]").setValue(true)
		await wrapper.find("[data-price-list-form]").trigger("submit")
		await flushPromises()

		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.catalog.save_price_list")
		expect(saveCall.body.data.price_list_name).toBe("Harga Pameran")
		expect(saveCall.body.data.activate).toBe(1)
		expect(saveCall.body.data.items).toEqual([
			{ item_type: "Product", product: "PROD-1", price: 15000 },
			{ item_type: "Product", product: "PROD-2", price: 0 },
			{ item_type: "Package", package: "PKG-1", price: 29000 },
		])
	})

	test("editing non-active PL shows active PL prices as Harga Sebelumnya, while editing active PL snapshots its saved prices", async () => {
		fetch.mockImplementation((url, options) => {
			const method = parseMethod(url)
			const body = parseBody(options)
			if (method === "ropi_pos_2.api.catalog.list_price_lists") {
				return Promise.resolve(
					jsonResponse({
						message: {
							active_price_list: { name: "PL-ACTIVE", price_list_name: "Harga Normal" },
							reference_price_list: { name: "PL-ACTIVE", price_list_name: "Harga Normal" },
							items: [
								{
									name: "PL-ACTIVE",
									price_list_name: "Harga Normal",
									notes: "",
									is_active: 1,
									item_count: 1,
									is_current: 1,
								},
								{
									name: "PL-NEWYEAR",
									price_list_name: "New Year",
									notes: "",
									is_active: 1,
									item_count: 1,
									is_current: 0,
								},
							],
						},
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(
					jsonResponse({
						message: [{ name: "PROD-1", product_name: "Ropi Butter", show_in_pos: 1, is_active: 1 }],
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.list_packages") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (method === "ropi_pos_2.api.catalog.get_price_list") {
				if (body.name === "PL-ACTIVE") {
					return Promise.resolve(
						jsonResponse({
							message: {
								name: "PL-ACTIVE",
								price_list_name: "Harga Normal",
								is_active: 1,
								is_current: 1,
								items: [{ item_type: "Product", product: "PROD-1", package: null, price: 10000 }],
							},
						}),
					)
				}
				return Promise.resolve(
					jsonResponse({
						message: {
							name: "PL-NEWYEAR",
							price_list_name: "New Year",
							is_active: 1,
							is_current: 0,
							items: [{ item_type: "Product", product: "PROD-1", package: null, price: 12000 }],
						},
					}),
				)
			}
			return Promise.resolve(jsonResponse({ message: [] }))
		})

		const wrapper = mount(CatalogPriceListsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		// Editing non-active PL-NEWYEAR compares against active PL-ACTIVE (10.000).
		await wrapper.find('[data-price-list-row="PL-NEWYEAR"]').trigger("click")
		await flushPromises()
		expect(wrapper.find('[data-pl-prev-price="Product:PROD-1"]').text()).toContain("10.000")
		expect(wrapper.find('[data-pl-item-price="Product:PROD-1"]').element.value).toBe("12.000")

		await wrapper.find("[data-sheet-back]").trigger("click")
		await flushPromises()

		// Editing active PL-ACTIVE snapshots its own saved price (10.000) even when user changes input to 13000.
		await wrapper.find('[data-price-list-row="PL-ACTIVE"]').trigger("click")
		await flushPromises()
		const input = wrapper.find('[data-pl-item-price="Product:PROD-1"]')
		input.element.value = "13000"
		await input.trigger("input")
		expect(wrapper.find('[data-pl-prev-price="Product:PROD-1"]').text()).toContain("10.000")
	})

	test("closes sheet cleanly on back arrow click", async () => {
		fetch.mockImplementation((url) => {
			const method = parseMethod(url)
			if (method === "ropi_pos_2.api.catalog.list_price_lists") {
				return Promise.resolve(
					jsonResponse({
						message: { active_price_list: null, reference_price_list: null, items: [] },
					}),
				)
			}
			return Promise.resolve(jsonResponse({ message: [] }))
		})

		const wrapper = mount(CatalogPriceListsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-add-price-list]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-price-list-form]").exists()).toBe(true)

		await wrapper.find("[data-sheet-back]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-price-list-form]").exists()).toBe(false)
	})
})
