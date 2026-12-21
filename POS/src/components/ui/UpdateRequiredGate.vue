<template>
	<div
		class="update-gate-shell"
		role="alertdialog"
		aria-modal="true"
		aria-labelledby="update-gate-title"
		data-update-required-gate
	>
		<div class="update-gate-card">
			<span class="ms update-gate-icon" aria-hidden="true">install_mobile</span>
			<h1 id="update-gate-title" class="update-gate-title">
				{{ t("nativeUpdate.gateTitle") }}
			</h1>
			<p class="update-gate-body">{{ t("nativeUpdate.gateSubtitle") }}</p>

			<div class="version-compare">
				<div class="version-pill">
					<span class="version-pill-label">{{ t("nativeUpdate.gateInstalled") }}</span>
					<strong class="version-pill-value tabular-nums">
						{{ installedSummary }}
					</strong>
				</div>
				<div class="version-pill version-pill-required">
					<span class="version-pill-label">{{ t("nativeUpdate.gateMinimum") }}</span>
					<strong class="version-pill-value tabular-nums">
						{{ t("nativeUpdate.gateCodeLabel", { code: minSupportedVersionCode }) }}
					</strong>
				</div>
			</div>

			<div v-if="offer" class="offer-card" data-update-gate-offer>
				<div class="offer-header">
					<span class="offer-title">{{ t("nativeUpdate.gateOfferTitle") }}</span>
					<strong class="offer-version tabular-nums">
						v{{ offer.versionName }} ({{ offer.versionCode }})
					</strong>
				</div>
				<div v-if="offer.sizeBytes > 0" class="offer-meta tabular-nums">
					{{ formatByteSize(offer.sizeBytes) }}
				</div>
				<p v-if="offer.releaseNotes" class="offer-notes">
					{{ offer.releaseNotes }}
				</p>
			</div>

			<NoticeBanner
				v-if="status.message"
				:type="status.type"
				:inline="true"
				:dismissible="false"
				:message="status.message"
				class="gate-notice"
			/>

			<div class="gate-actions">
				<button
					type="button"
					class="btn btn-primary gate-btn"
					data-check-install-update
					:disabled="busy"
					@click="checkAndInstall"
				>
					<span class="ms" aria-hidden="true">download</span>
					<span>
						{{
							busy
								? t("common.sending")
								: t("nativeUpdate.gateActionCheckInstall")
						}}
					</span>
				</button>
				<button
					v-if="needsPermission || !canInstall"
					type="button"
					class="btn btn-secondary gate-btn"
					data-open-install-permission
					:disabled="busy"
					@click="openPermissions"
				>
					<span class="ms" aria-hidden="true">settings</span>
					<span>{{ t("nativeUpdate.openInstallPermission") }}</span>
				</button>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { t } from "@/utils/i18n"
import { formatByteSize } from "@/utils/masterHelpers"
import {
	checkNativeApkUpdate,
	downloadAndInstallApk,
	openInstallPermissionSettings,
} from "@/utils/native/nativeApp"

const props = defineProps({
	installedVersionCode: { type: Number, required: true },
	installedVersionName: { type: String, default: "" },
	minSupportedVersionCode: { type: Number, required: true },
	canInstall: { type: Boolean, default: true },
	initialRelease: { type: Object, default: null },
})

const busy = ref(false)
const needsPermission = ref(false)
const offer = ref(normalizeRelease(props.initialRelease))
const status = reactive({ type: "info", message: "" })
let isMounted = true

watch(
	() => props.initialRelease,
	(next) => {
		const nextOffer = normalizeRelease(next)
		if (
			nextOffer &&
			(!offer.value || nextOffer.versionCode > offer.value.versionCode)
		) {
			offer.value = nextOffer
		}
	},
)

const installedSummary = computed(() => {
	if (!Number.isFinite(props.installedVersionCode) || props.installedVersionCode < 1) {
		return "—"
	}
	const codeLabel = t("nativeUpdate.gateCodeLabel", {
		code: props.installedVersionCode,
	})
	return props.installedVersionName
		? `v${props.installedVersionName} (${codeLabel})`
		: codeLabel
})

function normalizeRelease(raw) {
	if (!raw || typeof raw !== "object") {
		return null
	}
	const versionName = raw.versionName ?? raw.version_name ?? ""
	const versionCode = Number(raw.versionCode ?? raw.version_code ?? 0)
	const sizeBytes = Number(raw.sizeBytes ?? raw.size_bytes ?? 0)
	const releaseNotes = String(raw.notes ?? raw.release_notes ?? "").trim()
	if (!versionName || !Number.isFinite(versionCode) || versionCode < 1) {
		return null
	}
	return {
		versionName: String(versionName),
		versionCode,
		sizeBytes: Number.isFinite(sizeBytes) && sizeBytes > 0 ? sizeBytes : 0,
		releaseNotes,
	}
}

async function checkAndInstall() {
	if (busy.value) {
		return
	}
	busy.value = true
	status.message = ""
	try {
		const checked = await checkNativeApkUpdate()
		if (!isMounted) {
			return
		}
		const nextOffer = normalizeRelease(checked?.update)
		offer.value = nextOffer
		if (!nextOffer) {
			status.type = "warning"
			status.message = t("nativeUpdate.gateNoRelease")
			return
		}
		const installResult = await downloadAndInstallApk()
		if (!isMounted) {
			return
		}
		if (installResult?.status === "permission-required") {
			needsPermission.value = true
			status.type = "warning"
			status.message = t("nativeUpdate.apkPermissionRequired")
			return
		}
		status.type = "success"
		status.message = t("nativeUpdate.apkInstallerOpened")
	} catch (error) {
		if (!isMounted) {
			return
		}
		status.type = "error"
		status.message = error?.message || t("nativeUpdate.apkFailed")
	} finally {
		if (isMounted) {
			busy.value = false
		}
	}
}

async function openPermissions() {
	if (busy.value) {
		return
	}
	busy.value = true
	try {
		await openInstallPermissionSettings()
		if (!isMounted) {
			return
		}
		status.type = "info"
		status.message = t("nativeUpdate.apkPermissionOpened")
	} catch (error) {
		if (!isMounted) {
			return
		}
		status.type = "error"
		status.message = error?.message || t("nativeUpdate.apkFailed")
	} finally {
		if (isMounted) {
			busy.value = false
		}
	}
}

onBeforeUnmount(() => {
	isMounted = false
})
</script>

<style scoped>
.update-gate-shell {
	min-height: 100vh;
	min-height: 100dvh;
	display: flex;
	align-items: center;
	justify-content: center;
	padding: 24px;
	background: var(--v2-bg, #f7f9fc);
	color: var(--v2-ink, #0f172a);
}
.update-gate-card {
	width: min(460px, 100%);
	padding: 32px 24px;
	border-radius: 16px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	box-shadow: 0 12px 32px rgba(15, 23, 42, 0.08);
	text-align: center;
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: 14px;
}
.update-gate-icon {
	font-size: 44px;
	color: var(--primary, #0070cc);
}
.update-gate-title {
	margin: 0;
	font-size: 20px;
	font-weight: 700;
}
.update-gate-body {
	margin: 0;
	font-size: 14px;
	line-height: 1.5;
	color: var(--v2-muted, #64748b);
}
.version-compare {
	width: 100%;
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 10px;
}
.version-pill {
	padding: 10px 12px;
	border-radius: 12px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-bg, #f7f9fc);
	display: flex;
	flex-direction: column;
	gap: 4px;
	text-align: left;
}
.version-pill-required {
	border-color: var(--primary, #0070cc);
	background: var(--primary-light, #eaf2fb);
}
.version-pill-label {
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
}
.version-pill-value {
	font-size: 13.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.offer-card {
	width: 100%;
	padding: 12px 14px;
	border-radius: 12px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-bg, #f7f9fc);
	text-align: left;
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.offer-header {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
}
.offer-title {
	font-size: 12px;
	font-weight: 600;
	color: var(--v2-muted, #64748b);
}
.offer-version {
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.offer-meta {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.offer-notes {
	margin: 4px 0 0;
	font-size: 13px;
	line-height: 1.45;
	color: var(--v2-ink, #0f172a);
	white-space: pre-wrap;
}
.gate-notice {
	width: 100%;
	text-align: left;
}
.gate-actions {
	width: 100%;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.gate-btn {
	width: 100%;
	min-height: 44px;
	justify-content: center;
	display: inline-flex;
	align-items: center;
	gap: 8px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 420px) {
	.version-compare {
		grid-template-columns: minmax(0, 1fr);
	}
}
</style>
