import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import CatalogProductsPage from "@/pages/CatalogProductsPage.vue"
import { useAuthStore } from "@/stores/auth"

function jsonResponse(body, status = 200) {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json" },
	})
}

function parseRequest(url, options = {}) {
	const raw = String(url)
	const [pathPart, queryPart = ""] = raw.split("?")
	const method = pathPart.split("/api/method/")[1] || ""
	const params = Object.fromEntries(new URLSearchParams(queryPart).entries())
	const body = options?.body ? JSON.parse(options.body) : {}
	return {
		method,
		httpMethod: String(options?.method || "GET").toUpperCase(),
		params,
		body,
	}
}

function seedAuth({ capabilities = null, roleLevel = "POS 2 Manager", enableInventory = 1 } = {}) {
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: "manager@example.com",
			full_name: "Manajer Uji",
			role_level: roleLevel,
			...(capabilities ? { capabilities } : {}),
		},
		outlets: [
			{ name: "OUT-1", outlet_name: "Outlet Satu", enable_inventory: enableInventory },
		],
		active_outlet: {
			name: "OUT-1",
			outlet_name: "Outlet Satu",
			enable_inventory: enableInventory,
		},
		csrf_token: "csrf-copy-test",
	})
	return auth
}

function baseCatalogResponses(products = []) {
	return {
		categories: [{ name: "CAT-1", category_name: "Roti Manis", is_active: 1 }],
		units: [{ name: "UNIT-1", unit_name: "Pcs", is_active: 1 }],
		products,
	}
}

describe("ErpnextItemCopySheet & CatalogProductsPage bulk import", () => {
	let pinia

	beforeEach(() => {
		pinia = createPinia()
		setActivePinia(pinia)
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.useRealTimers()
		vi.unstubAllGlobals()
	})

	test("hides Salin dari ERPNext button when user lacks can_copy_erpnext_items and shows it when both capabilities are granted", async () => {
		const catalog = baseCatalogResponses([
			{
				name: "PROD-GLOBAL-1",
				product_name: "Roti Ropi Original",
				price: 12000,
				active_price: 10000,
				price_source: "global_price_list",
				price_list_label: "Menu ROPI 10K",
				hpp: 4500,
				track_stock: 1,
				current_stock: 20,
				show_in_pos: 1,
				is_active: 1,
			},
		])

		fetch.mockImplementation((url) => {
			const { method } = parseRequest(url)
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return Promise.resolve(jsonResponse({ message: catalog.categories }))
			}
			if (method === "ropi_pos_2.api.catalog.list_units") {
				return Promise.resolve(jsonResponse({ message: catalog.units }))
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(jsonResponse({ message: catalog.products }))
			}
			return Promise.reject(new Error(`Unexpected method: ${method}`))
		})

		// Missing can_copy_erpnext_items -> button hidden, Tambah Produk still visible.
		seedAuth({
			capabilities: {
				can_manage_catalog: true,
				can_copy_erpnext_items: false,
				can_view_hpp: true,
			},
		})

		const restrictedWrapper = mount(CatalogProductsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true, RouterLink: true } },
		})
		await flushPromises()

		expect(restrictedWrapper.find("[data-add-product]").exists()).toBe(true)
		expect(restrictedWrapper.find("[data-open-erpnext-copy]").exists()).toBe(false)
		// Global Price List subtle meta text is rendered on product row.
		expect(
			restrictedWrapper.find('[data-product-row="PROD-GLOBAL-1"] [data-product-price-global]').text(),
		).toBe("Global: Menu ROPI 10K")
		restrictedWrapper.unmount()

		// Both can_manage_catalog and can_copy_erpnext_items -> button visible.
		seedAuth({
			capabilities: {
				can_manage_catalog: true,
				can_copy_erpnext_items: true,
				can_view_hpp: true,
			},
		})

		const allowedWrapper = mount(CatalogProductsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true, RouterLink: true } },
		})
		await flushPromises()

		const copyBtn = allowedWrapper.find("[data-open-erpnext-copy]")
		expect(copyBtn.exists()).toBe(true)
		expect(copyBtn.text()).toContain("Salin dari ERPNext")
		expect(copyBtn.attributes("disabled")).toBeUndefined()
	})

	test("opens sheet, skips already_exists on Select All, submits copy_erpnext_items with options, shows notice, and reloads catalog", async () => {
		seedAuth({
			capabilities: {
				can_manage_catalog: true,
				can_copy_erpnext_items: true,
				can_view_hpp: true,
			},
		})

		const calls = []
		let productListCalls = 0
		let categoryListCalls = 0
		let unitListCalls = 0

		fetch.mockImplementation((url, options) => {
			const req = parseRequest(url, options)
			calls.push(req)

			if (req.method === "ropi_pos_2.api.catalog.list_categories") {
				categoryListCalls += 1
				return Promise.resolve(
					jsonResponse({
						message: [{ name: "CAT-1", category_name: "Bahan Baku", is_active: 1 }],
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.list_units") {
				unitListCalls += 1
				return Promise.resolve(
					jsonResponse({
						message: [{ name: "UNIT-1", unit_name: "Pcs", is_active: 1 }],
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.list_products") {
				productListCalls += 1
				const rows =
					productListCalls === 1
						? [
								{
									name: "PROD-OLD",
									product_name: "Dough Vanilla",
									price: 0,
									active_price: 0,
									hpp: 3000,
									track_stock: 1,
									current_stock: 10,
									show_in_pos: 0,
									is_active: 1,
								},
							]
						: [
								{
									name: "PROD-OLD",
									product_name: "Dough Vanilla",
									price: 0,
									active_price: 0,
									hpp: 3000,
									track_stock: 1,
									current_stock: 10,
									show_in_pos: 0,
									is_active: 1,
								},
								{
									name: "PROD-NEW-1",
									product_name: "Dough Coklat",
									price: 10000,
									active_price: 10000,
									hpp: 3500,
									track_stock: 0,
									current_stock: 0,
									show_in_pos: 0,
									is_active: 1,
								},
								{
									name: "PROD-NEW-2",
									product_name: "Dough Keju",
									price: 12000,
									active_price: 12000,
									hpp: 4000,
									track_stock: 0,
									current_stock: 0,
									show_in_pos: 0,
									is_active: 1,
								},
							]
				return Promise.resolve(jsonResponse({ message: rows }))
			}
			if (req.method === "ropi_pos_2.api.catalog.get_erpnext_import_options") {
				return Promise.resolve(
					jsonResponse({
						message: {
							available: true,
							source_mode: "same_site",
							item_groups: [
								{ name: "Bahan Baku", count: 79 },
								{ name: "Produk Jadi", count: 24 },
							],
							selling_price_lists: ["Standard Selling", "Harga Outlet"],
							hpp_price_lists: ["Harga FRC", "Standard Buying"],
							price_groups: [
								{
									name: "Menu ROPI 10K 15 Juli 2026",
									price_group_name: "Menu ROPI 10K 15 Juli 2026",
									short_name: "ROPI 10K",
									price_list: "Standard Selling",
									item_count: 25,
								},
							],
							default_hpp_price_list: "Harga FRC",
							can_view_hpp: true,
							enable_inventory: true,
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.list_erpnext_import_items") {
				return Promise.resolve(
					jsonResponse({
						message: {
							available: true,
							source_mode: "same_site",
							items: [
								{
									item_code: "ITEM-EXIST",
									item_name: "Dough Vanilla",
									item_group: "Bahan Baku",
									stock_uom: "Pcs",
									selling_price: 9000,
									hpp_price: 3000,
									already_exists: true,
									existing_product_name: "Dough Vanilla",
								},
								{
									item_code: "ITEM-CHOC",
									item_name: "Dough Coklat",
									item_group: "Bahan Baku",
									stock_uom: "Pcs",
									selling_price: 10000,
									hpp_price: 3500,
									already_exists: false,
									existing_product_name: null,
								},
								{
									item_code: "ITEM-CHEESE",
									item_name: "Dough Keju",
									item_group: "Bahan Baku",
									stock_uom: "Pcs",
									selling_price: 12000,
									hpp_price: 4000,
									already_exists: false,
									existing_product_name: null,
								},
							],
							total_count: 3,
							has_more: false,
							error: null,
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.copy_erpnext_items") {
				return Promise.resolve(
					jsonResponse({
						message: {
							created_count: 2,
							skipped_count: 0,
							created: [
								{ name: "PROD-NEW-1", item_code: "ITEM-CHOC", product_name: "Dough Coklat" },
								{ name: "PROD-NEW-2", item_code: "ITEM-CHEESE", product_name: "Dough Keju" },
							],
							skipped: [],
						},
					}),
				)
			}
			return Promise.reject(new Error(`Unexpected method: ${req.method}`))
		})

		const wrapper = mount(CatalogProductsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true, RouterLink: true } },
		})
		await flushPromises()

		await wrapper.find("[data-open-erpnext-copy]").trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-erpnext-copy-sheet]").exists()).toBe(true)

		// Verify GET requests for options and initial item list with default HPP price list.
		const optCall = calls.find((c) => c.method === "ropi_pos_2.api.catalog.get_erpnext_import_options")
		expect(optCall.httpMethod).toBe("GET")
		expect(optCall.params.outlet).toBe("OUT-1")

		const listCall = calls.find((c) => c.method === "ropi_pos_2.api.catalog.list_erpnext_import_items")
		expect(listCall.httpMethod).toBe("GET")
		expect(listCall.params).toMatchObject({
			outlet: "OUT-1",
			source_type: "item_master",
			item_type: "all",
			hpp_price_list: "Harga FRC",
			limit: "100",
			offset: "0",
		})

		// HPP picker is pre-selected to default_hpp_price_list.
		expect(wrapper.find("[data-copy-hpp-pl]").element.value).toBe("Harga FRC")

		// Existing item row shows "Sudah ada" badge and disabled checkbox.
		const existingRow = wrapper.find('[data-copy-item-row="ITEM-EXIST"]')
		expect(existingRow.find("[data-copy-already-exists]").text()).toBe("Sudah ada")
		expect(existingRow.find('input[type="checkbox"]').attributes("disabled")).toBeDefined()

		// Selling & HPP prices are displayed.
		const chocRow = wrapper.find('[data-copy-item-row="ITEM-CHOC"]')
		expect(chocRow.find("[data-copy-item-selling]").text()).toContain("Rp 10.000")
		expect(chocRow.find("[data-copy-item-hpp]").text()).toContain("Rp 3.500")

		// Submit disabled before any selection.
		expect(wrapper.find("[data-erpnext-copy-submit]").attributes("disabled")).toBeDefined()

		// Select All skips already_exists and selects only the 2 available items.
		const selectAllBtn = wrapper.find("[data-copy-select-all]")
		expect(selectAllBtn.text()).toContain("Pilih semua (2 tersedia)")
		await selectAllBtn.trigger("click")

		expect(wrapper.find("[data-copy-selected-count]").text()).toContain("2 item dipilih")
		expect(wrapper.find("[data-erpnext-copy-submit]").text()).toContain("Salin 2 Item")
		expect(existingRow.find('input[type="checkbox"]').element.checked).toBe(false)
		expect(chocRow.find('input[type="checkbox"]').element.checked).toBe(true)

		// Configure selling price list, HPP price list, destination (Bahan Baku), and track_stock off.
		await wrapper.find("[data-copy-selling-pl]").setValue("Harga Outlet")
		await flushPromises()
		await wrapper.find("[data-copy-hpp-pl]").setValue("Standard Buying")
		await flushPromises()
		await wrapper.find('[data-copy-dest="raw"]').trigger("click")
		await wrapper.find("[data-copy-track-stock]").setValue(false)

		await wrapper.find("[data-erpnext-copy-submit]").trigger("click")
		await flushPromises()

		const copyCall = calls.find((c) => c.method === "ropi_pos_2.api.catalog.copy_erpnext_items")
		expect(copyCall.httpMethod).toBe("POST")
		expect(copyCall.body).toEqual({
			outlet: "OUT-1",
			item_codes: ["ITEM-CHOC", "ITEM-CHEESE"],
			options: {
				source_type: "item_master",
				price_group: "",
				selling_price_list: "Harga Outlet",
				hpp_price_list: "Standard Buying",
				show_in_pos: 0,
				track_stock: 0,
			},
		})

		// Sheet closed, success notice shown, and products + categories + units reloaded.
		expect(wrapper.find("[data-erpnext-copy-sheet]").exists()).toBe(false)
		expect(wrapper.text()).toContain("2 item berhasil disalin ke outlet ini.")
		expect(productListCalls).toBe(2)
		expect(categoryListCalls).toBe(2)
		expect(unitListCalls).toBe(2)
		expect(wrapper.text()).toContain("Dough Coklat")
		expect(wrapper.text()).toContain("Dough Keju")
	})

	test("switches to Price Group source and loads items for Menu ROPI 10K 15 Juli 2026", async () => {
		seedAuth({
			capabilities: {
				can_manage_catalog: true,
				can_copy_erpnext_items: true,
				can_view_hpp: true,
			},
		})

		const listRequests = []
		let copyPayload = null

		fetch.mockImplementation((url, options) => {
			const req = parseRequest(url, options)
			if (req.method === "ropi_pos_2.api.catalog.list_categories") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (req.method === "ropi_pos_2.api.catalog.list_units") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (req.method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (req.method === "ropi_pos_2.api.catalog.get_erpnext_import_options") {
				return Promise.resolve(
					jsonResponse({
						message: {
							available: true,
							source_mode: "same_site",
							item_groups: [{ name: "Menu Roti", count: 12 }],
							selling_price_lists: ["Standard Selling"],
							hpp_price_lists: ["Harga FRC"],
							price_groups: [
								{
									name: "Menu ROPI 10K 15 Juli 2026",
									price_group_name: "Menu ROPI 10K 15 Juli 2026",
									short_name: "ROPI 10K",
									price_list: "Standard Selling",
									item_count: 15,
								},
							],
							default_hpp_price_list: "Harga FRC",
							can_view_hpp: true,
							enable_inventory: true,
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.list_erpnext_import_items") {
				listRequests.push(req.params)
				if (req.params.source_type === "price_group") {
					return Promise.resolve(
						jsonResponse({
							message: {
								available: true,
								source_mode: "same_site",
								items: [
									{
										item_code: "ROPI-ORI",
										item_name: "Roti Ropi Original",
										item_group: "Menu Roti",
										stock_uom: "Pcs",
										selling_price: 10000,
										hpp_price: 4200,
										already_exists: false,
										existing_product_name: null,
									},
								],
								total_count: 1,
								has_more: false,
								error: null,
							},
						}),
					)
				}
				return Promise.resolve(
					jsonResponse({
						message: {
							available: true,
							source_mode: "same_site",
							items: [],
							total_count: 0,
							has_more: false,
							error: null,
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.copy_erpnext_items") {
				copyPayload = req.body
				return Promise.resolve(
					jsonResponse({
						message: {
							created_count: 1,
							skipped_count: 1,
							created: [{ name: "PROD-ROPI-ORI", item_code: "ROPI-ORI" }],
							skipped: [{ item_code: "ROPI-DUP", reason: "already_exists" }],
						},
					}),
				)
			}
			return Promise.reject(new Error(`Unexpected method: ${req.method}`))
		})

		const wrapper = mount(CatalogProductsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true, RouterLink: true } },
		})
		await flushPromises()

		await wrapper.find("[data-open-erpnext-copy]").trigger("click")
		await flushPromises()

		// Switch source to Price Group.
		await wrapper.find('[data-copy-source="price_group"]').trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-copy-item-type]").exists()).toBe(false)
		expect(wrapper.find("[data-copy-pick-price-group]").exists()).toBe(true)

		const pgSelect = wrapper.find("[data-copy-price-group]")
		expect(pgSelect.text()).toContain("Menu ROPI 10K 15 Juli 2026 (15 item)")

		// Selecting Price Group immediately loads its items with selling prices.
		await pgSelect.setValue("Menu ROPI 10K 15 Juli 2026")
		await flushPromises()

		const pgReq = listRequests.at(-1)
		expect(pgReq).toMatchObject({
			outlet: "OUT-1",
			source_type: "price_group",
			price_group: "Menu ROPI 10K 15 Juli 2026",
			hpp_price_list: "Harga FRC",
		})

		const row = wrapper.find('[data-copy-item-row="ROPI-ORI"]')
		expect(row.exists()).toBe(true)
		expect(row.find("[data-copy-item-selling]").text()).toContain("Rp 10.000")

		// Select item and copy -> passes source_type="price_group" and price_group name.
		await row.find('input[type="checkbox"]').setValue(true)
		await wrapper.find("[data-erpnext-copy-submit]").trigger("click")
		await flushPromises()

		expect(copyPayload).toEqual({
			outlet: "OUT-1",
			item_codes: ["ROPI-ORI"],
			options: {
				source_type: "price_group",
				price_group: "Menu ROPI 10K 15 Juli 2026",
				selling_price_list: "",
				hpp_price_list: "Harga FRC",
				show_in_pos: 1,
				track_stock: 1,
			},
		})
		expect(wrapper.text()).toContain(
			"1 item berhasil disalin, 1 dilewati karena sudah ada.",
		)
	})

	test("hides HPP price list picker and HPP values when can_view_hpp is false", async () => {
		seedAuth({
			capabilities: {
				can_manage_catalog: true,
				can_copy_erpnext_items: true,
				can_view_hpp: false,
			},
		})

		let listParams = null
		let copyPayload = null

		fetch.mockImplementation((url, options) => {
			const req = parseRequest(url, options)
			if (req.method === "ropi_pos_2.api.catalog.list_categories") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (req.method === "ropi_pos_2.api.catalog.list_units") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (req.method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (req.method === "ropi_pos_2.api.catalog.get_erpnext_import_options") {
				return Promise.resolve(
					jsonResponse({
						message: {
							available: true,
							source_mode: "same_site",
							item_groups: [{ name: "Menu Roti", count: 5 }],
							selling_price_lists: ["Standard Selling"],
							hpp_price_lists: [],
							price_groups: [],
							default_hpp_price_list: "",
							can_view_hpp: false,
							enable_inventory: false,
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.list_erpnext_import_items") {
				listParams = req.params
				return Promise.resolve(
					jsonResponse({
						message: {
							available: true,
							source_mode: "same_site",
							items: [
								{
									item_code: "ITEM-SUSU",
									item_name: "Roti Susu",
									item_group: "Menu Roti",
									stock_uom: "Pcs",
									selling_price: 11000,
									hpp_price: 4500,
									already_exists: false,
									existing_product_name: null,
								},
							],
							total_count: 1,
							has_more: false,
							error: null,
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.copy_erpnext_items") {
				copyPayload = req.body
				return Promise.resolve(
					jsonResponse({
						message: {
							created_count: 0,
							skipped_count: 1,
							created: [],
							skipped: [{ item_code: "ITEM-SUSU", reason: "already_exists" }],
						},
					}),
				)
			}
			return Promise.reject(new Error(`Unexpected method: ${req.method}`))
		})

		const wrapper = mount(CatalogProductsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true, RouterLink: true } },
		})
		await flushPromises()

		await wrapper.find("[data-open-erpnext-copy]").trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-copy-hpp-pl]").exists()).toBe(false)
		expect(wrapper.find("[data-copy-item-hpp]").exists()).toBe(false)
		// enable_inventory is false -> destination menu/raw radio is hidden.
		expect(wrapper.find('[data-copy-dest="raw"]').exists()).toBe(false)
		expect(listParams.hpp_price_list).toBeUndefined()

		const row = wrapper.find('[data-copy-item-row="ITEM-SUSU"]')
		expect(row.find("[data-copy-item-selling]").text()).toContain("Rp 11.000")
		expect(row.text()).not.toContain("HPP")
		expect(row.text()).not.toContain("4.500")

		await row.find('input[type="checkbox"]').setValue(true)
		await wrapper.find("[data-erpnext-copy-submit]").trigger("click")
		await flushPromises()

		expect(copyPayload.options).toEqual({
			source_type: "item_master",
			price_group: "",
			selling_price_list: "",
			hpp_price_list: "",
			show_in_pos: 1,
			track_stock: 1,
		})
		expect(wrapper.text()).toContain(
			"Tidak ada item baru disalin (1 item sudah ada di outlet ini).",
		)
	})

	test("handles debounced search, pagination load more, and unavailable state", async () => {
		vi.useFakeTimers()
		seedAuth({
			capabilities: {
				can_manage_catalog: true,
				can_copy_erpnext_items: true,
				can_view_hpp: false,
			},
		})

		const listRequests = []

		fetch.mockImplementation((url, options) => {
			const req = parseRequest(url, options)
			if (req.method === "ropi_pos_2.api.catalog.list_categories") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (req.method === "ropi_pos_2.api.catalog.list_units") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (req.method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (req.method === "ropi_pos_2.api.catalog.get_erpnext_import_options") {
				return Promise.resolve(
					jsonResponse({
						message: {
							available: true,
							source_mode: "same_site",
							item_groups: [],
							selling_price_lists: [],
							hpp_price_lists: [],
							price_groups: [],
							default_hpp_price_list: "",
							can_view_hpp: false,
							enable_inventory: true,
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.list_erpnext_import_items") {
				listRequests.push(req.params)
				if (req.params.search === "Keju") {
					return Promise.resolve(
						jsonResponse({
							message: {
								available: true,
								source_mode: "same_site",
								items: [
									{
										item_code: "ITEM-KEJU",
										item_name: "Roti Keju",
										item_group: "Roti",
										stock_uom: "Pcs",
										selling_price: 12000,
										hpp_price: null,
										already_exists: false,
									},
								],
								total_count: 1,
								has_more: false,
								error: null,
							},
						}),
					)
				}
				if (req.params.offset === "1") {
					return Promise.resolve(
						jsonResponse({
							message: {
								available: true,
								source_mode: "same_site",
								items: [
									{
										item_code: "ITEM-2",
										item_name: "Roti Kedua",
										item_group: "Roti",
										stock_uom: "Pcs",
										selling_price: 9000,
										hpp_price: null,
										already_exists: false,
									},
								],
								total_count: 2,
								has_more: false,
								error: null,
							},
						}),
					)
				}
				return Promise.resolve(
					jsonResponse({
						message: {
							available: true,
							source_mode: "same_site",
							items: [
								{
									item_code: "ITEM-1",
									item_name: "Roti Pertama",
									item_group: "Roti",
									stock_uom: "Pcs",
									selling_price: 8000,
									hpp_price: null,
									already_exists: false,
								},
							],
							total_count: 2,
							has_more: true,
							error: null,
						},
					}),
				)
			}
			return Promise.reject(new Error(`Unexpected method: ${req.method}`))
		})

		const wrapper = mount(CatalogProductsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true, RouterLink: true } },
		})
		await flushPromises()

		await wrapper.find("[data-open-erpnext-copy]").trigger("click")
		await flushPromises()

		const loadMoreBtn = wrapper.find("[data-copy-load-more]")
		expect(loadMoreBtn.exists()).toBe(true)
		expect(loadMoreBtn.text()).toContain("Muat lebih banyak (1/2)")

		await loadMoreBtn.trigger("click")
		await flushPromises()

		expect(listRequests.at(-1).offset).toBe("1")
		expect(wrapper.find('[data-copy-item-row="ITEM-1"]').exists()).toBe(true)
		expect(wrapper.find('[data-copy-item-row="ITEM-2"]').exists()).toBe(true)
		expect(wrapper.find("[data-copy-load-more]").exists()).toBe(false)

		// Debounced search (250ms).
		const countBeforeSearch = listRequests.length
		await wrapper.find("[data-copy-search]").setValue("Keju")
		expect(listRequests.length).toBe(countBeforeSearch)
		vi.advanceTimersByTime(250)
		await flushPromises()

		expect(listRequests.length).toBe(countBeforeSearch + 1)
		expect(listRequests.at(-1).search).toBe("Keju")
		expect(wrapper.find('[data-copy-item-row="ITEM-KEJU"]').exists()).toBe(true)
		wrapper.unmount()

		// Unavailable ERPNext source state.
		vi.useRealTimers()
		fetch.mockImplementation((url) => {
			const req = parseRequest(url)
			if (req.method === "ropi_pos_2.api.catalog.list_categories") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (req.method === "ropi_pos_2.api.catalog.list_units") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (req.method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (req.method === "ropi_pos_2.api.catalog.get_erpnext_import_options") {
				return Promise.resolve(
					jsonResponse({
						message: {
							available: false,
							source_mode: "unavailable",
							item_groups: [],
							selling_price_lists: [],
							hpp_price_lists: [],
							price_groups: [],
							default_hpp_price_list: "",
							can_view_hpp: false,
							enable_inventory: false,
						},
					}),
				)
			}
			return Promise.reject(new Error(`Unexpected method: ${req.method}`))
		})

		const unavailableWrapper = mount(CatalogProductsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true, RouterLink: true } },
		})
		await flushPromises()
		await unavailableWrapper.find("[data-open-erpnext-copy]").trigger("click")
		await flushPromises()

		expect(unavailableWrapper.find("[data-copy-unavailable]").exists()).toBe(true)
		expect(unavailableWrapper.find("[data-erpnext-copy-submit]").attributes("disabled")).toBeDefined()
	})
})
