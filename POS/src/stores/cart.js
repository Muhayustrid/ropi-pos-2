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
const DISCOUNT_FIELDS = new Set([
	"promo",
	"coupon_code",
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
	const tableLabel = ref("")
	const activeDraftName = ref(null)
	const orderNote = ref("")
	const discountMode = ref("auto")
	const selectedPromo = ref("")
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
		invalidatePreview()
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
			image: product.image || "",
			unit: product.unit || "",
			unit_name: product.unit_name || "",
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
		invalidatePreview()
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
			image: pkg.image || "",
			unit: "",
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
		if (
			typeof qty === "boolean" ||
			qty === null ||
			qty === undefined ||
			(typeof qty === "string" && !qty.trim())
		) {
			return
		}
		const numeric = Number(qty)
		if (!Number.isFinite(numeric) || numeric <= 0) {
			removeItem(lineKey)
			return
		}
		const line = items.value.find((entry) => entry.lineKey === lineKey)
		if (line) {
			line.qty = numeric
			invalidatePreview()
		}
	}

	function updateNote(lineKey, note) {
		const line = items.value.find((entry) => entry.lineKey === lineKey)
		if (line) {
			line.item_note = typeof note === "string" ? note : ""
		}
	}

	function removeItem(lineKey) {
		const nextItems = items.value.filter((entry) => entry.lineKey !== lineKey)
		if (nextItems.length !== items.value.length) {
			items.value = nextItems
			invalidatePreview()
		}
	}

	function invalidatePreview() {
		previewSeq += 1
		preview.value = null
		previewLoading.value = false
		previewError.value = ""
	}

	function clearCart() {
		items.value = []
		customer.value = null
		customerName.value = ""
		buyerName.value = ""
		tableLabel.value = ""
		activeDraftName.value = null
		orderNote.value = ""
		clearManualAndCoupon()
		paymentMethod.value = null
		tenderAmount.value = null
		invalidatePreview()
	}

	function loadDraftOrder(draft, products = [], packages = []) {
		if (!draft || typeof draft !== "object") {
			return
		}
		clearCart()
		activeDraftName.value = cleanStr(draft.name) || null
		tableLabel.value = cleanStr(draft.table_label)
		buyerName.value = cleanStr(draft.buyer_name)
		customer.value = cleanStr(draft.customer) || null
		customerName.value = cleanStr(draft.customer_name)
		orderNote.value = cleanStr(draft.order_note)

		const prodMap = new Map((products || []).map((p) => [p.name, p]))
		const pkgMap = new Map((packages || []).map((p) => [p.name, p]))
		for (const row of draft.items || []) {
			if (Number(row.is_package) === 1 && row.package) {
				const pkg = pkgMap.get(row.package) || {
					name: row.package,
					package_name: row.item_name_snapshot || row.package,
					base_price: toNumber(row.unit_price, 0),
				}
				const opts = Array.isArray(row.package_selections) ? row.package_selections : []
				addPackage(pkg, opts, toNumber(row.qty, 1), row.item_note || "")
			} else if (row.product) {
				const prod = prodMap.get(row.product) || {
					name: row.product,
					product_name: row.item_name_snapshot || row.product,
					price: toNumber(row.unit_price, 0),
					track_stock: 0,
					current_stock: 0,
				}
				const line = addProduct(prod, toNumber(row.qty, 1))
				if (line && row.item_note) {
					line.item_note = String(row.item_note)
				}
			}
		}
		invalidatePreview()
	}

	function setManualPromo(promoName) {
		const clean = cleanStr(promoName)
		selectedPromo.value = clean
		couponCode.value = ""
		manualDiscountType.value = "pct"
		manualDiscountValue.value = 0
		discountMode.value = clean ? "promo" : "auto"
		invalidatePreview()
	}

	function setCoupon(code) {
		const clean = cleanStr(code).toUpperCase()
		selectedPromo.value = ""
		couponCode.value = clean
		manualDiscountType.value = "pct"
		manualDiscountValue.value = 0
		discountMode.value = clean ? "coupon" : "auto"
		invalidatePreview()
	}

	function setManualDiscount(type, value) {
		selectedPromo.value = ""
		couponCode.value = ""
		manualDiscountType.value = type === "amount" ? "amount" : "pct"
		const numeric = parseOptionalNonNegative(value)
		manualDiscountValue.value = numeric ?? 0
		discountMode.value = numeric && numeric > 0 ? "manual" : "auto"
		invalidatePreview()
	}

	function clearManualAndCoupon() {
		discountMode.value = "auto"
		selectedPromo.value = ""
		couponCode.value = ""
		manualDiscountType.value = "pct"
		manualDiscountValue.value = 0
		invalidatePreview()
	}

	function buildCheckoutPayload(extra = {}) {
		const payload = {
			items: items.value.map(serializeCartItem),
		}
		applyDiscountToPayload(payload)
		setOptionalString(payload, "customer", customer.value)
		setOptionalString(payload, "buyer_name", buyerName.value)
		setOptionalString(payload, "table_label", tableLabel.value)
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
			preview.value = null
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
			payload && typeof payload === "object"
				? JSON.parse(JSON.stringify(payload))
				: {}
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
		if (outlet === cleanStr(outletCode.value) || !cleanStr(outletCode.value)) {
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
		if (outlet === cleanStr(outletCode.value)) {
			pendingAttempt.value = null
		}
	}

	function loadPendingAttempt(targetOutlet = outletCode.value) {
		const outlet = cleanStr(targetOutlet)
		const map = readPendingMap()
		pendingAttempt.value =
			outlet && Object.hasOwn(map, outlet) ? map[outlet] : null
		return pendingAttempt.value
	}

	function applyDiscountToPayload(payload) {
		if (discountMode.value === "promo") {
			const promoName = cleanStr(selectedPromo.value)
			if (promoName) {
				payload.promo = promoName
			}
			return
		}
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
		tableLabel,
		activeDraftName,
		orderNote,
		discountMode,
		selectedPromo,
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
		loadDraftOrder,
		setManualPromo,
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
	for (const [key, rawValue] of Object.entries(extra || {})) {
		const value = typeof rawValue === "string" ? rawValue.trim() : rawValue
		if (value === undefined || value === null || value === "") {
			delete payload[key]
			continue
		}
		if (key === "coupon_code") {
			deleteConflictingDiscountFields(payload, key)
			payload.coupon_code =
				typeof value === "string" ? value.toUpperCase() : value
			continue
		}
		if (NUMERIC_EXTRA_FIELDS.has(key)) {
			const numeric = parseOptionalNonNegative(value)
			if (numeric === null) {
				delete payload[key]
				continue
			}
			if (DISCOUNT_FIELDS.has(key)) {
				if (numeric > 0) {
					deleteConflictingDiscountFields(payload, key)
					payload[key] = numeric
				} else {
					delete payload[key]
				}
				continue
			}
			payload[key] = numeric
			continue
		}
		payload[key] = value
	}
}

function deleteConflictingDiscountFields(payload, keepKey) {
	for (const field of DISCOUNT_FIELDS) {
		if (field !== keepKey) {
			delete payload[field]
		}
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
		.map((opt) =>
			opt.name
				? JSON.stringify(["name", opt.name])
				: JSON.stringify([opt.group_title, opt.product]),
		)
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
	if (
		typeof value === "boolean" ||
		value === null ||
		value === undefined ||
		(typeof value === "string" && !value.trim())
	) {
		return fallback
	}
	const numeric = Number(value)
	return Number.isFinite(numeric) ? numeric : fallback
}

function toPositiveNumber(value) {
	if (
		typeof value === "boolean" ||
		value === null ||
		value === undefined ||
		(typeof value === "string" && !value.trim())
	) {
		return 0
	}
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
