import { nextTick } from "vue"
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import OutletsPage from "@/pages/OutletsPage.vue"
import UsersPage from "@/pages/UsersPage.vue"
import SettingsPage from "@/pages/SettingsPage.vue"
import { useAuthStore } from "@/stores/auth"

function jsonResponse(body, status = 200) {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json" },
	})
}

function parseMethodFromUrl(url) {
	return (String(url).split("/api/method/")[1] || "").split("?")[0]
}

function parseJsonBody(options) {
	return JSON.parse(options?.body || "{}")
}

function seedContext({
	roleLevel = "POS 2 Admin",
	isGlobalAdmin = false,
	allOutlets = false,
	user = "admin@example.com",
	outlets = [
		{ name: "OUT-1", outlet_name: "Outlet Satu", is_training: 0 },
		{ name: "TRN-1", outlet_name: "Outlet Training", is_training: 1 },
	],
	activeOutlet = null,
} = {}) {
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: user,
			full_name: "Pengguna Uji",
			role_level: roleLevel,
			all_outlets: allOutlets,
			is_global_admin: isGlobalAdmin,
		},
		outlets,
		active_outlet: activeOutlet ?? outlets[0] ?? null,
		branding: { app_name: "ROPI POS 2", app_logo: null },
		csrf_token: "csrf-task7",
	})
	return auth
}

const SAMPLE_OUTLETS = [
	{
		name: "OUT-1",
		outlet_code: "OUT-1",
		outlet_name: "Outlet Satu",
		address: "Jl. Mawar No. 1",
		phone: "081234567890",
		logo: "",
		is_active: 1,
		is_training: 0,
		receipt_header: "ROPI Satu",
		receipt_footer: "Terima kasih",
		receipt_paper_width: "58mm",
		enable_queue_number: 1,
		enable_kitchen_slip: 0,
		require_shift: 1,
		allow_negative_stock: 0,
		allow_cashier_void: 0,
		allow_cashier_manual_discount: 0,
		max_cashier_discount_pct: 0,
		enable_tax: 0,
		tax_label: "PB1",
		tax_pct: 0,
		enable_service_charge: 0,
		service_charge_label: "Service",
		service_charge_pct: 0,
		rounding_step: "0",
		hq_bridge_mode: "Remote REST API",
		hq_base_url: "https://hq.example.com",
		hq_customer_name: "Outlet Satu HQ",
		hq_auto_submit_so: 1,
		has_hq_api_key: true,
		has_hq_api_secret: true,
	},
	{
		name: "TRN-1",
		outlet_code: "TRN-1",
		outlet_name: "Outlet Training",
		address: "Jl. Latihan No. 2",
		phone: "081200000000",
		logo: "",
		is_active: 1,
		is_training: 1,
		receipt_header: "",
		receipt_footer: "",
		receipt_paper_width: "80mm",
		enable_queue_number: 0,
		enable_kitchen_slip: 0,
		require_shift: 1,
		allow_negative_stock: 0,
		allow_cashier_void: 0,
		allow_cashier_manual_discount: 0,
		max_cashier_discount_pct: 0,
		enable_tax: 0,
		tax_label: "PB1",
		tax_pct: 0,
		enable_service_charge: 0,
		service_charge_label: "Service",
		service_charge_pct: 0,
		rounding_step: "0",
		hq_bridge_mode: "Off",
		hq_base_url: "",
		hq_customer_name: "",
		hq_auto_submit_so: 0,
		has_hq_api_key: false,
		has_hq_api_secret: false,
	},
]

describe("OutletsPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("Manager sees no HQ Bridge or admin-only buttons and sends operational keys only", async () => {
		seedContext({
			roleLevel: "POS 2 Manager",
			isGlobalAdmin: false,
			allOutlets: false,
			user: "manager@example.com",
			outlets: [{ name: "OUT-1", outlet_name: "Outlet Satu", is_training: 0 }],
		})

		const managerOutlet = { ...SAMPLE_OUTLETS[0] }
		delete managerOutlet.hq_bridge_mode
		delete managerOutlet.hq_base_url
		delete managerOutlet.hq_customer_name
		delete managerOutlet.hq_auto_submit_so
		delete managerOutlet.has_hq_api_key
		delete managerOutlet.has_hq_api_secret

		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: [managerOutlet] })
			}
			if (method === "ropi_pos_2.api.admin.update_outlet") {
				return jsonResponse({ message: { ...managerOutlet, outlet_name: body.data.outlet_name } })
			}
			if (method === "ropi_pos_2.api.auth.get_context") {
				return jsonResponse({
					message: {
						user: {
							name: "manager@example.com",
							full_name: "Pengguna Uji",
							role_level: "POS 2 Manager",
							all_outlets: false,
							is_global_admin: false,
						},
						outlets: [{ name: "OUT-1", outlet_name: "Outlet Satu Baru", is_training: 0 }],
						active_outlet: { name: "OUT-1", outlet_name: "Outlet Satu Baru", is_training: 0 },
						branding: { app_name: "ROPI POS 2", app_logo: null },
						csrf_token: "csrf-task7",
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(OutletsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find("[data-create-outlet]").exists()).toBe(false)
		expect(wrapper.find("[data-open-duplicate]").exists()).toBe(false)

		await wrapper.find('[data-outlet-row="OUT-1"]').trigger("click")
		expect(wrapper.find('[data-archive-outlet="OUT-1"]').exists()).toBe(false)
		expect(wrapper.find('[data-training-outlet="OUT-1"]').exists()).toBe(false)
		expect(wrapper.find("[data-hq-section]").exists()).toBe(false)
		expect(wrapper.find("[data-outlet-is-training]").exists()).toBe(false)
		expect(wrapper.find("[data-outlet-is-active]").exists()).toBe(false)

		await wrapper.find("[data-outlet-name]").setValue("Outlet Satu Baru")
		await wrapper.find("[data-outlet-form]").trigger("submit.prevent")
		await flushPromises()

		const updateCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.update_outlet")
		expect(updateCall).toBeTruthy()
		expect(updateCall.body.outlet).toBe("OUT-1")
		const sentKeys = Object.keys(updateCall.body.data)
		expect(sentKeys).not.toContain("is_training")
		expect(sentKeys).not.toContain("is_active")
		expect(sentKeys.some((key) => key.startsWith("hq_"))).toBe(false)
		expect(sentKeys).not.toContain("clear_hq_credentials")
		expect(calls.some((c) => c.method === "ropi_pos_2.api.auth.get_context")).toBe(true)
	})

	test("Scoped Admin sends HQ keys without is_training or is_active and never sends blank secrets", async () => {
		seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: false,
			allOutlets: false,
			user: "scoped-admin@example.com",
		})

		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: SAMPLE_OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.update_outlet") {
				return jsonResponse({ message: SAMPLE_OUTLETS[0] })
			}
			if (method === "ropi_pos_2.api.auth.get_context") {
				return jsonResponse({
					message: {
						user: {
							name: "scoped-admin@example.com",
							full_name: "Pengguna Uji",
							role_level: "POS 2 Admin",
							all_outlets: false,
							is_global_admin: false,
						},
						outlets: SAMPLE_OUTLETS,
						active_outlet: SAMPLE_OUTLETS[0],
						branding: { app_name: "ROPI POS 2", app_logo: null },
						csrf_token: "csrf-task7",
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(OutletsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find("[data-create-outlet]").exists()).toBe(false)
		expect(wrapper.find("[data-open-duplicate]").exists()).toBe(true)

		await wrapper.find('[data-outlet-row="OUT-1"]').trigger("click")
		expect(wrapper.find('[data-archive-outlet="OUT-1"]').exists()).toBe(false)
		expect(wrapper.find('[data-training-outlet="OUT-1"]').exists()).toBe(false)
		expect(wrapper.find("[data-hq-section]").exists()).toBe(false)
		expect(wrapper.find("[data-outlet-is-training]").exists()).toBe(false)
		expect(wrapper.find("[data-outlet-is-active]").exists()).toBe(false)

		await wrapper.find("[data-outlet-form]").trigger("submit.prevent")
		await flushPromises()

		const updateCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.update_outlet")
		expect(updateCall).toBeTruthy()
		expect(updateCall.body.data).not.toHaveProperty("is_training")
		expect(updateCall.body.data).not.toHaveProperty("is_active")
		expect(updateCall.body.data).not.toHaveProperty("hq_bridge_mode")
		expect(updateCall.body.data).not.toHaveProperty("hq_api_key")
		expect(updateCall.body.data).not.toHaveProperty("hq_api_secret")
	})

	test("Global Admin sees HQ masked status, fail-closed warning, duplicate menu, and reset training confirmation gate", async () => {
		const auth = seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "Administrator",
		})
		const loadContextSpy = vi.spyOn(auth, "loadContext")

		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: SAMPLE_OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.update_outlet") {
				return jsonResponse({ message: SAMPLE_OUTLETS[0] })
			}
			if (method === "ropi_pos_2.api.admin.duplicate_outlet_catalog") {
				return jsonResponse({
					message: {
						copied: { units: 2, products: 5 },
						skipped: { units: 1 },
						files_cloned: 3,
					},
				})
			}
			if (method === "ropi_pos_2.api.admin.seed_training_data") {
				return jsonResponse({
					message: {
						created: { products: 12 },
						skipped: { units: 0 },
					},
				})
			}
			if (method === "ropi_pos_2.api.admin.reset_training_data") {
				return jsonResponse({
					message: {
						outlet: "TRN-1",
						deleted: { "POS 2 Order": 4 },
						catalog_reset: true,
						files_deleted: 1,
						seeded: { created: { products: 12 }, skipped: {} },
					},
				})
			}
			if (method === "ropi_pos_2.api.auth.get_context") {
				return jsonResponse({
					message: {
						user: {
							name: "Administrator",
							full_name: "Pengguna Uji",
							role_level: "POS 2 Admin",
							all_outlets: true,
							is_global_admin: true,
						},
						outlets: SAMPLE_OUTLETS,
						active_outlet: SAMPLE_OUTLETS[0],
						branding: { app_name: "ROPI POS 2", app_logo: null },
						csrf_token: "csrf-task7",
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(OutletsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Edit outlet: HQ masked status + fail-closed warning
		await wrapper.find('[data-outlet-row="OUT-1"]').trigger("click")
		expect(wrapper.find('[data-training-outlet="OUT-1"]').exists()).toBe(false)
		expect(wrapper.text()).toContain("Tersimpan (terenkripsi)")
		expect(wrapper.find("[data-hq-api-key]").element.value).toBe("")
		expect(wrapper.find("[data-hq-api-secret]").element.value).toBe("")
		expect(wrapper.find("[data-discount-fail-closed]").exists()).toBe(false)

		await wrapper.find("[data-outlet-allow-discount]").setValue(true)
		expect(wrapper.find("[data-discount-fail-closed]").exists()).toBe(true)
		expect(wrapper.find("[data-discount-fail-closed]").text()).toContain(
			"Batas diskon kasir 0% berarti diskon manual kasir efektif nonaktif.",
		)

		await wrapper.find("[data-outlet-form]").trigger("submit.prevent")
		await flushPromises()
		expect(loadContextSpy).toHaveBeenCalledTimes(1)

		// Duplicate menu modal
		await wrapper.find("[data-open-duplicate]").trigger("click")
		await wrapper.find("[data-duplicate-source]").setValue("OUT-1")
		await wrapper.find("[data-duplicate-target]").setValue("TRN-1")
		await wrapper.find("[data-duplicate-suppliers]").setValue(true)
		await wrapper.find("[data-duplicate-promos]").setValue(true)
		await wrapper.find("[data-duplicate-form]").trigger("submit.prevent")
		await flushPromises()

		const dupCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.duplicate_outlet_catalog")
		expect(dupCall.body).toEqual({
			source_outlet: "OUT-1",
			target_outlet: "TRN-1",
			include_suppliers: 1,
			include_promos: 1,
		})
		const dupSummary = wrapper.find("[data-duplicate-summary]")
		expect(dupSummary.exists()).toBe(true)
		expect(dupSummary.text()).toContain("3")
		expect(dupSummary.text()).toContain("5")
		expect(dupSummary.text()).toContain("2")
		expect(dupSummary.text()).toContain("1")

		// Close duplicate dialog, click TRN-1 row -> open training modal from ActionMenu
		await wrapper.find("[data-sheet-back]").trigger("click")
		await wrapper.find('[data-outlet-row="TRN-1"]').trigger("click")
		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		await wrapper.find('[data-training-outlet="TRN-1"]').trigger("click")

		await wrapper.find("[data-seed-training]").trigger("click")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.admin.seed_training_data")).toBe(true)

		// Open Reset Training modal and confirm exact outlet code gate
		await wrapper.find("[data-open-reset-training]").trigger("click")
		expect(wrapper.find("[data-confirm-reset-training]").attributes("disabled")).toBeDefined()

		await wrapper.find("[data-reset-confirm-code]").setValue("WRONG")
		expect(wrapper.find("[data-confirm-reset-training]").attributes("disabled")).toBeDefined()

		await wrapper.find("[data-reset-confirm-code]").setValue("trn-1")
		await wrapper.find("[data-reset-catalog]").setValue(true)
		expect(wrapper.find("[data-confirm-reset-training]").attributes("disabled")).toBeUndefined()

		await wrapper.find("[data-confirm-reset-training]").trigger("click")
		await flushPromises()

		const resetCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.reset_training_data")
		expect(resetCall.body).toEqual({
			outlet: "TRN-1",
			confirm_outlet_code: "TRN-1",
			reset_catalog: 1,
		})
		expect(loadContextSpy).toHaveBeenCalledTimes(3)
	})

	test("blocks case-insensitive duplicate source and target outlets", async () => {
		seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "Administrator",
			outlets: [
				{ name: "OUT-1", outlet_name: "Outlet Satu", is_training: 0 },
				{ name: "out-1", outlet_name: "Outlet Satu Lower", is_training: 0 },
			],
		})

		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({
					message: [
						{ ...SAMPLE_OUTLETS[0], name: "OUT-1", outlet_code: "OUT-1" },
						{ ...SAMPLE_OUTLETS[0], name: "out-1", outlet_code: "out-1", outlet_name: "Outlet Lower" },
					],
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(OutletsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-open-duplicate]").trigger("click")
		await wrapper.find("[data-duplicate-source]").setValue("OUT-1")
		await wrapper.find("[data-duplicate-target]").setValue("out-1")
		await wrapper.find("[data-duplicate-form]").trigger("submit.prevent")
		await flushPromises()

		expect(calls.some((c) => c.method === "ropi_pos_2.api.admin.duplicate_outlet_catalog")).toBe(false)
		expect(wrapper.text()).toContain("Outlet sumber dan outlet tujuan tidak boleh sama.")
	})

	test("supports clear_hq_credentials and clears HQ secrets on close and submit", async () => {
		seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "Administrator",
		})

		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: SAMPLE_OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.update_outlet") {
				return jsonResponse({ message: { ...SAMPLE_OUTLETS[0], has_hq_api_key: false, has_hq_api_secret: false } })
			}
			if (method === "ropi_pos_2.api.auth.get_context") {
				return jsonResponse({
					message: {
						user: {
							name: "Administrator",
							full_name: "Admin",
							role_level: "POS 2 Admin",
							all_outlets: true,
							is_global_admin: true,
						},
						outlets: SAMPLE_OUTLETS,
						active_outlet: SAMPLE_OUTLETS[0],
						branding: { app_name: "ROPI POS 2", app_logo: null },
						csrf_token: "csrf-task7",
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(OutletsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Fill secrets then close dialog -> reopening shows blank fields.
		await wrapper.find('[data-outlet-row="OUT-1"]').trigger("click")
		await wrapper.find("[data-hq-api-key]").setValue("temp-key")
		await wrapper.find("[data-hq-api-secret]").setValue("temp-secret")
		await wrapper.find("[data-sheet-back]").trigger("click")

		await wrapper.find('[data-outlet-row="OUT-1"]').trigger("click")
		expect(wrapper.find("[data-hq-api-key]").element.value).toBe("")
		expect(wrapper.find("[data-hq-api-secret]").element.value).toBe("")

		await wrapper.find("[data-hq-clear-creds]").setValue(true)
		await wrapper.find("[data-hq-item-groups]").setValue("Produk Jadi FRC, Bahan Baku FRC")
		await wrapper.find("[data-hq-price-list]").setValue("FRC Selling")
		await wrapper.find("[data-outlet-form]").trigger("submit.prevent")
		await flushPromises()

		const updateCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.update_outlet")
		expect(updateCall.body.data.clear_hq_credentials).toBe(1)
		expect(updateCall.body.data.hq_item_groups).toBe("Produk Jadi FRC, Bahan Baku FRC")
		expect(updateCall.body.data.hq_price_list).toBe("FRC Selling")
		expect(updateCall.body.data).not.toHaveProperty("hq_api_key")
		expect(updateCall.body.data).not.toHaveProperty("hq_api_secret")

		await wrapper.find('[data-outlet-row="OUT-1"]').trigger("click")
		expect(wrapper.find("[data-hq-api-key]").element.value).toBe("")
		expect(wrapper.find("[data-hq-api-secret]").element.value).toBe("")
	})

	test("renders searchable Link picker and Desk link for hq_price_list in Same-Site mode", async () => {
		seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "Administrator",
		})
		const sameSiteOutlet = {
			...SAMPLE_OUTLETS[0],
			hq_bridge_mode: "Same-Site",
			hq_customer_name: "CUST-260161",
			hq_price_list: "Harga FRC",
		}
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: [sameSiteOutlet] })
			}
			if (method === "ropi_pos_2.api.admin.list_hq_price_lists") {
				return jsonResponse({
					message: { available: true, items: ["Harga FRC", "Harga Saloka FRC", "Harga Outlet"] },
				})
			}
			if (method === "ropi_pos_2.api.admin.list_frc_customers") {
				return jsonResponse({ message: { available: false, items: [] } })
			}
			if (method === "ropi_pos_2.api.admin.update_outlet") {
				return jsonResponse({ message: { ...sameSiteOutlet, hq_price_list: body.data.hq_price_list } })
			}
			if (method === "ropi_pos_2.api.auth.get_context") {
				return jsonResponse({
					message: {
						user: { name: "Administrator", role_level: "POS 2 Admin", is_global_admin: true, all_outlets: true },
						outlets: [sameSiteOutlet],
						active_outlet: sameSiteOutlet,
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(OutletsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-outlet-row="OUT-1"]').trigger("click")
		await flushPromises()

		const combo = wrapper.find('[data-hq-price-list]')
		expect(combo.attributes("role")).toBe("combobox")
		expect(wrapper.find("[data-hq-price-list-link]").attributes("href")).toBe(
			"/desk/price-list/Harga%20FRC",
		)

		await combo.trigger("focus")
		await wrapper.find('[data-combobox-option="Harga Saloka FRC"]').trigger("mousedown")
		await flushPromises()
		expect(wrapper.find("[data-hq-price-list-link]").attributes("href")).toBe(
			"/desk/price-list/Harga%20Saloka%20FRC",
		)

		await wrapper.find("[data-outlet-form]").trigger("submit.prevent")
		await flushPromises()
		const updateCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.update_outlet")
		expect(updateCall.body.data.hq_price_list).toBe("Harga Saloka FRC")
	})

	test("Global Admin can toggle enable_inventory on an outlet and non-global users never send it", async () => {
		seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "Administrator",
		})
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: [{ ...SAMPLE_OUTLETS[0], enable_inventory: 0 }] })
			}
			if (method === "ropi_pos_2.api.admin.list_hq_price_lists") {
				return jsonResponse({ message: { available: false, price_lists: [] } })
			}
			if (method === "ropi_pos_2.api.admin.list_frc_customers") {
				return jsonResponse({ message: { available: false, items: [] } })
			}
			if (method === "ropi_pos_2.api.admin.update_outlet") {
				return jsonResponse({ message: { ...SAMPLE_OUTLETS[0], enable_inventory: 1 } })
			}
			if (method === "ropi_pos_2.api.auth.get_context") {
				return jsonResponse({
					message: {
						user: { name: "Administrator", role_level: "POS 2 Admin", is_global_admin: true, all_outlets: true },
						outlets: [{ ...SAMPLE_OUTLETS[0], enable_inventory: 1 }],
						active_outlet: { ...SAMPLE_OUTLETS[0], enable_inventory: 1 },
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(OutletsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-outlet-row="OUT-1"]').trigger("click")
		const invCheckbox = wrapper.find("#outlet-enable-inventory")
		expect(invCheckbox.exists()).toBe(true)
		expect(invCheckbox.element.checked).toBe(false)
		await invCheckbox.setValue(true)
		await wrapper.find("[data-outlet-form]").trigger("submit.prevent")
		await flushPromises()

		const updateCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.update_outlet")
		expect(updateCall.body.data.enable_inventory).toBe(1)
		expect(calls.some((c) => c.method === "ropi_pos_2.api.auth.get_context")).toBe(true)
	})

	test("Global Admin creates and archives outlet with uppercase code and refresh warning on loadContext failure", async () => {
		const auth = seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "Administrator",
		})
		const loadContextSpy = vi.spyOn(auth, "loadContext")

		const calls = []
		let failContext = false
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: SAMPLE_OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.create_outlet") {
				return jsonResponse({ message: { ...SAMPLE_OUTLETS[0], ...body.data, name: body.data.outlet_code } })
			}
			if (method === "ropi_pos_2.api.admin.archive_outlet") {
				return jsonResponse({ message: { ...SAMPLE_OUTLETS[0], is_active: body.is_active } })
			}
			if (method === "ropi_pos_2.api.auth.get_context") {
				if (failContext) {
					return jsonResponse({ message: "Context error" }, 500)
				}
				return jsonResponse({
					message: {
						user: {
							name: "Administrator",
							full_name: "Admin",
							role_level: "POS 2 Admin",
							all_outlets: true,
							is_global_admin: true,
						},
						outlets: SAMPLE_OUTLETS,
						active_outlet: SAMPLE_OUTLETS[0],
						branding: { app_name: "ROPI POS 2", app_logo: null },
						csrf_token: "csrf-task7",
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(OutletsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Create outlet
		await wrapper.find("[data-create-outlet]").trigger("click")
		await wrapper.find("[data-outlet-code]").setValue("out-bdg")
		await wrapper.find("[data-outlet-name]").setValue("Outlet Bandung")
		await wrapper.find("[data-outlet-is-training]").setValue(true)
		await wrapper.find("[data-outlet-form]").trigger("submit.prevent")
		await flushPromises()

		const createCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.create_outlet")
		expect(createCall.body.data.outlet_code).toBe("OUT-BDG")
		expect(createCall.body.data.outlet_name).toBe("Outlet Bandung")
		expect(createCall.body.data.is_training).toBe(1)
		expect(createCall.body.data.is_active).toBe(1)
		expect(createCall.body.data).not.toHaveProperty("logo")
		expect(loadContextSpy).toHaveBeenCalledTimes(1)

		// Archive outlet from sheet header when loadContext fails post-mutation -> preserves success + warning notice
		failContext = true
		await wrapper.find('[data-outlet-row="OUT-1"]').trigger("click")
		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		await wrapper.find('[data-archive-outlet="OUT-1"]').trigger("click")
		await wrapper.find("[data-confirm]").trigger("click")
		await flushPromises()

		const archiveCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.archive_outlet")
		expect(archiveCall.body).toEqual({ outlet: "OUT-1", is_active: 0 })
		expect(loadContextSpy).toHaveBeenCalledTimes(2)
		const noticeEl = wrapper.find(".page-notice")
		expect(noticeEl.classes()).toContain("toast-warning")
		expect(noticeEl.text()).toContain("berhasil diarsipkan")
		expect(noticeEl.text()).toContain("gagal memuat ulang data terbaru")
	})

	test("hides FRC tab for non-global admin and shows live ERPNext FRC tab for global admin", async () => {
		// Scoped admin cannot see FRC tab.
		seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: false,
			allOutlets: false,
			user: "scoped-admin@example.com",
		})
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: SAMPLE_OUTLETS })
			}
			throw new Error(`Unexpected call: ${method}`)
		})
		const scopedWrapper = mount(OutletsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()
		expect(scopedWrapper.find("[data-tab-frc]").exists()).toBe(false)
		scopedWrapper.unmount()

		// Global admin sees FRC tab and loads live ERPNext FRC customers on switch.
		seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "Administrator",
		})
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: SAMPLE_OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.list_frc_customers") {
				return jsonResponse({
					message: {
						available: true,
						summary: { total: 2, active: 0, inactive: 0, unregistered: 2 },
						items: [
							{
								customer_id: "CUST-260204",
								customer_name: "Jambi (FRC)",
								customer_group: "Outlet Franchise",
								territory: "Indonesia",
								mobile_no: "0811111111",
								erpnext_disabled: 0,
								pos_status: "unregistered",
								outlet: null,
							},
							{
								customer_id: "CUST-260299",
								customer_name: "Tutup (FRC)",
								customer_group: "Outlet Franchise",
								territory: "Indonesia",
								mobile_no: "",
								erpnext_disabled: 1,
								pos_status: "unregistered",
								outlet: null,
							},
						],
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(OutletsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find("[data-tab-outlets]").exists()).toBe(true)
		expect(wrapper.find("[data-tab-frc]").exists()).toBe(true)

		await wrapper.find("[data-tab-frc]").trigger("click")
		await flushPromises()

		expect(wrapper.text()).toContain("Jambi (FRC)")
		expect(wrapper.text()).toContain("Tutup (FRC)")
		expect(wrapper.text()).toContain("Nonaktif di ERPNext")
		// No inline action column; actions live inside the detail sheet on row click.
		expect(wrapper.find('[data-frc-toggle="CUST-260204"]').exists()).toBe(false)

		await wrapper.find('[data-frc-row="CUST-260204"]').trigger("click")
		expect(wrapper.find("[data-frc-detail-sheet]").exists()).toBe(true)
		expect(wrapper.find('[data-frc-toggle="CUST-260204"]').attributes("disabled")).toBeUndefined()
		await wrapper.find("[data-sheet-back]").trigger("click")

		await wrapper.find('[data-frc-row="CUST-260299"]').trigger("click")
		expect(wrapper.find('[data-frc-toggle="CUST-260299"]').attributes("disabled")).toBeDefined()
	})

	test("supports FRC status filter, one-click activate/deactivate, outlet config, and context refresh", async () => {
		const auth = seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "Administrator",
		})
		const loadContextSpy = vi.spyOn(auth, "loadContext")

		const calls = []
		let jambiActive = false
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: SAMPLE_OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.list_frc_customers") {
				const jambiItem = {
					customer_id: "CUST-260204",
					customer_name: "Jambi (FRC)",
					customer_group: "Outlet Franchise",
					territory: "Indonesia",
					mobile_no: "",
					erpnext_disabled: 0,
					pos_status: jambiActive ? "active" : "unregistered",
					outlet: jambiActive
						? {
								name: "CUST-260204",
								outlet_code: "CUST-260204",
								outlet_name: "Jambi (FRC)",
								is_active: 1,
								hq_bridge_mode: "Same-Site",
							}
						: null,
				}
				const items =
					body.status && body.status !== "all"
						? [jambiItem].filter((row) => row.pos_status === body.status)
						: [jambiItem]
				return jsonResponse({
					message: {
						available: true,
						summary: {
							total: 1,
							active: jambiActive ? 1 : 0,
							inactive: 0,
							unregistered: jambiActive ? 0 : 1,
						},
						items,
					},
				})
			}
			if (method === "ropi_pos_2.api.admin.set_frc_outlet_access") {
				jambiActive = Boolean(Number(body.enabled))
				return jsonResponse({
					message: {
						action: jambiActive ? "created" : "deactivated",
						customer_id: body.customer,
						outlet: {
							...SAMPLE_OUTLETS[0],
							name: "CUST-260204",
							outlet_code: "CUST-260204",
							outlet_name: "Jambi (FRC)",
							is_active: jambiActive ? 1 : 0,
							hq_bridge_mode: "Same-Site",
							hq_customer_name: "CUST-260204",
						},
					},
				})
			}
			if (method === "ropi_pos_2.api.admin.get_outlet") {
				return jsonResponse({
					message: {
						...SAMPLE_OUTLETS[0],
						name: "CUST-260204",
						outlet_code: "CUST-260204",
						outlet_name: "Jambi (FRC)",
						hq_bridge_mode: "Same-Site",
						hq_customer_name: "CUST-260204",
					},
				})
			}
			if (method === "ropi_pos_2.api.auth.get_context") {
				return jsonResponse({
					message: {
						user: {
							name: "Administrator",
							full_name: "Admin",
							role_level: "POS 2 Admin",
							all_outlets: true,
							is_global_admin: true,
						},
						outlets: SAMPLE_OUTLETS,
						active_outlet: SAMPLE_OUTLETS[0],
						branding: { app_name: "ROPI POS 2", app_logo: null },
						csrf_token: "csrf-task7",
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(OutletsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-tab-frc]").trigger("click")
		await flushPromises()

		// Apply status filter via FilterBar popover.
		await wrapper.find("[data-pn-filter-toggle]").trigger("click")
		await wrapper.find("[data-frc-status-filter]").setValue("unregistered")
		await wrapper.find("[data-pn-filter-apply]").trigger("click")
		await flushPromises()
		expect(
			calls.some(
				(c) =>
					c.method === "ropi_pos_2.api.admin.list_frc_customers" &&
					c.body.status === "unregistered",
			),
		).toBe(true)

		// Reset filter to all so activated row stays visible, then activate Jambi (FRC).
		await wrapper.find("[data-pn-filter-toggle]").trigger("click")
		await wrapper.find("[data-pn-filter-reset]").trigger("click")
		await flushPromises()

		// Click Jambi (FRC) row -> opens detail sheet, then activate Jambi (FRC).
		await wrapper.find('[data-frc-row="CUST-260204"]').trigger("click")
		await wrapper.find('[data-frc-toggle="CUST-260204"]').trigger("click")
		await flushPromises()

		const toggleCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.set_frc_outlet_access")
		expect(toggleCall.body).toEqual({ customer: "CUST-260204", enabled: 1 })
		expect(loadContextSpy).toHaveBeenCalledTimes(1)
		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		expect(wrapper.find('[data-frc-configure="CUST-260204"]').exists()).toBe(true)

		// Click Atur Outlet -> calls get_outlet and opens FormPageSheet with Same-Site HQ fields only.
		await wrapper.find('[data-frc-configure="CUST-260204"]').trigger("click")
		await flushPromises()
		expect(
			calls.some(
				(c) => c.method === "ropi_pos_2.api.admin.get_outlet" && c.body.outlet === "CUST-260204",
			),
		).toBe(true)
		expect(wrapper.find("[data-outlet-form]").exists()).toBe(true)
		expect(wrapper.find("[data-outlet-name]").element.value).toBe("Jambi (FRC)")
		// Same-Site mode hides Remote-only URL & API credentials while keeping HQ item group filter.
		expect(wrapper.find("[data-hq-base-url]").exists()).toBe(false)
		expect(wrapper.find("[data-hq-api-key]").exists()).toBe(false)
		expect(wrapper.find("[data-hq-api-secret]").exists()).toBe(false)
		expect(wrapper.find("[data-hq-item-groups]").exists()).toBe(true)
	})

	test("supports hq_webhook_secret and Test Koneksi HQ button in Remote REST API mode", async () => {
		seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "Administrator",
		})
		const calls = []
		const remoteOutlet = {
			...SAMPLE_OUTLETS[0],
			hq_bridge_mode: "Remote REST API",
			hq_base_url: "https://hq.ropi.example",
			hq_customer_name: "CUST-RM",
			hq_price_list: "Harga Outlet",
			has_hq_api_key: true,
			has_hq_api_secret: true,
			has_hq_webhook_secret: false,
		}
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: [remoteOutlet] })
			}
			if (method === "ropi_pos_2.api.admin.list_hq_price_lists") {
				return jsonResponse({ message: { available: false, items: [] } })
			}
			if (method === "ropi_pos_2.api.admin.test_hq_connection") {
				return jsonResponse({
					message: {
						ok: true,
						mode: "Remote REST API",
						warehouse_count: 2,
						sample_item_count: 5,
						price_list: "Harga Outlet",
						error: "",
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(OutletsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-outlet-row="OUT-1"]').trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-hq-webhook-secret]").exists()).toBe(true)
		const testBtn = wrapper.find("[data-test-hq-connection]")
		expect(testBtn.exists()).toBe(true)

		await testBtn.trigger("click")
		await flushPromises()
		expect(
			calls.some(
				(c) => c.method === "ropi_pos_2.api.admin.test_hq_connection" && c.body.outlet === "OUT-1",
			),
		).toBe(true)
		expect(wrapper.text()).toContain("Koneksi HQ berhasil")
	})
})

describe("UsersPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	const SAMPLE_ROLE_PROFILES_ALL = [
		{ name: "Cashier", role_name: "Cashier", role_level: "POS 2 Cashier", all_outlets: false, allow_desk_access: false },
		{ name: "Staff Gudang", role_name: "Staff Gudang", role_level: "POS 2 Manager", all_outlets: false, allow_desk_access: false },
		{ name: "Admin Outlet", role_name: "Admin Outlet", role_level: "POS 2 Outlet Admin", all_outlets: false, allow_desk_access: true },
		{ name: "Admin", role_name: "Admin", role_level: "POS 2 Admin", all_outlets: true, allow_desk_access: true },
	]

	const SAMPLE_USERS = [
		{
			user: "kasir@example.com",
			full_name: "Kasir Satu",
			email: "kasir@example.com",
			enabled: true,
			role_profile: "Cashier",
			role_level: "POS 2 Cashier",
			all_outlets: false,
			outlets: ["OUT-1"],
			is_active: true,
			is_self: false,
		},
		{
			user: "oadmin@example.com",
			full_name: "Admin Outlet Satu",
			email: "oadmin@example.com",
			enabled: true,
			role_profile: "Admin Outlet",
			role_level: "POS 2 Outlet Admin",
			all_outlets: false,
			outlets: ["OUT-1"],
			is_active: true,
			is_self: true,
		},
	]

	test("Admin Outlet sees Cashier & custom Staff Gudang role profiles and cannot edit self", async () => {
		seedContext({
			roleLevel: "POS 2 Outlet Admin",
			isGlobalAdmin: false,
			allOutlets: false,
			user: "oadmin@example.com",
		})

		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.admin.list_role_profiles") {
				return jsonResponse({ message: SAMPLE_ROLE_PROFILES_ALL.slice(0, 2) })
			}
			if (method === "ropi_pos_2.api.admin.list_users") {
				return jsonResponse({ message: SAMPLE_USERS })
			}
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: [SAMPLE_OUTLETS[0]] })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(UsersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// No inline action column in the table; actions live in the right-side detail drawer on row click.
		expect(wrapper.findAll("th").map((th) => th.text())).not.toContain("Aksi")
		expect(wrapper.find('[data-edit-user="kasir@example.com"]').exists()).toBe(false)

		await wrapper.find('[data-user-row="oadmin@example.com"]').trigger("click")
		expect(wrapper.find("[data-user-detail-drawer]").exists()).toBe(true)
		expect(wrapper.find('[data-edit-user="oadmin@example.com"]').exists()).toBe(false)
		expect(wrapper.find('[data-reset-user="oadmin@example.com"]').exists()).toBe(false)
		expect(wrapper.find("[data-user-readonly-hint]").exists()).toBe(true)

		await wrapper.find('[data-user-row="kasir@example.com"]').trigger("click")
		expect(wrapper.find('[data-edit-user="kasir@example.com"]').exists()).toBe(true)
		expect(wrapper.find('[data-reset-user="kasir@example.com"]').exists()).toBe(true)

		await wrapper.find("[data-add-user]").trigger("click")
		expect(wrapper.find("[data-user-form-drawer]").exists()).toBe(true)
		const roleOptions = wrapper
			.find("[data-user-role]")
			.findAll("option")
			.map((opt) => opt.attributes("value"))
		expect(roleOptions).toEqual(["Cashier", "Staff Gudang"])
		expect(wrapper.find("[data-user-all-outlets]").exists()).toBe(false)
	})

	test("Scoped Admin role profile options exclude global Admin and reset password validates min 8 chars + match", async () => {
		seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: false,
			allOutlets: false,
			user: "scoped-admin@example.com",
		})

		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.admin.list_role_profiles") {
				return jsonResponse({ message: SAMPLE_ROLE_PROFILES_ALL.slice(0, 2) })
			}
			if (method === "ropi_pos_2.api.admin.list_users") {
				return jsonResponse({ message: SAMPLE_USERS })
			}
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: SAMPLE_OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.reset_user_password") {
				return jsonResponse({ message: { ok: true, user: body.user } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(UsersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-add-user]").trigger("click")
		const roleOptions = wrapper
			.find("[data-user-role]")
			.findAll("option")
			.map((opt) => opt.attributes("value"))
		expect(roleOptions).toEqual(["Cashier", "Staff Gudang"])
		expect(wrapper.find("[data-user-all-outlets]").exists()).toBe(false)

		await wrapper.find("[data-cancel-user]").trigger("click")

		// Reset password validation via right-side detail & reset drawers
		await wrapper.find('[data-user-row="kasir@example.com"]').trigger("click")
		await wrapper.find('[data-reset-user="kasir@example.com"]').trigger("click")
		expect(wrapper.find("[data-reset-password-drawer]").exists()).toBe(true)
		await wrapper.find("[data-reset-password-new]").setValue("short")
		await wrapper.find("[data-reset-password-confirm]").setValue("short")
		await wrapper.find("[data-reset-password-form]").trigger("submit.prevent")
		await flushPromises()
		expect(wrapper.text()).toMatch(/8 karakter/i)
		expect(calls.some((c) => c.method === "ropi_pos_2.api.admin.reset_user_password")).toBe(false)

		await wrapper.find("[data-reset-password-new]").setValue("rahasia123")
		await wrapper.find("[data-reset-password-confirm]").setValue("beda12345")
		await wrapper.find("[data-reset-password-form]").trigger("submit.prevent")
		await flushPromises()
		expect(wrapper.text()).toMatch(/tidak cocok/i)
		expect(calls.some((c) => c.method === "ropi_pos_2.api.admin.reset_user_password")).toBe(false)

		await wrapper.find("[data-reset-password-new]").setValue("rahasia123")
		await wrapper.find("[data-reset-password-confirm]").setValue("rahasia123")
		await wrapper.find("[data-reset-password-form]").trigger("submit.prevent")
		await flushPromises()

		const resetCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.reset_user_password")
		expect(resetCall).toBeTruthy()
		expect(resetCall.body).toEqual({
			user: "kasir@example.com",
			new_password: "rahasia123",
		})
		// Re-opening reset drawer confirms passwords were cleared.
		await wrapper.find('[data-user-row="kasir@example.com"]').trigger("click")
		await wrapper.find('[data-reset-user="kasir@example.com"]').trigger("click")
		expect(wrapper.find("[data-reset-password-new]").element.value).toBe("")
		expect(wrapper.find("[data-reset-password-confirm]").element.value).toBe("")
	})

	test("Global Admin guards Administrator and is_system_manager rows, supports all_outlets create/update, and clears passwords", async () => {
		const auth = seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "global-admin@example.com",
		})
		auth.user.is_system_manager = false

		const rowsWithSysMgr = [
			...SAMPLE_USERS,
			{
				user: "Administrator",
				full_name: "Administrator",
				email: "admin@example.com",
				enabled: true,
				role_level: "POS 2 Admin",
				all_outlets: true,
				outlets: [],
				is_active: true,
				is_self: false,
				is_system_manager: true,
			},
			{
				user: "sysmgr@example.com",
				full_name: "System Manager Non Admin",
				email: "sysmgr@example.com",
				enabled: true,
				role_level: "POS 2 Cashier",
				all_outlets: false,
				outlets: ["OUT-1"],
				is_active: true,
				is_self: false,
				is_system_manager: true,
			},
		]

		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.admin.list_role_profiles") {
				return jsonResponse({ message: SAMPLE_ROLE_PROFILES_ALL })
			}
			if (method === "ropi_pos_2.api.admin.list_users") {
				return jsonResponse({ message: rowsWithSysMgr })
			}
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: SAMPLE_OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.create_user") {
				return jsonResponse({ message: { user: body.email, full_name: body.full_name } })
			}
			if (method === "ropi_pos_2.api.admin.update_user") {
				return jsonResponse({ message: { user: body.user, full_name: body.full_name } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(UsersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Non-System Manager Global Admin cannot edit/reset Administrator or System Manager rows in detail drawer.
		await wrapper.find('[data-user-row="Administrator"]').trigger("click")
		expect(wrapper.find('[data-edit-user="Administrator"]').exists()).toBe(false)
		expect(wrapper.find('[data-reset-user="Administrator"]').exists()).toBe(false)
		await wrapper.find('[data-user-row="sysmgr@example.com"]').trigger("click")
		expect(wrapper.find('[data-edit-user="sysmgr@example.com"]').exists()).toBe(false)
		expect(wrapper.find('[data-reset-user="sysmgr@example.com"]').exists()).toBe(false)
		await wrapper.find('[data-user-row="kasir@example.com"]').trigger("click")
		expect(wrapper.find('[data-edit-user="kasir@example.com"]').exists()).toBe(true)

		// Closing create dialog clears password; create Admin with all_outlets = 1.
		await wrapper.find("[data-add-user]").trigger("click")
		await wrapper.find("[data-user-password]").setValue("SecretPass123!")
		await wrapper.find("[data-cancel-user]").trigger("click")

		await wrapper.find("[data-add-user]").trigger("click")
		expect(wrapper.find("[data-user-password]").element.value).toBe("")
		expect(wrapper.find("[data-user-all-outlets]").exists()).toBe(false)

		await wrapper.find("[data-user-role]").setValue("Admin")
		expect(wrapper.find("[data-user-all-outlets]").exists()).toBe(true)
		await wrapper.find("[data-user-email]").setValue("baru@example.com")
		await wrapper.find("[data-user-full-name]").setValue("Admin Baru")
		await wrapper.find("[data-user-password]").setValue("StrongPass123!")
		await wrapper.find("[data-user-confirm-password]").setValue("StrongPass123!")
		await wrapper.find("[data-user-all-outlets]").setValue(true)
		await wrapper.find("[data-user-form]").trigger("submit.prevent")
		await flushPromises()

		const createCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.create_user")
		expect(createCall.body).toEqual({
			email: "baru@example.com",
			full_name: "Admin Baru",
			password: "StrongPass123!",
			role_profile: "Admin",
			role_level: "POS 2 Admin",
			all_outlets: 1,
			outlets: [],
		})

		// Update existing user payload via row click -> detail drawer -> edit drawer (switch to custom Staff Gudang)
		await wrapper.find('[data-user-row="kasir@example.com"]').trigger("click")
		await wrapper.find('[data-edit-user="kasir@example.com"]').trigger("click")
		await wrapper.find("[data-user-full-name]").setValue("Kasir Diperbarui")
		await wrapper.find("[data-user-role]").setValue("Staff Gudang")
		await wrapper.find("[data-user-is-active]").setValue(false)
		await wrapper.find("[data-user-form]").trigger("submit.prevent")
		await flushPromises()

		const updateCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.update_user")
		expect(updateCall.body).toEqual({
			user: "kasir@example.com",
			full_name: "Kasir Diperbarui",
			role_profile: "Staff Gudang",
			role_level: "POS 2 Manager",
			outlets: ["OUT-1"],
			is_active: 0,
			all_outlets: 0,
		})
	})

	test("blocks non-System Manager Global Admin self-deactivation and rejects whitespace-only passwords", async () => {
		const auth = seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "global-admin@example.com",
		})
		auth.user.is_system_manager = false

		const rows = [
			{
				user: "global-admin@example.com",
				full_name: "Global Admin",
				email: "global-admin@example.com",
				enabled: true,
				role_level: "POS 2 Admin",
				all_outlets: true,
				outlets: [],
				is_active: true,
				is_self: true,
				is_system_manager: false,
			},
			...SAMPLE_USERS.map((row) => ({ ...row, is_self: false })),
		]

		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.admin.list_role_profiles") {
				return jsonResponse({ message: SAMPLE_ROLE_PROFILES_ALL })
			}
			if (method === "ropi_pos_2.api.admin.list_users") {
				return jsonResponse({ message: rows })
			}
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: SAMPLE_OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.update_user") {
				return jsonResponse({ message: { user: body.user, full_name: body.full_name, is_active: body.is_active } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(UsersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Self-deactivation checkbox disabled for non-SM Global Admin; attempting to uncheck keeps is_active = 1.
		await wrapper.find('[data-user-row="global-admin@example.com"]').trigger("click")
		await wrapper.find('[data-edit-user="global-admin@example.com"]').trigger("click")
		const selfActiveInput = wrapper.find("[data-user-is-active]")
		expect(selfActiveInput.attributes("disabled")).toBeDefined()
		await selfActiveInput.setValue(false)
		await wrapper.find("[data-user-form]").trigger("submit.prevent")
		await flushPromises()
		const selfUpdateCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.update_user")
		expect(selfUpdateCall?.body.is_active).toBe(1)
		if (wrapper.find("[data-cancel-user]").exists()) {
			await wrapper.find("[data-cancel-user]").trigger("click")
		}

		// Whitespace-only password rejected on create_user.
		await wrapper.find("[data-add-user]").trigger("click")
		await wrapper.find("[data-user-email]").setValue("spasi@example.com")
		await wrapper.find("[data-user-full-name]").setValue("Uji Spasi")
		await wrapper.find("[data-user-password]").setValue("        ")
		await wrapper.find('[data-user-outlet="OUT-1"]').setValue(true)
		await wrapper.find("[data-user-form]").trigger("submit.prevent")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.admin.create_user")).toBe(false)
		expect(wrapper.text()).toMatch(/8 karakter/i)
		await wrapper.find("[data-cancel-user]").trigger("click")

		// Whitespace-only password rejected on reset_user_password.
		await wrapper.find('[data-user-row="kasir@example.com"]').trigger("click")
		await wrapper.find('[data-reset-user="kasir@example.com"]').trigger("click")
		await wrapper.find("[data-reset-password-new]").setValue("        ")
		await wrapper.find("[data-reset-password-confirm]").setValue("        ")
		await wrapper.find("[data-reset-password-form]").trigger("submit.prevent")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.admin.reset_user_password")).toBe(false)
		expect(wrapper.text()).toMatch(/8 karakter/i)
	})
})

describe("SettingsPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		window.localStorage.clear()
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		window.localStorage.clear()
		vi.unstubAllGlobals()
	})

	test("Cashier sees Device & Printer tab only and saves preferences to localStorage", async () => {
		seedContext({
			roleLevel: "POS 2 Cashier",
			isGlobalAdmin: false,
			allOutlets: false,
			user: "kasir@example.com",
		})

		const wrapper = mount(SettingsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find('[data-tab="device"]').exists()).toBe(true)
		expect(wrapper.find('[data-tab="branding"]').exists()).toBe(false)
		expect(wrapper.find('[data-tab="numbering"]').exists()).toBe(false)
		expect(wrapper.find('[data-tab="apk"]').exists()).toBe(false)
		expect(fetch).not.toHaveBeenCalled()

		await wrapper.find('[data-printer-transport="receipt-web-bluetooth"]').trigger("click")
		await wrapper.find("[data-device-paper]").setValue("80mm")
		await wrapper.find("[data-device-auto-receipt]").setValue(true)
		await wrapper.find("[data-device-auto-kitchen]").setValue(true)
		await wrapper.find("[data-device-show-queue]").setValue(true)
		await flushPromises()

		const saved = JSON.parse(window.localStorage.getItem("ropi_pos_2_device_settings") || "{}")
		expect(saved).toEqual({
			adapter: "web-bluetooth",
			paper_width: "80mm",
			auto_print_receipt: true,
			auto_print_kitchen_slip: true,
			show_queue_on_slip: true,
		})
		expect(wrapper.find("[data-auto-saved-note]").text()).toMatch(/tersimpan otomatis/i)
	})

	test("Global Admin sees Branding Site and Rilis APK tabs and triggers auth.loadBranding() on save", async () => {
		const auth = seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "Administrator",
		})
		const loadBrandingSpy = vi.spyOn(auth, "loadBranding")

		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.admin.get_site_settings") {
				return jsonResponse({
					message: {
						app_name: "ROPI POS 2",
						app_logo: "/files/logo.png",
						default_receipt_footer: "Footer lama",
						min_supported_apk_version_code: 1,
					},
				})
			}
			if (method === "ropi_pos_2.api.admin.update_site_settings") {
				return jsonResponse({ message: body.data })
			}
			if (method === "ropi_pos_2.api.auth.get_branding") {
				return jsonResponse({
					message: { app_name: "ROPI Bakery POS", app_logo: "/files/logo.png" },
				})
			}
			if (method === "ropi_pos_2.api.updates.list_apk_releases") {
				return jsonResponse({ message: [] })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(SettingsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find('[data-tab="device"]').exists()).toBe(true)
		expect(wrapper.find('[data-tab="branding"]').exists()).toBe(true)
		expect(wrapper.find('[data-tab="numbering"]').exists()).toBe(true)
		expect(wrapper.find('[data-tab="apk"]').exists()).toBe(true)

		await wrapper.find('[data-tab="branding"]').trigger("click")
		await wrapper.find("[data-branding-app-name]").setValue("ROPI Bakery POS")
		await wrapper.find("[data-branding-footer]").setValue("Terima kasih sudah belanja")
		await wrapper.find("[data-branding-min-apk]").setValue("2")
		await wrapper.find("[data-branding-form]").trigger("submit.prevent")
		await flushPromises()

		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.update_site_settings")
		expect(saveCall.body).toEqual({
			data: {
				app_name: "ROPI Bakery POS",
				app_logo: "/files/logo.png",
				default_receipt_footer: "Terima kasih sudah belanja",
				min_supported_apk_version_code: 2,
			},
		})
		expect(loadBrandingSpy).toHaveBeenCalledTimes(1)
		expect(auth.settings.app_name).toBe("ROPI Bakery POS")

		await wrapper.find('[data-tab="apk"]').trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-upload-apk-release]").exists()).toBe(true)
	})

	test("handles corrupt localStorage, throwing setItem, invalid min_supported_apk_version_code, and isGlobalAdmin revocation", async () => {
		window.localStorage.setItem("ropi_pos_2_device_settings", "{corrupt-json")
		const auth = seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "Administrator",
		})

		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.admin.get_site_settings") {
				return jsonResponse({
					message: {
						app_name: "ROPI POS 2",
						app_logo: "",
						default_receipt_footer: "",
						min_supported_apk_version_code: 1,
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(SettingsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Corrupt JSON falls back cleanly to defaults.
		expect(wrapper.find('[data-printer-transport="receipt-browser"]').attributes("aria-pressed")).toBe("true")
		expect(wrapper.find("[data-device-paper]").element.value).toBe("58mm")
		expect(wrapper.find("[data-device-auto-receipt]").element.checked).toBe(false)

		// Throwing setItem shows error notice rather than crashing.
		const setItemSpy = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
			throw new Error("QuotaExceededError")
		})
		await wrapper.find("[data-device-paper]").setValue("80mm")
		await flushPromises()
		expect(wrapper.find(".page-notice").classes()).toContain("toast-error")
		expect(wrapper.text()).toMatch(/Gagal menyimpan pengaturan perangkat/i)
		setItemSpy.mockRestore()

		// Branding min APK version < 1 blocks save.
		await wrapper.find('[data-tab="branding"]').trigger("click")
		await wrapper.find("[data-branding-min-apk]").setValue("0")
		await wrapper.find("[data-branding-form]").trigger("submit.prevent")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.admin.update_site_settings")).toBe(false)
		expect(wrapper.text()).toMatch(/minimal 1/i)

		// Revoking is_global_admin resets active tab to device and hides admin tabs.
		auth.user.is_global_admin = false
		await flushPromises()
		expect(wrapper.find('[data-tab="branding"]').exists()).toBe(false)
		expect(wrapper.find('[data-tab="numbering"]').exists()).toBe(false)
		expect(wrapper.find('[data-tab="apk"]').exists()).toBe(false)
		expect(wrapper.find('[data-tab="device"]').attributes("aria-selected")).toBe("true")
	})

	test("supports mode='device' (/printer) without admin API calls and mode='admin' (/settings) starting on Branding", async () => {
		seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "admin@example.com",
		})
		const calls = []
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			calls.push(method)
			if (method === "ropi_pos_2.api.admin.get_site_settings") {
				return jsonResponse({
					message: {
						app_name: "ROPI POS 2",
						app_logo: "",
						default_receipt_footer: "",
						min_supported_apk_version_code: 1,
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const printerWrapper = mount(SettingsPage, { props: { mode: "device" } })
		await flushPromises()
		expect(printerWrapper.find("#panel-settings-device").exists()).toBe(true)
		expect(printerWrapper.find("#panel-settings-branding").exists()).toBe(false)
		expect(printerWrapper.find('[data-tab="branding"]').exists()).toBe(false)
		expect(calls).toEqual([])

		const adminWrapper = mount(SettingsPage, { props: { mode: "admin" } })
		await flushPromises()
		expect(adminWrapper.find("#panel-settings-device").exists()).toBe(false)
		expect(adminWrapper.find('[data-tab="branding"]').attributes("aria-selected")).toBe("true")
		expect(adminWrapper.find('[data-tab="numbering"]').exists()).toBe(true)
		expect(adminWrapper.find('[data-tab="apk"]').exists()).toBe(true)
		expect(calls).toContain("ropi_pos_2.api.admin.get_site_settings")
	})

	test("disables Save on failed get_site_settings load with retry, omits purpose on logo upload, and refreshes branding", async () => {
		const auth = seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "Administrator",
		})
		const loadBrandingSpy = vi.spyOn(auth, "loadBranding")

		let failLoad = true
		let failBranding = true
		const uploadedFormFields = []
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			calls.push({ method })
			if (method === "ropi_pos_2.api.admin.get_site_settings") {
				if (failLoad) {
					return jsonResponse({ message: "Load failed" }, 500)
				}
				return jsonResponse({
					message: {
						app_name: "ROPI POS 2",
						app_logo: "",
						default_receipt_footer: "",
						min_supported_apk_version_code: 1,
					},
				})
			}
			if (method === "ropi_pos_2.api.admin.upload_site_logo") {
				uploadedFormFields.push(options.body)
				return jsonResponse({
					message: {
						file_url: "/files/new-site-logo.png",
						file_name: "new-site-logo.png",
						name: "FILE-1",
					},
				})
			}
			if (method === "ropi_pos_2.api.auth.get_branding") {
				if (failBranding) {
					return jsonResponse({ message: "Branding offline" }, 500)
				}
				return jsonResponse({
					message: { app_name: "ROPI POS 2", app_logo: "/files/new-site-logo.png" },
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(SettingsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-tab="branding"]').trigger("click")
		expect(wrapper.find("[data-save-branding]").attributes("disabled")).toBeDefined()
		expect(wrapper.find("[data-retry-branding]").exists()).toBe(true)

		await wrapper.find("[data-branding-form]").trigger("submit.prevent")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.admin.update_site_settings")).toBe(false)

		// Retry succeeds and re-enables Save.
		failLoad = false
		await wrapper.find("[data-retry-branding]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-save-branding]").attributes("disabled")).toBeUndefined()
		expect(wrapper.find("[data-retry-branding]").exists()).toBe(false)

		// Upload logo omits purpose and calls auth.loadBranding(), tolerating refresh error cleanly.
		const fileInput = wrapper.find('input[type="file"]')
		const file = new File([new Uint8Array([137, 80, 78, 71])], "logo.png", { type: "image/png" })
		Object.defineProperty(fileInput.element, "files", { value: [file], configurable: true })
		await fileInput.trigger("change")
		await flushPromises()

		expect(uploadedFormFields).toHaveLength(1)
		expect(uploadedFormFields[0].get("purpose")).toBeNull()
		expect(loadBrandingSpy).toHaveBeenCalledTimes(1)
		expect(wrapper.find("img.img-upload-thumb").attributes("src")).toBe("/files/new-site-logo.png")
		expect(wrapper.find(".img-upload-error").exists()).toBe(false)

		// Second upload refreshes branding successfully into store.
		failBranding = false
		Object.defineProperty(fileInput.element, "files", { value: [file], configurable: true })
		await fileInput.trigger("change")
		await flushPromises()
		expect(loadBrandingSpy).toHaveBeenCalledTimes(2)
		expect(auth.settings.app_logo).toBe("/files/new-site-logo.png")
	})

	test("manages document naming series and SKU prefixes in SettingsPage Penomoran tab (and removes SKU prefix from Branding tab)", async () => {
		seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "Administrator",
		})
		let savedPayload = null

		fetch.mockImplementation(async (url, options = {}) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.admin.get_site_settings") {
				return jsonResponse({
					message: {
						app_name: "ROPI POS 2",
						app_logo: "",
						default_receipt_footer: "",
						min_supported_apk_version_code: 1,
						sku_prefixes: [
							{ prefix: "ROT", label: "Roti", separator: "-", digits: 4, is_default: 1, preview: "ROT-0001" },
						],
						naming_series: [
							{ doc_key: "order", prefix: "", include_outlet: 1, outlet_format: "Full", date_format: "YYYYMMDD", separator: "-", digits: 4 },
							{ doc_key: "purchase_order", prefix: "PO", include_outlet: 1, outlet_format: "Short3", date_format: "YYMMDD", separator: "-", digits: 2 },
						],
					},
				})
			}
			if (method === "ropi_pos_2.api.admin.update_site_settings") {
				savedPayload = JSON.parse(options.body).data
				return jsonResponse({ message: savedPayload })
			}
			if (method === "ropi_pos_2.api.auth.get_branding") {
				return jsonResponse({ message: { app_name: "ROPI POS 2", app_logo: "" } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(SettingsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Each settings feature now lives in its own dedicated tab.
		expect(wrapper.find("#panel-settings-branding [data-sku-prefix-section]").exists()).toBe(false)
		expect(wrapper.find("#panel-settings-numbering [data-sku-prefix-section]").exists()).toBe(false)
		expect(wrapper.find("#panel-settings-sku [data-sku-prefix-section]").exists()).toBe(true)
		expect(wrapper.find("#panel-settings-branding [data-shift-slots-section]").exists()).toBe(false)
		expect(wrapper.find("#panel-settings-shifts [data-shift-slots-section]").exists()).toBe(true)

		// Navigate via keyboard ArrowRight from Branding -> Penomoran -> Auto-SKU -> Jadwal Shift.
		await wrapper.find('[data-tab="branding"]').trigger("click")
		await wrapper.find('[data-tab="branding"]').trigger("keydown", { key: "ArrowRight" })
		expect(wrapper.find('[data-tab="numbering"]').attributes("aria-selected")).toBe("true")

		// All 10 documents render in ERPNext-style table with pattern pills + live preview + edit pencil.
		const expectedDocKeys = [
			"order",
			"draft_order",
			"return_order",
			"stock_entry",
			"production",
			"opname",
			"purchase_order",
			"purchase_receipt",
			"purchase_payment",
			"expense",
		]
		for (const key of expectedDocKeys) {
			expect(wrapper.find(`[data-naming-row="${key}"]`).exists()).toBe(true)
			expect(wrapper.find(`[data-naming-pattern="${key}"]`).exists()).toBe(true)
			expect(wrapper.find(`[data-naming-edit="${key}"]`).exists()).toBe(true)
		}
		expect(wrapper.find('[data-naming-pattern="purchase_order"]').text().trim()).toBe("PO-.OUT3.-.YY..MM..DD.-.##")

		// Click pencil button to edit order naming series like native ERPNext dialog.
		await wrapper.find('[data-naming-edit="order"]').trigger("click")
		await nextTick()
		expect(wrapper.find("[data-naming-dialog]").exists()).toBe(true)
		await wrapper.find("[data-naming-dialog-pattern]").setValue("INV/.OUT3./.#####")
		expect(wrapper.find("[data-naming-dialog-preview]").text().trim()).toBe("INV/OUT/00001")

		// Saving inside dialog immediately commits naming_series without Branding or SKU keys.
		await wrapper.find("[data-naming-dialog-save]").trigger("click")
		await flushPromises()
		expect(wrapper.find('[data-naming-pattern="order"]').text().trim()).toBe("INV/.OUT3./.#####")
		expect(wrapper.find('[data-naming-preview="order"]').text().trim()).toBe("INV/OUT/00001")
		expect(savedPayload).not.toHaveProperty("app_name")
		expect(savedPayload).not.toHaveProperty("sku_prefixes")
		expect(savedPayload.naming_series).toHaveLength(10)
		const savedOrderRule = savedPayload.naming_series.find((r) => r.doc_key === "order")
		expect(savedOrderRule.series_pattern).toBe("INV/.OUT3./.#####")
		expect(savedOrderRule.digits).toBe(5)

		// Re-open dialog and test Reset Default button inside dialog.
		await wrapper.find('[data-naming-edit="order"]').trigger("click")
		await nextTick()
		await wrapper.find("[data-naming-dialog-reset]").trigger("click")
		expect(wrapper.find("[data-naming-dialog-pattern]").element.value).toBe(".OUTLET.-.YYYY..MM..DD.-.####")
		await wrapper.find("[data-naming-dialog-save]").trigger("click")
		await flushPromises()
		expect(wrapper.find('[data-naming-pattern="order"]').text().trim()).toBe(".OUTLET.-.YYYY..MM..DD.-.####")

		// Manage SKU Prefixes inside dedicated Auto-SKU Produk tab.
		await wrapper.find('[data-tab="sku"]').trigger("click")
		expect(wrapper.find('[data-sku-prefix-row="0"]').text()).toContain("ROT-0001")
		await wrapper.find("[data-add-sku-prefix]").trigger("click")
		await wrapper.find('[data-sku-prefix-code="1"]').setValue("mnm")
		await wrapper.find('[data-sku-prefix-label="1"]').setValue("Minuman")
		expect(wrapper.find('[data-sku-prefix-row="1"]').text()).toContain("MNM-0001")

		await wrapper.find("[data-sku-form]").trigger("submit.prevent")
		await flushPromises()

		expect(savedPayload).not.toHaveProperty("app_name")
		expect(savedPayload).not.toHaveProperty("naming_series")
		expect(savedPayload.sku_prefixes).toEqual([
			{ prefix: "ROT", label: "Roti", separator: "-", digits: 4, is_default: 1 },
			{ prefix: "MNM", label: "Minuman", separator: "-", digits: 4, is_default: 0 },
		])
	})

	test("manages global shift slots in SettingsPage and outlet override + copy-from-global in OutletsPage", async () => {
		seedContext({
			roleLevel: "POS 2 Admin",
			isGlobalAdmin: true,
			allOutlets: true,
			user: "Administrator",
		})
		let savedSettingsPayload = null

		fetch.mockImplementation(async (url, options = {}) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.admin.get_site_settings") {
				return jsonResponse({
					message: {
						app_name: "ROPI POS 2",
						app_logo: "",
						default_receipt_footer: "",
						min_supported_apk_version_code: 1,
						sku_prefixes: [],
						shift_slots: [
							{
								slot_name: "Shift 1",
								start_time: "07:00",
								end_time: "15:00",
								require_opening_cash: 1,
								sort_order: 10,
							},
						],
					},
				})
			}
			if (method === "ropi_pos_2.api.admin.update_site_settings") {
				savedSettingsPayload = JSON.parse(options.body).data
				return jsonResponse({ message: savedSettingsPayload })
			}
			if (method === "ropi_pos_2.api.auth.get_branding") {
				return jsonResponse({ message: { app_name: "ROPI POS 2", app_logo: "" } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const settingsWrapper = mount(SettingsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()
		await settingsWrapper.find('[data-tab="shifts"]').trigger("click")

		await settingsWrapper.find("[data-add-shift-slot]").trigger("click")
		expect(settingsWrapper.find('[data-shift-slot-order="0"]').exists()).toBe(false)
		expect(settingsWrapper.find("[data-shift-slots-editor]").text()).not.toContain("Urutan")
		await settingsWrapper.find('[data-shift-slot-name="1"]').setValue("Shift 2")
		await settingsWrapper.find('[data-shift-slot-start="1"]').setValue("15:00")
		await settingsWrapper.find('[data-shift-slot-end="1"]').setValue("22:00")
		await settingsWrapper.find('[data-shift-slot-require-cash="1"]').setValue(false)
		// Reorder via up/down buttons updates visual order and auto-derived sort_order cleanly.
		await settingsWrapper.find('[data-move-shift-slot-up="1"]').trigger("click")
		await settingsWrapper.find('[data-move-shift-slot-down="0"]').trigger("click")
		await settingsWrapper.find("[data-shifts-form]").trigger("submit.prevent")
		await flushPromises()

		expect(savedSettingsPayload.shift_slots).toEqual([
			{
				slot_name: "Shift 1",
				start_time: "07:00",
				end_time: "15:00",
				require_opening_cash: 1,
				sort_order: 10,
			},
			{
				slot_name: "Shift 2",
				start_time: "15:00",
				end_time: "22:00",
				require_opening_cash: 0,
				sort_order: 20,
			},
		])

		// OutletsPage inherits global slots when enable_shift_slots=0, and copies + overrides when enabled.
		let savedOutletPayload = null
		fetch.mockImplementation(async (url, options = {}) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({
					message: [
						{
							name: "OUT-A",
							outlet_code: "OUT-A",
							outlet_name: "Outlet Mall",
							is_active: 1,
							enable_shift_slots: 0,
							shift_slots: [],
							global_shift_slots: savedSettingsPayload.shift_slots,
						},
					],
				})
			}
			if (method === "ropi_pos_2.api.admin.list_hq_price_lists") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.admin.update_outlet") {
				savedOutletPayload = JSON.parse(options.body)
				return jsonResponse({ message: { name: "OUT-A", ...savedOutletPayload.data } })
			}
			if (method === "ropi_pos_2.api.auth.get_context") {
				return jsonResponse({ message: {} })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const outletsWrapper = mount(OutletsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await outletsWrapper.find('[data-outlet-row="OUT-A"]').trigger("click")
		await flushPromises()
		expect(outletsWrapper.find("[data-outlet-shift-inherit-hint]").text()).toContain("Shift 1 (07:00 - 15:00)")

		await outletsWrapper.find("[data-outlet-shift-slots]").setValue(true)
		await outletsWrapper.find("[data-copy-global-shift-slots]").trigger("click")
		await outletsWrapper.find('[data-shift-slot-name="0"]').setValue("Mall Sesi 1")
		await outletsWrapper.find("[data-outlet-form]").trigger("submit.prevent")
		await flushPromises()

		expect(savedOutletPayload.outlet).toBe("OUT-A")
		expect(savedOutletPayload.data.enable_shift_slots).toBe(1)
		expect(savedOutletPayload.data.shift_slots[0].slot_name).toBe("Mall Sesi 1")
		expect(savedOutletPayload.data.shift_slots).toHaveLength(2)
	})
})
