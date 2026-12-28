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
		localStorage.removeItem("ropi_pos2_sidebar_collapsed")
		document.documentElement.style.removeProperty("--shell-sidebar-offset")
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		localStorage.removeItem("ropi_pos2_sidebar_collapsed")
		document.documentElement.style.removeProperty("--shell-sidebar-offset")
		vi.unstubAllGlobals()
	})

	test("hides inventory, purchasing, finance, reports, and catalog links for Cashier", async () => {
		const { wrapper } = await mountShell("POS 2 Cashier")

		const hrefs = wrapper
			.findAll("nav a")
			.map((link) => link.attributes("href"))

		expect(hrefs).toContain("/")
		expect(hrefs).toContain("/transactions")
		expect(hrefs).not.toContain("/customers")
		expect(hrefs).toContain("/printer")
		expect(hrefs).not.toContain("/settings")

		for (const forbidden of [
			"/inventory/in",
			"/inventory/out",
			"/inventory/opname",
			"/inventory/report",
			"/inventory/stock",
			"/inventory/ledger",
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
			"/sales/refund-codes",
			"/promotions",
			"/outlets",
			"/users",
		]) {
			expect(hrefs, forbidden).not.toContain(forbidden)
		}

		const sectionLabels = wrapper
			.findAll(".sidebar-section-label")
			.map((el) => el.text())
		expect(sectionLabels).toEqual(["TRANSAKSI", "MANAJEMEN"])
	})

	test("renders expandable Penjualan tree with role-filtered children and auto-expands on active child", async () => {
		const cashier = await mountShell("POS 2 Cashier", {}, "/transactions")
		const cashierParent = cashier.wrapper.find('[data-nav-parent="Penjualan"]')
		expect(cashierParent.exists()).toBe(true)
		expect(cashierParent.attributes("aria-expanded")).toBe("true")
		const cashierSubHrefs = cashier.wrapper
			.findAll('[data-nav-submenu="Penjualan"] a')
			.map((a) => a.attributes("href"))
		expect(cashierSubHrefs).toEqual(["/transactions"])

		const manager = await mountShell("POS 2 Manager", {}, "/")
		const managerParent = manager.wrapper.find('[data-nav-parent="Penjualan"]')
		expect(managerParent.exists()).toBe(true)
		expect(managerParent.attributes("aria-expanded")).toBe("false")
		await managerParent.trigger("click")
		expect(managerParent.attributes("aria-expanded")).toBe("true")
		const managerSubHrefs = manager.wrapper
			.findAll('[data-nav-submenu="Penjualan"] a')
			.map((a) => a.attributes("href"))
		expect(managerSubHrefs).toEqual([
			"/transactions",
			"/sales/refund-codes",
			"/promotions",
		])
		await managerParent.trigger("click")
		expect(managerParent.attributes("aria-expanded")).toBe("false")
	})

	test("renders expandable Manajemen Stok tree with unified FreeKasir and advanced inventory children", async () => {
		const cashier = await mountShell("POS 2 Cashier", {}, "/")
		expect(cashier.wrapper.find('[data-nav-parent="Manajemen Stok"]').exists()).toBe(false)

		const manager = await mountShell("POS 2 Manager", {}, "/inventory/ledger")
		const stockParent = manager.wrapper.find('[data-nav-parent="Manajemen Stok"]')
		expect(stockParent.exists()).toBe(true)
		expect(stockParent.attributes("aria-expanded")).toBe("true")
		const subHrefs = manager.wrapper
			.findAll('[data-nav-submenu="Manajemen Stok"] a')
			.map((a) => a.attributes("href"))
		expect(subHrefs).toEqual([
			"/inventory/in",
			"/inventory/out",
			"/inventory/opname",
			"/inventory/report",
			"/inventory/stock",
			"/inventory/production",
			"/inventory/ledger",
			"/inventory/entries",
		])
	})

	test("keeps unified stock links visible while hiding optional advanced gates when flags are off", async () => {
		const simple = await mountShell(
			"POS 2 Manager",
			{
				active_outlet: {
					name: "OUT-2",
					outlet_name: "Outlet Simpel",
					is_training: 0,
					enable_inventory: 0,
					enable_production_bom: 0,
					enable_supplier_payables: 0,
				},
			},
			"/purchasing/orders",
		)
		const stockParent = simple.wrapper.find('[data-nav-parent="Manajemen Stok"]')
		expect(stockParent.exists()).toBe(true)
		await stockParent.trigger("click")
		expect(
			simple.wrapper
				.findAll('[data-nav-submenu="Manajemen Stok"] a')
				.map((a) => a.attributes("href")),
		).toEqual([
			"/inventory/in",
			"/inventory/out",
			"/inventory/opname",
			"/inventory/report",
		])
		expect(simple.wrapper.find('nav a[href="/inventory/production"]').exists()).toBe(false)
		expect(simple.wrapper.find('nav a[href="/daily-stock"]').exists()).toBe(true)
		expect(simple.wrapper.find('nav a[href="/purchasing/receipts"]').exists()).toBe(false)
		expect(simple.wrapper.find('nav a[href="/purchasing/payables"]').exists()).toBe(false)
		expect(simple.wrapper.find('nav a[href="/reports/stock"]').exists()).toBe(false)
		expect(
			simple.wrapper.findAll('[data-nav-submenu="Belanja"] a').map((a) => a.attributes("href")),
		).toEqual(["/purchasing/orders", "/finance/expenses"])

		const cashierSimple = await mountShell(
			"POS 2 Cashier",
			{
				active_outlet: { name: "OUT-2", outlet_name: "Outlet Simpel", is_training: 0, enable_inventory: 0 },
			},
			"/daily-stock",
		)
		expect(cashierSimple.wrapper.find('nav a[href="/daily-stock"]').exists()).toBe(true)
		expect(cashierSimple.router.currentRoute.value.path).toBe("/daily-stock")

		const adminOnReceipt = await mountShell("POS 2 Admin", {}, "/purchasing/receipts")
		expect(adminOnReceipt.wrapper.find('nav a[href="/daily-stock"]').exists()).toBe(false)
		expect(adminOnReceipt.router.currentRoute.value.path).toBe("/purchasing/receipts")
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

	test("renders expandable Belanja tree without Supplier (moved under Admin)", async () => {
		const cashier = await mountShell("POS 2 Cashier", {}, "/")
		expect(cashier.wrapper.find('[data-nav-parent="Belanja"]').exists()).toBe(false)

		const manager = await mountShell("POS 2 Manager", {}, "/purchasing/orders")
		const belanjaParent = manager.wrapper.find('[data-nav-parent="Belanja"]')
		expect(belanjaParent.exists()).toBe(true)
		expect(belanjaParent.attributes("aria-expanded")).toBe("true")
		const subHrefs = manager.wrapper
			.findAll('[data-nav-submenu="Belanja"] a')
			.map((a) => a.attributes("href"))
		expect(subHrefs).toEqual([
			"/purchasing/orders",
			"/purchasing/receipts",
			"/purchasing/payables",
			"/finance/expenses",
		])
	})

	test("renders expandable Laporan tree with Laporan Penjualan, Laba Rugi, Prediksi Stok, and Riwayat Shift without Lintas Outlet", async () => {
		const cashier = await mountShell("POS 2 Cashier")
		expect(cashier.wrapper.find('[data-nav-parent="Laporan"]').exists()).toBe(false)
		expect(cashier.wrapper.find('nav a[href="/reports/outlets"]').exists()).toBe(false)

		const manager = await mountShell("POS 2 Manager", {}, "/reports/sales")
		const laporanParent = manager.wrapper.find('[data-nav-parent="Laporan"]')
		expect(laporanParent.exists()).toBe(true)
		expect(laporanParent.attributes("aria-expanded")).toBe("true")
		const reportLinks = manager.wrapper.findAll('[data-nav-submenu="Laporan"] a')
		expect(reportLinks.map((a) => a.attributes("href"))).toEqual([
			"/reports/sales",
			"/reports/profit-loss",
			"/reports/stock",
			"/reports/shifts",
		])
		expect(reportLinks[0].text()).toContain("Laporan Penjualan")

		const admin = await mountShell("POS 2 Admin")
		expect(admin.wrapper.find('nav a[href="/reports/outlets"]').exists()).toBe(false)
		expect(
			admin.wrapper.findAll(".sidebar-section-label").map((el) => el.text()),
		).toEqual(["TRANSAKSI", "MANAJEMEN"])
	})

	test("hides Admin tree from Cashier and Manager while keeping Printer in MANAJEMEN, and exposes full Admin tree to Admin", async () => {
		const cashier = await mountShell("POS 2 Cashier", {}, "/printer")
		expect(cashier.wrapper.find('[data-nav-parent="Katalog"]').exists()).toBe(false)
		expect(cashier.wrapper.find('[data-nav-parent="Admin"]').exists()).toBe(false)
		expect(cashier.wrapper.find('nav a[href="/printer"]').exists()).toBe(true)

		const manager = await mountShell("POS 2 Manager", {}, "/catalog/products")
		const katalogParent = manager.wrapper.find('[data-nav-parent="Katalog"]')
		expect(katalogParent.exists()).toBe(true)
		expect(katalogParent.attributes("aria-expanded")).toBe("true")
		expect(
			manager.wrapper.findAll('[data-nav-submenu="Katalog"] a').map((a) => a.attributes("href")),
		).toEqual([
			"/catalog/products",
			"/catalog/price-lists",
			"/catalog/taxonomy",
			"/catalog/packages",
			"/catalog/payments",
		])
		expect(manager.wrapper.find('[data-nav-parent="Admin"]').exists()).toBe(false)
		expect(manager.wrapper.find('nav a[href="/printer"]').exists()).toBe(true)
		for (const forbidden of ["/outlets", "/users", "/purchasing/suppliers", "/settings"]) {
			expect(manager.wrapper.find(`nav a[href="${forbidden}"]`).exists(), forbidden).toBe(false)
		}

		const admin = await mountShell("POS 2 Admin", {}, "/catalog/products")
		expect(admin.wrapper.find('nav a[href="/printer"]').exists()).toBe(true)
		const adminParent = admin.wrapper.find('[data-nav-parent="Admin"]')
		expect(adminParent.exists()).toBe(true)
		expect(adminParent.attributes("aria-expanded")).toBe("false")
		await adminParent.trigger("click")
		expect(adminParent.attributes("aria-expanded")).toBe("true")
		expect(
			admin.wrapper.findAll('[data-nav-submenu="Admin"] a').map((a) => a.attributes("href")),
		).toEqual(["/outlets", "/users", "/purchasing/suppliers", "/settings"])
	})

	test("shows MODE TRAINING badge for all roles and shows multi-outlet switcher whenever user has > 1 outlet", async () => {
		const singleOutlet = [{ name: "OUT-1", outlet_name: "Outlet Utama", is_training: 0, enable_inventory: 1 }]
		const liveSingle = await mountShell("POS 2 Cashier", {
			outlets: singleOutlet,
			active_outlet: singleOutlet[0],
		})
		expect(liveSingle.wrapper.find("[data-training-badge]").exists()).toBe(false)
		expect(liveSingle.wrapper.find("[data-outlet-switcher]").exists()).toBe(false)

		// Cashier assigned to 2 outlets CAN see and use the multi-outlet switcher.
		const multiCashier = await mountShell("POS 2 Cashier", {
			active_outlet: { name: "OUT-2", outlet_name: "Outlet Training", is_training: 1 },
		})
		expect(multiCashier.wrapper.find("[data-training-badge]").text()).toContain("MODE TRAINING")
		expect(multiCashier.wrapper.find("[data-outlet-switcher]").exists()).toBe(true)

		// Global Admin always sees the switcher even with 1 outlet.
		const adminSingle = await mountShell("POS 2 Admin", {
			outlets: [{ name: "OUT-2", outlet_name: "Outlet Training", is_training: 1 }],
			active_outlet: { name: "OUT-2", outlet_name: "Outlet Training", is_training: 1 },
		})
		const options = adminSingle.wrapper
			.findAll("[data-outlet-switcher] option")
			.map((option) => option.text())
		expect(options).toContain("Outlet Training (Training)")
	})

	test("switching outlet calls authStore.switchOutlet for Admin and surfaces errors gracefully", async () => {
		const { wrapper, auth } = await mountShell("POS 2 Admin")
		const switchSpy = vi.spyOn(auth, "switchOutlet").mockResolvedValueOnce(
			makeContext("POS 2 Admin", {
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

	test("shows shift status & clock in sidebar footer only (icon-only profile trigger without duplicate shift) and handles Escape key on mobile drawer", async () => {
		vi.stubGlobal(
			"matchMedia",
			vi.fn().mockReturnValue({
				matches: true,
				addEventListener: vi.fn(),
				removeEventListener: vi.fn(),
			}),
		)

		const closed = await mountShell("POS 2 Cashier")
		expect(closed.wrapper.find("#app-header [data-shift-pill]").exists()).toBe(false)
		expect(closed.wrapper.find("#sidebar [data-shift-pill]").text()).toContain(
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
		const pillText = open.wrapper.find("#sidebar [data-shift-pill]").text()
		expect(pillText).toContain("Shift Pagi")
		expect(pillText).toContain("08")
		expect(open.wrapper.find("[data-shift-clock]").text()).toMatch(/^\d{2,}:\d{2}:\d{2}$/)

		const toggle = open.wrapper.find("[data-sidebar-toggle]")
		await toggle.trigger("click")
		expect(open.wrapper.find("#sidebar").classes()).toContain("open")

		const profileBtn = open.wrapper.find("[data-user-menu-toggle]")
		expect(profileBtn.find(".shell-user-meta").exists()).toBe(false)
		await profileBtn.trigger("click")
		expect(open.wrapper.find("[data-user-menu]").exists()).toBe(true)
		expect(open.wrapper.find("[data-profile-shift-btn]").exists()).toBe(false)

		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
		await flushPromises()
		expect(open.wrapper.find("[data-user-menu]").exists()).toBe(false)

		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
		await flushPromises()
		expect(open.wrapper.find("#sidebar").classes()).not.toContain("open")
	})

	test("collapses and expands desktop sidebar, persists preference, and auto-expands on parent click", async () => {
		vi.stubGlobal(
			"matchMedia",
			vi.fn().mockReturnValue({
				matches: false,
				addEventListener: vi.fn(),
				removeEventListener: vi.fn(),
			}),
		)

		const { wrapper } = await mountShell("POS 2 Manager", {}, "/")
		const toggle = wrapper.find("[data-sidebar-toggle]")
		expect(toggle.attributes("aria-expanded")).toBe("true")
		expect(wrapper.find("#sidebar").classes()).not.toContain("collapsed")
		expect(wrapper.find("#main-wrapper").classes()).not.toContain("sidebar-collapsed")

		await toggle.trigger("click")
		expect(toggle.attributes("aria-expanded")).toBe("false")
		expect(wrapper.find("#sidebar").classes()).toContain("collapsed")
		expect(wrapper.find("#main-wrapper").classes()).toContain("sidebar-collapsed")
		expect(localStorage.getItem("ropi_pos2_sidebar_collapsed")).toBe("1")
		expect(document.documentElement.style.getPropertyValue("--shell-sidebar-offset")).toContain(
			"--sidebar-collapsed-width",
		)

		// Clicking a collapsed parent icon re-expands the sidebar and opens its submenu.
		await wrapper.find('[data-nav-parent="Katalog"]').trigger("click")
		expect(wrapper.find("#sidebar").classes()).not.toContain("collapsed")
		expect(wrapper.find('[data-nav-parent="Katalog"]').attributes("aria-expanded")).toBe("true")
		expect(localStorage.getItem("ropi_pos2_sidebar_collapsed")).toBe("0")
		expect(document.documentElement.style.getPropertyValue("--shell-sidebar-offset")).toBe("")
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

	test("renders FreeKasir 5-tab bottom navbar with center Kasir CTA and Lainnya (/more) active states", async () => {
		const simpleCashier = await mountShell(
			"POS 2 Cashier",
			{
				active_outlet: { name: "OUT-2", outlet_name: "Outlet Simpel", is_training: 0, enable_inventory: 0 },
			},
			"/daily-stock",
		)
		const cashierKeys = simpleCashier.wrapper
			.findAll("[data-bottom-nav-item]")
			.map((el) => el.attributes("data-bottom-nav-item"))
		expect(cashierKeys).toEqual(["home", "daily-stock", "cashier", "sales", "more"])
		expect(
			simpleCashier.wrapper.find('[data-bottom-nav-item="daily-stock"]').classes(),
		).toContain("active")
		expect(
			simpleCashier.wrapper.find('[data-bottom-nav-item="cashier"]').classes(),
		).toContain("is-primary-tab")

		const fullCashier = await mountShell("POS 2 Cashier", {}, "/printer")
		expect(
			fullCashier.wrapper
				.findAll("[data-bottom-nav-item]")
				.map((el) => el.attributes("data-bottom-nav-item")),
		).toEqual(["home", "printer", "cashier", "sales", "more"])
		expect(
			fullCashier.wrapper.find('[data-bottom-nav-item="printer"]').classes(),
		).toContain("active")

		const adminOutlet = await mountShell("POS 2 Outlet Admin", {}, "/catalog/products")
		expect(
			adminOutlet.wrapper
				.findAll("[data-bottom-nav-item]")
				.map((el) => el.attributes("data-bottom-nav-item")),
		).toEqual(["home", "stock", "cashier", "sales", "more"])
		// Nested catalog route highlights Lainnya (/more) tab.
		expect(adminOutlet.wrapper.find('[data-bottom-nav-item="more"]').classes()).toContain(
			"active",
		)
		expect(adminOutlet.wrapper.find('[data-bottom-nav-item="more"]').attributes("href")).toBe(
			"/more",
		)
	})
})
