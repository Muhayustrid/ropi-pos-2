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
		active_outlet: { name: outletName, outlet_name: displayName },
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

		await wrapper.find("[data-add-taxonomy]").trigger("click")
		await wrapper.find("[data-category-name]").setValue("Roti Tawar")
		await wrapper.find('[data-color-swatch="#0f766e"]').trigger("click")
		await wrapper.find('[data-icon-option="storefront"]').trigger("click")
		await wrapper.find("[data-category-sort]").setValue("20")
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
				sort_order: 20,
				is_active: 1,
			},
		})
		expect(wrapper.text()).toContain("Roti Tawar")

		await wrapper.find('[data-tab="units"]').trigger("click")
		await flushPromises()
		expect(wrapper.text()).toContain("Pcs")

		await wrapper.find('[data-delete-unit="UNIT-1"]').trigger("click")
		await wrapper.find("[data-confirm]").trigger("click")
		await flushPromises()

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
					hpp: 12000,
					track_stock: 1,
					current_stock: 15,
					hq_item_code: "HQ-RC",
					image: "",
					description: "Isi coklat lumer",
					sort_order: 5,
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
				stubs: { Teleport: true },
			},
		})
		await flushPromises()

		expect(wrapper.text()).toContain("Roti Coklat")
		expect(wrapper.text()).toContain("Rp 20.000")
		expect(wrapper.text()).toContain("Rp 12.000")
		expect(wrapper.text()).toContain("Rp 8.000")
		expect(wrapper.text()).toContain("40,0%")
		expect(wrapper.text()).toContain("Lacak stok")

		await wrapper.find('[data-edit-product="PROD-1"]').trigger("click")
		expect(wrapper.text()).toContain("15")
		const priceInput = wrapper.find("[data-product-price]")
		priceInput.element.value = "25000"
		priceInput.element.setSelectionRange(5, 5)
		await priceInput.trigger("input")
		const hppInput = wrapper.find("[data-product-hpp]")
		hppInput.element.value = "10000"
		hppInput.element.setSelectionRange(5, 5)
		await hppInput.trigger("input")
		await flushPromises()

		expect(wrapper.find("[data-margin-preview]").text()).toContain("Rp 15.000")
		expect(wrapper.find("[data-margin-preview]").text()).toContain("60,0%")

		await wrapper.find("[data-product-form]").trigger("submit.prevent")
		await flushPromises()

		const saveCall = fetch.mock.calls.find(([url]) =>
			url.endsWith("ropi_pos_2.api.catalog.save_product"),
		)
		const payload = parseJsonBody(saveCall[1])
		expect(payload.outlet).toBe("OUT-1")
		expect(payload.data.price).toBe(25000)
		expect(payload.data.hpp).toBe(10000)
		expect(typeof payload.data.price).toBe("number")
		expect(typeof payload.data.hpp).toBe("number")
		expect(Object.hasOwn(payload.data, "current_stock")).toBe(false)

		auth.activeOutlet = { name: "OUT-2", outlet_name: "Outlet Dua" }
		await flushPromises()

		expect(wrapper.text()).toContain("Donat Gula")
		expect(wrapper.text()).not.toContain("Roti Coklat")
		expect(wrapper.text()).toContain("Tidak dilacak")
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
				stubs: { Teleport: true },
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
				return Promise.resolve(jsonResponse({ message: [] }))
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

		await wrapper.find("[data-add-package]").trigger("click")
		await wrapper.find("[data-package-name]").setValue("Paket Sarapan")
		await wrapper.find("[data-package-category]").setValue("CAT-1")

		const basePriceInput = wrapper.find("[data-package-price]")
		basePriceInput.element.value = "35000"
		basePriceInput.element.setSelectionRange(5, 5)
		await basePriceInput.trigger("input")

		await wrapper.find("[data-add-item]").trigger("click")
		await wrapper.find('[data-item-product="0"]').setValue("PROD-1")
		const qtyInput = wrapper.find('[data-item-qty="0"]')
		qtyInput.element.value = "2"
		qtyInput.element.setSelectionRange(1, 1)
		await qtyInput.trigger("input")

		await wrapper.find("[data-add-group]").trigger("click")
		await wrapper.find('[data-group-title="0"]').setValue("Pilih Varian")
		await wrapper.find('[data-group-min="0"]').setValue("1")
		await wrapper.find('[data-group-max="0"]').setValue("2")
		await wrapper.find('[data-group-sort="0"]').setValue("10")

		await wrapper.find("[data-add-option]").trigger("click")
		await wrapper.find('[data-option-group="0"]').setValue("Pilih Varian")
		await wrapper.find('[data-option-product="0"]').setValue("PROD-2")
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
			'[data-group-sort="0"]',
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
				base_price: 35000,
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
						sort_order: 10,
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
})
