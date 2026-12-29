import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { createMemoryHistory } from "vue-router"
import NativeAutoUpdater from "@/components/settings/NativeAutoUpdater.vue"
import PrinterSettingsSection from "@/components/settings/PrinterSettingsSection.vue"
import LoginPage from "@/pages/LoginPage.vue"
import MoreSettingsPage from "@/pages/MoreSettingsPage.vue"
import { createAppRouter } from "@/router"
import { useAuthStore } from "@/stores/auth"
import { useCartStore } from "@/stores/cart"
import { resetCachedServerOrigin } from "@/utils/native/nativeApp"
import {
	DEVICE_SETTINGS_KEY,
	estimatePrintWaitMs,
	getDevicePrintSettings,
	printCustomerReceipt,
	printDocument,
	printKitchenSlip,
	printTestSlip,
	probeIminPrinter,
	reserveAutomaticPrint,
	resolveRolePrinter,
} from "@/utils/print/printService"

function jsonResponse(body, status = 200) {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json" },
	})
}

function seedAuth(roleLevel = "POS 2 Cashier", overrides = {}) {
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: "kasir@example.com",
			full_name: "Kasir Uji",
			role_level: roleLevel,
			all_outlets: roleLevel === "POS 2 Admin",
			is_global_admin: roleLevel === "POS 2 Admin",
			allow_desk_access: roleLevel !== "POS 2 Cashier",
			...overrides.user,
		},
		branding: { app_name: "ROPI POS 2", app_logo: null },
		outlets: [{ name: "OUT-1", outlet_name: "Outlet Franchise 1" }],
		active_outlet: {
			name: "OUT-1",
			outlet_name: "Outlet Franchise 1",
			receipt_paper_width: "58mm",
		},
		active_shift: null,
		csrf_token: "csrf-android-test",
	})
	return auth
}

describe("Android pos_next parity: login server URL, router boot, and MoreSettingsPage", () => {
	const originalCapacitor = window.Capacitor

	beforeEach(() => {
		setActivePinia(createPinia())
		localStorage.clear()
		resetCachedServerOrigin()
		delete window.__pos2DiagnosticOrigin
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		window.Capacitor = originalCapacitor
		localStorage.clear()
		resetCachedServerOrigin()
		delete window.__pos2DiagnosticOrigin
		vi.unstubAllGlobals()
	})

	test("native first launch without saved origin redirects straight to Login without contextError", async () => {
		const getOrigin = vi.fn(async () => ({ origin: "" }))
		const request = vi.fn()
		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: { FrappeConnection: { getOrigin, request } },
		}

		const router = createAppRouter(createMemoryHistory())
		await router.push("/")
		await router.isReady()

		const auth = useAuthStore()
		expect(router.currentRoute.value.name).toBe("Login")
		expect(auth.contextError).toBeNull()
		expect(request).not.toHaveBeenCalled()
	})

	test("LoginPage validates and persists native Server URL via setOrigin before login, and logout clears native session", async () => {
		const getOrigin = vi.fn(async () => ({ origin: "https://old.example.id" }))
		const setOrigin = vi.fn(async ({ origin }) => ({ origin }))
		const clearSession = vi.fn(async () => ({}))
		const request = vi.fn(async (req) => {
			if (req.path.includes("get_branding")) {
				return {
					status: 200,
					contentType: "application/json",
					encoding: "utf8",
					body: JSON.stringify({ message: { app_name: "ROPI POS 2", app_logo: null } }),
				}
			}
			if (req.path.includes("api.auth.login")) {
				return {
					status: 200,
					contentType: "application/json",
					encoding: "utf8",
					body: JSON.stringify({
						message: { user: "kasir@example.com", csrf_token: "csrf-new" },
					}),
				}
			}
			if (req.path.includes("api.auth.get_context")) {
				return {
					status: 200,
					contentType: "application/json",
					encoding: "utf8",
					body: JSON.stringify({
						message: {
							user: { name: "kasir@example.com", role_level: "POS 2 Cashier" },
							branding: { app_name: "ROPI POS 2", app_logo: null },
							outlets: [{ name: "OUT-1", outlet_name: "Outlet 1" }],
							active_outlet: { name: "OUT-1", outlet_name: "Outlet 1" },
							csrf_token: "csrf-ctx",
						},
					}),
				}
			}
			if (req.path.includes("api.auth.logout")) {
				return {
					status: 200,
					contentType: "application/json",
					encoding: "utf8",
					body: JSON.stringify({ message: { ok: true } }),
				}
			}
			return { status: 404, contentType: "application/json", encoding: "utf8", body: "{}" }
		})

		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: {
				FrappeConnection: { getOrigin, setOrigin, clearSession, request },
			},
		}

		const router = createAppRouter(createMemoryHistory())
		await router.push("/login")
		await router.isReady()

		const wrapper = mount(LoginPage, { global: { plugins: [router] } })
		await flushPromises()

		const serverInput = wrapper.find("[data-login-server]")
		expect(serverInput.exists()).toBe(true)
		expect(serverInput.element.value).toBe("old.example.id")

		await serverInput.setValue("bad host/path")
		await wrapper.find("#login-username").setValue("kasir@example.com")
		await wrapper.find("#login-password").setValue("rahasia")
		await wrapper.find("form").trigger("submit.prevent")
		await flushPromises()
		expect(wrapper.text()).toMatch(/alamat server yang valid/i)
		expect(setOrigin).not.toHaveBeenCalled()

		await serverInput.setValue("pos2.ropi.id")
		await wrapper.find("form").trigger("submit.prevent")
		await vi.waitFor(() => {
			expect(router.currentRoute.value.path).toBe("/")
		})
		await flushPromises()

		expect(setOrigin).toHaveBeenCalledWith({ origin: "https://pos2.ropi.id" })

		const auth = useAuthStore()
		await auth.logout()
		expect(clearSession).toHaveBeenCalledTimes(1)
	})

	test("MoreSettingsPage hides web-only Frappe Desk card inside native Android app", async () => {
		seedAuth("POS 2 Admin")
		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: {},
		}
		const router = createAppRouter(createMemoryHistory())
		await router.push("/more")
		await router.isReady()

		const wrapper = mount(MoreSettingsPage, { global: { plugins: [router] } })
		await flushPromises()
		expect(wrapper.find("[data-desk-admin-card]").exists()).toBe(false)
	})
})

describe("NativeAutoUpdater.vue automatic background OTA + non-blocking APK updates", () => {
	const originalCapacitor = window.Capacitor

	beforeEach(() => {
		setActivePinia(createPinia())
		localStorage.clear()
		resetCachedServerOrigin()
		window.__pos2DiagnosticOrigin = "https://pos2.ropi.id"
		globalThis.__ropiPos2DialogStack = []
	})

	afterEach(() => {
		window.Capacitor = originalCapacitor
		localStorage.clear()
		resetCachedServerOrigin()
		delete window.__pos2DiagnosticOrigin
		globalThis.__ropiPos2DialogStack = []
		vi.useRealTimers()
	})

	test("defers staged OTA apply while cart has items and applies automatically once idle", async () => {
		seedAuth("POS 2 Cashier")
		const cart = useCartStore()
		cart.items = [{ product: "P-1", name: "Roti", qty: 1, unit_price: 12000 }]

		const checkAndStage = vi.fn(async () => ({
			status: "ready",
			bundleId: "abcdef0123456789",
			sizeBytes: 200000,
		}))
		const applyNow = vi.fn(async () => ({ applied: true }))
		const checkApk = vi.fn(async () => ({ installedVersionCode: 1, update: null }))
		const getOrigin = vi.fn(async () => ({ origin: "https://pos2.ropi.id" }))

		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: {
				FrappeConnection: { getOrigin, addListener: vi.fn(async () => ({ remove: vi.fn() })) },
				WebBundleUpdater: { checkAndStage, applyNow },
				ApkUpdater: { check: checkApk },
			},
		}

		const router = createAppRouter(createMemoryHistory())
		await router.push("/")
		await router.isReady()

		const wrapper = mount(NativeAutoUpdater, {
			global: { plugins: [router], stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(checkAndStage).toHaveBeenCalledTimes(1)
		expect(applyNow).not.toHaveBeenCalled()

		// Emptying the cart triggers idle auto-apply.
		cart.items = []
		await flushPromises()
		expect(applyNow).toHaveBeenCalledTimes(1)

		wrapper.unmount()
	})

	test("offers non-blocking APK update dialog, handles permission-required, and supports 24h snooze", async () => {
		seedAuth("POS 2 Cashier")
		const checkApk = vi.fn(async () => ({
			installedVersionCode: 1,
			update: {
				versionName: "1.2.0",
				versionCode: 2,
				sizeBytes: 3 * 1024 * 1024,
				notes: "Dukungan printer baru",
			},
		}))
		const downloadAndInstall = vi.fn(async () => ({ status: "permission-required" }))
		const openInstallPermissionSettings = vi.fn(async () => ({}))
		const getOrigin = vi.fn(async () => ({ origin: "https://pos2.ropi.id" }))

		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: {
				FrappeConnection: { getOrigin },
				ApkUpdater: { check: checkApk, downloadAndInstall, openInstallPermissionSettings },
			},
		}

		const router = createAppRouter(createMemoryHistory())
		await router.push("/")
		await router.isReady()

		const wrapper = mount(NativeAutoUpdater, {
			global: { plugins: [router], stubs: { Teleport: true } },
		})
		await flushPromises()

		expect(wrapper.find("[data-apk-update-dialog]").text()).toContain("1.2.0")
		expect(wrapper.text()).toContain("Dukungan printer baru")

		await wrapper.find("[data-apk-update-install]").trigger("click")
		await flushPromises()
		expect(downloadAndInstall).toHaveBeenCalledTimes(1)
		expect(wrapper.find("[data-apk-update-install]").text()).toContain("Buka Pengaturan Android")

		await wrapper.find("[data-apk-update-install]").trigger("click")
		await flushPromises()
		expect(openInstallPermissionSettings).toHaveBeenCalledTimes(1)

		await wrapper.find("[data-apk-update-snooze]").trigger("click")
		await flushPromises()
		expect(wrapper.find("[data-apk-update-dialog]").exists()).toBe(false)
		expect(localStorage.getItem("ropi-pos-2-apk-update:https://pos2.ropi.id:2")).toBeTruthy()

		wrapper.unmount()
	})
})

describe("Android-first & Web dual-role printing engine and PrinterSettingsSection", () => {
	const originalCapacitor = window.Capacitor

	beforeEach(() => {
		setActivePinia(createPinia())
		localStorage.clear()
		resetCachedServerOrigin()
		window.__pos2DiagnosticOrigin = "https://pos2.ropi.id"
	})

	afterEach(() => {
		window.Capacitor = originalCapacitor
		localStorage.clear()
		resetCachedServerOrigin()
		delete window.__pos2DiagnosticOrigin
		vi.restoreAllMocks()
	})

	test("defaults to android-bt on Android native and browser on Web", () => {
		window.Capacitor = undefined
		expect(getDevicePrintSettings().adapter).toBe("browser")

		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: {},
		}
		expect(getDevicePrintSettings().adapter).toBe("android-bt")
	})

	test("routes receipt and kitchen slip to separate physical printers and auto-requests USB permission", async () => {
		const hasPermission = vi.fn(async () => ({ ok: true, granted: true }))
		const write = vi.fn(async () => ({ ok: true }))
		const listUsbDevices = vi.fn(async () => ({
			ok: true,
			devices: [{ deviceId: 9, vendorId: 1208, productId: 514, hasPermission: false }],
		}))
		const requestUsbPermission = vi.fn(async () => ({ ok: true }))
		const writeUsb = vi.fn(async () => ({ ok: true }))

		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: {
				Printer: {
					hasPermission,
					write,
					listUsbDevices,
					requestUsbPermission,
					writeUsb,
				},
			},
		}

		localStorage.setItem(
			DEVICE_SETTINGS_KEY,
			JSON.stringify({
				adapter: "android-bt",
				paper_width: "58mm",
				bt_address: "AA:BB:CC:DD:EE:FF",
				kitchen_same_as_receipt: false,
				kitchen_printer: {
					adapter: "android-usb",
					paper_width: "80mm",
					usb_device_id: 9,
					usb_vendor_id: 1208,
					usb_product_id: 514,
				},
			}),
		)

		const settings = getDevicePrintSettings()
		expect(resolveRolePrinter(settings, "receipt").adapter).toBe("android-bt")
		expect(resolveRolePrinter(settings, "kitchen")).toMatchObject({
			adapter: "android-usb",
			paper_width: "80mm",
			usb_device_id: 9,
		})

		const order = {
			name: "ORD-1",
			order_no: "OUT-1-001",
			items: [{ item_name_snapshot: "Roti Butter", qty: 2, unit_price: 12000, line_total: 24000 }],
			subtotal: 24000,
			grand_total: 24000,
			payment_method_name: "Tunai",
			payment_category: "Tunai",
		}
		await printCustomerReceipt(order, { outlet_name: "Outlet 1" })
		expect(write).toHaveBeenCalledWith(expect.objectContaining({ address: "AA:BB:CC:DD:EE:FF" }))

		await printKitchenSlip(order, { outlet_name: "Outlet 1" })
		expect(listUsbDevices).toHaveBeenCalledTimes(1)
		expect(requestUsbPermission).toHaveBeenCalledWith({
			deviceId: 9,
			vendorId: 1208,
			productId: 514,
		})
		expect(writeUsb).toHaveBeenCalledWith(expect.objectContaining({ deviceId: 9 }))
	})

	test("enforces print busy mutex, iMin automatic deduplication, paper wait estimate, and RawBT WebSocket", async () => {
		expect(estimatePrintWaitMs(new Uint8Array([65, 10, 66]))).toBe(1200)
		expect(estimatePrintWaitMs(new Uint8Array(300).fill(10))).toBe(12000)

		expect(reserveAutomaticPrint("order_receipt", "ORD-99", true)).toBe(true)
		expect(reserveAutomaticPrint("order_receipt", "ORD-99", true)).toBe(false)

		// Concurrent print mutex.
		let releaseFirst
		const slowSubmit = vi.fn(
			() =>
				new Promise((resolve) => {
					releaseFirst = () => resolve({ ok: true, outcome: "confirmed_success" })
				}),
		)
		const probe = vi.fn(async () => ({ ok: true, model: "I23M01", sdkVersion: "2.0.0" }))
		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: { IminPrinter: { submit: slowSubmit, probe } },
		}

		expect(await probeIminPrinter()).toMatchObject({ ok: true, model: "I23M01" })

		const first = printTestSlip("receipt", { outlet_name: "Outlet 1" }, { adapter: "imin" })
		await expect(
			printTestSlip("kitchen", { outlet_name: "Outlet 1" }, { adapter: "imin" }),
		).rejects.toMatchObject({ busy: true })
		releaseFirst()
		await expect(first).resolves.toMatchObject({ ok: true, adapter: "imin" })

		// RawBT WebSocket transport.
		const sentPayloads = []
		const closeSpy = vi.fn()
		const fakeWsFactory = () => {
			const socket = {
				binaryType: "",
				bufferedAmount: 0,
				send: (data) => sentPayloads.push(data),
				close: closeSpy,
			}
			setTimeout(() => socket.onopen?.(), 0)
			return socket
		}
		const wsRes = await printDocument(
			{ escposBytes: new Uint8Array([0x1b, 0x40, 0x41]), text: "A", html: "" },
			{
				adapter: "rawbt",
				rawbtMode: "websocket",
				rawbtWsUrl: "ws://127.0.0.1:40213/",
				createWebSocket: fakeWsFactory,
			},
		)
		expect(wsRes).toMatchObject({ ok: true, adapter: "rawbt", mode: "websocket" })
		expect(sentPayloads).toHaveLength(1)
		expect(closeSpy).toHaveBeenCalledTimes(1)
	})

	test("PrinterSettingsSection auto-saves without Save button, removes technical jargon, and handles USB auto-permission", async () => {
		seedAuth("POS 2 Cashier")

		// Web mode: clean 3-pill toggle (Browser / Web Bluetooth / RawBT), no runtime pill, no Save button, no raw adapter select.
		window.Capacitor = undefined
		const webWrapper = mount(PrinterSettingsSection)
		await flushPromises()
		expect(webWrapper.find("[data-printer-runtime]").exists()).toBe(false)
		expect(webWrapper.find("[data-save-device]").exists()).toBe(false)
		expect(webWrapper.find("[data-device-adapter]").exists()).toBe(false)
		expect(webWrapper.find('[data-printer-transport="receipt-imin"]').exists()).toBe(false)
		expect(webWrapper.find('[data-printer-transport="receipt-browser"]').exists()).toBe(true)
		expect(webWrapper.find('[data-printer-transport="receipt-web-bluetooth"]').exists()).toBe(true)
		expect(webWrapper.find('[data-printer-transport="receipt-rawbt"]').exists()).toBe(true)
		expect(webWrapper.find("[data-auto-saved-note]").text()).toContain("Perubahan tersimpan otomatis")
		// Initial hydration must not write to localStorage unnecessarily.
		expect(localStorage.getItem(DEVICE_SETTINGS_KEY)).toBeNull()

		// Changing transport, paper width, and toggles immediately auto-saves without clicking Save.
		await webWrapper.find('[data-printer-transport="receipt-web-bluetooth"]').trigger("click")
		await webWrapper.find("[data-device-paper]").setValue("80mm")
		await webWrapper.find("[data-device-auto-receipt]").setValue(true)
		await webWrapper.find("[data-device-auto-kitchen]").setValue(true)
		await webWrapper.find("[data-device-auto-return]").setValue(true)
		await flushPromises()

		expect(webWrapper.find("[data-device-print-delay]").exists()).toBe(true)
		expect(JSON.parse(localStorage.getItem(DEVICE_SETTINGS_KEY))).toEqual({
			adapter: "web-bluetooth",
			paper_width: "80mm",
			auto_print_receipt: true,
			auto_print_kitchen_slip: true,
			show_queue_on_slip: true,
			auto_print_return: true,
		})
		webWrapper.unmount()

		// Android native mode: Bluetooth / USB OTG / iMin Bawaan pills, no raw MAC/USB ID inputs, auto USB permission on pick.
		localStorage.clear()
		const probe = vi.fn(async () => ({ ok: true, model: "D1", sdkVersion: "1.3.2" }))
		const submit = vi.fn(async () => ({ ok: true, outcome: "confirmed_success" }))
		const listUsbDevices = vi.fn(async () => ({
			ok: true,
			devices: [
				{ name: "Epson TM-T82", deviceId: 12, vendorId: 1208, productId: 514, hasPermission: false },
			],
		}))
		const requestUsbPermission = vi
			.fn()
			.mockResolvedValueOnce({ ok: false, error: { message: "Izin USB ditolak pengguna." } })
			.mockResolvedValueOnce({ ok: true })
		const writeUsb = vi.fn(async () => ({ ok: true }))

		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: {
				IminPrinter: { probe, submit },
				Printer: { listUsbDevices, requestUsbPermission, writeUsb },
			},
		}

		const nativeWrapper = mount(PrinterSettingsSection)
		await flushPromises()
		expect(nativeWrapper.find("[data-printer-runtime]").exists()).toBe(false)
		expect(nativeWrapper.find("[data-device-bt-address]").exists()).toBe(false)
		expect(nativeWrapper.find("[data-request-usb-permission]").exists()).toBe(false)
		expect(nativeWrapper.find("[data-device-usb-manual]").exists()).toBe(false)
		expect(nativeWrapper.find('[data-printer-transport="receipt-android-bt"]').attributes("aria-pressed")).toBe("true")
		expect(localStorage.getItem(DEVICE_SETTINGS_KEY)).toBeNull()

		// USB OTG: denied permission emits error and does NOT save the printer.
		await nativeWrapper.find('[data-printer-transport="receipt-android-usb"]').trigger("click")
		await nativeWrapper.find("[data-scan-usb-printers]").trigger("click")
		await flushPromises()
		await nativeWrapper.find('[data-select-usb="12"]').trigger("click")
		await flushPromises()
		expect(requestUsbPermission).toHaveBeenCalledTimes(1)
		expect(requestUsbPermission).toHaveBeenCalledWith({
			deviceId: 12,
			vendorId: 1208,
			productId: 514,
		})
		expect(nativeWrapper.emitted("notice")?.at(-1)?.[0]).toMatchObject({
			type: "error",
			message: "Izin USB ditolak pengguna.",
		})
		expect(nativeWrapper.find('[data-selected-printer="receipt"]').exists()).toBe(false)

		// USB OTG: granted permission saves chosen printer automatically and shows selected row with clear button.
		await nativeWrapper.find('[data-select-usb="12"]').trigger("click")
		await flushPromises()
		expect(requestUsbPermission).toHaveBeenCalledTimes(2)
		expect(nativeWrapper.find('[data-selected-printer="receipt"]').text()).toContain("Epson TM-T82")
		expect(JSON.parse(localStorage.getItem(DEVICE_SETTINGS_KEY))).toMatchObject({
			adapter: "android-usb",
			usb_device_id: 12,
			usb_vendor_id: 1208,
			usb_product_id: 514,
			usb_name: "Epson TM-T82",
		})

		// Cash drawer section is removed (outlets do not use automatic cash drawers).
		expect(nativeWrapper.find("[data-printer-drawer-section]").exists()).toBe(false)
		expect(nativeWrapper.find("[data-device-auto-drawer]").exists()).toBe(false)
		expect(nativeWrapper.find("[data-open-drawer-btn]").exists()).toBe(false)

		// Clearing selected USB printer immediately auto-saves cleared state.
		await nativeWrapper.find('[data-clear-printer="receipt"]').trigger("click")
		await flushPromises()
		expect(nativeWrapper.find('[data-selected-printer="receipt"]').exists()).toBe(false)
		expect(JSON.parse(localStorage.getItem(DEVICE_SETTINGS_KEY)).usb_device_id).toBeUndefined()

		// iMin Bawaan: clean status without SDK version jargon, inline Test Cetak, and separate Kitchen printer via checkbox.
		await nativeWrapper.find('[data-printer-transport="receipt-imin"]').trigger("click")
		await nativeWrapper.find('[data-imin-probe="receipt"]').trigger("click")
		await flushPromises()
		expect(probe).toHaveBeenCalledTimes(1)
		expect(nativeWrapper.find("[data-imin-probe-status]").text()).toContain("D1")
		expect(nativeWrapper.find("[data-imin-probe-status]").text()).not.toMatch(/SDK/i)

		await nativeWrapper.find('[data-test-print-btn="receipt"]').trigger("click")
		await flushPromises()
		expect(submit).toHaveBeenCalledTimes(1)

		await nativeWrapper.find("[data-kitchen-same-toggle]").setValue(false)
		await nativeWrapper.find('[data-printer-transport="kitchen-imin"]').trigger("click")
		await nativeWrapper.find("[data-kitchen-paper]").setValue("80mm")
		await flushPromises()
		expect(JSON.parse(localStorage.getItem(DEVICE_SETTINGS_KEY))).toMatchObject({
			adapter: "imin",
			kitchen_same_as_receipt: false,
			kitchen_printer: { adapter: "imin", paper_width: "80mm" },
		})
		nativeWrapper.unmount()
	})
})
