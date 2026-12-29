<template>
	<CashierDialog
		v-if="updateOffer && !blocked && !otherDialogOpen"
		:title="t('nativeUpdate.dialogTitle')"
		size="compact"
		:footer-close="true"
		:busy="busy"
		@close="dismiss(false)"
	>
		<p class="update-dialog-copy" data-apk-update-dialog>
			{{ offerSummary }}
		</p>
		<p v-if="updateOffer.notes" class="update-dialog-notes">
			{{ updateOffer.notes }}
		</p>
		<NoticeBanner
			v-if="errorMessage"
			type="error"
			:inline="true"
			:message="errorMessage"
			@close="errorMessage = ''"
		/>
		<template #footer>
			<button
				type="button"
				class="btn btn-secondary"
				data-apk-update-snooze
				:disabled="busy"
				@click="dismiss(true)"
			>
				{{ t("nativeUpdate.dialogRemindLater") }}
			</button>
			<button
				type="button"
				class="btn btn-primary"
				data-apk-update-install
				:disabled="busy"
				@click="installOffer"
			>
				{{ installButtonLabel }}
			</button>
		</template>
	</CashierDialog>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { useRoute } from "vue-router"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { useAuthStore } from "@/stores/auth"
import { useCartStore } from "@/stores/cart"
import { t } from "@/utils/i18n"
import { formatByteSize } from "@/utils/masterHelpers"
import {
	applyOtaUpdateNow,
	checkAndStageOtaUpdate,
	checkNativeApkUpdate,
	currentServerOrigin,
	downloadAndInstallApk,
	getCapacitorPlugin,
	getNativeOrigin,
	isNativeAndroid,
	onNativeTransportResume,
	openInstallPermissionSettings,
} from "@/utils/native/nativeApp"
import { isPrintBusy } from "@/utils/print/printService"

const RELEASE_CHECK_MS = 30 * 60 * 1000
const FOREGROUND_THROTTLE_MS = 60 * 1000
const SNOOZE_MS = 24 * 60 * 60 * 1000
const IDLE_RETRY_MS = 3000

const props = defineProps({
	blocked: { type: Boolean, default: false },
})

const auth = useAuthStore()
const cart = useCartStore()
const route = useRoute()

const updateOffer = ref(null)
const pendingOtaOrigin = ref("")
const busy = ref(false)
const needsPermission = ref(false)
const errorMessage = ref("")
const otherDialogOpen = ref(false)

let active = false
let apkChecking = false
let otaChecking = false
let otaApplying = false
let lastCheckMs = Number.NEGATIVE_INFINITY
let intervalId = null
let idleTimerId = null
let disposeTransportResume = null
const dismissed = new Map()

const offerSummary = computed(() => {
	const offer = updateOffer.value
	if (!offer) {
		return ""
	}
	if (offer.sizeBytes > 0) {
		return t("nativeUpdate.dialogBody", {
			version: offer.versionName,
			size: formatByteSize(offer.sizeBytes),
		})
	}
	return t("nativeUpdate.dialogBodyNoSize", { version: offer.versionName })
})

const installButtonLabel = computed(() => {
	if (busy.value) {
		return t("nativeUpdate.dialogPreparing")
	}
	if (needsPermission.value) {
		return t("nativeUpdate.dialogOpenSettings")
	}
	return t("nativeUpdate.dialogInstall")
})

function hasApkUpdater() {
	const plugin = getCapacitorPlugin("ApkUpdater")
	return Boolean(plugin && typeof plugin.check === "function")
}

function hasOtaUpdater() {
	const plugin = getCapacitorPlugin("WebBundleUpdater")
	return Boolean(plugin && typeof plugin.checkAndStage === "function")
}

function hasOpenOverlay() {
	if (auth.shiftDialog?.open) {
		return true
	}
	const stack = globalThis.__ropiPos2DialogStack
	if (Array.isArray(stack) && stack.length > 0) {
		return true
	}
	if (typeof document === "undefined") {
		return false
	}
	return Boolean(
		document.querySelector(
			".form-page-sheet, .slide-drawer-backdrop, [role='alertdialog']",
		),
	)
}

function isSafelyIdle() {
	if (props.blocked || updateOffer.value || busy.value) {
		return false
	}
	if (!auth.user || cart.items.length > 0 || cart.pendingAttempt) {
		return false
	}
	if (isPrintBusy() || hasOpenOverlay()) {
		return false
	}
	return true
}

function clearIdleRetry() {
	if (idleTimerId !== null) {
		clearTimeout(idleTimerId)
		idleTimerId = null
	}
}

function scheduleIdleApplyCheck() {
	clearIdleRetry()
	if (!active || !pendingOtaOrigin.value) {
		return
	}
	idleTimerId = setTimeout(() => {
		idleTimerId = null
		void tryApplyPendingOta()
	}, IDLE_RETRY_MS)
}

async function tryApplyPendingOta() {
	if (!active || otaApplying || !pendingOtaOrigin.value) {
		return
	}
	const origin = currentServerOrigin()
	if (!origin || origin !== pendingOtaOrigin.value) {
		return
	}
	if (!isSafelyIdle()) {
		scheduleIdleApplyCheck()
		return
	}
	clearIdleRetry()
	otaApplying = true
	let applied = false
	try {
		await applyOtaUpdateNow()
		applied = true
		pendingOtaOrigin.value = ""
	} catch {
		// Keep staged bundle for next cold start or idle retry.
	} finally {
		if (!applied) {
			otaApplying = false
		}
	}
}

async function checkOta() {
	if (
		!active ||
		!hasOtaUpdater() ||
		!auth.user ||
		props.blocked ||
		document.hidden ||
		otaChecking ||
		otaApplying ||
		busy.value
	) {
		return
	}
	const origin = currentServerOrigin() || (await getNativeOrigin())
	if (!origin) {
		return
	}
	otaChecking = true
	try {
		const res = await checkAndStageOtaUpdate()
		if (!active || origin !== currentServerOrigin()) {
			return
		}
		if (res?.status === "ready") {
			pendingOtaOrigin.value = origin
			await tryApplyPendingOta()
		}
	} catch {
		// Silent background OTA check; never disturb cashier when offline.
	} finally {
		otaChecking = false
	}
}

function decisionKey(release) {
	return `ropi-pos-2-apk-update:${currentServerOrigin()}:${release.versionCode}`
}

function canOfferRelease(release) {
	const key = decisionKey(release)
	let decision = dismissed.get(key)
	if (!decision) {
		try {
			decision = globalThis.localStorage?.getItem(key)
		} catch {
			// Fall back to in-memory decisions when storage is restricted.
		}
	}
	return decision !== "closed" && !(Number(decision) > Date.now())
}

async function checkApk() {
	if (
		!active ||
		!hasApkUpdater() ||
		!auth.user ||
		props.blocked ||
		document.hidden ||
		apkChecking ||
		busy.value
	) {
		return
	}
	apkChecking = true
	lastCheckMs = Date.now()
	try {
		const res = await checkNativeApkUpdate()
		if (!active) {
			return
		}
		const release = res?.update || null
		if (release?.versionCode !== updateOffer.value?.versionCode) {
			needsPermission.value = false
			errorMessage.value = ""
		}
		otherDialogOpen.value = hasOpenOverlay()
		updateOffer.value = release && canOfferRelease(release) ? release : null
	} catch {
		// Keep cashier flow uninterrupted if update server is unreachable.
	} finally {
		apkChecking = false
	}
}

function dismiss(snooze = false) {
	if (busy.value || !updateOffer.value) {
		return
	}
	const key = decisionKey(updateOffer.value)
	const value = snooze ? String(Date.now() + SNOOZE_MS) : "closed"
	dismissed.set(key, value)
	try {
		globalThis.localStorage?.setItem(key, value)
	} catch {
		// Ignore storage restriction errors.
	}
	updateOffer.value = null
	needsPermission.value = false
	errorMessage.value = ""
	if (pendingOtaOrigin.value) {
		void tryApplyPendingOta()
	}
}

async function installOffer() {
	if (!updateOffer.value || props.blocked || busy.value) {
		return
	}
	busy.value = true
	errorMessage.value = ""
	try {
		if (needsPermission.value) {
			await openInstallPermissionSettings()
			needsPermission.value = false
			return
		}
		const result = await downloadAndInstallApk()
		needsPermission.value = result?.status === "permission-required"
		if (needsPermission.value) {
			errorMessage.value = t("nativeUpdate.apkPermissionRequired")
		}
	} catch (error) {
		errorMessage.value = error?.message || t("nativeUpdate.apkFailed")
	} finally {
		busy.value = false
	}
}

function runForegroundCheck() {
	if (!active || document.hidden) {
		return
	}
	if (Date.now() - lastCheckMs < FOREGROUND_THROTTLE_MS) {
		return
	}
	void checkApk()
	void checkOta()
}

function onVisibilityChange() {
	if (!document.hidden) {
		runForegroundCheck()
	}
}

watch(
	[
		() => cart.items.length,
		() => cart.pendingAttempt,
		() => auth.shiftDialog?.open,
		() => route.fullPath,
		() => props.blocked,
	],
	() => {
		if (updateOffer.value) {
			otherDialogOpen.value = hasOpenOverlay()
		}
		if (pendingOtaOrigin.value) {
			void tryApplyPendingOta()
		}
	},
)

onMounted(() => {
	if (!isNativeAndroid() || (!hasApkUpdater() && !hasOtaUpdater())) {
		return
	}
	active = true
	void getNativeOrigin().finally(() => {
		if (!active) {
			return
		}
		void checkApk()
		void checkOta()
	})
	intervalId = setInterval(() => {
		void checkApk()
		void checkOta()
	}, RELEASE_CHECK_MS)
	document.addEventListener("visibilitychange", onVisibilityChange)
	window.addEventListener("focus", runForegroundCheck)
	disposeTransportResume = onNativeTransportResume(() => {
		runForegroundCheck()
	})
})

onBeforeUnmount(() => {
	active = false
	clearIdleRetry()
	if (intervalId !== null) {
		clearInterval(intervalId)
		intervalId = null
	}
	document.removeEventListener("visibilitychange", onVisibilityChange)
	window.removeEventListener("focus", runForegroundCheck)
	disposeTransportResume?.()
	disposeTransportResume = null
})
</script>

<style scoped>
.update-dialog-copy {
	margin: 0 0 10px;
	font-size: 14px;
	line-height: 1.5;
	color: var(--v2-ink, #0f172a);
}
.update-dialog-notes {
	margin: 0 0 12px;
	padding: 10px 12px;
	border-radius: 10px;
	background: var(--v2-bg, #f7f9fc);
	border: 1px solid var(--v2-border, #e8eef6);
	font-size: 13px;
	line-height: 1.45;
	color: #475569;
	white-space: pre-wrap;
}
</style>
