import { isNativeAndroid } from "@/utils/native/nativeApp"

export const DEVICE_SETTINGS_KEY = "ropi_pos_2_device_settings"
export const DEFAULT_RAWBT_WS_URL = "ws://127.0.0.1:40213/"
export const DEFAULT_PRINT_DELAY_SECONDS = 2

export const WEB_ADAPTERS = Object.freeze(["browser", "web-bluetooth", "rawbt"])
export const NATIVE_ADAPTERS = Object.freeze(["android-bt", "android-usb", "imin"])
export const VALID_ADAPTERS = new Set([...WEB_ADAPTERS, ...NATIVE_ADAPTERS])
export const VALID_PAPERS = new Set(["58mm", "80mm"])
export const VALID_RAWBT_MODES = new Set(["intent", "websocket"])

export function isNativeAdapter(adapter) {
	return adapter === "imin" || adapter === "android-bt" || adapter === "android-usb"
}

export function defaultAdapterForRuntime() {
	return isNativeAndroid() ? "android-bt" : "browser"
}

export function getDevicePrintSettings(outlet) {
	const fallbackPaper = VALID_PAPERS.has(outlet?.receipt_paper_width)
		? outlet.receipt_paper_width
		: "58mm"
	const defaults = {
		adapter: defaultAdapterForRuntime(),
		paper_width: fallbackPaper,
		auto_print_receipt: false,
		auto_print_kitchen_slip: false,
		show_queue_on_slip: true,
	}
	const parsed = readRawDeviceSettings()
	if (!parsed) {
		return defaults
	}
	const result = {
		adapter: VALID_ADAPTERS.has(parsed.adapter) ? parsed.adapter : defaults.adapter,
		paper_width: VALID_PAPERS.has(parsed.paper_width)
			? parsed.paper_width
			: defaults.paper_width,
		auto_print_receipt: Boolean(parsed.auto_print_receipt),
		auto_print_kitchen_slip: Boolean(parsed.auto_print_kitchen_slip),
		show_queue_on_slip:
			parsed.show_queue_on_slip === undefined
				? defaults.show_queue_on_slip
				: Boolean(parsed.show_queue_on_slip),
	}

	// Preserve exact 5-key shape unless optional hardware/dual-role fields are configured.
	copyOptionalDeviceFields(parsed, result)

	if (parsed.kitchen_same_as_receipt !== undefined) {
		result.kitchen_same_as_receipt = Boolean(parsed.kitchen_same_as_receipt)
	}
	if (parsed.kitchen_printer && typeof parsed.kitchen_printer === "object" && !Array.isArray(parsed.kitchen_printer)) {
		result.kitchen_printer = normalizeRoleConfig(parsed.kitchen_printer, result.paper_width)
	}
	if (parsed.print_delay_seconds !== undefined && parsed.print_delay_seconds !== null && parsed.print_delay_seconds !== "") {
		result.print_delay_seconds = clampDelaySeconds(parsed.print_delay_seconds)
	}
	if (parsed.auto_print_return !== undefined) {
		result.auto_print_return = Boolean(parsed.auto_print_return)
	}
	if (VALID_RAWBT_MODES.has(parsed.rawbt_mode)) {
		result.rawbt_mode = parsed.rawbt_mode
	}
	const rawbtWsUrl = normalizeWsUrl(parsed.rawbt_ws_url)
	if (rawbtWsUrl) {
		result.rawbt_ws_url = rawbtWsUrl
	}
	return result
}

/** Resolves effective transport and hardware details for either "receipt" or "kitchen". */
export function resolveRolePrinter(settings = {}, role = "receipt") {
	if (
		role === "kitchen" &&
		settings?.kitchen_same_as_receipt === false &&
		settings?.kitchen_printer
	) {
		return normalizeRoleConfig(
			settings.kitchen_printer,
			settings.paper_width || "58mm",
		)
	}
	return normalizeRoleConfig(settings, settings?.paper_width || "58mm")
}

/** True when the configured printer for `role` has all required address/ID details. */
export function isRolePrinterReady(settings = {}, role = "receipt") {
	const cfg = resolveRolePrinter(settings, role)
	if (cfg.adapter === "android-bt") {
		return Boolean(cfg.bt_address)
	}
	if (cfg.adapter === "android-usb") {
		return (
			cfg.usb_device_id !== null ||
			(cfg.usb_vendor_id !== null && cfg.usb_product_id !== null)
		)
	}
	return VALID_ADAPTERS.has(cfg.adapter)
}

export function clampDelaySeconds(value, fallback = DEFAULT_PRINT_DELAY_SECONDS) {
	const num = Number(value)
	if (!Number.isFinite(num)) {
		return fallback
	}
	return Math.min(30, Math.max(0, Math.round(num)))
}

export function normalizeOptionalString(value) {
	return typeof value === "string" ? value.trim() : ""
}

export function parseOptionalNonNegativeInt(value) {
	if (value === null || value === undefined || value === "" || typeof value === "boolean") {
		return null
	}
	const num = Number(value)
	if (!Number.isInteger(num) || num < 0) {
		return null
	}
	return num
}

export function normalizeWsUrl(value) {
	const trimmed = normalizeOptionalString(value)
	if (!trimmed) {
		return ""
	}
	return /^wss?:\/\/.+/i.test(trimmed) ? trimmed : ""
}

function normalizeRoleConfig(source = {}, fallbackPaper = "58mm") {
	const adapter = VALID_ADAPTERS.has(source?.adapter)
		? source.adapter
		: defaultAdapterForRuntime()
	const paperWidth = VALID_PAPERS.has(source?.paper_width)
		? source.paper_width
		: VALID_PAPERS.has(fallbackPaper)
			? fallbackPaper
			: "58mm"
	const rawbtMode = VALID_RAWBT_MODES.has(source?.rawbt_mode)
		? source.rawbt_mode
		: "intent"
	const rawbtWsUrl = normalizeWsUrl(source?.rawbt_ws_url) || DEFAULT_RAWBT_WS_URL
	return {
		adapter,
		paper_width: paperWidth,
		bt_address: normalizeOptionalString(source?.bt_address),
		bt_name: normalizeOptionalString(source?.bt_name),
		usb_device_id: parseOptionalNonNegativeInt(source?.usb_device_id),
		usb_vendor_id: parseOptionalNonNegativeInt(source?.usb_vendor_id),
		usb_product_id: parseOptionalNonNegativeInt(source?.usb_product_id),
		usb_name: normalizeOptionalString(source?.usb_name),
		rawbt_mode: rawbtMode,
		rawbt_ws_url: rawbtWsUrl,
	}
}

function copyOptionalDeviceFields(source, target) {
	const btAddress = normalizeOptionalString(source.bt_address)
	const btName = normalizeOptionalString(source.bt_name)
	const usbDeviceId = parseOptionalNonNegativeInt(source.usb_device_id)
	const usbVendorId = parseOptionalNonNegativeInt(source.usb_vendor_id)
	const usbProductId = parseOptionalNonNegativeInt(source.usb_product_id)
	const usbName = normalizeOptionalString(source.usb_name)
	if (btAddress) target.bt_address = btAddress
	if (btName) target.bt_name = btName
	if (usbDeviceId !== null) target.usb_device_id = usbDeviceId
	if (usbVendorId !== null) target.usb_vendor_id = usbVendorId
	if (usbProductId !== null) target.usb_product_id = usbProductId
	if (usbName) target.usb_name = usbName
}

function readRawDeviceSettings() {
	try {
		const storage = globalThis.window?.localStorage ?? globalThis.localStorage
		const raw = storage?.getItem(DEVICE_SETTINGS_KEY)
		if (!raw) {
			return null
		}
		const parsed = JSON.parse(raw)
		return parsed && typeof parsed === "object" && !Array.isArray(parsed)
			? parsed
			: null
	} catch {
		return null
	}
}
