import { currentServerOrigin, getCapacitorPlugin } from "@/utils/native/nativeApp"
import { loadLogoRaster, toBase64 } from "./escpos"
import { resolveReceiptLogoUrl } from "./printFormatHelpers"
import {
	DEFAULT_RAWBT_WS_URL,
	DEVICE_SETTINGS_KEY,
	getDevicePrintSettings,
	isNativeAdapter,
	isRolePrinterReady,
	normalizeOptionalString,
	normalizeWsUrl,
	parseOptionalNonNegativeInt,
	resolveRolePrinter,
} from "./printerConfig"
import {
	formatCustomerReceipt,
	formatDailyThermalSummary,
	formatKitchenSlip,
	formatShiftClosingReceipt,
	formatTestKitchenSlip,
	formatTestReceipt,
} from "./receiptFormatter"
import {
	formatProfitLossReport,
	formatShiftHistoryReport,
	formatStockReport,
} from "./reportFormatter"

export {
	DEFAULT_RAWBT_WS_URL,
	DEVICE_SETTINGS_KEY,
	getDevicePrintSettings,
	isNativeAdapter,
	isRolePrinterReady,
	resolveRolePrinter,
}

const DEFAULT_PRINT_CLEANUP_MS = 60000
const RAWBT_WS_TIMEOUT_MS = 5000
const BT_CHUNK_SIZE = 100
const MIN_PRINT_WAIT_MS = 1200
const MAX_PRINT_WAIT_MS = 12000
const MS_PER_LINE = 70
const BUSY_MESSAGE = "Printer sedang mencetak. Tunggu sebentar lalu coba lagi."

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

let printInFlight = false

export function isPrintBusy() {
	return printInFlight
}

/** Estimates paper feed time in ms for an ESC/POS payload (matching pos_next timing). */
export function estimatePrintWaitMs(bytes) {
	const data = ensureBytes(bytes)
	let lines = 1
	for (const byte of data) {
		if (byte === 10) {
			lines += 1
		}
	}
	return Math.min(MAX_PRINT_WAIT_MS, Math.max(MIN_PRINT_WAIT_MS, lines * MS_PER_LINE))
}

/**
 * Prevents duplicate automatic iMin prints on retries/remounts where iMin V1 cannot
 * confirm completion. Returns false when the same document was already reserved.
 */
export function reserveAutomaticPrint(documentType, documentName, usesImin) {
	if (!usesImin) {
		return true
	}
	const origin = currentServerOrigin()
	const cleanName = normalizeOptionalString(documentName)
	if (!origin || !cleanName) {
		throw new Error(
			"Cetak otomatis iMin tidak dapat diverifikasi. Gunakan cetak manual.",
		)
	}
	const key = `ropi_pos2.imin.auto:${JSON.stringify([origin, documentType, cleanName])}`
	const storage = globalThis.window?.localStorage ?? globalThis.localStorage
	if (storage?.getItem(key)) {
		return false
	}
	storage?.setItem(key, "1")
	return true
}

export async function probeIminPrinter() {
	const iminPlugin = getCapacitorPlugin("IminPrinter")
	if (!iminPlugin || typeof iminPlugin.probe !== "function") {
		return {
			ok: false,
			error: { message: "Printer iMin bawaan hanya tersedia di aplikasi Android ROPI POS 2." },
		}
	}
	try {
		return await iminPlugin.probe()
	} catch (error) {
		return {
			ok: false,
			error: { message: error?.message || "Printer iMin tidak merespons." },
		}
	}
}

export async function printDocument(formatted, options = {}) {
	if (printInFlight) {
		const error = new Error(BUSY_MESSAGE)
		error.busy = true
		throw error
	}
	const settings = options.settings || getDevicePrintSettings(options.outlet)
	const role = options.role || "receipt"
	const roleConfig = resolveRolePrinter(settings, role)
	const adapter = options.adapter || roleConfig.adapter || settings.adapter || "browser"
	const paperWidth = options.paperWidth || roleConfig.paper_width || settings.paper_width
	const jobType = options.jobType || "receipt"
	const effectiveSettings = { ...settings, ...roleConfig }

	printInFlight = true
	try {
		if (adapter === "browser") {
			return await printViaBrowserIframe(formatted, options)
		}
		if (adapter === "web-bluetooth") {
			return await printViaWebBluetooth(formatted)
		}
		if (adapter === "rawbt") {
			return await printViaRawbt(formatted, {
				...options,
				rawbtMode: options.rawbtMode || roleConfig.rawbt_mode || settings.rawbt_mode || "intent",
				rawbtWsUrl: options.rawbtWsUrl || roleConfig.rawbt_ws_url || settings.rawbt_ws_url || DEFAULT_RAWBT_WS_URL,
			})
		}
		if (isNativeAdapter(adapter)) {
			return await printViaNativePlugin(formatted, {
				adapter,
				jobType,
				paperWidth,
				settings: effectiveSettings,
				options,
			})
		}
		throw new Error(`Adapter cetak tidak dikenal: ${adapter}.`)
	} finally {
		printInFlight = false
	}
}

export function printCustomerReceipt(order, outlet, options = {}) {
	const settings = options.settings || getDevicePrintSettings(outlet)
	const roleConfig = resolveRolePrinter(settings, "receipt")
	const adapter = options.adapter || roleConfig.adapter
	if (options.automatic) {
		const reserved = reserveAutomaticPrint(
			"order_receipt",
			order?.name || order?.order_no,
			adapter === "imin",
		)
		if (!reserved) {
			return Promise.resolve({ ok: true, adapter, skipped: true })
		}
	}
	const paperWidth = options.paperWidth || roleConfig.paper_width
	const showQueueOnSlip =
		options.showQueueOnSlip !== undefined ? options.showQueueOnSlip : true
	const formatWithLogo = (logoRaster) =>
		formatCustomerReceipt(order, outlet, {
			...options,
			paperWidth,
			showQueueOnSlip,
			logoRaster,
		})
	return runWithOptionalLogo(adapter, outlet, paperWidth, options, formatWithLogo, {
		...options,
		outlet,
		settings,
		role: "receipt",
		paperWidth,
		adapter,
		jobType: "customer_receipt",
	})
}

export function printKitchenSlip(order, outlet, options = {}) {
	const settings = options.settings || getDevicePrintSettings(outlet)
	const roleConfig = resolveRolePrinter(settings, "kitchen")
	const adapter = options.adapter || roleConfig.adapter
	if (options.automatic) {
		const reserved = reserveAutomaticPrint(
			"order_kitchen",
			order?.name || order?.order_no,
			adapter === "imin",
		)
		if (!reserved) {
			return Promise.resolve({ ok: true, adapter, skipped: true })
		}
	}
	const paperWidth = options.paperWidth || roleConfig.paper_width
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
		settings,
		role: "kitchen",
		paperWidth,
		adapter,
		jobType: "kitchen_slip",
	})
}

export function printShiftClosing(shift, outlet, options = {}) {
	const resolvedOutlet = outlet || shift?.outlet_info || {}
	const settings = options.settings || getDevicePrintSettings(resolvedOutlet)
	const roleConfig = resolveRolePrinter(settings, "receipt")
	const adapter = options.adapter || roleConfig.adapter
	if (options.automatic) {
		const reserved = reserveAutomaticPrint(
			"shift_closing",
			shift?.name,
			adapter === "imin",
		)
		if (!reserved) {
			return Promise.resolve({ ok: true, adapter, skipped: true })
		}
	}
	const paperWidth = options.paperWidth || roleConfig.paper_width
	const formatted = formatShiftClosingReceipt(shift, resolvedOutlet, {
		...options,
		paperWidth,
	})
	return printDocument(formatted, {
		...options,
		outlet: resolvedOutlet,
		settings,
		role: "receipt",
		paperWidth,
		adapter,
		jobType: "shift_closing",
	})
}

export function printDailyThermalSummary(summary, outlet, options = {}) {
	const resolvedOutlet = outlet || {}
	const settings = options.settings || getDevicePrintSettings(resolvedOutlet)
	const roleConfig = resolveRolePrinter(settings, "receipt")
	const paperWidth = options.paperWidth || roleConfig.paper_width
	const formatted = formatDailyThermalSummary(summary, resolvedOutlet, {
		...options,
		paperWidth,
	})
	return printDocument(formatted, {
		...options,
		outlet: resolvedOutlet,
		settings,
		role: "receipt",
		paperWidth,
		adapter: options.adapter || roleConfig.adapter,
		jobType: "daily_thermal_summary",
	})
}

export function printProfitLossReport(report, outlet, options = {}) {
	const resolvedOutlet = outlet || {}
	const settings = options.settings || getDevicePrintSettings(resolvedOutlet)
	const roleConfig = resolveRolePrinter(settings, "receipt")
	const paperWidth = options.paperWidth || roleConfig.paper_width
	const formatted = formatProfitLossReport(report, resolvedOutlet, {
		...options,
		paperWidth,
	})
	return printDocument(formatted, {
		...options,
		outlet: resolvedOutlet,
		settings,
		role: "receipt",
		paperWidth,
		adapter: options.adapter || roleConfig.adapter,
		jobType: "profit_loss_report",
	})
}

export function printShiftHistoryReport(report, outlet, options = {}) {
	const resolvedOutlet = outlet || {}
	const settings = options.settings || getDevicePrintSettings(resolvedOutlet)
	const roleConfig = resolveRolePrinter(settings, "receipt")
	const paperWidth = options.paperWidth || roleConfig.paper_width
	const formatted = formatShiftHistoryReport(report, resolvedOutlet, {
		...options,
		paperWidth,
	})
	return printDocument(formatted, {
		...options,
		outlet: resolvedOutlet,
		settings,
		role: "receipt",
		paperWidth,
		adapter: options.adapter || roleConfig.adapter,
		jobType: "shift_history_report",
	})
}

export function printStockReport(report, outlet, options = {}) {
	const resolvedOutlet = outlet || {}
	const settings = options.settings || getDevicePrintSettings(resolvedOutlet)
	const roleConfig = resolveRolePrinter(settings, "receipt")
	const paperWidth = options.paperWidth || roleConfig.paper_width
	const formatted = formatStockReport(report, resolvedOutlet, {
		...options,
		paperWidth,
	})
	return printDocument(formatted, {
		...options,
		outlet: resolvedOutlet,
		settings,
		role: "receipt",
		paperWidth,
		adapter: options.adapter || roleConfig.adapter,
		jobType: "stock_report",
	})
}

export function printTestSlip(role = "receipt", outlet = {}, options = {}) {
	const settings = options.settings || getDevicePrintSettings(outlet)
	const roleConfig = resolveRolePrinter(settings, role)
	const paperWidth = options.paperWidth || roleConfig.paper_width
	const adapter = options.adapter || roleConfig.adapter
	if (role === "kitchen") {
		return printDocument(formatTestKitchenSlip(outlet, { paperWidth }), {
			...options,
			outlet,
			settings,
			role,
			paperWidth,
			adapter,
			jobType: "test_kitchen",
		})
	}
	return runWithOptionalLogo(
		adapter,
		outlet,
		paperWidth,
		options,
		(logoRaster) => formatTestReceipt(outlet, { paperWidth, logoRaster }),
		{
			...options,
			outlet,
			settings,
			role,
			paperWidth,
			adapter,
			jobType: "test_receipt",
		},
	)
}

function runWithOptionalLogo(adapter, outlet, paperWidth, options, buildFormatted, docOpts) {
	if (adapter === "browser" || options?.logo === false || options?.logoRaster !== undefined) {
		return printDocument(buildFormatted(options?.logoRaster ?? null), docOpts)
	}
	const logoUrl = resolveReceiptLogoUrl(outlet, options)
	if (!logoUrl) {
		return printDocument(buildFormatted(null), docOpts)
	}
	const maybeRaster = loadLogoRaster(logoUrl, paperWidth)
	if (!maybeRaster || typeof maybeRaster.then !== "function") {
		return printDocument(buildFormatted(maybeRaster || null), docOpts)
	}
	if (printInFlight) {
		const error = new Error(BUSY_MESSAGE)
		error.busy = true
		return Promise.reject(error)
	}
	// Reserve the busy lock across async logo decode so concurrent clicks still reject as busy.
	printInFlight = true
	return maybeRaster
		.catch(() => null)
		.then((raster) => {
			printInFlight = false
			return printDocument(buildFormatted(raster), docOpts)
		})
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
	const mode = options.rawbtMode === "websocket" ? "websocket" : "intent"
	if (mode === "websocket") {
		const url = normalizeWsUrl(options.rawbtWsUrl) || DEFAULT_RAWBT_WS_URL
		return printViaRawbtWebSocket(bytes, {
			url,
			timeoutMs: Number(options.wsTimeoutMs ?? RAWBT_WS_TIMEOUT_MS),
			createWebSocket: options.createWebSocket,
		})
	}

	const url = `rawbt:base64,${toBase64(bytes)}`
	if (typeof options.onRawbtIntent === "function") {
		options.onRawbtIntent(url)
		return Promise.resolve({ ok: true, adapter: "rawbt", mode: "intent", url })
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
	return Promise.resolve({ ok: true, adapter: "rawbt", mode: "intent", url })
}

function printViaRawbtWebSocket(bytes, { url, timeoutMs, createWebSocket }) {
	const WsCtor =
		typeof createWebSocket === "function"
			? createWebSocket
			: typeof globalThis.WebSocket === "function"
				? (targetUrl) => new globalThis.WebSocket(targetUrl)
				: null
	if (!WsCtor) {
		return Promise.reject(new Error("WebSocket tidak didukung di browser ini."))
	}
	return new Promise((resolve, reject) => {
		let settled = false
		let ws = null
		const fail = (message) => {
			if (settled) {
				return
			}
			settled = true
			try {
				ws?.close?.()
			} catch {
				// Ignore cleanup errors on failed socket.
			}
			reject(new Error(message))
		}
		const timer = setTimeout(
			() => fail("Server WebSocket RawBT tidak merespons."),
			timeoutMs,
		)
		try {
			ws = WsCtor(url)
		} catch (error) {
			clearTimeout(timer)
			fail(error?.message || "Server WebSocket RawBT tidak merespons.")
			return
		}
		ws.binaryType = "arraybuffer"
		ws.onerror = () => {
			clearTimeout(timer)
			fail("Server WebSocket RawBT tidak merespons.")
		}
		ws.onopen = () => {
			clearTimeout(timer)
			if (settled) {
				return
			}
			settled = true
			ws.send(bytes)
			const closeWhenDrained = () => {
				if ((ws.bufferedAmount || 0) > 0) {
					setTimeout(closeWhenDrained, 100)
					return
				}
				try {
					ws.close?.(1000, "Work complete")
				} catch {
					// Ignore close errors after payload sent.
				}
			}
			closeWhenDrained()
			resolve({ ok: true, adapter: "rawbt", mode: "websocket", url })
		}
	})
}

async function printViaNativePlugin(
	formatted,
	{ adapter, jobType, paperWidth, settings = {}, options = {} },
) {
	const bytes = ensureBytes(formatted?.escposBytes)

	if (adapter === "imin") {
		const iminPlugin = getCapacitorPlugin("IminPrinter")
		if (iminPlugin && typeof iminPlugin.submit === "function") {
			const payload = ensureEscPosInit(bytes)
			const width = paperWidth === "80mm" ? 80 : 58
			const startedAt = Date.now()
			const wait = options.wait || ((ms) => new Promise((resolve) => setTimeout(resolve, ms)))
			const result = await iminPlugin.submit({
				data: toBase64(payload),
				width,
			})
			if (options.waitForPaper && (result?.ok || result?.error?.postPrint)) {
				const remaining = estimatePrintWaitMs(payload) - (Date.now() - startedAt)
				if (remaining > 0) {
					await wait(remaining)
				}
			}
			assertNativePrintOk(result, "Gagal mencetak pada printer iMin.")
			return { ok: true, adapter, result }
		}
	}

	if (adapter === "android-bt") {
		const printerPlugin = getCapacitorPlugin("Printer")
		if (printerPlugin && typeof printerPlugin.write === "function") {
			const address = normalizeOptionalString(options.btAddress ?? settings.bt_address)
			if (!address) {
				throw new Error("Pilih atau isi alamat printer Bluetooth terlebih dahulu.")
			}
			await ensureBluetoothPermission(printerPlugin)
			const result = await printerPlugin.write({
				address,
				data: toBase64(bytes),
			})
			assertNativePrintOk(result, "Gagal mencetak ke printer Bluetooth.")
			return { ok: true, adapter, result }
		}
	}

	if (adapter === "android-usb") {
		const printerPlugin = getCapacitorPlugin("Printer")
		if (printerPlugin && typeof printerPlugin.writeUsb === "function") {
			const deviceId = parseOptionalNonNegativeInt(
				options.usbDeviceId ?? settings.usb_device_id,
			)
			const vendorId = parseOptionalNonNegativeInt(
				options.usbVendorId ?? settings.usb_vendor_id,
			)
			const productId = parseOptionalNonNegativeInt(
				options.usbProductId ?? settings.usb_product_id,
			)
			if (deviceId === null && (vendorId === null || productId === null)) {
				throw new Error("Pilih atau isi ID printer USB terlebih dahulu.")
			}
			const target = {}
			if (deviceId !== null) target.deviceId = deviceId
			if (vendorId !== null) target.vendorId = vendorId
			if (productId !== null) target.productId = productId
			await ensureUsbPermission(printerPlugin, target)
			const result = await printerPlugin.writeUsb({
				...target,
				data: toBase64(bytes),
			})
			assertNativePrintOk(result, "Gagal mencetak ke printer USB.")
			return { ok: true, adapter, result }
		}
	}

	const fallbackPlugin = getCapacitorPlugin("RopiPrinter")
	if (!fallbackPlugin) {
		throw new Error(
			`Adapter cetak ${adapter} hanya tersedia pada aplikasi Android ROPI POS 2.`,
		)
	}
	if (typeof fallbackPlugin.print !== "function") {
		throw new Error(`Plugin cetak Android tidak mendukung adapter ${adapter}.`)
	}
	const result = await fallbackPlugin.print({
		adapter,
		jobType,
		paperWidth,
		base64: toBase64(bytes),
		text: formatted?.text || "",
		html: formatted?.html || "",
	})
	return { ok: true, adapter, result }
}

function ensureEscPosInit(bytes) {
	if (bytes.length >= 2 && bytes[0] === 0x1b && bytes[1] === 0x40) {
		return bytes
	}
	const prefixed = new Uint8Array(bytes.length + 2)
	prefixed[0] = 0x1b
	prefixed[1] = 0x40
	prefixed.set(bytes, 2)
	return prefixed
}

async function ensureBluetoothPermission(printerPlugin) {
	if (typeof printerPlugin.hasPermission !== "function") {
		return
	}
	let permission = await printerPlugin.hasPermission()
	if (permission?.ok === false) {
		throw new Error(permission?.error?.message || "Izin Bluetooth tidak tersedia.")
	}
	if (!permission?.granted && typeof printerPlugin.requestPermission === "function") {
		permission = await printerPlugin.requestPermission()
		if (permission?.ok === false || !permission?.granted) {
			throw new Error(permission?.error?.message || "Izin Bluetooth ditolak.")
		}
	}
}

async function ensureUsbPermission(printerPlugin, target) {
	if (
		typeof printerPlugin.listUsbDevices !== "function" ||
		typeof printerPlugin.requestUsbPermission !== "function"
	) {
		return
	}
	const listed = await printerPlugin.listUsbDevices()
	if (listed?.ok === false || !Array.isArray(listed?.devices)) {
		return
	}
	const match =
		listed.devices.find(
			(dev) => target.deviceId !== undefined && dev?.deviceId === target.deviceId,
		) ||
		listed.devices.find(
			(dev) =>
				target.vendorId !== undefined &&
				target.productId !== undefined &&
				dev?.vendorId === target.vendorId &&
				dev?.productId === target.productId,
		)
	if (!match || match.hasPermission) {
		return
	}
	const perm = await printerPlugin.requestUsbPermission({
		deviceId: match.deviceId,
		vendorId: match.vendorId,
		productId: match.productId,
	})
	assertNativePrintOk(perm, "Izin USB ditolak.")
}

function assertNativePrintOk(result, fallbackMessage) {
	if (result?.ok === false) {
		const error = new Error(result?.error?.message || fallbackMessage)
		if (result?.outcome) {
			error.outcome = result.outcome
		}
		if (result?.error?.postPrint !== undefined) {
			error.postPrint = Boolean(result.error.postPrint)
		}
		throw error
	}
}
