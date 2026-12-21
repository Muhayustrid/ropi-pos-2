import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { createMemoryHistory } from "vue-router"
import App from "@/App.vue"
import AppShell from "@/components/layout/AppShell.vue"
import { createAppRouter } from "@/router"
import { useAuthStore } from "@/stores/auth"

function makeContext(roleLevel, overrides = {}) {
	const outlets = overrides.outlets ?? [
		{ name: "OUT-1", outlet_name: "Outlet Utama", is_training: 0 },
		{ name: "OUT-2", outlet_name: "Outlet Training", is_training: 1 },
	]
	return {
		user: {
			name: "user@example.com",
			full_name: "Budi Santoso",
			email: "user@example.com",
			user_image: null,
			role_level: roleLevel,
			all_outlets: roleLevel === "POS 2 Admin",
			is_global_admin: roleLevel === "POS 2 Admin",
			is_system_manager: false,
			...overrides.user,
		},
		branding: {
			app_name: "ROPI POS 2",
			app_logo: null,
			...overrides.branding,
		},
		outlets,
		active_outlet: overrides.active_outlet ?? outlets[0],
		active_shift: overrides.active_shift ?? null,
		csrf_token: "csrf-shell-123",
	}
}

function jsonResponse(body, status = 200) {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json" },
	})
}

async function mountShell(roleLevel, overrides = {}, initialPath = "/") {
	const pinia = createPinia()
	setActivePinia(pinia)
	const auth = useAuthStore()
	auth.applyContext(makeContext(roleLevel, overrides))

	const router = createAppRouter(createMemoryHistory())
	await router.push(initialPath)
	await router.isReady()

	const wrapper = mount(AppShell, {
		global: {
			plugins: [pinia, router],
			stubs: {
				Teleport: true,
			},
		},
		slots: {
			default: '<div data-testid="page-slot">Konten</div>',
		},
	})
	await flushPromises()
	return { wrapper, auth, router, pinia }
}

describe("AppShell", () => {
	beforeEach(() => {
		window.boot = { csrf_token: "csrf-shell-123", user: "user@example.com" }
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("hides inventory, purchasing, finance, reports, and catalog links for Cashier", async () => {
		const { wrapper } = await mountShell("POS 2 Cashier")

		const hrefs = wrapper
			.findAll("nav a")
			.map((link) => link.attributes("href"))

		expect(hrefs).toContain("/")
		expect(hrefs).toContain("/transactions")
		expect(hrefs).toContain("/customers")
		expect(hrefs).toContain("/settings")

		for (const forbidden of [
			"/inventory/stock",
			"/inventory/entries",
			"/purchasing/orders",
			"/purchasing/receipts",
			"/purchasing/payables",
			"/purchasing/suppliers",
			"/finance/expenses",
			"/reports/sales",
			"/reports/stock",
			"/reports/shifts",
			"/reports/outlets",
			"/catalog/products",
			"/catalog/taxonomy",
			"/catalog/packages",
			"/catalog/payments",
			"/promotions",
			"/outlets",
			"/users",
		]) {
			expect(hrefs, forbidden).not.toContain(forbidden)
		}

		expect(wrapper.text()).toContain("TRANSAKSI")
		expect(wrapper.text()).toContain("ADMIN")
		expect(wrapper.text()).not.toContain("STOK & BELANJA")
		expect(wrapper.text()).not.toContain("KEUANGAN & LAPORAN")
		expect(wrapper.text()).not.toContain("KATALOG")
	})

	test("shows multi-outlet dashboard link only for POS 2 Admin", async () => {
		const cashier = await mountShell("POS 2 Cashier")
		expect(cashier.wrapper.find('nav a[href="/reports/outlets"]').exists()).toBe(false)

		const manager = await mountShell("POS 2 Manager")
		const managerHrefs = manager.wrapper
			.findAll("nav a")
			.map((link) => link.attributes("href"))
		expect(managerHrefs).toContain("/inventory/stock")
		expect(managerHrefs).toContain("/purchasing/orders")
		expect(managerHrefs).toContain("/finance/expenses")
		expect(managerHrefs).toContain("/reports/sales")
		expect(managerHrefs).toContain("/catalog/products")
		expect(managerHrefs).toContain("/outlets")
		expect(managerHrefs).toContain("/users")
		expect(managerHrefs).not.toContain("/reports/outlets")

		const admin = await mountShell("POS 2 Admin")
		expect(admin.wrapper.find('nav a[href="/reports/outlets"]').exists()).toBe(true)
		expect(admin.wrapper.text()).toContain("STOK & BELANJA")
		expect(admin.wrapper.text()).toContain("KEUANGAN & LAPORAN")
		expect(admin.wrapper.text()).toContain("KATALOG")
	})

	test("shows MODE TRAINING badge and suffix for Cashier and Manager when is_training=1", async () => {
		const live = await mountShell("POS 2 Manager", {
			active_outlet: { name: "OUT-1", outlet_name: "Outlet Utama", is_training: 0 },
		})
		expect(live.wrapper.find("[data-training-badge]").exists()).toBe(false)

		const training = await mountShell("POS 2 Manager", {
			active_outlet: { name: "OUT-2", outlet_name: "Outlet Training", is_training: 1 },
		})
		const badge = training.wrapper.find("[data-training-badge]")
		expect(badge.exists()).toBe(true)
		expect(badge.text()).toContain("MODE TRAINING")

		const cashierLive = await mountShell("POS 2 Cashier", {
			active_outlet: { name: "OUT-1", outlet_name: "Outlet Utama", is_training: 0 },
		})
		expect(cashierLive.wrapper.find("[data-training-badge]").exists()).toBe(false)

		const cashierTraining = await mountShell("POS 2 Cashier", {
			active_outlet: { name: "OUT-2", outlet_name: "Outlet Training", is_training: 1 },
		})
		const cashierBadge = cashierTraining.wrapper.find("[data-training-badge]")
		expect(cashierBadge.exists()).toBe(true)
		expect(cashierBadge.text()).toContain("MODE TRAINING")
		const options = cashierTraining.wrapper
			.findAll("[data-outlet-switcher] option")
			.map((option) => option.text())
		expect(options).toContain("Outlet Training (Training)")
	})

	test("switching outlet calls authStore.switchOutlet and surfaces errors gracefully", async () => {
		const { wrapper, auth } = await mountShell("POS 2 Manager")
		const switchSpy = vi.spyOn(auth, "switchOutlet").mockResolvedValueOnce(
			makeContext("POS 2 Manager", {
				active_outlet: { name: "OUT-2", outlet_name: "Outlet Training", is_training: 1 },
			}),
		)

		const select = wrapper.find("[data-outlet-switcher]")
		await select.setValue("OUT-2")
		await flushPromises()
		expect(switchSpy).toHaveBeenCalledWith("OUT-2")

		switchSpy.mockRejectedValueOnce(new Error("Outlet tidak dapat dibuka."))
		await select.setValue("OUT-2")
		await flushPromises()
		expect(wrapper.find('[role="alert"]').text()).toContain("Outlet tidak dapat dibuka.")
		expect(select.element.value).toBe("OUT-1")
	})

	test("logout triggers authStore.logout and navigates to /login", async () => {
		fetch.mockResolvedValueOnce(jsonResponse({ message: { ok: true } }))
		const { wrapper, auth, router } = await mountShell("POS 2 Admin")
		const logoutSpy = vi.spyOn(auth, "logout")

		await wrapper.find("[data-user-menu-toggle]").trigger("click")
		expect(wrapper.find("[data-user-menu]").exists()).toBe(true)

		await wrapper.find("[data-logout-btn]").trigger("click")
		await vi.waitFor(() => {
			expect(router.currentRoute.value.path).toBe("/login")
		})
		await flushPromises()

		expect(logoutSpy).toHaveBeenCalledTimes(1)
		expect(router.currentRoute.value.path).toBe("/login")
	})

	test("shows shift status pill and handles mobile drawer and Escape key", async () => {
		const closed = await mountShell("POS 2 Cashier")
		expect(closed.wrapper.find("[data-shift-pill]").text()).toContain(
			"Shift belum dibuka",
		)

		const open = await mountShell("POS 2 Cashier", {
			active_shift: {
				name: "SHIFT-001",
				shift_label: "Shift Pagi",
				status: "Open",
				opened_at: "2026-12-21 08:10:00",
			},
		})
		const pillText = open.wrapper.find("[data-shift-pill]").text()
		expect(pillText).toContain("Shift Pagi")
		expect(pillText).toContain("08")

		const toggle = open.wrapper.find("[data-mobile-menu-toggle]")
		expect(toggle.attributes("aria-expanded")).toBe("false")
		await toggle.trigger("click")
		expect(toggle.attributes("aria-expanded")).toBe("true")
		expect(open.wrapper.find("#sidebar").classes()).toContain("open")

		await open.wrapper.find("[data-user-menu-toggle]").trigger("click")
		expect(open.wrapper.find("[data-user-menu]").exists()).toBe(true)

		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
		await flushPromises()
		expect(open.wrapper.find("[data-user-menu]").exists()).toBe(false)

		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
		await flushPromises()
		expect(open.wrapper.find("#sidebar").classes()).not.toContain("open")
		expect(toggle.attributes("aria-expanded")).toBe("false")
	})

	test("App renders Login without AppShell and wraps authenticated routes in AppShell", async () => {
		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(makeContext("POS 2 Cashier"))
		fetch.mockResolvedValue(
			jsonResponse({ message: { app_name: "ROPI POS 2", app_logo: null } }),
		)

		const router = createAppRouter(createMemoryHistory())
		await router.push("/transactions")
		await router.isReady()

		const authed = mount(App, {
			global: { plugins: [pinia, router] },
		})
		await flushPromises()
		expect(authed.find("#sidebar").exists()).toBe(true)
		expect(authed.find("#app-header").exists()).toBe(true)

		auth.clearSession()
		await router.push("/login")
		await flushPromises()
		expect(authed.find("#sidebar").exists()).toBe(false)
		expect(authed.find("#app-header").exists()).toBe(false)
	})

	test("App renders Indonesian error state with retry button on cold-boot context failure", async () => {
		const pinia = createPinia()
		setActivePinia(pinia)
		fetch.mockRejectedValueOnce(new Error("Koneksi terputus."))

		const router = createAppRouter(createMemoryHistory())
		await router.push("/transactions")
		await router.isReady()

		const wrapper = mount(App, {
			global: { plugins: [pinia, router] },
		})
		await flushPromises()

		const auth = useAuthStore()
		expect(auth.contextError).toBe("Koneksi terputus.")
		expect(wrapper.find("[data-context-error]").text()).toContain("Koneksi terputus.")
		expect(wrapper.find("[data-context-retry]").text()).toContain("Coba Lagi")

		fetch.mockResolvedValueOnce(jsonResponse({ message: makeContext("POS 2 Cashier") }))
		await wrapper.find("[data-context-retry]").trigger("click")
		await flushPromises()

		expect(auth.contextError).toBeNull()
		expect(wrapper.find("[data-context-error]").exists()).toBe(false)
		expect(wrapper.find("#sidebar").exists()).toBe(true)
	})
})
