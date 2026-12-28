import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { defineComponent, h } from "vue"

vi.mock("@/utils/print/printService", () => ({
	getDevicePrintSettings: vi.fn(() => ({
		adapter: "browser",
		paper_width: "58mm",
		auto_print_receipt: false,
		auto_print_kitchen_slip: false,
		show_queue_on_slip: true,
	})),
	printCustomerReceipt: vi.fn(() => Promise.resolve({ ok: true })),
	printKitchenSlip: vi.fn(() => Promise.resolve({ ok: true })),
}))

import PackageBuilderDialog from "@/components/cashier/PackageBuilderDialog.vue"
import CheckoutDialog from "@/components/cashier/CheckoutDialog.vue"
import PendingRecoveryDialog from "@/components/cashier/PendingRecoveryDialog.vue"
import { PAYMENT_CATEGORY_ICONS } from "@/constants/icons"
import { PENDING_ATTEMPT_KEY, useCartStore } from "@/stores/cart"
import {
	getDevicePrintSettings,
	printCustomerReceipt,
	printKitchenSlip,
} from "@/utils/print/printService"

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

function makeSamplePackage() {
	return {
		name: "PKG-1",
		outlet: "OUT-1",
		package_name: "Paket Sarapan Hemat",
		category: "CAT-PAKET",
		base_price: 25000,
		description: "Roti + topping + minuman hangat",
		items: [
			{
				name: "PI-1",
				product: "PROD-BAG",
				product_name: "Paper Bag",
				qty: 1,
				idx: 1,
			},
			{
				name: "PI-2",
				product: "PROD-TISU",
				product_name: "Tisu Makan",
				qty: 2,
				idx: 2,
			},
		],
		groups: [
			{
				name: "PG-1",
				group_title: "Pilih Rasa Roti",
				min_select: 1,
				max_select: 1,
				sort_order: 1,
				idx: 1,
			},
			{
				name: "PG-2",
				group_title: "Pilih Topping",
				min_select: 1,
				max_select: 2,
				sort_order: 2,
				idx: 2,
			},
			{
				name: "PG-3",
				group_title: "Saus Ekstra",
				min_select: 0,
				max_select: 0,
				sort_order: 3,
				idx: 3,
			},
			{
				name: "PG-4",
				group_title: "Add-on Opsional",
				min_select: 0,
				max_select: 1,
				sort_order: 4,
				idx: 4,
			},
		],
		options: [
			{
				name: "OPT-ROTI-COK",
				group_title: "Pilih Rasa Roti",
				product: "PROD-COK",
				product_name: "Roti Coklat",
				extra_price: 0,
				idx: 1,
			},
			{
				name: "OPT-ROTI-KEJU",
				group_title: "Pilih Rasa Roti",
				product: "PROD-KEJU",
				product_name: "Roti Keju",
				extra_price: 3000,
				idx: 2,
			},
			{
				name: "OPT-TOP-A",
				group_title: "Pilih Topping",
				product: "PROD-ALMOND",
				product_name: "Almond",
				extra_price: 2000,
				idx: 1,
			},
			{
				name: "OPT-TOP-B",
				group_title: "Pilih Topping",
				product: "PROD-MESES",
				product_name: "Meses",
				extra_price: 1000,
				idx: 2,
			},
			{
				name: "OPT-TOP-C",
				group_title: "Pilih Topping",
				product: "PROD-KACANG",
				product_name: "Kacang",
				extra_price: 1500,
				idx: 3,
			},
			{
				name: "OPT-SAUS-1",
				group_title: "Saus Ekstra",
				product: "PROD-SAUS-1",
				product_name: "Saus Coklat",
				extra_price: 500,
				idx: 1,
			},
			{
				name: "OPT-SAUS-2",
				group_title: "Saus Ekstra",
				product: "PROD-SAUS-2",
				product_name: "Saus Karamel",
				extra_price: 1000,
				idx: 2,
			},
			{
				name: "OPT-SAUS-3",
				group_title: "Saus Ekstra",
				product: "PROD-SAUS-3",
				product_name: "Saus Vanilla",
				extra_price: 1000,
				idx: 3,
			},
			{
				name: "OPT-ADD-1",
				group_title: "Add-on Opsional",
				product: "PROD-TEH",
				product_name: "Teh Hangat",
				extra_price: 4000,
				idx: 1,
			},
		],
	}
}

function makePaymentMethods() {
	return [
		{
			name: "PM-CASH",
			method_name: "Tunai Kasir",
			payment_category: "Tunai",
			is_active: 1,
		},
		{
			name: "PM-QRIS",
			method_name: "QRIS Statis",
			payment_category: "QRIS",
			is_active: 1,
		},
		{
			name: "PM-TF",
			method_name: "Transfer BCA",
			payment_category: "Transfer",
			is_active: 1,
		},
		{
			name: "PM-EW",
			method_name: "GoPay",
			payment_category: "E-Wallet",
			is_active: 1,
		},
		{
			name: "PM-CARD",
			method_name: "Debit EDC",
			payment_category: "Kartu",
			is_active: 1,
		},
		{
			name: "PM-OFF",
			method_name: "Arsip Pay",
			payment_category: "Transfer",
			is_active: 0,
		},
	]
}

function makeOrder(overrides = {}) {
	return {
		name: "ORD-001",
		order_no: "OUT-1-20261221-0007",
		outlet: "OUT-1",
		order_datetime: "2026-12-21 09:15:00",
		client_request_id: "req-abc-123",
		is_training_order: 0,
		queue_number: 7,
		subtotal: 30000,
		discount_amount: 0,
		service_charge_amount: 0,
		tax_amount: 0,
		rounding_adjustment: 0,
		grand_total: 30000,
		payment_method: "PM-CASH",
		payment_method_name: "Tunai Kasir",
		payment_category: "Tunai",
		tender_amount: 50000,
		change_amount: 20000,
		items: [],
		...overrides,
	}
}

function seedCart(cart, previewOverrides = {}) {
	cart.setOutlet("OUT-1")
	cart.addProduct({ name: "PROD-1", product_name: "Roti Coklat", price: 15000 }, 2)
	cart.preview = {
		subtotal: 30000,
		discount_label: "",
		discount_amount: 0,
		service_charge_label: "Service",
		service_charge_pct: 0,
		service_charge_amount: 0,
		tax_label: "PB1",
		tax_pct: 0,
		tax_amount: 0,
		rounding_adjustment: 0,
		grand_total: 30000,
		stock_warnings: [],
		...previewOverrides,
	}
}

describe("PackageBuilderDialog", () => {
	const globalMount = { stubs: { Teleport: true } }

	test("renders fixed items, enforces single/multi/unlimited rules, computes live total, and emits exact shape", async () => {
		const pkg = makeSamplePackage()
		const wrapper = mount(PackageBuilderDialog, {
			props: { open: true, pkg },
			global: globalMount,
		})

		expect(wrapper.text()).toContain("Paket Sarapan Hemat")
		expect(wrapper.text()).toContain("Paper Bag")
		expect(wrapper.text()).toContain("Tisu Makan")
		expect(wrapper.text()).toContain("2")

		// Confirm disabled until min_select on required groups is satisfied.
		const confirmBtn = () => wrapper.find("[data-pkg-confirm]")
		expect(confirmBtn().attributes("disabled")).toBeDefined()

		// Single select replaces choice when another option is clicked.
		await wrapper.find('[data-pkg-option="OPT-ROTI-COK"]').trigger("click")
		expect(
			wrapper.find('[data-pkg-option="OPT-ROTI-COK"]').attributes("aria-pressed"),
		).toBe("true")
		await wrapper.find('[data-pkg-option="OPT-ROTI-KEJU"]').trigger("click")
		expect(
			wrapper.find('[data-pkg-option="OPT-ROTI-COK"]').attributes("aria-pressed"),
		).toBe("false")
		expect(
			wrapper.find('[data-pkg-option="OPT-ROTI-KEJU"]').attributes("aria-pressed"),
		).toBe("true")
		// Clicking the selected option on min_select=1 group keeps it selected.
		await wrapper.find('[data-pkg-option="OPT-ROTI-KEJU"]').trigger("click")
		expect(
			wrapper.find('[data-pkg-option="OPT-ROTI-KEJU"]').attributes("aria-pressed"),
		).toBe("true")

		// Still disabled because Topping requires min_select=1.
		expect(confirmBtn().attributes("disabled")).toBeDefined()

		// Multi select up to max_select=2 disables the 3rd unselected option.
		await wrapper.find('[data-pkg-option="OPT-TOP-A"]').trigger("click")
		await wrapper.find('[data-pkg-option="OPT-TOP-B"]').trigger("click")
		expect(
			wrapper.find('[data-pkg-option="OPT-TOP-C"]').attributes("disabled"),
		).toBeDefined()
		expect(confirmBtn().attributes("disabled")).toBeUndefined()

		// Decrementing one via '-' stepper re-enables the 3rd option.
		await wrapper.find('[data-pkg-option-dec="OPT-TOP-B"]').trigger("click")
		expect(
			wrapper.find('[data-pkg-option="OPT-TOP-C"]').attributes("disabled"),
		).toBeUndefined()
		await wrapper.find('[data-pkg-option="OPT-TOP-C"]').trigger("click")

		// Unlimited group (max_select === 0) allows selecting all 3 options.
		await wrapper.find('[data-pkg-option="OPT-SAUS-1"]').trigger("click")
		await wrapper.find('[data-pkg-option="OPT-SAUS-2"]').trigger("click")
		await wrapper.find('[data-pkg-option="OPT-SAUS-3"]').trigger("click")
		expect(
			wrapper.find('[data-pkg-option="OPT-SAUS-3"]').attributes("aria-pressed"),
		).toBe("true")

		// Optional single-select (min_select === 0, max_select === 1) toggles off on second click.
		await wrapper.find('[data-pkg-option="OPT-ADD-1"]').trigger("click")
		expect(
			wrapper.find('[data-pkg-option="OPT-ADD-1"]').attributes("aria-pressed"),
		).toBe("true")
		await wrapper.find('[data-pkg-option="OPT-ADD-1"]').trigger("click")
		expect(
			wrapper.find('[data-pkg-option="OPT-ADD-1"]').attributes("aria-pressed"),
		).toBe("false")

		// Unit price: 25000 + 3000 + 2000 + 1500 + 500 + 1000 + 1000 = 34000.
		expect(wrapper.find("[data-pkg-unit-price]").text()).toContain("Rp 34.000")

		// Qty stepper increments to 2 -> line total Rp 68.000.
		expect(wrapper.find("[data-pkg-qty-dec]").attributes("disabled")).toBeDefined()
		await wrapper.find("[data-pkg-qty-inc]").trigger("click")
		expect(wrapper.find("[data-pkg-qty-value]").text()).toBe("2")
		expect(wrapper.find("[data-pkg-line-total]").text()).toContain("Rp 68.000")

		await wrapper.find("[data-pkg-note]").setValue("Tanpa wijen")
		await confirmBtn().trigger("click")

		const emitted = wrapper.emitted("confirm")
		expect(emitted).toHaveLength(1)
		expect(emitted[0][0]).toEqual({
			pkg,
			qty: 2,
			itemNote: "Tanpa wijen",
			selectedOptions: [
				{
					name: "OPT-ROTI-KEJU",
					group_title: "Pilih Rasa Roti",
					product: "PROD-KEJU",
					product_name: "Roti Keju",
					extra_price: 3000,
				},
				{
					name: "OPT-TOP-A",
					group_title: "Pilih Topping",
					product: "PROD-ALMOND",
					product_name: "Almond",
					extra_price: 2000,
				},
				{
					name: "OPT-TOP-C",
					group_title: "Pilih Topping",
					product: "PROD-KACANG",
					product_name: "Kacang",
					extra_price: 1500,
				},
				{
					name: "OPT-SAUS-1",
					group_title: "Saus Ekstra",
					product: "PROD-SAUS-1",
					product_name: "Saus Coklat",
					extra_price: 500,
				},
				{
					name: "OPT-SAUS-2",
					group_title: "Saus Ekstra",
					product: "PROD-SAUS-2",
					product_name: "Saus Karamel",
					extra_price: 1000,
				},
				{
					name: "OPT-SAUS-3",
					group_title: "Saus Ekstra",
					product: "PROD-SAUS-3",
					product_name: "Saus Vanilla",
					extra_price: 1000,
				},
			],
		})
		expect(wrapper.emitted("update:open")).toEqual([[false]])
	})

	test("resets local state when reopened or switched to another package", async () => {
		const pkg1 = makeSamplePackage()
		const pkg2 = {
			...makeSamplePackage(),
			name: "PKG-2",
			package_name: "Paket Sore",
			groups: [],
			options: [],
		}
		const wrapper = mount(PackageBuilderDialog, {
			props: { open: true, pkg: pkg1 },
			global: globalMount,
		})

		await wrapper.find('[data-pkg-option="OPT-ROTI-COK"]').trigger("click")
		await wrapper.find("[data-pkg-qty-inc]").trigger("click")
		await wrapper.find("[data-pkg-note]").setValue("Catatan lama")

		await wrapper.setProps({ open: false })
		await wrapper.setProps({ open: true })
		expect(wrapper.find("[data-pkg-qty-value]").text()).toBe("1")
		expect(wrapper.find("[data-pkg-note]").element.value).toBe("")
		expect(
			wrapper.find('[data-pkg-option="OPT-ROTI-COK"]').attributes("aria-pressed"),
		).toBe("false")

		await wrapper.find("[data-pkg-qty-inc]").trigger("click")
		await wrapper.setProps({ pkg: pkg2 })
		expect(wrapper.find("[data-pkg-qty-value]").text()).toBe("1")
		expect(wrapper.text()).toContain("Paket Sore")
	})

	test("guards rapid double-click confirm so confirm emits only once", async () => {
		const pkg = {
			...makeSamplePackage(),
			groups: [],
			options: [],
		}
		const wrapper = mount(PackageBuilderDialog, {
			props: { open: true, pkg },
			global: globalMount,
		})

		const btn = wrapper.find("[data-pkg-confirm]")
		await btn.trigger("click")
		await btn.trigger("click")

		expect(wrapper.emitted("confirm")).toHaveLength(1)
		expect(wrapper.emitted("update:open")).toEqual([[false]])
	})

	test("disables inactive options, keeps missing-name fallback keys unique, prunes stale keys, and flags insufficient options", async () => {
		const pkg = {
			name: "PKG-EDGE",
			package_name: "Paket Uji",
			base_price: 20000,
			items: [],
			groups: [
				{ name: "G-1", group_title: "Pilih Rasa", min_select: 1, max_select: 2 },
				{ name: "G-2", group_title: "Bonus", min_select: 2, max_select: 2 },
			],
			options: [
				{ group_title: "Pilih Rasa", product: "PROD-DUP", product_name: "Dup A", extra_price: 1000, is_active: 1 },
				{ group_title: "Pilih Rasa", product: "PROD-DUP", product_name: "Dup B", extra_price: 2000, is_active: 1 },
				{ name: "OPT-OFF", group_title: "Pilih Rasa", product: "PROD-OFF", product_name: "Habis", extra_price: 0, is_active: 0 },
				{ name: "OPT-B1", group_title: "Bonus", product: "PROD-B1", product_name: "Bonus 1", extra_price: 0, is_active: 0 },
			],
		}
		const wrapper = mount(PackageBuilderDialog, {
			props: { open: true, pkg },
			global: globalMount,
		})

		// Inactive option is disabled and marked inside its card.
		const offBtn = wrapper.find('[data-pkg-option="OPT-OFF"]')
		expect(offBtn.attributes("disabled")).toBeDefined()
		expect(wrapper.find('[data-pkg-group="Pilih Rasa"]').text()).toContain("Nonaktif")

		// Missing opt.name options have distinct keys and increment independently.
		const rasaButtons = wrapper
			.find('[data-pkg-group="Pilih Rasa"]')
			.findAll("[data-pkg-option]")
		const key0 = rasaButtons[0].attributes("data-pkg-option")
		const key1 = rasaButtons[1].attributes("data-pkg-option")
		expect(key0).not.toBe(key1)
		await rasaButtons[0].trigger("click")
		const freshButtons = wrapper
			.find('[data-pkg-group="Pilih Rasa"]')
			.findAll("[data-pkg-option]")
		expect(freshButtons[0].attributes("aria-pressed")).toBe("true")
		expect(freshButtons[1].attributes("aria-pressed")).toBe("false")

		// Group with min_select > 0 and 0 active options renders alert error and disables confirm.
		const bonusGroup = wrapper.find('[data-pkg-group="Bonus"]')
		expect(bonusGroup.find('[role="alert"]').text()).toContain("Belum ada opsi aktif")
		expect(bonusGroup.attributes("aria-describedby")).toBeTruthy()
		expect(wrapper.find("[data-pkg-confirm]").attributes("disabled")).toBeDefined()

		// Updating pkg with same name prunes stale option keys and recomputes validity.
		await wrapper.setProps({
			pkg: {
				...pkg,
				groups: [{ name: "G-1", group_title: "Pilih Rasa", min_select: 1, max_select: 2 }],
				options: [
					{ name: "OPT-NEW", group_title: "Pilih Rasa", product: "PROD-NEW", product_name: "Rasa Baru", extra_price: 3000, is_active: 1 },
				],
			},
		})
		expect(wrapper.find("[data-pkg-unit-price]").text()).toContain("Rp 20.000")
		expect(wrapper.find("[data-pkg-confirm]").attributes("disabled")).toBeDefined()
	})

	test("allows repeating a single flavor up to min_select/max_select like POS Next (e.g. Paket Goodiebag 6 Roti)", async () => {
		const pkg = {
			name: "PKG-GB6",
			package_name: "Paket Goodiebag 6 Roti",
			base_price: 60000,
			items: [{ product: "PROD-BAG", product_name: "Goodiebag", qty: 1 }],
			groups: [{ name: "G-RASA", group_title: "Rasa", min_select: 6, max_select: 6 }],
			options: [
				{
					name: "OPT-BUTTER",
					group_title: "Rasa",
					product: "PROD-BUTTER",
					product_name: "Ropi Butter",
					extra_price: 1000,
					is_active: 1,
				},
			],
		}
		const wrapper = mount(PackageBuilderDialog, {
			props: { open: true, pkg },
			global: globalMount,
		})

		const addBtn = () => wrapper.find('[data-pkg-option="OPT-BUTTER"]')
		expect(wrapper.find("[data-pkg-confirm]").attributes("disabled")).toBeDefined()
		for (let i = 0; i < 6; i += 1) {
			await addBtn().trigger("click")
		}
		expect(wrapper.find('[data-pkg-option-qty="OPT-BUTTER"]').text()).toBe("6")
		expect(addBtn().attributes("disabled")).toBeDefined()
		expect(wrapper.find("[data-pkg-unit-price]").text()).toContain("Rp 66.000")
		expect(wrapper.find("[data-pkg-confirm]").attributes("disabled")).toBeUndefined()

		await wrapper.find("[data-pkg-confirm]").trigger("click")
		const emitted = wrapper.emitted("confirm")
		expect(emitted).toHaveLength(1)
		expect(emitted[0][0].selectedOptions).toHaveLength(6)
		expect(emitted[0][0].selectedOptions.every((o) => o.name === "OPT-BUTTER")).toBe(true)
	})

	test("caps mandatory group with max_select=0 at min_select so package quota never overflows", async () => {
		const pkg = {
			name: "PKG-GB6-LEGACY",
			package_name: "Paket Goodiebag 6 Roti",
			base_price: 60000,
			items: [{ product: "PROD-BAG", product_name: "Ropi Butter", qty: 1 }],
			groups: [{ name: "G-RASA", group_title: "Rasa", min_select: 6, max_select: 0 }],
			options: [
				{
					name: "OPT-BUTTER",
					group_title: "Rasa",
					product: "PROD-BUTTER",
					product_name: "Ropi Butter",
					extra_price: 1000,
					is_active: 1,
				},
			],
		}
		const wrapper = mount(PackageBuilderDialog, {
			props: { open: true, pkg },
			global: globalMount,
		})

		const addBtn = () => wrapper.find('[data-pkg-option="OPT-BUTTER"]')
		for (let i = 0; i < 10; i += 1) {
			await addBtn().trigger("click")
		}
		expect(wrapper.find('[data-pkg-option-qty="OPT-BUTTER"]').text()).toBe("6")
		expect(addBtn().attributes("disabled")).toBeDefined()
		expect(wrapper.text()).toContain("6 / 6 dipilih")
		expect(wrapper.text()).not.toContain("7 / 6")
	})
})

describe("CheckoutDialog", () => {
	const globalMount = { stubs: { Teleport: true } }

	beforeEach(() => {
		localStorage.clear()
		setActivePinia(createPinia())
		window.boot = { csrf_token: "csrf-test-123" }
		getDevicePrintSettings.mockReturnValue({
			adapter: "browser",
			paper_width: "58mm",
			auto_print_receipt: false,
			auto_print_kitchen_slip: false,
			show_queue_on_slip: true,
		})
		printCustomerReceipt.mockReset().mockResolvedValue({ ok: true })
		printKitchenSlip.mockReset().mockResolvedValue({ ok: true })
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		vi.unstubAllGlobals()
	})

	test("renders preview breakdown, stock warnings, dynamic payment icons, and hides inactive methods", () => {
		const cart = useCartStore()
		seedCart(cart, {
			subtotal: 30000,
			discount_label: "Promo Pagi",
			discount_amount: 3000,
			service_charge_label: "Service",
			service_charge_pct: 5,
			service_charge_amount: 1350,
			tax_label: "PB1",
			tax_pct: 10,
			tax_amount: 2835,
			rounding_adjustment: -185,
			grand_total: 31000,
			stock_warnings: [
				{ product: "PROD-1", product_name: "Roti Coklat", required_qty: 2, available_qty: 1 },
			],
		})

		const wrapper = mount(CheckoutDialog, {
			props: {
				open: true,
				outlet: "OUT-1",
				outletInfo: { name: "OUT-1", outlet_name: "Outlet Utama" },
				paymentMethods: makePaymentMethods(),
			},
			global: globalMount,
		})

		expect(wrapper.text()).toContain("Ringkasan Pesanan")
		expect(wrapper.text()).toContain("2x Roti Coklat")
		expect(wrapper.text()).toContain("Pelanggan Umum")
		expect(wrapper.text()).toContain("Subtotal (2 barang)")
		expect(wrapper.text()).toContain("Promo Pagi")
		expect(wrapper.text()).toContain("-Rp 3.000")
		expect(wrapper.text()).toContain("Service (5%)")
		expect(wrapper.text()).toContain("Rp 1.350")
		expect(wrapper.text()).toContain("PB1 (10%)")
		expect(wrapper.text()).toContain("Rp 2.835")
		expect(wrapper.text()).toContain("-Rp 185")
		expect(wrapper.text()).toContain("Rp 31.000")
		expect(wrapper.text()).toContain("Roti Coklat")
		expect(wrapper.find('[data-payment-method="PM-OFF"]').exists()).toBe(false)

		for (const [category, icon] of Object.entries(PAYMENT_CATEGORY_ICONS)) {
			const method = makePaymentMethods().find((pm) => pm.payment_category === category)
			expect(
				wrapper.find(`[data-payment-method="${method.name}"] .ms`).text(),
			).toBe(icon)
		}
	})

	test("handles cash denominations, shortfall/change, non-cash exact nominal, and shiftDisabled", async () => {
		const cart = useCartStore()
		seedCart(cart, { grand_total: 18000 })

		const wrapper = mount(CheckoutDialog, {
			props: {
				open: true,
				outlet: "OUT-1",
				paymentMethods: makePaymentMethods(),
				shiftDisabled: false,
			},
			global: globalMount,
		})

		// First active cash method is preselected and shows initial shortfall until tender is filled.
		const payBtn = () => wrapper.find("[data-checkout-submit]")
		expect(payBtn().attributes("disabled")).toBeDefined()
		expect(wrapper.find("[data-cash-status]").text()).toContain("Kekurangan Bayar")
		expect(wrapper.find("[data-cash-status]").text()).toContain("Rp 18.000")

		// Entering shortfall shows warning and keeps submit disabled.
		await wrapper.find("[data-checkout-tender]").setValue("15000")
		expect(wrapper.find("[data-cash-status]").text()).toContain("Kekurangan Bayar")
		expect(wrapper.find("[data-cash-status]").text()).toContain("Rp 3.000")
		expect(payBtn().attributes("disabled")).toBeDefined()

		// Clicking Rp 20.000 quick denomination computes Rp 2.000 change.
		const quick20k = wrapper
			.findAll("[data-quick-denom]")
			.find((btn) => btn.text().includes("20.000"))
		expect(quick20k).toBeTruthy()
		await quick20k.trigger("click")
		expect(wrapper.text()).toContain("Kembalian")
		expect(wrapper.text()).toContain("Rp 2.000")
		expect(payBtn().attributes("disabled")).toBeUndefined()

		// Quick Uang Pas sets exact tender and Rp 0 change.
		await wrapper.find('[data-quick-denom="exact"]').trigger("click")
		expect(wrapper.text()).toContain("Kembalian")
		expect(wrapper.text()).toContain("Rp 0")

		// POS Next cash shortcuts: 2x2 quick bills + 4 additive chips (+5/+10/+20/+50 rb) + clear X.
		expect(wrapper.findAll("[data-quick-denom]").map((b) => b.text())).toEqual([
			"Uang Pas",
			"Rp 20.000",
			"Rp 50.000",
			"Rp 100.000",
		])
		await wrapper.find("[data-checkout-tender-clear]").trigger("click")
		expect(wrapper.find("[data-checkout-tender-clear]").exists()).toBe(false)
		expect(payBtn().attributes("disabled")).toBeDefined()

		await wrapper.find('[data-tender-add="10000"]').trigger("click")
		await wrapper.find('[data-tender-add="20000"]').trigger("click")
		expect(wrapper.find("[data-cash-status]").text()).toContain("Kembalian")
		expect(wrapper.find("[data-cash-status]").text()).toContain("Rp 12.000")
		expect(payBtn().attributes("disabled")).toBeUndefined()

		// Switching to non-cash hides tender input and shows exact nominal notice.
		await wrapper.find('[data-payment-method="PM-QRIS"]').trigger("click")
		expect(wrapper.find("[data-checkout-tender]").exists()).toBe(false)
		expect(wrapper.text()).toContain("Nominal pas: Rp 18.000")
		expect(payBtn().attributes("disabled")).toBeUndefined()

		// shiftDisabled disables Pay button even when payment is valid.
		await wrapper.setProps({ shiftDisabled: true })
		expect(payBtn().attributes("disabled")).toBeDefined()
	})

	test("quick cash denominations never include bills below grand_total and success card uses category icon", async () => {
		const cart = useCartStore()
		seedCart(cart, { grand_total: 23000 })
		const wrapper = mount(CheckoutDialog, {
			props: {
				open: true,
				outlet: "OUT-1",
				outletInfo: { name: "OUT-1", outlet_name: "Outlet Utama" },
				paymentMethods: makePaymentMethods(),
			},
			global: globalMount,
		})
		const denomKeys = wrapper
			.findAll("[data-quick-denom]")
			.map((btn) => btn.attributes("data-quick-denom"))
		expect(denomKeys).toContain("exact")
		expect(denomKeys).not.toContain("20000")
		expect(denomKeys).toContain("50000")
		expect(denomKeys).toContain("100000")

		await wrapper.setProps({
			initialOrder: makeOrder({
				payment_method_name: "QRIS Toko",
				payment_category: "QRIS",
			}),
		})
		expect(wrapper.find(".success-receipt-method .ms").text()).toBe("qr_code_2")
	})

	test("persists pendingAttempt BEFORE submit_order settles, clears cart without wiping success view, and auto-prints with non-blocking failure warning", async () => {
		const cart = useCartStore()
		seedCart(cart, { grand_total: 30000 })
		getDevicePrintSettings.mockReturnValue({
			adapter: "browser",
			paper_width: "58mm",
			auto_print_receipt: true,
			auto_print_kitchen_slip: true,
			show_queue_on_slip: true,
		})
		printKitchenSlip.mockRejectedValueOnce(new Error("Printer dapur offline"))

		const deferred = makeDeferred()
		let pendingDuringRequest = null
		fetch.mockImplementation((url) => {
			if (url.endsWith("ropi_pos_2.api.cashier.submit_order")) {
				pendingDuringRequest = JSON.parse(localStorage.getItem(PENDING_ATTEMPT_KEY) || "null")
				return deferred.promise
			}
			throw new Error(`Unexpected URL: ${url}`)
		})

		const outletInfo = { name: "OUT-1", outlet_name: "Outlet Utama" }
		const wrapper = mount(CheckoutDialog, {
			props: {
				open: true,
				outlet: "OUT-1",
				outletInfo,
				paymentMethods: makePaymentMethods(),
			},
			global: globalMount,
		})

		await wrapper.find("[data-checkout-order-note]").setValue("Jangan pakai plastik")
		await wrapper.find('[data-quick-denom="exact"]').trigger("click")
		await wrapper.find("[data-checkout-submit]").trigger("click")

		expect(pendingDuringRequest).not.toBeNull()
		expect(pendingDuringRequest["OUT-1"].client_request_id).toBeTruthy()
		expect(pendingDuringRequest["OUT-1"].payload.order_note).toBe("Jangan pakai plastik")
		expect(pendingDuringRequest["OUT-1"].payload.tender_amount).toBe(30000)
		// Active submit must not flash the previous-unresolved-payment guard banner.
		expect(wrapper.find(".pending-guard-box").exists()).toBe(false)
		expect(wrapper.find("[data-checkout-open-recovery]").exists()).toBe(false)

		const order = makeOrder({
			queue_number: 14,
			is_training_order: 1,
			tender_amount: 30000,
			change_amount: 0,
		})
		deferred.resolve(jsonResponse({ message: { order, idempotent_replay: false } }))
		await flushPromises()

		expect(localStorage.getItem(PENDING_ATTEMPT_KEY)).toBeNull()
		expect(cart.items).toHaveLength(0)
		expect(wrapper.emitted("completed")).toEqual([[order]])

		// Success view survives cart clear and shows queue + training banner + print warning.
		expect(wrapper.find("[data-checkout-success]").exists()).toBe(true)
		expect(wrapper.text()).toContain("Transaksi Berhasil")
		expect(wrapper.text()).toContain(order.order_no)
		expect(wrapper.text()).toContain("#14")
		expect(wrapper.text()).toContain("*** STRUK TRAINING ***")
		expect(wrapper.text()).toContain("Printer dapur offline")
		expect(printCustomerReceipt).toHaveBeenCalledWith(order, outletInfo)
		expect(printKitchenSlip).toHaveBeenCalledWith(order, outletInfo)
	})

	test("handles zero-total cash order cleanly, hides non-exact denoms, rejects negative tender, and strips tender_amount for non-cash", async () => {
		const cart = useCartStore()
		seedCart(cart, { grand_total: 0, subtotal: 0 })
		fetch.mockResolvedValue(
			jsonResponse({ message: { order: makeOrder({ grand_total: 0, tender_amount: 0, change_amount: 0 }) } }),
		)

		const wrapper = mount(CheckoutDialog, {
			props: {
				open: true,
				outlet: "OUT-1",
				paymentMethods: makePaymentMethods(),
			},
			global: globalMount,
		})

		// Zero-total cash shows only Uang Pas quick denomination button.
		const zeroDenoms = wrapper.findAll("[data-quick-denom]")
		expect(zeroDenoms).toHaveLength(1)
		expect(zeroDenoms[0].attributes("data-quick-denom")).toBe("exact")

		// Negative tender is flagged and disables submit without storing negative value.
		await wrapper.find("[data-checkout-tender]").setValue("-5000")
		expect(wrapper.text()).toContain("tidak boleh bernilai negatif")
		expect(cart.tenderAmount).toBeNull()
		expect(wrapper.find("[data-checkout-submit]").attributes("disabled")).toBeDefined()

		await wrapper.find("[data-checkout-tender]").setValue("")
		expect(wrapper.find("[data-checkout-submit]").attributes("disabled")).toBeUndefined()
		await wrapper.find("[data-checkout-submit]").trigger("click")
		await flushPromises()
		const body1 = JSON.parse(fetch.mock.calls[0][1].body)
		expect(body1.payload.tender_amount).toBe(0)

		// Verify stale cash tender_amount is stripped when switching to non-cash.
		fetch.mockClear()
		seedCart(cart, { grand_total: 30000 })
		cart.tenderAmount = 50000
		await wrapper.setProps({ open: false })
		await wrapper.setProps({ open: true })
		await wrapper.find('[data-payment-method="PM-QRIS"]').trigger("click")
		await wrapper.find("[data-checkout-submit]").trigger("click")
		await flushPromises()
		const body2 = JSON.parse(fetch.mock.calls[0][1].body)
		expect(body2.payload.payment_method).toBe("PM-QRIS")
		expect(body2.payload.tender_amount).toBeUndefined()
	})

	test("clears pendingAttempt and shows inline error on 4xx response", async () => {
		const cart = useCartStore()
		seedCart(cart, { grand_total: 30000 })
		fetch.mockResolvedValue(
			jsonResponse({ message: "Stok Roti Coklat tidak mencukupi.", exc_type: "ValidationError" }, 417),
		)

		const wrapper = mount(CheckoutDialog, {
			props: {
				open: true,
				outlet: "OUT-1",
				paymentMethods: makePaymentMethods(),
			},
			global: globalMount,
		})

		await wrapper.find('[data-quick-denom="exact"]').trigger("click")
		await wrapper.find("[data-checkout-submit]").trigger("click")
		await flushPromises()

		expect(localStorage.getItem(PENDING_ATTEMPT_KEY)).toBeNull()
		expect(cart.pendingAttempt).toBeNull()
		expect(wrapper.emitted("needs-recovery")).toBeUndefined()
		expect(wrapper.text()).toContain("Stok Roti Coklat tidak mencukupi.")
	})

	test("keeps pendingAttempt and emits needs-recovery on 502 error", async () => {
		const cart = useCartStore()
		seedCart(cart, { grand_total: 30000 })
		fetch.mockResolvedValueOnce(jsonResponse({ message: "Server error" }, 502))

		const wrapper = mount(CheckoutDialog, {
			props: {
				open: true,
				outlet: "OUT-1",
				paymentMethods: makePaymentMethods(),
			},
			global: globalMount,
		})

		await wrapper.find('[data-quick-denom="exact"]').trigger("click")
		await wrapper.find("[data-checkout-submit]").trigger("click")
		await flushPromises()

		expect(cart.pendingAttempt).not.toBeNull()
		expect(wrapper.emitted("needs-recovery")).toHaveLength(1)
		expect(wrapper.emitted("update:open")).toEqual([[false]])
	})

	test("keeps pendingAttempt and emits needs-recovery on network error", async () => {
		const cart = useCartStore()
		seedCart(cart, { grand_total: 30000 })
		fetch.mockRejectedValueOnce(new TypeError("Failed to fetch"))

		const wrapper = mount(CheckoutDialog, {
			props: {
				open: true,
				outlet: "OUT-1",
				paymentMethods: makePaymentMethods(),
			},
			global: globalMount,
		})

		await wrapper.find('[data-quick-denom="exact"]').trigger("click")
		await wrapper.find("[data-checkout-submit]").trigger("click")
		await flushPromises()

		expect(cart.pendingAttempt).not.toBeNull()
		expect(wrapper.emitted("needs-recovery")).toHaveLength(1)
		expect(wrapper.emitted("update:open")).toEqual([[false]])
	})

	test("treats HTTP 408 Request Timeout as ambiguous and keeps pendingAttempt", async () => {
		const cart = useCartStore()
		seedCart(cart, { grand_total: 30000 })
		fetch.mockResolvedValueOnce(jsonResponse({ message: "Request Timeout" }, 408))

		const wrapper = mount(CheckoutDialog, {
			props: {
				open: true,
				outlet: "OUT-1",
				paymentMethods: makePaymentMethods(),
			},
			global: globalMount,
		})

		await wrapper.find('[data-quick-denom="exact"]').trigger("click")
		await wrapper.find("[data-checkout-submit]").trigger("click")
		await flushPromises()

		expect(cart.pendingAttempt).not.toBeNull()
		expect(wrapper.emitted("needs-recovery")).toHaveLength(1)
		expect(wrapper.emitted("update:open")).toEqual([[false]])
	})

	test("blocks submit and routes to existing pendingAttempt without overwriting client_request_id", async () => {
		const cart = useCartStore()
		seedCart(cart, { grand_total: 30000 })
		const existing = cart.createPendingAttempt(
			"OUT-1",
			{
				client_request_id: "req-existing-111",
				items: [{ product: "PROD-1", qty: 2 }],
				payment_method: "PM-CASH",
				tender_amount: 30000,
			},
			{ total: 30000, item_count: 2, payment_method_name: "Tunai Kasir" },
		)

		const wrapper = mount(CheckoutDialog, {
			props: {
				open: true,
				outlet: "OUT-1",
				paymentMethods: makePaymentMethods(),
			},
			global: globalMount,
		})

		await wrapper.find('[data-quick-denom="exact"]').trigger("click")
		expect(wrapper.text()).toContain("pembayaran sebelumnya yang statusnya belum pasti")
		expect(wrapper.find("[data-checkout-submit]").attributes("disabled")).toBeDefined()

		await wrapper.find("[data-checkout-open-recovery]").trigger("click")
		expect(fetch).not.toHaveBeenCalled()
		expect(cart.pendingAttempt.client_request_id).toBe("req-existing-111")
		expect(wrapper.emitted("needs-recovery")).toEqual([[existing]])
		expect(wrapper.emitted("update:open")).toEqual([[false]])

		// Even if localStorage holds an unresolved attempt not yet reflected in store, handleSubmit refuses to overwrite.
		cart.pendingAttempt = null
		await wrapper.setProps({ open: true })
		await wrapper.vm.handleSubmit()
		expect(fetch).not.toHaveBeenCalled()
		const stored = JSON.parse(localStorage.getItem(PENDING_ATTEMPT_KEY))
		expect(stored["OUT-1"].client_request_id).toBe("req-existing-111")
	})

	test("continues auto-print when parent mirrors completed order into initialOrder and isolates receipt print failure", async () => {
		const cart = useCartStore()
		seedCart(cart, { grand_total: 30000 })
		getDevicePrintSettings.mockReturnValue({
			adapter: "browser",
			paper_width: "58mm",
			auto_print_receipt: true,
			auto_print_kitchen_slip: true,
			show_queue_on_slip: true,
		})
		printCustomerReceipt.mockRejectedValueOnce(new Error("Kertas struk habis"))

		const deferred = makeDeferred()
		fetch.mockReturnValueOnce(deferred.promise)

		const outletInfo = { name: "OUT-1", outlet_name: "Outlet Utama" }
		const wrapper = mount(CheckoutDialog, {
			props: {
				open: true,
				outlet: "OUT-1",
				outletInfo,
				paymentMethods: makePaymentMethods(),
			},
			global: globalMount,
		})

		await wrapper.find('[data-quick-denom="exact"]').trigger("click")
		await wrapper.find("[data-checkout-submit]").trigger("click")
		// Controls stay locked while submitting.
		expect(wrapper.find('[data-payment-method="PM-QRIS"]').attributes("disabled")).toBeDefined()
		expect(wrapper.find("[data-checkout-tender]").attributes("disabled")).toBeDefined()
		expect(wrapper.find("[data-checkout-order-note]").attributes("disabled")).toBeDefined()

		const order = makeOrder()
		deferred.resolve(jsonResponse({ message: { order } }))
		await flushPromises()
		// Simulate parent echoing @completed order back into initialOrder immediately.
		await wrapper.setProps({ initialOrder: order })
		await flushPromises()

		expect(printCustomerReceipt).toHaveBeenCalledWith(order, outletInfo)
		expect(printKitchenSlip).toHaveBeenCalledWith(order, outletInfo)
		expect(wrapper.text()).toContain("Kertas struk habis")
	})

	test("re-selects payment method when active method disappears, handles preview fallback/loading/error, and tracks printingTarget per button", async () => {
		const cart = useCartStore()
		cart.setOutlet("OUT-1")
		cart.addProduct({ name: "PROD-1", product_name: "Roti Coklat", price: 15000 }, 2)
		cart.preview = null
		cart.previewError = "Gagal memuat promo"

		const wrapper = mount(CheckoutDialog, {
			props: {
				open: true,
				outlet: "OUT-1",
				paymentMethods: makePaymentMethods(),
			},
			global: globalMount,
		})

		expect(wrapper.text()).toContain("Estimasi sementara")
		expect(wrapper.text()).toContain("Gagal memuat promo")

		cart.previewLoading = true
		await wrapper.find('[data-quick-denom="exact"]').trigger("click")
		expect(wrapper.find("[data-checkout-submit]").attributes("disabled")).toBeDefined()

		// Removing selected PM-CASH switches selection to next active method (PM-QRIS).
		await wrapper.setProps({
			paymentMethods: [
				{ name: "PM-QRIS", method_name: "QRIS Statis", payment_category: "QRIS", is_active: 1 },
			],
		})
		expect(cart.paymentMethod).toBe("PM-QRIS")
		expect(wrapper.find('[data-payment-method="PM-QRIS"]').attributes("aria-pressed")).toBe("true")

		// Clearing all active methods clears selection.
		await wrapper.setProps({ paymentMethods: [] })
		expect(cart.paymentMethod).toBeNull()

		// Manual kitchen slip print shows "Mencetak…" on Slip Dapur only and surfaces error warning.
		const kitchenDeferred = makeDeferred()
		printKitchenSlip.mockReturnValueOnce(kitchenDeferred.promise)
		await wrapper.setProps({ initialOrder: makeOrder() })
		await wrapper.find("[data-print-kitchen]").trigger("click")
		expect(wrapper.find("[data-print-kitchen]").text()).toContain("Mencetak…")
		expect(wrapper.find("[data-print-receipt]").text()).toContain("Cetak Struk")
		expect(wrapper.find("[data-print-receipt]").attributes("disabled")).toBeDefined()
		kitchenDeferred.reject(new Error("Bluetooth terputus"))
		await flushPromises()
		expect(wrapper.text()).toContain("Bluetooth terputus")
	})

	test("opens directly in success view when initialOrder is passed and supports manual reprint", async () => {
		const order = makeOrder({ queue_number: 3 })
		const outletInfo = { name: "OUT-1", outlet_name: "Outlet Utama" }
		const wrapper = mount(CheckoutDialog, {
			props: {
				open: true,
				outlet: "OUT-1",
				outletInfo,
				paymentMethods: makePaymentMethods(),
				initialOrder: order,
			},
			global: globalMount,
		})

		expect(wrapper.find("[data-checkout-success]").exists()).toBe(true)
		expect(wrapper.text()).toContain(order.order_no)
		expect(wrapper.text()).toContain("#3")

		await wrapper.find("[data-print-receipt]").trigger("click")
		await flushPromises()
		await wrapper.find("[data-print-kitchen]").trigger("click")
		await flushPromises()

		expect(printCustomerReceipt).toHaveBeenCalledWith(order, outletInfo)
		expect(printKitchenSlip).toHaveBeenCalledWith(order, outletInfo)

		await wrapper.find("[data-checkout-new-order]").trigger("click")
		expect(wrapper.emitted("update:open")).toEqual([[false]])
	})

	test("ignores stale submit_order response after switching outlet mid-flight", async () => {
		const cart = useCartStore()
		seedCart(cart, { grand_total: 30000 })
		const deferred = makeDeferred()
		fetch.mockReturnValueOnce(deferred.promise)

		const wrapper = mount(CheckoutDialog, {
			props: {
				open: true,
				outlet: "OUT-1",
				paymentMethods: makePaymentMethods(),
			},
			global: globalMount,
		})

		await wrapper.find('[data-quick-denom="exact"]').trigger("click")
		await wrapper.find("[data-checkout-submit]").trigger("click")

		// Switch outlet mid-flight and add an item to OUT-2.
		cart.setOutlet("OUT-2")
		cart.addProduct({ name: "PROD-2", product_name: "Roti Keju", price: 12000 }, 1)
		await wrapper.setProps({ outlet: "OUT-2" })

		deferred.resolve(jsonResponse({ message: { order: makeOrder() } }))
		await flushPromises()

		expect(wrapper.emitted("completed")).toBeUndefined()
		expect(wrapper.find("[data-checkout-success]").exists()).toBe(false)
		expect(cart.items).toHaveLength(1)
		expect(cart.items[0].product).toBe("PROD-2")
	})
})

describe("PendingRecoveryDialog", () => {
	const globalMount = { stubs: { Teleport: true } }

	beforeEach(() => {
		localStorage.clear()
		setActivePinia(createPinia())
		window.boot = { csrf_token: "csrf-test-123" }
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		vi.unstubAllGlobals()
	})

	function seedAttempt(cart) {
		cart.setOutlet("OUT-1")
		cart.addProduct({ name: "PROD-1", product_name: "Roti Coklat", price: 15000 }, 2)
		return cart.createPendingAttempt(
			"OUT-1",
			{
				client_request_id: "req-fixed-999",
				items: [{ product: "PROD-1", qty: 2 }],
				payment_method: "PM-CASH",
				tender_amount: 50000,
			},
			{
				total: 30000,
				item_count: 2,
				payment_method_name: "Tunai Kasir",
			},
		)
	}

	test("Periksa Status recovers existing order or shows info notice when not found", async () => {
		const cart = useCartStore()
		const attempt = seedAttempt(cart)
		const order = makeOrder({ client_request_id: attempt.client_request_id })

		fetch.mockResolvedValueOnce(jsonResponse({ message: { found: false, order: null } }))
		const wrapper = mount(PendingRecoveryDialog, {
			props: { open: true, outlet: "OUT-1", attempt },
			global: globalMount,
		})

		expect(wrapper.text()).toContain("req-fixed-999")
		expect(wrapper.text()).toContain("Rp 30.000")
		expect(wrapper.text()).toContain("Tunai Kasir")

		await wrapper.find("[data-recovery-check]").trigger("click")
		await flushPromises()
		expect(wrapper.text()).toContain(
			"Transaksi belum tercatat di server. Anda dapat mengirim ulang atau membatalkan.",
		)
		expect(cart.pendingAttempt).not.toBeNull()

		fetch.mockResolvedValueOnce(jsonResponse({ message: { found: true, order } }))
		await wrapper.find("[data-recovery-check]").trigger("click")
		await flushPromises()
		expect(cart.pendingAttempt).toBeNull()
		expect(cart.items).toHaveLength(0)
		expect(wrapper.emitted("recovered")).toEqual([[order]])
		expect(wrapper.emitted("update:open")).toEqual([[false]])
	})

	test("Kirim Ulang replays exact saved payload and handles success, 4xx, and 5xx", async () => {
		const cart = useCartStore()
		const attempt = seedAttempt(cart)
		const order = makeOrder({ client_request_id: attempt.client_request_id })

		// 5xx keeps attempt.
		fetch.mockResolvedValueOnce(jsonResponse({ message: "Timeout" }, 503))
		const wrapper = mount(PendingRecoveryDialog, {
			props: { open: true, outlet: "OUT-1", attempt },
			global: globalMount,
		})
		await wrapper.find("[data-recovery-retry]").trigger("click")
		await flushPromises()
		const sentBody = JSON.parse(fetch.mock.calls[0][1].body)
		expect(sentBody).toEqual({ outlet: "OUT-1", payload: attempt.payload })
		expect(cart.pendingAttempt).not.toBeNull()
		expect(wrapper.text()).toContain("Timeout")

		// Success clears attempt and emits recovered.
		fetch.mockResolvedValueOnce(jsonResponse({ message: { order, idempotent_replay: true } }))
		await wrapper.find("[data-recovery-retry]").trigger("click")
		await flushPromises()
		expect(cart.pendingAttempt).toBeNull()
		expect(cart.items).toHaveLength(0)
		expect(wrapper.emitted("recovered")).toEqual([[order]])

		// 4xx clears attempt, displays error, and exposes close button that emits cancelled.
		const attempt2 = seedAttempt(cart)
		fetch.mockResolvedValueOnce(
			jsonResponse({ message: "Kupon habis", exc_type: "ValidationError" }, 417),
		)
		const wrapper2 = mount(PendingRecoveryDialog, {
			props: { open: true, outlet: "OUT-1", attempt: attempt2 },
			global: globalMount,
		})
		await wrapper2.find("[data-recovery-retry]").trigger("click")
		await flushPromises()
		expect(cart.pendingAttempt).toBeNull()
		expect(localStorage.getItem(PENDING_ATTEMPT_KEY)).toBeNull()
		expect(wrapper2.text()).toContain("Kupon habis")
		await wrapper2.find("[data-recovery-dismiss]").trigger("click")
		expect(wrapper2.emitted("cancelled")).toHaveLength(1)
		expect(wrapper2.emitted("update:open")).toEqual([[false]])
	})

	test("Batalkan ALWAYS calls check_order_attempt first: recovers if found, cancels only if false, keeps on error", async () => {
		const cart = useCartStore()
		const attempt = seedAttempt(cart)
		const order = makeOrder({ client_request_id: attempt.client_request_id })

		// Case 1: check errors -> DO NOT clear attempt.
		fetch.mockRejectedValueOnce(new TypeError("Offline"))
		const wrapper = mount(PendingRecoveryDialog, {
			props: { open: true, outlet: "OUT-1", attempt },
			global: globalMount,
		})
		await wrapper.find("[data-recovery-cancel]").trigger("click")
		await flushPromises()
		expect(fetch.mock.calls[0][0]).toContain("check_order_attempt")
		expect(cart.pendingAttempt).not.toBeNull()
		expect(wrapper.emitted("cancelled")).toBeUndefined()
		expect(wrapper.text()).toContain("Offline")

		// Case 2: found=true -> recovers instead of cancelling.
		fetch.mockResolvedValueOnce(jsonResponse({ message: { found: true, order } }))
		await wrapper.find("[data-recovery-cancel]").trigger("click")
		await flushPromises()
		expect(cart.pendingAttempt).toBeNull()
		expect(cart.items).toHaveLength(0)
		expect(wrapper.emitted("recovered")).toEqual([[order]])
		expect(wrapper.emitted("cancelled")).toBeUndefined()

		// Case 3: found=false -> clears attempt and emits cancelled.
		const attempt2 = seedAttempt(cart)
		fetch.mockResolvedValueOnce(jsonResponse({ message: { found: false, order: null } }))
		const wrapper2 = mount(PendingRecoveryDialog, {
			props: { open: true, outlet: "OUT-1", attempt: attempt2 },
			global: globalMount,
		})
		await wrapper2.find("[data-recovery-cancel]").trigger("click")
		await flushPromises()
		expect(cart.pendingAttempt).toBeNull()
		expect(wrapper2.emitted("cancelled")).toHaveLength(1)
		expect(wrapper2.emitted("update:open")).toEqual([[false]])
	})

	test("ignores stale recovery response after closing or switching outlet mid-flight", async () => {
		const cart = useCartStore()
		const attempt = seedAttempt(cart)
		const deferred = makeDeferred()
		fetch.mockReturnValueOnce(deferred.promise)

		const wrapper = mount(PendingRecoveryDialog, {
			props: { open: true, outlet: "OUT-1", attempt },
			global: globalMount,
		})
		await wrapper.find("[data-recovery-check]").trigger("click")

		await wrapper.setProps({ outlet: "OUT-2" })
		deferred.resolve(
			jsonResponse({ message: { found: true, order: makeOrder() } }),
		)
		await flushPromises()

		expect(wrapper.emitted("recovered")).toBeUndefined()
		expect(wrapper.emitted("update:open")).toBeUndefined()
	})

	test("uses alertdialog role, treats 408 as ambiguous, rejects malformed found response, locks buttons while busy, and keeps 4xx banner when reactive attempt becomes null", async () => {
		const cart = useCartStore()
		const attempt = seedAttempt(cart)

		const Host = defineComponent({
			setup() {
				return () =>
					h(PendingRecoveryDialog, {
						open: true,
						outlet: "OUT-1",
						attempt: cart.pendingAttempt,
					})
			},
		})
		const host = mount(Host, { global: globalMount })
		expect(host.find('[role="alertdialog"]').exists()).toBe(true)

		// Mutual busy lock while check_order_attempt is in flight.
		const checkDeferred = makeDeferred()
		fetch.mockReturnValueOnce(checkDeferred.promise)
		await host.find("[data-recovery-check]").trigger("click")
		expect(host.find("[data-recovery-check]").attributes("disabled")).toBeDefined()
		expect(host.find("[data-recovery-retry]").attributes("disabled")).toBeDefined()
		expect(host.find("[data-recovery-cancel]").attributes("disabled")).toBeDefined()

		// Malformed { found: true, order: null } keeps attempt and surfaces error.
		checkDeferred.resolve(jsonResponse({ message: { found: true, order: null } }))
		await flushPromises()
		expect(cart.pendingAttempt).not.toBeNull()
		expect(host.text()).toContain("Gagal memeriksa status transaksi")

		// HTTP 408 on retry keeps pendingAttempt intact.
		fetch.mockResolvedValueOnce(jsonResponse({ message: "Gateway Timeout" }, 408))
		await host.find("[data-recovery-retry]").trigger("click")
		await flushPromises()
		expect(cart.pendingAttempt).not.toBeNull()
		expect(host.text()).toContain("Gateway Timeout")

		// Definitive 4xx clears reactive cart.pendingAttempt -> prop becomes null, but error banner & snapshot stay visible.
		fetch.mockResolvedValueOnce(
			jsonResponse({ message: "Harga produk berubah", exc_type: "ValidationError" }, 417),
		)
		await host.find("[data-recovery-retry]").trigger("click")
		await flushPromises()
		expect(cart.pendingAttempt).toBeNull()
		expect(host.text()).toContain("Harga produk berubah")
		expect(host.text()).toContain(attempt.client_request_id)
		expect(host.find("[data-recovery-dismiss]").exists()).toBe(true)
	})
})
