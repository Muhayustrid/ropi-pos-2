import { createRouter, createWebHistory } from "vue-router"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"
import { getCapacitorPlugin, getNativeOrigin, isNativeAndroid } from "@/utils/native/nativeApp"

export const ROLE_CASHIER = "POS 2 Cashier"
export const ROLE_MANAGER = "POS 2 Manager"
export const ROLE_OUTLET_ADMIN = "POS 2 Outlet Admin"
export const ROLE_ADMIN = "POS 2 Admin"

const ALL_ROLES = [ROLE_CASHIER, ROLE_MANAGER, ROLE_OUTLET_ADMIN, ROLE_ADMIN]
const MANAGER_ADMIN = [ROLE_MANAGER, ROLE_OUTLET_ADMIN, ROLE_ADMIN]
const OUTLET_AND_GLOBAL_ADMIN = [ROLE_OUTLET_ADMIN, ROLE_ADMIN]
const ADMIN_ONLY = [ROLE_ADMIN]

const LoginPage = () => import("@/pages/LoginPage.vue")
const DashboardPage = () => import("@/pages/DashboardPage.vue")
const CashierPage = () => import("@/pages/CashierPage.vue")
const MoreSettingsPage = () => import("@/pages/MoreSettingsPage.vue")
const TransactionsPage = () => import("@/pages/TransactionsPage.vue")
const CatalogProductsPage = () => import("@/pages/CatalogProductsPage.vue")
const CatalogPriceListsPage = () => import("@/pages/CatalogPriceListsPage.vue")
const CatalogTaxonomyPage = () => import("@/pages/CatalogTaxonomyPage.vue")
const CatalogPackagesPage = () => import("@/pages/CatalogPackagesPage.vue")
const CatalogPaymentsPage = () => import("@/pages/CatalogPaymentsPage.vue")
const PromotionsPage = () => import("@/pages/PromotionsPage.vue")
const InventoryStockPage = () => import("@/pages/InventoryStockPage.vue")
const StockInPage = () => import("@/pages/StockInPage.vue")
const StockOutPage = () => import("@/pages/StockOutPage.vue")
const StockOpnamePage = () => import("@/pages/StockOpnamePage.vue")
const StockReportPage = () => import("@/pages/StockReportPage.vue")
const InventoryProductionPage = () => import("@/pages/InventoryProductionPage.vue")
const InventoryLedgerPage = () => import("@/pages/InventoryLedgerPage.vue")
const InventoryEntriesPage = () => import("@/pages/InventoryEntriesPage.vue")
const PurchasingOrdersPage = () => import("@/pages/PurchasingOrdersPage.vue")
const PurchasingReceiptsPage = () => import("@/pages/PurchasingReceiptsPage.vue")
const PurchasingPayablesPage = () => import("@/pages/PurchasingPayablesPage.vue")
const PurchasingSuppliersPage = () => import("@/pages/PurchasingSuppliersPage.vue")
const FinanceExpensesPage = () => import("@/pages/FinanceExpensesPage.vue")
const OutletsPage = () => import("@/pages/OutletsPage.vue")
const ReportsSalesPage = () => import("@/pages/ReportsSalesPage.vue")
const ReportsProfitLossPage = () => import("@/pages/ReportsProfitLossPage.vue")
const ReportsStockPage = () => import("@/pages/ReportsStockPage.vue")
const ReportsShiftsPage = () => import("@/pages/ReportsShiftsPage.vue")
const UsersPage = () => import("@/pages/UsersPage.vue")
const SettingsPage = () => import("@/pages/SettingsPage.vue")

export const appRoutes = [
	{
		path: "/login",
		name: "Login",
		component: LoginPage,
		meta: { public: true, title: "Masuk", group: "PUBLIK" },
	},
	{
		path: "/",
		name: "Dashboard",
		component: DashboardPage,
		meta: { roles: ALL_ROLES, title: "Beranda", group: "TRANSAKSI" },
	},
	{
		path: "/cashier",
		name: "Cashier",
		component: CashierPage,
		meta: {
			roles: ALL_ROLES,
			capability: "can_sell",
			title: "Kasir",
			group: "TRANSAKSI",
		},
	},
	{
		path: "/more",
		name: "MoreSettings",
		component: MoreSettingsPage,
		meta: {
			roles: ALL_ROLES,
			title: "Lainnya",
			group: "LAINNYA",
		},
	},
	{
		path: "/transactions",
		name: "Transactions",
		component: TransactionsPage,
		meta: {
			roles: ALL_ROLES,
			anyCapability: ["can_sell", "can_view_reports"],
			title: "Manajemen Penjualan",
			group: "TRANSAKSI",
			parent: "Penjualan",
		},
	},
	{
		path: "/promotions",
		name: "Promotions",
		component: PromotionsPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_catalog",
			title: "Promosi",
			group: "TRANSAKSI",
			parent: "Penjualan",
		},
	},
	{
		path: "/daily-stock",
		name: "DailyStock",
		redirect: "/catalog/products",
	},
	{
		path: "/inventory/in",
		name: "StockIn",
		component: StockInPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_inventory",
			title: "Stok Masuk",
			group: "MANAJEMEN",
			parent: "Manajemen Stok",
		},
	},
	{
		path: "/inventory/out",
		name: "StockOut",
		component: StockOutPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_inventory",
			title: "Stok Keluar",
			group: "MANAJEMEN",
			parent: "Manajemen Stok",
		},
	},
	{
		path: "/inventory/opname",
		name: "StockOpname",
		component: StockOpnamePage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_inventory",
			title: "Stock Opname",
			group: "MANAJEMEN",
			parent: "Manajemen Stok",
		},
	},
	{
		path: "/inventory/report",
		name: "StockReport",
		component: StockReportPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_inventory",
			title: "Laporan Stok",
			group: "MANAJEMEN",
			parent: "Manajemen Stok",
		},
	},
	{
		path: "/inventory/stock",
		name: "InventoryStock",
		component: InventoryStockPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_inventory",
			title: "Saldo Stok",
			group: "MANAJEMEN",
			parent: "Manajemen Stok",
			requiresInventory: true,
		},
	},
	{
		path: "/inventory/production",
		name: "InventoryProduction",
		component: InventoryProductionPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_inventory",
			title: "Masak / Produksi",
			group: "MANAJEMEN",
			parent: "Manajemen Stok",
			requiresProductionBom: true,
		},
	},
	{
		path: "/inventory/ledger",
		name: "InventoryLedger",
		component: InventoryLedgerPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_inventory",
			title: "Stock Ledger",
			group: "MANAJEMEN",
			parent: "Manajemen Stok",
			requiresInventory: true,
		},
	},
	{
		path: "/inventory/entries",
		name: "InventoryEntries",
		component: InventoryEntriesPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_inventory",
			title: "Stock Entry",
			group: "MANAJEMEN",
			parent: "Manajemen Stok",
			requiresInventory: true,
		},
	},
	{
		path: "/purchasing/orders",
		name: "PurchasingOrders",
		component: PurchasingOrdersPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_purchasing",
			title: "Purchase Order",
			group: "MANAJEMEN",
			parent: "Belanja",
		},
	},
	{
		path: "/purchasing/receipts",
		name: "PurchasingReceipts",
		component: PurchasingReceiptsPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_purchasing",
			title: "Purchase Receipt",
			group: "MANAJEMEN",
			parent: "Belanja",
			requiresInventory: true,
		},
	},
	{
		path: "/purchasing/payables",
		name: "PurchasingPayables",
		component: PurchasingPayablesPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_purchasing",
			title: "Tagihan & Pembayaran",
			group: "MANAJEMEN",
			parent: "Belanja",
			requiresSupplierPayables: true,
		},
	},
	{
		path: "/finance/expenses",
		name: "FinanceExpenses",
		component: FinanceExpensesPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_expenses",
			title: "Pengeluaran",
			group: "MANAJEMEN",
			parent: "Belanja",
		},
	},
	{
		path: "/reports/sales",
		name: "ReportsSales",
		component: ReportsSalesPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_view_reports",
			title: "Laporan Penjualan",
			group: "MANAJEMEN",
			parent: "Laporan",
		},
	},
	{
		path: "/reports/profit-loss",
		name: "ReportsProfitLoss",
		component: ReportsProfitLossPage,
		meta: {
			roles: MANAGER_ADMIN,
			allCapabilities: ["can_view_reports", "can_view_hpp"],
			title: "Laba Rugi",
			group: "MANAJEMEN",
			parent: "Laporan",
		},
	},
	{
		path: "/reports/stock",
		name: "ReportsStock",
		component: ReportsStockPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_view_reports",
			title: "Prediksi Stok",
			group: "MANAJEMEN",
			parent: "Laporan",
			requiresInventory: true,
		},
	},
	{
		path: "/reports/shifts",
		name: "ReportsShifts",
		component: ReportsShiftsPage,
		meta: {
			roles: MANAGER_ADMIN,
			anyCapability: ["can_view_reports", "can_join_shift"],
			title: "Riwayat Shift",
			group: "MANAJEMEN",
			parent: "Laporan",
		},
	},
	{
		path: "/catalog/products",
		name: "CatalogProducts",
		component: CatalogProductsPage,
		meta: {
			roles: ALL_ROLES,
			anyCapability: ["can_sell", "can_manage_catalog", "can_manage_inventory"],
			title: "Produk",
			group: "MANAJEMEN",
			parent: "Katalog",
		},
	},
	{
		path: "/catalog/price-lists",
		name: "CatalogPriceLists",
		component: CatalogPriceListsPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_catalog",
			title: "Daftar Harga Jual",
			group: "MANAJEMEN",
			parent: "Katalog",
		},
	},
	{
		path: "/catalog/taxonomy",
		name: "CatalogTaxonomy",
		component: CatalogTaxonomyPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_catalog",
			title: "Kategori & Satuan",
			group: "MANAJEMEN",
			parent: "Katalog",
		},
	},
	{
		path: "/catalog/packages",
		name: "CatalogPackages",
		component: CatalogPackagesPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_catalog",
			title: "Paket / Combo",
			group: "MANAJEMEN",
			parent: "Katalog",
		},
	},
	{
		path: "/catalog/payments",
		name: "CatalogPayments",
		component: CatalogPaymentsPage,
		meta: {
			roles: MANAGER_ADMIN,
			capability: "can_manage_catalog",
			title: "Metode Pembayaran",
			group: "MANAJEMEN",
			parent: "Katalog",
		},
	},
	{
		path: "/printer",
		name: "PrinterSettings",
		component: SettingsPage,
		props: { mode: "device" },
		meta: {
			roles: ALL_ROLES,
			title: "Printer & Perangkat",
			group: "MANAJEMEN",
		},
	},
	{
		path: "/outlets",
		name: "Outlets",
		component: OutletsPage,
		meta: {
			roles: OUTLET_AND_GLOBAL_ADMIN,
			capability: "can_manage_outlet_settings",
			title: "Outlet, HQ & Training",
			group: "MANAJEMEN",
			parent: "Admin",
		},
	},
	{
		path: "/users",
		name: "Users",
		component: UsersPage,
		meta: {
			roles: OUTLET_AND_GLOBAL_ADMIN,
			capability: "can_manage_outlet_users",
			title: "Pengguna",
			group: "MANAJEMEN",
			parent: "Admin",
		},
	},
	{
		path: "/purchasing/suppliers",
		name: "PurchasingSuppliers",
		component: PurchasingSuppliersPage,
		meta: {
			roles: OUTLET_AND_GLOBAL_ADMIN,
			capability: "can_manage_outlet_settings",
			title: "Supplier",
			group: "MANAJEMEN",
			parent: "Admin",
		},
	},
	{
		path: "/settings",
		name: "Settings",
		component: SettingsPage,
		props: { mode: "admin" },
		meta: {
			roles: ADMIN_ONLY,
			capability: "can_manage_global_admin",
			title: "Pengaturan",
			group: "MANAJEMEN",
			parent: "Admin",
		},
	},
	{
		path: "/:pathMatch(.*)*",
		redirect: "/",
	},
]

export function createAppRouter(history = createWebHistory("/ropi-pos-2")) {
	const router = createRouter({
		history,
		routes: appRoutes,
		scrollBehavior(_to, _from, savedPosition) {
			if (typeof document === "undefined") {
				return undefined
			}
			const top = savedPosition?.top || 0
			const left = savedPosition?.left || 0
			if (document.documentElement) {
				document.documentElement.scrollTop = top
				document.documentElement.scrollLeft = left
			}
			if (document.body) {
				document.body.scrollTop = top
				document.body.scrollLeft = left
			}
			return undefined
		},
	})

	router.beforeEach(async (to) => {
		const auth = useAuthStore()

		if (to.name === "Login") {
			if (!auth.initialized && isBootAuthenticated()) {
				try {
					await auth.loadContext()
				} catch (error) {
					auth.contextError = error?.message || t("context.loadFailed")
				}
			}
			if (auth.user) {
				return sanitizeRedirect(to.query["redirect-to"]) || "/"
			}
			return true
		}

		if (!auth.initialized) {
			if (isBootGuest()) {
				auth.clearSession()
			} else if (await isNativeOriginUnset()) {
				// First launch in the Android APK has no server URL yet; open Login cleanly.
				auth.clearSession()
			} else {
				try {
					await auth.loadContext()
				} catch (error) {
					auth.contextError = error?.message || t("context.loadFailed")
					return true
				}
			}
		}

		if (auth.contextError && !auth.user) {
			return true
		}

		if (!auth.user) {
			return {
				name: "Login",
				query: { "redirect-to": to.fullPath },
			}
		}

		if (!auth.canAccessRoute(to.meta)) {
			return to.path === "/" ? true : "/"
		}

		if (to.meta?.requiresInventory && !auth.isInventoryEnabled) {
			return to.path === "/" ? true : "/"
		}

		if (to.meta?.requiresProductionBom && !auth.isProductionBomEnabled) {
			return to.path === "/" ? true : "/"
		}

		if (to.meta?.requiresSupplierPayables && !auth.isSupplierPayablesEnabled) {
			return to.path === "/" ? true : "/"
		}

		return true
	})

	return router
}

export function sanitizeRedirect(rawRedirect, base = "/ropi-pos-2") {
	if (typeof rawRedirect !== "string") {
		return null
	}
	let candidate = rawRedirect.trim()
	if (!candidate || !candidate.startsWith("/") || candidate.startsWith("//")) {
		return null
	}
	if (candidate.includes("\\") || hasControlChars(candidate)) {
		return null
	}
	try {
		const parsed = new URL(candidate, "http://local.invalid")
		if (parsed.origin !== "http://local.invalid") {
			return null
		}
		candidate = stripBasePrefix(
			`${parsed.pathname}${parsed.search}${parsed.hash}`,
			base,
		)
	} catch {
		return null
	}
	if (!candidate.startsWith("/") || candidate.startsWith("//")) {
		return null
	}
	if (/^\/login(?:[/?#]|$)/.test(candidate)) {
		return null
	}
	return candidate
}

function stripBasePrefix(pathValue, base) {
	const normalizedBase = base.replace(/\/+$/, "")
	if (!normalizedBase || normalizedBase === "/") {
		return pathValue
	}
	if (pathValue === normalizedBase) {
		return "/"
	}
	if (pathValue.startsWith(`${normalizedBase}/`)) {
		return pathValue.slice(normalizedBase.length) || "/"
	}
	if (pathValue.startsWith(`${normalizedBase}?`)) {
		return `/${pathValue.slice(normalizedBase.length)}`
	}
	return pathValue
}

function hasControlChars(value) {
	for (let i = 0; i < value.length; i += 1) {
		if (value.charCodeAt(i) < 32) {
			return true
		}
	}
	return false
}

function isBootAuthenticated() {
	const bootUser = typeof window !== "undefined" ? window.boot?.user : null
	return Boolean(bootUser && bootUser !== "Guest")
}

function isBootGuest() {
	return typeof window !== "undefined" && window.boot?.user === "Guest"
}

async function isNativeOriginUnset() {
	if (!isNativeAndroid()) {
		return false
	}
	const connection = getCapacitorPlugin("FrappeConnection")
	if (!connection || typeof connection.getOrigin !== "function") {
		return false
	}
	const origin = await getNativeOrigin()
	return !origin
}
