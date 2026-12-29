import { computed, ref } from "vue"
import { defineStore } from "pinia"
import { callGetMethod, callMethod } from "@/api/client"
import { clearNativeSession, isNativeAndroid } from "@/utils/native/nativeApp"

const DEFAULT_BRANDING = Object.freeze({
	app_name: "ROPI POS 2",
	app_logo: null,
	min_supported_apk_version_code: 1,
})

function parsePositiveInt(value, fallback = 1) {
	const numeric = Number(value)
	return Number.isInteger(numeric) && numeric >= 1 ? numeric : fallback
}

function isAuthenticationError(error) {
	return error?.status === 401 || error?.exc_type === "AuthenticationError"
}

function isPermissionError(error) {
	return error?.status === 403 || error?.exc_type === "PermissionError"
}

function syncCsrfToken(token) {
	if (typeof window === "undefined") {
		return
	}
	if (!window.boot || typeof window.boot !== "object") {
		window.boot = {}
	}
	window.boot.csrf_token = typeof token === "string" ? token : ""
}

function fallbackCapabilityForRole(roleLevel, isGlobalAdmin, capability) {
	if (!roleLevel) {
		return false
	}
	if (isGlobalAdmin) {
		return true
	}
	if (capability === "can_manage_global_admin") {
		return false
	}
	if (
		capability === "can_manage_outlet_settings" ||
		capability === "can_manage_outlet_users"
	) {
		return roleLevel === "POS 2 Admin" || roleLevel === "POS 2 Outlet Admin"
	}
	if (capability === "can_sell") {
		return true
	}
	return (
		roleLevel === "POS 2 Manager" ||
		roleLevel === "POS 2 Outlet Admin" ||
		roleLevel === "POS 2 Admin"
	)
}

export const useAuthStore = defineStore("auth", () => {
	const initialized = ref(false)
	const user = ref(null)
	const outlets = ref([])
	const activeOutlet = ref(null)
	const settings = ref({ ...DEFAULT_BRANDING })
	const activeShift = ref(null)
	const outletOpenShift = ref(null)
	const readiness = ref(null)
	const serverTimeOffsetMs = ref(0)
	const contextError = ref(null)
	const shiftDialog = ref({ open: false, mode: "open", shift: null })
	let contextSeq = 0

	function requestShiftDialog(mode = null, shift = undefined) {
		if (!activeOutlet.value) {
			return
		}
		const target =
			shift !== undefined
				? shift
				: activeShift.value
					? { ...activeShift.value }
					: null
		const resolvedMode = mode || (activeShift.value ? "close" : "open")
		shiftDialog.value = { open: true, mode: resolvedMode, shift: target }
	}

	function closeShiftDialog() {
		if (!shiftDialog.value.open && !shiftDialog.value.shift) {
			return
		}
		shiftDialog.value = { open: false, mode: "open", shift: null }
	}

	function syncServerTime(serverNow) {
		if (!serverNow) {
			return
		}
		const parsed = new Date(String(serverNow).trim().replace(" ", "T")).getTime()
		if (Number.isFinite(parsed)) {
			serverTimeOffsetMs.value = parsed - Date.now()
		}
	}

	function serverNowMs() {
		return Date.now() + serverTimeOffsetMs.value
	}

	const roleLevel = computed(() => user.value?.role_level ?? null)
	const roleProfile = computed(() => user.value?.role_profile ?? null)
	const capabilities = computed(() =>
		user.value?.capabilities && typeof user.value.capabilities === "object"
			? user.value.capabilities
			: null,
	)
	const allOutlets = computed(() => Boolean(user.value?.all_outlets))
	const isGlobalAdmin = computed(() => Boolean(user.value?.is_global_admin))
	const allowDeskAccess = computed(() => {
		if (!user.value) {
			return false
		}
		if (Object.hasOwn(user.value, "allow_desk_access")) {
			return Boolean(user.value.allow_desk_access)
		}
		return (
			isGlobalAdmin.value ||
			roleLevel.value === "POS 2 Admin" ||
			roleLevel.value === "POS 2 Outlet Admin"
		)
	})
	const isInventoryEnabled = computed(() => Boolean(Number(activeOutlet.value?.enable_inventory)))
	const isProductionBomEnabled = computed(() => Boolean(Number(activeOutlet.value?.enable_production_bom)))
	const isSupplierPayablesEnabled = computed(() =>
		Boolean(Number(activeOutlet.value?.enable_supplier_payables)),
	)

	function applyContext(payload) {
		contextSeq += 1
		user.value = payload?.user ?? null
		outlets.value = Array.isArray(payload?.outlets) ? payload.outlets : []
		activeOutlet.value = payload?.active_outlet ?? null
		activeShift.value = payload?.active_shift ?? null
		outletOpenShift.value = payload?.outlet_open_shift ?? null
		readiness.value = payload?.readiness ?? null
		if (payload?.server_now) {
			syncServerTime(payload.server_now)
		}
		if (payload?.branding || payload?.settings) {
			const current = settings.value || DEFAULT_BRANDING
			const nextMin =
				payload?.settings && Object.hasOwn(payload.settings, "min_supported_apk_version_code")
					? parsePositiveInt(payload.settings.min_supported_apk_version_code, 1)
					: parsePositiveInt(current.min_supported_apk_version_code, 1)
			settings.value = {
				app_name: payload?.branding
					? payload.branding.app_name || DEFAULT_BRANDING.app_name
					: current.app_name || DEFAULT_BRANDING.app_name,
				app_logo: payload?.branding
					? (payload.branding.app_logo ?? null)
					: (current.app_logo ?? null),
				min_supported_apk_version_code: nextMin,
			}
		}
		if (typeof payload?.csrf_token === "string") {
			syncCsrfToken(payload.csrf_token)
		}
		contextError.value = null
		initialized.value = true
	}

	function clearSession() {
		contextSeq += 1
		user.value = null
		outlets.value = []
		activeOutlet.value = null
		activeShift.value = null
		outletOpenShift.value = null
		readiness.value = null
		serverTimeOffsetMs.value = 0
		contextError.value = null
		closeShiftDialog()
		settings.value = {
			...settings.value,
			min_supported_apk_version_code: 1,
		}
		syncCsrfToken("")
		initialized.value = true
	}

	async function loadBranding() {
		const branding = await callGetMethod("ropi_pos_2.api.auth.get_branding")
		settings.value = {
			app_name: branding?.app_name || DEFAULT_BRANDING.app_name,
			app_logo: branding?.app_logo ?? null,
			min_supported_apk_version_code: parsePositiveInt(
				settings.value?.min_supported_apk_version_code,
				1,
			),
		}
		return settings.value
	}

	async function loadContext(outlet = undefined) {
		const seq = ++contextSeq
		const cleanOutlet =
			typeof outlet === "string" ? outlet.trim() : outlet
		const hasOutlet = Boolean(cleanOutlet)
		try {
			const args = hasOutlet ? { outlet: cleanOutlet } : {}
			const payload = await callGetMethod("ropi_pos_2.api.auth.get_context", args)
			if (seq !== contextSeq) {
				return null
			}
			applyContext(payload)
			return payload
		} catch (error) {
			if (seq !== contextSeq) {
				return null
			}
			if (
				isAuthenticationError(error) ||
				(!hasOutlet && isPermissionError(error))
			) {
				clearSession()
				return null
			}
			throw error
		}
	}

	async function login(usr, pwd, redirectTo = undefined) {
		const seq = ++contextSeq
		const args = { usr, pwd }
		if (redirectTo) {
			args.redirect_to = redirectTo
		}
		const response = await callMethod("ropi_pos_2.api.auth.login", args)
		if (seq !== contextSeq) {
			return null
		}
		if (typeof response?.csrf_token === "string") {
			syncCsrfToken(response.csrf_token)
		}
		const context = await loadContext()
		return { ...response, context }
	}

	async function logout() {
		contextSeq += 1
		try {
			await callMethod("ropi_pos_2.api.auth.logout")
		} finally {
			if (isNativeAndroid()) {
				await clearNativeSession().catch(() => {})
			}
			clearSession()
		}
		return { ok: true }
	}

	async function switchOutlet(outlet) {
		const seq = ++contextSeq
		closeShiftDialog()
		const payload = await callMethod("ropi_pos_2.api.auth.switch_outlet", {
			outlet,
		})
		if (seq !== contextSeq) {
			return null
		}
		applyContext(payload)
		return payload
	}

	function hasCapability(capability) {
		if (!capability) {
			return true
		}
		if (!user.value) {
			return false
		}
		if (isGlobalAdmin.value) {
			return true
		}
		if (capabilities.value && Object.hasOwn(capabilities.value, capability)) {
			return Boolean(capabilities.value[capability])
		}
		return fallbackCapabilityForRole(roleLevel.value, isGlobalAdmin.value, capability)
	}

	function hasAnyCapability(list) {
		if (!Array.isArray(list) || list.length === 0) {
			return true
		}
		return list.some((cap) => hasCapability(cap))
	}

	function canAccess(roles, capability = null) {
		if (capability) {
			return hasCapability(capability)
		}
		if (!Array.isArray(roles) || roles.length === 0) {
			return true
		}
		return Boolean(roleLevel.value && roles.includes(roleLevel.value))
	}

	function canAccessRoute(meta) {
		if (!meta || meta.public) {
			return true
		}
		if (Array.isArray(meta.allCapabilities) && meta.allCapabilities.length > 0) {
			return meta.allCapabilities.every((cap) => hasCapability(cap))
		}
		if (meta.capability) {
			return hasCapability(meta.capability)
		}
		if (Array.isArray(meta.anyCapability) && meta.anyCapability.length > 0) {
			return hasAnyCapability(meta.anyCapability)
		}
		return canAccess(meta.roles)
	}

	function patchActiveOutlet(patch) {
		if (!activeOutlet.value || !patch || typeof patch !== "object") {
			return
		}
		const targetName = activeOutlet.value.name
		activeOutlet.value = { ...activeOutlet.value, ...patch }
		outlets.value = outlets.value.map((item) =>
			item?.name === targetName ? { ...item, ...patch } : item,
		)
	}

	return {
		initialized,
		user,
		roleLevel,
		roleProfile,
		capabilities,
		allOutlets,
		isGlobalAdmin,
		allowDeskAccess,
		isInventoryEnabled,
		isProductionBomEnabled,
		isSupplierPayablesEnabled,
		outlets,
		activeOutlet,
		settings,
		activeShift,
		outletOpenShift,
		readiness,
		shiftDialog,
		requestShiftDialog,
		closeShiftDialog,
		serverTimeOffsetMs,
		syncServerTime,
		serverNowMs,
		contextError,
		applyContext,
		clearSession,
		loadBranding,
		loadContext,
		login,
		logout,
		switchOutlet,
		patchActiveOutlet,
		hasCapability,
		hasAnyCapability,
		canAccess,
		canAccessRoute,
	}
})
