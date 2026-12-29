import fs from "node:fs"
import path from "node:path"
import { fileURLToPath } from "node:url"
import { describe, expect, test } from "vitest"
import {
	ROLE_ADMIN,
	ROLE_CASHIER,
	ROLE_MANAGER,
	ROLE_OUTLET_ADMIN,
	appRoutes,
} from "@/router"
import { isPlainObject } from "@/utils/inventoryHelpers"

const SRC_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..")

const VALID_ROLES = new Set([ROLE_CASHIER, ROLE_MANAGER, ROLE_OUTLET_ADMIN, ROLE_ADMIN])

const INVENTORY_ONLY_PATHS = [
	"/inventory/stock",
	"/inventory/ledger",
	"/inventory/entries",
	"/purchasing/receipts",
	"/reports/stock",
]
const UNIFIED_INVENTORY_PATHS = [
	"/inventory/in",
	"/inventory/out",
	"/inventory/opname",
	"/inventory/report",
]

describe("SPA router and mode-gating invariants", () => {
	test("every route has a unique path and name and avoids PlaceholderPage", () => {
		const paths = new Set()
		const names = new Set()
		for (const route of appRoutes) {
			expect(paths.has(route.path), `duplicate path: ${route.path}`).toBe(false)
			expect(names.has(route.name), `duplicate name: ${route.name}`).toBe(false)
			paths.add(route.path)
			names.add(route.name)
			expect(String(route.component || "")).not.toContain("PlaceholderPage")
		}
	})

	test("every non-public route declares explicit valid POS 2 roles", () => {
		for (const route of appRoutes) {
			if (route.meta?.public || route.redirect) {
				continue
			}
			expect(Array.isArray(route.meta?.roles), `missing roles on ${route.path}`).toBe(true)
			expect(route.meta.roles.length, `empty roles on ${route.path}`).toBeGreaterThan(0)
			for (const role of route.meta.roles) {
				expect(VALID_ROLES.has(role), `invalid role ${role} on ${route.path}`).toBe(true)
			}
		}
	})

	test("inventory routes enforce unified access and optional BOM/payables toggles", () => {
		const byPath = new Map(appRoutes.map((route) => [route.path, route]))
		for (const path of UNIFIED_INVENTORY_PATHS) {
			const route = byPath.get(path)
			expect(route, `missing unified route ${path}`).toBeDefined()
			expect(route.meta?.requiresInventory, `${path} must stay available without legacy flag`).toBeFalsy()
		}
		for (const path of INVENTORY_ONLY_PATHS) {
			const route = byPath.get(path)
			expect(route, `missing route ${path}`).toBeDefined()
			expect(route.meta?.requiresInventory, `${path} must set requiresInventory: true`).toBe(true)
		}
		expect(byPath.get("/inventory/production")?.meta?.requiresProductionBom).toBe(true)
		expect(byPath.get("/purchasing/payables")?.meta?.requiresSupplierPayables).toBe(true)
		const dailyStock = byPath.get("/daily-stock")
		expect(dailyStock?.redirect).toBe("/catalog/products")
		const products = byPath.get("/catalog/products")
		expect(products?.meta?.roles).toContain(ROLE_CASHIER)
	})

	test("isPlainObject rejects arrays, null, and primitives while accepting plain API objects", () => {
		expect(isPlainObject({ count: 1 })).toBe(true)
		expect(isPlainObject({})).toBe(true)
		expect(isPlainObject([])).toBe(false)
		expect(isPlainObject([1, 2])).toBe(false)
		expect(isPlainObject(null)).toBe(false)
		expect(isPlainObject(undefined)).toBe(false)
		expect(isPlainObject("text")).toBe(false)
		expect(isPlainObject(42)).toBe(false)
	})

	test("global card surface rules keep .panel-card and .data-table distinct from page canvas", () => {
		const motionCss = fs.readFileSync(path.join(SRC_ROOT, "styles/pos2-motion.css"), "utf8")
		const appCss = fs.readFileSync(path.join(SRC_ROOT, "styles/app.css"), "utf8")
		expect(motionCss).toMatch(/:where\(\.panel-card,\s*\.surface-card\)\s*\{[^}]*background:\s*var\(--v2-surface,\s*#ffffff\)/s)
		expect(appCss).toMatch(/\.data-table\s*\{[^}]*background:\s*var\(--v2-surface,\s*#ffffff\)/s)

		const pagesDir = path.join(SRC_ROOT, "pages")
		for (const file of fs.readdirSync(pagesDir).filter((f) => f.endsWith(".vue"))) {
			const content = fs.readFileSync(path.join(pagesDir, file), "utf8")
			const tpl = content.split("<script")[0]
			if (!tpl.includes("panel-card")) continue
			expect(
				content,
				`${file} uses panel-card and must define explicit .panel-card styling`,
			).toMatch(/\.panel-card\s*\{[^}]*background:\s*var\(--v2-surface,\s*#ffffff\)/s)
		}
	})

	test("suppresses native search cancel button where custom clear buttons are rendered", () => {
		const appCss = fs.readFileSync(path.join(SRC_ROOT, "styles/app.css"), "utf8")
		expect(appCss).toContain('.catalog-search-input[type="search"]::-webkit-search-cancel-button')
		expect(appCss).toContain('.more-search-input[type="search"]::-webkit-search-cancel-button')
		expect(appCss).toContain('.search-wrap .search-input[type="search"]::-webkit-search-cancel-button')
	})
})
