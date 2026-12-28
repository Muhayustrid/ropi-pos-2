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

async function pickCombobox(wrapper, selector, value) {
	const input = wrapper.find(selector)
	await input.trigger("focus")
	const root = input.element.closest(".ss-root")
	const opt = root.querySelector(`[data-combobox-option="${value}"]`)
	if (!opt) throw new Error(`Combobox option not found: ${value}`)
	opt.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true }))
	await wrapper.vm.$nextTick()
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
			{ name: "OUT-1", outlet_name: "Outlet Satu", enable_inventory: 1 },
			{ name: "OUT-2", outlet_name: "Outlet Dua", enable_inventory: 1 },
		],
		active_outlet: {
			name: outletName,
			outlet_name: displayName,
			enable_inventory: 1,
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
		unit_name: "Kg",
		hpp: 12000,
		hq_item_code: "HQ-TPG-01",
		is_active: 1,
	},
	{
		name: "PROD-2",
		product_name: "Coklat Batang",
		unit_name: "Pcs",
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
		expect(wrapper.findAll("th").map((th) => th.text())).not.toContain("Sinkron HQ")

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

	test("creates Draft and Ordered PO directly inside full-page sheet, validates inline, and edits Draft PO from detail drawer", async () => {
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
				return jsonResponse({
					message: {
						...SAMPLE_PO_DRAFT,
						name: body?.data?.name || "PO-NEW",
						po_no: body?.data?.name ? SAMPLE_PO_DRAFT.po_no : "OUT-1-PO-20261221-0099",
						status: "Draft",
					},
				})
			}
			if (method === "ropi_pos_2.api.purchasing.submit_purchase_order") {
				return jsonResponse({
					message: {
						...SAMPLE_PO_DRAFT,
						name: body?.name || "PO-NEW",
						po_no: "OUT-1-PO-20261221-0099",
						status: "Ordered",
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.findAll("th").map((th) => th.text())).not.toContain("Aksi")

		await wrapper.find("[data-create-po]").trigger("click")
		expect(wrapper.find("[data-po-sheet]").exists()).toBe(true)
		expect(wrapper.find("[data-po-save-draft]").exists()).toBe(true)
		expect(wrapper.find("[data-po-order-now]").exists()).toBe(false)
		// Deleting last row is allowed and shows empty hint.
		await wrapper.find('[data-po-remove-row="0"]').trigger("click")
		expect(wrapper.find("[data-po-empty-items]").exists()).toBe(true)
		await wrapper.find("[data-po-add-row]").trigger("click")

		await wrapper.find("[data-po-supplier]").setValue("SUP-HQ")
		await pickCombobox(wrapper, '[data-po-row-product="0"]', "PROD-2")
		expect(wrapper.find('[data-po-row-unit="0"]').text()).toBe("Pcs")
		expect(wrapper.find("[data-hq-missing-code-warning]").exists()).toBe(true)
		expect(wrapper.find("[data-hq-missing-code-warning]").text()).toContain("Coklat Batang")

		// Reject future order_date
		await wrapper.find("[data-po-order-date]").setValue("2099-12-31")
		await wrapper.find('[data-po-row-qty="0"]').setValue("4")
		await wrapper.find("[data-po-save-draft]").trigger("click")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.purchasing.save_purchase_order")).toBe(false)
		expect(wrapper.text()).toContain("tidak boleh melewati tanggal hari ini")

		// Reject expected_date earlier than order_date
		await wrapper.find("[data-po-order-date]").setValue("2026-12-21")
		await wrapper.find("[data-po-expected-date]").setValue("2026-12-19")
		await wrapper.find("[data-po-save-draft]").trigger("click")
		await flushPromises()

		expect(calls.some((c) => c.method === "ropi_pos_2.api.purchasing.save_purchase_order")).toBe(false)
		expect(wrapper.text()).toContain("Tanggal perkiraan terima")

		await wrapper.find("[data-po-expected-date]").setValue("2026-12-25")
		await wrapper.find('[data-po-row-cost="0"]').setValue("26000")
		expect(wrapper.find("[data-po-grand-total]").text()).toContain("Rp 104.000")

		// Step 1: Click Simpan -> saves Draft, stays in sheet, button switches to Pesan
		await wrapper.find("[data-po-save-draft]").trigger("click")
		await flushPromises()

		const draftSaveCall = calls.find((c) => c.method === "ropi_pos_2.api.purchasing.save_purchase_order")
		expect(draftSaveCall.body).toEqual({
			outlet: "OUT-1",
			data: {
				supplier: "SUP-HQ",
				order_date: "2026-12-21",
				expected_date: "2026-12-25",
				notes: "",
				items: [{ product: "PROD-2", qty: 4, unit_cost: 26000 }],
			},
		})
		expect(wrapper.find("[data-po-sheet]").exists()).toBe(true)
		expect(wrapper.find("[data-po-saved-banner]").exists()).toBe(true)
		expect(wrapper.find("[data-po-order-now]").exists()).toBe(true)
		expect(wrapper.find("[data-po-save-draft]").exists()).toBe(false)

		// Editing a field flips button back to Simpan until saved again
		await wrapper.find('[data-po-row-qty="0"]').setValue("5")
		expect(wrapper.find("[data-po-save-draft]").exists()).toBe(true)
		expect(wrapper.find("[data-po-order-now]").exists()).toBe(false)

		await wrapper.find("[data-po-save-draft]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-po-order-now]").exists()).toBe(true)

		// Step 2: Click Pesan -> submits saved Draft to Ordered and closes sheet
		await wrapper.find("[data-po-order-now]").trigger("click")
		await flushPromises()

		const submitCall = calls.find((c) => c.method === "ropi_pos_2.api.purchasing.submit_purchase_order")
		expect(submitCall.body).toEqual({ outlet: "OUT-1", name: "PO-NEW" })
		expect(wrapper.find("[data-po-sheet]").exists()).toBe(false)

		// Click Draft row -> open detail drawer -> Edit Draft via ActionMenu -> stays clean with Pesan ready
		await wrapper.find('[data-po-row="PO-DOC-1"]').trigger("click")
		await flushPromises()
		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		await wrapper.find("[data-detail-edit-po]").trigger("click")
		expect(wrapper.find("[data-po-sheet]").exists()).toBe(true)
		expect(wrapper.find('[data-po-row-unit="0"]').text()).toBe("Kg")
		expect(wrapper.find("[data-po-order-now]").exists()).toBe(true)
		await wrapper.find('[data-po-row-qty="0"]').setValue("12")
		expect(wrapper.find("[data-po-save-draft]").exists()).toBe(true)
		await wrapper.find("[data-po-save-draft]").trigger("click")
		await flushPromises()

		const editSaveCall = calls
			.filter((c) => c.method === "ropi_pos_2.api.purchasing.save_purchase_order")
			.at(-1)
		expect(editSaveCall.body.data.name).toBe("PO-DOC-1")
		expect(editSaveCall.body.data.items).toEqual([
			{ product: "PROD-1", qty: 12, unit_cost: 12000 },
		])
	})

	test("submits Draft PO to Ordered and cancels PO from detail drawer with ConfirmDialog", async () => {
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
				return jsonResponse({ message: { ...SAMPLE_PO_DRAFT, items: [], receipts: [], payments: [] } })
			}
			if (method === "ropi_pos_2.api.purchasing.submit_purchase_order") {
				return jsonResponse({ message: { ...SAMPLE_PO_DRAFT, status: "Ordered", items: [], receipts: [], payments: [] } })
			}
			if (method === "ropi_pos_2.api.purchasing.cancel_purchase_order") {
				return jsonResponse({ message: { ...SAMPLE_PO_DRAFT, status: "Cancelled", items: [], receipts: [], payments: [] } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-po-row="PO-DOC-1"]').trigger("click")
		await flushPromises()
		// Draft PO exposes Hapus (not Batalkan) inside ActionMenu until submitted to Ordered.
		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		expect(wrapper.find("[data-detail-delete-po]").exists()).toBe(true)
		expect(wrapper.find("[data-detail-cancel-po]").exists()).toBe(false)

		await wrapper.find("[data-detail-submit-po]").trigger("click")
		await flushPromises()
		expect(calls.find((c) => c.method === "ropi_pos_2.api.purchasing.submit_purchase_order").body).toEqual({
			outlet: "OUT-1",
			name: "PO-DOC-1",
		})
		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		expect(wrapper.find("[data-detail-delete-po]").exists()).toBe(false)
		expect(wrapper.find("[data-detail-cancel-po]").exists()).toBe(true)

		await wrapper.find("[data-detail-cancel-po]").trigger("click")
		expect(wrapper.find("[data-confirm]").exists()).toBe(true)
		await wrapper.find("[data-confirm]").trigger("click")
		await flushPromises()
		expect(calls.find((c) => c.method === "ropi_pos_2.api.purchasing.cancel_purchase_order").body).toEqual({
			outlet: "OUT-1",
			name: "PO-DOC-1",
		})
	})

	test("deletes Draft PO permanently from detail sheet with ConfirmDialog", async () => {
		const calls = []
		let deleted = false
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: deleted ? [] : [SAMPLE_PO_DRAFT] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.purchasing.get_purchase_order") {
				return jsonResponse({ message: { ...SAMPLE_PO_DRAFT, items: [], receipts: [], payments: [] } })
			}
			if (method === "ropi_pos_2.api.purchasing.delete_purchase_order") {
				deleted = true
				return jsonResponse({ message: { deleted: true, name: "PO-DOC-1", po_no: "PO-20261221-0001" } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find('[data-po-row="PO-DOC-1"]').trigger("click")
		await flushPromises()
		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		await wrapper.find("[data-detail-delete-po]").trigger("click")
		expect(wrapper.find("[data-confirm]").exists()).toBe(true)
		await wrapper.find("[data-confirm]").trigger("click")
		await flushPromises()

		expect(calls.find((c) => c.method === "ropi_pos_2.api.purchasing.delete_purchase_order").body).toEqual({
			outlet: "OUT-1",
			name: "PO-DOC-1",
		})
		expect(wrapper.find("[data-po-detail-dialog]").exists()).toBe(false)
		expect(wrapper.find('[data-po-row="PO-DOC-1"]').exists()).toBe(false)
	})

	test("auto-selects single active HQ supplier on new PO and loads HQ catalog automatically", async () => {
		const auth = seedOutlet("CUST-260161", "Aceh (FRC)")
		auth.activeOutlet = {
			...auth.activeOutlet,
			hq_bridge_mode: "Same-Site",
			hq_customer_name: "CUST-260161",
		}
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({
					message: [
						{
							name: "SUP-HQ-ONLY",
							supplier_name: "PT. JUARA ROTI INDONESIA",
							is_hq_supplier: 1,
							is_global: 1,
							is_active: 1,
						},
					],
				})
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.catalog.list_hq_catalog_items") {
				return jsonResponse({
					message: {
						items: [
							{
								hq_item_code: "PJ260012",
								item_name: "Dough Ropi Butter",
								stock_uom: "Pack",
								hq_rate: 32000,
								local_product: null,
							},
						],
					},
				})
			}
			if (method === "ropi_pos_2.api.purchasing.list_hq_warehouses") {
				return jsonResponse({
					message: {
						warehouses: [{ name: "Gudang Jakarta - JURI", label: "Gudang Jakarta" }],
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-po]").trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-po-supplier]").element.value).toBe("SUP-HQ-ONLY")
		expect(
			calls.some((c) => c.method === "ropi_pos_2.api.catalog.list_hq_catalog_items"),
		).toBe(true)
	})

	test("detail HQ panel handles sync_po_to_hq failure inline without losing PO and pulls HQ status", async () => {
		const auth = useAuthStore()
		auth.activeOutlet = { ...auth.activeOutlet, hq_bridge_mode: "Same-Site" }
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

		await wrapper.find('[data-po-row="PO-DOC-HQ"]').trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-po-detail-dialog]").exists()).toBe(true)
		expect(wrapper.find("[data-hq-panel]").exists()).toBe(true)
		expect(wrapper.find("[data-detail-sync-hq]").text()).toContain("Kirim Ulang ke Pusat")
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

		await wrapper.find('[data-po-row="PO-DOC-1"]').trigger("click")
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

	test("disables drawer actions while HQ sync is in flight", async () => {
		const auth = useAuthStore()
		auth.activeOutlet = { ...auth.activeOutlet, hq_bridge_mode: "Same-Site" }
		const syncPo1 = deferred()
		const syncCalls = []

		const syncablePo = { ...SAMPLE_PO_HQ, receipt_status: "Belum" }
		const syncableDetail = { ...SAMPLE_PO_HQ_DETAIL, receipt_status: "Belum" }

		fetch.mockImplementation((url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return Promise.resolve(jsonResponse({ message: [syncablePo] }))
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return Promise.resolve(jsonResponse({ message: SAMPLE_SUPPLIERS }))
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(jsonResponse({ message: SAMPLE_PRODUCTS }))
			}
			if (method === "ropi_pos_2.api.purchasing.get_purchase_order") {
				return Promise.resolve(jsonResponse({ message: syncableDetail }))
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

		await wrapper.find('[data-po-row="PO-DOC-HQ"]').trigger("click")
		await flushPromises()

		await wrapper.find("[data-detail-sync-hq]").trigger("click")
		await wrapper.vm.$nextTick()

		expect(wrapper.find("[data-detail-sync-hq]").attributes("disabled")).toBeDefined()
		expect(wrapper.find("[data-detail-pull-hq]").attributes("disabled")).toBeDefined()
		expect(wrapper.find("[data-action-menu-trigger]").attributes("disabled")).toBeDefined()
		expect(syncCalls).toHaveLength(1)

		syncPo1.resolve(
			jsonResponse({
				message: {
					po: { ...syncableDetail, hq_sync_status: "Synced", hq_sync_error: "" },
					synced: true,
					already_existed: false,
				},
			}),
		)
		await flushPromises()

		expect(wrapper.find("[data-detail-pull-hq]").attributes("disabled")).toBeUndefined()
		expect(wrapper.find("[data-action-menu-trigger]").attributes("disabled")).toBeUndefined()
	})

	test("canSyncPoToHq strictly scopes to Failed Ordered/Completed HQ POs when HQ bridge is active", () => {
		expect(canSyncPoToHq({ is_hq_order: 1, status: "Draft", hq_sync_status: "Failed" })).toBe(false)
		expect(canSyncPoToHq({ is_hq_order: 1, status: "Cancelled", hq_sync_status: "Failed" })).toBe(false)
		expect(canSyncPoToHq({ is_hq_order: 0, status: "Ordered", hq_sync_status: "Failed" })).toBe(false)
		expect(canSyncPoToHq({ is_hq_order: 1, status: "Ordered", hq_sync_status: "Synced" })).toBe(false)
		expect(canSyncPoToHq({ is_hq_order: 1, status: "Ordered", hq_sync_status: "Pending" })).toBe(false)
		expect(canSyncPoToHq({ is_hq_order: 1, status: "Completed", hq_sync_status: "Pending" })).toBe(false)
		expect(canSyncPoToHq({ is_hq_order: 1, status: "Ordered", hq_sync_status: "Failed" }, false)).toBe(false)
		expect(canSyncPoToHq({ is_hq_order: 1, status: "Ordered", hq_sync_status: "Failed" }, true)).toBe(true)
		expect(canSyncPoToHq({ is_hq_order: 1, status: "Completed", hq_sync_status: "Failed" }, true)).toBe(true)
	})

	test("hides HQ panel on Draft POs and non-HQ outlets, and hides retry button when not Failed", async () => {
		const auth = useAuthStore()
		auth.activeOutlet = { ...auth.activeOutlet, hq_bridge_mode: "Off" }

		const pendingOrderedPo = {
			...SAMPLE_PO_HQ,
			name: "PO-OFF-ORD",
			hq_sync_status: "Pending",
			hq_sales_order: "",
			hq_sync_error: "",
		}
		const draftHqPo = {
			...SAMPLE_PO_HQ,
			name: "PO-HQ-DRAFT",
			status: "Draft",
			hq_sync_status: "Pending",
			hq_sales_order: "",
			hq_sync_error: "",
		}

		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: [pendingOrderedPo, draftHqPo] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.purchasing.get_purchase_order") {
				const base = body.name === "PO-HQ-DRAFT" ? draftHqPo : pendingOrderedPo
				return jsonResponse({ message: { ...SAMPLE_PO_HQ_DETAIL, ...base } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Non-HQ outlet (bridge Off) hides HQ panel entirely
		await wrapper.find('[data-po-row="PO-OFF-ORD"]').trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-hq-panel]").exists()).toBe(false)
		await wrapper.find("[data-sheet-back]").trigger("click")

		// Active HQ outlet still hides HQ panel on Draft PO
		auth.activeOutlet = { ...auth.activeOutlet, hq_bridge_mode: "Same-Site" }
		await flushPromises()
		await wrapper.find('[data-po-row="PO-HQ-DRAFT"]').trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-hq-panel]").exists()).toBe(false)
	})

	test("HQ supplier PO loads HQ catalog read-only, submits hq_item_code for unlinked item and product for linked item, and falls back when offline", async () => {
		const auth = useAuthStore()
		auth.activeOutlet = {
			name: "OUT-1",
			outlet_name: "Outlet Utama",
			hq_bridge_mode: "Remote REST API",
		}
		const calls = []
		let hqOffline = false

		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.catalog.list_hq_catalog_items") {
				if (hqOffline) {
					return jsonResponse({
						message: { bridge_enabled: true, items: [], error: "Timeout HQ" },
					})
				}
				return jsonResponse({
					message: {
						bridge_enabled: true,
						error: null,
						items: [
							{
								hq_item_code: "HQ-TEPUNG",
								item_name: "Tepung Terigu Pusat",
								item_group: "Bahan Baku",
								stock_uom: "kg",
								hq_rate: 12500,
								local_product: { name: "PROD-1", product_name: "Tepung Terigu" },
							},
							{
								hq_item_code: "HQ-DOUGH-NEW",
								item_name: "Adonan Frozen 1kg",
								item_group: "Bahan Baku",
								stock_uom: "Pack",
								hq_rate: 45000,
								local_product: null,
							},
						],
					},
				})
			}
			if (method === "ropi_pos_2.api.purchasing.save_purchase_order") {
				return jsonResponse({
					message: {
						...SAMPLE_PO_DRAFT,
						name: "PO-HQ-NEW",
						po_no: "OUT-1-PO-20261222-0099",
						supplier: body.data.supplier,
						is_hq_order: 1,
						items: body.data.items,
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-po]").trigger("click")
		await flushPromises()

		// Selecting local supplier must NOT call list_hq_catalog_items.
		await wrapper.find("[data-po-supplier]").setValue("SUP-LOKAL")
		await flushPromises()
		expect(calls.filter((c) => c.method === "ropi_pos_2.api.catalog.list_hq_catalog_items")).toHaveLength(0)

		// Selecting HQ supplier loads HQ catalog read-only.
		await wrapper.find("[data-po-supplier]").setValue("SUP-HQ")
		await flushPromises()
		expect(calls.filter((c) => c.method === "ropi_pos_2.api.catalog.list_hq_catalog_items")).toHaveLength(1)

		// Pick unlinked HQ item on row 0 -> standalone ERPNext item_name, auto-fills unit_cost 45000, unit "Pack", and locks cost read-only.
		await pickCombobox(wrapper, '[data-po-row-product="0"]', "hq:HQ-DOUGH-NEW")
		await flushPromises()
		expect(wrapper.find('[data-po-row-product="0"]').element.value).toBe("Adonan Frozen 1kg")
		expect(wrapper.find('[data-po-row-unit="0"]').text()).toBe("Pack")
		expect(wrapper.find('[data-po-row-cost="0"]').attributes("readonly")).toBeDefined()
		expect(wrapper.find('[data-po-row-cost-locked="0"]').exists()).toBe(true)
		expect(wrapper.find("[data-hq-missing-code-warning]").exists()).toBe(false)

		const qty0 = wrapper.find('[data-po-row-qty="0"]')
		qty0.element.value = "2"
		await qty0.trigger("input")

		// Add row 1 and pick linked HQ item -> resolves to existing local product PROD-1.
		await wrapper.find("[data-po-add-row]").trigger("click")
		await pickCombobox(wrapper, '[data-po-row-product="1"]', "hq:HQ-TEPUNG")
		const qty1 = wrapper.find('[data-po-row-qty="1"]')
		qty1.element.value = "3"
		await qty1.trigger("input")

		await wrapper.find("[data-po-save-draft]").trigger("click")
		await flushPromises()

		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.purchasing.save_purchase_order")
		expect(saveCall.body.data.items).toEqual([
			{ hq_item_code: "HQ-DOUGH-NEW", qty: 2, unit_cost: 45000 },
			{ product: "PROD-1", qty: 3, unit_cost: 12500 },
		])

		// Reopen with HQ offline -> shows warning banner and falls back to locally linked HQ products.
		await wrapper.find("[data-sheet-back]").trigger("click")
		hqOffline = true
		await wrapper.find("[data-create-po]").trigger("click")
		await wrapper.find("[data-po-supplier]").setValue("SUP-HQ")
		await flushPromises()
		expect(wrapper.find("[data-hq-catalog-error]").text()).toContain("Timeout HQ")
		const fallbackInput = wrapper.find('[data-po-row-product="0"]')
		await fallbackInput.trigger("focus")
		const fallbackOptionValues = Array.from(
			fallbackInput.element.closest(".ss-root").querySelectorAll("[data-combobox-option]"),
		).map((el) => el.getAttribute("data-combobox-option"))
		expect(fallbackOptionValues).toContain("PROD-1")
	})

	test("HQ PO loads Gudang Jakarta / Gudang Barang Jadi selector, requires selection, and shows auto-synced SO notice on Pesan", async () => {
		const auth = useAuthStore()
		auth.activeOutlet = {
			name: "OUT-1",
			outlet_name: "Outlet Satu",
			hq_bridge_mode: "Same-Site",
		}
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.catalog.list_hq_catalog_items") {
				return jsonResponse({
					message: {
						available: true,
						items: [
							{
								hq_item_code: "HQ-TPG-01",
								item_name: "Tepung Terigu",
								stock_uom: "Kg",
								hq_rate: 12000,
								local_product: { name: "PROD-1", product_name: "Tepung Terigu" },
							},
						],
						error: "",
					},
				})
			}
			if (method === "ropi_pos_2.api.purchasing.list_hq_warehouses") {
				return jsonResponse({
					message: {
						available: true,
						warehouses: [
							{ name: "Gudang Barang Jadi - JURI", warehouse_name: "Gudang Barang Jadi" },
							{ name: "Gudang Jakarta - JURI", warehouse_name: "Gudang Jakarta" },
						],
						error: "",
					},
				})
			}
			if (method === "ropi_pos_2.api.purchasing.save_purchase_order") {
				return jsonResponse({
					message: {
						...SAMPLE_PO_HQ,
						name: "PO-WH-1",
						po_no: "OUT-1-PO-20261222-0010",
						status: "Draft",
						hq_warehouse: body.data.hq_warehouse,
						hq_sync_status: "Pending",
						hq_sales_order: "",
					},
				})
			}
			if (method === "ropi_pos_2.api.purchasing.submit_purchase_order") {
				return jsonResponse({
					message: {
						...SAMPLE_PO_HQ,
						name: "PO-WH-1",
						po_no: "OUT-1-PO-20261222-0010",
						status: "Ordered",
						hq_warehouse: "Gudang Jakarta - JURI",
						hq_sync_status: "Synced",
						hq_sales_order: "SORD-JURI-261222099",
						hq_so_status: "To Deliver and Bill",
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-po]").trigger("click")
		await wrapper.find("[data-po-supplier]").setValue("SUP-HQ")
		await flushPromises()

		const whSelect = wrapper.find("[data-po-hq-warehouse]")
		expect(whSelect.exists()).toBe(true)
		expect(whSelect.text()).toContain("Gudang Jakarta")
		expect(whSelect.text()).toContain("Gudang Barang Jadi")

		await pickCombobox(wrapper, '[data-po-row-product="0"]', "hq:HQ-TPG-01")
		const qty0 = wrapper.find('[data-po-row-qty="0"]')
		qty0.element.value = "4"
		await qty0.trigger("input")

		// Saving without picking HQ warehouse is blocked inline.
		await wrapper.find("[data-po-save-draft]").trigger("click")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.purchasing.save_purchase_order")).toBe(false)

		await whSelect.setValue("Gudang Jakarta - JURI")
		await wrapper.find("[data-po-save-draft]").trigger("click")
		await flushPromises()

		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.purchasing.save_purchase_order")
		expect(saveCall.body.data.hq_warehouse).toBe("Gudang Jakarta - JURI")

		// Clicking Pesan submits & shows auto-synced SO notice.
		await wrapper.find("[data-po-order-now]").trigger("click")
		await flushPromises()
		expect(wrapper.text()).toContain("SORD-JURI-261222099")
	})

	test("Ordered HQ PO allows Revisi PO when undelivered/unbilled and locks actions when delivered or billed", async () => {
		const auth = useAuthStore()
		auth.activeOutlet = {
			name: "OUT-1",
			outlet_name: "Outlet Satu",
			hq_bridge_mode: "Same-Site",
		}
		const mutablePo = {
			...SAMPLE_PO_HQ,
			name: "PO-MUTABLE",
			po_no: "OUT-1-PO-20261222-0011",
			status: "Ordered",
			receipt_status: "Belum",
			paid_amount: 0,
			hq_warehouse: "Gudang Jakarta - JURI",
			hq_sync_status: "Synced",
			hq_sales_order: "SORD-JURI-100",
			hq_so_status: "To Deliver and Bill",
			hq_delivery_status: "Belum Dikirim",
			hq_invoice_status: "Belum Ditagih",
			items: [
				{
					name: "POI-M1",
					product: "PROD-1",
					item_name_snapshot: "Tepung Terigu",
					hq_item_code: "HQ-TPG-01",
					qty: 5,
					received_qty: 0,
					unit_cost: 12000,
					line_total: 60000,
				},
			],
			receipts: [],
			payments: [],
		}
		const lockedPo = {
			...mutablePo,
			name: "PO-LOCKED",
			po_no: "OUT-1-PO-20261222-0012",
			hq_sales_order: "SORD-JURI-101",
			hq_delivery_status: "Terkirim Penuh",
		}
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: [mutablePo, lockedPo] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.catalog.list_hq_catalog_items") {
				return jsonResponse({ message: { available: true, items: [], error: "" } })
			}
			if (method === "ropi_pos_2.api.purchasing.list_hq_warehouses") {
				return jsonResponse({
					message: {
						available: true,
						warehouses: [
							{ name: "Gudang Barang Jadi - JURI", warehouse_name: "Gudang Barang Jadi" },
							{ name: "Gudang Jakarta - JURI", warehouse_name: "Gudang Jakarta" },
						],
						error: "",
					},
				})
			}
			if (method === "ropi_pos_2.api.purchasing.get_purchase_order") {
				return jsonResponse({ message: body.name === "PO-LOCKED" ? lockedPo : mutablePo })
			}
			if (method === "ropi_pos_2.api.purchasing.revise_purchase_order") {
				return jsonResponse({
					message: {
						...mutablePo,
						hq_warehouse: body.data.hq_warehouse,
						hq_sales_order: "SORD-JURI-100-1",
					},
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Open mutable Ordered HQ PO -> shows Gudang HQ & Revisi PO inside ActionMenu.
		await wrapper.find('[data-po-row="PO-MUTABLE"]').trigger("click")
		await flushPromises()
		expect(wrapper.text()).toContain("Gudang Jakarta - JURI")
		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		expect(wrapper.find("[data-detail-revise-po]").exists()).toBe(true)
		expect(wrapper.find("[data-detail-cancel-po]").exists()).toBe(true)

		// Click Revisi PO -> supplier locked, switch warehouse to Gudang Barang Jadi, submit revision.
		await wrapper.find("[data-detail-revise-po]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-po-supplier]").attributes("disabled")).toBeDefined()
		await wrapper.find("[data-po-hq-warehouse]").setValue("Gudang Barang Jadi - JURI")
		await wrapper.find("[data-po-save-revision]").trigger("click")
		await flushPromises()

		const reviseCall = calls.find((c) => c.method === "ropi_pos_2.api.purchasing.revise_purchase_order")
		expect(reviseCall).toBeTruthy()
		expect(reviseCall.body.data.hq_warehouse).toBe("Gudang Barang Jadi - JURI")
		expect(wrapper.text()).toContain("SORD-JURI-100-1")

		// Open delivered HQ PO -> Revisi PO and Batalkan PO are hidden, locked hint shown.
		await wrapper.find('[data-po-row="PO-LOCKED"]').trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-detail-revise-po]").exists()).toBe(false)
		expect(wrapper.find("[data-detail-cancel-po]").exists()).toBe(false)
		expect(wrapper.find("[data-hq-locked-hint]").exists()).toBe(true)
	})

	test("Simple Mode keeps PO list clean (hides payment/delivery/receipt columns), auto-pulls stale HQ PO, and supports confirm receipt proof & shortage close", async () => {
		const auth = seedOutlet()
		auth.activeOutlet = { ...auth.activeOutlet, enable_inventory: 0, hq_bridge_mode: "Same-Site" }

		const calls = []
		let currentPo = {
			...SAMPLE_PO_HQ_DETAIL,
			hq_sync_status: "Synced",
			hq_sync_error: "",
			hq_so_status: "To Deliver and Bill",
			hq_delivery_status: "Belum Dikirim",
			hq_invoice_status: "Belum Ditagih",
			hq_last_synced_at: "2020-01-01 00:00:00",
			receipts: [
				{
					name: "PR-DOC-1",
					receipt_no: "OUT-1-PR-20261221-0001",
					receipt_date: "2026-12-21",
					status: "Posted",
					payment_status: "Belum Dibayar",
					grand_total: 168000,
					paid_amount: 0,
					outstanding_amount: 168000,
					proof_file: "/private/files/pos2-out-1-sj.png",
					skip_stock_update: 1,
					notes: "Kurang 6 karung",
					created_by_name: "Manajer Uji",
				},
			],
		}

		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: [currentPo] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: SAMPLE_PRODUCTS })
			}
			if (method === "ropi_pos_2.api.purchasing.get_purchase_order") {
				return jsonResponse({ message: currentPo })
			}
			if (method === "ropi_pos_2.api.purchasing.pull_hq_po_status") {
				currentPo = {
					...currentPo,
					hq_delivery_status: "Terkirim Penuh",
					hq_last_synced_at: "2099-01-01 00:00:00",
				}
				return jsonResponse({ message: { synced: true, po: currentPo } })
			}
			if (method === "ropi_pos_2.api.purchasing.create_purchase_receipt") {
				return jsonResponse({
					message: {
						name: "PR-DOC-2",
						receipt_no: "OUT-1-PR-20261224-0002",
						skip_stock_update: 1,
					},
				})
			}
			if (method === "ropi_pos_2.api.purchasing.close_po_with_shortage") {
				currentPo = {
					...currentPo,
					status: "Completed",
					shortage_closed: 1,
					shortage_close_reason: body.reason,
				}
				return jsonResponse({ message: currentPo })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Shortage close modal must stay unmounted until explicitly opened.
		expect(wrapper.find("[data-shortage-reason]").exists()).toBe(false)

		// Simple Mode table hides Delivery, Receipt, Payment, and Outstanding columns.
		const headers = wrapper.findAll("th").map((th) => th.text())
		expect(headers).not.toContain("Penerimaan")
		expect(headers).not.toContain("Pembayaran")
		expect(headers).not.toContain("Sisa Tagihan")
		expect(headers).not.toContain("Pengiriman HQ")

		await wrapper.find('[data-po-row="PO-DOC-HQ"]').trigger("click")
		await flushPromises()

		// Auto-pull triggered for stale HQ PO (>30s old) on detail open.
		expect(calls.some((c) => c.method === "ropi_pos_2.api.purchasing.pull_hq_po_status")).toBe(true)
		expect(wrapper.text()).toContain("Terkirim Penuh")

		// Simple Mode detail hides Payments section, shows Proof Receipts & Confirm/Shortage actions.
		expect(wrapper.find("[data-po-detail-payments]").exists()).toBe(false)
		expect(wrapper.find("[data-po-detail-receipts]").exists()).toBe(true)
		expect(wrapper.find("[data-detail-confirm-receipt]").exists()).toBe(true)
		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		expect(wrapper.find("[data-detail-close-shortage]").exists()).toBe(true)
		await wrapper.find("[data-action-menu-trigger]").trigger("click")

		// Open Confirm Receipt sheet -> reducing qty below remaining requires notes.
		await wrapper.find("[data-detail-confirm-receipt]").trigger("click")
		await wrapper.vm.$nextTick()
		expect(wrapper.find("[data-confirm-receipt-sheet]").exists()).toBe(true)
		const qtyInput = wrapper.find('[data-confirm-qty="0"]')
		await qtyInput.setValue("2")
		await wrapper.find("[data-confirm-receipt-form]").trigger("submit")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.purchasing.create_purchase_receipt")).toBe(false)
		expect(wrapper.text()).toContain("Catatan kendala wajib diisi")

		// Provide shortage notes and submit -> calls create_purchase_receipt.
		await wrapper.find("[data-confirm-notes]").setValue("Susulan 2, sisa 4 batal")
		await wrapper.find("[data-confirm-receipt-form]").trigger("submit")
		await flushPromises()
		const rcptCall = calls.find((c) => c.method === "ropi_pos_2.api.purchasing.create_purchase_receipt")
		expect(rcptCall).toBeTruthy()
		expect(rcptCall.body.data.purchase_order).toBe("PO-DOC-HQ")
		expect(rcptCall.body.data.notes).toBe("Susulan 2, sisa 4 batal")

		// Close PO with shortage via ActionMenu -> calls close_po_with_shortage.
		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		await wrapper.find("[data-detail-close-shortage]").trigger("click")
		await wrapper.vm.$nextTick()
		await wrapper.find("[data-shortage-reason]").setValue("Dikompensasi nota kredit HQ")
		await wrapper.find("[data-confirm-close-shortage]").trigger("click")
		await flushPromises()
		const closeCall = calls.find((c) => c.method === "ropi_pos_2.api.purchasing.close_po_with_shortage")
		expect(closeCall).toBeTruthy()
		expect(closeCall.body).toEqual({
			outlet: "OUT-1",
			name: "PO-DOC-HQ",
			reason: "Dikompensasi nota kredit HQ",
		})
	})

	test("Full Inventory Mode displays Pengiriman HQ (Delivery), Penerimaan (Receipts), and Pembayaran (Payment) chips on PO cards", async () => {
		seedOutlet()
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({
					message: [{ ...SAMPLE_PO_HQ, hq_delivery_status: "Dikirim Sebagian (50%)" }],
				})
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

		const card = wrapper.find('[data-po-row="PO-DOC-HQ"]')
		expect(card.exists()).toBe(true)
		expect(card.text()).toContain("Terima:")
		expect(card.text()).toContain("Bayar:")
		expect(card.text()).toContain("HQ: Dikirim Sebagian (50%)")
		expect(card.text()).toContain("Sisa:")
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
		expect(wrapper.find("[data-receipt-sheet]").exists()).toBe(true)
		await wrapper.find("[data-receipt-po]").setValue("PO-DOC-HQ")
		await flushPromises()

		// Only POI-1 (remaining 6) appears; POI-2 (received 5 of 5) is excluded
		expect(wrapper.findAll("[data-receipt-po-row]")).toHaveLength(1)
		expect(wrapper.find('[data-receipt-po-qty="0"]').element.value).toBe("6")
		expect(wrapper.find('[data-receipt-po-unit="0"]').text()).toBe("Kg")

		// Reject future receipt_date
		await wrapper.find("[data-receipt-date]").setValue("2099-12-31")
		await wrapper.find("[data-receipt-form]").trigger("submit")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.purchasing.create_purchase_receipt")).toBe(false)
		expect(wrapper.text()).toContain("tidak boleh melewati tanggal hari ini")
		await wrapper.find("[data-receipt-date]").setValue("2026-12-21")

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

	test("displays purchase UOM and live stock conversion preview in receipt dialog", async () => {
		const poConverted = {
			...SAMPLE_PO_HQ,
			name: "PO-CONV",
			po_no: "OUT-1-PO-CONV",
		}
		const poConvertedDetail = {
			...poConverted,
			items: [
				{
					name: "POI-CONV-1",
					product: "PROD-DOUGH",
					item_name_snapshot: "Dough Ropi Coklat",
					unit_name: "Pcs",
					purchase_uom: "Pack",
					conversion_factor: 12,
					qty: 2,
					received_qty: 0,
					unit_cost: 36000,
					line_total: 72000,
				},
			],
		}
		fetch.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.purchasing.list_purchase_receipts") return jsonResponse({ message: [] })
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") return jsonResponse({ message: SAMPLE_SUPPLIERS })
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({
					message: [
						{
							name: "PROD-DOUGH",
							product_name: "Dough Ropi Coklat",
							unit_name: "Pcs",
							purchase_uom: "Pack",
							purchase_conversion_factor: 12,
							hpp: 3000,
							track_stock: 1,
							is_active: 1,
						},
					],
				})
			}
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") return jsonResponse({ message: [poConverted] })
			if (method === "ropi_pos_2.api.purchasing.get_purchase_order") return jsonResponse({ message: poConvertedDetail })
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingReceiptsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-receipt]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-receipt-po]").setValue("PO-CONV")
		await flushPromises()

		expect(wrapper.find('[data-receipt-po-unit="0"]').text()).toBe("Pack")
		expect(wrapper.find('[data-receipt-po-converted="0"]').text()).toContain("+24 Pcs")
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
		await pickCombobox(wrapper, '[data-receipt-row-product="0"]', "PROD-1")
		expect(wrapper.find('[data-receipt-row-unit="0"]').text()).toBe("Kg")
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
		expect(wrapper.find("[data-payment-sheet]").exists()).toBe(true)
		expect(wrapper.find("[data-payment-form]").exists()).toBe(true)

		// Future payment_date blocked
		await wrapper.find("[data-payment-date]").setValue("2099-12-31")
		await wrapper.find("[data-payment-amount]").setValue("50000")
		await wrapper.find("[data-payment-form]").trigger("submit")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.purchasing.create_purchase_payment")).toBe(false)
		expect(wrapper.text()).toContain("tidak boleh melewati tanggal hari ini")
		await wrapper.find("[data-payment-date]").setValue("2026-12-21")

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

	test("converts local product HPP by purchase_conversion_factor when purchase_uom differs from stock unit in PO form", async () => {
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.purchasing.list_purchase_orders") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.purchasing.list_suppliers") {
				return jsonResponse({ message: SAMPLE_SUPPLIERS })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({
					message: [
						{
							name: "PROD-MILK",
							product_name: "Susu UHT",
							unit_name: "ml",
							purchase_uom: "Liter",
							purchase_conversion_factor: 1000,
							hpp: 18,
							is_active: 1,
						},
					],
				})
			}
			if (method === "ropi_pos_2.api.purchasing.save_purchase_order") {
				return jsonResponse({
					message: { ...SAMPLE_PO_DRAFT, name: "PO-UOM", status: "Draft" },
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(PurchasingOrdersPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-create-po]").trigger("click")
		await wrapper.find("[data-po-supplier]").setValue("SUP-LOCAL")
		await pickCombobox(wrapper, '[data-po-row-product="0"]', "PROD-MILK")
		expect(wrapper.find('[data-po-row-unit="0"]').text()).toBe("Liter")
		await wrapper.find('[data-po-row-qty="0"]').setValue("2")
		await wrapper.find("[data-po-save-draft]").trigger("click")
		await flushPromises()

		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.purchasing.save_purchase_order")
		expect(saveCall?.body?.data?.items?.[0]?.unit_cost).toBe(18000)
	})
})
