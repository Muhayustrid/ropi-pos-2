import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { createMemoryHistory, createRouter } from "vue-router"
import ShiftActionDialogs from "@/components/shifts/ShiftActionDialogs.vue"
import CashierPage from "@/pages/CashierPage.vue"
import TransactionsPage from "@/pages/TransactionsPage.vue"
import { useAuthStore } from "@/stores/auth"
import { useCartStore } from "@/stores/cart"

vi.mock("@/utils/print/printService", async (importOriginal) => {
	const actual = await importOriginal()
	return {
		...actual,
		printShiftClosing: vi.fn(),
		printCustomerReceipt: vi.fn().mockResolvedValue({ ok: true }),
		printKitchenSlip: vi.fn().mockResolvedValue({ ok: true }),
	}
})

import { DEVICE_SETTINGS_KEY, printShiftClosing } from "@/utils/print/printService"

function jsonResponse(body, status = 200) {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json" },
	})
}

function parseUrlMethod(url) {
	return String(url).replace(/^\/api\/method\//, "").split("?")[0]
}

function parseBody(init) {
	return init?.body ? JSON.parse(init.body) : {}
}

function makeAuthContext(roleLevel = "POS 2 Outlet Admin", overrides = {}) {
	const outlet = {
		name: "OUT-1",
		outlet_name: "Outlet Utama",
		is_training: 0,
		require_shift: 1,
		enable_shift_slots: 1,
		enable_blind_closing: 0,
		...(overrides.active_outlet || {}),
	}
	return {
		user: {
			name: "user@example.com",
			full_name: "Admin Outlet",
			email: "user@example.com",
			role_level: roleLevel,
			all_outlets: roleLevel === "POS 2 Admin",
			is_global_admin: roleLevel === "POS 2 Admin",
			is_system_manager: false,
		},
		outlets: [outlet],
		active_outlet: outlet,
		active_shift: overrides.active_shift ?? null,
		outlet_open_shift: overrides.outlet_open_shift ?? null,
		server_now: "2026-12-28 09:00:00",
		csrf_token: "csrf-ph3-123",
	}
}

describe("Tahap 3 — POSNext Shift Lifecycle, Draft/Open Bill & Manajemen Faktur", () => {
	beforeEach(() => {
		window.boot = { csrf_token: "csrf-ph3-123", user: "user@example.com" }
		localStorage.clear()
		vi.stubGlobal("fetch", vi.fn())
		printShiftClosing.mockReset()
	})

	afterEach(() => {
		delete window.boot
		localStorage.clear()
		vi.unstubAllGlobals()
	})

	test("ShiftActionDialogs open mode loads shift slots without carrying over previous shift cash", async () => {
		const calls = []
		fetch.mockImplementation((url, init) => {
			const method = parseUrlMethod(url)
			const body = parseBody(init)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.shifts.get_opening_context") {
				return Promise.resolve(
					jsonResponse({
						message: {
							outlet: { name: "OUT-1", outlet_name: "Outlet Utama", enable_shift_slots: 1 },
							server_now: "2026-12-28 14:30:00",
							active_shift: null,
							can_open: true,
							can_join: false,
							slots: [
								{ slot_name: "Shift Pagi", start_time: "06:00", end_time: "14:00", is_suggested: false },
								{ slot_name: "Shift Sore", start_time: "14:00", end_time: "22:00", is_suggested: true },
							],
							pending_transferred_drafts: 2,
						},
					}),
				)
			}
			if (method === "ropi_pos_2.api.shifts.open_shift") {
				return Promise.resolve(
					jsonResponse({
						message: {
							name: "SHF-SORE",
							outlet: "OUT-1",
							shift_label: "Shift Sore",
							shift_slot: "Shift Sore",
							opening_cash: 150000,
							status: "Open",
						},
					}),
				)
			}
			return Promise.resolve(jsonResponse({ message: {} }))
		})

		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(makeAuthContext("POS 2 Cashier"))

		const wrapper = mount(ShiftActionDialogs, {
			props: { open: true, mode: "open", outlet: "OUT-1", loadOpeningContext: true },
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find("[data-handover-card]").exists()).toBe(false)
		expect(wrapper.find("[data-handover-diff]").exists()).toBe(false)
		expect(wrapper.find("[data-transferred-drafts-notice]").text()).toContain("2")
		expect(wrapper.find('[data-shift-slot="Shift Sore"]').attributes("aria-pressed")).toBe("true")
		// Free-text shift label input is hidden when configured shift slots are active.
		expect(wrapper.find("[data-shift-label]").exists()).toBe(false)

		await wrapper.find("[data-opening-cash]").setValue("150000")
		await wrapper.find("[data-shift-form]").trigger("submit")
		await flushPromises()

		const openCall = calls.find((c) => c.method === "ropi_pos_2.api.shifts.open_shift")
		expect(openCall.body).toEqual({
			outlet: "OUT-1",
			opening_cash: 150000,
			shift_label: "Shift Sore",
			shift_slot: "Shift Sore",
		})
		expect(auth.activeShift?.name).toBe("SHF-SORE")
	})

	test("ShiftActionDialogs enforces require_opening_cash per configured slot and allows blank when optional", async () => {
		const calls = []
		fetch.mockImplementation((url, init) => {
			const method = parseUrlMethod(url)
			const body = parseBody(init)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.shifts.get_opening_context") {
				return Promise.resolve(
					jsonResponse({
						message: {
							outlet: { name: "OUT-1", outlet_name: "Outlet Utama", enable_shift_slots: 0 },
							server_now: "2026-12-28 08:15:00",
							active_shift: null,
							can_open: true,
							can_join: false,
							handover: null,
							slot_source: "global",
							slots: [
								{
									slot_name: "Shift 1",
									start_time: "07:00",
									end_time: "15:00",
									require_opening_cash: 1,
									is_suggested: true,
								},
								{
									slot_name: "Shift Malam",
									start_time: "22:00",
									end_time: "06:00",
									require_opening_cash: 0,
									is_suggested: false,
								},
							],
							pending_transferred_drafts: 0,
						},
					}),
				)
			}
			if (method === "ropi_pos_2.api.shifts.open_shift") {
				return Promise.resolve(
					jsonResponse({
						message: {
							name: "SHF-OPT",
							outlet: "OUT-1",
							shift_label: body.shift_slot,
							shift_slot: body.shift_slot,
							opening_cash: body.opening_cash,
							status: "Open",
						},
					}),
				)
			}
			return Promise.resolve(jsonResponse({ message: {} }))
		})

		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(makeAuthContext("POS 2 Cashier"))

		const wrapper = mount(ShiftActionDialogs, {
			props: { open: true, mode: "open", outlet: "OUT-1", loadOpeningContext: true },
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		// Shift 1 has require_opening_cash=1 and no handover -> blank cash blocks submission.
		expect(wrapper.find("[data-shift-label]").exists()).toBe(false)
		await wrapper.find("[data-shift-form]").trigger("submit")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.shifts.open_shift")).toBe(false)
		expect(wrapper.text()).toContain("Modal awal wajib diisi")

		// Switching to Shift Malam (require_opening_cash=0) allows blank cash (defaults to 0).
		await wrapper.find('[data-shift-slot="Shift Malam"]').trigger("click")
		await wrapper.find("[data-shift-form]").trigger("submit")
		await flushPromises()
		const openCall = calls.find((c) => c.method === "ropi_pos_2.api.shifts.open_shift")
		expect(openCall.body).toEqual({
			outlet: "OUT-1",
			opening_cash: 0,
			shift_label: "Shift Malam",
			shift_slot: "Shift Malam",
		})
	})

	test("ShiftActionDialogs open mode shows Join Active Shift for Admin Outlet when drawer is occupied", async () => {
		fetch.mockImplementation((url) => {
			const method = parseUrlMethod(url)
			if (method === "ropi_pos_2.api.shifts.get_opening_context") {
				return Promise.resolve(
					jsonResponse({
						message: {
							outlet: { name: "OUT-1" },
							server_now: "2026-12-28 09:10:00",
							active_shift: {
								name: "SHF-ACTIVE",
								cashier: "kasir1@example.com",
								cashier_name: "Kasir Satu",
								shift_label: "Shift Pagi",
								is_owner: false,
								is_joined: false,
							},
							can_open: false,
							can_join: true,
							handover: null,
							slots: [],
						},
					}),
				)
			}
			if (method === "ropi_pos_2.api.shifts.join_shift") {
				return Promise.resolve(
					jsonResponse({
						message: {
							name: "SHF-ACTIVE",
							outlet: "OUT-1",
							cashier: "kasir1@example.com",
							shift_label: "Shift Pagi",
							is_joined: true,
							status: "Open",
						},
					}),
				)
			}
			return Promise.resolve(jsonResponse({ message: {} }))
		})

		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(makeAuthContext("POS 2 Outlet Admin"))

		const wrapper = mount(ShiftActionDialogs, {
			props: { open: true, mode: "open", outlet: "OUT-1", loadOpeningContext: true },
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find("[data-occupied-shift-card]").text()).toContain("Kasir Satu")
		await wrapper.find("[data-join-active-shift]").trigger("click")
		await flushPromises()

		expect(auth.activeShift?.name).toBe("SHF-ACTIVE")
		expect(auth.activeShift?.is_joined).toBe(true)
	})

	test("ShiftActionDialogs close mode handles blind closing, pending draft resolution, collapsible orders, cash expenses, and EOD print-failure recovery", async () => {
		localStorage.setItem(DEVICE_SETTINGS_KEY, JSON.stringify({ auto_print_receipt: true }))
		printShiftClosing.mockRejectedValueOnce(new Error("Printer thermal offline."))

		const calls = []
		const openSummary = {
			name: "SHF-1",
			outlet: "OUT-1",
			cashier: "kasir1@example.com",
			cashier_name: "Kasir Satu",
			shift_label: "Shift Pagi",
			status: "Open",
			opened_at: "2026-12-28 08:00:00",
			opening_cash: 100000,
			total_cash_expenses: 15000,
			cash_expenses: [
				{ name: "EXP-1", description: "Beli es batu", category_name: "Operasional", amount: 15000 },
			],
			expected_cash: null,
			blind_closing: true,
			total_orders: 1,
			total_gross_sales: 45000,
			total_discounts: 0,
			total_voids: 0,
			total_returns: 0,
			total_net_sales: 45000,
			payments: [{ payment_method_name: "Tunai", payment_category: "Tunai", order_count: 1, total_amount: 45000 }],
			orders: [{ name: "ORD-1", order_no: "OUT-1-0001", payment_method_name: "Tunai", grand_total: 45000 }],
			pending_drafts: [{ name: "DRF-1", order_no: "OUT-1-DRF-0001", table_label: "Meja 4", grand_total: 30000 }],
			pending_draft_count: 1,
		}
		const closedRes = {
			...openSummary,
			status: "Closed",
			blind_closing: false,
			expected_cash: 130000,
			closing_cash: 130000,
			cash_difference: 0,
			pending_drafts: [],
			pending_draft_count: 0,
		}

		fetch.mockImplementation((url, init) => {
			const method = parseUrlMethod(url)
			const body = parseBody(init)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.shifts.get_shift_summary") {
				return Promise.resolve(jsonResponse({ message: openSummary }))
			}
			if (method === "ropi_pos_2.api.shifts.close_shift") {
				return Promise.resolve(jsonResponse({ message: closedRes }))
			}
			return Promise.resolve(jsonResponse({ message: {} }))
		})

		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(makeAuthContext("POS 2 Cashier", { active_shift: openSummary }))

		const wrapper = mount(ShiftActionDialogs, {
			props: { open: true, mode: "close", outlet: "OUT-1", shift: openSummary },
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		// Blind closing hides expected cash & live diff before close in compact Tutup Kasir mode.
		expect(wrapper.find("[data-shift-summary-compact]").exists()).toBe(true)
		expect(wrapper.find("[data-expected-cash-box]").exists()).toBe(false)
		expect(wrapper.find("[data-blind-closing-box]").exists()).toBe(true)
		expect(wrapper.find("[data-cash-diff]").exists()).toBe(false)
		expect(wrapper.find("[data-closing-expenses-list]").text()).toContain("Beli es batu")

		// Quiet unboxed orders disclosure link toggles open cleanly.
		expect(wrapper.find("[data-closing-orders-list]").exists()).toBe(false)
		expect(wrapper.find("[data-closing-orders-toggle]").text()).toContain("Lihat daftar faktur (1)")
		await wrapper.find("[data-closing-orders-toggle]").trigger("click")
		expect(wrapper.find("[data-closing-orders-list]").text()).toContain("OUT-1-0001")

		// Submit stays disabled while pending drafts have no chosen action.
		await wrapper.find("[data-closing-cash]").setValue("130.000")
		await flushPromises()
		expect(wrapper.find("[data-shift-submit]").attributes("disabled")).toBeDefined()

		await wrapper.find('[data-draft-action="transfer_next_shift"]').trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-shift-submit]").attributes("disabled")).toBeUndefined()

		await wrapper.find("[data-shift-form]").trigger("submit")
		await flushPromises()

		const closeCall = calls.find((c) => c.method === "ropi_pos_2.api.shifts.close_shift")
		expect(closeCall.body).toMatchObject({
			outlet: "OUT-1",
			shift: "SHF-1",
			closing_cash: 130000,
			draft_action: "transfer_next_shift",
		})
		// Auto-print failed -> Print Recovery panel shown with retry action, while shift is closed.
		expect(auth.activeShift).toBeNull()
		expect(wrapper.find("[data-print-recovery-panel]").text()).toContain("Printer thermal offline.")
		expect(wrapper.find("[data-print-closing]").text()).toContain("Cetak Ulang Struk EOD")
		expect(wrapper.find("[data-expected-cash-box]").text()).toContain("Rp 130.000")
	})

	test("CashierPage saves Draft/Open Bill and pays Draft via pay_draft_order", async () => {
		const calls = []
		const savedDraft = {
			name: "DRF-001",
			order_no: "OUT-1-DRF-20261228-0001",
			status: "Draft",
			table_label: "Meja 4",
			buyer_name: "",
			grand_total: 15000,
			item_count: 1,
			order_datetime: "2026-12-28 09:15:00",
			items: [
				{
					name: "OI-1",
					product: "P-1",
					is_package: 0,
					item_name_snapshot: "Roti Kopi",
					qty: 1,
					unit_price: 15000,
					line_total: 15000,
					item_note: "",
					package_selections: [],
				},
			],
		}
		fetch.mockImplementation((url, init) => {
			const method = parseUrlMethod(url)
			const body = parseBody(init)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.cashier.get_catalog") {
				return Promise.resolve(
					jsonResponse({
						message: {
							outlet: { name: "OUT-1", outlet_name: "Outlet Utama", require_shift: 1 },
							active_shift: { name: "SHF-1", shift_label: "Pagi", status: "Open" },
							categories: [{ name: "CAT-1", category_name: "Roti" }],
							products: [
								{ name: "P-1", product_name: "Roti Kopi", category: "CAT-1", price: 15000, track_stock: 1, current_stock: 10, is_active: 1 },
							],
							packages: [],
							payment_methods: [{ name: "PM-1", method_name: "Tunai", payment_category: "Tunai", is_default: 1, is_active: 1 }],
							active_promos: [],
							draft_count: 0,
						},
					}),
				)
			}
			if (method === "ropi_pos_2.api.cashier.preview_checkout") {
				return Promise.resolve(jsonResponse({ message: { subtotal: 15000, grand_total: 15000, discount_amount: 0, stock_warnings: [] } }))
			}
			if (method === "ropi_pos_2.api.cashier.save_draft_order") {
				return Promise.resolve(jsonResponse({ message: { order: savedDraft } }))
			}
			if (method === "ropi_pos_2.api.cashier.list_draft_orders") {
				return Promise.resolve(jsonResponse({ message: [savedDraft] }))
			}
			if (method === "ropi_pos_2.api.cashier.pay_draft_order") {
				return Promise.resolve(
					jsonResponse({
						message: {
							order: { ...savedDraft, status: "Paid", order_no: "OUT-1-20261228-0001", payment_category: "Tunai", payment_method_name: "Tunai", tender_amount: 20000, change_amount: 5000 },
							idempotent_replay: false,
						},
					}),
				)
			}
			return Promise.resolve(jsonResponse({ message: {} }))
		})

		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(
			makeAuthContext("POS 2 Cashier", {
				active_shift: { name: "SHF-1", shift_label: "Pagi", status: "Open" },
			}),
		)
		const cart = useCartStore()

		const wrapper = mount(CashierPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-product-card="P-1"]').trigger("click")
		await flushPromises()
		await wrapper.find("[data-draft-table-input]").setValue("Meja 4")
		const draftBtn = wrapper.find("[data-cashier-save-draft-btn]")
		expect(draftBtn.find(".ms").text().trim()).toBe("draft")
		expect(draftBtn.text()).toContain("Draft")
		expect(draftBtn.text()).not.toContain("Simpan Draft")
		expect(draftBtn.attributes("aria-label")).toBe("Simpan sebagai draft")
		await draftBtn.trigger("click")
		await flushPromises()

		expect(calls.some((c) => c.method === "ropi_pos_2.api.cashier.save_draft_order")).toBe(true)
		expect(cart.items).toHaveLength(0)
		expect(wrapper.find("[data-draft-count-badge]").text()).toBe("1")

		// Open Drafts dialog -> click Pay -> Checkout submits via pay_draft_order!
		await wrapper.find("[data-tool-drafts]").trigger("click")
		await flushPromises()
		expect(wrapper.find('[data-draft-row="DRF-001"]').text()).toContain("Meja 4")

		await wrapper.find('[data-draft-pay="DRF-001"]').trigger("click")
		await flushPromises()
		expect(cart.activeDraftName).toBe("DRF-001")

		await wrapper.find("[data-checkout-tender]").setValue("20.000")
		await flushPromises()
		await wrapper.find("[data-checkout-submit]").trigger("click")
		await flushPromises()
		const payCall = calls.find((c) => c.method === "ropi_pos_2.api.cashier.pay_draft_order")
		expect(payCall).toBeTruthy()
		expect(payCall.body.order).toBe("DRF-001")
	})

	test("TransactionsPage shows Draf tab, excludes Draft from sales total, and exposes Resume/Delete in detail drawer", async () => {
		const router = createRouter({
			history: createMemoryHistory(),
			routes: [
				{ path: "/", component: { template: "<div />" } },
				{ path: "/transactions", component: TransactionsPage },
			],
		})
		await router.push("/transactions")
		await router.isReady()

		const draftRow = {
			name: "DRF-9",
			order_no: "OUT-1-DRF-0009",
			status: "Draft",
			table_label: "Meja 9",
			buyer_name: "Ibu Ani",
			grand_total: 45000,
			order_datetime: "2026-12-28 10:00:00",
			shift_label: "Shift Pagi",
			shift_slot: "Shift Pagi",
			is_return: 0,
		}
		const paidRow = {
			name: "ORD-9",
			order_no: "OUT-1-0009",
			status: "Paid",
			table_label: "",
			buyer_name: "Budi",
			grand_total: 20000,
			order_datetime: "2026-12-28 09:30:00",
			shift_label: "Shift Pagi",
			shift_slot: "Shift Pagi",
			payment_method_name: "Tunai",
			is_return: 0,
		}

		fetch.mockImplementation((url) => {
			const method = parseUrlMethod(url)
			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (method === "ropi_pos_2.api.orders.list_orders") {
				return Promise.resolve(jsonResponse({ message: [draftRow, paidRow] }))
			}
			if (method === "ropi_pos_2.api.orders.get_order_detail") {
				return Promise.resolve(jsonResponse({ message: { ...draftRow, items: [] } }))
			}
			return Promise.resolve(jsonResponse({ message: {} }))
		})

		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(makeAuthContext("POS 2 Outlet Admin"))

		const wrapper = mount(TransactionsPage, {
			global: { plugins: [pinia, router], stubs: { Teleport: true } },
		})
		await flushPromises()

		// Total sales KPI counts ONLY Paid (Rp 20.000), never Draft (Rp 45.000).
		expect(wrapper.find("[data-stat-sales]").text()).toContain("Rp 20.000")
		expect(wrapper.find('[data-status-tab="Draft"]').text()).toContain("1")

		await wrapper.find('[data-status-tab="Draft"]').trigger("click")
		await flushPromises()
		expect(wrapper.find('[data-order-row="DRF-9"]').exists()).toBe(true)
		expect(wrapper.find('[data-order-row="ORD-9"]').exists()).toBe(false)

		await wrapper.find('[data-order-row="DRF-9"]').trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-detail-resume-draft]").exists()).toBe(true)
		expect(wrapper.find("[data-detail-delete-draft]").exists()).toBe(true)

		await wrapper.find("[data-detail-resume-draft]").trigger("click")
		await flushPromises()
		expect(router.currentRoute.value.fullPath).toBe("/cashier?draft=DRF-9")
	})

	test("ShiftActionDialogs close mode allows Cashier to record a shift cash expense and reloads summary", async () => {
		let summaryCalls = 0
		const calls = []
		fetch.mockImplementation((url, opts) => {
			const method = parseUrlMethod(url)
			const body = opts?.body ? JSON.parse(opts.body) : {}
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.shifts.get_shift_summary") {
				summaryCalls += 1
				const hasExpense = summaryCalls > 1
				return Promise.resolve(
					jsonResponse({
						message: {
							name: "SHF-EXP",
							outlet: "OUT-1",
							status: "Open",
							cashier: "kasir@example.com",
							cashier_name: "Kasir Uji",
							opening_cash: 200000,
							expected_cash: hasExpense ? 185000 : 200000,
							total_cash_expenses: hasExpense ? 15000 : 0,
							cash_expenses: hasExpense
								? [{ name: "EXP-1", description: "Beli es batu", category_name: "Operasional", amount: 15000 }]
								: [],
							expense_categories: [{ name: "CAT-OPS", category_name: "Operasional" }],
							payments: [],
							orders: [],
							pending_drafts: [],
							blind_closing: false,
						},
					}),
				)
			}
			if (method === "ropi_pos_2.api.shifts.record_shift_expense") {
				return Promise.resolve(jsonResponse({ message: { name: "EXP-1" } }))
			}
			return Promise.resolve(jsonResponse({ message: {} }))
		})

		const pinia = createPinia()
		setActivePinia(pinia)
		const auth = useAuthStore()
		auth.applyContext(makeAuthContext("POS 2 Cashier"))

		const wrapper = mount(ShiftActionDialogs, {
			props: { open: true, mode: "close", outlet: "OUT-1", shift: { name: "SHF-EXP" } },
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find("[data-closing-expenses-list]").exists()).toBe(false)
		const toggleBtn = wrapper.find("[data-toggle-shift-expense]")
		expect(toggleBtn.exists()).toBe(true)
		expect(toggleBtn.text()).toContain("+ Pengeluaran Kas")
		await toggleBtn.trigger("click")
		await flushPromises()

		await wrapper.find("[data-shift-expense-amount]").setValue("15000")
		await wrapper.find("[data-shift-expense-desc]").setValue("Beli es batu")
		await wrapper.find("[data-shift-expense-submit]").trigger("click")
		await flushPromises()

		const expCall = calls.find((c) => c.method === "ropi_pos_2.api.shifts.record_shift_expense")
		expect(expCall).toBeTruthy()
		expect(expCall.body).toEqual({
			outlet: "OUT-1",
			data: { category: "CAT-OPS", amount: 15000, description: "Beli es batu" },
		})
		expect(summaryCalls).toBe(2)
		expect(wrapper.text()).toContain("Beli es batu")
	})
})
