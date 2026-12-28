import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { createMemoryHistory } from "vue-router"
import LoginPage from "@/pages/LoginPage.vue"
import { createAppRouter } from "@/router"
import { useAuthStore } from "@/stores/auth"

function jsonResponse(body, status = 200) {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json" },
	})
}

describe("LoginPage", () => {
	let pinia

	beforeEach(() => {
		pinia = createPinia()
		setActivePinia(pinia)
		window.boot = { csrf_token: "test-csrf-123", user: "Guest" }
		window.localStorage.clear()
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("renders dynamic branding from get_branding and submits credentials", async () => {
		fetch.mockImplementation((url) => {
			if (url.endsWith("ropi_pos_2.api.auth.get_branding")) {
				return Promise.resolve(
					jsonResponse({
						message: {
							app_name: "ROPI Uji",
							app_logo: "/files/uji-logo.png",
						},
					}),
				)
			}
			if (url.endsWith("ropi_pos_2.api.auth.login")) {
				return Promise.resolve(
					jsonResponse({
						message: {
							user: "kasir@example.com",
							redirect_to: "/ropi-pos-2/transactions",
							csrf_token: "fresh-csrf-456",
						},
					}),
				)
			}
			if (url.endsWith("ropi_pos_2.api.auth.get_context")) {
				return Promise.resolve(
					jsonResponse({
						message: {
							user: {
								name: "kasir@example.com",
								full_name: "Kasir Uji",
								email: "kasir@example.com",
								user_image: null,
								role_level: "POS 2 Cashier",
								all_outlets: false,
								is_global_admin: false,
								is_system_manager: false,
							},
							branding: {
								app_name: "ROPI Uji",
								app_logo: "/files/uji-logo.png",
							},
							outlets: [{ name: "OUT-1", outlet_name: "Outlet 1" }],
							active_outlet: { name: "OUT-1", outlet_name: "Outlet 1" },
							active_shift: null,
							csrf_token: "ctx-csrf-789",
						},
					}),
				)
			}
			if (url.endsWith("ropi_pos_2.api.auth.logout")) {
				return Promise.resolve(jsonResponse({ message: { ok: true } }))
			}
			return Promise.reject(new Error(`Unexpected URL: ${url}`))
		})

		const router = createAppRouter(createMemoryHistory())
		await router.push("/login?redirect-to=/transactions")
		await router.isReady()

		const wrapper = mount(LoginPage, {
			global: {
				plugins: [pinia, router],
			},
		})
		await flushPromises()

		expect(wrapper.find("h1").text()).toContain("ROPI Uji")
		expect(wrapper.find(".login-brand").exists()).toBe(false)
		expect(wrapper.find("img.auth-logo-img").exists()).toBe(false)
		expect(wrapper.find(".login-logo-fallback").exists()).toBe(false)
		expect(wrapper.text()).not.toContain(
			"Sistem kasir & operasional outlet mandiri",
		)

		await wrapper.find("#login-username").setValue("kasir@example.com")
		await wrapper.find("#login-password").setValue("rahasia123")
		await wrapper.find("form").trigger("submit.prevent")
		await vi.waitFor(() => {
			expect(router.currentRoute.value.path).toBe("/transactions")
		})
		await flushPromises()

		expect(wrapper.find('[role="alert"]').exists()).toBe(false)
		const loginCall = fetch.mock.calls.find(([url]) =>
			url.endsWith("ropi_pos_2.api.auth.login"),
		)
		expect(loginCall).toBeTruthy()
		expect(loginCall[1].method).toBe("POST")
		expect(loginCall[1].credentials).toBe("same-origin")
		expect(loginCall[1].headers["X-Frappe-CSRF-Token"]).toBe("test-csrf-123")
		expect(JSON.parse(loginCall[1].body)).toEqual({
			usr: "kasir@example.com",
			pwd: "rahasia123",
			redirect_to: "/transactions",
		})
		const contextCall = fetch.mock.calls.find(([url]) =>
			url.endsWith("ropi_pos_2.api.auth.get_context"),
		)
		expect(contextCall[1].method).toBe("GET")
		expect(contextCall[1].headers["X-Frappe-CSRF-Token"]).toBeUndefined()
		expect(window.boot.csrf_token).toBe("ctx-csrf-789")

		const auth = useAuthStore()
		await auth.logout()
		const logoutCall = fetch.mock.calls.find(([url]) =>
			url.endsWith("ropi_pos_2.api.auth.logout"),
		)
		expect(logoutCall[1].headers["X-Frappe-CSRF-Token"]).toBe("ctx-csrf-789")
		expect(window.boot.csrf_token).toBe("")
	})

	test("shows Indonesian validation and server errors", async () => {
		fetch.mockImplementation((url) => {
			if (url.endsWith("ropi_pos_2.api.auth.get_branding")) {
				return Promise.resolve(
					jsonResponse({ message: { app_name: "ROPI POS 2", app_logo: null } }),
				)
			}
			if (url.endsWith("ropi_pos_2.api.auth.login")) {
				return Promise.resolve(
					jsonResponse(
						{
							exc_type: "AuthenticationError",
							_server_messages: JSON.stringify([
								JSON.stringify({ message: "Username atau kata sandi salah." }),
							]),
						},
						401,
					),
				)
			}
			return Promise.reject(new Error(`Unexpected URL: ${url}`))
		})

		const router = createAppRouter(createMemoryHistory())
		await router.push("/login")
		await router.isReady()

		const wrapper = mount(LoginPage, {
			global: {
				plugins: [pinia, router],
			},
		})
		await flushPromises()

		await wrapper.find("form").trigger("submit.prevent")
		expect(wrapper.text()).toContain("Username atau email wajib diisi.")
		expect(wrapper.text()).toContain("Kata sandi wajib diisi.")

		await wrapper.find("#login-username").setValue("salah@example.com")
		await wrapper.find("#login-password").setValue("salah")
		await wrapper.find("form").trigger("submit.prevent")
		await flushPromises()

		expect(wrapper.find('[role="alert"]').text()).toContain(
			"Username atau kata sandi salah.",
		)
	})

	test("shows Indonesian error alert when login returns without context user", async () => {
		fetch.mockImplementation((url) => {
			if (url.endsWith("ropi_pos_2.api.auth.get_branding")) {
				return Promise.resolve(
					jsonResponse({ message: { app_name: "ROPI POS 2", app_logo: null } }),
				)
			}
			return Promise.reject(new Error(`Unexpected URL: ${url}`))
		})

		const auth = useAuthStore()
		vi.spyOn(auth, "login").mockResolvedValueOnce({
			user: "kasir@example.com",
			redirect_to: "/ropi-pos-2/transactions",
			context: null,
		})

		const router = createAppRouter(createMemoryHistory())
		await router.push("/login")
		await router.isReady()

		const wrapper = mount(LoginPage, {
			global: {
				plugins: [pinia, router],
			},
		})
		await flushPromises()

		await wrapper.find("#login-username").setValue("kasir@example.com")
		await wrapper.find("#login-password").setValue("rahasia123")
		await wrapper.find("form").trigger("submit.prevent")
		await flushPromises()

		expect(router.currentRoute.value.path).toBe("/login")
		expect(wrapper.find('[role="alert"]').text()).toContain(
			"Gagal memuat profil akun. Silakan coba lagi.",
		)
	})
})
