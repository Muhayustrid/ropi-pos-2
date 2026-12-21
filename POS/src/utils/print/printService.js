import { toBase64 } from "./escpos"
import {
	formatCustomerReceipt,
	formatDailyThermalSummary,
	formatKitchenSlip,
	formatShiftClosingReceipt,
} from "./receiptFormatter"

export const DEVICE_SETTINGS_KEY = "ropi_pos_2_device_settings"

const VALID_ADAPTERS = new Set([
	"browser",
	"web-bluetooth",
	"rawbt",
	"imin",
	"android-bt",
	"android-usb",
])
const NATIVE_ADAPTERS = new Set(["imin", "android-bt", "android-usb"])
const VALID_PAPERS = new Set(["58mm", "80mm"])
const DEFAULT_PRINT_CLEANUP_MS = 60000
const BT_CHUNK_SIZE = 100
const BT_SERVICE_UUIDS = [
	"000018f0-0000-1000-8000-00805f9b34fb",
	"49535343-fe7d-4ae5-8fa9-9fafd205e455",
	"e7810a71-73ae-499d-8c15-faa9aef0c3f2",
	"0000ff00-0000-1000-8000-00805f9b34fb",
]
const BT_PREFERRED_CHAR_UUIDS = new Set([
	"00002af1-0000-1000-8000-00805f9b34fb",
	"49535343-8841-43f4-a8d4-ecbe34729bb3",
	"bef8d6c9-9c21-4c9e-b632-bd58c1009f9f",
	"0000ff02-0000-1000-8000-00805f9b34fb",
])

export function getDevicePrintSettings(outlet) {
	const fallbackPaper = VALID_PAPERS.has(outlet?.receipt_paper_width)
		? outlet.receipt_paper_width
		: "58mm"
	const defaults = {
		adapter: "browser",
		paper_width: fallbackPaper,
		auto_print_receipt: false,
		auto_print_kitchen_slip: false,
		show_queue_on_slip: true,
	}
	const parsed = readRawDeviceSettings()
	if (!parsed) {
		return defaults
	}
	return {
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
}

export async function printDocument(formatted, options = {}) {
	const settings = getDevicePrintSettings(options.outlet)
	const adapter = options.adapter || settings.adapter || "browser"
	const paperWidth = options.paperWidth || settings.paper_width
	const jobType = options.jobType || "receipt"

	if (adapter === "browser") {
		return printViaBrowserIframe(formatted, options)
	}
	if (adapter === "web-bluetooth") {
		return printViaWebBluetooth(formatted)
	}
	if (adapter === "rawbt") {
		return printViaRawbt(formatted, options)
	}
	if (NATIVE_ADAPTERS.has(adapter)) {
		return printViaNativePlugin(formatted, { adapter, jobType, paperWidth })
	}
	throw new Error(`Adapter cetak tidak dikenal: ${adapter}.`)
}

export function printCustomerReceipt(order, outlet, options = {}) {
	const settings = getDevicePrintSettings(outlet)
	const paperWidth = options.paperWidth || settings.paper_width
	const showQueueOnSlip =
		options.showQueueOnSlip !== undefined ? options.showQueueOnSlip : true
	const formatted = formatCustomerReceipt(order, outlet, {
		...options,
		paperWidth,
		showQueueOnSlip,
	})
	return printDocument(formatted, {
		...options,
		outlet,
		paperWidth,
		adapter: options.adapter || settings.adapter,
		jobType: "customer_receipt",
	})
}

export function printKitchenSlip(order, outlet, options = {}) {
	const settings = getDevicePrintSettings(outlet)
	const paperWidth = options.paperWidth || settings.paper_width
	const showQueueOnSlip =
		options.showQueueOnSlip !== undefined
			? options.showQueueOnSlip
			: settings.show_queue_on_slip
	const formatted = formatKitchenSlip(order, outlet, {
		...options,
		paperWidth,
		showQueueOnSlip,
	})
	return printDocument(formatted, {
		...options,
		outlet,
		paperWidth,
		adapter: options.adapter || settings.adapter,
		jobType: "kitchen_slip",
	})
}

export function printShiftClosing(shift, outlet, options = {}) {
	const resolvedOutlet = outlet || shift?.outlet_info || {}
	const settings = getDevicePrintSettings(resolvedOutlet)
	const paperWidth = options.paperWidth || settings.paper_width
	const formatted = formatShiftClosingReceipt(shift, resolvedOutlet, {
		...options,
		paperWidth,
	})
	return printDocument(formatted, {
		...options,
		outlet: resolvedOutlet,
		paperWidth,
		adapter: options.adapter || settings.adapter,
		jobType: "shift_closing",
	})
}

export function printDailyThermalSummary(summary, outlet, options = {}) {
	const resolvedOutlet = outlet || {}
	const settings = getDevicePrintSettings(resolvedOutlet)
	const paperWidth = options.paperWidth || settings.paper_width
	const formatted = formatDailyThermalSummary(summary, resolvedOutlet, {
		...options,
		paperWidth,
	})
	return printDocument(formatted, {
		...options,
		outlet: resolvedOutlet,
		paperWidth,
		adapter: options.adapter || settings.adapter,
		jobType: "daily_thermal_summary",
	})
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

function ensureBytes(escposBytes) {
	if (escposBytes instanceof Uint8Array) {
		return escposBytes
	}
	return new Uint8Array(escposBytes || 0)
}

function printViaBrowserIframe(formatted, options = {}) {
	if (typeof document === "undefined" || !document.body) {
		return Promise.reject(
			new Error("Cetak browser tidak tersedia pada lingkungan ini."),
		)
	}
	const html = formatted?.html || ""
	const cleanupDelayMs = Number(options.cleanupDelayMs ?? DEFAULT_PRINT_CLEANUP_MS)

	return new Promise((resolve, reject) => {
		const iframe = document.createElement("iframe")
		iframe.setAttribute("aria-hidden", "true")
		iframe.tabIndex = -1
		iframe.style.position = "fixed"
		iframe.style.right = "0"
		iframe.style.bottom = "0"
		iframe.style.width = "0"
		iframe.style.height = "0"
		iframe.style.border = "0"
		iframe.style.opacity = "0"
		iframe.style.pointerEvents = "none"

		let cleaned = false
		let printed = false
		let cleanupTimer = null

		const cleanup = () => {
			if (cleaned) {
				return
			}
			cleaned = true
			if (cleanupTimer !== null) {
				clearTimeout(cleanupTimer)
				cleanupTimer = null
			}
			iframe.remove()
		}

		iframe.addEventListener("load", () => {
			if (printed) {
				return
			}
			printed = true
			try {
				const win = iframe.contentWindow
				if (!win || typeof win.print !== "function") {
					throw new Error("Jendela cetak browser tidak dapat dibuka.")
				}
				win.addEventListener?.("afterprint", cleanup, { once: true })
				cleanupTimer = setTimeout(cleanup, cleanupDelayMs)
				win.focus?.()
				win.print()
				resolve({ ok: true, adapter: "browser" })
			} catch (error) {
				cleanup()
				reject(error)
			}
		})

		iframe.srcdoc = html
		document.body.appendChild(iframe)
	})
}

async function printViaWebBluetooth(formatted) {
	const bluetooth = globalThis.navigator?.bluetooth
	if (!bluetooth || typeof bluetooth.requestDevice !== "function") {
		throw new Error(
			"Web Bluetooth tidak didukung di browser ini. Gunakan Chrome/Edge atau ganti adapter printer.",
		)
	}

	const bytes = ensureBytes(formatted?.escposBytes)
	const device = await bluetooth.requestDevice({
		acceptAllDevices: true,
		optionalServices: BT_SERVICE_UUIDS,
	})
	if (!device?.gatt) {
		throw new Error("Perangkat Bluetooth tidak mendukung layanan GATT.")
	}

	const server = await device.gatt.connect()
	try {
		if (!server?.connected) {
			throw new Error("Koneksi printer Bluetooth terputus.")
		}
		const characteristic = await findWritableCharacteristic(server)
		if (!characteristic) {
			throw new Error(
				"Printer Bluetooth tidak memiliki layanan cetak ESC/POS yang kompatibel.",
			)
		}
		let chunks = 0
		for (let offset = 0; offset < bytes.length; offset += BT_CHUNK_SIZE) {
			if (server.connected === false) {
				throw new Error("Koneksi printer Bluetooth terputus saat mencetak.")
			}
			const chunk = bytes.slice(offset, offset + BT_CHUNK_SIZE)
			if (
				characteristic.properties?.writeWithoutResponse &&
				typeof characteristic.writeValueWithoutResponse === "function"
			) {
				await characteristic.writeValueWithoutResponse(chunk)
			} else if (typeof characteristic.writeValue === "function") {
				await characteristic.writeValue(chunk)
			} else {
				throw new Error("Karakteristik printer Bluetooth tidak dapat ditulis.")
			}
			chunks += 1
		}
		return { ok: true, adapter: "web-bluetooth", chunks }
	} finally {
		server?.disconnect?.()
	}
}

async function findWritableCharacteristic(server) {
	let fallback = null
	for (const uuid of BT_SERVICE_UUIDS) {
		let chars = null
		try {
			const service = await server.getPrimaryService(uuid)
			if (!service || typeof service.getCharacteristics !== "function") {
				continue
			}
			chars = await service.getCharacteristics()
		} catch {
			continue
		}
		for (const char of chars || []) {
			const canWrite = Boolean(
				char?.properties?.write || char?.properties?.writeWithoutResponse,
			)
			if (!canWrite) {
				continue
			}
			if (char.uuid && BT_PREFERRED_CHAR_UUIDS.has(String(char.uuid).toLowerCase())) {
				return char
			}
			if (!fallback) {
				fallback = char
			}
		}
	}
	return fallback
}

function printViaRawbt(formatted, options = {}) {
	const bytes = ensureBytes(formatted?.escposBytes)
	const url = `rawbt:base64,${toBase64(bytes)}`

	if (typeof options.onRawbtIntent === "function") {
		options.onRawbtIntent(url)
		return Promise.resolve({ ok: true, adapter: "rawbt", url })
	}
	if (typeof document === "undefined" || !document.body) {
		return Promise.reject(
			new Error("Adapter cetak RawBT tidak tersedia pada lingkungan ini."),
		)
	}

	const anchor = document.createElement("a")
	anchor.href = url
	anchor.rel = "noopener"
	anchor.style.display = "none"
	document.body.appendChild(anchor)
	try {
		anchor.click()
	} finally {
		anchor.remove()
	}
	return Promise.resolve({ ok: true, adapter: "rawbt", url })
}

async function printViaNativePlugin(formatted, { adapter, jobType, paperWidth }) {
	const plugin = globalThis.window?.Capacitor?.Plugins?.RopiPrinter
	if (!plugin) {
		throw new Error(
			`Adapter cetak ${adapter} hanya tersedia pada aplikasi Android ROPI POS 2.`,
		)
	}
	if (typeof plugin.print !== "function") {
		throw new Error(`Plugin cetak Android tidak mendukung adapter ${adapter}.`)
	}
	const bytes = ensureBytes(formatted?.escposBytes)
	const result = await plugin.print({
		adapter,
		jobType,
		paperWidth,
		base64: toBase64(bytes),
		text: formatted?.text || "",
		html: formatted?.html || "",
	})
	return { ok: true, adapter, result }
}
