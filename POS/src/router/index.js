import { createRouter, createWebHistory } from "vue-router"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"

export const ROLE_CASHIER = "POS 2 Cashier"
export const ROLE_MANAGER = "POS 2 Manager"
export const ROLE_ADMIN = "POS 2 Admin"

const ALL_ROLES = [ROLE_CASHIER, ROLE_MANAGER, ROLE_ADMIN]
const MANAGER_ADMIN = [ROLE_MANAGER, ROLE_ADMIN]
const ADMIN_ONLY = [ROLE_ADMIN]

const LoginPage = () => import("@/pages/LoginPage.vue")
const CashierPage = () => import("@/pages/CashierPage.vue")
const TransactionsPage = () => import("@/pages/TransactionsPage.vue")
const CatalogProductsPage = () => import("@/pages/CatalogProductsPage.vue")
const CatalogTaxonomyPage = () => import("@/pages/CatalogTaxonomyPage.vue")
const CatalogPackagesPage = () => import("@/pages/CatalogPackagesPage.vue")
const CatalogPaymentsPage = () => import("@/pages/CatalogPaymentsPage.vue")
const PromotionsPage = () => import("@/pages/PromotionsPage.vue")
const CustomersPage = () => import("@/pages/CustomersPage.vue")
const InventoryStockPage = () => import("@/pages/InventoryStockPage.vue")
const InventoryEntriesPage = () => import("@/pages/InventoryEntriesPage.vue")
const PurchasingOrdersPage = () => import("@/pages/PurchasingOrdersPage.vue")
const PurchasingReceiptsPage = () => import("@/pages/PurchasingReceiptsPage.vue")
const PurchasingPayablesPage = () => import("@/pages/PurchasingPayablesPage.vue")
const PurchasingSuppliersPage = () => import("@/pages/PurchasingSuppliersPage.vue")
const FinanceExpensesPage = () => import("@/pages/FinanceExpensesPage.vue")
const OutletsPage = () => import("@/pages/OutletsPage.vue")
const ReportsSalesPage = () => import("@/pages/ReportsSalesPage.vue")
const ReportsStockPage = () => import("@/pages/ReportsStockPage.vue")
const ReportsShiftsPage = () => import("@/pages/ReportsShiftsPage.vue")
const ReportsOutletsPage = () => import("@/pages/ReportsOutletsPage.vue")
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
		name: "Cashier",
		component: CashierPage,
		meta: { roles: ALL_ROLES, title: "Kasir", group: "TRANSAKSI" },
	},
	{
		path: "/transactions",
		name: "Transactions",
		component: TransactionsPage,
		meta: { roles: ALL_ROLES, title: "Riwayat Transaksi", group: "TRANSAKSI" },
	},
	{
		path: "/customers",
		name: "Customers",
		component: CustomersPage,
		meta: { roles: ALL_ROLES, title: "Pelanggan", group: "TRANSAKSI" },
	},
	{
		path: "/inventory/stock",
		name: "InventoryStock",
		component: InventoryStockPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Stok & Ledger",
			group: "STOK & BELANJA",
		},
	},
	{
		path: "/inventory/entries",
		name: "InventoryEntries",
		component: InventoryEntriesPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Stok Masuk/Keluar/Opname",
			group: "STOK & BELANJA",
		},
	},
	{
		path: "/purchasing/orders",
		name: "PurchasingOrders",
		component: PurchasingOrdersPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Purchase Order",
			group: "STOK & BELANJA",
		},
	},
	{
		path: "/purchasing/receipts",
		name: "PurchasingReceipts",
		component: PurchasingReceiptsPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Purchase Receipt",
			group: "STOK & BELANJA",
		},
	},
	{
		path: "/purchasing/payables",
		name: "PurchasingPayables",
		component: PurchasingPayablesPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Tagihan & Pembayaran",
			group: "STOK & BELANJA",
		},
	},
	{
		path: "/purchasing/suppliers",
		name: "PurchasingSuppliers",
		component: PurchasingSuppliersPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Supplier",
			group: "STOK & BELANJA",
		},
	},
	{
		path: "/finance/expenses",
		name: "FinanceExpenses",
		component: FinanceExpensesPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Pengeluaran",
			group: "KEUANGAN & LAPORAN",
		},
	},
	{
		path: "/reports/sales",
		name: "ReportsSales",
		component: ReportsSalesPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Penjualan & Laba Rugi",
			group: "KEUANGAN & LAPORAN",
		},
	},
	{
		path: "/reports/stock",
		name: "ReportsStock",
		component: ReportsStockPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Laporan Stok",
			group: "KEUANGAN & LAPORAN",
		},
	},
	{
		path: "/reports/shifts",
		name: "ReportsShifts",
		component: ReportsShiftsPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Riwayat Shift",
			group: "KEUANGAN & LAPORAN",
		},
	},
	{
		path: "/reports/outlets",
		name: "ReportsOutlets",
		component: ReportsOutletsPage,
		meta: {
			roles: ADMIN_ONLY,
			title: "Lintas Outlet",
			group: "KEUANGAN & LAPORAN",
		},
	},
	{
		path: "/catalog/products",
		name: "CatalogProducts",
		component: CatalogProductsPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Produk, Harga & HPP",
			group: "KATALOG",
		},
	},
	{
		path: "/catalog/taxonomy",
		name: "CatalogTaxonomy",
		component: CatalogTaxonomyPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Kategori & Satuan",
			group: "KATALOG",
		},
	},
	{
		path: "/catalog/packages",
		name: "CatalogPackages",
		component: CatalogPackagesPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Paket / Combo",
			group: "KATALOG",
		},
	},
	{
		path: "/catalog/payments",
		name: "CatalogPayments",
		component: CatalogPaymentsPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Metode Pembayaran",
			group: "KATALOG",
		},
	},
	{
		path: "/promotions",
		name: "Promotions",
		component: PromotionsPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Promo & Kupon",
			group: "KATALOG",
		},
	},
	{
		path: "/outlets",
		name: "Outlets",
		component: OutletsPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Outlet, HQ & Training",
			group: "ADMIN",
		},
	},
	{
		path: "/users",
		name: "Users",
		component: UsersPage,
		meta: {
			roles: MANAGER_ADMIN,
			title: "Pengguna",
			group: "ADMIN",
		},
	},
	{
		path: "/settings",
		name: "Settings",
		component: SettingsPage,
		meta: {
			roles: ALL_ROLES,
			title: "Pengaturan",
			group: "ADMIN",
		},
	},
	{
		path: "/:pathMatch(.*)*",
		redirect: "/",
	},
]

export function createAppRouter(history = createWebHistory("/ropi-pos-2")) {
	const router = createRouter({ history, routes: appRoutes })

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

		if (to.meta?.roles && !auth.canAccess(to.meta.roles)) {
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
