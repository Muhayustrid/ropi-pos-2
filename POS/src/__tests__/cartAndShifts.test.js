import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { createMemoryHistory } from "vue-router"

vi.mock("@/utils/print/printService", () => ({
	printShiftClosing: vi.fn(),
	printShiftHistoryReport: vi.fn(),
	printCustomerReceipt: vi.fn(),
	printKitchenSlip: vi.fn(),
	getDevicePrintSettings: vi.fn(() => ({ adapter: "browser", paper_width: "58mm" })),
}))

import AppShell from "@/components/layout/AppShell.vue"
import ShiftActionDialogs from "@/components/shifts/ShiftActionDialogs.vue"
import ReportsShiftsPage from "@/pages/ReportsShiftsPage.vue"
import { createAppRouter } from "@/router"
import { useAuthStore } from "@/stores/auth"
import { useCartStore } from "@/stores/cart"
import { printShiftClosing, printShiftHistoryReport } from "@/utils/print/printService"

const PENDING_ATTEMPT_KEY = "ropi_pos_2_pending_attempt"

function jsonResponse(body, status = 200) {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json" },
	})
}

function makeDeferred() {
	let resolve
	let reject
	const promise = new Promise((res, rej) => {
		resolve = res
		reject = rej
	})
	return { promise, resolve, reject }
}

function makeContext(roleLevel = "POS 2 Manager", overrides = {}) {
	const outlets = overrides.outlets ?? [
		{ name: "OUT-1", outlet_name: "Outlet Utama", is_training: 0 },
		{ name: "OUT-2", outlet_name: "Outlet Cabang", is_training: 1 },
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
		branding: { app_name: "ROPI POS 2", app_logo: null },
		outlets,
		active_outlet: overrides.active_outlet ?? outlets[0],
		active_shift: overrides.active_shift ?? null,
		csrf_token: "csrf-test-123",
	}
}

function makeShiftSummary(overrides = {}) {
	return {
		name: "SHIFT-001",
		outlet: "OUT-1",
		cashier: "kasir@example.com",
		cashier_name: "Siti Rahma",
		shift_label: "Pagi",
		status: "Open",
		opened_at: "2026-12-21 08:00:00",
		closed_at: null,
		closed_by: null,
		closed_by_name: null,
		opening_cash: 200000,
		expected_cash: 350000,
		closing_cash: 0,
		cash_difference: 0,
		total_orders: 4,
		total_gross_sales: 180000,
		total_discounts: 10000,
		total_voids: 20000,
		total_returns: 0,
		total_net_sales: 170000,
		closing_notes: "",
		payments: [
			{
				payment_method: "PM-CASH",
				payment_method_name: "Tunai",
				payment_category: "Tunai",
				order_count: 3,
				total_amount: 150000,
			},
			{
				payment_method: "PM-QRIS",
				payment_method_name: "QRIS",
				payment_category: "QRIS",
				order_count: 1,
				total_amount: 20000,
			},
		],
		outlet_info: { name: "OUT-1", outlet_name: "Outlet Utama", receipt_paper_width: "58mm" },
		...overrides,
	}
}

function lastCallArgs(methodSuffix) {
	const call = [...fetch.mock.calls].reverse().find(([url]) => url.endsWith(methodSuffix))
	if (!call) {
		return null
	}
	return JSON.parse(call[1].body || "{}")
}

describe("useCartStore", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		window.boot = { csrf_token: "csrf-test-123", user: "kasir@example.com" }
		localStorage.clear()
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		localStorage.clear()
		vi.unstubAllGlobals()
	})

	test("merges identical product lines and keeps noted lines separate", () => {
		const cart = useCartStore()
		cart.setOutlet("OUT-1")

		const roti = {
			name: "PROD-1",
			product_name: "Roti Coklat",
			price: 12000,
			track_stock: 1,
			current_stock: 10,
		}
		cart.addProduct(roti, 2)
		cart.addProduct(roti, 1)
		expect(cart.items).toHaveLength(1)
		expect(cart.items[0].qty).toBe(3)
		expect(cart.itemCount).toBe(3)
		expect(cart.localSubtotal).toBe(36000)

		cart.updateNote(cart.items[0].lineKey, "Tanpa wijen")
		cart.addProduct(roti, 1)
		expect(cart.items).toHaveLength(2)
		expect(cart.items[0].qty).toBe(3)
		expect(cart.items[1].qty).toBe(1)

		cart.updateQty(cart.items[1].lineKey, 0)
		expect(cart.items).toHaveLength(1)
	})

	test("merges identical package lines by option keys and note, separates differences", () => {
		const cart = useCartStore()
		cart.setOutlet("OUT-1")

		const pkg = { name: "PKG-1", package_name: "Paket Sarapan", base_price: 25000 }
		const optA = {
			name: "OPT-A",
			group_title: "Rasa",
			product: "PROD-A",
			product_name: "Coklat",
			extra_price: 2000,
		}
		const optB = {
			name: "OPT-B",
			group_title: "Minuman",
			product: "PROD-B",
			product_name: "Kopi",
			extra_price: 5000,
		}

		cart.addPackage(pkg, [optA, optB], 1, "Hangat")
		// Reversed option order with identical note should merge.
		cart.addPackage(pkg, [optB, optA], 2, "  Hangat  ")
		expect(cart.items).toHaveLength(1)
		expect(cart.items[0].qty).toBe(3)
		expect(cart.items[0].unit_price).toBe(32000)

		// Different note creates a separate line.
		cart.addPackage(pkg, [optA, optB], 1, "Dingin")
		expect(cart.items).toHaveLength(2)

		// Different option creates a separate line.
		const optC = {
			group_title: "Minuman",
			product: "PROD-C",
			product_name: "Teh",
			extra_price: 0,
		}
		cart.addPackage(pkg, [optA, optC], 1, "Hangat")
		expect(cart.items).toHaveLength(3)
		expect(cart.items[2].unit_price).toBe(27000)
	})

	test("enforces discount exclusivity and builds clean checkout payloads", () => {
		const cart = useCartStore()
		cart.setOutlet("OUT-1")
		cart.addProduct({ name: "PROD-1", product_name: "Roti", price: 10000 }, 2)
		cart.addPackage(
			{ name: "PKG-1", package_name: "Combo", base_price: 20000 },
			[{ name: "OPT-1", group_title: "Rasa", product: "PROD-2", extra_price: 3000 }],
			1,
			"Ekstra saus",
		)
		cart.customer = "CUST-1"
		cart.buyerName = "Andi"
		cart.orderNote = "Bungkus terpisah"
		cart.paymentMethod = "PM-CASH"
		cart.tenderAmount = ""

		cart.setCoupon("  hemat10  ")
		expect(cart.discountMode).toBe("coupon")
		expect(cart.couponCode).toBe("HEMAT10")

		let payload = cart.buildCheckoutPayload()
		expect(payload.coupon_code).toBe("HEMAT10")
		expect(payload.manual_discount_pct).toBeUndefined()
		expect(payload.manual_discount_amount).toBeUndefined()
		expect(payload.tender_amount).toBeUndefined()
		expect(payload.items[1].selected_options).toEqual([
			{ name: "OPT-1", group_title: "Rasa", product: "PROD-2" },
		])
		expect(payload.items[1].item_note).toBe("Ekstra saus")
		expect(payload.items[0].item_note).toBeUndefined()

		cart.setManualDiscount("pct", 10)
		expect(cart.discountMode).toBe("manual")
		expect(cart.couponCode).toBe("")
		payload = cart.buildCheckoutPayload({ client_request_id: "req-1", tender_amount: Number.NaN })
		expect(payload.manual_discount_pct).toBe(10)
		expect(payload.coupon_code).toBeUndefined()
		expect(payload.manual_discount_amount).toBeUndefined()
		expect(payload.client_request_id).toBe("req-1")
		expect(payload.tender_amount).toBeUndefined()

		cart.setManualDiscount("amount", 5000)
		cart.tenderAmount = 50000
		payload = cart.buildCheckoutPayload()
		expect(payload.manual_discount_amount).toBe(5000)
		expect(payload.manual_discount_pct).toBeUndefined()
		expect(payload.tender_amount).toBe(50000)

		cart.clearManualAndCoupon()
		payload = cart.buildCheckoutPayload()
		expect(cart.discountMode).toBe("auto")
		expect(payload.coupon_code).toBeUndefined()
		expect(payload.manual_discount_pct).toBeUndefined()
		expect(payload.manual_discount_amount).toBeUndefined()
	})

	test("drops stale preview_checkout responses using previewSeq", async () => {
		const first = makeDeferred()
		const second = makeDeferred()
		fetch
			.mockReturnValueOnce(first.promise)
			.mockReturnValueOnce(second.promise)

		const cart = useCartStore()
		cart.setOutlet("OUT-1")
		cart.addProduct({ name: "PROD-1", product_name: "Roti", price: 10000 }, 1)

		const req1 = cart.refreshPreview()
		const req2 = cart.refreshPreview()

		second.resolve(jsonResponse({ message: { grand_total: 25000 } }))
		await req2
		expect(cart.displayTotal).toBe(25000)

		first.resolve(jsonResponse({ message: { grand_total: 10000 } }))
		await req1
		expect(cart.displayTotal).toBe(25000)
		expect(cart.previewLoading).toBe(false)
	})

	test("scopes pendingAttempt per outlet, handles corrupt JSON, and clears only active outlet", () => {
		localStorage.setItem(PENDING_ATTEMPT_KEY, "{not-valid-json")
		const cart = useCartStore()
		cart.setOutlet("OUT-1")
		expect(cart.pendingAttempt).toBeNull()

		cart.addProduct({ name: "PROD-1", product_name: "Roti", price: 15000 }, 2)
		const attempt1 = cart.createPendingAttempt("OUT-1", cart.buildCheckoutPayload())
		expect(attempt1.client_request_id).toBeTruthy()
		expect(attempt1.outlet).toBe("OUT-1")
		expect(attempt1.total).toBe(30000)
		expect(attempt1.item_count).toBe(2)

		cart.setOutlet("OUT-2")
		expect(cart.items).toHaveLength(0)
		expect(cart.pendingAttempt).toBeNull()

		cart.addProduct({ name: "PROD-2", product_name: "Kopi", price: 18000 }, 1)
		const attempt2 = cart.createPendingAttempt("OUT-2", cart.buildCheckoutPayload())
		expect(cart.pendingAttempt.client_request_id).toBe(attempt2.client_request_id)

		cart.clearPendingAttempt("OUT-2")
		expect(cart.pendingAttempt).toBeNull()
		const stored = JSON.parse(localStorage.getItem(PENDING_ATTEMPT_KEY))
		expect(stored["OUT-2"]).toBeUndefined()
		expect(stored["OUT-1"].client_request_id).toBe(attempt1.client_request_id)

		cart.setOutlet("OUT-1")
		expect(cart.pendingAttempt.client_request_id).toBe(attempt1.client_request_id)

		cart.clearPendingAttempt("OUT-1")
		expect(localStorage.getItem(PENDING_ATTEMPT_KEY)).toBeNull()
	})

	test("invalidates in-flight preview on clearCart/setOutlet and clears stale preview on error or mutation", async () => {
		const deferred1 = makeDeferred()
		const deferred2 = makeDeferred()
		fetch
			.mockReturnValueOnce(deferred1.promise)
			.mockReturnValueOnce(deferred2.promise)
			.mockResolvedValueOnce(jsonResponse({ message: { grand_total: 42000 } }))
			.mockRejectedValueOnce(new Error("Preview gagal."))

		const cart = useCartStore()
		cart.setOutlet("OUT-1")
		cart.addProduct({ name: "PROD-1", product_name: "Roti", price: 10000 }, 1)

		const req1 = cart.refreshPreview()
		cart.clearCart()
		deferred1.resolve(jsonResponse({ message: { grand_total: 99000 } }))
		await req1
		expect(cart.preview).toBeNull()
		expect(cart.displayTotal).toBe(0)

		cart.addProduct({ name: "PROD-1", product_name: "Roti", price: 10000 }, 1)
		const req2 = cart.refreshPreview()
		cart.setOutlet("OUT-2")
		deferred2.resolve(jsonResponse({ message: { grand_total: 88000 } }))
		await req2
		expect(cart.preview).toBeNull()

		cart.addProduct({ name: "PROD-2", product_name: "Kopi", price: 15000 }, 1)
		await cart.refreshPreview()
		expect(cart.preview?.grand_total).toBe(42000)

		// Discount mutation clears stale server preview immediately.
		cart.setCoupon("HEMAT5")
		expect(cart.preview).toBeNull()
		expect(cart.displayTotal).toBe(15000)

		// Preview failure clears any prior preview rather than retaining stale grand_total.
		cart.preview = { grand_total: 77000 }
		await cart.refreshPreview()
		expect(cart.preview).toBeNull()
		expect(cart.previewError).toBe("Preview gagal.")

		// Boolean qty values are ignored safely instead of deleting or adding items.
		expect(cart.addProduct({ name: "PROD-3", price: 5000 }, true)).toBeNull()
		cart.updateQty(cart.items[0].lineKey, false)
		expect(cart.items).toHaveLength(1)
	})

	test("deep-clones pendingAttempt payload and enforces discount exclusivity in extra overrides", () => {
		const cart = useCartStore()
		cart.setOutlet("OUT-1")
		cart.addProduct({ name: "PROD-1", product_name: "Roti", price: 10000 }, 1)
		cart.setCoupon("HEMAT10")

		const overridden = cart.buildCheckoutPayload({
			manual_discount_amount: 2000,
			client_request_id: "  req-trimmed  ",
		})
		expect(overridden.manual_discount_amount).toBe(2000)
		expect(overridden.coupon_code).toBeUndefined()
		expect(overridden.manual_discount_pct).toBeUndefined()
		expect(overridden.client_request_id).toBe("req-trimmed")

		const couponOverride = cart.buildCheckoutPayload({
			coupon_code: "  baru15  ",
		})
		cart.setManualDiscount("pct", 10)
		const couponWins = cart.buildCheckoutPayload({ coupon_code: "  baru15  " })
		expect(couponOverride.coupon_code).toBe("BARU15")
		expect(couponWins.coupon_code).toBe("BARU15")
		expect(couponWins.manual_discount_pct).toBeUndefined()

		const original = cart.buildCheckoutPayload()
		const attempt = cart.createPendingAttempt("OUT-1", original)
		original.items[0].qty = 99
		expect(attempt.payload.items[0].qty).toBe(1)
	})
})

describe("ShiftActionDialogs", () => {
	beforeEach(() => {
		window.boot = { csrf_token: "csrf-test-123", user: "kasir@example.com" }
		vi.stubGlobal("fetch", vi.fn())
		printShiftClosing.mockReset()
		printShiftHistoryReport.mockReset()
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	function mountDialog(props, roleLevel = "POS 2 Cashier", activeShift = null) {
		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(makeContext(roleLevel, { active_shift: activeShift }))
		const wrapper = mount(ShiftActionDialogs, {
			props: { open: true, outlet: "OUT-1", ...props },
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		return { wrapper, auth }
	}

	test("open mode stays clean with no label or hint clutter when slots are empty and submits opening_cash", async () => {
		const created = makeShiftSummary({ name: "SHIFT-009", shift_label: "", opening_cash: 250000 })
		fetch.mockResolvedValueOnce(jsonResponse({ message: created }))
		const { wrapper, auth } = mountDialog({ mode: "open" })

		expect(wrapper.find("[data-shift-preset]").exists()).toBe(false)
		expect(wrapper.find("[data-no-slots-hint]").exists()).toBe(false)
		expect(wrapper.find("[data-shift-label]").exists()).toBe(false)
		await wrapper.find("[data-opening-cash]").setValue("250.000")
		expect(wrapper.find("[data-shift-submit]").attributes("form")).toBe(
			wrapper.find("[data-shift-form]").attributes("id"),
		)
		await wrapper.find("[data-shift-form]").trigger("submit")
		await flushPromises()

		expect(lastCallArgs("ropi_pos_2.api.shifts.open_shift")).toEqual({
			outlet: "OUT-1",
			opening_cash: 250000,
		})
		expect(auth.activeShift.name).toBe("SHIFT-009")
		expect(wrapper.emitted("completed")).toEqual([[created]])
		expect(wrapper.emitted("update:open")).toEqual([[false]])
	})

	test("close mode loads distilled compact summary, displays live cash difference, closes shift, and prints receipt", async () => {
		const summary = makeShiftSummary()
		const closed = makeShiftSummary({
			status: "Closed",
			closing_cash: 340000,
			cash_difference: -10000,
			closed_at: "2026-12-21 16:00:00",
		})
		fetch
			.mockResolvedValueOnce(jsonResponse({ message: summary }))
			.mockResolvedValueOnce(jsonResponse({ message: closed }))
		printShiftClosing.mockResolvedValueOnce({ ok: true })

		const { wrapper, auth } = mountDialog({ mode: "close", shift: summary }, "POS 2 Cashier", summary)
		await flushPromises()

		// Compact Tutup Kasir omits the 7-field meta box and zero-value rows (Retur = 0) and empty expense box.
		expect(wrapper.find(".shift-meta-grid").exists()).toBe(false)
		expect(wrapper.find("[data-shift-summary-compact]").exists()).toBe(true)
		expect(wrapper.find("[data-closing-subtitle]").text()).toContain("Shift Pagi")
		expect(wrapper.find("[data-closing-subtitle]").text()).toContain("08:00")
		expect(wrapper.text()).toContain("Rp 350.000")
		expect(wrapper.text()).toContain("Diskon")
		expect(wrapper.text()).toContain("Void")
		expect(wrapper.text()).not.toContain("Retur")
		expect(wrapper.find("[data-closing-expenses-list]").exists()).toBe(false)
		expect(wrapper.find("[data-toggle-shift-expense]").text()).toContain("+ Pengeluaran Kas")
		expect(wrapper.find("[data-closing-notes]").element.tagName).toBe("INPUT")

		await wrapper.find("[data-closing-cash]").setValue("340.000")
		await flushPromises()
		expect(wrapper.find("[data-cash-diff]").text()).toContain("-Rp 10.000")

		await wrapper.find("[data-closing-notes]").setValue("Kurang receh")
		await wrapper.find("[data-shift-form]").trigger("submit")
		await flushPromises()

		expect(lastCallArgs("ropi_pos_2.api.shifts.close_shift")).toEqual({
			outlet: "OUT-1",
			shift: "SHIFT-001",
			closing_cash: 340000,
			closing_notes: "Kurang receh",
		})
		expect(auth.activeShift).toBeNull()
		expect(wrapper.emitted("completed")).toEqual([[closed]])

		await wrapper.find("[data-print-closing]").trigger("click")
		await flushPromises()
		expect(printShiftClosing).toHaveBeenCalledWith(closed, closed.outlet_info)
	})

	test("force-close requires closing_notes and surfaces print errors gracefully", async () => {
		const summary = makeShiftSummary({ name: "SHIFT-002", cashier: "other@example.com", cashier_name: "Andi" })
		const closed = makeShiftSummary({
			...summary,
			status: "Closed",
			closing_cash: 350000,
			cash_difference: 0,
			closing_notes: "Lupa tutup shift",
		})
		fetch
			.mockResolvedValueOnce(jsonResponse({ message: summary }))
			.mockResolvedValueOnce(jsonResponse({ message: closed }))
		printShiftClosing.mockRejectedValueOnce(new Error("Printer tidak terhubung."))

		const { wrapper } = mountDialog({ mode: "force-close", shift: summary }, "POS 2 Manager")
		await flushPromises()

		expect(wrapper.text()).toContain("Andi")
		expect(wrapper.find("[data-shift-submit]").attributes("disabled")).toBeDefined()
		const notesEl = wrapper.find("[data-closing-notes]")
		expect(notesEl.attributes("aria-required")).toBe("true")
		expect(notesEl.attributes("aria-invalid")).toBe("true")
		const describedBy = notesEl.attributes("aria-describedby")
		expect(describedBy).toBeTruthy()
		expect(wrapper.find(`#${describedBy}`).exists()).toBe(true)

		await wrapper.find("[data-closing-cash]").setValue("350.000")
		await flushPromises()
		await wrapper.find("[data-closing-notes]").setValue("Lupa tutup shift")
		await flushPromises()
		expect(wrapper.find("[data-shift-submit]").attributes("disabled")).toBeUndefined()
		expect(wrapper.find("[data-closing-notes]").attributes("aria-invalid")).toBeUndefined()

		await wrapper.find("[data-shift-form]").trigger("submit")
		await flushPromises()

		expect(lastCallArgs("ropi_pos_2.api.shifts.force_close_shift")).toEqual({
			outlet: "OUT-1",
			shift: "SHIFT-002",
			closing_cash: 350000,
			closing_notes: "Lupa tutup shift",
		})

		await wrapper.find("[data-print-closing]").trigger("click")
		await flushPromises()
		expect(wrapper.find('[role="alert"]').text()).toContain("Printer tidak terhubung.")
	})

	test("drops stale submitClose continuation if dialog closes mid-flight and rounds tiny diff to Rp 0", async () => {
		const summary = makeShiftSummary({ expected_cash: 100000.001 })
		const closeDeferred = makeDeferred()
		fetch
			.mockResolvedValueOnce(jsonResponse({ message: summary }))
			.mockReturnValueOnce(closeDeferred.promise)

		const { wrapper, auth } = mountDialog({ mode: "close", shift: summary }, "POS 2 Cashier", summary)
		await flushPromises()

		await wrapper.find("[data-closing-cash]").setValue("100.000")
		await flushPromises()
		expect(wrapper.find("[data-cash-diff]").text()).toContain("Rp 0")
		expect(wrapper.find("[data-cash-diff]").text()).not.toContain("+Rp 0")
		expect(wrapper.find("[data-cash-diff]").text()).not.toContain("-Rp 0")

		await wrapper.find("[data-shift-form]").trigger("submit")
		await wrapper.setProps({ open: false })
		await flushPromises()

		closeDeferred.resolve(jsonResponse({ message: makeShiftSummary({ status: "Closed" }) }))
		await flushPromises()

		expect(auth.activeShift).toBeNull()
		expect(wrapper.emitted("completed")).toBeUndefined()
	})
})

describe("AppShell shift trigger and cashier classes", () => {
	beforeEach(() => {
		window.boot = { csrf_token: "csrf-test-123", user: "kasir@example.com" }
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	async function mountShellAt(path, activeShift = null) {
		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(
			makeContext("POS 2 Cashier", {
				active_outlet: { name: "OUT-2", outlet_name: "Outlet Training", is_training: 1 },
				active_shift: activeShift,
			}),
		)
		const router = createAppRouter(createMemoryHistory())
		await router.push(path)
		await router.isReady()
		const wrapper = mount(AppShell, {
			global: { plugins: [pinia, router], stubs: { Teleport: true } },
			slots: { default: "<div>Page</div>" },
		})
		await flushPromises()
		return { wrapper, auth, router }
	}

	test("applies template-application on Cashier route only and opens shift dialog from pill button", async () => {
		const cashier = await mountShellAt("/cashier", null)
		expect(cashier.wrapper.find(".shell-root").classes()).toContain("template-application")
		expect(cashier.wrapper.find(".shell-root").classes()).toContain("is-cashier-route")

		const badge = cashier.wrapper.find("[data-training-badge]")
		expect(badge.attributes("aria-label")).toBe("MODE TRAINING")
		expect(badge.attributes("role")).toBe("status")

		const pill = cashier.wrapper.find("[data-shift-pill]")
		expect(pill.element.tagName).toBe("BUTTON")
		await pill.trigger("click")
		await flushPromises()
		expect(cashier.wrapper.find("[data-opening-cash]").exists()).toBe(true)

		await cashier.router.push("/")
		await flushPromises()
		expect(cashier.wrapper.find(".shell-root").classes()).not.toContain("template-application")
		expect(cashier.wrapper.find(".shell-root").classes()).not.toContain("is-cashier-route")
	})

	test("clicking open shift pill opens close mode dialog", async () => {
		const summary = makeShiftSummary()
		fetch.mockResolvedValueOnce(jsonResponse({ message: summary }))
		const open = await mountShellAt("/", summary)
		await open.wrapper.find("[data-shift-pill]").trigger("click")
		await flushPromises()
		expect(open.wrapper.find("[data-closing-cash]").exists()).toBe(true)
	})

	test("closing shift from AppShell keeps confirmation view open without extra get_shift_summary call", async () => {
		const summary = makeShiftSummary()
		const closed = makeShiftSummary({
			status: "Closed",
			closing_cash: 350000,
			cash_difference: 0,
			closed_at: "2026-12-21 16:00:00",
		})
		fetch
			.mockResolvedValueOnce(jsonResponse({ message: summary }))
			.mockResolvedValueOnce(jsonResponse({ message: closed }))

		const { wrapper, auth } = await mountShellAt("/", summary)
		await wrapper.find("[data-shift-pill]").trigger("click")
		await flushPromises()

		await wrapper.find("[data-closing-cash]").setValue("350.000")
		await wrapper.find("[data-shift-form]").trigger("submit")
		await flushPromises()

		expect(auth.activeShift).toBeNull()
		expect(wrapper.find("[data-print-closing]").exists()).toBe(true)
		expect(wrapper.text()).toContain("Shift Berhasil Ditutup")
		const summaryCalls = fetch.mock.calls.filter(([url]) =>
			url.endsWith("ropi_pos_2.api.shifts.get_shift_summary"),
		)
		expect(summaryCalls).toHaveLength(1)
	})

	test("AppShell closes shift dialog on outlet switch and on logout", async () => {
		const { wrapper, auth } = await mountShellAt("/", null)
		await wrapper.find("[data-shift-pill]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-opening-cash]").exists()).toBe(true)

		auth.activeOutlet = { name: "OUT-1", outlet_name: "Outlet Utama", is_training: 0 }
		await flushPromises()
		expect(wrapper.find("[data-opening-cash]").exists()).toBe(false)

		await wrapper.find("[data-shift-pill]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-opening-cash]").exists()).toBe(true)

		fetch.mockResolvedValueOnce(jsonResponse({ message: { ok: true } }))
		await wrapper.find("[data-user-menu-toggle]").trigger("click")
		await wrapper.find("[data-logout-btn]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-opening-cash]").exists()).toBe(false)
	})
})

describe("ReportsShiftsPage", () => {
	beforeEach(() => {
		window.boot = { csrf_token: "csrf-test-123", user: "manager@example.com" }
		vi.stubGlobal("fetch", vi.fn())
		printShiftClosing.mockReset()
		printShiftHistoryReport.mockReset()
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	async function mountPage() {
		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(makeContext("POS 2 Manager"))
		const wrapper = mount(ReportsShiftsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()
		return { wrapper, auth }
	}

	function makeShiftReportPayload(shiftList) {
		return {
			outlet: "OUT-1",
			outlet_name: "Outlet Utama",
			date_from: "2026-11-23",
			date_to: "2026-12-22",
			summary: {
				shift_count: shiftList.length,
				open_count: shiftList.filter((s) => s.status === "Open").length,
				closed_count: shiftList.filter((s) => s.status === "Closed").length,
				total_orders: shiftList.reduce((acc, s) => acc + Number(s.total_orders || 0), 0),
				total_net_sales: shiftList.reduce((acc, s) => acc + Number(s.total_net_sales || 0), 0),
				total_opening_cash: shiftList.reduce((acc, s) => acc + Number(s.opening_cash || 0), 0),
				total_cash_difference: shiftList.reduce((acc, s) => acc + Number(s.cash_difference || 0), 0),
				diff_shift_count: shiftList.filter((s) => Number(s.cash_difference || 0) !== 0).length,
			},
			daily_sales: [{ date: "2026-12-20", net_sales: 250000 }],
			payment_breakdown: [{ payment_method_name: "Tunai", payment_category: "Tunai", order_count: 2, net_amount: 250000 }],
			shifts: shiftList,
		}
	}

	test("loads shift report with KPIs & charts, applies filters, opens detail modal with print, and handles force-close", async () => {
		const openShift = makeShiftSummary({ name: "SHIFT-OPEN", status: "Open" })
		const closedShift = makeShiftSummary({
			name: "SHIFT-CLOSED",
			status: "Closed",
			closed_at: "2026-12-20 18:00:00",
			closing_cash: 360000,
			cash_difference: 10000,
		})
		const openDetail = {
			...openShift,
			orders: [
				{
					name: "ORD-1",
					order_no: "OUT-1-20261220-0001",
					order_datetime: "2026-12-20 09:15:00",
					status: "Paid",
					payment_method_name: "Tunai",
					grand_total: 45000,
				},
			],
		}
		fetch
			.mockResolvedValueOnce(jsonResponse({ message: makeShiftReportPayload([openShift, closedShift]) }))
			.mockResolvedValueOnce(jsonResponse({ message: makeShiftReportPayload([openShift]) }))
			.mockResolvedValueOnce(jsonResponse({ message: openDetail }))
			.mockResolvedValueOnce(jsonResponse({ message: openShift }))
			.mockResolvedValueOnce(jsonResponse({ message: { ...openShift, status: "Closed" } }))
			.mockResolvedValueOnce(jsonResponse({ message: makeShiftReportPayload([closedShift]) }))
		printShiftClosing.mockResolvedValueOnce({ ok: true })
		printShiftHistoryReport.mockResolvedValueOnce({ ok: true })

		const { wrapper } = await mountPage()
		expect(wrapper.text()).toContain("Siti Rahma")
		expect(wrapper.text()).not.toContain("SHIFT-OPEN")
		expect(wrapper.text()).not.toContain("SHIFT-CLOSED")
		expect(wrapper.find("[data-shift-kpi-count]").text()).toContain("2")
		expect(wrapper.find("[data-report-bar-chart]").exists()).toBe(true)
		expect(wrapper.find("[data-report-donut-chart]").exists()).toBe(true)

		// Header Cetak Laporan prints through printService (works on Android APK & Web).
		await wrapper.find("[data-print-report]").trigger("click")
		await flushPromises()
		expect(printShiftHistoryReport).toHaveBeenCalledTimes(1)

		await wrapper.find('[data-period-preset="7d"]').trigger("click")
		await flushPromises()
		expect(lastCallArgs("ropi_pos_2.api.shifts.get_shift_report")).toMatchObject({
			outlet: "OUT-1",
		})

		await wrapper.find('[data-shift-row="SHIFT-OPEN"]').trigger("click")
		await flushPromises()
		const detailDialog = wrapper.find("[data-shift-detail-dialog]")
		expect(detailDialog.find(".shift-meta-grid").exists()).toBe(true)
		expect(detailDialog.text()).toContain("Siti Rahma")
		expect(detailDialog.text()).toContain("OUT-1-20261220-0001")
		expect(detailDialog.text()).not.toContain("SHIFT-OPEN")

		await wrapper.find("[data-detail-print]").trigger("click")
		await flushPromises()
		expect(printShiftClosing).toHaveBeenCalledWith(openDetail, openDetail.outlet_info)

		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		await wrapper.find("[data-force-close-detail]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-closing-notes]").setValue("Ditutup manajer")
		await wrapper.find("[data-shift-form]").trigger("submit")
		await flushPromises()

		expect(lastCallArgs("ropi_pos_2.api.shifts.force_close_shift")).toMatchObject({
			outlet: "OUT-1",
			shift: "SHIFT-OPEN",
			closing_notes: "Ditutup manajer",
		})
		expect(wrapper.text()).not.toContain("{name}")
		expect(wrapper.text()).not.toContain("{cashier}")
	})

	test("guards against stale get_shift_report responses when switching outlet", async () => {
		const out1Deferred = makeDeferred()
		const out2Deferred = makeDeferred()
		fetch
			.mockReturnValueOnce(out1Deferred.promise)
			.mockReturnValueOnce(out2Deferred.promise)

		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(makeContext("POS 2 Manager"))

		const wrapper = mount(ReportsShiftsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Cabang", is_training: 1 }
		await flushPromises()

		out2Deferred.resolve(
			jsonResponse({
				message: makeShiftReportPayload([makeShiftSummary({ name: "SHIFT-OUT2", cashier_name: "Kasir Dua" })]),
			}),
		)
		await flushPromises()
		expect(wrapper.text()).toContain("Kasir Dua")

		out1Deferred.resolve(
			jsonResponse({
				message: makeShiftReportPayload([makeShiftSummary({ name: "SHIFT-OUT1", cashier_name: "Kasir Lama" })]),
			}),
		)
		await flushPromises()
		expect(wrapper.text()).toContain("Kasir Dua")
		expect(wrapper.text()).not.toContain("Kasir Lama")
	})

	test("clears previous outlet shifts immediately when switching to an outlet whose get_shift_report fails", async () => {
		fetch
			.mockResolvedValueOnce(
				jsonResponse({
					message: makeShiftReportPayload([makeShiftSummary({ name: "SHIFT-OUT1", cashier_name: "Kasir Satu" })]),
				}),
			)
			.mockRejectedValueOnce(new Error("Gagal memuat OUT-2."))

		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(makeContext("POS 2 Manager"))

		const wrapper = mount(ReportsShiftsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()
		expect(wrapper.text()).toContain("Kasir Satu")

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Cabang", is_training: 1 }
		await flushPromises()
		expect(wrapper.text()).not.toContain("Kasir Satu")
		expect(wrapper.find('[role="alertdialog"]').text()).toContain("Gagal memuat OUT-2.")
		wrapper.unmount()
	})
})
