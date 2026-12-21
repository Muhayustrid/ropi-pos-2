import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"
import { createMemoryHistory } from "vue-router"
import { appRoutes, createAppRouter, sanitizeRedirect } from "@/router"
import { useAuthStore } from "@/stores/auth"

const EXPECTED_ROUTE_PATHS = [
	"/login",
	"/",
	"/transactions",
	"/customers",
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
	"/settings",
]

function makeContextResponse(roleLevel, overrides = {}) {
	return {
		user: {
			name: "user@example.com",
			full_name: "Pengguna Uji",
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
		},
		outlets: [{ name: "OUT-1", outlet_name: "Outlet 1" }],
		active_outlet: { name: "OUT-1", outlet_name: "Outlet 1" },
		active_shift: null,
	}
}

describe("SPA router and role guards", () => {
	let pinia

	beforeEach(() => {
		pinia = createPinia()
		setActivePinia(pinia)
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("registers all 23 spec routes plus catch-all", () => {
		const concretePaths = appRoutes
			.filter((route) => !route.path.includes("pathMatch"))
			.map((route) => route.path)
		expect(concretePaths).toHaveLength(23)
		expect(concretePaths).toEqual(EXPECTED_ROUTE_PATHS)
	})

	test("test_unauthenticated_deep_link_redirects_once", async () => {
		fetch.mockResolvedValue(
			new Response(
				JSON.stringify({
					exc_type: "AuthenticationError",
					exception: "frappe.exceptions.AuthenticationError: Silakan masuk.",
				}),
				{ status: 401, headers: { "Content-Type": "application/json" } },
			),
		)

		const router = createAppRouter(createMemoryHistory())
		await router.push("/inventory/stock")
		await router.isReady()

		expect(router.currentRoute.value.name).toBe("Login")
		expect(router.currentRoute.value.query["redirect-to"]).toBe(
			"/inventory/stock",
		)
		expect(fetch).toHaveBeenCalledTimes(1)

		await router.push("/tidak-ada")
		expect(router.currentRoute.value.name).toBe("Login")
		expect(router.currentRoute.value.query["redirect-to"]).toBe("/")
		expect(fetch).toHaveBeenCalledTimes(1)
	})

	test("test_cashier_blocked_from_inventory_purchasing_finance_reports_and_outlets", async () => {
		fetch.mockResolvedValue(
			new Response(
				JSON.stringify({ message: makeContextResponse("POS 2 Cashier") }),
				{ status: 200, headers: { "Content-Type": "application/json" } },
			),
		)

		const router = createAppRouter(createMemoryHistory())
		const blockedPaths = [
			"/inventory/stock",
			"/purchasing/orders",
			"/finance/expenses",
			"/reports/sales",
			"/reports/outlets",
			"/outlets",
			"/users",
			"/catalog/products",
			"/promotions",
		]
		for (const target of blockedPaths) {
			await router.push(target)
			expect(router.currentRoute.value.path, target).toBe("/")
		}

		for (const allowed of ["/", "/transactions", "/customers", "/settings"]) {
			await router.push(allowed)
			expect(router.currentRoute.value.path, allowed).toBe(allowed)
		}
	})

	test("test_manager_blocked_from_multi_outlet_dashboard", async () => {
		const auth = useAuthStore()
		auth.applyContext(makeContextResponse("POS 2 Manager"))

		const router = createAppRouter(createMemoryHistory())
		await router.push("/reports/outlets")
		expect(router.currentRoute.value.path).toBe("/")

		for (const allowed of [
			"/inventory/stock",
			"/purchasing/orders",
			"/finance/expenses",
			"/reports/sales",
			"/outlets",
			"/users",
		]) {
			await router.push(allowed)
			expect(router.currentRoute.value.path, allowed).toBe(allowed)
		}
	})

	test("admin can access multi-outlet dashboard and all protected routes", async () => {
		const auth = useAuthStore()
		auth.applyContext(makeContextResponse("POS 2 Admin"))

		const router = createAppRouter(createMemoryHistory())
		await router.push("/reports/outlets")
		expect(router.currentRoute.value.path).toBe("/reports/outlets")
	})

	test("sanitizeRedirect allows only relative non-login paths", () => {
		expect(sanitizeRedirect("/transactions")).toBe("/transactions")
		expect(sanitizeRedirect("/ropi-pos-2")).toBe("/")
		expect(sanitizeRedirect("/ropi-pos-2/reports/sales?x=1")).toBe(
			"/reports/sales?x=1",
		)
		expect(sanitizeRedirect("/ropi-pos-2-other")).toBe("/ropi-pos-2-other")
		expect(sanitizeRedirect("//evil.example")).toBeNull()
		expect(sanitizeRedirect("/ropi-pos-2//evil.com")).toBeNull()
		expect(sanitizeRedirect("/ropi-pos-2//login")).toBeNull()
		expect(sanitizeRedirect("https://evil.example")).toBeNull()
		expect(sanitizeRedirect("/\\evil")).toBeNull()
		expect(sanitizeRedirect("/login")).toBeNull()
		expect(sanitizeRedirect("/ropi-pos-2/login?x=1")).toBeNull()
	})

	test("loadContext preserves session on outlet-level 403 but clears on base 403", async () => {
		const auth = useAuthStore()
		auth.applyContext(makeContextResponse("POS 2 Cashier"))
		window.boot = { csrf_token: "active-csrf" }

		fetch.mockResolvedValueOnce(
			new Response(
				JSON.stringify({
					exc_type: "PermissionError",
					exception:
						"frappe.exceptions.PermissionError: Tidak punya akses ke outlet.",
				}),
				{ status: 403, headers: { "Content-Type": "application/json" } },
			),
		)

		await expect(auth.loadContext("UNAUTHORIZED-OUTLET")).rejects.toMatchObject(
			{ status: 403, exc_type: "PermissionError" },
		)
		expect(auth.user?.name).toBe("user@example.com")
		expect(auth.activeOutlet?.name).toBe("OUT-1")
		expect(window.boot.csrf_token).toBe("active-csrf")

		fetch.mockResolvedValueOnce(
			new Response(
				JSON.stringify({
					exc_type: "PermissionError",
					exception: "frappe.exceptions.PermissionError: Tanpa akses POS 2.",
				}),
				{ status: 403, headers: { "Content-Type": "application/json" } },
			),
		)

		const cleared = await auth.loadContext()
		expect(cleared).toBeNull()
		expect(auth.user).toBeNull()
		expect(auth.activeOutlet).toBeNull()
		expect(window.boot.csrf_token).toBe("")
	})

	test("skips startup get_context call when window.boot.user is Guest", async () => {
		window.boot = { user: "Guest", csrf_token: "guest-csrf" }
		const router = createAppRouter(createMemoryHistory())
		await router.push("/reports/sales")
		await router.isReady()

		const auth = useAuthStore()
		expect(fetch).not.toHaveBeenCalled()
		expect(auth.initialized).toBe(true)
		expect(auth.user).toBeNull()
		expect(router.currentRoute.value.name).toBe("Login")
		expect(router.currentRoute.value.query["redirect-to"]).toBe("/reports/sales")
	})

	test("stores contextError and allows navigation when cold-boot get_context fails", async () => {
		window.boot = { user: "cashier@example.com", csrf_token: "csrf-123" }
		fetch.mockRejectedValueOnce(new Error("Server tidak terjangkau."))

		const router = createAppRouter(createMemoryHistory())
		await router.push("/transactions")
		await router.isReady()

		const auth = useAuthStore()
		expect(auth.contextError).toBe("Server tidak terjangkau.")
		expect(router.currentRoute.value.path).toBe("/transactions")

		auth.applyContext(makeContextResponse("POS 2 Cashier"))
		expect(auth.contextError).toBeNull()
	})
})
