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
		{
			name: "OUT-1",
			outlet_name: "Outlet Utama",
			is_training: 0,
			enable_inventory: 1,
			enable_production_bom: 1,
			enable_supplier_payables: 1,
		},
		{
			name: "OUT-2",
			outlet_name: "Outlet Training",
			is_training: 1,
			enable_inventory: 0,
			enable_production_bom: 0,
			enable_supplier_payables: 0,
		},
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
		outlet_open_shift: overrides.outlet_open_shift ?? null,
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

describe("AppShell (Mobile-First FreeKasir Unified Shell)", () => {
	beforeEach(() => {
		window.boot = { csrf_token: "csrf-shell-123", user: "user@example.com" }
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("uses unified FreeKasir bottom navigation with no sidebar or hamburger toggle", async () => {
		const { wrapper } = await mountShell("POS 2 Admin", {}, "/")

		expect(wrapper.find("#sidebar").exists()).toBe(false)
		expect(wrapper.find("[data-sidebar-toggle]").exists()).toBe(false)
		expect(wrapper.find("[data-bottom-nav]").exists()).toBe(true)
		expect(wrapper.find("#app-header").exists()).toBe(true)
		expect(wrapper.find(".shell-brand-name").text()).toBe("ROPI POS 2")
		expect(wrapper.find(".shell-brand-logo").exists()).toBe(false)
		expect(wrapper.find(".shell-brand-fallback").exists()).toBe(false)
	})

	test("renders FreeKasir 5-tab bottom navbar with Produk tab, center CTA, and Lainnya (/more) active states per role", async () => {
		const simpleCashier = await mountShell(
			"POS 2 Cashier",
			{
				active_outlet: {
					name: "OUT-2",
					outlet_name: "Outlet Simpel",
					is_training: 0,
					enable_inventory: 0,
				},
			},
			"/catalog/products",
		)
		expect(
			simpleCashier.wrapper
				.findAll("[data-bottom-nav-item]")
				.map((el) => el.attributes("data-bottom-nav-item")),
		).toEqual(["home", "products", "cashier", "sales", "more"])
		expect(
			simpleCashier.wrapper.find('[data-bottom-nav-item="products"]').classes(),
		).toContain("active")
		expect(
			simpleCashier.wrapper.find('[data-bottom-nav-item="cashier"]').classes(),
		).toContain("is-primary-tab")

		const fullCashier = await mountShell("POS 2 Cashier", {}, "/printer")
		expect(
			fullCashier.wrapper
				.findAll("[data-bottom-nav-item]")
				.map((el) => el.attributes("data-bottom-nav-item")),
		).toEqual(["home", "products", "cashier", "sales", "more"])
		expect(
			fullCashier.wrapper.find('[data-bottom-nav-item="more"]').classes(),
		).toContain("active")

		const adminOutlet = await mountShell("POS 2 Outlet Admin", {}, "/inventory/in")
		expect(
			adminOutlet.wrapper
				.findAll("[data-bottom-nav-item]")
				.map((el) => el.attributes("data-bottom-nav-item")),
		).toEqual(["home", "products", "cashier", "sales", "more"])
		expect(adminOutlet.wrapper.find('[data-bottom-nav-item="products"]').classes()).toContain(
			"active",
		)
		expect(adminOutlet.wrapper.find('[data-bottom-nav-item="more"]').attributes("href")).toBe(
			"/more",
		)

		const adminTaxonomy = await mountShell("POS 2 Outlet Admin", {}, "/catalog/taxonomy")
		expect(adminTaxonomy.wrapper.find('[data-bottom-nav-item="more"]').classes()).toContain(
			"active",
		)

		// Promo & Kupon and Kode Refund stay under Lainnya, never hijacking the Faktur tab.
		for (const morePath of ["/promotions", "/sales/refund-codes"]) {
			const sub = await mountShell("POS 2 Outlet Admin", {}, morePath)
			expect(sub.wrapper.find('[data-bottom-nav-item="more"]').classes()).toContain("active")
			expect(sub.wrapper.find('[data-bottom-nav-item="sales"]').classes()).not.toContain("active")
			sub.wrapper.unmount()
		}

		// Inventory-only custom role gets Produk tab, Opname as center CTA, and Stock Report tab.
		const gudang = await mountShell(
			"POS 2 Manager",
			{
				user: {
					role_profile: "Staff Gudang",
					capabilities: {
						can_sell: false,
						can_manage_inventory: true,
						can_view_reports: false,
					},
				},
			},
			"/inventory/opname",
		)
		expect(
			gudang.wrapper
				.findAll("[data-bottom-nav-item]")
				.map((el) => el.attributes("data-bottom-nav-item")),
		).toEqual(["home", "products", "opname", "stock-report", "more"])
		expect(gudang.wrapper.find('[data-bottom-nav-item="opname"]').classes()).toContain(
			"is-primary-tab",
		)
	})

	test("shows shift status pill & live clock in top bar and opens single centralized ShiftActionDialogs", async () => {
		const closed = await mountShell("POS 2 Cashier")
		const closedPill = closed.wrapper.find("#app-header [data-shift-pill]")
		expect(closedPill.exists()).toBe(true)
		expect(closedPill.text()).toContain("Buka Shift")
		expect(closed.auth.shiftDialog.open).toBe(false)

		await closedPill.trigger("click")
		expect(closed.auth.shiftDialog.open).toBe(true)
		expect(closed.auth.shiftDialog.mode).toBe("open")

		const open = await mountShell("POS 2 Cashier", {
			active_shift: {
				name: "SHIFT-001",
				shift_label: "Shift Pagi",
				status: "Open",
				opened_at: "2026-12-21 08:10:00",
			},
		})
		const openPill = open.wrapper.find("#app-header [data-shift-pill]")
		expect(openPill.text()).toContain("Shift Pagi")
		expect(open.wrapper.find("[data-shift-clock]").text()).toMatch(/^\d{2,}:\d{2}:\d{2}$/)

		await openPill.trigger("click")
		expect(open.auth.shiftDialog.open).toBe(true)
		expect(open.auth.shiftDialog.mode).toBe("close")
		expect(open.auth.shiftDialog.shift?.name).toBe("SHIFT-001")

		const otherOpenCashier = await mountShell("POS 2 Cashier", {
			outlet_open_shift: {
				name: "SHIFT-002",
				cashier_name: "Andi",
				status: "Open",
			},
		})
		expect(otherOpenCashier.wrapper.find("#app-header [data-shift-pill]").text()).toContain(
			"Shift Aktif",
		)
		expect(otherOpenCashier.wrapper.find("#app-header [data-shift-pill]").text()).not.toContain(
			"Gabung Shift",
		)

		const otherOpenManager = await mountShell("POS 2 Outlet Admin", {
			outlet_open_shift: {
				name: "SHIFT-002",
				cashier_name: "Andi",
				status: "Open",
			},
		})
		expect(otherOpenManager.wrapper.find("#app-header [data-shift-pill]").text()).toContain(
			"Gabung Shift",
		)
	})

	test("shows MODE TRAINING badge and multi-outlet switcher, and redirects when switching to simple outlet from inventory route", async () => {
		const singleOutlet = [
			{ name: "OUT-1", outlet_name: "Outlet Utama", is_training: 0, enable_inventory: 1 },
		]
		const liveSingle = await mountShell("POS 2 Cashier", {
			outlets: singleOutlet,
			active_outlet: singleOutlet[0],
		})
		expect(liveSingle.wrapper.find("[data-training-badge]").exists()).toBe(false)
		expect(liveSingle.wrapper.find("[data-outlet-switcher]").exists()).toBe(false)

		const multiCashier = await mountShell("POS 2 Cashier", {
			active_outlet: { name: "OUT-2", outlet_name: "Outlet Training", is_training: 1 },
		})
		expect(multiCashier.wrapper.find("[data-training-badge]").text()).toContain("MODE TRAINING")
		expect(multiCashier.wrapper.find("[data-outlet-switcher]").exists()).toBe(true)

		const adminOnReceipt = await mountShell("POS 2 Admin", {}, "/purchasing/receipts")
		vi.spyOn(adminOnReceipt.auth, "switchOutlet").mockImplementationOnce(async () => {
			adminOnReceipt.auth.activeOutlet = {
				name: "OUT-2",
				outlet_name: "Outlet Training",
				is_training: 1,
				enable_inventory: 0,
			}
		})
		await adminOnReceipt.wrapper.find("[data-outlet-switcher]").setValue("OUT-2")
		await flushPromises()
		expect(adminOnReceipt.router.currentRoute.value.path).toBe("/")
	})

	test("surfaces outlet switch errors gracefully and resets selection", async () => {
		const { wrapper, auth } = await mountShell("POS 2 Admin")
		const switchSpy = vi.spyOn(auth, "switchOutlet").mockRejectedValueOnce(
			new Error("Outlet tidak dapat dibuka."),
		)

		const select = wrapper.find("[data-outlet-switcher]")
		await select.setValue("OUT-2")
		await flushPromises()
		expect(switchSpy).toHaveBeenCalledWith("OUT-2")
		expect(wrapper.find('[role="alert"]').text()).toContain("Outlet tidak dapat dibuka.")
		expect(select.element.value).toBe("OUT-1")
	})

	test("handles suffix/emoji-safe initials, Desk link gating, Escape close, and logout", async () => {
		fetch.mockResolvedValueOnce(jsonResponse({ message: { ok: true } }))
		const { wrapper, auth, router } = await mountShell("POS 2 Admin", {
			user: {
				full_name: "Christopher Alexander Montgomery III",
				allow_desk_access: true,
			},
		})
		expect(wrapper.find(".shell-user-avatar").text()).toBe("CM")

		const logoutSpy = vi.spyOn(auth, "logout")
		await wrapper.find("[data-user-menu-toggle]").trigger("click")
		expect(wrapper.find("[data-user-menu]").exists()).toBe(true)
		expect(wrapper.find("[data-user-menu-desk]").attributes("href")).toBe("/desk/ropi-pos-2")

		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
		await flushPromises()
		expect(wrapper.find("[data-user-menu]").exists()).toBe(false)

		await wrapper.find("[data-user-menu-toggle]").trigger("click")
		await wrapper.find("[data-logout-btn]").trigger("click")
		await vi.waitFor(() => {
			expect(router.currentRoute.value.path).toBe("/login")
		})
		await flushPromises()
		expect(logoutSpy).toHaveBeenCalledTimes(1)

		const emojiUser = await mountShell("POS 2 Cashier", {
			user: { full_name: "🦊 Fox", allow_desk_access: false },
		})
		expect(emojiUser.wrapper.find(".shell-user-avatar").text()).toBe("🦊F")
		await emojiUser.wrapper.find("[data-user-menu-toggle]").trigger("click")
		expect(emojiUser.wrapper.find("[data-user-menu-desk]").exists()).toBe(false)
	})

	test("App renders Login without AppShell and wraps authenticated routes in unified mobile-first shell", async () => {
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
		expect(authed.find("#sidebar").exists()).toBe(false)
		expect(authed.find("#app-header").exists()).toBe(true)
		expect(authed.find("[data-bottom-nav]").exists()).toBe(true)

		auth.clearSession()
		await router.push("/login")
		await flushPromises()
		expect(authed.find("#app-header").exists()).toBe(false)
		expect(authed.find("[data-bottom-nav]").exists()).toBe(false)
		authed.unmount()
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
		expect(wrapper.find("[data-bottom-nav]").exists()).toBe(true)
	})
})
