import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import UsersPage from "@/pages/UsersPage.vue"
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

const ROLE_PROFILES = [
	{ name: "Cashier", role_name: "Cashier", role_level: "POS 2 Cashier", all_outlets: false, allow_desk_access: false },
	{ name: "Admin Outlet", role_name: "Admin Outlet", role_level: "POS 2 Outlet Admin", all_outlets: false, allow_desk_access: true },
	{ name: "Admin", role_name: "Admin", role_level: "POS 2 Admin", all_outlets: true, allow_desk_access: true },
]

const OUTLETS = [
	{ name: "OUT-1", outlet_code: "OUT-1", outlet_name: "Outlet Satu", is_active: 1 },
	{ name: "OUT-2", outlet_code: "OUT-2", outlet_name: "Outlet Dua", is_active: 1 },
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
	{
		user: "gadmin@example.com",
		full_name: "Global Admin",
		email: "gadmin@example.com",
		enabled: true,
		role_profile: "Admin",
		role_level: "POS 2 Admin",
		all_outlets: true,
		outlets: [],
		is_active: true,
		is_self: true,
		is_system_manager: false,
	},
]

function seedGlobalAdmin(user = "gadmin@example.com") {
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: user,
			full_name: "Global Admin",
			role_profile: "Admin",
			role_level: "POS 2 Admin",
			all_outlets: true,
			is_global_admin: true,
			is_system_manager: false,
		},
		outlets: OUTLETS,
		active_outlet: OUTLETS[0],
		branding: { app_name: "ROPI POS 2", app_logo: null },
		csrf_token: "csrf-users-test",
	})
	return auth
}

describe("UsersPage password flows and show/hide eye toggles", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("Create User renders password & confirm password with independent eye toggles, validates mismatch, and submits password", async () => {
		seedGlobalAdmin()
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.admin.list_role_profiles") {
				return jsonResponse({ message: ROLE_PROFILES })
			}
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.list_users") {
				return jsonResponse({ message: USERS })
			}
			if (method === "ropi_pos_2.api.admin.create_user") {
				return jsonResponse({ message: { user: body.email, full_name: body.full_name } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(UsersPage, {
			global: { stubs: { Teleport: { template: "<div><slot /></div>" } } },
		})
		await flushPromises()

		await wrapper.find("[data-add-user]").trigger("click")

		const pwdInput = wrapper.find("#user-password")
		const confirmInput = wrapper.find("#user-confirm-password")
		const pwdToggle = wrapper.find("[data-toggle-create-password]")
		const confirmToggle = wrapper.find("[data-toggle-create-confirm-password]")

		expect(pwdInput.exists()).toBe(true)
		expect(confirmInput.exists()).toBe(true)
		expect(pwdInput.attributes("type")).toBe("password")
		expect(confirmInput.attributes("type")).toBe("password")
		expect(pwdInput.attributes("autocomplete")).toBe("new-password")
		expect(confirmInput.attributes("autocomplete")).toBe("new-password")

		// Eye toggle switches password input type, aria-pressed, aria-label, and icon in-place.
		expect(pwdToggle.attributes("aria-pressed")).toBe("false")
		expect(pwdToggle.attributes("aria-label")).toBe("Tampilkan kata sandi")
		expect(pwdToggle.text()).toContain("visibility")
		await pwdToggle.trigger("click")
		expect(pwdInput.attributes("type")).toBe("text")
		expect(pwdToggle.attributes("aria-pressed")).toBe("true")
		expect(pwdToggle.attributes("aria-label")).toBe("Sembunyikan kata sandi")
		expect(pwdToggle.text()).toContain("visibility_off")
		expect(confirmInput.attributes("type")).toBe("password")

		await confirmToggle.trigger("click")
		expect(confirmInput.attributes("type")).toBe("text")
		expect(confirmToggle.attributes("aria-pressed")).toBe("true")
		expect(confirmToggle.text()).toContain("visibility_off")

		// Fill form with mismatched confirm password -> blocked client-side.
		await wrapper.find("[data-user-email]").setValue("kasir.baru@example.com")
		await wrapper.find("[data-user-full-name]").setValue("Kasir Baru")
		await pwdInput.setValue("Rahasia123!")
		await confirmInput.setValue("BedaPassword!")
		await wrapper.find('[data-user-outlet="OUT-1"]').setValue(true)
		await wrapper.find("[data-user-form]").trigger("submit.prevent")
		await flushPromises()

		expect(calls.some((c) => c.method === "ropi_pos_2.api.admin.create_user")).toBe(false)
		expect(wrapper.text()).toContain("Konfirmasi kata sandi tidak cocok.")

		// Matching confirm password submits cleanly.
		await confirmInput.setValue("Rahasia123!")
		await wrapper.find("[data-user-form]").trigger("submit.prevent")
		await flushPromises()

		const createCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.create_user")
		expect(createCall).toBeTruthy()
		expect(createCall.body).toEqual({
			email: "kasir.baru@example.com",
			full_name: "Kasir Baru",
			password: "Rahasia123!",
			role_profile: "Cashier",
			role_level: "POS 2 Cashier",
			all_outlets: 0,
			outlets: ["OUT-1"],
		})

		// Re-opening Create dialog resets both inputs and both visibility toggles to hidden.
		await wrapper.find("[data-add-user]").trigger("click")
		expect(wrapper.find("#user-password").attributes("type")).toBe("password")
		expect(wrapper.find("#user-confirm-password").attributes("type")).toBe("password")
		expect(wrapper.find("#user-password").element.value).toBe("")
		expect(wrapper.find("#user-confirm-password").element.value).toBe("")
	})

	test("Reset Password has working eye toggles, self-reset hint, validates mismatch, and preserves inputs on API error", async () => {
		seedGlobalAdmin("gadmin@example.com")
		const calls = []
		let failReset = true

		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.admin.list_role_profiles") {
				return jsonResponse({ message: ROLE_PROFILES })
			}
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.list_users") {
				return jsonResponse({ message: USERS })
			}
			if (method === "ropi_pos_2.api.admin.reset_user_password") {
				if (failReset) {
					return jsonResponse(
						{
							exc_type: "ValidationError",
							_server_messages: JSON.stringify([
								JSON.stringify({ message: "Server menolak sementara." }),
							]),
						},
						417,
					)
				}
				return jsonResponse({ message: { ok: true, user: body.user } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(UsersPage, {
			global: { stubs: { Teleport: { template: "<div><slot /></div>" } } },
		})
		await flushPromises()

		// Own account shows calm self-reset hint instead of logout warning.
		await wrapper.find('[data-user-row="gadmin@example.com"]').trigger("click")
		await wrapper.find('[data-reset-user="gadmin@example.com"]').trigger("click")
		expect(wrapper.text()).toContain("Sesi Anda saat ini tetap aktif setelah kata sandi diperbarui.")
		expect(wrapper.text()).not.toContain("semua sesi aktif milik pengguna ini akan dikeluarkan")

		// Close and open Reset Password for another user -> shows standard logout hint.
		await wrapper.find("[data-reset-password-drawer] .btn-secondary").trigger("click")
		await wrapper.find('[data-user-row="kasir@example.com"]').trigger("click")
		await wrapper.find('[data-reset-user="kasir@example.com"]').trigger("click")
		expect(wrapper.text()).toContain("semua sesi aktif milik pengguna ini akan dikeluarkan")

		const newPwd = wrapper.find("#reset-new-password")
		const confirmPwd = wrapper.find("#reset-confirm-password")
		const toggleNew = wrapper.find("[data-toggle-reset-password]")
		const toggleConfirm = wrapper.find("[data-toggle-reset-confirm-password]")

		expect(newPwd.attributes("type")).toBe("password")
		expect(confirmPwd.attributes("type")).toBe("password")
		await toggleNew.trigger("click")
		expect(newPwd.attributes("type")).toBe("text")
		expect(toggleNew.text()).toContain("visibility_off")
		await toggleConfirm.trigger("click")
		expect(confirmPwd.attributes("type")).toBe("text")
		expect(toggleConfirm.text()).toContain("visibility_off")

		// Mismatch rejected before API call.
		await newPwd.setValue("BaruRahasia1!")
		await confirmPwd.setValue("TidakSama1!")
		await wrapper.find("[data-reset-password-form]").trigger("submit.prevent")
		await flushPromises()
		expect(wrapper.text()).toContain("Konfirmasi kata sandi tidak cocok.")
		expect(calls.some((c) => c.method === "ropi_pos_2.api.admin.reset_user_password")).toBe(false)

		// API failure preserves input values instead of prematurely wiping them!
		await confirmPwd.setValue("BaruRahasia1!")
		await wrapper.find("[data-reset-password-form]").trigger("submit.prevent")
		await flushPromises()

		expect(wrapper.text()).toContain("Server menolak sementara.")
		expect(wrapper.find("[data-reset-password-drawer]").exists()).toBe(true)
		expect(wrapper.find("#reset-new-password").element.value).toBe("BaruRahasia1!")
		expect(wrapper.find("#reset-confirm-password").element.value).toBe("BaruRahasia1!")

		// Retry succeeds with preserved values -> closes drawer and clears values + eye state on reopen.
		failReset = false
		await wrapper.find("[data-reset-password-form]").trigger("submit.prevent")
		await flushPromises()

		const resetCalls = calls.filter((c) => c.method === "ropi_pos_2.api.admin.reset_user_password")
		expect(resetCalls).toHaveLength(2)
		expect(resetCalls[1].body).toEqual({
			user: "kasir@example.com",
			new_password: "BaruRahasia1!",
		})
		expect(wrapper.find("[data-reset-password-drawer]").exists()).toBe(false)

		await wrapper.find('[data-user-row="kasir@example.com"]').trigger("click")
		await wrapper.find('[data-reset-user="kasir@example.com"]').trigger("click")
		expect(wrapper.find("#reset-new-password").element.value).toBe("")
		expect(wrapper.find("#reset-confirm-password").element.value).toBe("")
		expect(wrapper.find("#reset-new-password").attributes("type")).toBe("password")
		expect(wrapper.find("#reset-confirm-password").attributes("type")).toBe("password")
	})

	test("Edit User supports optional password field with eye toggle, min-length validation, and omits blank new_password", async () => {
		seedGlobalAdmin()
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.admin.list_role_profiles") {
				return jsonResponse({ message: ROLE_PROFILES })
			}
			if (method === "ropi_pos_2.api.admin.list_outlets") {
				return jsonResponse({ message: OUTLETS })
			}
			if (method === "ropi_pos_2.api.admin.list_users") {
				return jsonResponse({ message: USERS })
			}
			if (method === "ropi_pos_2.api.admin.update_user") {
				return jsonResponse({ message: { user: body.user, full_name: body.full_name } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(UsersPage, {
			global: { stubs: { Teleport: { template: "<div><slot /></div>" } } },
		})
		await flushPromises()

		await wrapper.find('[data-user-row="kasir@example.com"]').trigger("click")
		await wrapper.find('[data-edit-user="kasir@example.com"]').trigger("click")

		const editPwd = wrapper.find("#user-edit-password")
		const editToggle = wrapper.find("[data-toggle-edit-password]")
		expect(editPwd.exists()).toBe(true)
		expect(editPwd.attributes("type")).toBe("password")
		expect(editPwd.attributes("autocomplete")).toBe("new-password")

		await editToggle.trigger("click")
		expect(editPwd.attributes("type")).toBe("text")
		expect(editToggle.attributes("aria-pressed")).toBe("true")
		expect(editToggle.text()).toContain("visibility_off")

		// Short optional password is rejected client-side.
		await editPwd.setValue("pendek")
		await wrapper.find("[data-user-form]").trigger("submit.prevent")
		await flushPromises()
		expect(wrapper.text()).toMatch(/8 karakter/i)
		expect(calls.some((c) => c.method === "ropi_pos_2.api.admin.update_user")).toBe(false)

		// Leaving optional password blank omits new_password from update_user payload.
		await editPwd.setValue("")
		await wrapper.find("[data-user-form]").trigger("submit.prevent")
		await flushPromises()
		const blankCall = calls.find((c) => c.method === "ropi_pos_2.api.admin.update_user")
		expect(blankCall).toBeTruthy()
		expect(Object.hasOwn(blankCall.body, "new_password")).toBe(false)

		// Filling valid optional password includes new_password in update_user payload and resets toggle.
		await wrapper.find('[data-user-row="kasir@example.com"]').trigger("click")
		await wrapper.find('[data-edit-user="kasir@example.com"]').trigger("click")
		expect(wrapper.find("#user-edit-password").attributes("type")).toBe("password")
		await wrapper.find("#user-edit-password").setValue("UpdatePass123!")
		await wrapper.find("[data-user-form]").trigger("submit.prevent")
		await flushPromises()

		const updateCalls = calls.filter((c) => c.method === "ropi_pos_2.api.admin.update_user")
		expect(updateCalls).toHaveLength(2)
		expect(updateCalls[1].body.new_password).toBe("UpdatePass123!")
	})
})
