import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { uploadFile } from "@/api/client"
import ImageUploadField from "@/components/ui/ImageUploadField.vue"
import CatalogTaxonomyPage from "@/pages/CatalogTaxonomyPage.vue"
import CatalogProductsPage from "@/pages/CatalogProductsPage.vue"
import CatalogPackagesPage from "@/pages/CatalogPackagesPage.vue"
import { useAuthStore } from "@/stores/auth"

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

function seedOutlet(outletName = "OUT-1", displayName = "Outlet Satu", overrides = {}) {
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
			...overrides,
		},
		csrf_token: "csrf-task5",
	})
	return auth
}

describe("uploadFile helper", () => {
	beforeEach(() => {
		window.boot = { csrf_token: "csrf-upload-999" }
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("sends multipart FormData with credentials, CSRF token, and no manual Content-Type", async () => {
		fetch.mockResolvedValueOnce(
			jsonResponse({
				message: {
					file_url: "/private/files/pos2-out-1-abc.png",
					file_name: "pos2-out-1-abc.png",
					name: "FILE-1",
				},
			}),
		)

		const file = new File([new Uint8Array([1, 2, 3])], "roti.png", {
			type: "image/png",
		})
		const result = await uploadFile("ropi_pos_2.api.catalog.upload_media", file, {
			outlet: "OUT-1",
			purpose: "image",
			attached_to_doctype: null,
			attached_to_name: undefined,
		})

		expect(result.file_url).toBe("/private/files/pos2-out-1-abc.png")
		expect(fetch).toHaveBeenCalledTimes(1)
		const [url, options] = fetch.mock.calls[0]
		expect(url).toBe("/api/method/ropi_pos_2.api.catalog.upload_media")
		expect(options.method).toBe("POST")
		expect(options.credentials).toBe("same-origin")
		expect(options.headers.Accept).toBe("application/json")
		expect(options.headers["X-Frappe-CSRF-Token"]).toBe("csrf-upload-999")
		expect(options.headers["Content-Type"]).toBeUndefined()
		expect(options.headers["content-type"]).toBeUndefined()
		expect(options.body).toBeInstanceOf(FormData)
		expect(options.body.get("file")).toBe(file)
		expect(options.body.get("outlet")).toBe("OUT-1")
		expect(options.body.get("purpose")).toBe("image")
		expect(options.body.has("attached_to_doctype")).toBe(false)
		expect(options.body.has("attached_to_name")).toBe(false)
	})

	test("parses Frappe _server_messages error on failed upload", async () => {
		fetch.mockResolvedValueOnce(
			jsonResponse(
				{
					exc_type: "ValidationError",
					_server_messages: JSON.stringify([
						JSON.stringify({ message: "Ukuran file melebihi batas maksimum 5 MB." }),
					]),
				},
				417,
			),
		)

		const file = new File(["ok"], "roti.png", { type: "image/png" })
		await expect(
			uploadFile("ropi_pos_2.api.catalog.upload_media", file, { outlet: "OUT-1" }),
		).rejects.toMatchObject({
			message: "Ukuran file melebihi batas maksimum 5 MB.",
			status: 417,
			exc_type: "ValidationError",
		})
	})
})

describe("ImageUploadField", () => {
	beforeEach(() => {
		window.boot = { csrf_token: "csrf-img-1" }
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	async function selectFile(wrapper, file) {
		const input = wrapper.find('input[type="file"]')
		Object.defineProperty(input.element, "files", {
			value: [file],
			configurable: true,
		})
		await input.trigger("change")
		await flushPromises()
	}

	test("rejects unsupported type and files over 5 MB client-side", async () => {
		const wrapper = mount(ImageUploadField, {
			props: { outlet: "OUT-1", modelValue: "", label: "Foto Produk" },
		})

		const invalidFile = new File(["pdf"], "dokumen.pdf", { type: "application/pdf" })
		await selectFile(wrapper, invalidFile)
		expect(fetch).not.toHaveBeenCalled()
		expect(wrapper.find('[role="alert"]').text()).toMatch(/JPG|PNG|WEBP/i)

		const oversizedFile = new File(
			[new Uint8Array(5 * 1024 * 1024 + 1)],
			"besar.png",
			{ type: "image/png" },
		)
		await selectFile(wrapper, oversizedFile)
		expect(fetch).not.toHaveBeenCalled()
		expect(wrapper.find('[role="alert"]').text()).toMatch(/5 MB/)
	})

	test("uploads valid image (including extension fallback) and emits file_url", async () => {
		fetch.mockResolvedValueOnce(
			jsonResponse({
				message: { file_url: "/private/files/pos2-out-1-roti.webp" },
			}),
		)

		const wrapper = mount(ImageUploadField, {
			props: {
				outlet: "OUT-1",
				modelValue: "",
				attachedToDoctype: "POS 2 Product",
				attachedToName: "PROD-1",
			},
		})

		const validFile = new File([new Uint8Array([10, 20])], "roti.webp", {
			type: "",
		})
		await selectFile(wrapper, validFile)

		expect(fetch).toHaveBeenCalledTimes(1)
		const [, options] = fetch.mock.calls[0]
		expect(options.body.get("outlet")).toBe("OUT-1")
		expect(options.body.get("purpose")).toBe("image")
		expect(options.body.get("attached_to_doctype")).toBe("POS 2 Product")
		expect(options.body.get("attached_to_name")).toBe("PROD-1")
		expect(wrapper.emitted("update:modelValue")).toEqual([
			["/private/files/pos2-out-1-roti.webp"],
		])

		await wrapper.setProps({ modelValue: "/private/files/pos2-out-1-roti.webp" })
		expect(wrapper.find("img").attributes("src")).toBe(
			"/private/files/pos2-out-1-roti.webp",
		)
		await wrapper.find("[data-remove-image]").trigger("click")
		expect(wrapper.emitted("update:modelValue").at(-1)).toEqual([""])
	})

	test("ignores late upload resolution after outlet change and emits uploading state", async () => {
		let resolveUpload
		fetch.mockReturnValueOnce(
			new Promise((resolve) => {
				resolveUpload = resolve
			}),
		)

		const wrapper = mount(ImageUploadField, {
			props: { outlet: "OUT-1", modelValue: "" },
		})

		const file = new File([new Uint8Array([1, 2, 3])], "roti.png", {
			type: "image/png",
		})
		const input = wrapper.find('input[type="file"]')
		Object.defineProperty(input.element, "files", {
			value: [file],
			configurable: true,
		})
		await input.trigger("change")
		expect(wrapper.emitted("uploading")).toEqual([[true]])

		await wrapper.setProps({ outlet: "OUT-2" })
		expect(wrapper.emitted("uploading")).toEqual([[true], [false]])

		resolveUpload(
			jsonResponse({
				message: { file_url: "/private/files/stale-out-1.png" },
			}),
		)
		await flushPromises()
		expect(wrapper.emitted("update:modelValue")).toBeUndefined()
	})
})

describe("CatalogTaxonomyPage", () => {
	let pinia

	beforeEach(() => {
		pinia = createPinia()
		setActivePinia(pinia)
		seedOutlet()
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("switches tabs, creates category with color and icon, and shows archive notice on unit delete", async () => {
		const categories = [
			{
				name: "CAT-1",
				outlet: "OUT-1",
				category_name: "Roti Manis",
				color: "#0070cc",
				icon: "bakery_dining",
				sort_order: 10,
				is_active: 1,
			},
		]
		const units = [
			{
				name: "UNIT-1",
				outlet: "OUT-1",
				unit_name: "Pcs",
				sort_order: 1,
				is_active: 1,
			},
		]

		fetch.mockImplementation((url, options) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return Promise.resolve(jsonResponse({ message: categories }))
			}
			if (method === "ropi_pos_2.api.catalog.list_units") {
				return Promise.resolve(jsonResponse({ message: units }))
			}
			if (method === "ropi_pos_2.api.catalog.save_category") {
				const body = parseJsonBody(options)
				const saved = { name: "CAT-2", outlet: "OUT-1", ...body.data }
				categories.push(saved)
				return Promise.resolve(jsonResponse({ message: saved }))
			}
			if (method === "ropi_pos_2.api.catalog.save_unit") {
				const body = parseJsonBody(options)
				const saved = { name: "UNIT-2", outlet: "OUT-1", ...body.data }
				units.push(saved)
				return Promise.resolve(jsonResponse({ message: saved }))
			}
			if (method === "ropi_pos_2.api.catalog.delete_unit") {
				return Promise.resolve(
					jsonResponse({ message: { action: "archived", name: "UNIT-1" } }),
				)
			}
			return Promise.reject(new Error(`Unexpected method: ${method}`))
		})

		const wrapper = mount(CatalogTaxonomyPage, {
			global: {
				plugins: [pinia],
				stubs: { Teleport: true },
			},
		})
		await flushPromises()

		expect(wrapper.text()).toContain("Roti Manis")
		expect(wrapper.text()).not.toContain("Urutan")

		await wrapper.find("[data-add-taxonomy]").trigger("click")
		expect(wrapper.find("[data-taxonomy-sheet]").exists()).toBe(true)
		expect(wrapper.find("[data-category-sort]").exists()).toBe(false)
		await wrapper.find("[data-category-name]").setValue("Roti Tawar")
		await wrapper.find('[data-color-swatch="#0f766e"]').trigger("click")
		await wrapper.find('[data-icon-option="storefront"]').trigger("click")
		await wrapper.find("[data-taxonomy-form]").trigger("submit.prevent")
		await flushPromises()

		const saveCall = fetch.mock.calls.find(([url]) =>
			url.endsWith("ropi_pos_2.api.catalog.save_category"),
		)
		expect(parseJsonBody(saveCall[1])).toEqual({
			outlet: "OUT-1",
			data: {
				category_name: "Roti Tawar",
				color: "#0f766e",
				icon: "storefront",
				is_active: 1,
			},
		})
		expect(wrapper.text()).toContain("Roti Tawar")

		await wrapper.find('[data-tab="units"]').trigger("click")
		await flushPromises()
		expect(wrapper.text()).toContain("Pcs")
		expect(wrapper.text()).not.toContain("Nama Satuan")
		expect(wrapper.text()).not.toContain("Urutan")

		await wrapper.find("[data-add-taxonomy]").trigger("click")
		expect(wrapper.find("[data-taxonomy-sheet]").exists()).toBe(true)
		expect(wrapper.find("[data-unit-sort]").exists()).toBe(false)
		await wrapper.find("[data-unit-name]").setValue("Loyang")
		await wrapper.find("[data-taxonomy-form]").trigger("submit.prevent")
		await flushPromises()

		const saveUnitCall = fetch.mock.calls.find(([url]) =>
			url.endsWith("ropi_pos_2.api.catalog.save_unit"),
		)
		expect(parseJsonBody(saveUnitCall[1])).toEqual({
			outlet: "OUT-1",
			data: {
				unit_name: "Loyang",
				is_active: 1,
			},
		})
		expect(wrapper.text()).toContain("Loyang")
		expect(wrapper.findAll("th").map((th) => th.text())).not.toContain("Aksi")

		await wrapper.find('[data-unit-row="UNIT-1"]').trigger("click")
		expect(wrapper.find("[data-taxonomy-sheet]").exists()).toBe(true)
		await wrapper.find("[data-action-menu-trigger]").trigger("click")
		await wrapper.find('[data-delete-unit="UNIT-1"]').trigger("click")
		await wrapper.find("[data-confirm]").trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-taxonomy-sheet]").exists()).toBe(false)
		expect(wrapper.text()).toContain("Diarsipkan karena sudah digunakan")
	})
})

describe("CatalogProductsPage", () => {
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

	test("renders margin Rp and %, omits current_stock on save, and reloads on outlet switch", async () => {
		const auth = seedOutlet("OUT-1", "Outlet Satu")
		const productsByOutlet = {
			"OUT-1": [
				{
					name: "PROD-1",
					outlet: "OUT-1",
					product_name: "Roti Coklat",
					sku: "RC-01",
					barcode: "899001",
					category: "CAT-1",
					unit: "UNIT-1",
					price: 20000,
					active_price: 20000,
					hpp: 12000,
					track_stock: 1,
					current_stock: 15,
					hq_item_code: "HQ-RC",
					image: "",
					description: "Isi coklat lumer",
					sort_order: 5,
					is_active: 1,
				},
				{
					name: "PROD-FREE",
					outlet: "OUT-1",
					product_name: "Air Gratis",
					sku: "",
					barcode: "",
					category: null,
					unit: null,
					price: 0,
					active_price: 0,
					hpp: 0,
					track_stock: 0,
					current_stock: 0,
					hq_item_code: "",
					image: "",
					description: "",
					sort_order: 0,
					is_active: 1,
				},
				{
					name: "PROD-UNPRICED",
					outlet: "OUT-1",
					product_name: "Bahan Mentah",
					sku: "",
					barcode: "",
					category: null,
					unit: null,
					price: 0,
					active_price: null,
					hpp: 5000,
					track_stock: 1,
					current_stock: 5,
					hq_item_code: "",
					image: "",
					description: "",
					sort_order: 0,
					is_active: 1,
				},
			],
			"OUT-2": [
				{
					name: "PROD-2",
					outlet: "OUT-2",
					product_name: "Donat Gula",
					sku: "DG-01",
					barcode: "",
					category: null,
					unit: null,
					price: 10000,
					active_price: 10000,
					hpp: 4000,
					track_stock: 0,
					current_stock: 0,
					hq_item_code: "",
					image: "",
					description: "",
					sort_order: 1,
					is_active: 1,
				},
			],
		}

		fetch.mockImplementation((url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return Promise.resolve(
					jsonResponse({
						message: [
							{
								name: "CAT-1",
								category_name: "Roti Manis",
								color: "#0070cc",
								icon: "bakery_dining",
								is_active: 1,
							},
						],
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.list_units") {
				return Promise.resolve(
					jsonResponse({
						message: [{ name: "UNIT-1", unit_name: "Pcs", is_active: 1 }],
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(
					jsonResponse({ message: productsByOutlet[body.outlet] || [] }),
				)
			}
			if (method === "ropi_pos_2.api.catalog.save_product") {
				return Promise.resolve(
					jsonResponse({
						message: {
							...productsByOutlet["OUT-1"][0],
							...body.data,
						},
					}),
				)
			}
			return Promise.reject(new Error(`Unexpected method: ${method}`))
		})

		const wrapper = mount(CatalogProductsPage, {
			global: {
				plugins: [pinia],
				stubs: { Teleport: true, RouterLink: true },
			},
		})
		await flushPromises()

		const firstRow = wrapper.find('[data-product-row="PROD-1"]')
		expect(firstRow.text()).toContain("Roti Coklat")
		expect(firstRow.text()).toContain("SKU: RC-01")
		expect(firstRow.find(".product-thumb").exists()).toBe(true)
		expect(firstRow.find("[data-product-category-chip]").text()).toContain("Roti Manis")
		expect(firstRow.find("[data-stock-tracked]").text()).toContain("Stok: 15 Pcs")
		expect(firstRow.find("[data-product-hpp-cell]").text()).toContain("Rp 12.000")
		expect(firstRow.find("[data-product-margin-cell]").text()).toContain("Rp 8.000")
		expect(firstRow.find("[data-product-margin-cell]").text()).toContain("40,0%")
		expect(wrapper.text()).toContain("Rp 20.000")
		expect(wrapper.find('[data-product-row="PROD-FREE"]').text()).toContain("Rp 0")
		expect(wrapper.find('[data-product-row="PROD-FREE"] [data-stock-untracked]').text()).toContain("Tanpa stok")
		expect(wrapper.find('[data-product-row="PROD-UNPRICED"]').text()).toContain("-")

		// Non-HQ outlet never renders HQ badge or confusing HQ sync link box.
		expect(wrapper.find('[data-product-row="PROD-1"] [data-product-hq-badge]').exists()).toBe(false)

		await wrapper.find('[data-product-row="PROD-1"]').trigger("click")
		expect(wrapper.find("[data-product-sheet]").exists()).toBe(true)
		expect(wrapper.find("[data-product-hq-linked]").exists()).toBe(false)
		expect(wrapper.find("[data-hq-picker-toggle]").exists()).toBe(false)
		expect(wrapper.find("[data-product-sheet]").text()).not.toContain("tautan HQ")
		await wrapper.find("[data-product-sheet] [data-action-menu-trigger]").trigger("click")
		expect(wrapper.find('[data-product-sheet] [data-delete-product="PROD-1"]').exists()).toBe(true)
		expect(wrapper.find("[data-product-price]").exists()).toBe(true)
		expect(wrapper.find("[data-product-sheet]").text()).not.toContain("Urutan")
		expect(wrapper.find("[data-product-sheet]").text()).toContain("15")

		// Copy-from-SKU fills barcode in one tap.
		await wrapper.find("[data-copy-sku-barcode]").trigger("click")
		expect(wrapper.find("[data-product-barcode]").element.value).toBe("RC-01")

		const priceInput = wrapper.find("[data-product-price]")
		priceInput.element.value = "22000"
		priceInput.element.setSelectionRange(5, 5)
		await priceInput.trigger("input")
		const hppInput = wrapper.find("[data-product-hpp]")
		hppInput.element.value = "10000"
		hppInput.element.setSelectionRange(5, 5)
		await hppInput.trigger("input")
		await flushPromises()

		await wrapper.find("[data-product-form]").trigger("submit.prevent")
		await flushPromises()

		const saveCall = fetch.mock.calls.find(([url]) =>
			url.endsWith("ropi_pos_2.api.catalog.save_product"),
		)
		const payload = parseJsonBody(saveCall[1])
		expect(payload.outlet).toBe("OUT-1")
		expect(payload.data.price).toBe(22000)
		expect(payload.data.hpp).toBe(10000)
		expect(payload.data.barcode).toBe("RC-01")
		expect(typeof payload.data.hpp).toBe("number")
		expect(Object.hasOwn(payload.data, "sort_order")).toBe(false)
		expect(Object.hasOwn(payload.data, "current_stock")).toBe(false)

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Dua" }
		await flushPromises()

		expect(wrapper.text()).toContain("Donat Gula")
		expect(wrapper.text()).not.toContain("Roti Coklat")
		expect(wrapper.text()).toContain("Tanpa stok")
	})

	test("renders strict read-only product cards for Cashier without HPP, Margin, add/edit/delete, or restricted taxonomy calls", async () => {
		const auth = useAuthStore()
		auth.applyContext({
			user: {
				name: "cashier@example.com",
				full_name: "Kasir Uji",
				role_level: "POS 2 Cashier",
			},
			outlets: [{ name: "OUT-1", outlet_name: "Outlet Satu", enable_inventory: 1 }],
			active_outlet: { name: "OUT-1", outlet_name: "Outlet Satu", enable_inventory: 1 },
			csrf_token: "csrf-cashier-ro",
		})
		const calledMethods = []
		fetch.mockImplementation((url) => {
			const method = parseMethodFromUrl(url)
			calledMethods.push(method)
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(
					jsonResponse({
						message: [
							{
								name: "PROD-RO-1",
								product_name: "Roti Kopi Spesial",
								sku: "RKS-01",
								category: "CAT-1",
								category_name: "Roti Manis",
								category_color: "#0070cc",
								unit: "U-1",
								unit_name: "Pcs",
								active_price: 18000,
								track_stock: 1,
								current_stock: 8,
								show_in_pos: 1,
								is_active: 1,
							},
						],
					}),
				)
			}
			return Promise.reject(new Error(`Cashier must not call ${method}`))
		})

		const wrapper = mount(CatalogProductsPage, {
			global: {
				plugins: [pinia],
				stubs: { Teleport: true, RouterLink: true },
			},
		})
		await flushPromises()

		expect(calledMethods).toEqual(["ropi_pos_2.api.catalog.list_products"])
		expect(wrapper.find("[data-add-product]").exists()).toBe(false)
		expect(wrapper.find("[data-product-stock-tabs]").exists()).toBe(false)
		expect(wrapper.find("[data-product-tab]").exists()).toBe(false)
		expect(wrapper.find("[data-filter-inactive]").exists()).toBe(false)

		const row = wrapper.find('[data-product-row="PROD-RO-1"]')
		expect(row.text()).toContain("Roti Kopi Spesial")
		expect(row.text()).toContain("Rp 18.000")
		expect(row.text()).toContain("Stok: 8 Pcs")
		expect(row.find("[data-product-category-chip]").text()).toContain("Roti Manis")
		expect(row.find("[data-product-hpp-cell]").exists()).toBe(false)
		expect(row.find("[data-product-margin-cell]").exists()).toBe(false)
		expect(row.find('[data-edit-product="PROD-RO-1"]').exists()).toBe(false)
		expect(row.find('[data-delete-product="PROD-RO-1"]').exists()).toBe(false)
		expect(wrapper.find("[data-filter-category]").text()).toContain("Roti Manis")

		await row.trigger("click")
		expect(wrapper.find("[data-product-sheet]").exists()).toBe(false)
	})

	test("ignores late Outlet A response after activeOutlet becomes empty", async () => {
		const auth = seedOutlet("OUT-1", "Outlet Satu")
		let resolveProducts
		fetch.mockImplementation((url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (method === "ropi_pos_2.api.catalog.list_units") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return new Promise((resolve) => {
					resolveProducts = resolve
				})
			}
			return Promise.reject(new Error(`Unexpected method: ${method}`))
		})

		const wrapper = mount(CatalogProductsPage, {
			global: {
				plugins: [pinia],
				stubs: { Teleport: true, RouterLink: true },
			},
		})
		await flushPromises()

		auth.activeOutlet = null
		await flushPromises()

		resolveProducts(
			jsonResponse({
				message: [
					{
						name: "PROD-STALE",
						product_name: "Produk Basi",
						price: 5000,
						hpp: 2000,
						track_stock: 0,
						is_active: 1,
					},
				],
			}),
		)
		await flushPromises()

		expect(wrapper.text()).not.toContain("Produk Basi")
		expect(wrapper.text()).toContain("Pilih outlet aktif")
	})

	test("supports show_in_pos filter, HQ badge, and optional HQ catalog picker auto-fill", async () => {
		const auth = seedOutlet("OUT-HQ", "Outlet FRC")
		auth.activeOutlet = {
			name: "OUT-HQ",
			outlet_name: "Outlet FRC",
			hq_bridge_mode: "Remote REST API",
			enable_inventory: 1,
		}
		const calls = []
		fetch.mockImplementation((url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (method === "ropi_pos_2.api.catalog.list_units") {
				return Promise.resolve(
					jsonResponse({ message: [{ name: "UNIT-PCS", unit_name: "Pcs", is_active: 1 }] }),
				)
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(
					jsonResponse({
						message: [
							{
								name: "PROD-HQ-1",
								product_name: "Roti Pusat",
								price: 15000,
								hpp: 8000,
								track_stock: 1,
								show_in_pos: 1,
								hq_item_code: "ITEM-ROTI",
								is_active: 1,
							},
							{
								name: "PROD-LOCAL-1",
								product_name: "Es Teh Lokal",
								price: 6000,
								hpp: 2000,
								track_stock: 0,
								show_in_pos: 1,
								hq_item_code: "",
								is_active: 1,
							},
						],
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.list_hq_catalog_items") {
				return Promise.resolve(
					jsonResponse({
						message: {
							bridge_enabled: true,
							error: null,
							items: [
								{
									hq_item_code: "ITEM-DOUGH",
									item_name: "Adonan Frozen 1kg",
									item_group: "Bahan Baku FRC",
									stock_uom: "Pack",
									hq_rate: 45000,
									local_product: null,
								},
							],
						},
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.save_product") {
				return Promise.resolve(jsonResponse({ message: { name: "PROD-NEW", ...body.data } }))
			}
			return Promise.reject(new Error(`Unexpected method: ${method}`))
		})

		const wrapper = mount(CatalogProductsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true, RouterLink: true } },
		})
		await flushPromises()

		expect(wrapper.find('[data-product-row="PROD-HQ-1"] [data-product-hq-badge]').exists()).toBe(true)
		expect(wrapper.find('[data-product-row="PROD-LOCAL-1"] [data-product-hq-badge]').exists()).toBe(false)

		// Switch to Bahan Baku tab -> passes show_in_pos: 0 to list_products.
		await wrapper.find('[data-product-tab="raw"]').trigger("click")
		await flushPromises()
		const filteredCall = calls
			.filter((c) => c.method === "ropi_pos_2.api.catalog.list_products")
			.at(-1)
		expect(filteredCall.body.show_in_pos).toBe(0)

		// Open create form from Bahan Baku tab -> defaults to raw material role; HQ picker is tucked behind optional button.
		await wrapper.find("[data-add-product]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-product-hq-linked]").exists()).toBe(false)
		expect(wrapper.find("[data-hq-catalog-picker]").exists()).toBe(false)
		expect(wrapper.find("[data-hq-picker-toggle]").exists()).toBe(true)
		await wrapper.find("[data-hq-picker-toggle]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-hq-catalog-picker]").exists()).toBe(true)
		await pickCombobox(wrapper, "[data-hq-catalog-select]", "ITEM-DOUGH")
		await flushPromises()
		expect(wrapper.find("[data-product-name]").element.value).toBe("Adonan Frozen 1kg")

		// Already in raw material mode (show_in_pos = 0); submit directly.
		await wrapper.find("[data-product-form]").trigger("submit.prevent")
		await flushPromises()

		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.catalog.save_product")
		expect(saveCall.body.data.hq_item_code).toBe("ITEM-DOUGH")
		expect(saveCall.body.data.hq_unit_name).toBe("Pack")
		expect(saveCall.body.data.hpp).toBe(45000)
		expect(saveCall.body.data.show_in_pos).toBe(0)
	})

	test("supports purchase UOM conversion on raw materials and component mode on menu items with live HPP preview", async () => {
		const auth = seedOutlet("OUT-HQ", "Outlet FRC")
		auth.activeOutlet = {
			name: "OUT-HQ",
			outlet_name: "Outlet FRC",
			hq_bridge_mode: "Same-Site",
			enable_inventory: 1,
		}
		const calls = []
		const baseProducts = [
			{
				name: "PROD-COFFEE",
				product_name: "Coffee Latte (500 g)",
				unit: "UNIT-G",
				unit_name: "g",
				purchase_uom: "Pack",
				purchase_conversion_factor: 500,
				hpp: 150,
				track_stock: 1,
				show_in_pos: 0,
				current_stock: 500,
				has_components: 0,
				components: [],
				is_active: 1,
			},
			{
				name: "PROD-CUP",
				product_name: "Gelas 14 oz",
				unit: "UNIT-PCS",
				unit_name: "Pcs",
				purchase_uom: "slop",
				purchase_conversion_factor: 50,
				hpp: 800,
				track_stock: 1,
				show_in_pos: 0,
				current_stock: 50,
				has_components: 0,
				components: [],
				is_active: 1,
			},
		]
		fetch.mockImplementation((url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (method === "ropi_pos_2.api.catalog.list_units") {
				return Promise.resolve(
					jsonResponse({
						message: [
							{ name: "UNIT-G", unit_name: "g", is_active: 1 },
							{ name: "UNIT-PCS", unit_name: "Pcs", is_active: 1 },
							{ name: "UNIT-CUP", unit_name: "Cup", is_active: 1 },
						],
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(jsonResponse({ message: baseProducts }))
			}
			if (method === "ropi_pos_2.api.catalog.list_hq_catalog_items") {
				return Promise.resolve(
					jsonResponse({
						message: {
							bridge_enabled: true,
							items: [
								{
									hq_item_code: "PJ260013",
									item_name: "Dough Ropi Coklat",
									item_group: "Produk Jadi Pabrik",
									stock_uom: "Pack",
									base_stock_uom: "Pcs",
									conversion_factor: 12,
									hq_rate: 36000,
									local_product: null,
								},
							],
							error: null,
						},
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.save_product") {
				return Promise.resolve(jsonResponse({ message: { name: "PROD-NEW", ...body.data } }))
			}
			return Promise.reject(new Error(`Unexpected method: ${method}`))
		})

		const wrapper = mount(CatalogProductsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true, RouterLink: true } },
		})
		await flushPromises()

		// 1. Raw material mode: HQ picker fills stock unit (Pcs), purchase_uom (Pack), factor (12), and per-Pcs HPP (3000), without showing component editor.
		await wrapper.find("[data-add-product]").trigger("click")
		await wrapper.find('[data-item-role="raw"]').trigger("click")
		expect(wrapper.find("[data-add-component]").exists()).toBe(false)
		await wrapper.find("[data-hq-picker-toggle]").trigger("click")
		await flushPromises()
		await pickCombobox(wrapper, "[data-hq-catalog-select]", "PJ260013")
		await flushPromises()
		expect(wrapper.find("[data-product-purchase-uom]").element.value).toBe("Pack")
		expect(wrapper.find("[data-product-conversion-factor]").element.value).toBe("12")
		expect(wrapper.find("[data-product-hpp]").element.value).toBe("3.000")

		// 2. Switch to Menu Jual -> Potong Otomatis saat Kasir: hides purchase_uom & manual HPP, auto-adds first component row.
		await wrapper.find('[data-item-role="menu"]').trigger("click")
		await wrapper.find('[data-stock-mode="auto"]').trigger("click")
		expect(wrapper.find("[data-product-purchase-uom]").exists()).toBe(false)
		expect(wrapper.find("[data-product-hpp]").exists()).toBe(false)

		await wrapper.find("[data-product-name]").setValue("Es Coffee Latte")
		await pickCombobox(wrapper, '[data-component-ingredient="0"]', "PROD-COFFEE")
		await wrapper.find('[data-component-qty="0"]').setValue("25")
		await wrapper.find("[data-add-component]").trigger("click")
		await pickCombobox(wrapper, '[data-component-ingredient="1"]', "PROD-CUP")
		await wrapper.find('[data-component-qty="1"]').setValue("1")

		expect(wrapper.find('[data-component-unit="0"]').text()).toBe("g")
		expect(wrapper.find('[data-component-unit="1"]').text()).toBe("Pcs")
		expect(wrapper.find("[data-component-hpp-preview]").text()).toContain("4.550")

		await wrapper.find("[data-product-form]").trigger("submit.prevent")
		await flushPromises()

		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.catalog.save_product")
		expect(saveCall.body.data.show_in_pos).toBe(1)
		expect(saveCall.body.data.track_stock).toBe(1)
		expect(saveCall.body.data.component_mode).toBe("Auto")
		expect(saveCall.body.data.purchase_uom).toBeUndefined()
		expect(saveCall.body.data.components).toEqual([
			{ ingredient: "PROD-COFFEE", qty: 25 },
			{ ingredient: "PROD-CUP", qty: 1 },
		])
	})

	test("Simple Mode (enable_inventory=0) hides role tabs/raw items and edits manual stock directly", async () => {
		seedOutlet("OUT-1", "Outlet Simpel", { enable_inventory: 0 })
		const calls = []
		const productRows = [
			{
				name: "PROD-MENU",
				product_name: "Roti Ropi Coklat",
				category: "CAT-1",
				unit: "U-PCS",
				unit_name: "Pcs",
				active_price: 13000,
				hpp: 4000,
				track_stock: 1,
				current_stock: 10,
				show_in_pos: 1,
				is_active: 1,
			},
			{
				name: "PROD-RAW",
				product_name: "Dough HQ Shadow",
				category: "CAT-1",
				unit: "U-PCS",
				unit_name: "Pcs",
				hpp: 2500,
				track_stock: 1,
				current_stock: 50,
				show_in_pos: 0,
				is_active: 1,
			},
		]
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return jsonResponse({ message: [{ name: "CAT-1", category_name: "Roti", is_active: 1 }] })
			}
			if (method === "ropi_pos_2.api.catalog.list_units") {
				return jsonResponse({ message: [{ name: "U-PCS", unit_name: "Pcs", is_active: 1 }] })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({ message: productRows })
			}
			if (method === "ropi_pos_2.api.catalog.save_product") {
				return jsonResponse({ message: { ...productRows[0], current_stock: body.data.manual_stock ?? 10 } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(CatalogProductsPage, {
			global: { stubs: { Teleport: true, RouterLink: true } },
		})
		await flushPromises()

		expect(wrapper.find("[data-product-tab]").exists()).toBe(false)
		expect(wrapper.find('[data-product-row="PROD-MENU"]').exists()).toBe(true)
		expect(wrapper.find('[data-product-row="PROD-RAW"]').exists()).toBe(false)

		// Edit product without changing manual stock -> omits manual_stock.
		await wrapper.find('[data-product-row="PROD-MENU"]').trigger("click")
		expect(wrapper.find('[data-item-role="raw"]').exists()).toBe(false)
		expect(wrapper.find('[data-stock-mode="auto"]').exists()).toBe(false)
		const stockInput = wrapper.find("[data-product-manual-stock]")
		expect(stockInput.exists()).toBe(true)
		await wrapper.find("[data-product-form]").trigger("submit.prevent")
		await flushPromises()
		expect(calls.find((c) => c.method === "ropi_pos_2.api.catalog.save_product").body.data.manual_stock).toBeUndefined()

		// Edit product and change manual stock to 25 -> sends manual_stock: 25.
		calls.length = 0
		await wrapper.find('[data-product-row="PROD-MENU"]').trigger("click")
		await wrapper.find("[data-product-manual-stock]").setValue("25")
		await wrapper.find("[data-product-form]").trigger("submit.prevent")
		await flushPromises()
		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.catalog.save_product")
		expect(saveCall.body.data.manual_stock).toBe(25)
		expect(saveCall.body.data.show_in_pos).toBe(1)
	})

	test("Full Inventory Mode supports Batch production component mode", async () => {
		seedOutlet("OUT-1", "Outlet Satu", { enable_inventory: 1 })
		const calls = []
		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return jsonResponse({ message: [] })
			}
			if (method === "ropi_pos_2.api.catalog.list_units") {
				return jsonResponse({ message: [{ name: "U-PCS", unit_name: "Pcs", is_active: 1 }] })
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return jsonResponse({
					message: [
						{
							name: "PROD-DOUGH",
							product_name: "Dough Coklat",
							unit: "U-PCS",
							unit_name: "Pcs",
							hpp: 2500,
							track_stock: 1,
							show_in_pos: 0,
							has_components: 0,
							is_active: 1,
						},
					],
				})
			}
			if (method === "ropi_pos_2.api.catalog.save_product") {
				return jsonResponse({ message: { name: "PROD-BATCH", ...body.data } })
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(CatalogProductsPage, {
			global: { stubs: { Teleport: true, RouterLink: true } },
		})
		await flushPromises()

		await wrapper.find("[data-add-product]").trigger("click")
		await wrapper.find('[data-stock-mode="batch"]').trigger("click")
		await wrapper.find("[data-product-name]").setValue("Roti Coklat Batch")
		await pickCombobox(wrapper, '[data-component-ingredient="0"]', "PROD-DOUGH")
		await wrapper.find('[data-component-qty="0"]').setValue("1")
		await wrapper.find("[data-product-form]").trigger("submit.prevent")
		await flushPromises()

		const saveCall = calls.find((c) => c.method === "ropi_pos_2.api.catalog.save_product")
		expect(saveCall.body.data.component_mode).toBe("Batch")
		expect(saveCall.body.data.components).toEqual([{ ingredient: "PROD-DOUGH", qty: 1 }])
	})
})

describe("CatalogPackagesPage", () => {
	let pinia

	beforeEach(() => {
		pinia = createPinia()
		setActivePinia(pinia)
		seedOutlet()
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("builds fixed item, choice group, and option and submits structured numeric payload", async () => {
		fetch.mockImplementation((url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			if (method === "ropi_pos_2.api.catalog.list_packages") {
				return Promise.resolve(
					jsonResponse({
						message: [
							{
								name: "PKG-EXISTING",
								package_name: "Paket Lama",
								category: "CAT-1",
								active_price: null,
								is_active: 1,
								items: [],
								groups: [],
								options: [],
							},
						],
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return Promise.resolve(
					jsonResponse({
						message: [
							{ name: "CAT-1", category_name: "Paket Hemat", is_active: 1 },
						],
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(
					jsonResponse({
						message: [
							{ name: "PROD-1", product_name: "Roti Coklat", is_active: 1 },
							{ name: "PROD-2", product_name: "Roti Keju", is_active: 1 },
						],
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.save_package") {
				return Promise.resolve(
					jsonResponse({
						message: { name: "PKG-1", outlet: "OUT-1", ...body.data },
					}),
				)
			}
			return Promise.reject(new Error(`Unexpected method: ${method}`))
		})

		const wrapper = mount(CatalogPackagesPage, {
			global: {
				plugins: [pinia],
				stubs: { Teleport: true },
			},
		})
		await flushPromises()

		expect(wrapper.text()).not.toContain("Harga Dasar")
		expect(wrapper.find('[data-package-row="PKG-EXISTING"]').text()).toContain("-")

		await wrapper.find("[data-add-package]").trigger("click")
		expect(wrapper.find("[data-package-sheet]").exists()).toBe(true)
		expect(wrapper.find("[data-package-base-price]").exists()).toBe(true)
		await wrapper.find("[data-package-name]").setValue("Paket Sarapan")
		await wrapper.find("[data-package-category]").setValue("CAT-1")
		const basePriceInput = wrapper.find("[data-package-base-price]")
		basePriceInput.element.value = "25000"
		basePriceInput.element.setSelectionRange(5, 5)
		await basePriceInput.trigger("input")

		await wrapper.find("[data-add-item]").trigger("click")
		await pickCombobox(wrapper, '[data-item-product="0"]', "PROD-1")
		const qtyInput = wrapper.find('[data-item-qty="0"]')
		qtyInput.element.value = "2"
		qtyInput.element.setSelectionRange(1, 1)
		await qtyInput.trigger("input")

		await wrapper.find("[data-add-group]").trigger("click")
		expect(wrapper.find('[data-group-sort="0"]').exists()).toBe(false)
		expect(wrapper.find("[data-package-sheet]").text()).not.toContain("Urutan")
		await wrapper.find('[data-group-title="0"]').setValue("Pilih Varian")
		// Raising min above max automatically syncs max to match min (prevents accidental 0/unlimited).
		await wrapper.find('[data-group-min="0"]').setValue("6")
		expect(wrapper.find('[data-group-max="0"]').element.value).toBe("6")
		await wrapper.find('[data-group-min="0"]').setValue("1")
		await wrapper.find('[data-group-max="0"]').setValue("2")

		await wrapper.find("[data-add-option]").trigger("click")
		await wrapper.find('[data-option-group="0"]').setValue("Pilih Varian")
		await pickCombobox(wrapper, '[data-option-product="0"]', "PROD-2")
		const extraPriceInput = wrapper.find('[data-option-extra="0"]')
		extraPriceInput.element.value = "5000"
		extraPriceInput.element.setSelectionRange(4, 4)
		await extraPriceInput.trigger("input")

		// Verify every dynamic builder control has a unique id paired with a matching label[for].
		const dynamicSelectors = [
			'[data-item-product="0"]',
			'[data-item-qty="0"]',
			'[data-group-title="0"]',
			'[data-group-min="0"]',
			'[data-group-max="0"]',
			'[data-option-group="0"]',
			'[data-option-product="0"]',
			'[data-option-extra="0"]',
		]
		const seenIds = new Set()
		for (const selector of dynamicSelectors) {
			const el = wrapper.find(selector)
			const id = el.attributes("id")
			expect(id).toBeTruthy()
			expect(seenIds.has(id)).toBe(false)
			seenIds.add(id)
			expect(wrapper.find(`label[for="${id}"]`).exists()).toBe(true)
		}

		await wrapper.find("[data-package-form]").trigger("submit.prevent")
		await flushPromises()

		const saveCall = fetch.mock.calls.find(([url]) =>
			url.endsWith("ropi_pos_2.api.catalog.save_package"),
		)
		expect(saveCall).toBeTruthy()
		expect(parseJsonBody(saveCall[1])).toEqual({
			outlet: "OUT-1",
			data: {
				package_name: "Paket Sarapan",
				category: "CAT-1",
				base_price: 25000,
				valid_from: null,
				valid_upto: null,
				description: "",
				image: "",
				is_active: 1,
				items: [{ product: "PROD-1", qty: 2 }],
				groups: [
					{
						group_title: "Pilih Varian",
						min_select: 1,
						max_select: 2,
					},
				],
				options: [
					{
						group_title: "Pilih Varian",
						product: "PROD-2",
						extra_price: 5000,
					},
				],
			},
		})
	})

	test("ProductFormSheet supports Auto-SKU generation plus inline quick-add for Prefix, Category, and Unit", async () => {
		const auth = useAuthStore()
		auth.applyContext({
			user: {
				name: "Administrator",
				full_name: "Administrator",
				role_profile: "Admin",
				role_level: "POS 2 Admin",
				all_outlets: true,
				is_global_admin: true,
				allow_desk_access: true,
			},
			outlets: [{ name: "OUT-1", outlet_name: "Outlet Utama", enable_inventory: 0 }],
			active_outlet: { name: "OUT-1", outlet_name: "Outlet Utama", enable_inventory: 0 },
			active_shift: null,
			branding: { app_name: "ROPI POS 2", app_logo: null },
			csrf_token: "csrf-sku-1",
		})

		const prefixes = [
			{ prefix: "ROT", label: "Roti", separator: "-", digits: 4, is_default: 1, preview: "ROT-0001" },
		]

		fetch.mockImplementation((url, options = {}) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return Promise.resolve(jsonResponse({ message: [{ name: "CAT-1", category_name: "Roti", is_active: 1 }] }))
			}
			if (method === "ropi_pos_2.api.catalog.list_units") {
				return Promise.resolve(jsonResponse({ message: [{ name: "UNIT-1", unit_name: "pcs", is_active: 1 }] }))
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (method === "ropi_pos_2.api.catalog.list_sku_prefixes") {
				return Promise.resolve(jsonResponse({ message: [...prefixes] }))
			}
			if (method === "ropi_pos_2.api.catalog.create_sku_prefix") {
				const created = {
					prefix: String(body.prefix).toUpperCase(),
					label: body.label || "",
					separator: body.separator ?? "-",
					digits: Number(body.digits || 4),
					is_default: 0,
					preview: `${String(body.prefix).toUpperCase()}${body.separator ?? "-"}0001`,
				}
				prefixes.push(created)
				return Promise.resolve(jsonResponse({ message: { prefix: created, prefixes: [...prefixes] } }))
			}
			if (method === "ropi_pos_2.api.catalog.generate_next_sku") {
				return Promise.resolve(jsonResponse({ message: { sku: `${body.prefix}-0001`, sequence: 1 } }))
			}
			if (method === "ropi_pos_2.api.catalog.save_unit") {
				return Promise.resolve(jsonResponse({ message: { name: "UNIT-NEW", unit_name: body.data.unit_name, is_active: 1 } }))
			}
			if (method === "ropi_pos_2.api.catalog.save_category") {
				return Promise.resolve(jsonResponse({ message: { name: "CAT-NEW", category_name: body.data.category_name, is_active: 1 } }))
			}
			return Promise.reject(new Error(`Unexpected method: ${method}`))
		})

		const wrapper = mount(CatalogProductsPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-add-product]").trigger("click")
		await flushPromises()

		// Generate SKU from existing prefix.
		await wrapper.find("[data-generate-sku-btn]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-product-sku]").element.value).toBe("ROT-0001")

		// Inline add new prefix (Admin global) auto-selects and generates next SKU.
		await wrapper.find("[data-open-quick-prefix]").trigger("click")
		await wrapper.find("[data-quick-prefix-code]").setValue("mnm")
		await wrapper.find("[data-quick-prefix-label]").setValue("Minuman")
		await wrapper.find("[data-save-quick-prefix]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-product-sku]").element.value).toBe("MNM-0001")

		// Inline add new Category & Unit and confirm both are auto-selected in dropdowns.
		await wrapper.find("[data-open-quick-category]").trigger("click")
		await wrapper.find("[data-quick-category-input]").setValue("Minuman Dingin")
		await wrapper.find("[data-save-quick-category]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-product-category]").element.value).toBe("CAT-NEW")

		await wrapper.find("[data-open-quick-unit]").trigger("click")
		await wrapper.find("[data-quick-unit-input]").setValue("botol")
		await wrapper.find("[data-save-quick-unit]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-product-unit]").element.value).toBe("UNIT-NEW")
	})

	test("supports inline quick-add category and blank default category option in CatalogPackagesPage", async () => {
		const calls = []
		fetch.mockImplementation((url, options = {}) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })
			if (method === "ropi_pos_2.api.catalog.list_packages") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (method === "ropi_pos_2.api.catalog.list_categories") {
				return Promise.resolve(
					jsonResponse({
						message: [{ name: "CAT-1", category_name: "Roti", is_active: 1 }],
					}),
				)
			}
			if (method === "ropi_pos_2.api.catalog.list_products") {
				return Promise.resolve(jsonResponse({ message: [] }))
			}
			if (method === "ropi_pos_2.api.catalog.save_category") {
				return Promise.resolve(
					jsonResponse({
						message: {
							name: "CAT-PKG-NEW",
							category_name: body.data.category_name,
							is_active: 1,
						},
					}),
				)
			}
			return Promise.reject(new Error(`Unexpected method: ${method}`))
		})

		const wrapper = mount(CatalogPackagesPage, {
			global: { plugins: [pinia], stubs: { Teleport: true } },
		})
		await flushPromises()

		await wrapper.find("[data-add-package]").trigger("click")
		const categoryOptions = wrapper
			.findAll("[data-package-category] option")
			.map((o) => o.text())
		expect(categoryOptions[0]).toBe("")
		expect(categoryOptions.join(" ")).not.toContain("Tanpa pilihan")

		await wrapper.find("[data-open-quick-category]").trigger("click")
		await wrapper.find("[data-quick-category-input]").setValue("Paket Goodiebag")
		await wrapper.find("[data-save-quick-category]").trigger("click")
		await flushPromises()

		const saveCatCall = calls.find((c) => c.method === "ropi_pos_2.api.catalog.save_category")
		expect(saveCatCall?.body).toEqual({
			outlet: "OUT-1",
			data: { category_name: "Paket Goodiebag", is_active: 1 },
		})
		expect(wrapper.find("[data-package-category]").element.value).toBe("CAT-PKG-NEW")
		wrapper.unmount()
	})
})
