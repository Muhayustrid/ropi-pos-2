<template>
	<div class="apk-tab">
		<div class="apk-header">
			<div>
				<h2 class="section-heading">{{ t("settings.apkTitle") }}</h2>
				<p class="section-subtitle">{{ t("settings.apkHint") }}</p>
			</div>
			<div class="apk-header-actions">
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-refresh-apk-releases
					:disabled="loading || actionBusy"
					@click="loadReleases"
				>
					<span class="ms" aria-hidden="true">refresh</span>
					<span>{{ t("common.refresh") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-upload-apk-release
					:disabled="actionBusy || isNative"
					:title="isNative ? t('settings.apkUploadWebOnly') : t('settings.apkUploadBtn')"
					@click="openUploadDialog"
				>
					<span class="ms" aria-hidden="true">cloud_upload</span>
					<span>{{ t("settings.apkUploadBtn") }}</span>
				</button>
			</div>
		</div>

		<NoticeBanner
			v-if="loadError"
			type="error"
			:inline="true"
			:message="loadError"
			@close="loadError = ''"
		/>
		<div v-if="loadError && !loading" class="retry-row">
			<button
				type="button"
				class="btn btn-secondary action-btn"
				data-retry-apk-releases
				@click="loadReleases"
			>
				<span class="ms" aria-hidden="true">refresh</span>
				<span>{{ t("context.retry") }}</span>
			</button>
		</div>

		<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
		<DataTable
			v-else-if="releases.length"
			:rows="releases"
			:columns="columns"
			row-key="name"
			wrapper-class="apk-table-wrap"
		>
			<template #cell-version_name="{ row }">
				<span class="version-name">{{ row.version_name }}</span>
			</template>
			<template #cell-version_code="{ row }">
				<span class="tabular-nums">{{ row.version_code }}</span>
			</template>
			<template #cell-size_bytes="{ row }">
				<span class="tabular-nums">{{ formatByteSize(row.size_bytes) }}</span>
			</template>
			<template #cell-sha256="{ row }">
				<div class="sha-cell">
					<code
						class="sha-code"
						:title="row.sha256"
					>
						{{ truncateSha(row.sha256) }}
					</code>
					<button
						v-if="row.sha256"
						type="button"
						class="icon-action-btn"
						data-copy-sha
						:aria-label="t('settings.apkCopySha')"
						:title="t('settings.apkCopySha')"
						@click="copySha(row.sha256)"
					>
						<span class="ms" aria-hidden="true">content_copy</span>
					</button>
				</div>
			</template>
			<template #cell-min_ota_compatible="{ row }">
				<span class="tabular-nums">{{ row.min_ota_compatible }}</span>
			</template>
			<template #cell-status="{ row }">
				<StatusBadge
					:label="
						Number(row.is_published)
							? t('settings.apkStatusPublished')
							: t('settings.apkStatusDraft')
					"
					:tone="Number(row.is_published) ? 'green' : 'gray'"
				/>
			</template>
			<template #cell-published_at="{ row }">
				<span class="muted-cell">
					{{ row.published_at ? formatDateTime(row.published_at) : "-" }}
				</span>
			</template>
			<template #cell-release_notes="{ row }">
				<span class="notes-cell" :title="row.release_notes || ''">
					{{ row.release_notes || "-" }}
				</span>
			</template>
			<template #cell-actions="{ row }">
				<div class="row-actions">
					<button
						v-if="!Number(row.is_published)"
						type="button"
						class="btn btn-primary row-btn"
						data-publish-apk
						:disabled="actionBusy"
						@click="publishTarget = row"
					>
						<span class="ms" aria-hidden="true">check_circle</span>
						<span>{{ t("settings.apkActionPublish") }}</span>
					</button>
					<button
						v-else
						type="button"
						class="btn btn-secondary row-btn"
						data-download-apk
						:disabled="actionBusy || isNative || !isLatestPublished(row)"
						:title="downloadButtonTitle(row)"
						@click="downloadRelease(row)"
					>
						<span class="ms" aria-hidden="true">download</span>
						<span>{{ t("settings.apkActionDownload") }}</span>
					</button>
					<button
						v-if="!Number(row.is_published)"
						type="button"
						class="btn btn-danger row-btn"
						data-delete-apk
						:disabled="actionBusy"
						@click="deleteTarget = row"
					>
						<span class="ms" aria-hidden="true">delete</span>
						<span>{{ t("settings.apkActionDelete") }}</span>
					</button>
				</div>
			</template>
		</DataTable>
		<div v-else-if="!loadError" class="apk-empty">
			<EmptyState
				icon="install_mobile"
				:title="t('settings.apkEmptyTitle')"
				:message="t('settings.apkEmptyBody')"
			/>
		</div>

		<FormPageSheet
			v-if="uploadOpen"
			:title="t('settings.apkUploadTitle')"
			max-width="720px"
			:busy="actionBusy"
			data-apk-upload-dialog
			@close="closeUploadDialog"
		>
			<template #actions>
				<button
					type="submit"
					form="apk-upload-form"
					class="btn btn-primary action-btn"
					data-submit-apk-upload
					:disabled="actionBusy"
				>
					<span class="ms" aria-hidden="true">upload</span>
					<span>
						{{
							actionBusy
								? t("settings.apkUploading")
								: t("settings.apkUploadBtn")
						}}
					</span>
				</button>
			</template>

			<form
				id="apk-upload-form"
				class="upload-form"
				data-apk-upload-form
				novalidate
				@submit.prevent="submitUpload"
			>
				<NoticeBanner
					v-if="uploadError"
					type="error"
					:inline="true"
					:message="uploadError"
					@close="uploadError = ''"
				/>

				<div class="form-field">
					<label for="apk-file-input" class="form-label">
						{{ t("settings.apkFileLabel") }} <span class="required">*</span>
					</label>
					<input
						id="apk-file-input"
						ref="fileInputRef"
						type="file"
						accept=".apk,application/vnd.android.package-archive"
						class="form-input field-control"
						data-apk-file
						:disabled="actionBusy"
						@change="handleFileChange"
					/>
					<span class="file-meta">
						{{ t("settings.apkFileHint") }}
					</span>
				</div>

				<div v-if="inspecting" class="apk-inspect-status" data-apk-inspecting>
					{{ t("settings.apkInspecting") }}
				</div>

				<div
					v-else-if="detectedMeta?.manifest_detected"
					class="apk-detected-card"
					data-apk-detected-card
				>
					<div class="apk-detected-head">
						<span class="ms apk-detected-icon" aria-hidden="true">check_circle</span>
						<div class="apk-detected-copy">
							<strong class="tabular-nums">
								v{{ detectedMeta.version_name }} ({{ t("settings.apkDetectedCode", { code: detectedMeta.version_code }) }})
							</strong>
							<span class="apk-detected-meta tabular-nums">
								{{ detectedMeta.package_name }} · {{ formatByteSize(detectedMeta.size_bytes) }} · {{ truncateSha(detectedMeta.sha256) }}
							</span>
						</div>
					</div>
					<p
						v-if="detectedMeta.already_exists"
						class="apk-detected-warn"
						data-apk-duplicate-warn
					>
						{{ t("settings.apkAlreadyExistsWarning", { code: detectedMeta.version_code }) }}
					</p>
				</div>

				<div class="form-field">
					<label for="apk-release-notes" class="form-label">
						{{ t("settings.apkNotesLabel") }}
					</label>
					<textarea
						id="apk-release-notes"
						v-model="uploadForm.release_notes"
						rows="3"
						maxlength="2000"
						class="form-input form-textarea"
						data-apk-notes
						:placeholder="t('settings.apkNotesPlaceholder')"
						:disabled="actionBusy"
					/>
				</div>

				<label for="apk-publish-now" class="checkbox-control">
					<input
						id="apk-publish-now"
						v-model="uploadForm.publish"
						type="checkbox"
						data-apk-publish-now
						:disabled="actionBusy"
					/>
					<span>{{ t("settings.apkPublishNowLabel") }}</span>
				</label>

				<details class="apk-advanced-details" :open="showManualFields">
					<summary class="apk-advanced-summary">
						<span class="ms details-chevron" aria-hidden="true">expand_more</span>
						<span>{{ t("settings.apkAdvancedToggle") }}</span>
					</summary>
					<div class="apk-advanced-body">
						<div class="form-grid-2">
							<div class="form-field">
								<label for="apk-version-name" class="form-label">
									{{ t("settings.apkVersionNameLabel") }}
								</label>
								<input
									id="apk-version-name"
									v-model="uploadForm.version_name"
									type="text"
									maxlength="64"
									class="form-input field-control"
									data-apk-version-name
									:placeholder="t('settings.apkVersionNamePlaceholder')"
									:disabled="actionBusy || Boolean(detectedMeta?.manifest_detected)"
								/>
							</div>
							<div class="form-field">
								<label for="apk-version-code" class="form-label">
									{{ t("settings.apkVersionCodeLabel") }}
								</label>
								<input
									id="apk-version-code"
									v-model="uploadForm.version_code"
									type="number"
									min="1"
									step="1"
									class="form-input field-control tabular-nums"
									data-apk-version-code
									:placeholder="t('settings.apkVersionCodePlaceholder')"
									:disabled="actionBusy || Boolean(detectedMeta?.manifest_detected)"
								/>
							</div>
						</div>

						<div class="form-field">
							<label for="apk-min-ota" class="form-label">
								{{ t("settings.apkMinOtaLabel") }}
							</label>
							<input
								id="apk-min-ota"
								v-model="uploadForm.min_ota_compatible"
								type="number"
								min="0"
								step="1"
								class="form-input field-control tabular-nums"
								data-apk-min-ota
								:disabled="actionBusy"
							/>
						</div>
					</div>
				</details>
			</form>
		</FormPageSheet>

		<ConfirmDialog
			v-if="publishTarget"
			:title="t('settings.apkPublishTitle')"
			:message="
				t('settings.apkPublishMessage', {
					version: publishTarget.version_name,
					code: publishTarget.version_code,
				})
			"
			:confirm-label="t('settings.apkActionPublish')"
			:loading="actionBusy"
			@confirm="confirmPublish"
			@close="publishTarget = null"
		/>

		<ConfirmDialog
			v-if="deleteTarget"
			:title="t('settings.apkDeleteTitle')"
			:message="
				t('settings.apkDeleteMessage', {
					version: deleteTarget.version_name,
					code: deleteTarget.version_code,
				})
			"
			:confirm-label="t('settings.apkActionDelete')"
			tone="danger"
			:loading="actionBusy"
			@confirm="confirmDelete"
			@close="deleteTarget = null"
		/>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import { callMethod, downloadMethodFile, uploadFile } from "@/api/client"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { formatDateTime, t } from "@/utils/i18n"
import { formatByteSize, parseCleanInteger } from "@/utils/masterHelpers"
import { isNativeAndroid } from "@/utils/native/nativeApp"

const MAX_APK_BYTES = 32 * 1024 * 1024
const MAX_VERSION_CODE = 2_147_483_647
const MAX_VERSION_NAME_LENGTH = 64
const MAX_NOTES_LENGTH = 2000

const props = defineProps({
	active: { type: Boolean, default: false },
})

const emit = defineEmits(["notice"])

const releases = ref([])
const isNative = ref(isNativeAndroid())
const loading = ref(false)
const loaded = ref(false)
const loadError = ref("")
const actionBusy = ref(false)
const uploadOpen = ref(false)
const uploadError = ref("")
const inspecting = ref(false)
const detectedMeta = ref(null)
const showManualFields = ref(false)
const publishTarget = ref(null)
const deleteTarget = ref(null)
const fileInputRef = ref(null)
const uploadForm = reactive(createEmptyUploadForm())

let isMounted = true
let apkSeq = 0
let inspectSeq = 0

const columns = computed(() => [
	{ key: "version_name", label: t("settings.apkColVersion") },
	{ key: "version_code", label: t("settings.apkColCode") },
	{ key: "size_bytes", label: t("settings.apkColSize") },
	{ key: "sha256", label: t("settings.apkColSha") },
	{ key: "min_ota_compatible", label: t("settings.apkColMinOta") },
	{ key: "status", label: t("settings.apkColStatus") },
	{ key: "published_at", label: t("settings.apkColPublishedAt") },
	{ key: "release_notes", label: t("settings.apkColNotes") },
	{ key: "actions", label: t("common.actions") },
])

const latestPublishedName = computed(() => {
	let best = null
	for (const row of releases.value) {
		if (!Number(row.is_published)) {
			continue
		}
		if (!best || Number(row.version_code) > Number(best.version_code)) {
			best = row
		}
	}
	return best?.name || ""
})

function createEmptyUploadForm() {
	return {
		file: null,
		version_name: "",
		version_code: "",
		min_ota_compatible: 0,
		release_notes: "",
		publish: false,
	}
}

function isLatestPublished(row) {
	return Boolean(row?.name && row.name === latestPublishedName.value)
}

function downloadButtonTitle(row) {
	if (isNative.value) {
		return t("settings.apkActionDownloadWebOnly")
	}
	return isLatestPublished(row)
		? t("settings.apkActionDownload")
		: t("settings.apkActionDownloadLatestOnly")
}

function truncateSha(sha) {
	const clean = String(sha || "").trim()
	return clean.length > 12 ? `${clean.slice(0, 12)}...` : clean || "-"
}

async function copySha(sha) {
	try {
		if (!navigator?.clipboard?.writeText) {
			throw new Error("Clipboard unavailable")
		}
		await navigator.clipboard.writeText(sha)
		emit("notice", { type: "success", message: t("settings.apkShaCopied") })
	} catch {
		emit("notice", { type: "error", message: t("settings.apkShaCopyFailed") })
	}
}

async function loadReleases() {
	const seq = ++apkSeq
	loading.value = true
	loadError.value = ""
	try {
		const res = await callMethod("ropi_pos_2.api.updates.list_apk_releases")
		if (!isMounted || seq !== apkSeq) {
			return
		}
		releases.value = Array.isArray(res) ? res : []
		loaded.value = true
	} catch (error) {
		if (!isMounted || seq !== apkSeq) {
			return
		}
		loadError.value = error?.message || t("settings.apkLoadFailed")
	} finally {
		if (isMounted && seq === apkSeq) {
			loading.value = false
		}
	}
}

function openUploadDialog() {
	if (isNative.value) {
		return
	}
	inspectSeq += 1
	Object.assign(uploadForm, createEmptyUploadForm())
	uploadError.value = ""
	inspecting.value = false
	detectedMeta.value = null
	showManualFields.value = false
	if (fileInputRef.value) {
		fileInputRef.value.value = ""
	}
	uploadOpen.value = true
}

function closeUploadDialog() {
	if (actionBusy.value) {
		return
	}
	inspectSeq += 1
	inspecting.value = false
	uploadOpen.value = false
	uploadError.value = ""
}

async function handleFileChange(event) {
	const selected = event?.target?.files?.[0] || null
	uploadForm.file = selected
	uploadError.value = ""
	detectedMeta.value = null
	inspectSeq += 1
	const seq = inspectSeq
	if (!selected) {
		inspecting.value = false
		return
	}
	const fileName = String(selected.name || "")
	if (
		!fileName.toLowerCase().endsWith(".apk") ||
		!selected.size ||
		selected.size > MAX_APK_BYTES
	) {
		inspecting.value = false
		return
	}
	inspecting.value = true
	try {
		const meta = await uploadFile("ropi_pos_2.api.updates.inspect_apk_file", selected)
		if (!isMounted || seq !== inspectSeq) {
			return
		}
		if (meta && typeof meta === "object") {
			detectedMeta.value = meta
			if (meta.manifest_detected) {
				uploadForm.version_name = String(meta.version_name || "")
				uploadForm.version_code = String(meta.version_code || "")
				showManualFields.value = false
			} else if (!uploadForm.version_name && !uploadForm.version_code) {
				showManualFields.value = true
			}
		}
	} catch (error) {
		if (!isMounted || seq !== inspectSeq) {
			return
		}
		const msg = String(error?.message || "")
		if (msg && !msg.startsWith("Unexpected call")) {
			uploadError.value = msg
		}
	} finally {
		if (isMounted && seq === inspectSeq) {
			inspecting.value = false
		}
	}
}

watch(
	() => [
		uploadForm.version_name,
		uploadForm.version_code,
		uploadForm.min_ota_compatible,
		uploadForm.release_notes,
		uploadForm.publish,
	],
	() => {
		if (uploadError.value) {
			uploadError.value = ""
		}
	},
)

function validateUploadForm() {
	const file = uploadForm.file
	if (!file) {
		return { error: t("settings.apkFileRequired") }
	}
	const fileName = String(file.name || "")
	if (!fileName.toLowerCase().endsWith(".apk")) {
		return { error: t("settings.apkFileInvalidExt") }
	}
	if (!file.size || file.size <= 0) {
		return { error: t("settings.apkFileEmpty") }
	}
	if (file.size > MAX_APK_BYTES) {
		return { error: t("settings.apkFileTooLarge") }
	}
	const hasDetected = Boolean(detectedMeta.value?.manifest_detected)
	const versionName = String(uploadForm.version_name || "").trim()
	if (!hasDetected && (!versionName || versionName.length > MAX_VERSION_NAME_LENGTH)) {
		showManualFields.value = true
		return { error: t("settings.apkVersionNameRequired") }
	}
	const rawCode = String(uploadForm.version_code ?? "").trim()
	const versionCode = rawCode
		? parseCleanInteger(rawCode, { defaultValue: null, min: 1 })
		: null
	if (!hasDetected && (versionCode === null || versionCode > MAX_VERSION_CODE)) {
		showManualFields.value = true
		return { error: t("settings.apkVersionCodeInvalid") }
	}
	if (hasDetected && detectedMeta.value?.already_exists) {
		return {
			error: t("settings.apkAlreadyExistsWarning", {
				code: detectedMeta.value.version_code,
			}),
		}
	}
	const minOta = parseCleanInteger(uploadForm.min_ota_compatible, {
		defaultValue: 0,
		min: 0,
	})
	if (minOta === null || minOta > MAX_VERSION_CODE) {
		return { error: t("settings.apkMinOtaInvalid") }
	}
	const releaseNotes = String(uploadForm.release_notes || "").trim()
	if (releaseNotes.length > MAX_NOTES_LENGTH) {
		return { error: t("settings.apkNotesTooLong") }
	}
	const fields = {
		min_ota_compatible: String(minOta),
		release_notes: releaseNotes,
		publish: uploadForm.publish ? "1" : "0",
	}
	if (versionName) {
		fields.version_name = versionName
	}
	if (versionCode !== null) {
		fields.version_code = String(versionCode)
	}
	return { file, fields }
}

async function submitUpload() {
	if (actionBusy.value || inspecting.value || isNative.value) {
		return
	}
	uploadError.value = ""
	const validated = validateUploadForm()
	if (validated.error) {
		uploadError.value = validated.error
		return
	}
	const seq = ++apkSeq
	actionBusy.value = true
	try {
		const uploaded = await uploadFile(
			"ropi_pos_2.api.updates.upload_apk_release",
			validated.file,
			validated.fields,
		)
		if (!isMounted || seq !== apkSeq) {
			return
		}
		uploadOpen.value = false
		emit("notice", {
			type: "success",
			message: t("settings.apkUploadSuccess", {
				version: uploaded?.version_name || validated.fields.version_name || "-",
				code: uploaded?.version_code || validated.fields.version_code || "-",
			}),
		})
		await loadReleases()
	} catch (error) {
		if (!isMounted || seq !== apkSeq) {
			return
		}
		uploadError.value = error?.message || t("settings.apkUploadFailed")
	} finally {
		if (isMounted) {
			actionBusy.value = false
		}
	}
}

async function confirmPublish() {
	const target = publishTarget.value
	if (!target || actionBusy.value) {
		return
	}
	const seq = ++apkSeq
	actionBusy.value = true
	try {
		await callMethod("ropi_pos_2.api.updates.publish_apk_release", {
			name: target.name,
		})
		if (!isMounted || seq !== apkSeq) {
			return
		}
		publishTarget.value = null
		emit("notice", {
			type: "success",
			message: t("settings.apkPublishSuccess", {
				version: target.version_name,
			}),
		})
		await loadReleases()
	} catch (error) {
		if (!isMounted || seq !== apkSeq) {
			return
		}
		publishTarget.value = null
		emit("notice", {
			type: "error",
			message: error?.message || t("settings.apkPublishFailed"),
		})
	} finally {
		if (isMounted) {
			actionBusy.value = false
		}
	}
}

async function confirmDelete() {
	const target = deleteTarget.value
	if (!target || actionBusy.value) {
		return
	}
	const seq = ++apkSeq
	actionBusy.value = true
	try {
		await callMethod("ropi_pos_2.api.updates.delete_apk_release", {
			name: target.name,
		})
		if (!isMounted || seq !== apkSeq) {
			return
		}
		deleteTarget.value = null
		emit("notice", {
			type: "success",
			message: t("settings.apkDeleteSuccess", {
				version: target.version_name,
			}),
		})
		await loadReleases()
	} catch (error) {
		if (!isMounted || seq !== apkSeq) {
			return
		}
		deleteTarget.value = null
		emit("notice", {
			type: "error",
			message: error?.message || t("settings.apkDeleteFailed"),
		})
	} finally {
		if (isMounted) {
			actionBusy.value = false
		}
	}
}

async function downloadRelease(row) {
	if (actionBusy.value || isNative.value || !isLatestPublished(row)) {
		return
	}
	actionBusy.value = true
	try {
		const res = await downloadMethodFile(
			"ropi_pos_2.api.updates.download_apk",
			{ version_code: row.version_code },
			`ropi-pos-2-${row.version_code}.apk`,
		)
		if (!isMounted) {
			return
		}
		emit("notice", {
			type: "success",
			message: t("settings.apkDownloadSuccess", {
				filename: res?.filename || `ropi-pos-2-${row.version_code}.apk`,
			}),
		})
	} catch (error) {
		if (!isMounted) {
			return
		}
		emit("notice", {
			type: "error",
			message: error?.message || t("settings.apkDownloadFailed"),
		})
	} finally {
		if (isMounted) {
			actionBusy.value = false
		}
	}
}

watch(
	() => props.active,
	(active) => {
		if (active && !loaded.value && !loading.value) {
			void loadReleases()
		}
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	isMounted = false
	apkSeq += 1
})
</script>

<style scoped>
.apk-tab {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.apk-header {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.section-heading {
	margin: 0 0 4px;
	font-size: 16px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.section-subtitle {
	margin: 0;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.apk-header-actions {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
}
.retry-row {
	display: flex;
	justify-content: flex-start;
}
.apk-empty {
	padding: 20px 0;
}
.version-name {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.sha-cell {
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.sha-code {
	font-size: 12px;
	background: var(--v2-bg, #f7f9fc);
	padding: 2px 6px;
	border-radius: 6px;
	border: 1px solid var(--v2-border, #e8eef6);
}
.icon-action-btn {
	min-width: 32px;
	min-height: 32px;
	padding: 0;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 8px;
	background: var(--v2-surface, #ffffff);
	color: var(--v2-muted, #64748b);
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
}
.icon-action-btn:hover {
	color: var(--primary, #0070cc);
}
.muted-cell {
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
	white-space: nowrap;
}
.notes-cell {
	display: inline-block;
	max-width: 220px;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.row-actions {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
}
.row-btn {
	min-height: 36px;
	padding: 0 10px;
	font-size: 12.5px;
	display: inline-flex;
	align-items: center;
	gap: 4px;
}
.upload-form {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 14px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.file-meta {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.apk-inspect-status {
	font-size: 13px;
	color: #475569;
	padding: 10px 12px;
	border-radius: 10px;
	background: #f8fafc;
	border: 1px solid #e2e8f0;
}
.apk-detected-card {
	display: flex;
	flex-direction: column;
	gap: 8px;
	padding: 12px 14px;
	border-radius: 12px;
	background: #ecfdf3;
	border: 1px solid #bbf7d0;
}
.apk-detected-head {
	display: flex;
	align-items: flex-start;
	gap: 10px;
}
.apk-detected-icon {
	font-size: 20px;
	color: #15803d;
	flex-shrink: 0;
}
.apk-detected-copy {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.apk-detected-copy strong {
	font-size: 14px;
	color: #0f172a;
}
.apk-detected-meta {
	font-size: 12px;
	color: #475569;
	overflow-wrap: anywhere;
}
.apk-detected-warn {
	margin: 0;
	font-size: 12.5px;
	font-weight: 600;
	color: #b45309;
}
.apk-advanced-details {
	border: 1px solid var(--v2-border, #e2e8f0);
	border-radius: 12px;
	background: #ffffff;
	overflow: hidden;
}
.apk-advanced-summary {
	list-style: none;
	display: flex;
	align-items: center;
	gap: 6px;
	padding: 10px 14px;
	min-height: 44px;
	font-size: 13px;
	font-weight: 600;
	color: #475569;
	background: #f8fafc;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
}
.apk-advanced-summary::-webkit-details-marker {
	display: none;
}
.details-chevron {
	font-size: 18px;
	transform: rotate(-90deg);
}
.apk-advanced-details[open] > .apk-advanced-summary .details-chevron {
	transform: rotate(0deg);
}
.apk-advanced-body {
	padding: 14px;
	border-top: 1px solid #e2e8f0;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-height: 40px;
	font-size: 13.5px;
	font-weight: 500;
	color: var(--v2-ink, #0f172a);
	cursor: pointer;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
.field-control,
.action-btn {
	min-height: 40px;
}
.action-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.field-control,
	.action-btn,
	.checkbox-control,
	.row-btn,
	.icon-action-btn {
		min-height: 44px;
		min-width: 44px;
	}
	.form-grid-2 {
		grid-template-columns: minmax(0, 1fr);
	}
}
</style>
