<template>
	<section class="native-update-card" data-native-update-card>
		<h3 class="section-heading">{{ t("nativeUpdate.title") }}</h3>

		<div class="update-summary">
			<div class="summary-row">
				<span class="summary-label">{{ t("nativeUpdate.versionLabel") }}</span>
				<strong class="summary-value tabular-nums" data-native-installed-version>{{ installedVersionLabel }}</strong>
			</div>
			<div v-if="apkOffer" class="summary-row" data-native-available-row>
				<span class="summary-label">{{ t("nativeUpdate.availableLabel") }}</span>
				<strong class="summary-value tabular-nums" data-native-available-version>v{{ apkOffer.versionName }}</strong>
			</div>
		</div>

		<p v-if="apkOffer?.notes" class="update-notes" data-native-release-notes>
			{{ apkOffer.notes }}
		</p>

		<p v-if="apkOffer" class="update-hint">
			{{ t("nativeUpdate.updateReadyNote") }}
		</p>

		<p v-else-if="statusMessage" class="update-status" data-native-update-status>
			{{ statusMessage }}
		</p>

		<div class="update-actions">
			<button
				type="button"
				class="btn action-btn"
				:class="apkOffer ? 'btn-secondary' : 'btn-primary'"
				data-native-check-update
				data-native-check-apk
				:disabled="busy"
				@click="checkUpdate"
			>
				<span class="ms" aria-hidden="true">refresh</span>
				<span>{{ busyPhase === "check" ? t("nativeUpdate.checkingUpdate") : t("nativeUpdate.checkUpdate") }}</span>
			</button>

			<button
				v-if="apkOffer"
				type="button"
				class="btn btn-primary action-btn"
				data-native-install-apk
				:disabled="busy"
				@click="installApk"
			>
				<span>{{ busyPhase === "install" ? t("nativeUpdate.dialogPreparing") : t("nativeUpdate.installUpdate") }}</span>
			</button>

			<button
				v-if="needsPermission"
				type="button"
				class="btn btn-secondary action-btn"
				data-native-open-permission
				:disabled="busy"
				@click="openPermission"
			>
				<span class="ms" aria-hidden="true">settings</span>
				<span>{{ t("nativeUpdate.openInstallPermission") }}</span>
			</button>
		</div>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"
import { t } from "@/utils/i18n"
import {
	checkAndStageOtaUpdate,
	checkNativeApkUpdate,
	downloadAndInstallApk,
	getCapacitorPlugin,
	getInstalledApkInfo,
	openInstallPermissionSettings,
} from "@/utils/native/nativeApp"

const emit = defineEmits(["notice"])

const busyPhase = ref("")
const busy = computed(() => Boolean(busyPhase.value))
const apkInfo = ref(null)
const apkOffer = ref(null)
const needsPermission = ref(false)
const statusMessage = ref("")
let isMounted = true

const installedVersionLabel = computed(() => {
	const name = String(apkInfo.value?.versionName || "").trim()
	return name ? `v${name}` : "-"
})

function isPermissionRequiredResult(res) {
	return res?.status === "permission-required" || res?.code === "PERMISSION_REQUIRED"
}

async function loadInstalledInfo() {
	try {
		const info = await getInstalledApkInfo()
		if (isMounted && info) {
			apkInfo.value = info
			if (needsPermission.value && info.canInstall === true) {
				needsPermission.value = false
			}
		}
	} catch {
		// Partial native environments may omit ApkUpdater.
	}
}

async function checkOtaSilently() {
	const plugin = getCapacitorPlugin("WebBundleUpdater")
	if (!plugin || typeof plugin.checkAndStage !== "function") {
		return null
	}
	try {
		return await checkAndStageOtaUpdate()
	} catch {
		// Silent background OTA check should never block or surface errors during update check.
		return null
	}
}

async function checkUpdate() {
	if (busy.value) {
		return
	}
	busyPhase.value = "check"
	statusMessage.value = ""
	try {
		const [apkOutcome, otaOutcome] = await Promise.allSettled([
			checkNativeApkUpdate(),
			checkOtaSilently(),
		])
		if (!isMounted) {
			return
		}
		if (apkOutcome.status === "rejected") {
			apkOffer.value = null
			needsPermission.value = false
			emit("notice", {
				type: "error",
				message: apkOutcome.reason?.message || t("nativeUpdate.apkFailed"),
			})
			return
		}

		const apkRes = apkOutcome.value
		if (apkRes?.installedVersionName) {
			apkInfo.value = {
				...(apkInfo.value || {}),
				versionName: apkRes.installedVersionName,
				versionCode: apkRes.installedVersionCode ?? apkInfo.value?.versionCode,
			}
		}

		const offer = apkRes?.update || null
		apkOffer.value = offer
		needsPermission.value = false

		if (offer) {
			return
		}

		const otaRes = otaOutcome.status === "fulfilled" ? otaOutcome.value : null
		if (otaRes?.status === "ready") {
			statusMessage.value = t("nativeUpdate.otaUpdatedReload")
			emit("notice", { type: "success", message: t("nativeUpdate.otaUpdatedReload") })
			return
		}

		statusMessage.value = t("nativeUpdate.upToDate")
		emit("notice", { type: "info", message: t("nativeUpdate.upToDate") })
	} finally {
		if (isMounted) {
			busyPhase.value = ""
		}
	}
}

async function installApk() {
	if (busy.value || !apkOffer.value) {
		return
	}
	busyPhase.value = "install"
	try {
		const res = await downloadAndInstallApk()
		if (!isMounted) {
			return
		}
		if (isPermissionRequiredResult(res)) {
			needsPermission.value = true
			emit("notice", {
				type: "warning",
				message: t("nativeUpdate.apkPermissionRequired"),
			})
			return
		}
		needsPermission.value = false
		emit("notice", {
			type: "success",
			message: t("nativeUpdate.apkInstallerOpened"),
		})
	} catch (error) {
		if (!isMounted) {
			return
		}
		if (isPermissionRequiredResult(error)) {
			needsPermission.value = true
			emit("notice", {
				type: "warning",
				message: t("nativeUpdate.apkPermissionRequired"),
			})
			return
		}
		emit("notice", {
			type: "error",
			message: error?.message || t("nativeUpdate.apkFailed"),
		})
	} finally {
		if (isMounted) {
			busyPhase.value = ""
		}
	}
}

async function openPermission() {
	if (busy.value) {
		return
	}
	busyPhase.value = "permission"
	try {
		await openInstallPermissionSettings()
		if (!isMounted) {
			return
		}
		emit("notice", {
			type: "info",
			message: t("nativeUpdate.apkPermissionOpened"),
		})
	} catch (error) {
		if (!isMounted) {
			return
		}
		emit("notice", {
			type: "error",
			message: error?.message || t("nativeUpdate.apkFailed"),
		})
	} finally {
		if (isMounted) {
			busyPhase.value = ""
		}
	}
}

function refreshOnFocus() {
	if (needsPermission.value) {
		void loadInstalledInfo()
	}
}

function refreshOnVisibility() {
	if (document.visibilityState === "visible") {
		refreshOnFocus()
	}
}

onMounted(() => {
	void loadInstalledInfo()
	window.addEventListener("focus", refreshOnFocus)
	document.addEventListener("visibilitychange", refreshOnVisibility)
})

onBeforeUnmount(() => {
	isMounted = false
	window.removeEventListener("focus", refreshOnFocus)
	document.removeEventListener("visibilitychange", refreshOnVisibility)
})
</script>

<style scoped>
.native-update-card {
	margin-top: 20px;
	padding-top: 18px;
	border-top: 1px solid var(--v2-border, #e2e8f0);
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.section-heading {
	margin: 0;
	font-size: 15.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.update-summary {
	display: flex;
	flex-direction: column;
}
.summary-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 16px;
	padding: 9px 0;
	border-bottom: 1px solid var(--v2-border, #e2e8f0);
	font-size: 13.5px;
	min-width: 0;
}
.summary-row:last-child {
	border-bottom: 0;
}
.summary-label {
	color: #475569;
}
.summary-value {
	color: var(--v2-ink, #0f172a);
	font-weight: 600;
	text-align: right;
	min-width: 0;
	overflow-wrap: anywhere;
}
.update-notes {
	margin: 0;
	font-size: 13px;
	line-height: 1.5;
	color: #334155;
	white-space: pre-wrap;
	overflow-wrap: anywhere;
}
.update-hint,
.update-status {
	margin: 0;
	font-size: 12.5px;
	line-height: 1.45;
	color: #475569;
}
.update-actions {
	display: flex;
	flex-wrap: wrap;
	align-items: center;
	gap: 10px;
}
.action-btn {
	min-height: 44px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	cursor: pointer;
}
.action-btn:disabled {
	cursor: not-allowed;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.update-actions {
		flex-direction: column;
		align-items: stretch;
	}
	.action-btn {
		width: 100%;
	}
}
</style>
