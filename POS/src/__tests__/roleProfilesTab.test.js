import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import UsersPage from "@/pages/UsersPage.vue"
import { useAuthStore } from "@/stores/auth"

const ALL_CAPABILITY_KEYS = [
	"can_sell",
	"can_join_shift",
	"can_view_hpp",
	"can_manage_catalog",
	"can_copy_erpnext_items",
	"can_manage_global_price_lists",
	"can_manage_inventory",
	"can_manage_purchasing",
	"can_manage_expenses",
	"can_view_reports",
	"can_manage_outlet_settings",
	"can_manage_outlet_users",
	"can_manage_global_admin",
]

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

function makeCaps(enabled = []) {
	const set = new Set(enabled)
	return Object.fromEntries(ALL_CAPABILITY_KEYS.map((k) => [k, set.has(k)]))
}

function buildInitialProfiles() {
	return [
		{
			name: "Admin",
			role_name: "Admin",
			role_level: "POS 2 Admin",
			is_default_role: true,
			is_cashier_role: false,
			all_outlets: true,
			allow_desk_access: true,
			description: "Admin global seluruh outlet",
			assigned_user_count: 1,
			capabilities: makeCaps(ALL_CAPABILITY_KEYS),
		},
		{
			name: "Admin Outlet",
			role_name: "Admin Outlet",
			role_level: "POS 2 Outlet Admin",
			is_default_role: true,
			is_cashier_role: false,
			all_outlets: false,
			allow_desk_access: true,
			description: "Pengelola operasional outlet",
			assigned_user_count: 2,
			capabilities: makeCaps([
				"can_sell",
				"can_join_shift",
				"can_view_hpp",
				"can_manage_catalog",
				"can_manage_inventory",
				"can_manage_purchasing",
				"can_manage_expenses",
				"can_view_reports",
				"can_manage_outlet_settings",
				"can_manage_outlet_users",
			]),
		},
		{
			name: "Cashier",
			role_name: "Cashier",
			role_level: "POS 2 Cashier",
			is_default_role: true,
			is_cashier_role: true,
			all_outlets: false,
			allow_desk_access: false,
			description: "Kasir transaksi harian",
			assigned_user_count: 4,
			capabilities: makeCaps(["can_sell"]),
		},
	]
}

const OUTLETS = [
	{ name: "OUT-1", outlet_code: "OUT-1", outlet_name: "Outlet Satu", is_active: 1 },
]

const USERS = [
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
		is_system_manager: false,
	},
]

function seedUser({
	isGlobalAdmin = true,
	roleLevel = "POS 2 Admin",
	roleProfile = "Admin",
	user = "gadmin@example.com",
} = {}) {
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: user,
			full_name: isGlobalAdmin ? "Global Admin" : "Admin Outlet",
			role_profile: roleProfile,
			role_level: roleLevel,
			all_outlets: isGlobalAdmin,
			is_global_admin: isGlobalAdmin,
			is_system_manager: false,
			capabilities: makeCaps(
				isGlobalAdmin
					? ALL_CAPABILITY_KEYS
					: ["can_sell", "can_manage_outlet_users", "can_manage_outlet_settings"],
			),
		},
		outlets: OUTLETS,
		active_outlet: OUTLETS[0],
		branding: { app_name: "ROPI POS 2", app_logo: null },
		csrf_token: "csrf-roles-tab-test",
	})
	return auth
}

describe("UsersPage Role & Hak Akses tab", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("Global Admin sees both Pengguna and Role & Hak Akses tabs, while non-Global Admin does not see the tab bar", async () => {
		const profiles = buildInitialProfiles()
		const mockApi = async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.admin.list_role_profiles") {
				return jsonResponse({ message: profiles })
			}
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.list_users") {
				return jsonResponse({ message: USERS })
			}
			throw new Error(`Unexpected call: ${method}`)
		}

		// Non-Global Admin: no tablist, no Role & Hak Akses tab, only Tambah Pengguna button.
		seedUser({
			isGlobalAdmin: false,
			roleLevel: "POS 2 Outlet Admin",
			roleProfile: "Admin Outlet",
			user: "oadmin@example.com",
		})
		fetch.mockImplementation(mockApi)

		const nonGlobalWrapper = mount(UsersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(nonGlobalWrapper.find('[role="tablist"]').exists()).toBe(false)
		expect(nonGlobalWrapper.find('[data-users-tab="users"]').exists()).toBe(false)
		expect(nonGlobalWrapper.find('[data-users-tab="roles"]').exists()).toBe(false)
		expect(nonGlobalWrapper.find("[data-add-user]").exists()).toBe(true)
		expect(nonGlobalWrapper.find("[data-add-role]").exists()).toBe(false)
		nonGlobalWrapper.unmount()

		// Global Admin: sees both tabs and does not fetch list_all_role_profiles until switching.
		seedUser({ isGlobalAdmin: true })
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			calls.push(parseMethodFromUrl(url))
			return mockApi(url, options)
		})

		const globalWrapper = mount(UsersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(globalWrapper.find('[role="tablist"]').exists()).toBe(true)
		expect(globalWrapper.find('[data-users-tab="users"]').text()).toContain("Pengguna")
		expect(globalWrapper.find('[data-users-tab="roles"]').text()).toContain("Role & Hak Akses")
		expect(globalWrapper.find("[data-add-user]").exists()).toBe(true)
		expect(globalWrapper.find("[data-add-role]").exists()).toBe(false)
		expect(calls).not.toContain("ropi_pos_2.api.admin.list_all_role_profiles")
	})

	test("Switching to Role & Hak Akses loads profiles, toggles Admin Outlet elevated capabilities, saves, and refreshes list_role_profiles", async () => {
		seedUser({ isGlobalAdmin: true })
		let profilesState = buildInitialProfiles()
		const calls = []

		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.admin.list_role_profiles") {
				return jsonResponse({ message: profilesState })
			}
			if (method === "ropi_pos_2.api.admin.list_all_role_profiles") {
				return jsonResponse({ message: profilesState })
			}
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.list_users") {
				return jsonResponse({ message: USERS })
			}
			if (method === "ropi_pos_2.api.admin.save_role_profile") {
				const d = body.data
				const targetName = d.name || d.role_name
				const prev = profilesState.find((p) => p.name === targetName)
				const saved = {
					name: targetName,
					role_name: d.role_name,
					role_level: prev?.role_level || "POS 2 Outlet Admin",
					is_default_role: prev?.is_default_role ?? false,
					is_cashier_role: Boolean(d.is_cashier_role),
					all_outlets: Boolean(d.all_outlets),
					allow_desk_access: Boolean(d.allow_desk_access),
					description: d.notes || "",
					assigned_user_count: prev?.assigned_user_count ?? 0,
					capabilities: Object.fromEntries(
						ALL_CAPABILITY_KEYS.map((k) => [k, Boolean(d.capabilities?.[k])]),
					),
				}
				profilesState = profilesState.map((p) => (p.name === targetName ? saved : p))
				return jsonResponse({ message: saved })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(UsersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		const initialListRoleProfileCalls = calls.filter(
			(c) => c.method === "ropi_pos_2.api.admin.list_role_profiles",
		).length
		expect(initialListRoleProfileCalls).toBe(1)

		// Switch to Role & Hak Akses tab.
		await wrapper.find('[data-users-tab="roles"]').trigger("click")
		await flushPromises()

		expect(
			calls.some((c) => c.method === "ropi_pos_2.api.admin.list_all_role_profiles"),
		).toBe(true)
		expect(wrapper.find("[data-add-role]").exists()).toBe(true)
		expect(wrapper.find("[data-add-user]").exists()).toBe(false)

		// Cards render with badges, counts, and pills.
		const adminCard = wrapper.find('[data-role-profile-row="Admin"]')
		const outletAdminCard = wrapper.find('[data-role-profile-row="Admin Outlet"]')
		const cashierCard = wrapper.find('[data-role-profile-row="Cashier"]')
		expect(adminCard.exists()).toBe(true)
		expect(adminCard.text()).toContain("Bawaan")
		expect(adminCard.text()).toContain("13/13 izin aktif")
		expect(adminCard.text()).toContain("Semua Outlet")
		expect(adminCard.text()).toContain("Akses Desk")
		expect(outletAdminCard.text()).toContain("10/13 izin aktif")
		expect(outletAdminCard.text()).toContain("2 pengguna")
		expect(cashierCard.text()).toContain("1/13 izin aktif")

		// Open Admin Outlet edit sheet.
		await outletAdminCard.trigger("click")
		expect(wrapper.find("[data-role-profile-sheet]").exists()).toBe(true)
		expect(wrapper.find("[data-role-name]").attributes("disabled")).toBeDefined()
		// Default role cannot show delete ActionMenu.
		expect(wrapper.find("[data-action-menu-trigger]").exists()).toBe(false)
		expect(wrapper.find("[data-delete-role-profile]").exists()).toBe(false)

		const copyCap = wrapper.find('[data-role-cap="can_copy_erpnext_items"]')
		const globalPlCap = wrapper.find('[data-role-cap="can_manage_global_price_lists"]')
		expect(copyCap.element.checked).toBe(false)
		expect(globalPlCap.element.checked).toBe(false)

		await copyCap.setValue(true)
		await globalPlCap.setValue(true)
		await wrapper.find("[data-role-profile-form]").trigger("submit.prevent")
		await flushPromises()

		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.save_role_profile")
		expect(saveCall).toBeTruthy()
		expect(saveCall.body.data.name).toBe("Admin Outlet")
		expect(saveCall.body.data.capabilities.can_copy_erpnext_items).toBe(1)
		expect(saveCall.body.data.capabilities.can_manage_global_price_lists).toBe(1)
		expect(saveCall.body.data.capabilities.can_manage_global_admin).toBe(0)
		expect(saveCall.body.data.all_outlets).toBe(0)
		expect(saveCall.body.data.allow_desk_access).toBe(1)

		// Sheet closed, updated capability count shown, notice shown, and list_role_profiles refreshed.
		expect(wrapper.find("[data-role-profile-sheet]").exists()).toBe(false)
		expect(wrapper.find('[data-role-profile-row="Admin Outlet"]').text()).toContain(
			"12/13 izin aktif",
		)
		expect(wrapper.find(".page-notice").text()).toContain("Profil role berhasil disimpan.")
		const refreshedListRoleProfileCalls = calls.filter(
			(c) => c.method === "ropi_pos_2.api.admin.list_role_profiles",
		).length
		expect(refreshedListRoleProfileCalls).toBe(2)
	})

	test("Creates and deletes a custom role, updates user dropdown, and enforces default role locks (Admin, Admin Outlet, Cashier)", async () => {
		seedUser({ isGlobalAdmin: true })
		let profilesState = buildInitialProfiles()
		const calls = []

		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.admin.list_role_profiles") {
				return jsonResponse({ message: profilesState })
			}
			if (method === "ropi_pos_2.api.admin.list_all_role_profiles") {
				return jsonResponse({ message: profilesState })
			}
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.list_users") {
				return jsonResponse({ message: USERS })
			}
			if (method === "ropi_pos_2.api.admin.save_role_profile") {
				const d = body.data
				const targetName = d.name || d.role_name
				const saved = {
					name: targetName,
					role_name: d.role_name,
					role_level: "POS 2 Manager",
					is_default_role: false,
					is_cashier_role: Boolean(d.is_cashier_role),
					all_outlets: Boolean(d.all_outlets),
					allow_desk_access: Boolean(d.allow_desk_access),
					description: d.notes || "",
					assigned_user_count: 0,
					capabilities: Object.fromEntries(
						ALL_CAPABILITY_KEYS.map((k) => [k, Boolean(d.capabilities?.[k])]),
					),
				}
				profilesState = [...profilesState.filter((p) => p.name !== targetName), saved]
				return jsonResponse({ message: saved })
			}
			if (method === "ropi_pos_2.api.admin.delete_role_profile") {
				profilesState = profilesState.filter((p) => p.name !== body.name)
				return jsonResponse({ message: { action: "deleted", name: body.name } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(UsersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-users-tab="roles"]').trigger("click")
		await flushPromises()

		// 1. Default role Admin: locks all 13 capabilities, allow_desk_access, is_cashier_role, and hides delete action.
		await wrapper.find('[data-role-profile-row="Admin"]').trigger("click")
		expect(wrapper.find("[data-action-menu-trigger]").exists()).toBe(false)
		expect(wrapper.text()).toContain(
			"Role Admin Global otomatis memiliki seluruh hak akses fitur dan akses semua outlet.",
		)
		for (const cap of ALL_CAPABILITY_KEYS) {
			const input = wrapper.find(`[data-role-cap="${cap}"]`)
			expect(input.element.checked).toBe(true)
			expect(input.attributes("disabled")).toBeDefined()
		}
		expect(wrapper.find("[data-role-allow-desk]").element.checked).toBe(true)
		expect(wrapper.find("[data-role-allow-desk]").attributes("disabled")).toBeDefined()
		expect(wrapper.find("[data-role-is-cashier]").element.checked).toBe(false)
		expect(wrapper.find("[data-role-is-cashier]").attributes("disabled")).toBeDefined()
		await wrapper.find("[data-sheet-back]").trigger("click")

		// 2. Default role Cashier: locks can_manage_global_admin off, is_cashier_role on, and hides delete action.
		await wrapper.find('[data-role-profile-row="Cashier"]').trigger("click")
		expect(wrapper.find("[data-action-menu-trigger]").exists()).toBe(false)
		expect(wrapper.find('[data-role-cap="can_manage_global_admin"]').element.checked).toBe(false)
		expect(
			wrapper.find('[data-role-cap="can_manage_global_admin"]').attributes("disabled"),
		).toBeDefined()
		expect(wrapper.find("[data-role-is-cashier]").element.checked).toBe(true)
		expect(wrapper.find("[data-role-is-cashier]").attributes("disabled")).toBeDefined()
		await wrapper.find("[data-sheet-back]").trigger("click")

		// 3. Create custom role via Tambah Role button.
		await wrapper.find("[data-add-role]").trigger("click")
		expect(wrapper.find("[data-role-profile-sheet]").exists()).toBe(true)
		expect(wrapper.find("[data-role-name]").attributes("disabled")).toBeUndefined()
		expect(wrapper.find("[data-action-menu-trigger]").exists()).toBe(false)

		// Empty name validation blocks API call.
		await wrapper.find("[data-role-profile-form]").trigger("submit.prevent")
		await flushPromises()
		expect(wrapper.text()).toContain("Nama role wajib diisi.")
		expect(calls.some((c) => c.method === "ropi_pos_2.api.admin.save_role_profile")).toBe(false)

		// Checking can_manage_global_admin auto-enables all 13 capabilities + allow_desk_access, unchecking restores control.
		await wrapper.find('[data-role-cap="can_manage_global_admin"]').setValue(true)
		for (const cap of ALL_CAPABILITY_KEYS) {
			expect(wrapper.find(`[data-role-cap="${cap}"]`).element.checked).toBe(true)
		}
		expect(wrapper.find("[data-role-allow-desk]").element.checked).toBe(true)
		await wrapper.find('[data-role-cap="can_manage_global_admin"]').setValue(false)
		expect(wrapper.find('[data-role-cap="can_manage_catalog"]').attributes("disabled")).toBeUndefined()

		// Fill custom role details and save.
		await wrapper.find("[data-role-name]").setValue("Staff Katalog")
		await wrapper.find("[data-role-notes]").setValue("Mengelola katalog menu outlet")
		await wrapper.find('[data-role-cap="can_manage_catalog"]').setValue(true)
		await wrapper.find('[data-role-cap="can_copy_erpnext_items"]').setValue(true)
		await wrapper.find('[data-role-cap="can_manage_global_price_lists"]').setValue(false)
		await wrapper.find("[data-role-profile-form]").trigger("submit.prevent")
		await flushPromises()

		const createCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.save_role_profile")
		expect(createCall).toBeTruthy()
		expect(Object.hasOwn(createCall.body.data, "name")).toBe(false)
		expect(createCall.body.data.role_name).toBe("Staff Katalog")
		expect(createCall.body.data.notes).toBe("Mengelola katalog menu outlet")
		expect(createCall.body.data.all_outlets).toBe(0)
		expect(createCall.body.data.capabilities.can_manage_catalog).toBe(1)
		expect(createCall.body.data.capabilities.can_copy_erpnext_items).toBe(1)
		expect(createCall.body.data.capabilities.can_manage_global_admin).toBe(0)

		const customCard = wrapper.find('[data-role-profile-row="Staff Katalog"]')
		expect(customCard.exists()).toBe(true)
		expect(customCard.text()).toContain("Kustom")

		// Verify Users tab role dropdown now includes the newly created Staff Katalog profile.
		await wrapper.find('[data-users-tab="users"]').trigger("click")
		await flushPromises()
		await wrapper.find("[data-add-user]").trigger("click")
		const roleOptions = wrapper
			.find("[data-user-role]")
			.findAll("option")
			.map((opt) => opt.attributes("value"))
		expect(roleOptions).toContain("Staff Katalog")
		await wrapper.find("[data-cancel-user]").trigger("click")

		// 4. Delete custom role from edit sheet ActionMenu + ConfirmDialog.
		await wrapper.find('[data-users-tab="roles"]').trigger("click")
		await flushPromises()
		await wrapper.find('[data-role-profile-row="Staff Katalog"]').trigger("click")
		expect(wrapper.find("[data-action-menu-trigger]").exists()).toBe(true)
		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		expect(wrapper.find("[data-delete-role-profile]").exists()).toBe(true)
		await wrapper.find("[data-delete-role-profile]").trigger("click")

		expect(wrapper.find("[data-confirm-delete-role]").exists()).toBe(true)
		await wrapper.find("[data-confirm-delete-role] [data-confirm]").trigger("click")
		await flushPromises()

		const deleteCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.delete_role_profile")
		expect(deleteCall).toBeTruthy()
		expect(deleteCall.body).toEqual({ name: "Staff Katalog" })
		expect(wrapper.find('[data-role-profile-row="Staff Katalog"]').exists()).toBe(false)
		expect(wrapper.find(".page-notice").text()).toContain("Profil role berhasil dihapus.")
	})
})
