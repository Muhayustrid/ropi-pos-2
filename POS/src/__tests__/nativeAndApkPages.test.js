import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { createMemoryHistory, createRouter } from "vue-router"
import App from "@/App.vue"
import UpdateRequiredGate from "@/components/ui/UpdateRequiredGate.vue"
import SettingsPage from "@/pages/SettingsPage.vue"
import { callGetMethod, callMethod, downloadMethodFile, uploadFile } from "@/api/client"
import { useAuthStore } from "@/stores/auth"
import {
	applyOtaUpdateNow,
	checkAndStageOtaUpdate,
	checkNativeApkUpdate,
	downloadAndInstallApk,
	getCapacitorPlugin,
	getInstalledApkInfo,
	getOtaStatus,
	installNativeBackHandler,
	isNativeAndroid,
	openInstallPermissionSettings,
	resetOtaToBuiltIn,
} from "@/utils/native/nativeApp"
import {
	DEVICE_SETTINGS_KEY,
	getDevicePrintSettings,
	printDocument,
} from "@/utils/print/printService"

function jsonResponse(body, status = 200) {
	return {
		ok: status >= 200 && status < 300,
		status,
		statusText: status === 200 ? "OK" : "Error",
		headers: new Headers({ "Content-Type": "application/json" }),
		json: async () => body,
		text: async () => JSON.stringify(body),
	}
}

function parseMethodFromUrl(url) {
	const clean = String(url).split("?")[0]
	const marker = "/api/method/"
	const idx = clean.indexOf(marker)
	return idx === -1 ? clean : clean.slice(idx + marker.length)
}

function decodeBase64Bytes(b64) {
	const bin = atob(b64)
	const out = new Uint8Array(bin.length)
	for (let i = 0; i < bin.length; i += 1) {
		out[i] = bin.charCodeAt(i)
	}
	return out
}

function decodeBase64Text(b64) {
	return new TextDecoder("utf-8").decode(decodeBase64Bytes(b64))
}

function encodeBase64Bytes(bytes) {
	let bin = ""
	for (let i = 0; i < bytes.length; i += 1) {
		bin += String.fromCharCode(bytes[i])
	}
	return btoa(bin)
}

function seedAdminAuth(overrides = {}) {
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: "Administrator",
			full_name: "Admin Utama",
			role_level: "POS 2 Admin",
			all_outlets: true,
			is_global_admin: true,
			...overrides.user,
		},
		branding: {
			app_name: "ROPI POS 2",
			app_logo: null,
			...overrides.branding,
		},
		...(overrides.minSupportedApk !== undefined
			? { settings: { min_supported_apk_version_code: overrides.minSupportedApk } }
			: {}),
		outlets: [{ name: "OUT-JKT", outlet_name: "Outlet Jakarta" }],
		active_outlet: { name: "OUT-JKT", outlet_name: "Outlet Jakarta" },
		active_shift: null,
		csrf_token: "csrf-test-token",
	})
	return auth
}

function makeTestRouter(initialPath = "/settings") {
	const Dummy = { template: "<div data-dummy-page>ok</div>" }
	const router = createRouter({
		history: createMemoryHistory(),
		routes: [
			{ path: "/login", name: "Login", component: Dummy },
			{ path: "/", name: "Cashier", component: Dummy },
			{ path: "/settings", name: "Settings", component: Dummy },
			{ path: "/transactions", name: "Transactions", component: Dummy },
		],
	})
	return router.push(initialPath).then(() => router)
}

describe("nativeApp.js", () => {
	const originalCapacitor = window.Capacitor

	afterEach(() => {
		window.Capacitor = originalCapacitor
		delete window.__pos2Back
		window.history.replaceState({}, "", "/")
	})

	test("detects native Android shell and resolves Capacitor plugins cleanly", () => {
		window.Capacitor = undefined
		expect(isNativeAndroid()).toBe(false)
		expect(getCapacitorPlugin("ApkUpdater")).toBeNull()

		window.Capacitor = {
			getPlatform: () => "web",
			isNativePlatform: () => false,
			Plugins: { ApkUpdater: { getInfo: vi.fn() } },
		}
		expect(isNativeAndroid()).toBe(false)
		expect(getCapacitorPlugin("ApkUpdater")).toBeNull()

		window.Capacitor = {
			getPlatform: () => "ios",
			isNativePlatform: () => true,
			Plugins: { ApkUpdater: { getInfo: vi.fn() } },
		}
		expect(isNativeAndroid()).toBe(false)

		const updater = { getInfo: vi.fn(async () => ({ versionCode: 3 })) }
		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			isPluginAvailable: (name) => name === "ApkUpdater",
			Plugins: { ApkUpdater: updater },
		}
		expect(isNativeAndroid()).toBe(true)
		expect(getCapacitorPlugin("ApkUpdater")).toBe(updater)
		expect(getCapacitorPlugin("Missing")).toBeNull()
	})

	test("wraps ApkUpdater and WebBundleUpdater methods and throws when unavailable", async () => {
		window.Capacitor = undefined
		await expect(getInstalledApkInfo()).rejects.toThrow(/Android ROPI POS 2/)
		await expect(getOtaStatus()).rejects.toThrow(/Android ROPI POS 2/)

		const apkPlugin = {
			getInfo: vi.fn(async () => ({ versionName: "1.2.0", versionCode: 12, canInstall: true })),
			check: vi.fn(async () => ({ installedVersionCode: 12, update: null })),
			downloadAndInstall: vi.fn(async () => ({ status: "installer-opened" })),
			openInstallPermissionSettings: vi.fn(async () => ({})),
		}
		const otaPlugin = {
			getStatus: vi.fn(async () => ({ activeBundleId: "abc", pendingBundleId: "", isUsingOta: true })),
			checkAndStage: vi.fn(async () => ({ status: "up-to-date" })),
			applyNow: vi.fn(async () => ({ applied: true })),
			resetToBuiltIn: vi.fn(async () => ({ reset: true })),
		}
		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: {
				ApkUpdater: apkPlugin,
				WebBundleUpdater: otaPlugin,
			},
		}

		expect(await getInstalledApkInfo()).toMatchObject({ versionCode: 12 })
		expect(await checkNativeApkUpdate()).toMatchObject({ installedVersionCode: 12 })
		expect(await downloadAndInstallApk()).toEqual({ status: "installer-opened" })
		await openInstallPermissionSettings()
		expect(apkPlugin.openInstallPermissionSettings).toHaveBeenCalledTimes(1)

		expect(await getOtaStatus()).toMatchObject({ isUsingOta: true })
		expect(await checkAndStageOtaUpdate()).toEqual({ status: "up-to-date" })
		expect(await applyOtaUpdateNow()).toEqual({ applied: true })
		expect(await resetOtaToBuiltIn()).toEqual({ reset: true })
	})

	test("installNativeBackHandler handles home, login, router.back, replace, and cleanup", async () => {
		const router = await makeTestRouter("/")
		const dispose = installNativeBackHandler(router)
		expect(window.__pos2Back()).toBe("home")

		await router.push("/login")
		expect(window.__pos2Back()).toBe("home")

		const replaceSpy = vi.spyOn(router, "replace").mockResolvedValue()
		const backSpy = vi.spyOn(router, "back").mockImplementation(() => {})

		await router.push("/settings")
		window.history.replaceState({ back: null }, "", "/settings")
		expect(window.__pos2Back()).toBe("back")
		expect(replaceSpy).toHaveBeenCalledWith("/")

		window.history.replaceState({ back: "/transactions" }, "", "/settings")
		expect(window.__pos2Back()).toBe("back")
		expect(backSpy).toHaveBeenCalledTimes(1)

		dispose()
		expect(window.__pos2Back).toBeUndefined()
	})
})

describe("api/client.js native FrappeConnection transport", () => {
	const originalCapacitor = window.Capacitor
	const fetchMock = vi.fn()

	beforeEach(() => {
		fetchMock.mockReset()
		vi.stubGlobal("fetch", fetchMock)
		window.boot = { csrf_token: "csrf-native" }
	})

	afterEach(() => {
		window.Capacitor = originalCapacitor
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("keeps browser fetch untouched when FrappeConnection is absent", async () => {
		window.Capacitor = undefined
		fetchMock.mockResolvedValue(jsonResponse({ message: { ok: true } }))

		const res = await callMethod("ropi_pos_2.api.auth.get_branding")
		expect(res).toEqual({ ok: true })
		expect(fetchMock).toHaveBeenCalledTimes(1)
	})

	test("routes callGetMethod via GET without CSRF header on browser and native transport", async () => {
		window.Capacitor = undefined
		fetchMock.mockResolvedValue(jsonResponse({ message: { app_name: "ROPI GET" } }))

		const webRes = await callGetMethod("ropi_pos_2.api.auth.get_context", { outlet: "OUT-JKT" })
		expect(webRes).toEqual({ app_name: "ROPI GET" })
		expect(fetchMock).toHaveBeenCalledWith(
			"/api/method/ropi_pos_2.api.auth.get_context?outlet=OUT-JKT",
			expect.objectContaining({
				method: "GET",
				credentials: "same-origin",
				headers: { Accept: "application/json" },
			}),
		)

		const request = vi.fn(async () => ({
			status: 200,
			contentType: "application/json",
			encoding: "utf8",
			body: JSON.stringify({ message: { app_name: "ROPI Native GET" } }),
		}))
		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: { FrappeConnection: { request } },
		}

		const nativeRes = await callGetMethod("ropi_pos_2.api.auth.get_branding")
		expect(nativeRes).toEqual({ app_name: "ROPI Native GET" })
		expect(request).toHaveBeenCalledWith({
			path: "/api/method/ropi_pos_2.api.auth.get_branding",
			method: "GET",
			headers: { Accept: "application/json" },
		})
	})

	test("routes callMethod, uploadFile, and downloadMethodFile through FrappeConnection", async () => {
		const request = vi.fn(async (req) => {
			if (req.path === "/api/method/ropi_pos_2.api.updates.list_apk_releases") {
				return {
					status: 200,
					contentType: "application/json",
					encoding: "utf8",
					body: JSON.stringify({ message: [{ name: "APK-1" }] }),
				}
			}
			if (req.path === "/api/method/ropi_pos_2.api.updates.upload_apk_release") {
				return {
					status: 200,
					contentType: "application/json",
					encoding: "utf8",
					body: JSON.stringify({ message: { name: "APK-2" } }),
				}
			}
			if (req.path.startsWith("/api/method/ropi_pos_2.api.updates.download_apk")) {
				return {
					status: 200,
					contentType: "application/vnd.android.package-archive",
					contentDisposition: 'attachment; filename="ropi-pos-2-7.apk"',
					body: encodeBase64Bytes(new Uint8Array([0x50, 0x4b, 0x03, 0x04])),
				}
			}
			return {
				status: 400,
				contentType: "application/json",
				encoding: "utf8",
				body: JSON.stringify({ message: "Permintaan ditolak." }),
			}
		})

		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: { FrappeConnection: { request } },
		}

		const list = await callMethod("ropi_pos_2.api.updates.list_apk_releases", { active: 1 })
		expect(list).toEqual([{ name: "APK-1" }])
		expect(fetchMock).not.toHaveBeenCalled()
		expect(request.mock.calls[0][0].method).toBe("POST")
		expect(request.mock.calls[0][0].headers["X-Frappe-CSRF-Token"]).toBe("csrf-native")
		expect(JSON.parse(decodeBase64Text(request.mock.calls[0][0].body))).toEqual({ active: 1 })

		const file = new File([new Uint8Array([0x50, 0x4b, 0x03, 0x04])], 'app"bad.apk', {
			type: "application/vnd.android.package-archive",
		})
		const uploaded = await uploadFile("ropi_pos_2.api.updates.upload_apk_release", file, {
			version_name: "1.2.0",
			version_code: "7",
		})
		expect(uploaded).toEqual({ name: "APK-2" })
		const uploadReq = request.mock.calls[1][0]
		expect(uploadReq.headers["Content-Type"]).toMatch(/^multipart\/form-data; boundary=/)
		const multipartText = decodeBase64Text(uploadReq.body)
		expect(multipartText).toContain('name="version_name"\r\n\r\n1.2.0')
		expect(multipartText).toContain('filename="app_bad.apk"')

		const origCreateObj = URL.createObjectURL
		const origRevokeObj = URL.revokeObjectURL
		URL.createObjectURL = vi.fn(() => "blob:apk-test")
		URL.revokeObjectURL = vi.fn()
		const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {})
		try {
			const downloaded = await downloadMethodFile(
				"ropi_pos_2.api.updates.download_apk",
				{ version_code: 7 },
				"fallback.apk",
			)
			expect(downloaded).toEqual({ filename: "ropi-pos-2-7.apk", size: 4 })
			expect(clickSpy).toHaveBeenCalledTimes(1)
		} finally {
			clickSpy.mockRestore()
			URL.createObjectURL = origCreateObj
			URL.revokeObjectURL = origRevokeObj
		}

		await expect(callMethod("ropi_pos_2.api.updates.fail")).rejects.toThrow("Permintaan ditolak.")
	})
})

describe("printService.js real native plugin dispatch", () => {
	const originalCapacitor = window.Capacitor

	beforeEach(() => {
		localStorage.clear()
	})

	afterEach(() => {
		window.Capacitor = originalCapacitor
		localStorage.clear()
	})

	test("reads optional BT and USB fields from DEVICE_SETTINGS_KEY", () => {
		localStorage.setItem(
			DEVICE_SETTINGS_KEY,
			JSON.stringify({
				adapter: "android-usb",
				paper_width: "80mm",
				bt_address: "AA:BB:CC:DD:EE:FF",
				bt_name: "Kasir BT",
				usb_device_id: 42,
				usb_vendor_id: 1208,
				usb_product_id: 514,
				usb_name: "USB Thermal",
			}),
		)
		expect(getDevicePrintSettings()).toEqual({
			adapter: "android-usb",
			paper_width: "80mm",
			auto_print_receipt: false,
			auto_print_kitchen_slip: false,
			show_queue_on_slip: true,
			bt_address: "AA:BB:CC:DD:EE:FF",
			bt_name: "Kasir BT",
			usb_device_id: 42,
			usb_vendor_id: 1208,
			usb_product_id: 514,
			usb_name: "USB Thermal",
		})
	})

	test("dispatches imin, android-bt, and android-usb to native Capacitor plugins", async () => {
		const submit = vi.fn(async () => ({ ok: true, outcome: "confirmed_success" }))
		const hasPermission = vi.fn(async () => ({ ok: true, granted: false }))
		const requestPermission = vi.fn(async () => ({ ok: true, granted: true }))
		const write = vi.fn(async () => ({ ok: true }))
		const writeUsb = vi.fn(async () => ({ ok: true }))

		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: {
				IminPrinter: { submit },
				Printer: { hasPermission, requestPermission, write, writeUsb },
			},
		}

		// IminPrinter auto-prepends ESC @ when missing.
		const rawDoc = { escposBytes: new Uint8Array([0x41, 0x42]), text: "AB", html: "" }
		await printDocument(rawDoc, { adapter: "imin", paperWidth: "58mm" })
		expect(submit).toHaveBeenCalledTimes(1)
		const sentImin = decodeBase64Bytes(submit.mock.calls[0][0].data)
		expect(Array.from(sentImin)).toEqual([0x1b, 0x40, 0x41, 0x42])
		expect(submit.mock.calls[0][0].width).toBe(58)

		submit.mockResolvedValueOnce({
			ok: false,
			outcome: "unknown_outcome",
			error: { message: "Cetak tidak pasti", postPrint: true },
		})
		await expect(printDocument(rawDoc, { adapter: "imin" })).rejects.toMatchObject({
			message: "Cetak tidak pasti",
			outcome: "unknown_outcome",
			postPrint: true,
		})

		// Bluetooth validates non-empty bt_address and requests permission if needed.
		await expect(printDocument(rawDoc, { adapter: "android-bt" })).rejects.toThrow(/Bluetooth/)
		localStorage.setItem(
			DEVICE_SETTINGS_KEY,
			JSON.stringify({ adapter: "android-bt", bt_address: "AA:BB:CC:DD:EE:FF" }),
		)
		await printDocument(rawDoc, { adapter: "android-bt" })
		expect(hasPermission).toHaveBeenCalledTimes(1)
		expect(requestPermission).toHaveBeenCalledTimes(1)
		expect(write).toHaveBeenCalledWith({
			address: "AA:BB:CC:DD:EE:FF",
			data: encodeBase64Bytes(rawDoc.escposBytes),
		})

		// USB validates IDs and dispatches writeUsb.
		localStorage.clear()
		await expect(printDocument(rawDoc, { adapter: "android-usb" })).rejects.toThrow(/USB/)
		localStorage.setItem(
			DEVICE_SETTINGS_KEY,
			JSON.stringify({
				adapter: "android-usb",
				usb_device_id: 9,
				usb_vendor_id: 1111,
				usb_product_id: 2222,
			}),
		)
		await printDocument(rawDoc, { adapter: "android-usb" })
		expect(writeUsb).toHaveBeenCalledWith({
			deviceId: 9,
			vendorId: 1111,
			productId: 2222,
			data: encodeBase64Bytes(rawDoc.escposBytes),
		})
	})
})

describe("UpdateRequiredGate.vue and App.vue native integration", () => {
	const originalCapacitor = window.Capacitor
	const fetchMock = vi.fn()

	beforeEach(() => {
		setActivePinia(createPinia())
		fetchMock.mockReset()
		vi.stubGlobal("fetch", fetchMock)
		delete document.documentElement.dataset.pos2Ready
		delete window.__pos2Back
	})

	afterEach(() => {
		window.Capacitor = originalCapacitor
		delete document.documentElement.dataset.pos2Ready
		delete window.__pos2Back
		vi.unstubAllGlobals()
	})

	test("UpdateRequiredGate checks updates, surfaces permission-required flow, and opens settings", async () => {
		const check = vi.fn(async () => ({
			installedVersionCode: 1,
			update: {
				versionName: "1.5.0",
				versionCode: 5,
				sizeBytes: 2 * 1024 * 1024,
				notes: "Perbaikan printer",
			},
		}))
		const downloadAndInstall = vi
			.fn()
			.mockResolvedValueOnce({ status: "permission-required" })
			.mockResolvedValueOnce({ status: "installer-opened" })
		const openInstallPermissionSettings = vi.fn(async () => ({}))

		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: {
				ApkUpdater: {
					check,
					downloadAndInstall,
					openInstallPermissionSettings,
				},
			},
		}

		const wrapper = mount(UpdateRequiredGate, {
			props: {
				installedVersionCode: 1,
				installedVersionName: "1.0.0",
				minSupportedVersionCode: 3,
				canInstall: true,
			},
		})

		expect(wrapper.find("[data-update-required-gate]").exists()).toBe(true)
		expect(wrapper.text()).toContain("v1.0.0")
		expect(wrapper.text()).toContain("Kode 3")
		expect(wrapper.find("[data-open-install-permission]").exists()).toBe(false)

		await wrapper.find("[data-check-install-update]").trigger("click")
		await flushPromises()
		expect(check).toHaveBeenCalledTimes(1)
		expect(downloadAndInstall).toHaveBeenCalledTimes(1)
		expect(wrapper.find("[data-update-gate-offer]").text()).toContain("v1.5.0 (5)")
		expect(wrapper.find("[data-update-gate-offer]").text()).toContain("Perbaikan printer")
		expect(wrapper.find("[data-open-install-permission]").exists()).toBe(true)

		await wrapper.find("[data-open-install-permission]").trigger("click")
		await flushPromises()
		expect(openInstallPermissionSettings).toHaveBeenCalledTimes(1)

		await wrapper.find("[data-check-install-update]").trigger("click")
		await flushPromises()
		expect(wrapper.text()).toMatch(/Penginstal sistem Android dibuka/i)
	})

	test("App.vue sets pos2Ready, installs __pos2Back, and blocks workspace with UpdateRequiredGate", async () => {
		const router = await makeTestRouter("/settings")
		seedAdminAuth({ minSupportedApk: 4 })

		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: {
				ApkUpdater: {
					getInfo: vi.fn(async () => ({ versionName: "1.0.0", versionCode: 2, canInstall: true })),
					check: vi.fn(),
					downloadAndInstall: vi.fn(),
					openInstallPermissionSettings: vi.fn(),
				},
			},
		}

		let checkedApkUpdate = false
		fetchMock.mockImplementation(async (url, options) => {
			if (parseMethodFromUrl(url) === "ropi_pos_2.api.updates.check_apk_update") {
				checkedApkUpdate = true
				expect(options?.method).toBe("GET")
				expect(options?.headers?.["X-Frappe-CSRF-Token"]).toBeUndefined()
				expect(
					Object.keys(options?.headers || {}).map((key) => key.toLowerCase()),
				).not.toContain("x-frappe-csrf-token")
				expect(String(url)).toContain("current_version_code=2")
				return jsonResponse({
					message: {
						min_supported_apk_version_code: 4,
						force_update: true,
						release: {
							name: "APK-4",
							version_name: "1.4.0",
							version_code: 4,
							size_bytes: 1024 * 1024,
							release_notes: "Wajib update",
						},
					},
				})
			}
			return jsonResponse({ message: {} })
		})

		const wrapper = mount(App, {
			global: {
				plugins: [router],
				stubs: { AppShell: { template: "<div data-app-shell><slot /></div>" } },
			},
		})
		await flushPromises()

		expect(checkedApkUpdate).toBe(true)
		expect(document.documentElement.dataset.pos2Ready).toBe("ready")
		expect(typeof window.__pos2Back).toBe("function")
		expect(wrapper.find("[data-update-required-gate]").exists()).toBe(true)
		expect(wrapper.find("[data-app-shell]").exists()).toBe(false)

		wrapper.unmount()
		expect(window.__pos2Back).toBeUndefined()
	})

	test("auth.loadBranding and loadContext use GET and App keeps pos2Ready=loading on contextError", async () => {
		const router = await makeTestRouter("/settings")
		const auth = seedAdminAuth({ minSupportedApk: 5 })
		expect(auth.settings.min_supported_apk_version_code).toBe(5)

		fetchMock.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.auth.get_branding") {
				expect(options?.method).toBe("GET")
				return jsonResponse({ message: { app_name: "ROPI Baru", app_logo: null } })
			}
			if (method === "ropi_pos_2.api.auth.get_context") {
				expect(options?.method).toBe("GET")
				expect(String(url)).toContain("outlet=OUT-JKT")
				return jsonResponse({
					message: {
						user: { name: "Administrator", role_level: "POS 2 Admin" },
						branding: { app_name: "ROPI Baru", app_logo: null },
						settings: { min_supported_apk_version_code: 5 },
						outlets: [{ name: "OUT-JKT", outlet_name: "Outlet Jakarta" }],
						active_outlet: { name: "OUT-JKT", outlet_name: "Outlet Jakarta" },
						csrf_token: "csrf-fresh",
					},
				})
			}
			throw new Error("Offline")
		})
		await auth.loadBranding()
		expect(auth.settings.app_name).toBe("ROPI Baru")
		expect(auth.settings.min_supported_apk_version_code).toBe(5)
		await auth.loadContext("OUT-JKT")
		expect(window.boot?.csrf_token).toBe("csrf-fresh")

		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: {
				ApkUpdater: {
					getInfo: vi.fn(async () => ({ versionName: "1.0.0", versionCode: 2, canInstall: true })),
					check: vi.fn(),
					downloadAndInstall: vi.fn(),
					openInstallPermissionSettings: vi.fn(),
				},
			},
		}

		// Offline fallback: check_apk_update rejects, yet settings.min_supported_apk_version_code still blocks.
		const wrapper = mount(App, {
			global: {
				plugins: [router],
				stubs: { AppShell: { template: "<div data-app-shell><slot /></div>" } },
			},
		})
		await flushPromises()
		expect(wrapper.find("[data-update-required-gate]").exists()).toBe(true)

		// contextError keeps data-pos2-ready at "loading" so OTA watchdog rolls back broken pending bundles.
		auth.contextError = "Server tidak dapat dihubungi."
		await flushPromises()
		expect(document.documentElement.dataset.pos2Ready).toBe("loading")

		auth.clearSession()
		expect(auth.settings.min_supported_apk_version_code).toBe(1)
		wrapper.unmount()
	})

	test("UpdateRequiredGate renders dash when installedVersionCode < 1 and accepts newer initialRelease", async () => {
		const wrapper = mount(UpdateRequiredGate, {
			props: {
				installedVersionCode: 0,
				installedVersionName: "1.0.0",
				minSupportedVersionCode: 3,
				initialRelease: { version_name: "1.3.0", version_code: 3, size_bytes: 1024 },
			},
		})
		expect(wrapper.find(".version-pill-value").text()).toBe("—")
		expect(wrapper.find("[data-update-gate-offer]").text()).toContain("v1.3.0 (3)")

		await wrapper.setProps({
			initialRelease: { version_name: "1.4.0", version_code: 4, size_bytes: 2048 },
		})
		expect(wrapper.find("[data-update-gate-offer]").text()).toContain("v1.4.0 (4)")
	})
})

describe("SettingsPage.vue Rilis APK CRUD, BT/USB device settings, and native update panel", () => {
	const originalCapacitor = window.Capacitor
	const fetchMock = vi.fn()

	beforeEach(() => {
		setActivePinia(createPinia())
		localStorage.clear()
		fetchMock.mockReset()
		vi.stubGlobal("fetch", fetchMock)
		window.boot = { csrf_token: "csrf-admin" }
	})

	afterEach(() => {
		window.Capacitor = originalCapacitor
		localStorage.clear()
		delete window.boot
		vi.unstubAllGlobals()
	})

	test("supports roving tabindex and full Rilis APK CRUD with client validation", async () => {
		window.Capacitor = undefined
		seedAdminAuth()

		let releases = [
			{
				name: "REL-2",
				version_name: "1.2.0",
				version_code: 2,
				size_bytes: 2 * 1024 * 1024,
				sha256: "a".repeat(64),
				min_ota_compatible: 1,
				release_notes: "Rilis stabil",
				is_published: 1,
				published_at: "2026-12-20 10:00:00",
			},
			{
				name: "REL-3",
				version_name: "1.3.0",
				version_code: 3,
				size_bytes: 1500 * 1024,
				sha256: "b".repeat(64),
				min_ota_compatible: 2,
				release_notes: "Draft baru",
				is_published: 0,
				published_at: null,
			},
		]
		const calls = []
		const origWriteText = navigator.clipboard?.writeText
		Object.defineProperty(navigator, "clipboard", {
			configurable: true,
			value: { writeText: vi.fn(async () => {}) },
		})

		fetchMock.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			calls.push({ method, options })
			if (method === "ropi_pos_2.api.admin.get_site_settings") {
				return jsonResponse({
					message: {
						app_name: "ROPI POS 2",
						app_logo: "",
						default_receipt_footer: "",
						min_supported_apk_version_code: 1,
					},
				})
			}
			if (method === "ropi_pos_2.api.updates.list_apk_releases") {
				return jsonResponse({ message: releases })
			}
			if (method === "ropi_pos_2.api.updates.inspect_apk_file") {
				return jsonResponse({
					message: {
						manifest_detected: false,
						package_name: "",
						version_name: "",
						version_code: 0,
						size_bytes: 4,
						sha256: "c".repeat(64),
						already_exists: false,
					},
				})
			}
			if (method === "ropi_pos_2.api.updates.upload_apk_release") {
				releases = [
					{
						name: "REL-4",
						version_name: "1.4.0",
						version_code: 4,
						size_bytes: 1024,
						sha256: "c".repeat(64),
						min_ota_compatible: 3,
						release_notes: "Upload test",
						is_published: 0,
						published_at: null,
					},
					...releases,
				]
				return jsonResponse({ message: releases[0] })
			}
			if (method === "ropi_pos_2.api.updates.publish_apk_release") {
				releases = releases.map((r) =>
					r.name === "REL-3" ? { ...r, is_published: 1, published_at: "2026-12-21 12:00:00" } : r,
				)
				return jsonResponse({ message: { name: "REL-3", is_published: 1 } })
			}
			if (method === "ropi_pos_2.api.updates.delete_apk_release") {
				releases = releases.filter((r) => r.name !== "REL-4")
				return jsonResponse({ message: { ok: true } })
			}
			if (method === "ropi_pos_2.api.updates.download_apk") {
				return {
					ok: true,
					status: 200,
					statusText: "OK",
					headers: new Headers({
						"Content-Disposition": 'attachment; filename="ropi-pos-2-3.apk"',
					}),
					blob: async () => new Blob([new Uint8Array([0x50, 0x4b, 0x03, 0x04])]),
				}
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(SettingsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Roving tabindex keyboard nav.
		const deviceTab = wrapper.find('[data-tab="device"]')
		const brandingTab = wrapper.find('[data-tab="branding"]')
		const numberingTab = wrapper.find('[data-tab="numbering"]')
		const skuTab = wrapper.find('[data-tab="sku"]')
		const shiftsTab = wrapper.find('[data-tab="shifts"]')
		const apkTab = wrapper.find('[data-tab="apk"]')
		expect(deviceTab.attributes("tabindex")).toBe("0")
		expect(apkTab.attributes("tabindex")).toBe("-1")

		await deviceTab.trigger("keydown", { key: "End" })
		await flushPromises()
		expect(apkTab.attributes("tabindex")).toBe("0")
		expect(apkTab.attributes("aria-selected")).toBe("true")

		await apkTab.trigger("keydown", { key: "ArrowLeft" })
		expect(shiftsTab.attributes("tabindex")).toBe("0")
		await shiftsTab.trigger("keydown", { key: "ArrowLeft" })
		expect(skuTab.attributes("tabindex")).toBe("0")
		await skuTab.trigger("keydown", { key: "ArrowLeft" })
		expect(numberingTab.attributes("tabindex")).toBe("0")
		await numberingTab.trigger("keydown", { key: "ArrowLeft" })
		expect(brandingTab.attributes("tabindex")).toBe("0")
		await brandingTab.trigger("keydown", { key: "End" })
		await flushPromises()

		// List rendered: published row hides delete; draft row shows publish + delete.
		expect(wrapper.text()).toContain("1.2.0")
		expect(wrapper.text()).toContain("1.3.0")
		expect(wrapper.findAll("[data-delete-apk]")).toHaveLength(1)
		expect(wrapper.findAll("[data-publish-apk]")).toHaveLength(1)
		expect(wrapper.findAll("[data-download-apk]")).toHaveLength(1)

		// Copy SHA-256 button works.
		await wrapper.find("[data-copy-sha]").trigger("click")
		await flushPromises()
		expect(navigator.clipboard.writeText).toHaveBeenCalledWith("a".repeat(64))

		// Upload validation rejects non-.apk and > 32 MiB files.
		await wrapper.find("[data-upload-apk-release]").trigger("click")
		await wrapper.find("[data-apk-version-name]").setValue("1.4.0")
		await wrapper.find("[data-apk-version-code]").setValue("4")

		const fileInput = wrapper.find("[data-apk-file]")
		const badFile = new File([new Uint8Array([1, 2, 3])], "wrong.zip", { type: "application/zip" })
		Object.defineProperty(fileInput.element, "files", { value: [badFile], configurable: true })
		await fileInput.trigger("change")
		await wrapper.find("[data-apk-upload-form]").trigger("submit.prevent")
		await flushPromises()
		expect(wrapper.text()).toMatch(/\.apk/i)
		expect(calls.some((c) => c.method === "ropi_pos_2.api.updates.upload_apk_release")).toBe(false)

		const oversized = { name: "big.apk", size: 33 * 1024 * 1024 }
		Object.defineProperty(fileInput.element, "files", { value: [oversized], configurable: true })
		await fileInput.trigger("change")
		await wrapper.find("[data-apk-upload-form]").trigger("submit.prevent")
		await flushPromises()
		expect(wrapper.text()).toMatch(/32 MB/i)

		// Valid upload succeeds and sends FormData.
		const goodFile = new File([new Uint8Array([0x50, 0x4b, 0x03, 0x04])], "release.apk", {
			type: "application/vnd.android.package-archive",
		})
		Object.defineProperty(fileInput.element, "files", { value: [goodFile], configurable: true })
		await fileInput.trigger("change")
		await wrapper.find("[data-apk-min-ota]").setValue("3")
		await wrapper.find("[data-apk-notes]").setValue("Upload test")
		await wrapper.find("[data-apk-upload-form]").trigger("submit.prevent")
		await flushPromises()

		const uploadCall = calls.find((c) => c.method === "ropi_pos_2.api.updates.upload_apk_release")
		expect(uploadCall).toBeTruthy()
		expect(uploadCall.options.body.get("version_name")).toBe("1.4.0")
		expect(uploadCall.options.body.get("version_code")).toBe("4")
		expect(uploadCall.options.body.get("min_ota_compatible")).toBe("3")
		expect(wrapper.text()).toContain("1.4.0")

		// Publish REL-3 via ConfirmDialog.
		const rel3Row = wrapper.findAll("tbody tr").find((tr) => tr.text().includes("1.3.0"))
		await rel3Row.find("[data-publish-apk]").trigger("click")
		await wrapper.find("[data-confirm]").trigger("click")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.updates.publish_apk_release")).toBe(true)

		// Latest published (REL-3) download enabled; older published (REL-2) disabled.
		const downloadButtons = wrapper.findAll("[data-download-apk]")
		expect(downloadButtons).toHaveLength(2)
		const rel2Download = wrapper
			.findAll("tbody tr")
			.find((tr) => tr.text().includes("1.2.0"))
			.find("[data-download-apk]")
		const rel3Download = wrapper
			.findAll("tbody tr")
			.find((tr) => tr.text().includes("1.3.0"))
			.find("[data-download-apk]")
		expect(rel2Download.attributes("disabled")).toBeDefined()
		expect(rel3Download.attributes("disabled")).toBeUndefined()

		const origCreateObj = URL.createObjectURL
		const origRevokeObj = URL.revokeObjectURL
		URL.createObjectURL = vi.fn(() => "blob:dl")
		URL.revokeObjectURL = vi.fn()
		const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {})
		try {
			await rel3Download.trigger("click")
			await flushPromises()
			expect(calls.some((c) => c.method === "ropi_pos_2.api.updates.download_apk")).toBe(true)
			expect(clickSpy).toHaveBeenCalledTimes(1)
		} finally {
			clickSpy.mockRestore()
			URL.createObjectURL = origCreateObj
			URL.revokeObjectURL = origRevokeObj
		}

		// Delete draft REL-4 via ConfirmDialog.
		const rel4Row = wrapper.findAll("tbody tr").find((tr) => tr.text().includes("1.4.0"))
		await rel4Row.find("[data-delete-apk]").trigger("click")
		await wrapper.find("[data-confirm]").trigger("click")
		await flushPromises()
		expect(calls.some((c) => c.method === "ropi_pos_2.api.updates.delete_apk_release")).toBe(true)

		// Auto-detect APK manifest fills version_name & version_code automatically without typing.
		fetchMock.mockImplementationOnce(async (url) => {
			if (parseMethodFromUrl(url) === "ropi_pos_2.api.updates.inspect_apk_file") {
				return jsonResponse({
					message: {
						manifest_detected: true,
						package_name: "id.ropi.pos2",
						version_name: "1.5.0",
						version_code: 5,
						size_bytes: 1876000,
						sha256: "d".repeat(64),
						already_exists: false,
					},
				})
			}
			throw new Error(`Unexpected call: ${url}`)
		})
		await wrapper.find("[data-upload-apk-release]").trigger("click")
		const autoInput = wrapper.find("[data-apk-file]")
		Object.defineProperty(autoInput.element, "files", { value: [goodFile], configurable: true })
		await autoInput.trigger("change")
		await flushPromises()
		expect(wrapper.find("[data-apk-detected-card]").text()).toContain("v1.5.0")
		expect(wrapper.find("[data-apk-detected-card]").text()).toContain("id.ropi.pos2")
		expect(wrapper.find("[data-apk-version-name]").element.value).toBe("1.5.0")
		expect(wrapper.find("[data-apk-version-code]").element.value).toBe("5")
		expect(wrapper.find(".page-notice").text()).toMatch(/1\.4\.0 berhasil dihapus/i)
		expect(wrapper.find("#panel-settings-apk tbody").text()).not.toContain("1.4.0")

		if (origWriteText) {
			Object.defineProperty(navigator, "clipboard", {
				configurable: true,
				value: { writeText: origWriteText },
			})
		}
	})

	test("renders auto-saving BT/USB printer pickers and simplified NativeUpdateCard on native Android", async () => {
		seedAdminAuth({
			user: { role_level: "POS 2 Cashier", is_global_admin: false, all_outlets: false },
		})

		const listDevices = vi.fn(async () => ({
			ok: true,
			devices: [{ name: "RPP02N", address: "11:22:33:44:55:66" }],
		}))
		const listUsbDevices = vi.fn(async () => ({
			ok: true,
			devices: [{ name: "Epson USB", deviceId: 7, vendorId: 1208, productId: 514 }],
		}))
		const requestUsbPermission = vi.fn(async () => ({ ok: true }))
		const checkApk = vi
			.fn()
			.mockResolvedValueOnce({
				installedVersionName: "1.0.0",
				installedVersionCode: 1,
				update: {
					versionName: "1.2.0",
					versionCode: 2,
					sizeBytes: 1024 * 1024,
					notes: "Perbaikan cetak struk",
				},
			})
			.mockResolvedValueOnce({
				installedVersionName: "1.0.0",
				installedVersionCode: 1,
				update: null,
			})
			.mockResolvedValueOnce({
				installedVersionName: "1.0.0",
				installedVersionCode: 1,
				update: null,
			})
		const downloadAndInstall = vi
			.fn()
			.mockResolvedValueOnce({ status: "permission-required" })
			.mockResolvedValueOnce({ status: "installer-opened" })
		const openInstallPermissionSettings = vi.fn(async () => ({}))
		const checkAndStage = vi
			.fn()
			.mockResolvedValueOnce({ status: "up-to-date" })
			.mockResolvedValueOnce({
				status: "ready",
				bundleId: "abcdef0123456789",
				sizeBytes: 512 * 1024,
			})
			.mockResolvedValueOnce({ status: "up-to-date" })

		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: {
				Printer: { listDevices, listUsbDevices, requestUsbPermission },
				ApkUpdater: {
					getInfo: vi.fn(async () => ({ versionName: "1.0.0", versionCode: 1, canInstall: true })),
					check: checkApk,
					downloadAndInstall,
					openInstallPermissionSettings,
				},
				WebBundleUpdater: {
					checkAndStage,
				},
			},
		}

		const wrapper = mount(SettingsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Simplified PrinterSettingsSection: no manual MAC input, no separate USB permission button, no Save button.
		expect(wrapper.find("[data-device-bt-address]").exists()).toBe(false)
		expect(wrapper.find("[data-request-usb-permission]").exists()).toBe(false)
		expect(wrapper.find("[data-save-device]").exists()).toBe(false)

		// Bluetooth scan and selection auto-saves immediately.
		await wrapper.find("[data-scan-bt-printers]").trigger("click")
		await flushPromises()
		await wrapper.find('[data-select-bt="11:22:33:44:55:66"]').trigger("click")
		await flushPromises()
		expect(wrapper.find('[data-selected-printer="receipt"]').text()).toContain("RPP02N")
		expect(JSON.parse(localStorage.getItem(DEVICE_SETTINGS_KEY))).toMatchObject({
			adapter: "android-bt",
			bt_address: "11:22:33:44:55:66",
			bt_name: "RPP02N",
		})

		// USB scan and pick automatically requests USB permission behind the scenes and auto-saves.
		await wrapper.find('[data-printer-transport="receipt-android-usb"]').trigger("click")
		await wrapper.find("[data-scan-usb-printers]").trigger("click")
		await flushPromises()
		await wrapper.find('[data-select-usb="7"]').trigger("click")
		await flushPromises()
		expect(requestUsbPermission).toHaveBeenCalledWith({
			deviceId: 7,
			vendorId: 1208,
			productId: 514,
		})
		expect(wrapper.find('[data-selected-printer="receipt"]').text()).toContain("Epson USB")
		expect(JSON.parse(localStorage.getItem(DEVICE_SETTINGS_KEY))).toMatchObject({
			adapter: "android-usb",
			usb_device_id: 7,
			usb_vendor_id: 1208,
			usb_product_id: 514,
			usb_name: "Epson USB",
		})

		// Simplified NativeUpdateCard: clean version only, zero OTA buttons/dialogs.
		const updateCard = wrapper.find("[data-native-update-card]")
		expect(updateCard.exists()).toBe(true)
		expect(updateCard.find("[data-native-installed-version]").text()).toBe("v1.0.0")
		expect(updateCard.text()).not.toContain("(1)")
		expect(updateCard.find("[data-native-check-ota]").exists()).toBe(false)
		expect(updateCard.find("[data-native-apply-ota]").exists()).toBe(false)
		expect(updateCard.find("[data-native-reset-ota]").exists()).toBe(false)
		expect(updateCard.find("[data-native-open-permission]").exists()).toBe(false)

		// Click "Periksa Pembaruan": checks APK and silently checks OTA; shows APK install CTA + notes.
		await updateCard.find("[data-native-check-update]").trigger("click")
		await flushPromises()
		expect(checkApk).toHaveBeenCalledTimes(1)
		expect(checkAndStage).toHaveBeenCalledTimes(1)
		expect(updateCard.find("[data-native-available-version]").text()).toBe("v1.2.0")
		expect(updateCard.find("[data-native-release-notes]").text()).toContain("Perbaikan cetak struk")
		expect(updateCard.find("[data-native-install-apk]").exists()).toBe(true)

		// Install returns permission-required -> reveals "Buka Izin Instalasi", then opens settings.
		await updateCard.find("[data-native-install-apk]").trigger("click")
		await flushPromises()
		expect(downloadAndInstall).toHaveBeenCalledTimes(1)
		expect(updateCard.find("[data-native-open-permission]").exists()).toBe(true)

		await updateCard.find("[data-native-open-permission]").trigger("click")
		await flushPromises()
		expect(openInstallPermissionSettings).toHaveBeenCalledTimes(1)

		// Second check: no APK update, silent OTA stages ready -> shows calm notice without bundle ID jargon.
		await updateCard.find("[data-native-check-update]").trigger("click")
		await flushPromises()
		expect(checkAndStage).toHaveBeenCalledTimes(2)
		expect(updateCard.find("[data-native-install-apk]").exists()).toBe(false)
		expect(updateCard.find("[data-native-update-status]").text()).toContain("diterapkan otomatis")
		expect(updateCard.text()).not.toContain("abcdef0123456789")

		// Third check: already up to date -> shows calm up-to-date message.
		await updateCard.find("[data-native-check-update]").trigger("click")
		await flushPromises()
		expect(updateCard.find("[data-native-update-status]").text()).toContain("versi terbaru")
	})

	test("disables Unduh APK and Unggah APK on native Android WebView with web-only tooltips", async () => {
		seedAdminAuth()
		window.Capacitor = {
			getPlatform: () => "android",
			isNativePlatform: () => true,
			Plugins: {},
		}
		fetchMock.mockImplementation(async (url) => {
			const method = parseMethodFromUrl(url)
			if (method === "ropi_pos_2.api.admin.get_site_settings") {
				return jsonResponse({
					message: {
						app_name: "ROPI POS 2",
						app_logo: "",
						default_receipt_footer: "",
						min_supported_apk_version_code: 1,
					},
				})
			}
			if (method === "ropi_pos_2.api.updates.list_apk_releases") {
				return jsonResponse({
					message: [
						{
							name: "REL-5",
							version_name: "1.5.0",
							version_code: 5,
							size_bytes: 1024,
							sha256: "d".repeat(64),
							min_ota_compatible: 1,
							release_notes: "",
							is_published: 1,
							published_at: "2026-12-21 12:00:00",
						},
					],
				})
			}
			throw new Error(`Unexpected call: ${method}`)
		})

		const wrapper = mount(SettingsPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()
		await wrapper.find('[data-tab="apk"]').trigger("click")
		await flushPromises()

		const dlBtn = wrapper.find("[data-download-apk]")
		expect(dlBtn.attributes("disabled")).toBeDefined()
		expect(dlBtn.attributes("title")).toMatch(/browser web/i)

		const uploadBtn = wrapper.find("[data-upload-apk-release]")
		expect(uploadBtn.attributes("disabled")).toBeDefined()
		expect(uploadBtn.attributes("title")).toMatch(/browser web/i)
	})
})
