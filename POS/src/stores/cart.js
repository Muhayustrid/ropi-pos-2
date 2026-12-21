import { computed, ref } from "vue"
import { defineStore } from "pinia"
import { callMethod } from "@/api/client"
import { t } from "@/utils/i18n"

export const PENDING_ATTEMPT_KEY = "ropi_pos_2_pending_attempt"

const NUMERIC_EXTRA_FIELDS = new Set([
	"tender_amount",
	"manual_discount_pct",
	"manual_discount_amount",
])

let localLineSeq = 0

export const useCartStore = defineStore("cart", () => {
	const outletCode = ref("")
	const items = ref([])
	const customer = ref(null)
	const customerName = ref("")
	const buyerName = ref("")
	const orderNote = ref("")
	const discountMode = ref("auto")
	const couponCode = ref("")
	const manualDiscountType = ref("pct")
	const manualDiscountValue = ref(0)
	const paymentMethod = ref(null)
	const tenderAmount = ref(null)
	const preview = ref(null)
	const previewLoading = ref(false)
	const previewError = ref("")
	const pendingAttempt = ref(null)

	let previewSeq = 0

	const itemCount = computed(() =>
		items.value.reduce((sum, item) => sum + toNumber(item.qty, 0), 0),
	)
	const localSubtotal = computed(() =>
		items.value.reduce(
			(sum, item) => sum + toNumber(item.unit_price, 0) * toNumber(item.qty, 0),
			0,
		),
	)
	const displayTotal = computed(() => {
		const grandTotal = preview.value?.grand_total
		if (grandTotal !== undefined && grandTotal !== null) {
			const numeric = Number(grandTotal)
			if (Number.isFinite(numeric)) {
				return numeric
			}
		}
		return localSubtotal.value
	})

	function setOutlet(nextOutlet) {
		const code = cleanStr(nextOutlet)
		if (code !== outletCode.value) {
			outletCode.value = code
			clearCart()
		}
		loadPendingAttempt(code)
	}

	function addProduct(product, qty = 1) {
		const productId = cleanStr(product?.name)
		const qtyNum = toPositiveNumber(qty)
		if (!productId || !qtyNum) {
			return null
		}
		const existing = items.value.find(
			(line) =>
				!line.is_package &&
				line.product === productId &&
				!cleanStr(line.item_note),
		)
		if (existing) {
			existing.qty += qtyNum
			if (product.track_stock !== undefined) {
				existing.track_stock = Number(product.track_stock || 0)
			}
			if (product.current_stock !== undefined) {
				existing.current_stock = toNumber(product.current_stock, 0)
			}
			return existing
		}
		const line = {
			lineKey: nextLineKey(),
			product: productId,
			package: null,
			is_package: 0,
			name: product.product_name || productId,
			unit_price: toNumber(product.price, 0),
			qty: qtyNum,
			item_note: "",
			selected_options: [],
			track_stock: Number(product.track_stock || 0),
			current_stock: toNumber(product.current_stock, 0),
		}
		items.value.push(line)
		return line
	}

	function addPackage(pkg, selectedOptions = [], qty = 1, itemNote = "") {
		const packageId = cleanStr(pkg?.name)
		const qtyNum = toPositiveNumber(qty)
		if (!packageId || !qtyNum) {
			return null
		}
		const normalizedNote = cleanStr(itemNote)
		const normalizedOptions = normalizePackageOptions(selectedOptions)
		const signature = buildOptionSignature(normalizedOptions)
		const existing = items.value.find(
			(line) =>
				line.is_package &&
				line.package === packageId &&
				cleanStr(line.item_note) === normalizedNote &&
				buildOptionSignature(line.selected_options) === signature,
		)
		if (existing) {
			existing.qty += qtyNum
			return existing
		}
		const extras = normalizedOptions.reduce(
			(sum, opt) => sum + toNumber(opt.extra_price, 0),
			0,
		)
		const line = {
			lineKey: nextLineKey(),
			product: null,
			package: packageId,
			is_package: 1,
			name: pkg.package_name || packageId,
			unit_price: toNumber(pkg.base_price, 0) + extras,
			qty: qtyNum,
			item_note: normalizedNote,
			selected_options: normalizedOptions,
			track_stock: 0,
			current_stock: 0,
		}
		items.value.push(line)
		return line
	}

	function updateQty(lineKey, qty) {
		const numeric = Number(qty)
		if (!Number.isFinite(numeric) || numeric <= 0) {
			removeItem(lineKey)
			return
		}
		const line = items.value.find((entry) => entry.lineKey === lineKey)
		if (line) {
			line.qty = numeric
		}
	}

	function updateNote(lineKey, note) {
		const line = items.value.find((entry) => entry.lineKey === lineKey)
		if (line) {
			line.item_note = typeof note === "string" ? note : ""
		}
	}

	function removeItem(lineKey) {
		items.value = items.value.filter((entry) => entry.lineKey !== lineKey)
	}

	function clearCart() {
		previewSeq += 1
		items.value = []
		customer.value = null
		customerName.value = ""
		buyerName.value = ""
		orderNote.value = ""
		clearManualAndCoupon()
		paymentMethod.value = null
		tenderAmount.value = null
		preview.value = null
		previewLoading.value = false
		previewError.value = ""
	}

	function setCoupon(code) {
		const clean = cleanStr(code).toUpperCase()
		couponCode.value = clean
		manualDiscountType.value = "pct"
		manualDiscountValue.value = 0
		discountMode.value = clean ? "coupon" : "auto"
	}

	function setManualDiscount(type, value) {
		couponCode.value = ""
		manualDiscountType.value = type === "amount" ? "amount" : "pct"
		const numeric = parseOptionalNonNegative(value)
		manualDiscountValue.value = numeric ?? 0
		discountMode.value = numeric && numeric > 0 ? "manual" : "auto"
	}

	function clearManualAndCoupon() {
		discountMode.value = "auto"
		couponCode.value = ""
		manualDiscountType.value = "pct"
		manualDiscountValue.value = 0
	}

	function buildCheckoutPayload(extra = {}) {
		const payload = {
			items: items.value.map(serializeCartItem),
		}
		applyDiscountToPayload(payload)
		setOptionalString(payload, "customer", customer.value)
		setOptionalString(payload, "buyer_name", buyerName.value)
		setOptionalString(payload, "order_note", orderNote.value)
		setOptionalString(payload, "payment_method", paymentMethod.value)

		const tender = parseOptionalNonNegative(tenderAmount.value)
		if (tender !== null) {
			payload.tender_amount = tender
		}

		mergeExtraPayload(payload, extra)
		return payload
	}

	async function refreshPreview(targetOutlet = outletCode.value) {
		const outlet = cleanStr(targetOutlet)
		if (!items.value.length || !outlet) {
			previewSeq += 1
			preview.value = null
			previewError.value = ""
			previewLoading.value = false
			return null
		}
		const seq = ++previewSeq
		previewLoading.value = true
		previewError.value = ""
		try {
			const result = await callMethod("ropi_pos_2.api.cashier.preview_checkout", {
				outlet,
				payload: buildCheckoutPayload(),
			})
			if (seq !== previewSeq) {
				return null
			}
			preview.value = result
			return result
		} catch (error) {
			if (seq !== previewSeq) {
				return null
			}
			previewError.value = error?.message || t("cart.previewError")
			return null
		} finally {
			if (seq === previewSeq) {
				previewLoading.value = false
			}
		}
	}

	function createPendingAttempt(targetOutlet, payload, meta = {}) {
		const outlet = cleanStr(targetOutlet) || outletCode.value
		const basePayload =
			payload && typeof payload === "object" ? { ...payload } : {}
		const requestId = cleanStr(basePayload.client_request_id) || generateRequestId()
		basePayload.client_request_id = requestId
		const attempt = {
			outlet,
			client_request_id: requestId,
			created_at: new Date().toISOString(),
			payload: basePayload,
			total: meta.total ?? displayTotal.value,
			item_count: meta.item_count ?? itemCount.value,
			payment_method_name:
				meta.payment_method_name ?? preview.value?.payment_method_name ?? "",
		}
		const map = readPendingMap()
		if (outlet) {
			map[outlet] = attempt
			writePendingMap(map)
		}
		if (outlet === outletCode.value || !outletCode.value) {
			pendingAttempt.value = attempt
		}
		return attempt
	}

	function clearPendingAttempt(targetOutlet = outletCode.value) {
		const outlet = cleanStr(targetOutlet)
		if (outlet) {
			const map = readPendingMap()
			if (Object.hasOwn(map, outlet)) {
				delete map[outlet]
				writePendingMap(map)
			}
		}
		if (outlet === outletCode.value) {
			pendingAttempt.value = null
		}
	}

	function loadPendingAttempt(targetOutlet = outletCode.value) {
		const outlet = cleanStr(targetOutlet)
		const map = readPendingMap()
		pendingAttempt.value = outlet ? (map[outlet] ?? null) : null
		return pendingAttempt.value
	}

	function applyDiscountToPayload(payload) {
		if (discountMode.value === "coupon") {
			const code = cleanStr(couponCode.value).toUpperCase()
			if (code) {
				payload.coupon_code = code
			}
			return
		}
		if (discountMode.value === "manual") {
			const value = parseOptionalNonNegative(manualDiscountValue.value)
			if (value !== null && value > 0) {
				const field =
					manualDiscountType.value === "amount"
						? "manual_discount_amount"
						: "manual_discount_pct"
				payload[field] = value
			}
		}
	}

	return {
		outletCode,
		items,
		customer,
		customerName,
		buyerName,
		orderNote,
		discountMode,
		couponCode,
		manualDiscountType,
		manualDiscountValue,
		paymentMethod,
		tenderAmount,
		preview,
		previewLoading,
		previewError,
		pendingAttempt,
		itemCount,
		localSubtotal,
		displayTotal,
		setOutlet,
		addProduct,
		addPackage,
		updateQty,
		updateNote,
		removeItem,
		clearCart,
		setCoupon,
		setManualDiscount,
		clearManualAndCoupon,
		buildCheckoutPayload,
		refreshPreview,
		createPendingAttempt,
		clearPendingAttempt,
		loadPendingAttempt,
	}
})

function serializeCartItem(line) {
	const note = cleanStr(line.item_note)
	if (line.is_package) {
		const row = {
			package: line.package,
			qty: line.qty,
			selected_options: (line.selected_options || []).map((opt) => {
				const entry = {
					group_title: opt.group_title,
					product: opt.product,
				}
				if (opt.name) {
					entry.name = opt.name
				}
				return entry
			}),
		}
		if (note) {
			row.item_note = note
		}
		return row
	}
	const row = {
		product: line.product,
		qty: line.qty,
	}
	if (note) {
		row.item_note = note
	}
	return row
}

function mergeExtraPayload(payload, extra) {
	for (const [key, value] of Object.entries(extra || {})) {
		if (value === undefined || value === null || value === "") {
			delete payload[key]
			continue
		}
		if (NUMERIC_EXTRA_FIELDS.has(key)) {
			const numeric = parseOptionalNonNegative(value)
			if (numeric === null) {
				delete payload[key]
			} else {
				payload[key] = numeric
			}
			continue
		}
		payload[key] = value
	}
}

function normalizePackageOptions(rawOptions) {
	if (!Array.isArray(rawOptions)) {
		return []
	}
	return rawOptions
		.filter((opt) => opt && typeof opt === "object")
		.map((opt) => {
			const entry = {
				group_title: cleanStr(opt.group_title),
				product: cleanStr(opt.product),
				product_name: cleanStr(opt.product_name),
				extra_price: toNumber(opt.extra_price, 0),
			}
			const optName = cleanStr(opt.name)
			if (optName) {
				entry.name = optName
			}
			return entry
		})
}

function buildOptionSignature(options) {
	return (options || [])
		.map((opt) => opt.name || `${opt.group_title}:${opt.product}`)
		.sort()
		.join("|")
}

function setOptionalString(payload, key, value) {
	const cleaned = cleanStr(value)
	if (cleaned) {
		payload[key] = cleaned
	}
}

function cleanStr(value) {
	return typeof value === "string" ? value.trim() : ""
}

function toNumber(value, fallback = 0) {
	const numeric = Number(value)
	return Number.isFinite(numeric) ? numeric : fallback
}

function toPositiveNumber(value) {
	const numeric = Number(value)
	return Number.isFinite(numeric) && numeric > 0 ? numeric : 0
}

function parseOptionalNonNegative(value) {
	if (
		value === null ||
		value === undefined ||
		typeof value === "boolean" ||
		(typeof value === "string" && !value.trim())
	) {
		return null
	}
	const numeric = Number(value)
	if (!Number.isFinite(numeric) || numeric < 0) {
		return null
	}
	return numeric
}

function nextLineKey() {
	localLineSeq += 1
	return `line-${localLineSeq}`
}

function generateRequestId() {
	if (typeof globalThis.crypto?.randomUUID === "function") {
		return globalThis.crypto.randomUUID()
	}
	return `req-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}

function getStorage() {
	return globalThis.window?.localStorage ?? globalThis.localStorage ?? null
}

function readPendingMap() {
	try {
		const storage = getStorage()
		const raw = storage?.getItem(PENDING_ATTEMPT_KEY)
		if (!raw) {
			return {}
		}
		const parsed = JSON.parse(raw)
		if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
			return {}
		}
		return parsed
	} catch {
		return {}
	}
}

function writePendingMap(map) {
	try {
		const storage = getStorage()
		if (!storage) {
			return
		}
		if (!Object.keys(map).length) {
			storage.removeItem(PENDING_ATTEMPT_KEY)
			return
		}
		storage.setItem(PENDING_ATTEMPT_KEY, JSON.stringify(map))
	} catch {
		// Ignore quota or restricted-storage failures to keep checkout usable.
	}
}
