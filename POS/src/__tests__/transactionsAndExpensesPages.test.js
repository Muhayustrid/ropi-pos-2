import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { downloadMethodFile } from "@/api/client"
import FinanceExpensesPage from "@/pages/FinanceExpensesPage.vue"
import TransactionsPage from "@/pages/TransactionsPage.vue"
import { useAuthStore } from "@/stores/auth"
import { formatEditableQty } from "@/utils/transactionHelpers"

vi.mock("@/utils/print/printService", async () => {
	const actual = await vi.importActual("@/utils/print/printService")
	return {
		...actual,
		printCustomerReceipt: vi.fn(async () => ({ ok: true, adapter: "browser" })),
		printKitchenSlip: vi.fn(async () => ({ ok: true, adapter: "browser" })),
	}
})

import { printCustomerReceipt, printKitchenSlip } from "@/utils/print/printService"

function jsonResponse(body, status = 200) {
	return {
		ok: status >= 200 && status < 300,
		status,
		statusText: status === 200 ? "OK" : "Error",
		headers: new Headers({ "Content-Type": "application/json" }),
		json: async () => body,
		blob: async () => new Blob([JSON.stringify(body)], { type: "application/json" }),
	}
}

function blobResponse(content, { status = 200, contentDisposition = "", contentType = "text/csv" } = {}) {
	return {
		ok: status >= 200 && status < 300,
		status,
		statusText: status === 200 ? "OK" : "Error",
		headers: new Headers(
			contentDisposition ? { "Content-Disposition": contentDisposition } : {},
		),
		blob: async () => new Blob([content], { type: contentType }),
		json: async () => ({ message: "Error" }),
	}
}

function parseMethodFromUrl(url) {
	const match = String(url).match(/\/api\/method\/([^?]+)/)
	return match ? match[1] : ""
}

function parseJsonBody(options) {
	if (!options?.body || options.body instanceof FormData) {
		return null
	}
	return JSON.parse(options.body)
}

function deferred() {
	let resolve
	let reject
	const promise = new Promise((res, rej) => {
		resolve = res
		reject = rej
	})
	return { promise, resolve, reject }
}

function seedUser(
	roleLevel = "POS 2 Manager",
	{ allowCashierVoid = 0, requireCashierRefundCode = 0, activeShift = null } = {},
) {
	window.boot = { csrf_token: "test-csrf" }
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: roleLevel === "POS 2 Cashier" ? "kasir@outlet.id" : "mgr@outlet.id",
			full_name: roleLevel === "POS 2 Cashier" ? "Siti" : "Budi",
			role_level: roleLevel,
		},
		outlets: [
			{
				name: "OUT-1",
				outlet_name: "Outlet Satu",
				allow_cashier_void: allowCashierVoid,
				require_cashier_refund_code: requireCashierRefundCode,
			},
			{
				name: "OUT-2",
				outlet_name: "Outlet Dua",
				allow_cashier_void: allowCashierVoid,
				require_cashier_refund_code: requireCashierRefundCode,
			},
		],
		active_outlet: {
			name: "OUT-1",
			outlet_name: "Outlet Satu",
			allow_cashier_void: allowCashierVoid,
			require_cashier_refund_code: requireCashierRefundCode,
		},
		active_shift: activeShift,
	})
	return auth
}

function makeOrderRow(overrides = {}) {
	return {
		name: "ORD-1",
		order_no: "ORD-OUT-1-0001",
		outlet: "OUT-1",
		shift: "SHIFT-1",
		shift_status: "Open",
		cashier: "kasir@outlet.id",
		cashier_name: "Siti",
		order_datetime: "2026-12-21 10:00:00",
		status: "Paid",
		is_return: 0,
		has_returns: false,
		customer_name: "Andi",
		buyer_name: "Meja 2",
		payment_method: "PM-CASH",
		payment_method_name: "Tunai Kasir",
		payment_category: "Tunai",
		subtotal: 50000,
		discount_amount: 0,
		service_charge_amount: 0,
		tax_amount: 0,
		rounding_adjustment: 0,
		grand_total: 50000,
		total_hpp: 20000,
		gross_profit: 30000,
		...overrides,
	}
}

function makeOrderDetail(overrides = {}) {
	return {
		...makeOrderRow(),
		items: [
			{
				name: "OI-1",
				item_name_snapshot: "Paket Sarapan",
				qty: 2,
				unit_price: 25000,
				line_total: 50000,
				item_note: "Hangatkan",
				package_selections: [{ product_name: "Roti Keju", extra_price: 2000 }],
				returned_qty: 0,
				remaining_returnable_qty: 2,
				unit_hpp_snapshot: 10000,
				total_hpp: 20000,
			},
		],
		returns: [],
		can_void: true,
		can_return: true,
		...overrides,
	}
}

describe("downloadMethodFile", () => {
	const originalCreateObjectURL = URL.createObjectURL
	const originalRevokeObjectURL = URL.revokeObjectURL

	beforeEach(() => {
		vi.stubGlobal("fetch", vi.fn())
		URL.createObjectURL = vi.fn(() => "blob:mock-url")
		URL.revokeObjectURL = vi.fn()
	})

	afterEach(() => {
		vi.useRealTimers()
		vi.restoreAllMocks()
		vi.unstubAllGlobals()
		URL.createObjectURL = originalCreateObjectURL
		URL.revokeObjectURL = originalRevokeObjectURL
	})

	test("omits empty query params, sanitizes RFC 5987 filename, clicks anchor, and revokes blob URL", async () => {
		vi.useFakeTimers()
		let capturedDownload = ""
		vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function () {
			capturedDownload = this.download
		})

		fetch.mockResolvedValueOnce(
			blobResponse("a,b\n1,2\n", {
				contentDisposition: `attachment; filename="fallback.csv"; filename*=UTF-8''..%2Fevil%2F%0D%0Alaporan%20roti.csv`,
			}),
		)

		const res = await downloadMethodFile(
			"ropi_pos_2.api.orders.export_orders_csv",
			{ outlet: "OUT-1", status: "", search: null, date_from: undefined, date_to: "2026-12-21" },
			"default.csv",
		)

		expect(fetch).toHaveBeenCalledWith(
			"/api/method/ropi_pos_2.api.orders.export_orders_csv?outlet=OUT-1&date_to=2026-12-21",
			{ method: "GET", credentials: "same-origin" },
		)
		expect(capturedDownload).toBe("laporan roti.csv")
		expect(res.filename).toBe("laporan roti.csv")
		expect(URL.createObjectURL).toHaveBeenCalledTimes(1)
		vi.advanceTimersByTime(59999)
		expect(URL.revokeObjectURL).not.toHaveBeenCalled()
		vi.advanceTimersByTime(1)
		expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:mock-url")
	})

	test("falls back on malformed RFC 5987, dot-only filenames, and trailing dots", async () => {
		let capturedDownload = ""
		vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function () {
			capturedDownload = this.download
		})

		fetch.mockResolvedValueOnce(
			blobResponse("x", {
				contentDisposition: `attachment; filename="plain.csv."; filename*=utf-8'en'%C0`,
			}),
		)
		const malformedRes = await downloadMethodFile("ropi_pos_2.api.test", {}, "fallback.csv")
		expect(capturedDownload).toBe("plain.csv")
		expect(malformedRes.filename).toBe("plain.csv")

		fetch.mockResolvedValueOnce(
			blobResponse("x", {
				contentDisposition: `attachment; filename="..."`,
			}),
		)
		const dotRes = await downloadMethodFile("ropi_pos_2.api.test", {}, "fallback.csv")
		expect(capturedDownload).toBe("fallback.csv")
		expect(dotRes.filename).toBe("fallback.csv")

		expect(formatEditableQty(0.0000005)).toBe("0.0000005")
	})

	test("sanitizes quoted filename traversal and parses non-2xx Frappe error messages", async () => {
		let capturedDownload = ""
		vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function () {
			capturedDownload = this.download
		})
		fetch.mockResolvedValueOnce(
			blobResponse("x", {
				contentDisposition: `attachment; filename="..\\..\\secret.csv"`,
			}),
		)
		const okRes = await downloadMethodFile("ropi_pos_2.api.test", {}, "safe.csv")
		expect(capturedDownload).toBe("secret.csv")
		expect(okRes.filename).toBe("secret.csv")

		fetch.mockResolvedValueOnce(
			jsonResponse(
				{
					_server_messages: JSON.stringify([
						JSON.stringify({ message: "<b>Akses ditolak</b>" }),
					]),
				},
				403,
			),
		)
		await expect(
			downloadMethodFile("ropi_pos_2.api.orders.export_orders_csv", { outlet: "OUT-1" }),
		).rejects.toThrow("Akses ditolak")
	})
})

describe("TransactionsPage", () => {
	const originalCreateObjectURL = URL.createObjectURL
	const originalRevokeObjectURL = URL.revokeObjectURL

	beforeEach(() => {
		setActivePinia(createPinia())
		vi.stubGlobal("fetch", vi.fn())
		vi.clearAllMocks()
		URL.createObjectURL = vi.fn(() => "blob:csv")
		URL.revokeObjectURL = vi.fn()
	})

	afterEach(() => {
		delete window.boot
		vi.restoreAllMocks()
		vi.unstubAllGlobals()
		URL.createObjectURL = originalCreateObjectURL
		URL.revokeObjectURL = originalRevokeObjectURL
	})

	test("masks HPP and locks refund method for Cashier, enforces void policy", async () => {
		const calls = []
		seedUser("POS 2 Cashier", { allowCashierVoid: 0 })
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({
					message: [
						{ name: "PM-CASH", method_name: "Tunai Kasir", is_active: 1 },
						{ name: "PM-QRIS", method_name: "QRIS", is_active: 1 },
					],
				})
			}
			if (method === "ropi_pos_2.api.orders.list_orders") {
				const row = makeOrderRow()
				delete row.total_hpp
				delete row.gross_profit
				return jsonResponse({ message: [row] })
			}
			if (method === "ropi_pos_2.api.orders.get_order_detail") {
				const detail = makeOrderDetail({ can_void: false, can_return: true })
				delete detail.total_hpp
				delete detail.gross_profit
				detail.items.forEach((item) => {
					delete item.unit_hpp_snapshot
					delete item.total_hpp
				})
				return jsonResponse({ message: detail })
			}
			if (method === "ropi_pos_2.api.orders.create_return") {
				return jsonResponse({ message: makeOrderDetail({ name: "RET-1", order_no: "RET-0001" }) })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(TransactionsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.text()).not.toContain("HPP")
		expect(wrapper.text()).not.toContain("Laba Kotor")
		// No inline action column buttons in the table; status only.
		expect(wrapper.find('[data-order-void="ORD-1"]').exists()).toBe(false)
		expect(wrapper.find('[data-order-return="ORD-1"]').exists()).toBe(false)
		expect(wrapper.find('[data-order-detail="ORD-1"]').exists()).toBe(false)

		await wrapper.find('[data-order-row="ORD-1"]').trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-order-detail-drawer]").exists()).toBe(true)
		expect(wrapper.find("[data-detail-hpp]").exists()).toBe(false)
		expect(wrapper.find("[data-detail-void]").exists()).toBe(false)
		expect(wrapper.text()).toContain("Roti Keju")

		await wrapper.find("[data-detail-return]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-return-payment-select]").exists()).toBe(false)
		expect(wrapper.find("[data-return-payment-readonly]").text()).toContain("Tunai Kasir")

		await wrapper.find('[data-return-qty="OI-1"]').setValue("1")
		await wrapper.find("[data-return-reason]").setValue("Barang rusak")
		await wrapper.find("[data-return-form]").trigger("submit")
		await flushPromises()

		const retCall = calls.find((c) => c.method === "ropi_pos_2.api.orders.create_return")
		expect(retCall.body).toEqual({
			outlet: "OUT-1",
			order: "ORD-1",
			items: [{ order_item: "OI-1", qty: 1 }],
			return_reason: "Barang rusak",
			restore_stock_on_return: 1,
		})
		expect(retCall.body.payment_method).toBeUndefined()
	})

	test("Manager views HPP, prints receipt/kitchen, overrides refund method on partial return, and exports CSV", async () => {
		const calls = []
		seedUser("POS 2 Manager", { activeShift: { name: "SHIFT-1", status: "Open" } })
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body, url: String(url) })

			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({
					message: [
						{ name: "PM-CASH", method_name: "Tunai Kasir", is_active: 1 },
						{ name: "PM-QRIS", method_name: "QRIS", is_active: 1 },
					],
				})
			}
			if (method === "ropi_pos_2.api.orders.list_orders") {
				return jsonResponse({ message: [makeOrderRow()] })
			}
			if (method === "ropi_pos_2.api.orders.get_order_detail") {
				return jsonResponse({ message: makeOrderDetail() })
			}
			if (method === "ropi_pos_2.api.orders.create_return") {
				return jsonResponse({ message: makeOrderDetail({ name: "RET-2", order_no: "RET-0002" }) })
			}
			if (method === "ropi_pos_2.api.auth.get_context") {
				return jsonResponse({
					message: {
						user: { name: "mgr@outlet.id", full_name: "Budi", role_level: "POS 2 Manager" },
						outlets: [{ name: "OUT-1", outlet_name: "Outlet Satu" }],
						active_outlet: { name: "OUT-1", outlet_name: "Outlet Satu" },
						active_shift: { name: "SHIFT-1", status: "Open" },
					},
				})
			}
			if (method === "ropi_pos_2.api.orders.export_orders_csv") {
				return jsonResponse({ message: "Gagal ekspor CSV" }, 500)
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(TransactionsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.text()).toContain("Rp 20.000")
		expect(wrapper.text()).toContain("Rp 30.000")

		await wrapper.find('[data-order-row="ORD-1"]').trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-order-detail-drawer]").exists()).toBe(true)
		expect(wrapper.find("[data-detail-hpp]").exists()).toBe(true)

		await wrapper.find("[data-detail-print-receipt]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-detail-print-kitchen]").trigger("click")
		await flushPromises()
		expect(printCustomerReceipt).toHaveBeenCalledTimes(1)
		expect(printKitchenSlip).toHaveBeenCalledTimes(1)

		await wrapper.find("[data-detail-return]").trigger("click")
		await flushPromises()
		await wrapper.find('[data-return-qty="OI-1"]').setValue("0,5")
		await wrapper.find("[data-return-payment-select]").setValue("PM-QRIS")
		await wrapper.find("[data-return-restore-stock]").setValue(false)
		await wrapper.find("[data-return-reason]").setValue("Salah pesanan")
		await wrapper.find("[data-return-form]").trigger("submit")
		await flushPromises()

		const retCall = calls.find((c) => c.method === "ropi_pos_2.api.orders.create_return")
		expect(retCall.body).toEqual({
			outlet: "OUT-1",
			order: "ORD-1",
			items: [{ order_item: "OI-1", qty: 0.5 }],
			return_reason: "Salah pesanan",
			restore_stock_on_return: 0,
			payment_method: "PM-QRIS",
		})
		expect(calls.some((c) => c.method === "ropi_pos_2.api.auth.get_context")).toBe(true)

		await wrapper.find("[data-export-csv]").trigger("click")
		await flushPromises()
		expect(wrapper.text()).toContain("Gagal ekspor CSV")
	})

	test("discards stale order list responses when switching outlets", async () => {
		const auth = seedUser("POS 2 Manager")
		const out1Req = deferred()
		const out2Req = deferred()

		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.orders.list_orders") {
				if (body.outlet === "OUT-1") return out1Req.promise
				if (body.outlet === "OUT-2") return out2Req.promise
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(TransactionsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Dua" }
		await flushPromises()

		out2Req.resolve(jsonResponse({ message: [makeOrderRow({ name: "ORD-2", order_no: "ORD-OUT-2-0009" })] }))
		await flushPromises()
		out1Req.resolve(jsonResponse({ message: [makeOrderRow({ name: "ORD-1", order_no: "ORD-OUT-1-OLD" })] }))
		await flushPromises()

		expect(wrapper.text()).toContain("ORD-OUT-2-0009")
		expect(wrapper.text()).not.toContain("ORD-OUT-1-OLD")
	})

	test("auth.loadContext ignores stale responses after switchOutlet and clearSession", async () => {
		const auth = seedUser("POS 2 Manager")
		const staleCtx = deferred()
		const switchRes = deferred()

		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.auth.get_context") return staleCtx.promise
			if (method === "ropi_pos_2.api.auth.switch_outlet") return switchRes.promise
			throw new Error(`Unexpected call: ${method}`)
		})

		const loadPromise = auth.loadContext("OUT-1")
		const switchPromise = auth.switchOutlet("OUT-2")
		switchRes.resolve(
			jsonResponse({
				message: {
					user: { name: "mgr@outlet.id", full_name: "Budi", role_level: "POS 2 Manager" },
					outlets: [
						{ name: "OUT-1", outlet_name: "Outlet Satu" },
						{ name: "OUT-2", outlet_name: "Outlet Dua" },
					],
					active_outlet: { name: "OUT-2", outlet_name: "Outlet Dua" },
					active_shift: null,
				},
			}),
		)
		await switchPromise

		staleCtx.resolve(
			jsonResponse({
				message: {
					user: { name: "mgr@outlet.id", full_name: "Budi", role_level: "POS 2 Manager" },
					outlets: [{ name: "OUT-1", outlet_name: "Outlet Satu" }],
					active_outlet: { name: "OUT-1", outlet_name: "Outlet Satu" },
					active_shift: { name: "SHIFT-OLD", status: "Open" },
				},
			}),
		)
		expect(await loadPromise).toBeNull()
		expect(auth.activeOutlet?.name).toBe("OUT-2")
		expect(auth.activeShift).toBeNull()

		const clearedCtx = deferred()
		fetch.mockImplementationOnce(async () => clearedCtx.promise)
		const staleAfterLogout = auth.loadContext("OUT-2")
		auth.clearSession()
		clearedCtx.resolve(
			jsonResponse({
				message: {
					user: { name: "mgr@outlet.id", role_level: "POS 2 Manager" },
					active_outlet: { name: "OUT-2" },
				},
			}),
		)
		expect(await staleAfterLogout).toBeNull()
		expect(auth.user).toBeNull()
		expect(auth.activeOutlet).toBeNull()
	})

	test("validates void blank reason, submits void, handles return-all/exceeding qty, shows return discount reversal sign, and resets busy lock on outlet switch", async () => {
		const calls = []
		const pendingVoid = deferred()
		const auth = seedUser("POS 2 Manager")
		let voidCallCount = 0

		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({ message: [{ name: "PM-CASH", method_name: "Tunai Kasir", is_active: 1 }] })
			}
			if (method === "ropi_pos_2.api.orders.list_orders") {
				return jsonResponse({
					message:
						body.outlet === "OUT-1"
							? [
									makeOrderRow(),
									makeOrderRow({
										name: "RET-10",
										order_no: "RET-OUT-1-0010",
										status: "Returned",
										is_return: 1,
										subtotal: -50000,
										discount_amount: -5000,
										grand_total: -45000,
									}),
								]
							: [makeOrderRow({ name: "ORD-2", order_no: "ORD-OUT-2-0002", outlet: "OUT-2" })],
				})
			}
			if (method === "ropi_pos_2.api.orders.get_order_detail") {
				if (body.order === "RET-10") {
					return jsonResponse({
						message: makeOrderDetail({
							name: "RET-10",
							order_no: "RET-OUT-1-0010",
							status: "Returned",
							is_return: 1,
							subtotal: -50000,
							discount_amount: -5000,
							grand_total: -45000,
							can_void: false,
							can_return: false,
						}),
					})
				}
				return jsonResponse({ message: makeOrderDetail() })
			}
			if (method === "ropi_pos_2.api.orders.void_order") {
				voidCallCount += 1
				if (voidCallCount === 1) {
					return jsonResponse({ message: makeOrderDetail({ status: "Voided", can_void: false }) })
				}
				return pendingVoid.promise
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(TransactionsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Return order detail shows positive reversal discount (+Rp 5.000)
		await wrapper.find('[data-order-row="RET-10"]').trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-order-detail-drawer]").text()).toContain("+Rp 5.000")
		expect(wrapper.find("[data-order-detail-drawer]").classes()).toContain("slide-drawer-backdrop")
		await wrapper.find("[data-order-detail-drawer] [data-drawer-close]").trigger("click")

		// Return-all and exceeding remaining_returnable_qty guard via detail drawer
		await wrapper.find('[data-order-row="ORD-1"]').trigger("click")
		await flushPromises()
		await wrapper.find("[data-detail-return]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-return-all]").trigger("click")
		expect(wrapper.find('[data-return-qty="OI-1"]').element.value).toBe("2")
		await wrapper.find('[data-return-qty="OI-1"]').setValue("3")
		await wrapper.find("[data-return-reason]").setValue("Cek batas")
		await wrapper.find("[data-return-form]").trigger("submit")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.orders.create_return")).toBe(false)
		expect(wrapper.find("[data-order-return-dialog]").text()).toContain("melebihi sisa")
		await wrapper.find("[data-order-return-dialog] .cashier-modal-close").trigger("click")

		// Void blank-reason guard then valid submit via detail drawer
		await wrapper.find('[data-order-row="ORD-1"]').trigger("click")
		await flushPromises()
		await wrapper.find("[data-detail-void]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-void-reason]").setValue("   ")
		await wrapper.find("[data-void-form]").trigger("submit")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.orders.void_order")).toBe(false)
		expect(wrapper.find("[data-order-void-dialog]").text()).toContain("wajib diisi")

		await wrapper.find("[data-void-reason]").setValue("Salah input")
		await wrapper.find("[data-void-form]").trigger("submit")
		await flushPromises()
		const voidCall = calls.find((c) => c.method === "ropi_pos_2.api.orders.void_order")
		expect(voidCall.body).toEqual({
			outlet: "OUT-1",
			order: "ORD-1",
			void_reason: "Salah input",
		})

		// Mid-flight void + outlet switch clears busy lock cleanly
		await wrapper.find('[data-order-row="ORD-1"]').trigger("click")
		await flushPromises()
		await wrapper.find("[data-detail-void]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-void-reason]").setValue("Pending void")
		await wrapper.find("[data-void-form]").trigger("submit")
		await flushPromises()
		expect(wrapper.find("[data-void-submit]").element.disabled).toBe(true)

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Dua" }
		await flushPromises()
		expect(wrapper.find("[data-order-void-dialog]").exists()).toBe(false)

		pendingVoid.resolve(jsonResponse({ message: makeOrderDetail({ status: "Voided" }) }))
		await flushPromises()
		expect(wrapper.text()).toContain("ORD-OUT-2-0002")
	})

	test("supports segmented period bar, status underline tabs keeping KPI totals, and custom range validation", async () => {
		const calls = []
		seedUser("POS 2 Manager")
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({ message: [{ name: "PM-CASH", method_name: "Cash", is_active: 1 }] })
			}
			if (method === "ropi_pos_2.api.orders.list_orders") {
				return jsonResponse({
					message: [
						makeOrderRow({
							name: "ORD-1",
							order_no: "PINV-001",
							queue_number: 4,
							shift_label: "Shift 1 05.00 - 13.00",
							grand_total: 24000,
							tender_amount: 50000,
							status: "Paid",
						}),
						makeOrderRow({
							name: "ORD-2",
							order_no: "PINV-002",
							queue_number: 2,
							shift_label: "Shift 1 05.00 - 13.00",
							grand_total: 10000,
							tender_amount: 10000,
							status: "Voided",
						}),
						makeOrderRow({
							name: "RET-1",
							order_no: "RET-001",
							queue_number: 0,
							shift_label: "Shift 2 13.00 - 21.00",
							grand_total: -10000,
							tender_amount: -10000,
							status: "Returned",
							is_return: 1,
						}),
					],
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(TransactionsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find('[data-period-preset="30d"]').classes()).toContain("is-active")
		expect(wrapper.find("[data-stat-orders]").text()).toContain("3")
		expect(wrapper.find("[data-stat-voids]").text()).toContain("1")
		expect(wrapper.find("[data-stat-returns]").text()).toContain("1")
		expect(wrapper.text()).toContain("Shift 1 05.00 - 13.00")
		expect(wrapper.text()).toContain("004")

		// Switching to Paid tab filters table rows while keeping period KPI totals intact.
		await wrapper.find('[data-status-tab="Paid"]').trigger("click")
		expect(wrapper.text()).toContain("PINV-001")
		expect(wrapper.text()).not.toContain("PINV-002")
		expect(wrapper.find("[data-stat-orders]").text()).toContain("3")

		// ERPNext-style filter popover filters rows by grand_total >= 20000.
		await wrapper.find('[data-status-tab="all"]').trigger("click")
		await wrapper.find("[data-erp-filter-toggle]").trigger("click")
		await wrapper.find("[data-erp-filter-field='0']").setValue("grand_total")
		await wrapper.find("[data-erp-filter-op='0']").setValue(">=")
		await wrapper.find("[data-erp-filter-val='0']").setValue("20000")
		await wrapper.find("[data-erp-filter-apply]").trigger("click")
		await flushPromises()
		expect(wrapper.text()).toContain("PINV-001")
		expect(wrapper.text()).not.toContain("PINV-002")
		await wrapper.find("[data-erp-filter-toggle]").trigger("click")
		await wrapper.find("[data-erp-filter-clear]").trigger("click")
		await flushPromises()

		// Switching to Today preset reloads with same-day date_from and date_to.
		await wrapper.find('[data-period-preset="today"]').trigger("click")
		await flushPromises()
		const todayCall = calls.filter((c) => c.method === "ropi_pos_2.api.orders.list_orders").at(-1)
		expect(todayCall.body.date_from).toBeTruthy()
		expect(todayCall.body.date_from).toBe(todayCall.body.date_to)

		// Custom range with dateFrom > dateTo shows error and does not call API.
		const beforeCustomCount = calls.filter((c) => c.method === "ropi_pos_2.api.orders.list_orders").length
		await wrapper.find('[data-period-preset="custom"]').trigger("click")
		await wrapper.find("[data-custom-date-from]").setValue("2026-12-25")
		await wrapper.find("[data-custom-date-to]").setValue("2026-12-20")
		await wrapper.find("[data-custom-apply]").trigger("click")
		await flushPromises()
		expect(calls.filter((c) => c.method === "ropi_pos_2.api.orders.list_orders").length).toBe(beforeCustomCount)
		expect(wrapper.text()).toContain("tanggal")
	})

	test("requires refund code from Cashier on Void and Return when outlet policy is enabled and shows code in detail", async () => {
		const calls = []
		seedUser("POS 2 Cashier", { allowCashierVoid: 1, requireCashierRefundCode: 1 })
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({ message: [{ name: "PM-CASH", method_name: "Cash", is_active: 1 }] })
			}
			if (method === "ropi_pos_2.api.orders.list_orders") {
				return jsonResponse({ message: [makeOrderRow()] })
			}
			if (method === "ropi_pos_2.api.orders.get_order_detail") {
				return jsonResponse({
					message: makeOrderDetail({ can_void: true, can_return: true, refund_code_used: "RF9988" }),
				})
			}
			if (method === "ropi_pos_2.api.orders.void_order") {
				return jsonResponse({ message: makeOrderDetail({ status: "Voided", refund_code_used: "RF1122" }) })
			}
			if (method === "ropi_pos_2.api.orders.create_return") {
				return jsonResponse({
					message: makeOrderDetail({ name: "RET-9", order_no: "RET-0009", refund_code_used: "RF3344" }),
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(TransactionsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Detail drawer shows refund_code_used when present.
		await wrapper.find('[data-order-row="ORD-1"]').trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-detail-refund-code]").text()).toContain("RF9988")

		// Void requires refund code for Cashier.
		await wrapper.find("[data-detail-void]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-void-reason]").setValue("Salah input")
		await wrapper.find("[data-void-form]").trigger("submit")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.orders.void_order")).toBe(false)
		expect(wrapper.find("[data-order-void-dialog]").text()).toContain("Kode refund")

		await wrapper.find("[data-void-refund-code]").setValue("rf1122")
		await wrapper.find("[data-void-form]").trigger("submit")
		await flushPromises()
		const voidCall = calls.find((c) => c.method === "ropi_pos_2.api.orders.void_order")
		expect(voidCall.body).toEqual({
			outlet: "OUT-1",
			order: "ORD-1",
			void_reason: "Salah input",
			refund_code: "RF1122",
		})

		// Return requires refund code for Cashier via detail drawer.
		await wrapper.find('[data-order-row="ORD-1"]').trigger("click")
		await flushPromises()
		await wrapper.find("[data-detail-return]").trigger("click")
		await flushPromises()
		await wrapper.find('[data-return-qty="OI-1"]').setValue("1")
		await wrapper.find("[data-return-reason]").setValue("Salah item")
		await wrapper.find("[data-return-form]").trigger("submit")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.orders.create_return")).toBe(false)
		await wrapper.find("[data-return-refund-code]").setValue("rf3344")
		await wrapper.find("[data-return-form]").trigger("submit")
		await flushPromises()
		const retCall = calls.find((c) => c.method === "ropi_pos_2.api.orders.create_return")
		expect(retCall.body.refund_code).toBe("RF3344")
	})

	test("never shows raw shift hash in order detail and avoids duplicate Diskon (Diskon) label", async () => {
		seedUser("POS 2 Manager")
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)

			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({ message: [{ name: "PM-CASH", method_name: "Tunai", is_active: 1 }] })
			}
			if (method === "ropi_pos_2.api.orders.list_orders") {
				return jsonResponse({
					message: [
						makeOrderRow({ name: "ORD-UNLABELED", order_no: "ORD-0006", shift: "ufid2d4c4q" }),
						makeOrderRow({
							name: "ORD-LABELED",
							order_no: "ORD-0007",
							shift: "xy98z7a6b5",
							shift_label: "Shift 1",
						}),
					],
				})
			}
			if (method === "ropi_pos_2.api.orders.get_order_detail") {
				if (body.order === "ORD-UNLABELED") {
					return jsonResponse({
						message: makeOrderDetail({
							name: "ORD-UNLABELED",
							order_no: "ORD-0006",
							shift: "ufid2d4c4q",
							shift_label: "",
							shift_slot: "",
							discount_amount: 10000,
							discount_label: "Diskon",
							grand_total: 40000,
						}),
					})
				}
				return jsonResponse({
					message: makeOrderDetail({
						name: "ORD-LABELED",
						order_no: "ORD-0007",
						shift: "xy98z7a6b5",
						shift_label: "Shift 1",
						discount_amount: 5000,
						discount_label: "Promo Pagi",
						grand_total: 45000,
					}),
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(TransactionsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-order-row="ORD-UNLABELED"]').trigger("click")
		await flushPromises()
		const unlabeledText = wrapper.find("[data-order-detail-drawer]").text()
		expect(unlabeledText).not.toContain("ufid2d4c4q")
		expect(unlabeledText).not.toContain("Diskon (Diskon)")
		expect(unlabeledText).toContain("Diskon")
		await wrapper.find("[data-order-detail-drawer] [data-drawer-close]").trigger("click")

		await wrapper.find('[data-order-row="ORD-LABELED"]').trigger("click")
		await flushPromises()
		const labeledText = wrapper.find("[data-order-detail-drawer]").text()
		expect(labeledText).toContain("Shift 1")
		expect(labeledText).not.toContain("xy98z7a6b5")
		expect(labeledText).toContain("Diskon (Promo Pagi)")
	})

	test("deduplicates Diskon Manual label, groups repeated package selections, and hides Draft payment fallback", async () => {
		seedUser("POS 2 Manager")
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)

			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({ message: [{ name: "PM-CASH", method_name: "Tunai", is_active: 1 }] })
			}
			if (method === "ropi_pos_2.api.orders.list_orders") {
				return jsonResponse({
					message: [
						makeOrderRow({
							name: "ORD-MANUAL-DISC",
							order_no: "ORD-0008",
							discount_amount: 4000,
							discount_label: "Diskon Manual (10%)",
							grand_total: 36000,
						}),
						makeOrderRow({
							name: "ORD-DRAFT-UNPAID",
							order_no: "ORD-DRF-0001",
							status: "Draft",
							payment_method_name: "",
							payment_category: "Tunai",
						}),
					],
				})
			}
			if (method === "ropi_pos_2.api.orders.get_order_detail") {
				if (body.order === "ORD-MANUAL-DISC") {
					return jsonResponse({
						message: makeOrderDetail({
							name: "ORD-MANUAL-DISC",
							order_no: "ORD-0008",
							discount_amount: 4000,
							discount_label: "Diskon Manual (10%)",
							grand_total: 36000,
							items: [
								{
									name: "OI-PKG",
									item_name_snapshot: "Paket Goodiebag",
									qty: 1,
									unit_price: 40000,
									line_total: 40000,
									package_selections_json: JSON.stringify([
										{ product: "P-1", product_name: "Ropi Butter", extra_price: 1000 },
										{ product: "P-1", product_name: "Ropi Butter", extra_price: 1000 },
										{ product: "P-1", product_name: "Ropi Butter", extra_price: 1000 },
									]),
								},
							],
						}),
					})
				}
				return jsonResponse({
					message: makeOrderDetail({
						name: "ORD-DRAFT-UNPAID",
						order_no: "ORD-DRF-0001",
						status: "Draft",
						payment_method_name: "",
						payment_category: "Tunai",
						tender_amount: 0,
						change_amount: 0,
					}),
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(TransactionsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Draft row meta should not claim Tunai payment before checkout.
		expect(wrapper.find('[data-order-row="ORD-DRAFT-UNPAID"]').text()).not.toContain("Tunai")

		await wrapper.find('[data-order-row="ORD-MANUAL-DISC"]').trigger("click")
		await flushPromises()
		const manualText = wrapper.find("[data-order-detail-drawer]").text()
		expect(manualText).toContain("Diskon Manual (10%)")
		expect(manualText).not.toContain("Diskon (Diskon Manual")
		expect(manualText).toContain("3× Ropi Butter")
		expect(manualText).toContain("+Rp 3.000")
		await wrapper.find("[data-order-detail-drawer] [data-drawer-close]").trigger("click")

		await wrapper.find('[data-order-row="ORD-DRAFT-UNPAID"]').trigger("click")
		await flushPromises()
		const draftText = wrapper.find("[data-order-detail-drawer]").text()
		expect(draftText).not.toContain("Diterima")
		expect(draftText).not.toContain("Kembalian")
	})
})

describe("FinanceExpensesPage operational expenses", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.restoreAllMocks()
		vi.unstubAllGlobals()
	})

	test("defaults to entries tab with roving keyboard nav, filters, proof upload, archived category edit, safeProofUrl, and delete", async () => {
		const calls = []
		seedUser("POS 2 Manager")
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body, formData: options?.body instanceof FormData ? options.body : null })

			if (method === "ropi_pos_2.api.finance.list_expense_categories") {
				return jsonResponse({
					message: [
						{ name: "CAT-ACTIVE", category_name: "Listrik", sort_order: 1, is_active: 1 },
						{ name: "CAT-ARCH", category_name: "Lama", sort_order: 2, is_active: 0 },
					],
				})
			}
			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({
					message: [{ name: "PM-1", method_name: "Tunai", is_active: 1, is_default: 1 }],
				})
			}
			if (method === "ropi_pos_2.api.finance.list_expenses") {
				return jsonResponse({
					message: {
						items: [
							{
								name: "EXP-1",
								expense_no: "EXP-OUT-1-0001",
								expense_date: "2026-12-20",
								category: "CAT-ARCH",
								category_name: "Lama",
								description: "Sewa tenda",
								amount: 150000,
								payment_method_name: "Tunai",
								proof_file: "/private/files/pos2-out-1-good.pdf",
							},
							{
								name: "EXP-BAD",
								expense_no: "EXP-OUT-1-0002",
								expense_date: "2026-12-21",
								category: "CAT-ACTIVE",
								category_name: "Listrik",
								description: "Token",
								amount: 50000,
								payment_method_name: "Tunai",
								proof_file: "javascript:alert(1)",
							},
						],
						summary: { count: 2, total_amount: 200000 },
					},
				})
			}
			if (method === "ropi_pos_2.api.catalog.upload_media") {
				return jsonResponse({
					message: {
						file_url: "/private/files/pos2-out-1-proof.png",
						file_name: "pos2-out-1-proof.png",
					},
				})
			}
			if (method === "ropi_pos_2.api.finance.save_expense") {
				return jsonResponse({ message: { name: "EXP-3", expense_no: "EXP-OUT-1-0003" } })
			}
			if (method === "ropi_pos_2.api.finance.delete_expense") {
				return jsonResponse({ message: { deleted: true, name: body.name } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(FinanceExpensesPage, {
			global: { stubs: { Teleport: true } },
			attachTo: document.body,
		})
		await flushPromises()

		// Categories tab must not expose Urutan column or form input.
		await wrapper.find('[data-tab="categories"]').trigger("click")
		await flushPromises()
		expect(wrapper.text()).not.toContain("Urutan")
		await wrapper.find("[data-add-expense-category]").trigger("click")
		expect(wrapper.find("[data-expense-category-drawer]").exists()).toBe(true)
		expect(wrapper.find("[data-expense-category-sort]").exists()).toBe(false)
		expect(wrapper.text()).not.toContain("Urutan")
		await wrapper.find("[data-cancel-expense-category]").trigger("click")
		await wrapper.find('[data-tab="entries"]').trigger("click")
		await flushPromises()

		const entriesTab = wrapper.find('[data-tab="entries"]')
		const categoriesTab = wrapper.find('[data-tab="categories"]')
		expect(entriesTab.attributes("aria-selected")).toBe("true")
		expect(entriesTab.attributes("tabindex")).toBe("0")
		expect(categoriesTab.attributes("tabindex")).toBe("-1")

		// Roving keyboard navigation
		await entriesTab.trigger("keydown", { key: "ArrowRight" })
		expect(categoriesTab.attributes("aria-selected")).toBe("true")
		expect(categoriesTab.attributes("tabindex")).toBe("0")
		expect(entriesTab.attributes("tabindex")).toBe("-1")
		await categoriesTab.trigger("keydown", { key: "Home" })
		expect(entriesTab.attributes("aria-selected")).toBe("true")

		// Summary & safeProofUrl
		expect(wrapper.find("[data-expense-stat-count]").text()).toContain("2")
		expect(wrapper.find("[data-expense-stat-total]").text()).toContain("Rp 200.000")
		const proofLinks = wrapper.findAll("[data-expense-proof-link]")
		expect(proofLinks).toHaveLength(1)
		expect(proofLinks[0].attributes("href")).toBe("/private/files/pos2-out-1-good.pdf")
		expect(proofLinks[0].attributes("target")).toBe("_blank")
		expect(proofLinks[0].attributes("rel")).toBe("noopener noreferrer")

		// Create with proof upload (disabled until category picked)
		await wrapper.find("[data-add-expense]").trigger("click")
		const proofInput = wrapper.find("[data-expense-proof-input]")
		expect(proofInput.element.disabled).toBe(true)

		await wrapper.find("[data-expense-category]").setValue("CAT-ACTIVE")
		const enabledProofInput = wrapper.find("[data-expense-proof-input]")
		expect(enabledProofInput.element.disabled).toBe(false)

		const fakeFile = new File(["img"], "nota.png", { type: "image/png" })
		Object.defineProperty(enabledProofInput.element, "files", { value: [fakeFile], configurable: true })
		await enabledProofInput.trigger("change")
		await flushPromises()

		const uploadCall = calls.find((c) => c.method === "ropi_pos_2.api.catalog.upload_media")
		expect(uploadCall.formData.get("purpose")).toBe("proof")
		expect(uploadCall.formData.get("attached_to_doctype")).toBe("POS 2 Expense Category")
		expect(uploadCall.formData.get("attached_to_name")).toBe("CAT-ACTIVE")

		await wrapper.find("[data-expense-description]").setValue("Beli air galon")
		await wrapper.find("[data-expense-amount]").setValue("25000")
		await wrapper.find("[data-expense-form]").trigger("submit")
		await flushPromises()

		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.finance.save_expense")
		expect(saveCall.body.data).toMatchObject({
			category: "CAT-ACTIVE",
			description: "Beli air galon",
			amount: 25000,
			payment_method_name: "Tunai",
			proof_file: "/private/files/pos2-out-1-proof.png",
		})

		// Edit retains archived category synthetic <option>
		await wrapper.find('[data-edit-expense="EXP-1"]').trigger("click")
		const catSelect = wrapper.find("[data-expense-category]")
		expect(catSelect.element.value).toBe("CAT-ARCH")
		expect(catSelect.text()).toContain("Lama (Nonaktif)")
		await wrapper.find("[data-expense-dialog] [data-sheet-back]").trigger("click")

		// Delete confirmation
		await wrapper.find('[data-delete-expense="EXP-1"]').trigger("click")
		await wrapper.find("[data-confirm]").trigger("click")
		await flushPromises()
		const deleteCall = calls.find((c) => c.method === "ropi_pos_2.api.finance.delete_expense")
		expect(deleteCall.body).toEqual({ outlet: "OUT-1", name: "EXP-1" })

		wrapper.unmount()
	})

	test("discards stale expense responses when switching outlets", async () => {
		const auth = seedUser("POS 2 Manager")
		const out1Req = deferred()
		const out2Req = deferred()

		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			if (method === "ropi_pos_2.api.finance.list_expense_categories") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.finance.list_expenses") {
				if (body.outlet === "OUT-1") return out1Req.promise
				if (body.outlet === "OUT-2") return out2Req.promise
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(FinanceExpensesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Dua" }
		await flushPromises()

		out2Req.resolve(
			jsonResponse({
				message: {
					items: [
						{
							name: "EXP-2",
							expense_no: "EXP-OUT-2-NEW",
							expense_date: "2026-12-21",
							description: "Baru",
							amount: 90000,
						},
					],
					summary: { count: 1, total_amount: 90000 },
				},
			}),
		)
		await flushPromises()
		out1Req.resolve(
			jsonResponse({
				message: {
					items: [
						{
							name: "EXP-1",
							expense_no: "EXP-OUT-1-OLD",
							expense_date: "2026-12-20",
							description: "Lama",
							amount: 10000,
						},
					],
					summary: { count: 1, total_amount: 10000 },
				},
			}),
		)
		await flushPromises()

		expect(wrapper.text()).toContain("EXP-OUT-2-NEW")
		expect(wrapper.text()).not.toContain("EXP-OUT-1-OLD")
	})

	test("clears existing proof with proof_file null on edit and resets busy lock on mid-flight outlet switch", async () => {
		const calls = []
		const pendingSave = deferred()
		const auth = seedUser("POS 2 Manager")
		let saveCount = 0

		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.finance.list_expense_categories") {
				return jsonResponse({
					message: [{ name: "CAT-1", category_name: "Operasional", sort_order: 1, is_active: 1 }],
				})
			}
			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({
					message: [{ name: "PM-1", method_name: "Tunai", is_active: 1, is_default: 1 }],
				})
			}
			if (method === "ropi_pos_2.api.finance.list_expenses") {
				return jsonResponse({
					message: {
						items:
							body.outlet === "OUT-1"
								? [
										{
											name: "EXP-1",
											expense_no: "EXP-OUT-1-0001",
											expense_date: "2026-12-20",
											category: "CAT-1",
											category_name: "Operasional",
											description: "Listrik",
											amount: 100000,
											payment_method_name: "Tunai",
											proof_file: "/private/files/pos2-out-1-old.pdf",
										},
									]
								: [],
						summary: { count: body.outlet === "OUT-1" ? 1 : 0, total_amount: body.outlet === "OUT-1" ? 100000 : 0 },
					},
				})
			}
			if (method === "ropi_pos_2.api.finance.save_expense") {
				saveCount += 1
				if (saveCount === 1) {
					return jsonResponse({ message: { name: "EXP-1", expense_no: "EXP-OUT-1-0001" } })
				}
				return pendingSave.promise
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(FinanceExpensesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-edit-expense="EXP-1"]').trigger("click")
		await wrapper.find("[data-clear-expense-proof]").trigger("click")
		await wrapper.find("[data-expense-form]").trigger("submit")
		await flushPromises()

		const firstSave = calls.find((c) => c.method === "ropi_pos_2.api.finance.save_expense")
		expect(firstSave.body.data.proof_file).toBeNull()

		// Mid-flight save + outlet switch resets dialog & busy lock cleanly
		await wrapper.find("[data-add-expense]").trigger("click")
		await wrapper.find("[data-expense-category]").setValue("CAT-1")
		await wrapper.find("[data-expense-description]").setValue("Air")
		await wrapper.find("[data-expense-amount]").setValue("15000")
		await wrapper.find("[data-expense-form]").trigger("submit")
		await flushPromises()
		expect(wrapper.find("[data-save-expense]").element.disabled).toBe(true)

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Dua" }
		await flushPromises()
		expect(wrapper.find("[data-expense-dialog]").exists()).toBe(false)
		expect(wrapper.find("[data-add-expense]").element.disabled).toBe(false)

		pendingSave.resolve(jsonResponse({ message: { name: "EXP-STALE", expense_no: "EXP-OLD" } }))
		await flushPromises()
		expect(wrapper.text()).not.toContain("EXP-OLD")
	})
})
