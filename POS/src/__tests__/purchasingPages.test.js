import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import PurchasingOrdersPage from "@/pages/PurchasingOrdersPage.vue"
import PurchasingReceiptsPage from "@/pages/PurchasingReceiptsPage.vue"
import PurchasingPayablesPage from "@/pages/PurchasingPayablesPage.vue"
import { useAuthStore } from "@/stores/auth"
import { canSyncPoToHq, safeProofUrl } from "@/utils/purchasingHelpers"

function jsonResponse(body, status = 200) {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json" },
	})
}

function parseMethodFromUrl(url) {
	return String(url).split("/api/method/")[1] || ""
}

function parseJsonBody(options) {
	if (options?.body instanceof FormData) {
		return options.body
	}
	return JSON.parse(options?.body || "{}")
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

function seedOutlet(outletName = "OUT-1", displayName = "Outlet Satu") {
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: "manager@example.com",
			full_name: "Manajer Uji",
			role_level: "POS 2 Manager",
		},
		outlets: [
			{ name: "OUT-1", outlet_name: "Outlet Satu" },
			{ name: "OUT-2", outlet_name: "Outlet Dua" },
		],
		active_outlet: {
			name: outletName,
			outlet_name: displayName,
		},
		csrf_token: "csrf-phase4-t5",
	})
	return auth
}

const SAMPLE_SUPPLIERS = [
	{
		name: "SUP-LOCAL",
		supplier_name: "CV Tepung Jaya",
		is_hq_supplier: 0,
		is_active: 1,
	},
	{
		name: "SUP-HQ",
		supplier_name: "Pusat Roti Ropi",
		is_hq_supplier: 1,
		is_active: 1,
	},
]

const SAMPLE_PRODUCTS = [
	{
		name: "PROD-1",
		product_name: "Tepung Terigu",
		hpp: 12000,
		hq_item_code: "HQ-TPG-01",
		is_active: 1,
	},
	{
		name: "PROD-2",
		product_name: "Coklat Batang",
		hpp: 25000,
		hq_item_code: "",
		is_active: 1,
	},
]

const SAMPLE_PO_DRAFT = {
	name: "PO-DOC-1",
	po_no: "OUT-1-PO-20261221-0001",
	outlet: "OUT-1",
	supplier: "SUP-LOCAL",
	supplier_name: "CV Tepung Jaya",
	order_date: "2026-12-21",
	expected_date: "2026-12-25",
	status: "Draft",
	receipt_status: "Belum",
	payment_status: "Belum Dibayar",
	grand_total: 120000,
	paid_amount: 0,
	outstanding_amount: 120000,
	notes: "Pesan rutin",
	is_hq_order: 0,
	hq_sync_status: "None",
	hq_sales_order: "",
	hq_so_status: "",
	hq_delivery_status: "",
	hq_invoice_status: "",
	hq_last_synced_at: null,
	hq_sync_error: "",
}

const SAMPLE_PO_HQ = {
	name: "PO-DOC-HQ",
	po_no: "OUT-1-PO-20261221-0002",
	outlet: "OUT-1",
	supplier: "SUP-HQ",
	supplier_name: "Pusat Roti Ropi",
	order_date: "2026-12-21",
	expected_date: "2026-12-24",
	status: "Ordered",
	receipt_status: "Sebagian",
	payment_status: "Belum Dibayar",
	grand_total: 240000,
	paid_amount: 0,
	outstanding_amount: 240000,
	notes: "Order mingguan HQ",
	is_hq_order: 1,
	hq_sync_status: "Failed",
	hq_sales_order: "SAL-ORD-2026-0009",
	hq_so_status: "Draft",
	hq_delivery_status: "",
	hq_invoice_status: "",
	hq_last_synced_at: "2026-12-21 10:00:00",
	hq_sync_error: "Timeout saat submit Sales Order",
}

const SAMPLE_PO_HQ_DETAIL = {
	...SAMPLE_PO_HQ,
	items: [
		{
			name: "POI-1",
			product: "PROD-1",
			item_name_snapshot: "Tepung Terigu",
			hq_item_code: "HQ-TPG-01",
			qty: 10,
			received_qty: 4,
			unit_cost: 12000,
			line_total: 120000,
		},
		{
			name: "POI-2",
			product: "PROD-2",
			item_name_snapshot: "Coklat Batang",
			hq_item_code: "",
			qty: 5,
			received_qty: 5,
			unit_cost: 24000,
			line_total: 120000,
		},
	],
	receipts: [
		{
			name: "PR-DOC-1",
			receipt_no: "OUT-1-PR-20261221-0001",
			receipt_date: "2026-12-21",
			status: "Posted",
			payment_status: "Belum Dibayar",
			grand_total: 48000,
			paid_amount: 0,
			outstanding_amount: 48000,
		},
	],
	payments: [],
}

describe("PurchasingOrdersPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		seedOutlet()
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("lists POs with HQ badge and applies filters", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: [SAMPLE_PO_DRAFT, SAMPLE_PO_HQ] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.text()).toContain("OUT-1-PO-20261221-0001")
		expect(wrapper.text()).toContain("OUT-1-PO-20261221-0002")
		expect(wrapper.findAll("[data-po-hq-badge]")).toHaveLength(1)
		expect(wrapper.text()).toContain("SAL-ORD-2026-0009")

		await wrapper.find("[data-filter-po-status]").setValue("Ordered")
		await flushPromises()
		expect(calls.filter((c) => c.method === "ropi_pos_2.api.purchasing.list_purchase_orders").at(-1).body).toMatchObject({
			outlet: "OUT-1",
			status: "Ordered",
		})

		await wrapper.find("[data-pn-filter-toggle]").trigger("click")
		await wrapper.find("[data-filter-po-supplier]").setValue("SUP-HQ")
		await wrapper.find("[data-filter-po-payment]").setValue("Belum Dibayar")
		await wrapper.find("[data-filter-po-date-from]").setValue("2026-12-01")
		await wrapper.find("[data-filter-po-date-to]").setValue("2026-12-31")
		await wrapper.find("[data-filter-po-hq-only]").setValue(true)
		await wrapper.find("[data-pn-filter-apply]").trigger("click")
		await flushPromises()

		expect(calls.filter((c) => c.method === "ropi_pos_2.api.purchasing.list_purchase_orders").at(-1).body).toMatchObject({
			outlet: "OUT-1",
			status: "Ordered",
			supplier: "SUP-HQ",
			payment_status: "Belum Dibayar",
			date_from: "2026-12-01",
			date_to: "2026-12-31",
			hq_only: 1,
		})
	})

	test("creates Draft PO, warns on missing HQ item code, validates expected_date, and edits Draft PO", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: [SAMPLE_PO_DRAFT] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.purchasing.get_purchase_order") {
				return jsonResponse({
					message: {
						...SAMPLE_PO_DRAFT,
						items: [
							{
								name: "POI-D1",
								product: "PROD-1",
								item_name_snapshot: "Tepung Terigu",
								hq_item_code: "HQ-TPG-01",
								qty: 10,
								received_qty: 0,
								unit_cost: 12000,
								line_total: 120000,
							},
						],
						receipts: [],
						payments: [],
					},
				})
			}
			if (method === "ropi_pos_2.api.purchasing.save_purchase_order") {
				return jsonResponse({ message: { ...SAMPLE_PO_DRAFT, name: "PO-NEW" } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-po]").trigger("click")
		await wrapper.find("[data-po-supplier]").setValue("SUP-HQ")
		await wrapper.find('[data-po-row-product="0"]').setValue("PROD-2")
		expect(wrapper.find("[data-hq-missing-code-warning]").exists()).toBe(true)
		expect(wrapper.find("[data-hq-missing-code-warning]").text()).toContain("Coklat Batang")

		await wrapper.find("[data-po-order-date]").setValue("2026-12-21")
		await wrapper.find("[data-po-expected-date]").setValue("2026-12-19")
		await wrapper.find('[data-po-row-qty="0"]').setValue("4")
		await wrapper.find("[data-po-form]").trigger("submit")
		await flushPromises()

		expect(calls.some((c) => c.method === "ropi_pos_2.api.purchasing.save_purchase_order")).toBe(false)
		expect(wrapper.text()).toContain("Tanggal perkiraan terima")

		await wrapper.find("[data-po-expected-date]").setValue("2026-12-25")
		await wrapper.find('[data-po-row-cost="0"]').setValue("26000")
		expect(wrapper.find("[data-po-grand-total]").text()).toContain("Rp 104.000")

		await wrapper.find("[data-po-form]").trigger("submit")
		await flushPromises()

		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.purchasing.save_purchase_order")
		expect(saveCall.body).toEqual({
			outlet: "OUT-1",
			data: {
				supplier: "SUP-HQ",
				order_date: "2026-12-21",
				expected_date: "2026-12-25",
				notes: "",
				items: [{ product: "PROD-2", qty: 4, unit_cost: 26000 }],
			},
		})

		// Edit Draft PO includes name
		await wrapper.find('[data-po-edit="PO-DOC-1"]').trigger("click")
		await flushPromises()
		await wrapper.find('[data-po-row-qty="0"]').setValue("12")
		await wrapper.find("[data-po-form]").trigger("submit")
		await flushPromises()

		const editSaveCall = calls
			.filter((c) => c.method === "ropi_pos_2.api.purchasing.save_purchase_order")
			.at(-1)
		expect(editSaveCall.body.data.name).toBe("PO-DOC-1")
		expect(editSaveCall.body.data.items).toEqual([
			{ product: "PROD-1", qty: 12, unit_cost: 12000 },
		])
	})

	test("submits Draft PO to Ordered and cancels PO via ConfirmDialog", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: [SAMPLE_PO_DRAFT] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.purchasing.submit_purchase_order") {
				return jsonResponse({ message: { ...SAMPLE_PO_DRAFT, status: "Ordered" } })
			}
			if (method === "ropi_pos_2.api.purchasing.cancel_purchase_order") {
				return jsonResponse({ message: { ...SAMPLE_PO_DRAFT, status: "Cancelled" } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-po-submit="PO-DOC-1"]').trigger("click")
		await flushPromises()
		expect(calls.find((c) => c.method === "ropi_pos_2.api.purchasing.submit_purchase_order").body).toEqual({
			outlet: "OUT-1",
			name: "PO-DOC-1",
		})

		await wrapper.find('[data-po-cancel="PO-DOC-1"]').trigger("click")
		expect(wrapper.find("[data-confirm]").exists()).toBe(true)
		await wrapper.find("[data-confirm]").trigger("click")
		await flushPromises()
		expect(calls.find((c) => c.method === "ropi_pos_2.api.purchasing.cancel_purchase_order").body).toEqual({
			outlet: "OUT-1",
			name: "PO-DOC-1",
		})
	})

	test("detail HQ panel handles sync_po_to_hq failure inline without losing PO and pulls HQ status", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: [SAMPLE_PO_HQ] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.purchasing.get_purchase_order") {
				return jsonResponse({ message: SAMPLE_PO_HQ_DETAIL })
			}
			if (method === "ropi_pos_2.api.purchasing.sync_po_to_hq") {
				return jsonResponse({
					message: {
						po: {
							...SAMPLE_PO_HQ_DETAIL,
							hq_sync_status: "Failed",
							hq_sync_error: "Koneksi HQ ditolak",
						},
						synced: false,
						already_existed: false,
						error: "Koneksi HQ ditolak",
					},
				})
			}
			if (method === "ropi_pos_2.api.purchasing.pull_hq_po_status") {
				return jsonResponse({
					message: {
						po: {
							...SAMPLE_PO_HQ_DETAIL,
							hq_sync_status: "Synced",
							hq_so_status: "To Deliver and Bill",
							hq_delivery_status: "Partly Delivered",
							hq_invoice_status: "Unbilled",
							hq_sync_error: "",
						},
						synced: true,
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Retry button visible even when hq_sales_order already exists because hq_sync_status === "Failed"
		expect(wrapper.find('[data-po-sync-hq="PO-DOC-HQ"]').exists()).toBe(true)
		expect(wrapper.find('[data-po-sync-hq="PO-DOC-HQ"]').text()).toContain("Kirim Ulang ke HQ")

		await wrapper.find('[data-po-detail="PO-DOC-HQ"]').trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-po-detail-dialog]").exists()).toBe(true)
		expect(wrapper.find("[data-hq-panel]").exists()).toBe(true)
		expect(wrapper.find("[data-hq-sync-error]").text()).toContain("Timeout saat submit Sales Order")

		await wrapper.find("[data-detail-sync-hq]").trigger("click")
		await flushPromises()

		// Still displays PO and updated inline error
		expect(wrapper.find("[data-po-detail-dialog]").exists()).toBe(true)
		expect(wrapper.find("[data-hq-sync-error]").text()).toContain("Koneksi HQ ditolak")

		await wrapper.find("[data-detail-pull-hq]").trigger("click")
		await flushPromises()

		expect(calls.find((c) => c.method === "ropi_pos_2.api.purchasing.pull_hq_po_status").body).toEqual({
			outlet: "OUT-1",
			name: "PO-DOC-HQ",
		})
		expect(wrapper.find("[data-hq-panel]").text()).toContain("To Deliver and Bill")
		expect(wrapper.find("[data-hq-panel]").text()).toContain("Partly Delivered")
	})

	test("outlet switch resets state synchronously and drops stale responses", async () => {
		const auth = useAuthStore()
		const staleDetail = deferred()
		const out2List = deferred()

		fetch.mockImplementation((url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				if (body.outlet === "OUT-1") {
					return Promise.resolve(jsonResponse({ message: [SAMPLE_PO_DRAFT] }))
				}
				return out2List.promise
			}
			if (method === "ropi_pos_2.api.purchasing.get_purchase_order") {
				return staleDetail.promise
			}
			return Promise.resolve(jsonResponse({ message: [] }))
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()
		expect(wrapper.text()).toContain("OUT-1-PO-20261221-0001")

		await wrapper.find('[data-po-detail="PO-DOC-1"]').trigger("click")
		expect(wrapper.find("[data-po-detail-dialog]").exists()).toBe(true)

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Dua" }
		await wrapper.vm.$nextTick()

		expect(wrapper.find("[data-po-detail-dialog]").exists()).toBe(false)
		expect(wrapper.text()).not.toContain("OUT-1-PO-20261221-0001")

		staleDetail.resolve(jsonResponse({ message: SAMPLE_PO_HQ_DETAIL }))
		await flushPromises()
		expect(wrapper.find("[data-po-detail-dialog]").exists()).toBe(false)

		out2List.resolve(
			jsonResponse({
				message: [
					{
						...SAMPLE_PO_DRAFT,
						name: "PO-OUT2",
						outlet: "OUT-2",
						po_no: "OUT-2-PO-20261221-0001",
					},
				],
			}),
		)
		await flushPromises()
		expect(wrapper.text()).toContain("OUT-2-PO-20261221-0001")
	})

	test("blocks concurrent submitDraftPo and clears formLoadingName when create interrupts edit", async () => {
		const submitA = deferred()
		const editDetail = deferred()
		const submitCalls = []
		const secondDraft = {
			...SAMPLE_PO_DRAFT,
			name: "PO-DOC-2",
			po_no: "OUT-1-PO-20261221-0003",
		}

		fetch.mockImplementation((url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return Promise.resolve(jsonResponse({ message: [SAMPLE_PO_DRAFT, secondDraft] }))
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return Promise.resolve(jsonResponse({ message: SAMPLE_SUPPLIERS }))
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(jsonResponse({ message: SAMPLE_PRODUCTS }))
			}
			if (method === "ropi_pos_2.api.purchasing.submit_purchase_order") {
				submitCalls.push(body)
				return submitA.promise
			}
			if (method === "ropi_pos_2.api.purchasing.get_purchase_order") {
				return editDetail.promise
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-po-submit="PO-DOC-1"]').trigger("click")
		await wrapper.vm.$nextTick()
		expect(wrapper.find('[data-po-submit="PO-DOC-2"]').attributes("disabled")).toBeDefined()
		await wrapper.find('[data-po-submit="PO-DOC-2"]').trigger("click")
		expect(submitCalls).toHaveLength(1)
		expect(submitCalls[0]).toEqual({ outlet: "OUT-1", name: "PO-DOC-1" })

		submitA.resolve(jsonResponse({ message: { ...SAMPLE_PO_DRAFT, status: "Ordered" } }))
		await flushPromises()

		// Interrupt pending openEditDialog with openCreateDialog
		await wrapper.find('[data-po-edit="PO-DOC-2"]').trigger("click")
		await wrapper.find("[data-create-po]").trigger("click")
		expect(wrapper.find("[data-po-form]").exists()).toBe(true)

		editDetail.resolve(
			jsonResponse({
				message: {
					...secondDraft,
					items: [],
					receipts: [],
					payments: [],
				},
			}),
		)
		await flushPromises()
		// Still shows Create PO (not overwritten by stale edit fetch), and PO-DOC-2 edit isn't stuck disabled
		expect(wrapper.text()).toContain("Buat PO")
		expect(wrapper.find('[data-po-edit="PO-DOC-2"]').attributes("disabled")).toBeUndefined()
	})

	test("disables row actions on PO-2 while PO-1 HQ sync is in flight", async () => {
		const syncPo1 = deferred()
		const poHq1 = { ...SAMPLE_PO_HQ, name: "PO-HQ-1", po_no: "OUT-1-PO-20261221-0010" }
		const poHq2 = { ...SAMPLE_PO_HQ, name: "PO-HQ-2", po_no: "OUT-1-PO-20261221-0011" }
		const syncCalls = []

		fetch.mockImplementation((url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return Promise.resolve(jsonResponse({ message: [poHq1, poHq2] }))
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return Promise.resolve(jsonResponse({ message: SAMPLE_SUPPLIERS }))
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(jsonResponse({ message: SAMPLE_PRODUCTS }))
			}
			if (method === "ropi_pos_2.api.purchasing.sync_po_to_hq") {
				syncCalls.push(body)
				return syncPo1.promise
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-po-sync-hq="PO-HQ-1"]').trigger("click")
		await wrapper.vm.$nextTick()

		expect(wrapper.find('[data-po-sync-hq="PO-HQ-2"]').attributes("disabled")).toBeDefined()
		expect(wrapper.find('[data-po-pull-hq="PO-HQ-2"]').attributes("disabled")).toBeDefined()
		expect(wrapper.find('[data-po-cancel="PO-HQ-2"]').attributes("disabled")).toBeDefined()
		await wrapper.find('[data-po-sync-hq="PO-HQ-2"]').trigger("click")
		expect(syncCalls).toHaveLength(1)
		expect(syncCalls[0]).toEqual({ outlet: "OUT-1", name: "PO-HQ-1" })

		syncPo1.resolve(
			jsonResponse({
				message: {
					po: { ...poHq1, hq_sync_status: "Synced", hq_sync_error: "" },
					synced: true,
					already_existed: false,
				},
			}),
		)
		await flushPromises()

		expect(wrapper.find('[data-po-sync-hq="PO-HQ-2"]').attributes("disabled")).toBeUndefined()
		expect(wrapper.find('[data-po-pull-hq="PO-HQ-2"]').attributes("disabled")).toBeUndefined()
		expect(wrapper.find('[data-po-cancel="PO-HQ-2"]').attributes("disabled")).toBeUndefined()
	})

	test("canSyncPoToHq strictly scopes to Ordered/Completed HQ POs", () => {
		expect(canSyncPoToHq({ is_hq_order: 1, status: "Draft", hq_sync_status: "Failed" })).toBe(false)
		expect(canSyncPoToHq({ is_hq_order: 1, status: "Cancelled", hq_sync_status: "Failed" })).toBe(false)
		expect(canSyncPoToHq({ is_hq_order: 0, status: "Ordered", hq_sync_status: "Failed" })).toBe(false)
		expect(canSyncPoToHq({ is_hq_order: 1, status: "Ordered", hq_sync_status: "Synced" })).toBe(false)
		expect(canSyncPoToHq({ is_hq_order: 1, status: "Ordered", hq_sync_status: "Failed" })).toBe(true)
		expect(canSyncPoToHq({ is_hq_order: 1, status: "Completed", hq_sync_status: "Pending" })).toBe(true)
	})
})

describe("PurchasingReceiptsPage", () => {
	const SAMPLE_RECEIPT = {
		name: "PR-DOC-1",
		receipt_no: "OUT-1-PR-20261221-0001",
		outlet: "OUT-1",
		supplier: "SUP-HQ",
		supplier_name: "Pusat Roti Ropi",
		purchase_order: "PO-DOC-HQ",
		po_no: "OUT-1-PO-20261221-0002",
		receipt_date: "2026-12-21",
		status: "Posted",
		payment_status: "Belum Dibayar",
		grand_total: 48000,
		paid_amount: 0,
		outstanding_amount: 48000,
		notes: "Pengiriman pertama",
	}

	beforeEach(() => {
		setActivePinia(createPinia())
		seedOutlet()
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("lists receipts and opens detail dialog", async () => {
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.purchasing.list_purchase_receipts") {
				return jsonResponse({ message: [SAMPLE_RECEIPT] })
			}
			if (method === "ropi_pos_2.api.purchasing.get_purchase_receipt") {
				return jsonResponse({
					message: {
						...SAMPLE_RECEIPT,
						items: [
							{
								name: "PRI-1",
								product: "PROD-1",
								product_name: "Tepung Terigu",
								po_item_ref: "POI-1",
								qty: 4,
								unit_cost: 12000,
								line_total: 48000,
							},
						],
					},
				})
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: [SAMPLE_PO_HQ] })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingReceiptsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.text()).toContain("OUT-1-PR-20261221-0001")
		expect(wrapper.text()).toContain("OUT-1-PO-20261221-0002")

		await wrapper.find('[data-receipt-detail="PR-DOC-1"]').trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-receipt-detail-dialog]").exists()).toBe(true)
		expect(wrapper.text()).toContain("Tepung Terigu")
		expect(wrapper.text()).toContain("Pengiriman pertama")
	})

	test("creates partial receipt from PO capping qty <= remaining and passing po_item_ref", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_purchase_receipts") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: [SAMPLE_PO_HQ] })
			}
			if (method === "ropi_pos_2.api.purchasing.get_purchase_order") {
				return jsonResponse({ message: SAMPLE_PO_HQ_DETAIL })
			}
			if (method === "ropi_pos_2.api.purchasing.create_purchase_receipt") {
				return jsonResponse({ message: SAMPLE_RECEIPT })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingReceiptsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-receipt]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-receipt-po]").setValue("PO-DOC-HQ")
		await flushPromises()

		// Only POI-1 (remaining 6) appears; POI-2 (received 5 of 5) is excluded
		expect(wrapper.findAll("[data-receipt-po-row]")).toHaveLength(1)
		expect(wrapper.find('[data-receipt-po-qty="0"]').element.value).toBe("6")

		// Attempt over-receipt
		await wrapper.find('[data-receipt-po-qty="0"]').setValue("9")
		await wrapper.find("[data-receipt-form]").trigger("submit")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.purchasing.create_purchase_receipt")).toBe(false)
		expect(wrapper.text()).toContain("melebihi sisa")

		// Valid partial receipt
		await wrapper.find('[data-receipt-po-qty="0"]').setValue("3")
		await wrapper.find("[data-receipt-date]").setValue("2026-12-22")
		await wrapper.find("[data-receipt-form]").trigger("submit")
		await flushPromises()

		const createCall = calls.find((c) => c.method === "ropi_pos_2.api.purchasing.create_purchase_receipt")
		expect(createCall.body).toEqual({
			outlet: "OUT-1",
			data: {
				purchase_order: "PO-DOC-HQ",
				receipt_date: "2026-12-22",
				notes: "",
				items: [
					{
						po_item_ref: "POI-1",
						product: "PROD-1",
						qty: 3,
						unit_cost: 12000,
					},
				],
			},
		})
	})

	test("creates standalone receipt without PO", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_purchase_receipts") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.purchasing.create_purchase_receipt") {
				return jsonResponse({ message: { ...SAMPLE_RECEIPT, purchase_order: null } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingReceiptsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-receipt]").trigger("click")
		await wrapper.find('[data-receipt-mode="standalone"]').trigger("click")
		await wrapper.find("[data-receipt-supplier]").setValue("SUP-LOCAL")
		await wrapper.find('[data-receipt-row-product="0"]').setValue("PROD-1")
		await wrapper.find('[data-receipt-row-qty="0"]').setValue("5")
		await wrapper.find('[data-receipt-row-cost="0"]').setValue("11500")
		await wrapper.find("[data-receipt-date]").setValue("2026-12-22")
		await wrapper.find("[data-receipt-form]").trigger("submit")
		await flushPromises()

		const createCall = calls.find((c) => c.method === "ropi_pos_2.api.purchasing.create_purchase_receipt")
		expect(createCall.body).toEqual({
			outlet: "OUT-1",
			data: {
				supplier: "SUP-LOCAL",
				receipt_date: "2026-12-22",
				notes: "",
				items: [{ product: "PROD-1", qty: 5, unit_cost: 11500 }],
			},
		})
	})

	test("outlet switch closes receipt dialog and clears rows", async () => {
		const auth = useAuthStore()
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.purchasing.list_purchase_receipts") {
				return jsonResponse({ message: [SAMPLE_RECEIPT] })
			}
			return jsonResponse({ message: [] })
		})

		const wrapper = mount(PurchasingReceiptsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()
		await wrapper.find("[data-create-receipt]").trigger("click")
		expect(wrapper.find("[data-receipt-form]").exists()).toBe(true)

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Dua" }
		await wrapper.vm.$nextTick()
		expect(wrapper.find("[data-receipt-form]").exists()).toBe(false)
		expect(wrapper.text()).not.toContain("OUT-1-PR-20261221-0001")
	})

	test("rapid PO switching drops stale get_purchase_order response and surfaces loadMeta error", async () => {
		const poFirst = deferred()
		const poSecond = deferred()
		const secondPo = {
			...SAMPLE_PO_HQ,
			name: "PO-DOC-2",
			po_no: "OUT-1-PO-20261221-0009",
		}
		fetch.mockImplementation((url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			if (method === "ropi_pos_2.api.purchasing.list_purchase_receipts") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return Promise.reject(new Error("Supplier gagal dimuat"))
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(jsonResponse({ message: SAMPLE_PRODUCTS }))
			}
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return Promise.resolve(jsonResponse({ message: [SAMPLE_PO_HQ, secondPo] }))
			}
			if (method === "ropi_pos_2.api.purchasing.get_purchase_order") {
				return body.name === "PO-DOC-HQ" ? poFirst.promise : poSecond.promise
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingReceiptsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()
		expect(wrapper.text()).toContain("Supplier gagal dimuat")

		await wrapper.find("[data-create-receipt]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-receipt-po]").setValue("PO-DOC-HQ")
		await wrapper.find("[data-receipt-po]").setValue("PO-DOC-2")

		poSecond.resolve(
			jsonResponse({
				message: {
					...secondPo,
					items: [
						{
							name: "POI-NEW",
							product: "PROD-2",
							item_name_snapshot: "Coklat Batang",
							qty: 2,
							received_qty: 0,
							unit_cost: 25000,
						},
					],
				},
			}),
		)
		await flushPromises()
		expect(wrapper.text()).toContain("Coklat Batang")

		// Late response for PO-DOC-HQ must be ignored
		poFirst.resolve(jsonResponse({ message: SAMPLE_PO_HQ_DETAIL }))
		await flushPromises()
		expect(wrapper.text()).toContain("Coklat Batang")
		expect(wrapper.text()).not.toContain("Tepung Terigu")
	})
})

describe("PurchasingPayablesPage", () => {
	const SAMPLE_PAYABLES = {
		items: [
			{
				doctype: "POS 2 Purchase Order",
				name: "PO-DOC-HQ",
				doc_no: "OUT-1-PO-20261221-0002",
				supplier: "SUP-HQ",
				supplier_name: "Pusat Roti Ropi",
				doc_date: "2026-12-21",
				status: "Ordered",
				payment_status: "Sebagian",
				grand_total: 240000,
				paid_amount: 40000,
				outstanding_amount: 200000,
				is_hq_order: 1,
			},
			{
				doctype: "POS 2 Purchase Receipt",
				name: "PR-SOLO-1",
				doc_no: "OUT-1-PR-20261221-0002",
				supplier: "SUP-LOCAL",
				supplier_name: "CV Tepung Jaya",
				doc_date: "2026-12-20",
				status: "Posted",
				payment_status: "Belum Dibayar",
				grand_total: 50000,
				paid_amount: 0,
				outstanding_amount: 50000,
				is_hq_order: 0,
			},
		],
		summary: {
			total_billed: 290000,
			total_paid: 40000,
			total_outstanding: 250000,
			unpaid_count: 2,
		},
	}

	const SAMPLE_PAYMENTS = [
		{
			name: "PAY-1",
			payment_no: "OUT-1-PAY-20261221-0001",
			supplier: "SUP-HQ",
			supplier_name: "Pusat Roti Ropi",
			purchase_order: "PO-DOC-HQ",
			po_no: "OUT-1-PO-20261221-0002",
			purchase_receipt: null,
			receipt_no: null,
			payment_date: "2026-12-21",
			amount: 40000,
			payment_method_name: "Transfer BCA",
			reference_no: "TRF-001",
			proof_file: "/private/files/pos2-out-1-proof123.pdf",
			notes: "DP",
		},
		{
			name: "PAY-UNSAFE-1",
			payment_no: "OUT-1-PAY-20261221-0002",
			supplier: "SUP-LOCAL",
			supplier_name: "CV Tepung Jaya",
			purchase_order: null,
			po_no: null,
			purchase_receipt: "PR-SOLO-1",
			receipt_no: "OUT-1-PR-20261221-0002",
			payment_date: "2026-12-21",
			amount: 10000,
			payment_method_name: "Tunai",
			reference_no: "",
			proof_file: "javascript:alert(1)",
			notes: "",
		},
		{
			name: "PAY-UNSAFE-2",
			payment_no: "OUT-1-PAY-20261221-0003",
			supplier: "SUP-LOCAL",
			supplier_name: "CV Tepung Jaya",
			purchase_order: null,
			po_no: null,
			purchase_receipt: "PR-SOLO-1",
			receipt_no: "OUT-1-PR-20261221-0002",
			payment_date: "2026-12-21",
			amount: 5000,
			payment_method_name: "Tunai",
			reference_no: "",
			proof_file: "http://evil.example/proof.png",
			notes: "",
		},
	]

	beforeEach(() => {
		setActivePinia(createPinia())
		seedOutlet()
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("renders summary cards, supports ArrowRight tab nav, and filters include_paid", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_payables") {
				return jsonResponse({ message: SAMPLE_PAYABLES })
			}
			if (method === "ropi_pos_2.api.purchasing.list_purchase_payments") {
				return jsonResponse({ message: SAMPLE_PAYMENTS })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({
					message: [{ name: "PM-1", method_name: "Transfer BCA", is_default: 1, is_active: 1 }],
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingPayablesPage, {
			global: { stubs: { Teleport: true } },
			attachTo: document.body,
		})
		await flushPromises()

		expect(wrapper.find("[data-stat-billed]").text()).toContain("Rp 290.000")
		expect(wrapper.find("[data-stat-paid]").text()).toContain("Rp 40.000")
		expect(wrapper.find("[data-stat-outstanding]").text()).toContain("Rp 250.000")
		expect(wrapper.find("[data-stat-unpaid]").text()).toContain("2")

		await wrapper.find("[data-pn-filter-toggle]").trigger("click")
		await wrapper.find("[data-filter-include-paid]").setValue(true)
		await wrapper.find("[data-pn-filter-apply]").trigger("click")
		await flushPromises()

		expect(calls.filter((c) => c.method === "ropi_pos_2.api.purchasing.list_payables").at(-1).body).toMatchObject({
			outlet: "OUT-1",
			include_paid: 1,
		})

		const payablesTab = wrapper.find('[data-tab="payables"]')
		const paymentsTab = wrapper.find('[data-tab="payments"]')
		expect(payablesTab.attributes("tabindex")).toBe("0")
		expect(paymentsTab.attributes("tabindex")).toBe("-1")

		await payablesTab.trigger("keydown", { key: "ArrowRight" })
		await flushPromises()
		expect(paymentsTab.attributes("aria-selected")).toBe("true")
		expect(paymentsTab.attributes("tabindex")).toBe("0")
		expect(document.activeElement).toBe(paymentsTab.element)

		// Only the safe /private/files/ link is rendered
		const proofLinks = wrapper.findAll("[data-proof-link]")
		expect(proofLinks).toHaveLength(1)
		expect(proofLinks[0].attributes("href")).toBe("/private/files/pos2-out-1-proof123.pdf")
		expect(proofLinks[0].attributes("target")).toBe("_blank")
		expect(proofLinks[0].attributes("rel")).toBe("noopener noreferrer")
		expect(wrapper.html()).not.toContain("javascript:alert(1)")
		expect(wrapper.html()).not.toContain("http://evil.example/proof.png")
		wrapper.unmount()
	})

	test("Catat Pembayaran validates amount, uploads proof with purpose=proof, and submits payment", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_payables") {
				return jsonResponse({ message: SAMPLE_PAYABLES })
			}
			if (method === "ropi_pos_2.api.purchasing.list_purchase_payments") {
				return jsonResponse({ message: SAMPLE_PAYMENTS })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({
					message: [{ name: "PM-1", method_name: "Transfer BCA", is_default: 1, is_active: 1 }],
				})
			}
			if (method === "ropi_pos_2.api.catalog.upload_media") {
				return jsonResponse({
					message: {
						file_url: "/private/files/pos2-out-1-bukti.pdf",
						file_name: "bukti.pdf",
					},
				})
			}
			if (method === "ropi_pos_2.api.purchasing.create_purchase_payment") {
				return jsonResponse({ message: { name: "PAY-NEW", payment_no: "OUT-1-PAY-20261221-0099" } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingPayablesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-pay-doc="POS 2 Purchase Order:PO-DOC-HQ"]').trigger("click")
		expect(wrapper.find("[data-payment-form]").exists()).toBe(true)

		// Overpayment blocked
		await wrapper.find("[data-payment-amount]").setValue("250000")
		await wrapper.find("[data-payment-form]").trigger("submit")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.purchasing.create_purchase_payment")).toBe(false)
		expect(wrapper.text()).toContain("melebihi sisa tagihan")

		// Quick button Lunasi Penuh fills outstanding_amount
		await wrapper.find("[data-pay-full]").trigger("click")
		expect(wrapper.find("[data-payment-amount]").element.value).toBe("200.000")

		// Invalid extension rejected client-side
		const proofInput = wrapper.find("[data-proof-input]")
		const badFile = new File(["hello"], "malware.exe", { type: "application/octet-stream" })
		Object.defineProperty(proofInput.element, "files", { value: [badFile], configurable: true })
		await proofInput.trigger("change")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.catalog.upload_media")).toBe(false)

		// Valid PDF uploaded with exact metadata
		const goodFile = new File(["%PDF-1.4 test"], "bukti.pdf", { type: "application/pdf" })
		Object.defineProperty(proofInput.element, "files", { value: [goodFile], configurable: true })
		await proofInput.trigger("change")
		await flushPromises()

		const uploadCall = calls.find((c) => c.method === "ropi_pos_2.api.catalog.upload_media")
		expect(uploadCall.body).toBeInstanceOf(FormData)
		expect(uploadCall.body.get("outlet")).toBe("OUT-1")
		expect(uploadCall.body.get("purpose")).toBe("proof")
		expect(uploadCall.body.get("attached_to_doctype")).toBe("POS 2 Supplier")
		expect(uploadCall.body.get("attached_to_name")).toBe("SUP-HQ")

		await wrapper.find("[data-payment-date]").setValue("2026-12-22")
		await wrapper.find("[data-payment-ref]").setValue("TRF-999")
		await wrapper.find("[data-payment-form]").trigger("submit")
		await flushPromises()

		const payCall = calls.find((c) => c.method === "ropi_pos_2.api.purchasing.create_purchase_payment")
		expect(payCall.body).toEqual({
			outlet: "OUT-1",
			data: {
				supplier: "SUP-HQ",
				purchase_order: "PO-DOC-HQ",
				payment_date: "2026-12-22",
				amount: 200000,
				payment_method_name: "Transfer BCA",
				reference_no: "TRF-999",
				notes: "",
				proof_file: "/private/files/pos2-out-1-bukti.pdf",
			},
		})
	})

	test("records payment against standalone receipt passing purchase_receipt", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_payables") {
				return jsonResponse({ message: SAMPLE_PAYABLES })
			}
			if (method === "ropi_pos_2.api.purchasing.list_purchase_payments") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.purchasing.create_purchase_payment") {
				return jsonResponse({ message: { name: "PAY-SOLO", payment_no: "OUT-1-PAY-20261221-0100" } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingPayablesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-pay-doc="POS 2 Purchase Receipt:PR-SOLO-1"]').trigger("click")
		await wrapper.find("[data-pay-full]").trigger("click")
		await wrapper.find("[data-payment-date]").setValue("2026-12-22")
		await wrapper.find("[data-payment-form]").trigger("submit")
		await flushPromises()

		const payCall = calls.find((c) => c.method === "ropi_pos_2.api.purchasing.create_purchase_payment")
		expect(payCall.body.data).toMatchObject({
			supplier: "SUP-LOCAL",
			purchase_receipt: "PR-SOLO-1",
			amount: 50000,
			payment_method_name: "Tunai",
		})
		expect(payCall.body.data.purchase_order).toBeUndefined()
	})

	test("safeProofUrl rejects traversal, whitespace, DEL, query/hash, encoded separators, and nested paths", () => {
		expect(safeProofUrl("/private/files/pos2-out-1-proof123.pdf")).toBe("/private/files/pos2-out-1-proof123.pdf")
		const badUrls = [
			"/private/files/",
			"/private/files/.",
			"/private/files/..",
			"/private/files/../secret.pdf",
			"/private/files/a b.pdf",
			"/private/files/bad\x7fname.pdf",
			"/private/files/proof.pdf?x=1",
			"/private/files/proof.pdf#frag",
			"/private/files/..%2f..%2fx",
			"/private/files/sub%5cfile.pdf",
			"/private/files/sub/a.pdf",
			"javascript:alert(1)",
			"http://evil.example/proof.png",
		]
		for (const url of badUrls) {
			expect(safeProofUrl(url), url).toBe("")
		}
	})

	test("payment_status=Lunas auto-enables includePaid and selectTab closes open filter popovers", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_payables") {
				return jsonResponse({ message: SAMPLE_PAYABLES })
			}
			if (method === "ropi_pos_2.api.purchasing.list_purchase_payments") {
				return jsonResponse({ message: SAMPLE_PAYMENTS })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({ message: [] })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingPayablesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-pn-filter-toggle]").trigger("click")
		await wrapper.find("[data-filter-payables-status]").setValue("Lunas")
		await wrapper.vm.$nextTick()
		expect(wrapper.find("[data-filter-include-paid]").element.checked).toBe(true)
		await wrapper.find("[data-pn-filter-apply]").trigger("click")
		await flushPromises()

		expect(calls.filter((c) => c.method === "ropi_pos_2.api.purchasing.list_payables").at(-1).body).toMatchObject({
			outlet: "OUT-1",
			payment_status: "Lunas",
			include_paid: 1,
		})

		// Re-open payables popover and switch tab -> popover must close
		await wrapper.find("[data-pn-filter-toggle]").trigger("click")
		expect(wrapper.find(".pn-filter-panel").exists()).toBe(true)
		await wrapper.find('[data-tab="payments"]').trigger("click")
		await flushPromises()
		expect(wrapper.find(".pn-filter-panel").exists()).toBe(false)
	})

	test("drops in-flight upload_media on outlet switch, resets payables state, and surfaces methodsLoadFailed", async () => {
		const auth = useAuthStore()
		const pendingUpload = deferred()
		fetch.mockImplementation((url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			if (method === "ropi_pos_2.api.purchasing.list_payables") {
				return Promise.resolve(
					jsonResponse({
						message:
							body.outlet === "OUT-1"
								? SAMPLE_PAYABLES
								: {
										items: [],
										summary: { total_billed: 0, total_paid: 0, total_outstanding: 0, unpaid_count: 0 },
									},
					}),
				)
			}
			if (method === "ropi_pos_2.api.purchasing.list_purchase_payments") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return Promise.resolve(jsonResponse({ message: SAMPLE_SUPPLIERS }))
			}
			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return Promise.reject(new Error("Metode pembayaran offline"))
			}
			if (method === "ropi_pos_2.api.catalog.upload_media") {
				return pendingUpload.promise
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingPayablesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()
		expect(wrapper.text()).toContain("Metode pembayaran offline")

		await wrapper.find('[data-pay-doc="POS 2 Purchase Order:PO-DOC-HQ"]').trigger("click")
		const proofInput = wrapper.find("[data-proof-input]")
		const file = new File(["%PDF-1.4"], "slow.pdf", { type: "application/pdf" })
		Object.defineProperty(proofInput.element, "files", { value: [file], configurable: true })
		await proofInput.trigger("change")
		await wrapper.vm.$nextTick()

		// Switch outlet while upload is still in flight
		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Dua" }
		await wrapper.vm.$nextTick()
		expect(wrapper.find("[data-payment-form]").exists()).toBe(false)
		expect(wrapper.text()).not.toContain("OUT-1-PO-20261221-0002")
		expect(wrapper.find("[data-stat-outstanding]").text()).toContain("Rp 0")

		pendingUpload.resolve(
			jsonResponse({
				message: { file_url: "/private/files/pos2-out-1-stale.pdf", file_name: "slow.pdf" },
			}),
		)
		await flushPromises()
		expect(wrapper.find("[data-payment-form]").exists()).toBe(false)
		expect(wrapper.html()).not.toContain("pos2-out-1-stale.pdf")
	})

	test("preserves success notice after payment when payments tab has invalid date range", async () => {
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.purchasing.list_payables") {
				return jsonResponse({ message: SAMPLE_PAYABLES })
			}
			if (method === "ropi_pos_2.api.purchasing.list_purchase_payments") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_payment_methods") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.purchasing.create_purchase_payment") {
				return jsonResponse({ message: { name: "PAY-OK", payment_no: "OUT-1-PAY-20261221-0777" } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingPayablesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Set an invalid payments date range
		await wrapper.find('[data-tab="payments"]').trigger("click")
		await wrapper.findAll("[data-pn-filter-toggle]")[1].trigger("click")
		await wrapper.find("[data-filter-payments-date-from]").setValue("2026-12-31")
		await wrapper.find("[data-filter-payments-date-to]").setValue("2026-12-01")
		await wrapper.find("[data-tab='payables']").trigger("click")

		await wrapper.find('[data-pay-doc="POS 2 Purchase Receipt:PR-SOLO-1"]').trigger("click")
		await wrapper.find("[data-pay-full]").trigger("click")
		await wrapper.find("[data-payment-form]").trigger("submit")
		await flushPromises()

		expect(wrapper.text()).toContain("OUT-1-PAY-20261221-0777")
		expect(wrapper.text()).not.toContain("Tanggal berakhir tidak boleh lebih awal")
	})
})
