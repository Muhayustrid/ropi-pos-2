import { computed, ref } from "vue"
import { defineStore } from "pinia"
import { callGetMethod, callMethod } from "@/api/client"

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

export const useAuthStore = defineStore("auth", () => {
	const initialized = ref(false)
	const user = ref(null)
	const outlets = ref([])
	const activeOutlet = ref(null)
	const settings = ref({ ...DEFAULT_BRANDING })
	const activeShift = ref(null)
	const contextError = ref(null)
	let contextSeq = 0

	const roleLevel = computed(() => user.value?.role_level ?? null)
	const allOutlets = computed(() => Boolean(user.value?.all_outlets))
	const isGlobalAdmin = computed(() => Boolean(user.value?.is_global_admin))
	const isInventoryEnabled = computed(() => Boolean(Number(activeOutlet.value?.enable_inventory)))

	function applyContext(payload) {
		contextSeq += 1
		user.value = payload?.user ?? null
		outlets.value = Array.isArray(payload?.outlets) ? payload.outlets : []
		activeOutlet.value = payload?.active_outlet ?? null
		activeShift.value = payload?.active_shift ?? null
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
		contextError.value = null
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
			clearSession()
		}
		return { ok: true }
	}

	async function switchOutlet(outlet) {
		const seq = ++contextSeq
		const payload = await callMethod("ropi_pos_2.api.auth.switch_outlet", {
			outlet,
		})
		if (seq !== contextSeq) {
			return null
		}
		applyContext(payload)
		return payload
	}

	function canAccess(roles) {
		if (!Array.isArray(roles) || roles.length === 0) {
			return true
		}
		return Boolean(roleLevel.value && roles.includes(roleLevel.value))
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
		allOutlets,
		isGlobalAdmin,
		isInventoryEnabled,
		outlets,
		activeOutlet,
		settings,
		activeShift,
		contextError,
		applyContext,
		clearSession,
		loadBranding,
		loadContext,
		login,
		logout,
		switchOutlet,
		patchActiveOutlet,
		canAccess,
	}
})
