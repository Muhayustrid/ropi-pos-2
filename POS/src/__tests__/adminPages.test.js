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
		expect(wrapper.find('[data-archive-outlet="OUT-1"]').exists()).toBe(false)
		expect(wrapper.find('[data-training-outlet="OUT-1"]').exists()).toBe(false)

		await wrapper.find('[data-edit-outlet="OUT-1"]').trigger("click")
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
		expect(wrapper.find('[data-archive-outlet="OUT-1"]').exists()).toBe(false)
		expect(wrapper.find('[data-training-outlet="TRN-1"]').exists()).toBe(false)
		expect(wrapper.find("[data-open-duplicate]").exists()).toBe(true)

		await wrapper.find('[data-edit-outlet="OUT-1"]').trigger("click")
		expect(wrapper.find("[data-hq-section]").exists()).toBe(true)
		expect(wrapper.find("[data-outlet-is-training]").exists()).toBe(false)
		expect(wrapper.find("[data-outlet-is-active]").exists()).toBe(false)
		expect(wrapper.text()).toContain("Tersimpan (terenkripsi)")

		await wrapper.find("[data-outlet-form]").trigger("submit.prevent")
		await flushPromises()

		const updateCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.update_outlet")
		expect(updateCall).toBeTruthy()
		expect(updateCall.body.data).not.toHaveProperty("is_training")
		expect(updateCall.body.data).not.toHaveProperty("is_active")
		expect(updateCall.body.data).not.toHaveProperty("hq_api_key")
		expect(updateCall.body.data).not.toHaveProperty("hq_api_secret")
		expect(updateCall.body.data.hq_bridge_mode).toBe("Remote REST API")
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
		await wrapper.find('[data-edit-outlet="OUT-1"]').trigger("click")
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

		// Close duplicate dialog, open training modal only on TRN-1
		await wrapper.find("[data-close-duplicate]").trigger("click")
		expect(wrapper.find('[data-training-outlet="OUT-1"]').exists()).toBe(false)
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
		await wrapper.find('[data-edit-outlet="OUT-1"]').trigger("click")
		await wrapper.find("[data-hq-api-key]").setValue("temp-key")
		await wrapper.find("[data-hq-api-secret]").setValue("temp-secret")
		await wrapper.find(".cashier-modal-close").trigger("click")

		await wrapper.find('[data-edit-outlet="OUT-1"]').trigger("click")
		expect(wrapper.find("[data-hq-api-key]").element.value).toBe("")
		expect(wrapper.find("[data-hq-api-secret]").element.value).toBe("")

		await wrapper.find("[data-hq-clear-creds]").setValue(true)
		await wrapper.find("[data-outlet-form]").trigger("submit.prevent")
		await flushPromises()

		const updateCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.update_outlet")
		expect(updateCall.body.data.clear_hq_credentials).toBe(1)
		expect(updateCall.body.data).not.toHaveProperty("hq_api_key")
		expect(updateCall.body.data).not.toHaveProperty("hq_api_secret")

		await wrapper.find('[data-edit-outlet="OUT-1"]').trigger("click")
		expect(wrapper.find("[data-hq-api-key]").element.value).toBe("")
		expect(wrapper.find("[data-hq-api-secret]").element.value).toBe("")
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

		// Archive outlet when loadContext fails post-mutation -> preserves success + warning notice
		failContext = true
		await wrapper.find('[data-archive-outlet="OUT-1"]').trigger("click")
		await wrapper.find("[data-confirm]").trigger("click")
		await flushPromises()

		const archiveCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.archive_outlet")
		expect(archiveCall.body).toEqual({ outlet: "OUT-1", is_active: 0 })
		expect(loadContextSpy).toHaveBeenCalledTimes(2)
		const noticeEl = wrapper.find(".page-notice")
		expect(noticeEl.classes()).toContain("notice-inline-warning")
		expect(noticeEl.text()).toContain("berhasil diarsipkan")
		expect(noticeEl.text()).toContain("gagal memuat ulang data terbaru")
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

	const SAMPLE_USERS = [
		{
			user: "kasir@example.com",
			full_name: "Kasir Satu",
			email: "kasir@example.com",
			enabled: true,
			role_level: "POS 2 Cashier",
			all_outlets: false,
			outlets: ["OUT-1"],
			is_active: true,
			is_self: false,
		},
		{
			user: "manager@example.com",
			full_name: "Manajer Satu",
			email: "manager@example.com",
			enabled: true,
			role_level: "POS 2 Manager",
			all_outlets: false,
			outlets: ["OUT-1"],
			is_active: true,
			is_self: true,
		},
	]

	test("Manager role options contain ONLY POS 2 Cashier and cannot edit self", async () => {
		seedContext({
			roleLevel: "POS 2 Manager",
			isGlobalAdmin: false,
			allOutlets: false,
			user: "manager@example.com",
		})

		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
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

		expect(wrapper.find('[data-edit-user="manager@example.com"]').exists()).toBe(false)
		expect(wrapper.find('[data-reset-user="manager@example.com"]').exists()).toBe(false)
		expect(wrapper.find('[data-edit-user="kasir@example.com"]').exists()).toBe(true)

		await wrapper.find("[data-add-user]").trigger("click")
		const roleOptions = wrapper
			.find("[data-user-role]")
			.findAll("option")
			.map((opt) => opt.attributes("value"))
		expect(roleOptions).toEqual(["POS 2 Cashier"])
		expect(wrapper.find("[data-user-all-outlets]").exists()).toBe(false)
	})

	test("Scoped Admin role options exclude POS 2 Admin and reset password validates min 8 chars + match", async () => {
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
		expect(roleOptions).toEqual(["POS 2 Cashier", "POS 2 Manager"])
		expect(wrapper.find("[data-user-all-outlets]").exists()).toBe(false)

		await wrapper.find("[data-cancel-user]").trigger("click")

		// Reset password validation
		await wrapper.find('[data-reset-user="kasir@example.com"]').trigger("click")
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
		// Re-opening reset dialog confirms passwords were cleared.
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

		// Non-System Manager Global Admin cannot edit/reset Administrator or System Manager rows.
		expect(wrapper.find('[data-edit-user="Administrator"]').exists()).toBe(false)
		expect(wrapper.find('[data-reset-user="Administrator"]').exists()).toBe(false)
		expect(wrapper.find('[data-edit-user="sysmgr@example.com"]').exists()).toBe(false)
		expect(wrapper.find('[data-reset-user="sysmgr@example.com"]').exists()).toBe(false)
		expect(wrapper.find('[data-edit-user="kasir@example.com"]').exists()).toBe(true)

		// Closing create dialog clears password; create Admin with all_outlets = 1.
		await wrapper.find("[data-add-user]").trigger("click")
		await wrapper.find("[data-user-password]").setValue("SecretPass123!")
		await wrapper.find("[data-cancel-user]").trigger("click")

		await wrapper.find("[data-add-user]").trigger("click")
		expect(wrapper.find("[data-user-password]").element.value).toBe("")
		expect(wrapper.find("[data-user-all-outlets]").exists()).toBe(false)

		await wrapper.find("[data-user-role]").setValue("POS 2 Admin")
		expect(wrapper.find("[data-user-all-outlets]").exists()).toBe(true)
		await wrapper.find("[data-user-email]").setValue("baru@example.com")
		await wrapper.find("[data-user-full-name]").setValue("Admin Baru")
		await wrapper.find("[data-user-password]").setValue("StrongPass123!")
		await wrapper.find("[data-user-all-outlets]").setValue(true)
		await wrapper.find("[data-user-form]").trigger("submit.prevent")
		await flushPromises()

		const createCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.create_user")
		expect(createCall.body).toEqual({
			email: "baru@example.com",
			full_name: "Admin Baru",
			password: "StrongPass123!",
			role_level: "POS 2 Admin",
			all_outlets: 1,
			outlets: [],
		})

		// Update existing user payload
		await wrapper.find('[data-edit-user="kasir@example.com"]').trigger("click")
		await wrapper.find("[data-user-full-name]").setValue("Kasir Diperbarui")
		await wrapper.find("[data-user-role]").setValue("POS 2 Manager")
		await wrapper.find("[data-user-is-active]").setValue(false)
		await wrapper.find("[data-user-form]").trigger("submit.prevent")
		await flushPromises()

		const updateCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.update_user")
		expect(updateCall.body).toEqual({
			user: "kasir@example.com",
			full_name: "Kasir Diperbarui",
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
		expect(wrapper.find('[data-tab="apk"]').exists()).toBe(false)
		expect(fetch).not.toHaveBeenCalled()

		await wrapper.find("[data-device-adapter]").setValue("web-bluetooth")
		await wrapper.find("[data-device-paper]").setValue("80mm")
		await wrapper.find("[data-device-auto-receipt]").setValue(true)
		await wrapper.find("[data-device-auto-kitchen]").setValue(true)
		await wrapper.find("[data-device-show-queue]").setValue(true)
		await wrapper.find("[data-device-form]").trigger("submit.prevent")
		await flushPromises()

		const saved = JSON.parse(window.localStorage.getItem("ropi_pos_2_device_settings") || "{}")
		expect(saved).toEqual({
			adapter: "web-bluetooth",
			paper_width: "80mm",
			auto_print_receipt: true,
			auto_print_kitchen_slip: true,
			show_queue_on_slip: true,
		})
		expect(wrapper.text()).toMatch(/disimpan/i)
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
		expect(wrapper.find("[data-device-adapter]").element.value).toBe("browser")
		expect(wrapper.find("[data-device-paper]").element.value).toBe("58mm")
		expect(wrapper.find("[data-device-auto-receipt]").element.checked).toBe(false)

		// Throwing setItem shows error notice rather than crashing.
		const setItemSpy = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
			throw new Error("QuotaExceededError")
		})
		await wrapper.find("[data-device-form]").trigger("submit.prevent")
		await flushPromises()
		expect(wrapper.find(".page-notice").classes()).toContain("notice-inline-error")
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
		expect(wrapper.find('[data-tab="apk"]').exists()).toBe(false)
		expect(wrapper.find('[data-tab="device"]').attributes("aria-selected")).toBe("true")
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
})
