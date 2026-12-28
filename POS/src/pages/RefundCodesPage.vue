<template>
	<section class="refund-page">
		<PageHeader title="refundCodes.title">
			<template v-if="activeOutlet" #actions>
				<button
					type="button"
					class="btn btn-secondary btn-sm head-btn"
					data-rc-open-settings
					@click="settingsOpen = true"
				>
					<span class="ms" aria-hidden="true">settings</span>
					<span>{{ t("refundCodes.settingsBtn") }}</span>
				</button>
			</template>
		</PageHeader>

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:inline="true"
			:message="notice.message"
			class="page-notice"
			@close="clearNotice"
		/>

		<div v-if="!activeOutlet" class="surface-card empty-card">
			<EmptyState icon="storefront" :message="t('common.noOutlet')" />
		</div>

		<template v-else>
			<PeriodBar
				v-model:preset="periodPreset"
				v-model:date-from="dateFrom"
				v-model:date-to="dateTo"
				:aria-label="t('refundCodes.title')"
				@change="loadOverview"
			/>

			<ErpFilterPopover
				v-model:search="searchQuery"
				v-model:conditions="filterConditions"
				:fields="filterFields"
				:placeholder="t('refundCodes.searchBarPlaceholder')"
				@search-input="scheduleLoad"
			/>

			<div class="refund-grid">
				<aside class="surface-card active-card" data-rc-active-card>
					<h2 class="active-card-title">{{ t("refundCodes.todayHeading") }}</h2>

					<div class="active-card-body">
						<div
							class="active-code-display tabular-nums"
							:class="{ 'is-empty': !activeCode }"
							data-rc-active-value
						>
							{{ activeCode ? activeCode.refund_code : t("refundCodes.unavailable") }}
						</div>
						<p class="active-card-hint">
							{{
								activeCode
									? t("refundCodes.activeCardReplaceHint")
									: t("refundCodes.activeCardHint")
							}}
						</p>
						<p v-if="activeCode?.valid_upto" class="active-card-meta tabular-nums">
							{{ t("refundCodes.colValidity") }}: {{ formatDateTime(activeCode.valid_upto) }}
						</p>
					</div>

					<div class="active-card-actions">
						<button
							type="button"
							class="btn btn-primary active-btn"
							data-rc-copy-active
							:disabled="!activeCode"
							@click="copyActiveCode"
						>
							{{ copiedActive ? t("refundCodes.copied") : t("refundCodes.copyCodeBtn") }}
						</button>
						<button
							type="button"
							class="btn btn-secondary active-btn"
							data-rc-generate-now
							:disabled="generating"
							@click="handleGenerateNew"
						>
							{{ generating ? t("refundCodes.creatingNewBtn") : t("refundCodes.createNewBtn") }}
						</button>
					</div>
				</aside>

				<div class="surface-card history-panel" data-rc-history-panel>
					<div v-if="loading" class="history-empty">{{ t("common.loading") }}</div>
					<div
						v-else-if="!filteredCodes.length"
						class="history-empty"
						data-rc-history-empty
					>
						{{ t("refundCodes.emptyHistory") }}
					</div>
					<ul v-else class="history-list">
						<li
							v-for="row in filteredCodes"
							:key="row.name"
							class="history-item"
							data-rc-history-item
						>
							<div class="history-main">
								<div class="history-code-row">
									<code class="history-code tabular-nums">{{ row.refund_code }}</code>
									<StatusBadge
										:label="statusMeta(row.effective_status).label"
										:tone="statusMeta(row.effective_status).tone"
									/>
									<span class="source-pill">
										{{
											Number(row.is_auto_generated)
												? t("refundCodes.sourceAuto")
												: t("refundCodes.sourceManual")
										}}
									</span>
								</div>
								<div class="history-sub">
									<span v-if="row.description">{{ row.description }}</span>
									<span v-if="row.creation" class="tabular-nums">
										{{ formatDateTime(row.creation) }}
									</span>
								</div>
							</div>

							<div class="history-right">
								<span class="history-usage tabular-nums">
									{{ row.used_count }} /
									{{ Number(row.max_uses) > 0 ? row.max_uses : "∞" }}
								</span>
								<small v-if="row.last_used_by_name" class="history-user">
									{{ row.last_used_by_name }}
								</small>
							</div>
						</li>
					</ul>
				</div>
			</div>
		</template>

		<FormPageSheet
			v-if="settingsOpen"
			max-width="640px"
			data-rc-settings-dialog
			:busy="savingSettings"
			:title="t('refundCodes.settingsHeading')"
			@close="!savingSettings && (settingsOpen = false)"
		>
			<template #actions>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="savingSettings"
					@click="settingsOpen = false"
				>
					{{ t("common.cancel") }}
				</button>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-refund-save-settings
					:disabled="savingSettings"
					@click="handleSaveSettings"
				>
					<span class="ms" aria-hidden="true">save</span>
					<span>{{ savingSettings ? t("refundCodes.savingSettings") : t("refundCodes.saveSettings") }}</span>
				</button>
			</template>

			<div class="settings-form">
				<label class="policy-toggle-row">
					<input
						v-model="policyForm.require_cashier_refund_code"
						type="checkbox"
						data-refund-require-toggle
					/>
					<span class="policy-toggle-copy">
						<strong>{{ t("refundCodes.requireLabel") }}</strong>
						<small>{{ t("refundCodes.requireHint") }}</small>
					</span>
				</label>

				<div class="form-field">
					<label :for="`${uid}-auto-mode`" class="form-label">
						{{ t("refundCodes.autoModeLabel") }}
					</label>
					<select
						:id="`${uid}-auto-mode`"
						v-model="policyForm.refund_code_auto_mode"
						class="form-input form-select field-control"
						data-refund-auto-mode
					>
						<option value="Off">{{ t("refundCodes.modeOff") }}</option>
						<option value="Daily">{{ t("refundCodes.modeDaily") }}</option>
						<option value="Per Shift">{{ t("refundCodes.modePerShift") }}</option>
					</select>
				</div>

				<div class="form-field">
					<label :for="`${uid}-code-length`" class="form-label">
						{{ t("refundCodes.lengthLabel") }}
					</label>
					<input
						:id="`${uid}-code-length`"
						v-model.number="policyForm.refund_code_length"
						type="number"
						min="4"
						max="10"
						class="form-input field-control tabular-nums"
						data-refund-length
					/>
				</div>
			</div>
		</FormPageSheet>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, useId, watch } from "vue"
import { callMethod } from "@/api/client"
import EmptyState from "@/components/ui/EmptyState.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import ErpFilterPopover from "@/components/ui/ErpFilterPopover.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import PeriodBar from "@/components/ui/PeriodBar.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { applyErpFilters } from "@/utils/erpFilters"
import { formatDateTime, t } from "@/utils/i18n"
import { resolvePresetRange } from "@/utils/periodPresets"

const SEARCH_DEBOUNCE_MS = 250

const uid = useId()
const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const initialRange = resolvePresetRange("today")
const periodPreset = ref("today")
const dateFrom = ref(initialRange.dateFrom)
const dateTo = ref(initialRange.dateTo)

const searchQuery = ref("")
const filterConditions = ref([])

const activeCode = ref(null)
const codes = ref([])
const loading = ref(false)
const generating = ref(false)
const copiedActive = ref(false)
const settingsOpen = ref(false)
const savingSettings = ref(false)
const notice = reactive({ type: "info", message: "" })

const policyForm = reactive({
	require_cashier_refund_code: false,
	refund_code_auto_mode: "Off",
	refund_code_length: 6,
})

let listSeq = 0
let searchTimer = null
let copyTimer = null

const filterFields = computed(() => [
	{
		key: "effective_status",
		label: t("common.status"),
		type: "select",
		options: [
			{ value: "Active", label: t("refundCodes.statusActive") },
			{ value: "Inactive", label: t("refundCodes.statusVoided") },
			{ value: "Exhausted", label: t("refundCodes.statusExhausted") },
			{ value: "Expired", label: t("refundCodes.statusExpired") },
		],
	},
	{
		key: "is_auto_generated",
		label: t("refundCodes.colSource"),
		type: "select",
		getValue: (row) => String(Number(row.is_auto_generated) ? 1 : 0),
		options: [
			{ value: "1", label: t("refundCodes.sourceAuto") },
			{ value: "0", label: t("refundCodes.sourceManual") },
		],
	},
	{ key: "refund_code", label: t("refundCodes.colCode"), type: "text" },
	{ key: "description", label: t("refundCodes.colDescription"), type: "text" },
])

const filteredCodes = computed(() =>
	applyErpFilters(codes.value, filterConditions.value, filterFields.value),
)

function statusMeta(status) {
	if (status === "Active") {
		return { label: t("refundCodes.statusActive"), tone: "success" }
	}
	if (status === "Exhausted") {
		return { label: t("refundCodes.statusExhausted"), tone: "warning" }
	}
	if (status === "Expired") {
		return { label: t("refundCodes.statusExpired"), tone: "danger" }
	}
	return { label: t("refundCodes.statusVoided"), tone: "gray" }
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function clearTimers() {
	if (searchTimer !== null) {
		clearTimeout(searchTimer)
		searchTimer = null
	}
	if (copyTimer !== null) {
		clearTimeout(copyTimer)
		copyTimer = null
	}
}

function scheduleLoad() {
	if (searchTimer !== null) {
		clearTimeout(searchTimer)
	}
	searchTimer = setTimeout(() => {
		searchTimer = null
		loadOverview()
	}, SEARCH_DEBOUNCE_MS)
}

function applySettings(settings) {
	if (!settings) {
		return
	}
	policyForm.require_cashier_refund_code = Boolean(Number(settings.require_cashier_refund_code))
	policyForm.refund_code_auto_mode = settings.refund_code_auto_mode || "Off"
	policyForm.refund_code_length = Number(settings.refund_code_length) || 6
}

async function loadOverview({ preserveNotice = false } = {}) {
	const outlet = activeOutlet.value
	if (!outlet) {
		listSeq += 1
		activeCode.value = null
		codes.value = []
		loading.value = false
		return
	}
	const seq = ++listSeq
	loading.value = true
	if (!preserveNotice && notice.type === "error") {
		clearNotice()
	}
	try {
		const args = {
			outlet,
			include_inactive: 1,
		}
		if (dateFrom.value) {
			args.date_from = dateFrom.value
		}
		if (dateTo.value) {
			args.date_to = dateTo.value
		}
		if (searchQuery.value.trim()) {
			args.search = searchQuery.value.trim()
		}
		const payload = await callMethod(
			"ropi_pos_2.api.refund_codes.get_refund_code_overview",
			args,
		)
		if (seq !== listSeq || activeOutlet.value !== outlet) {
			return
		}
		applySettings(payload?.settings)
		codes.value = Array.isArray(payload?.codes) ? payload.codes : []
		activeCode.value =
			payload?.active_code ??
			codes.value.find((row) => row.effective_status === "Active") ??
			null
	} catch (error) {
		if (seq !== listSeq || activeOutlet.value !== outlet) {
			return
		}
		if (!preserveNotice) {
			setNotice("error", error?.message || t("refundCodes.loadFailed"))
		}
	} finally {
		if (seq === listSeq) {
			loading.value = false
		}
	}
}

async function handleGenerateNew() {
	const outlet = activeOutlet.value
	if (!outlet || generating.value) {
		return
	}
	generating.value = true
	clearNotice()
	try {
		const created = await callMethod(
			"ropi_pos_2.api.refund_codes.rotate_refund_code_now",
			{ outlet },
		)
		if (activeOutlet.value !== outlet) {
			return
		}
		activeCode.value = created || null
		setNotice(
			"success",
			t("refundCodes.rotatedSuccess", { code: created?.refund_code || "" }),
		)
		await loadOverview({ preserveNotice: true })
	} catch (error) {
		if (activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("refundCodes.rotateFailed"))
	} finally {
		generating.value = false
	}
}

async function copyActiveCode() {
	if (!activeCode.value?.refund_code) {
		return
	}
	try {
		await navigator.clipboard?.writeText(activeCode.value.refund_code)
	} catch {
		// Clipboard API may be unavailable outside HTTPS; still show inline confirmation.
	}
	copiedActive.value = true
	if (copyTimer !== null) {
		clearTimeout(copyTimer)
	}
	copyTimer = setTimeout(() => {
		copiedActive.value = false
		copyTimer = null
	}, 1800)
}

async function handleSaveSettings() {
	const outlet = activeOutlet.value
	if (!outlet || savingSettings.value) {
		return
	}
	savingSettings.value = true
	clearNotice()
	try {
		const res = await callMethod(
			"ropi_pos_2.api.refund_codes.update_refund_code_settings",
			{
				outlet,
				require_cashier_refund_code: policyForm.require_cashier_refund_code ? 1 : 0,
				refund_code_auto_mode: policyForm.refund_code_auto_mode,
				refund_code_length: Number(policyForm.refund_code_length) || 6,
			},
		)
		if (activeOutlet.value !== outlet) {
			return
		}
		applySettings(res?.settings)
		if (res?.settings) {
			auth.patchActiveOutlet(res.settings)
		}
		settingsOpen.value = false
		setNotice("success", t("refundCodes.settingsSaved"))
		await loadOverview({ preserveNotice: true })
	} catch (error) {
		if (activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("refundCodes.settingsSaveFailed"))
	} finally {
		savingSettings.value = false
	}
}

watch(
	activeOutlet,
	(outlet) => {
		clearTimers()
		listSeq += 1
		activeCode.value = null
		codes.value = []
		searchQuery.value = ""
		filterConditions.value = []
		settingsOpen.value = false
		copiedActive.value = false
		const nextRange = resolvePresetRange("today")
		periodPreset.value = "today"
		dateFrom.value = nextRange.dateFrom
		dateTo.value = nextRange.dateTo
		clearNotice()
		if (outlet) {
			loadOverview()
		}
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	clearTimers()
	listSeq += 1
})
</script>

<style scoped>
.refund-page {
	width: 100%;
	max-width: 1040px;
	margin: 0 auto;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.head-btn {
	min-height: 38px;
	padding: 0 12px;
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.surface-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
}
.empty-card {
	padding: 20px;
}
.refund-grid {
	display: grid;
	grid-template-columns: minmax(280px, 340px) minmax(0, 1fr);
	gap: 14px;
	align-items: start;
}
.active-card {
	padding: 18px;
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.active-card-title {
	margin: 0;
	font-size: 15px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.active-card-body {
	display: flex;
	flex-direction: column;
	align-items: center;
	text-align: center;
	gap: 8px;
	padding: 8px 4px;
}
.active-code-display {
	font-size: clamp(22px, 6vw, 28px);
	font-weight: 800;
	line-height: 1.2;
	letter-spacing: 0.08em;
	color: var(--primary, #0070cc);
	font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
	overflow-wrap: anywhere;
}
.active-code-display.is-empty {
	font-family: inherit;
	letter-spacing: -0.01em;
	font-size: clamp(20px, 5vw, 24px);
}
.active-card-hint {
	margin: 0;
	font-size: 12.5px;
	line-height: 1.45;
	color: #475569;
	max-width: 260px;
}
.active-card-meta {
	margin: 0;
	font-size: 12px;
	color: #475569;
}
.active-card-actions {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 10px;
}
.active-btn {
	min-height: 42px;
	justify-content: center;
	font-weight: 600;
	border-radius: 10px;
}
.history-panel {
	min-height: 76px;
	overflow: hidden;
}
.history-empty {
	padding: 28px 20px;
	text-align: center;
	font-size: 14px;
	color: #475569;
}
.history-list {
	list-style: none;
	margin: 0;
	padding: 0;
}
.history-item {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 13px 16px;
	border-bottom: 1px solid #f1f5f9;
}
.history-item:last-child {
	border-bottom: none;
}
.history-main {
	display: flex;
	flex-direction: column;
	gap: 4px;
	min-width: 0;
	flex: 1;
}
.history-code-row {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
}
.history-code {
	font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
	font-size: 14px;
	font-weight: 700;
	letter-spacing: 0.08em;
	color: var(--v2-ink, #0f172a);
}
.source-pill {
	font-size: 11px;
	font-weight: 600;
	padding: 2px 7px;
	border-radius: 999px;
	background: #f1f5f9;
	color: #334155;
}
.history-sub {
	display: flex;
	align-items: center;
	gap: 4px 10px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: #475569;
	overflow-wrap: anywhere;
}
.history-right {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
	flex-shrink: 0;
}
.history-usage {
	font-size: 13px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.history-user {
	font-size: 12px;
	color: #475569;
}
.settings-form {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.policy-toggle-row {
	display: flex;
	align-items: flex-start;
	gap: 10px;
	cursor: pointer;
}
.policy-toggle-row input {
	margin-top: 3px;
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
.policy-toggle-copy {
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.policy-toggle-copy strong {
	font-size: 14px;
	color: var(--v2-ink, #0f172a);
}
.policy-toggle-copy small {
	font-size: 12px;
	color: #475569;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.field-control {
	min-height: 42px;
}
.action-btn {
	min-height: 40px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
.page-notice {
	margin: 0;
}
@media (max-width: 899px) {
	.refund-grid {
		grid-template-columns: minmax(0, 1fr);
	}
}
@media (max-width: 640px) {
	.head-btn,
	.active-btn,
	.field-control,
	.action-btn {
		min-height: 44px;
	}
}
@media (max-width: 440px) {
	.history-item {
		flex-direction: column;
		align-items: stretch;
		gap: 6px;
	}
	.history-right {
		flex-direction: row;
		align-items: center;
		justify-content: space-between;
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
</style>
