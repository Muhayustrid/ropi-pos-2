<template>
	<div v-if="auth.contextError" class="context-error-shell">
		<div class="context-error-card" role="alert" data-context-error>
			<span class="ms context-error-icon" aria-hidden="true">cloud_off</span>
			<h1 class="context-error-title">{{ t("context.errorTitle") }}</h1>
			<p class="context-error-body">{{ auth.contextError }}</p>
			<button
				type="button"
				class="btn btn-primary context-error-retry"
				data-context-retry
				:disabled="retrying"
				@click="retryContext"
			>
				{{ retrying ? t("common.sending") : t("context.retry") }}
			</button>
		</div>
	</div>
	<router-view v-else-if="isPublicRoute" />
	<UpdateRequiredGate
		v-else-if="isUpdateBlocked"
		:installed-version-code="installedApk.versionCode ?? 0"
		:installed-version-name="installedApk.versionName"
		:min-supported-version-code="effectiveMinSupported"
		:can-install="installedApk.canInstall"
		:initial-release="serverApkRelease"
	/>
	<AppShell v-else :on-refresh="handleShellRefresh">
		<router-view :key="pageRefreshKey" />
		<NativeAutoUpdater v-if="isNative && auth.user" :blocked="isUpdateBlocked" />
	</AppShell>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"
import { callGetMethod } from "@/api/client"
import AppShell from "@/components/layout/AppShell.vue"
import NativeAutoUpdater from "@/components/settings/NativeAutoUpdater.vue"
import UpdateRequiredGate from "@/components/ui/UpdateRequiredGate.vue"
import { sanitizeRedirect } from "@/router"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"
import {
	getInstalledApkInfo,
	installNativeBackHandler,
	isNativeAndroid,
} from "@/utils/native/nativeApp"

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const retrying = ref(false)
const routerReady = ref(false)
const pageRefreshKey = ref(0)
const isNative = ref(isNativeAndroid())
const installedApk = reactive({
	versionCode: null,
	versionName: "",
	canInstall: true,
})
const serverMinSupported = ref(0)
const serverForceUpdate = ref(false)
const serverApkRelease = ref(null)

let isMounted = true
let apkCheckSeq = 0
let disposeBackHandler = null

const isPublicRoute = computed(
	() => !route.name || route.name === "Login",
)

const effectiveMinSupported = computed(() => {
	const settingsMin = parsePositiveInt(
		auth.settings?.min_supported_apk_version_code,
	)
	return Math.max(settingsMin, serverMinSupported.value)
})

const isUpdateBlocked = computed(() => {
	if (!isNative.value || isPublicRoute.value || !auth.user) {
		return false
	}
	if (serverForceUpdate.value) {
		return true
	}
	return (
		installedApk.versionCode !== null &&
		effectiveMinSupported.value > 0 &&
		installedApk.versionCode < effectiveMinSupported.value
	)
})

function parsePositiveInt(value) {
	const numeric = Number(value)
	return Number.isInteger(numeric) && numeric > 0 ? numeric : 0
}

function setBootReadyDataset(isReady) {
	if (typeof document === "undefined" || !document.documentElement) {
		return
	}
	document.documentElement.dataset.pos2Ready = isReady ? "ready" : "loading"
}

async function refreshNativeApkStatus() {
	if (!isNativeAndroid()) {
		isNative.value = false
		return
	}
	isNative.value = true
	const seq = ++apkCheckSeq
	if (installedApk.versionCode === null) {
		try {
			const info = await getInstalledApkInfo()
			if (!isMounted || seq !== apkCheckSeq) {
				return
			}
			const parsedCode = parsePositiveInt(info?.versionCode)
			if (parsedCode > 0) {
				installedApk.versionCode = parsedCode
			}
			installedApk.versionName = String(info?.versionName || "")
			installedApk.canInstall = info?.canInstall !== false
		} catch {
			// Keep gate non-crashing if ApkUpdater is unavailable in partial native stubs.
		}
	}
	if (!auth.user || !isMounted || seq !== apkCheckSeq) {
		return
	}
	try {
		const args =
			installedApk.versionCode !== null
				? { current_version_code: installedApk.versionCode }
				: {}
		const res = await callGetMethod("ropi_pos_2.api.updates.check_apk_update", args)
		if (!isMounted || seq !== apkCheckSeq) {
			return
		}
		serverMinSupported.value = parsePositiveInt(res?.min_supported_apk_version_code)
		serverForceUpdate.value = Boolean(res?.force_update)
		serverApkRelease.value = res?.release || null
	} catch {
		// Fall back to auth.settings.min_supported_apk_version_code when offline.
	}
}

watch(
	[routerReady, () => auth.initialized, () => auth.contextError],
	([ready, initialized, contextError]) => {
		setBootReadyDataset(ready && initialized && !contextError)
	},
	{ immediate: true },
)

watch(
	() => auth.user?.name || "",
	(username) => {
		if (!username) {
			apkCheckSeq += 1
			serverMinSupported.value = 0
			serverForceUpdate.value = false
			serverApkRelease.value = null
			return
		}
		void refreshNativeApkStatus()
	},
)

onMounted(() => {
	disposeBackHandler = installNativeBackHandler(router)
	Promise.resolve(router.isReady()).finally(() => {
		if (isMounted) {
			routerReady.value = true
		}
	})
	if (isNativeAndroid()) {
		void refreshNativeApkStatus()
	}
})

onBeforeUnmount(() => {
	isMounted = false
	apkCheckSeq += 1
	disposeBackHandler?.()
	disposeBackHandler = null
})

async function handleShellRefresh() {
	try {
		await auth.loadContext()
	} catch {
		// Context error surface is handled by auth store.
	}
	if (!isMounted) {
		return
	}
	if (isNativeAndroid() && auth.user) {
		void refreshNativeApkStatus()
	}
	if (!auth.contextError) {
		pageRefreshKey.value += 1
	}
}

async function retryContext() {
	if (retrying.value) {
		return
	}
	retrying.value = true
	try {
		const payload = await auth.loadContext()
		if (!payload && !auth.user && route.name !== "Login") {
			await router.replace({
				name: "Login",
				query: { "redirect-to": route.fullPath },
			})
		} else if (payload && route.name === "Login") {
			await router.replace(sanitizeRedirect(route.query["redirect-to"]) || "/")
		} else if (payload && route.meta?.roles && !auth.canAccess(route.meta.roles)) {
			await router.replace("/")
		}
	} catch (error) {
		auth.contextError = error?.message || t("context.loadFailed")
	} finally {
		retrying.value = false
	}
}
</script>

<style scoped>
.context-error-shell {
	min-height: 100vh;
	min-height: 100dvh;
	display: flex;
	align-items: center;
	justify-content: center;
	padding: 24px;
	background: var(--v2-bg, #f7f9fc);
	color: var(--v2-ink, #0f172a);
}
.context-error-card {
	width: min(440px, 100%);
	padding: 32px 24px;
	border-radius: 16px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	box-shadow: 0 12px 32px rgba(15, 23, 42, 0.08);
	text-align: center;
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: 12px;
}
.context-error-icon {
	font-size: 40px;
	color: var(--danger, #ef4444);
}
.context-error-title {
	margin: 0;
	font-size: 20px;
	font-weight: 700;
}
.context-error-body {
	margin: 0;
	font-size: 14px;
	color: var(--v2-muted, #64748b);
	line-height: 1.5;
}
.context-error-retry {
	margin-top: 8px;
	min-height: 44px;
	padding: 0 24px;
}
</style>
