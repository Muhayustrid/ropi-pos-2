import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { createMemoryHistory } from "vue-router"
import DashboardPage from "@/pages/DashboardPage.vue"
import MoreSettingsPage from "@/pages/MoreSettingsPage.vue"
import { createAppRouter } from "@/router"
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

function seedAuth({
	roleLevel = "POS 2 Cashier",
	roleProfile = "Cashier",
	allowDeskAccess = false,
	isGlobalAdmin = false,
	capabilities = null,
	outlets = [
		{
			name: "OUT-1",
			outlet_name: "Outlet Utama",
			is_training: 0,
			enable_inventory: 0,
			enable_production_bom: 0,
			enable_supplier_payables: 0,
		},
		{
			name: "OUT-2",
			outlet_name: "Outlet Cabang",
			is_training: 0,
			enable_inventory: 0,
			enable_production_bom: 0,
			enable_supplier_payables: 0,
		},
	],
	activeOutlet = null,
	activeShift = null,
	outletOpenShift = null,
	readiness = null,
} = {}) {
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: "staff@example.com",
			full_name: "Siti Rahma",
			email: "staff@example.com",
			role_profile: roleProfile,
			role_level: roleLevel,
			all_outlets: isGlobalAdmin,
			is_global_admin: isGlobalAdmin,
			allow_desk_access: allowDeskAccess,
			...(capabilities ? { capabilities } : {}),
		},
		outlets,
		active_outlet: activeOutlet ?? outlets[0],
		active_shift: activeShift,
		outlet_open_shift: outletOpenShift,
		readiness,
		branding: { app_name: "ROPI POS 2", app_logo: null },
		csrf_token: "csrf-dash-1",
	})
	return auth
}

describe("DashboardPage (Beranda /) & MoreSettingsPage (Lainnya /more)", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("DashboardPage distills UI for Cashier: outlet title (no greeting/duplicate switcher), merged Sales+Orders, hidden Expenses, conditional Drafts banner, and shared shift dialog trigger", async () => {
		const auth = seedAuth({
			roleLevel: "POS 2 Cashier",
			roleProfile: "Cashier",
			allowDeskAccess: false,
		})

		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.auth.get_dashboard_summary") {
				return jsonResponse({
					message: {
						outlet: "OUT-1",
						today: "2026-12-28",
						server_now: "2026-12-28 10:15:00",
						readiness: {
							outlet: "OUT-1",
							ready: false,
							next_step: "products",
							checks: [
								{ key: "payment_method", label: "Metode pembayaran aktif tersedia", done: true, action: "/catalog/payments" },
								{ key: "products", label: "Minimal 1 produk aktif tampil di Kasir", done: false, action: "/catalog/products" },
								{ key: "pricing", label: "Produk memiliki harga jual", done: false, action: "/catalog/products" },
							],
						},
						active_shift: null,
						outlet_open_shift: null,
						kpis: {
							today_sales: 245000,
							today_orders: 12,
							today_expenses: 30000,
							pending_drafts: 2,
						},
						low_stock_products: [
							{ name: "PROD-1", product_name: "Roti Coklat", sku: "RC-01", current_stock: 2, unit_name: "pcs", price: 15000 },
						],
						recent_orders: [
							{
								name: "DRF-001",
								order_no: "DRF-001",
								status: "Draft",
								order_datetime: "2026-12-28 10:05:00",
								customer_name: "",
								table_label: "Meja 4",
								payment_method_name: "",
								grand_total: 45000,
							},
						],
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const router = createAppRouter(createMemoryHistory())
		await router.push("/")
		await router.isReady()

		const wrapper = mount(DashboardPage, {
			global: {
				plugins: [router],
				stubs: { Teleport: true },
			},
		})
		await flushPromises()

		// Outlet title replaces greeting slop; duplicate outlet dropdown removed.
		expect(wrapper.find(".dash-title").text()).toBe("Outlet Utama")
		expect(wrapper.text()).not.toContain("Halo, Siti")
		expect(wrapper.find("[data-dashboard-outlet-switcher]").exists()).toBe(false)

		expect(wrapper.find("[data-dashboard-open-cashier]").attributes("href")).toBe("/cashier")
		expect(wrapper.find("[data-readiness-card]").exists()).toBe(true)

		// Sales and transaction count are unified; Expenses & Profit hidden for Cashier without capability.
		expect(wrapper.find("[data-kpi-sales]").text()).toContain("Rp 245.000")
		expect(wrapper.find("[data-kpi-orders]").text()).toContain("12 transaksi lunas")
		expect(wrapper.find("[data-kpi-expenses]").exists()).toBe(false)
		expect(wrapper.find("[data-kpi-gross-profit]").exists()).toBe(false)
		expect(wrapper.find("[data-kpi-net-profit]").exists()).toBe(false)
		expect(wrapper.find("[data-kpi-drafts]").text()).toContain("2 draf tertunda")
		expect(wrapper.find('[data-low-stock-product="PROD-1"]').text()).toContain("Roti Coklat")

		// Shift button triggers the centralized auth.shiftDialog seam (no duplicate ShiftActionDialogs).
		await wrapper.find("[data-dashboard-start-shift]").trigger("click")
		expect(auth.shiftDialog.open).toBe(true)
		expect(auth.shiftDialog.mode).toBe("open")

		// Clicking a Draft order in Beranda jumps straight to /cashier?draft=<name>.
		await wrapper.find('[data-recent-order="DRF-001"]').trigger("click")
		await vi.waitFor(() => {
			expect(router.currentRoute.value.fullPath).toBe("/cashier?draft=DRF-001")
		})
	})

	test("DashboardPage shows 4 KPI cards (Sales, Expenses, Gross & Net Profit) and collapsible Setup Outlet bar for Admin Outlet", async () => {
		seedAuth({
			roleLevel: "POS 2 Outlet Admin",
			roleProfile: "Admin Outlet",
			allowDeskAccess: true,
		})

		fetch.mockResolvedValueOnce(
			jsonResponse({
				message: {
					outlet: "OUT-1",
					today: "2026-12-28",
					server_now: "2026-12-28 10:15:00",
					readiness: {
						outlet: "OUT-1",
						ready: true,
						completed_count: 4,
						total_count: 6,
						required_completed: 3,
						required_total: 3,
						checks: [
							{ key: "payment_method", label: "Metode pembayaran aktif tersedia", done: true, required: true, action: "/catalog/payments" },
							{ key: "products", label: "Minimal 1 produk aktif tampil di Kasir", done: true, required: true, action: "/catalog/products" },
							{ key: "pricing", label: "Produk memiliki harga jual", done: true, required: true, action: "/catalog/products" },
							{ key: "taxonomy", label: "Kategori & satuan produk tersedia", done: true, required: false, action: "/catalog/taxonomy" },
							{ key: "outlet_profile", label: "Profil & informasi struk outlet terisi", done: false, required: false, action: "/outlets" },
							{ key: "team_access", label: "Akun kasir / tim outlet sudah ditugaskan", done: false, required: false, action: "/users" },
						],
					},
					active_shift: null,
					outlet_open_shift: null,
					kpis: {
						today_sales: 1250000,
						today_orders: 45,
						today_expenses: 85000,
						today_hpp: 500000,
						today_gross_profit: 750000,
						today_net_profit: 665000,
						gross_margin_pct: 60,
						net_margin_pct: 53.2,
						pending_drafts: 0,
					},
					low_stock_products: [],
					recent_orders: [],
				},
			}),
		)

		const router = createAppRouter(createMemoryHistory())
		await router.push("/")
		await router.isReady()

		const wrapper = mount(DashboardPage, {
			global: { plugins: [router] },
		})
		await flushPromises()

		expect(wrapper.find("[data-kpi-sales]").text()).toContain("Rp 1.250.000")
		expect(wrapper.find("[data-kpi-expenses]").text()).toContain("Rp 85.000")
		expect(wrapper.find("[data-kpi-gross-profit]").text()).toContain("Rp 750.000")
		expect(wrapper.find("[data-kpi-gross-profit]").text()).toContain("60%")
		expect(wrapper.find("[data-kpi-net-profit]").text()).toContain("Rp 665.000")
		expect(wrapper.find("[data-kpi-net-profit]").text()).toContain("53,2%")
		expect(wrapper.find("[data-kpi-drafts]").exists()).toBe(false)
		expect(wrapper.find("[data-dashboard-low-stock]").exists()).toBe(false)
		expect(wrapper.find("[data-recent-orders-empty]").text()).toContain(
			"Belum ada transaksi hari ini",
		)

		// Setup card collapses to compact bar when required items are done, and expands on click.
		expect(wrapper.find("[data-readiness-card]").exists()).toBe(true)
		expect(wrapper.find("[data-readiness-progress]").text()).toContain("4/6 selesai")
		expect(wrapper.find('[data-readiness-check="outlet_profile"]').exists()).toBe(false)
		await wrapper.find("[data-readiness-toggle]").trigger("click")
		expect(wrapper.find('[data-readiness-check="outlet_profile"]').exists()).toBe(true)
	})

	test("MoreSettingsPage dynamically filters items by custom role capabilities and gates Frappe Desk Admin card by allowDeskAccess", async () => {
		seedAuth({
			roleLevel: "POS 2 Manager",
			roleProfile: "Staff Gudang",
			allowDeskAccess: false,
			capabilities: {
				can_sell: false,
				can_join_shift: false,
				can_view_hpp: false,
				can_manage_catalog: false,
				can_manage_inventory: true,
				can_manage_purchasing: false,
				can_manage_expenses: false,
				can_view_reports: false,
				can_manage_outlet_settings: false,
				can_manage_outlet_users: false,
				can_manage_global_admin: false,
			},
		})
		const router = createAppRouter(createMemoryHistory())
		await router.push("/more")
		await router.isReady()

		const gudangWrapper = mount(MoreSettingsPage, {
			global: { plugins: [router] },
		})
		await flushPromises()

		expect(gudangWrapper.find("[data-desk-admin-card]").exists()).toBe(false)
		expect(gudangWrapper.find("[data-more-search]").exists()).toBe(false)
		expect(gudangWrapper.find("[data-more-account]").text()).toContain("Siti Rahma")
		expect(gudangWrapper.find('[data-more-link="/inventory/in"]').exists()).toBe(true)
		expect(gudangWrapper.find('[data-more-link="/inventory/opname"]').exists()).toBe(true)
		expect(gudangWrapper.find('[data-more-link="/printer"]').exists()).toBe(true)
		expect(gudangWrapper.find('[data-more-link="/cashier"]').exists()).toBe(false)
		expect(gudangWrapper.find('[data-more-link="/transactions"]').exists()).toBe(false)
		expect(gudangWrapper.find('[data-more-link="/catalog/products"]').exists()).toBe(false)
		expect(gudangWrapper.find('[data-more-link="/finance/expenses"]').exists()).toBe(false)
		expect(gudangWrapper.find('[data-more-link="/users"]').exists()).toBe(false)
		gudangWrapper.unmount()

		seedAuth({
			roleLevel: "POS 2 Outlet Admin",
			roleProfile: "Admin Outlet",
			allowDeskAccess: true,
			isGlobalAdmin: false,
			capabilities: {
				can_sell: true,
				can_join_shift: true,
				can_view_hpp: true,
				can_manage_catalog: true,
				can_manage_inventory: true,
				can_manage_purchasing: true,
				can_manage_expenses: true,
				can_view_reports: true,
				can_manage_outlet_settings: true,
				can_manage_outlet_users: true,
				can_manage_global_admin: false,
			},
		})

		const adminOutletWrapper = mount(MoreSettingsPage, {
			global: { plugins: [router] },
		})
		await flushPromises()

		const deskCard = adminOutletWrapper.find("[data-desk-admin-card]")
		expect(deskCard.exists()).toBe(true)
		expect(adminOutletWrapper.find("[data-open-frappe-desk]").attributes("href")).toBe(
			"/desk/ropi-pos-2",
		)
		expect(adminOutletWrapper.find('[data-more-link="/outlets"]').exists()).toBe(true)
		expect(adminOutletWrapper.find('[data-more-link="/users"]').exists()).toBe(true)
		expect(adminOutletWrapper.find('[data-more-link="/settings"]').exists()).toBe(false)
		expect(adminOutletWrapper.find('[data-more-link="/inventory/production"]').exists()).toBe(false)
		// Bottom-nav primary items are excluded from Lainnya to avoid duplicate navigation.
		expect(adminOutletWrapper.find('[data-more-link="/cashier"]').exists()).toBe(false)
		expect(adminOutletWrapper.find('[data-more-link="/transactions"]').exists()).toBe(false)
		expect(adminOutletWrapper.find('[data-more-link="/catalog/products"]').exists()).toBe(false)

		// Quick search appears when >= 8 items exist and filters sections live.
		const searchInput = adminOutletWrapper.find("[data-more-search]")
		expect(searchInput.exists()).toBe(true)
		await searchInput.setValue("Opname")
		expect(adminOutletWrapper.find('[data-more-link="/inventory/opname"]').exists()).toBe(true)
		expect(adminOutletWrapper.find('[data-more-link="/users"]').exists()).toBe(false)
	})
})
