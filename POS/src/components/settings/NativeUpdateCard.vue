<template>
	<div class="native-update-card" data-native-update-card>
		<div class="section-header">
			<h3 class="section-heading">{{ t("nativeUpdate.title") }}</h3>
			<p class="section-subtitle">{{ t("nativeUpdate.subtitle") }}</p>
		</div>

		<div class="status-grid">
			<div class="status-item">
				<span class="status-label">{{ t("nativeUpdate.apkVersionLabel") }}</span>
				<strong class="status-value tabular-nums">{{ apkVersionSummary }}</strong>
			</div>
			<div class="status-item">
				<span class="status-label">{{ t("nativeUpdate.otaStatusLabel") }}</span>
				<strong class="status-value">{{ otaStatusSummary }}</strong>
			</div>
		</div>

		<p v-if="otaStatus?.pendingBundleId" class="pending-note">
			{{
				t("nativeUpdate.otaPending", {
					bundle: otaStatus.pendingBundleId,
				})
			}}
		</p>

		<div class="update-actions">
			<button
				type="button"
				class="btn btn-secondary action-btn"
				data-native-check-apk
				:disabled="busy"
				@click="checkApk"
			>
				<span class="ms" aria-hidden="true">sync</span>
				<span>{{ t("nativeUpdate.checkApk") }}</span>
			</button>
			<button
				v-if="apkOffer"
				type="button"
				class="btn btn-primary action-btn"
				data-native-install-apk
				:disabled="busy"
				@click="installApk"
			>
				<span class="ms" aria-hidden="true">download</span>
				<span>{{ t("nativeUpdate.installApk") }}</span>
			</button>
			<button
				v-if="needsPermission || apkInfo?.canInstall === false"
				type="button"
				class="btn btn-secondary action-btn"
				data-native-open-permission
				:disabled="busy"
				@click="openPermission"
			>
				<span class="ms" aria-hidden="true">settings</span>
				<span>{{ t("nativeUpdate.openInstallPermission") }}</span>
			</button>
			<button
				type="button"
				class="btn btn-secondary action-btn"
				data-native-check-ota
				:disabled="busy"
				@click="checkOta"
			>
				<span class="ms" aria-hidden="true">refresh</span>
				<span>{{ t("nativeUpdate.checkOta") }}</span>
			</button>
			<button
				v-if="canApplyOta"
				type="button"
				class="btn btn-primary action-btn"
				data-native-apply-ota
				:disabled="busy"
				@click="applyOta"
			>
				<span class="ms" aria-hidden="true">check_circle</span>
				<span>{{ t("nativeUpdate.applyOta") }}</span>
			</button>
			<button
				type="button"
				class="btn btn-secondary action-btn"
				data-native-reset-ota
				:disabled="busy"
				@click="resetConfirmOpen = true"
			>
				<span class="ms" aria-hidden="true">replay</span>
				<span>{{ t("nativeUpdate.resetOta") }}</span>
			</button>
		</div>

		<ConfirmDialog
			v-if="resetConfirmOpen"
			:title="t('nativeUpdate.otaResetTitle')"
			:message="t('nativeUpdate.otaResetMessage')"
			:confirm-label="t('nativeUpdate.resetOta')"
			tone="danger"
			:loading="busy"
			@confirm="confirmResetOta"
			@close="resetConfirmOpen = false"
		/>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import { t } from "@/utils/i18n"
import { formatByteSize } from "@/utils/masterHelpers"
import {
	applyOtaUpdateNow,
	checkAndStageOtaUpdate,
	checkNativeApkUpdate,
	downloadAndInstallApk,
	getInstalledApkInfo,
	getOtaStatus,
	openInstallPermissionSettings,
	resetOtaToBuiltIn,
} from "@/utils/native/nativeApp"

const emit = defineEmits(["notice"])

const busy = ref(false)
const apkInfo = ref(null)
const apkOffer = ref(null)
const needsPermission = ref(false)
const otaStatus = ref(null)
const otaReadyBundle = ref("")
const resetConfirmOpen = ref(false)
let isMounted = true

const apkVersionSummary = computed(() => {
	if (!apkInfo.value) {
		return "—"
	}
	const code = apkInfo.value.versionCode ?? "?"
	return apkInfo.value.versionName
		? `v${apkInfo.value.versionName} (${code})`
		: `Kode ${code}`
})

const otaStatusSummary = computed(() => {
	if (!otaStatus.value) {
		return "—"
	}
	if (otaStatus.value.isUsingOta && otaStatus.value.activeBundleId) {
		return t("nativeUpdate.otaModeOta", {
			bundle: otaStatus.value.activeBundleId,
		})
	}
	return t("nativeUpdate.otaModeBuiltIn")
})

const canApplyOta = computed(() =>
	Boolean(otaReadyBundle.value || otaStatus.value?.pendingBundleId),
)

async function loadStatus() {
	try {
		const info = await getInstalledApkInfo()
		if (isMounted) {
			apkInfo.value = info
		}
	} catch {
		// Partial native environments may omit ApkUpdater.
	}
	try {
		const status = await getOtaStatus()
		if (isMounted) {
			otaStatus.value = status
		}
	} catch {
		// Partial native environments may omit WebBundleUpdater.
	}
}

async function checkApk() {
	if (busy.value) {
		return
	}
	busy.value = true
	try {
		const res = await checkNativeApkUpdate()
		if (!isMounted) {
			return
		}
		apkOffer.value = res?.update || null
		if (!apkOffer.value) {
			emit("notice", { type: "info", message: t("nativeUpdate.apkUpToDate") })
			return
		}
		emit("notice", {
			type: "success",
			message: t("nativeUpdate.apkAvailable", {
				version: apkOffer.value.versionName,
				code: apkOffer.value.versionCode,
				size: formatByteSize(apkOffer.value.sizeBytes),
			}),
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
			busy.value = false
		}
	}
}

async function installApk() {
	if (busy.value) {
		return
	}
	busy.value = true
	try {
		const res = await downloadAndInstallApk()
		if (!isMounted) {
			return
		}
		if (res?.status === "permission-required") {
			needsPermission.value = true
			emit("notice", {
				type: "warning",
				message: t("nativeUpdate.apkPermissionRequired"),
			})
			return
		}
		emit("notice", {
			type: "success",
			message: t("nativeUpdate.apkInstallerOpened"),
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
			busy.value = false
		}
	}
}

async function openPermission() {
	if (busy.value) {
		return
	}
	busy.value = true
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
			busy.value = false
		}
	}
}

async function checkOta() {
	if (busy.value) {
		return
	}
	busy.value = true
	try {
		const res = await checkAndStageOtaUpdate()
		if (!isMounted) {
			return
		}
		const state = res?.status || ""
		if (state === "ready") {
			otaReadyBundle.value = res.bundleId || "pending"
			emit("notice", {
				type: "success",
				message: t("nativeUpdate.otaReady", {
					bundle: res.bundleId || "",
					size: formatByteSize(res.sizeBytes || 0),
				}),
			})
		} else if (state === "up-to-date") {
			emit("notice", { type: "info", message: t("nativeUpdate.otaUpToDate") })
		} else if (state === "none") {
			emit("notice", { type: "info", message: t("nativeUpdate.otaNone") })
		} else if (state === "busy") {
			emit("notice", { type: "info", message: t("nativeUpdate.otaBusy") })
		} else if (state === "skipped-failed") {
			emit("notice", {
				type: "warning",
				message: t("nativeUpdate.otaSkippedFailed"),
			})
		} else if (state === "native-upgrade-required") {
			emit("notice", {
				type: "warning",
				message: t("nativeUpdate.otaNativeRequired", {
					code: res.minNativeVersionCode ?? 1,
				}),
			})
		}
		await loadStatus()
	} catch (error) {
		if (!isMounted) {
			return
		}
		emit("notice", {
			type: "error",
			message: error?.message || t("nativeUpdate.otaFailed"),
		})
	} finally {
		if (isMounted) {
			busy.value = false
		}
	}
}

async function applyOta() {
	if (busy.value) {
		return
	}
	busy.value = true
	try {
		await applyOtaUpdateNow()
		if (!isMounted) {
			return
		}
		emit("notice", { type: "info", message: t("nativeUpdate.otaApplied") })
	} catch (error) {
		if (!isMounted) {
			return
		}
		emit("notice", {
			type: "error",
			message: error?.message || t("nativeUpdate.otaFailed"),
		})
	} finally {
		if (isMounted) {
			busy.value = false
		}
	}
}

async function confirmResetOta() {
	if (busy.value) {
		return
	}
	busy.value = true
	try {
		await resetOtaToBuiltIn()
		if (!isMounted) {
			return
		}
		resetConfirmOpen.value = false
		otaReadyBundle.value = ""
		emit("notice", { type: "success", message: t("nativeUpdate.otaResetDone") })
		await loadStatus()
	} catch (error) {
		if (!isMounted) {
			return
		}
		resetConfirmOpen.value = false
		emit("notice", {
			type: "error",
			message: error?.message || t("nativeUpdate.otaFailed"),
		})
	} finally {
		if (isMounted) {
			busy.value = false
		}
	}
}

onMounted(() => {
	void loadStatus()
})

onBeforeUnmount(() => {
	isMounted = false
})
</script>

<style scoped>
.native-update-card {
	margin-top: 20px;
	padding-top: 18px;
	border-top: 1px solid var(--v2-border, #e8eef6);
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.section-header {
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.section-heading {
	margin: 0;
	font-size: 15px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.section-subtitle {
	margin: 0;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.status-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 10px;
}
.status-item {
	padding: 10px 12px;
	border-radius: 12px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-bg, #f7f9fc);
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.status-label {
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
}
.status-value {
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.pending-note {
	margin: 0;
	font-size: 12.5px;
	color: var(--primary, #0070cc);
	font-weight: 600;
}
.update-actions {
	display: flex;
	flex-wrap: wrap;
	gap: 8px;
}
.action-btn {
	min-height: 40px;
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.status-grid {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn {
		min-height: 44px;
	}
}
</style>
