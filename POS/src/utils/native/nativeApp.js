/**
 * Detects whether the SPA is executing inside the packaged Android Capacitor shell.
 */
export function isNativeAndroid() {
	const cap = globalThis.window?.Capacitor
	if (!cap) {
		return false
	}
	if (typeof cap.getPlatform === "function" && cap.getPlatform() !== "android") {
		return false
	}
	if (typeof cap.isNativePlatform === "function") {
		return Boolean(cap.isNativePlatform())
	}
	return Boolean(
		cap.Plugins?.FrappeConnection ||
			cap.Plugins?.ApkUpdater ||
			cap.Plugins?.WebBundleUpdater ||
			cap.Plugins?.IminPrinter ||
			cap.Plugins?.Printer,
	)
}

/**
 * Returns a registered Capacitor plugin object when available in the current runtime.
 */
export function getCapacitorPlugin(name) {
	const cap = globalThis.window?.Capacitor
	if (!cap || !name) {
		return null
	}
	if (typeof cap.isNativePlatform === "function" && !cap.isNativePlatform()) {
		return null
	}
	if (typeof cap.isPluginAvailable === "function" && !cap.isPluginAvailable(name)) {
		return null
	}
	return cap.Plugins?.[name] || null
}

/** Returns `{ versionName, versionCode, canInstall }` for the installed Android APK. */
export async function getInstalledApkInfo() {
	const plugin = requirePlugin("ApkUpdater", "getInfo", "Pembaruan APK")
	return plugin.getInfo()
}

/** Returns `{ installedVersionName, installedVersionCode, update }`. */
export async function checkNativeApkUpdate() {
	const plugin = requirePlugin("ApkUpdater", "check", "Pembaruan APK")
	return plugin.check()
}

/** Returns `{ status: "installer-opened" | "permission-required" }`. */
export async function downloadAndInstallApk() {
	const plugin = requirePlugin(
		"ApkUpdater",
		"downloadAndInstall",
		"Pembaruan APK",
	)
	return plugin.downloadAndInstall()
}

/** Opens Android's unknown-app-sources settings screen for this package. */
export async function openInstallPermissionSettings() {
	const plugin = requirePlugin(
		"ApkUpdater",
		"openInstallPermissionSettings",
		"Izin instalasi APK",
	)
	return plugin.openInstallPermissionSettings()
}

/** Returns `{ installedVersionCode, activeBundleId, pendingBundleId, runningHash, isUsingOta }`. */
export async function getOtaStatus() {
	const plugin = requirePlugin("WebBundleUpdater", "getStatus", "Pembaruan OTA")
	return plugin.getStatus()
}

/** Checks for a newer OTA web bundle and stages it locally when available. */
export async function checkAndStageOtaUpdate() {
	const plugin = requirePlugin(
		"WebBundleUpdater",
		"checkAndStage",
		"Pembaruan OTA",
	)
	return plugin.checkAndStage()
}

/** Recreates the WebView to boot a staged pending OTA web bundle. */
export async function applyOtaUpdateNow() {
	const plugin = requirePlugin("WebBundleUpdater", "applyNow", "Pembaruan OTA")
	return plugin.applyNow()
}

/** Resets WebView assets back to the built-in APK bundle. */
export async function resetOtaToBuiltIn() {
	const plugin = requirePlugin(
		"WebBundleUpdater",
		"resetToBuiltIn",
		"Pembaruan OTA",
	)
	return plugin.resetToBuiltIn()
}

/**
 * Registers `window.__pos2Back` for Android hardware Back button handling.
 * Returns `"home"` on `/` or `/login` so native code runs double-back-to-exit.
 */
export function installNativeBackHandler(router) {
	if (typeof window === "undefined") {
		return () => {}
	}
	const handler = () => {
		const current = router?.currentRoute?.value
		const path = current?.path || ""
		const name = current?.name || ""
		if (path === "/" || path === "/login" || name === "Cashier" || name === "Login") {
			return "home"
		}
		if (window.history?.state?.back) {
			router.back()
		} else {
			router.replace("/")
		}
		return "back"
	}
	window.__pos2Back = handler
	return () => {
		if (window.__pos2Back === handler) {
			delete window.__pos2Back
		}
	}
}

function requirePlugin(name, method, label) {
	const plugin = getCapacitorPlugin(name)
	if (!plugin || typeof plugin[method] !== "function") {
		throw new Error(`${label} hanya tersedia pada aplikasi Android ROPI POS 2.`)
	}
	return plugin
}
