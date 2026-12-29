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

function parseRequest(url, options = {}) {
	const raw = String(url).split("/api/method/")[1] || ""
	const [method, queryStr = ""] = raw.split("?")
	const query = Object.fromEntries(new URLSearchParams(queryStr).entries())
	const body = options?.body ? JSON.parse(options.body) : {}
	return { method, query, body, httpMethod: options?.method || "GET" }
}

function seedUser({
	isGlobalAdmin = true,
	capabilities = {
		can_manage_catalog: true,
		can_manage_global_price_lists: true,
	},
	outletName = "OUT-FRC-1",
	outletDisplay = "FRC Aceh",
} = {}) {
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: isGlobalAdmin ? "admin@example.com" : "manager@example.com",
			full_name: isGlobalAdmin ? "Admin Global" : "Manajer Outlet",
			role_level: isGlobalAdmin ? "POS 2 Admin" : "POS 2 Outlet Admin",
			is_global_admin: isGlobalAdmin,
			capabilities,
		},
		outlets: [{ name: outletName, outlet_name: outletDisplay }],
		active_outlet: { name: outletName, outlet_name: outletDisplay },
		csrf_token: "csrf-gpl-test",
	})
	return auth
}

describe("Global Price List UI & Outlet integration", () => {
	let pinia

	beforeEach(() => {
		pinia = createPinia()
		setActivePinia(pinia)
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("hides Price List Global tab when user lacks can_manage_global_price_lists and shows it when permitted", async () => {
		fetch.mockImplementation((url) => {
			const { method } = parseRequest(url)
			if (method === "ropi_pos_2.api.catalog.list_price_lists") {
				return Promise.resolve(
					jsonResponse({
						message: {
							active_price_list: null,
							reference_price_list: null,
							applicable_global_price_lists: [],
							items: [],
						},
					}),
				)
			}
			return Promise.resolve(jsonResponse({ message: [] }))
		})

		seedUser({
			isGlobalAdmin: false,
			capabilities: {
				can_manage_catalog: true,
				can_manage_global_price_lists: false,
			},
		})
		const restrictedWrapper = mount(CatalogPriceListsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(restrictedWrapper.find('[role="tablist"]').exists()).toBe(false)
		expect(restrictedWrapper.find('[data-price-list-tab="global"]').exists()).toBe(false)
		expect(restrictedWrapper.find("[data-add-price-list]").exists()).toBe(true)
		expect(restrictedWrapper.find("[data-add-global-price-list]").exists()).toBe(false)
		restrictedWrapper.unmount()

		seedUser({
			isGlobalAdmin: true,
			capabilities: {
				can_manage_catalog: true,
				can_manage_global_price_lists: true,
			},
		})
		const permittedWrapper = mount(CatalogPriceListsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(permittedWrapper.find('[role="tablist"]').exists()).toBe(true)
		expect(permittedWrapper.find('[data-price-list-tab="outlet"]').exists()).toBe(true)
		expect(permittedWrapper.find('[data-price-list-tab="global"]').exists()).toBe(true)
		expect(permittedWrapper.find("[data-add-price-list]").exists()).toBe(true)
	})

	test("displays read-only applicable Global Price Lists banner on Outlet tab without edit controls", async () => {
		seedUser({
			isGlobalAdmin: false,
			capabilities: {
				can_manage_catalog: true,
				can_manage_global_price_lists: false,
			},
		})

		fetch.mockImplementation((url) => {
			const { method } = parseRequest(url)
			if (method === "ropi_pos_2.api.catalog.list_price_lists") {
				return Promise.resolve(
					jsonResponse({
						message: {
							active_price_list: null,
							reference_price_list: null,
							applicable_global_price_lists: [
								{
									name: "GPL-SUMATRA",
									price_list_name: "Harga Luar Jawa",
									apply_to_all_outlets: false,
									priority: 20,
									source_price_group: "",
									notes: "Khusus regional",
									item_count: 5,
									matched_item_count: 4,
								},
								{
									name: "GPL-10K",
									price_list_name: "Menu ROPI 10K 15 Juli 2026",
									apply_to_all_outlets: true,
									priority: 10,
									source_price_group: "Menu ROPI 10K 15 Juli 2026",
									notes: "",
									item_count: 3,
									matched_item_count: 2,
								},
							],
							items: [],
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

		const section = wrapper.find("[data-applicable-global-price-lists]")
		expect(section.exists()).toBe(true)
		expect(section.text()).toContain("Price List Global yang Berlaku")
		expect(section.text()).toContain("Harga Luar Jawa")
		expect(section.text()).toContain("Outlet Terpilih")
		expect(section.text()).toContain("Prioritas 20")
		expect(section.text()).toContain("4 dari 5 item cocok")
		expect(section.text()).toContain("Menu ROPI 10K 15 Juli 2026")
		expect(section.text()).toContain("Semua Outlet")
		expect(section.text()).toContain("Prioritas 10")
		expect(section.text()).toContain("2 dari 3 item cocok")
		expect(section.findAll("button").length).toBe(0)
	})

	test("creates Global Price List via Salin dari Price Group, selects target outlets, edits subset of items, and saves", async () => {
		seedUser({ isGlobalAdmin: true })
		const calls = []
		const savedLists = []

		fetch.mockImplementation((url, options) => {
			const req = parseRequest(url, options)
			calls.push(req)

			if (req.method === "ropi_pos_2.api.catalog.list_price_lists") {
				return Promise.resolve(
					jsonResponse({
						message: {
							active_price_list: null,
							reference_price_list: null,
							applicable_global_price_lists: [],
							items: [],
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.list_global_price_lists") {
				return Promise.resolve(
					jsonResponse({
						message: {
							items: savedLists,
							is_global_admin: true,
							allowed_outlets: [
								{ name: "OUT-FRC-1", outlet_code: "FRC01", outlet_name: "FRC Aceh", is_active: 1 },
								{ name: "OUT-FRC-2", outlet_code: "FRC02", outlet_name: "FRC Medan", is_active: 1 },
								{ name: "OUT-FRC-3", outlet_code: "FRC03", outlet_name: "FRC Padang", is_active: 1 },
							],
							price_groups: [
								{
									name: "Menu ROPI 10K 15 Juli 2026",
									price_group_name: "Menu ROPI 10K 15 Juli 2026",
									short_name: "10K",
									price_list: "Standard Selling",
									item_count: 3,
								},
							],
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.list_global_price_list_catalog") {
				const selectedCount = req.query.outlets ? JSON.parse(req.query.outlets).length : 3
				return Promise.resolve(
					jsonResponse({
						message: {
							products: [
								{
									key: "code:ropi-001",
									item_type: "Product",
									match_code: "ROPI-001",
									hq_item_code: "ROPI-001",
									sku: "RP01",
									item_name: "Roti Butter",
									uom: "Pcs",
									outlet_count: selectedCount,
									sample_price: 12000,
								},
								{
									key: "code:ropi-002",
									item_type: "Product",
									match_code: "ROPI-002",
									hq_item_code: "ROPI-002",
									sku: "RP02",
									item_name: "Roti Coklat",
									uom: "Pcs",
									outlet_count: selectedCount,
									sample_price: 12000,
								},
							],
							packages: [
								{
									key: "pkg:paket sarapan",
									item_type: "Package",
									match_code: "",
									item_name: "Paket Sarapan",
									uom: "Paket",
									outlet_count: 1,
									sample_price: 25000,
								},
							],
							allowed_outlets: [
								{ name: "OUT-FRC-1", outlet_code: "FRC01", outlet_name: "FRC Aceh", is_active: 1 },
								{ name: "OUT-FRC-2", outlet_code: "FRC02", outlet_name: "FRC Medan", is_active: 1 },
								{ name: "OUT-FRC-3", outlet_code: "FRC03", outlet_name: "FRC Padang", is_active: 1 },
							],
							price_groups: [
								{
									name: "Menu ROPI 10K 15 Juli 2026",
									price_group_name: "Menu ROPI 10K 15 Juli 2026",
									short_name: "10K",
									price_list: "Standard Selling",
									item_count: 3,
								},
							],
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.get_price_group_items") {
				return Promise.resolve(
					jsonResponse({
						message: {
							name: "Menu ROPI 10K 15 Juli 2026",
							price_group_name: "Menu ROPI 10K 15 Juli 2026",
							short_name: "10K",
							price_list: "Standard Selling",
							items: [
								{
									item_code: "ROPI-001",
									item_name: "Roti Butter",
									item_group: "Roti",
									uom: "Pcs",
									rate: 10000,
								},
								{
									item_code: "ROPI-002",
									item_name: "Roti Coklat",
									item_group: "Roti",
									uom: "Pcs",
									rate: 10000,
								},
								{
									item_code: "ROPI-999",
									item_name: "Roti Matcha Baru",
									item_group: "Roti",
									uom: "Pcs",
									rate: 10000,
								},
							],
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.save_global_price_list") {
				const d = req.body.data
				savedLists.push({
					name: "GPL-0001",
					price_list_name: d.price_list_name,
					apply_to_all_outlets: d.apply_to_all_outlets,
					priority: d.priority,
					source_price_group: d.source_price_group,
					notes: d.notes,
					is_active: d.is_active,
					outlets: d.outlets,
					outlet_count: d.outlets.length,
					item_count: d.items.length,
				})
				return Promise.resolve(jsonResponse({ message: { name: "GPL-0001", ...d } }))
			}
			return Promise.resolve(jsonResponse({ message: {} }))
		})

		const wrapper = mount(CatalogPriceListsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		// Switch to Global tab and open Create sheet
		await wrapper.find('[data-price-list-tab="global"]').trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-add-global-price-list]").exists()).toBe(true)

		await wrapper.find("[data-add-global-price-list]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-global-price-list-sheet]").exists()).toBe(true)

		// Apply Salin dari Price Group ("Menu ROPI 10K 15 Juli 2026")
		await wrapper.find("[data-gpl-price-group-select]").setValue("Menu ROPI 10K 15 Juli 2026")
		await wrapper.find("[data-gpl-apply-price-group]").trigger("click")
		await flushPromises()

		expect(
			calls.some(
				(c) =>
					c.method === "ropi_pos_2.api.catalog.get_price_group_items" &&
					c.query.price_group === "Menu ROPI 10K 15 Juli 2026",
			),
		).toBe(true)

		// Pre-filled name + matched & unmatched Price Group rows
		expect(wrapper.find("[data-gpl-name]").element.value).toBe("Menu ROPI 10K 15 Juli 2026")
		expect(wrapper.find('[data-gpl-item-price="code:ropi-001"]').element.value).toBe("10.000")
		expect(wrapper.find('[data-gpl-item-row="code:ropi-999"]').text()).toContain("Dari Price Group")
		expect(wrapper.find('[data-gpl-item-price="code:ropi-999"]').element.value).toBe("10.000")

		// Switch to Outlet Terpilih and select OUT-FRC-1 & OUT-FRC-2
		await wrapper.find('[data-gpl-scope="selected"]').trigger("click")
		await flushPromises()
		await wrapper.find('[data-gpl-outlet="OUT-FRC-1"]').setValue(true)
		await wrapper.find('[data-gpl-outlet="OUT-FRC-2"]').setValue(true)
		await flushPromises()

		const targetedCatalogCall = calls
			.filter((c) => c.method === "ropi_pos_2.api.catalog.list_global_price_list_catalog")
			.at(-1)
		expect(targetedCatalogCall.query.apply_to_all_outlets).toBe("0")
		expect(JSON.parse(targetedCatalogCall.query.outlets)).toEqual(["OUT-FRC-1", "OUT-FRC-2"])
		expect(wrapper.find('[data-gpl-item-row="code:ropi-001"]').text()).toContain("Ada di 2 outlet")

		// Edit ROTI-001 price to 11000, clear ROTI-002 so only subset (ROTI-001 + ROTI-999) is saved
		const roti1Input = wrapper.find('[data-gpl-item-price="code:ropi-001"]')
		roti1Input.element.value = "11000"
		await roti1Input.trigger("input")
		await wrapper.find('[data-gpl-clear-price="code:ropi-002"]').trigger("click")

		// Toggle priced-only filter and verify only the 2 priced items remain visible
		await wrapper.find("[data-gpl-priced-only]").setValue(true)
		expect(wrapper.find('[data-gpl-item-row="code:ropi-001"]').exists()).toBe(true)
		expect(wrapper.find('[data-gpl-item-row="code:ropi-999"]').exists()).toBe(true)
		expect(wrapper.find('[data-gpl-item-row="code:ropi-002"]').exists()).toBe(false)
		expect(wrapper.find('[data-gpl-item-row="pkg:paket sarapan"]').exists()).toBe(false)

		await wrapper.find("[data-gpl-priority]").setValue("25")
		await wrapper.find("[data-gpl-notes]").setValue("Promo 10K Sumatra")
		await wrapper.find("[data-global-price-list-form]").trigger("submit")
		await flushPromises()

		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.catalog.save_global_price_list")
		expect(saveCall).toBeTruthy()
		expect(saveCall.body.data).toEqual({
			price_list_name: "Menu ROPI 10K 15 Juli 2026",
			apply_to_all_outlets: 0,
			priority: 25,
			source_price_group: "Menu ROPI 10K 15 Juli 2026",
			notes: "Promo 10K Sumatra",
			is_active: 1,
			outlets: ["OUT-FRC-1", "OUT-FRC-2"],
			items: [
				{
					item_type: "Product",
					match_code: "ROPI-001",
					item_name: "Roti Butter",
					uom: "Pcs",
					price: 11000,
				},
				{
					item_type: "Product",
					match_code: "ROPI-999",
					item_name: "Roti Matcha Baru",
					uom: "Pcs",
					price: 10000,
				},
			],
		})

		// Sheet closed and newly saved row rendered in list
		expect(wrapper.find("[data-global-price-list-sheet]").exists()).toBe(false)
		const savedRow = wrapper.find('[data-global-pl-row="GPL-0001"]')
		expect(savedRow.exists()).toBe(true)
		expect(savedRow.text()).toContain("2 Outlet Terpilih")
		expect(savedRow.text()).toContain("Prioritas 25")
	})

	test("deletes an existing Global Price List via ActionMenu and ConfirmDialog", async () => {
		seedUser({ isGlobalAdmin: true })
		const calls = []
		let listItems = [
			{
				name: "GPL-LEGACY",
				price_list_name: "Harga Promo Lama",
				apply_to_all_outlets: 1,
				priority: 10,
				source_price_group: "",
				notes: "Lama",
				is_active: 1,
				outlets: [],
				outlet_count: 0,
				item_count: 1,
			},
		]

		fetch.mockImplementation((url, options) => {
			const req = parseRequest(url, options)
			calls.push(req)

			if (req.method === "ropi_pos_2.api.catalog.list_price_lists") {
				return Promise.resolve(
					jsonResponse({
						message: {
							active_price_list: null,
							reference_price_list: null,
							applicable_global_price_lists: [],
							items: [],
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.list_global_price_lists") {
				return Promise.resolve(
					jsonResponse({
						message: {
							items: listItems,
							is_global_admin: true,
							allowed_outlets: [
								{ name: "OUT-FRC-1", outlet_code: "FRC01", outlet_name: "FRC Aceh", is_active: 1 },
							],
							price_groups: [],
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.get_global_price_list") {
				return Promise.resolve(
					jsonResponse({
						message: {
							name: "GPL-LEGACY",
							price_list_name: "Harga Promo Lama",
							apply_to_all_outlets: 1,
							priority: 10,
							source_price_group: "",
							notes: "Lama",
							is_active: 1,
							outlets: [],
							items: [
								{
									item_type: "Product",
									match_code: "ROPI-001",
									item_name: "Roti Butter",
									uom: "Pcs",
									price: 9000,
								},
							],
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.list_global_price_list_catalog") {
				return Promise.resolve(
					jsonResponse({
						message: {
							products: [
								{
									key: "code:ropi-001",
									item_type: "Product",
									match_code: "ROPI-001",
									hq_item_code: "ROPI-001",
									sku: "RP01",
									item_name: "Roti Butter",
									uom: "Pcs",
									outlet_count: 1,
									sample_price: 12000,
								},
							],
							packages: [],
							allowed_outlets: [
								{ name: "OUT-FRC-1", outlet_code: "FRC01", outlet_name: "FRC Aceh", is_active: 1 },
							],
							price_groups: [],
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.delete_global_price_list") {
				listItems = listItems.filter((row) => row.name !== req.body.name)
				return Promise.resolve(jsonResponse({ message: { action: "deleted", name: req.body.name } }))
			}
			return Promise.resolve(jsonResponse({ message: {} }))
		})

		const wrapper = mount(CatalogPriceListsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-price-list-tab="global"]').trigger("click")
		await flushPromises()

		await wrapper.find('[data-global-pl-row="GPL-LEGACY"]').trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-global-price-list-sheet]").exists()).toBe(true)

		// Open ActionMenu and click Hapus
		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-gpl-delete]").trigger("click")
		await flushPromises()

		const confirmDialog = wrapper.find("[data-confirm-delete-gpl]")
		expect(confirmDialog.exists()).toBe(true)
		await confirmDialog.find("[data-confirm]").trigger("click")
		await flushPromises()

		const deleteCall = calls.find(
			(c) => c.method === "ropi_pos_2.api.catalog.delete_global_price_list",
		)
		expect(deleteCall).toBeTruthy()
		expect(deleteCall.body).toEqual({ name: "GPL-LEGACY" })
		expect(wrapper.find("[data-global-price-list-sheet]").exists()).toBe(false)
		expect(wrapper.find('[data-global-pl-row="GPL-LEGACY"]').exists()).toBe(false)
	})

	test("locks non-Global Admin to selected outlets, validates outlet selection, and supports inactive filter", async () => {
		seedUser({
			isGlobalAdmin: false,
			capabilities: {
				can_manage_catalog: true,
				can_manage_global_price_lists: true,
			},
		})
		const calls = []

		fetch.mockImplementation((url, options) => {
			const req = parseRequest(url, options)
			calls.push(req)

			if (req.method === "ropi_pos_2.api.catalog.list_price_lists") {
				return Promise.resolve(
					jsonResponse({
						message: {
							active_price_list: null,
							reference_price_list: null,
							applicable_global_price_lists: [],
							items: [],
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.list_global_price_lists") {
				const showInactive = req.query.include_inactive === "1"
				return Promise.resolve(
					jsonResponse({
						message: {
							items: showInactive
								? [
										{
											name: "GPL-OFF",
											price_list_name: "Arsip Promo",
											apply_to_all_outlets: 0,
											priority: 5,
											source_price_group: "",
											notes: "",
											is_active: 0,
											outlets: ["OUT-FRC-1"],
											outlet_count: 1,
											item_count: 1,
										},
									]
								: [],
							is_global_admin: false,
							allowed_outlets: [
								{ name: "OUT-FRC-1", outlet_code: "FRC01", outlet_name: "FRC Aceh", is_active: 1 },
							],
							price_groups: [],
						},
					}),
				)
			}
			if (req.method === "ropi_pos_2.api.catalog.list_global_price_list_catalog") {
				return Promise.resolve(
					jsonResponse({
						message: {
							products: [],
							packages: [],
							allowed_outlets: [
								{ name: "OUT-FRC-1", outlet_code: "FRC01", outlet_name: "FRC Aceh", is_active: 1 },
							],
							price_groups: [],
						},
					}),
				)
			}
			return Promise.resolve(jsonResponse({ message: {} }))
		})

		const wrapper = mount(CatalogPriceListsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-price-list-tab="global"]').trigger("click")
		await flushPromises()

		// Toggle show-inactive checkbox
		await wrapper.find("[data-global-pl-inactive]").setValue(true)
		await flushPromises()
		expect(wrapper.find('[data-global-pl-row="GPL-OFF"]').exists()).toBe(true)

		// Open create sheet: non-Global Admin has no "Semua Outlet" toggle and must select >= 1 outlet
		await wrapper.find("[data-add-global-price-list]").trigger("click")
		await flushPromises()
		expect(wrapper.find('[data-gpl-scope="all"]').exists()).toBe(false)
		expect(wrapper.find('[data-gpl-outlet="OUT-FRC-1"]').exists()).toBe(true)

		await wrapper.find("[data-gpl-name]").setValue("Harga Khusus Aceh")
		await wrapper.find("[data-global-price-list-form]").trigger("submit")
		await flushPromises()

		expect(wrapper.find(".sticky-form-error").text()).toContain("Pilih minimal satu outlet tujuan")
		expect(calls.some((c) => c.method === "ropi_pos_2.api.catalog.save_global_price_list")).toBe(false)
	})
})
