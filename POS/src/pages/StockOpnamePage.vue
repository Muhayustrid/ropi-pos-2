<template>
	<section class="opname-page" :class="{ 'has-sticky-bar': Boolean(activeDraft) }">
		<PageHeader title="stockOpname.title">
			<template #actions>
				<button
					v-if="!activeDraft"
					type="button"
					class="btn btn-primary action-btn"
					data-start-opname
					:disabled="!activeOutlet || busy"
					@click="startOpname"
				>
					<span class="ms" aria-hidden="true">fact_check</span>
					<span>{{ t("stockOpname.startButton") }}</span>
				</button>
			</template>
		</PageHeader>

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:inline="true"
			:message="notice.message"
			class="page-notice"
			@close="notice.message = ''"
		/>

		<div v-if="!activeOutlet" class="panel-card">
			<EmptyState icon="storefront" :message="t('common.noOutlet')" />
		</div>

		<div v-else-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>

		<template v-else-if="activeDraft">
			<div class="panel-card draft-toolbar">
				<div class="draft-status-row">
					<div class="draft-badges">
						<StatusBadge :label="t('stockOpname.draftBadge')" tone="info" />
						<span class="draft-meta tabular-nums">
							{{ t("stockOpname.itemCountMeta", { count: formatCount(draftItems.length) }) }}
						</span>
						<span
							class="draft-meta tabular-nums"
							:class="{ 'is-warning': liveDiscrepancyCount > 0 }"
							data-opname-discrepancy-count
						>
							{{ t("stockOpname.discrepancyMeta", { count: formatCount(liveDiscrepancyCount) }) }}
						</span>
					</div>
					<div class="draft-tools">
						<button
							type="button"
							class="btn btn-secondary tool-btn"
							data-opname-export
							:disabled="busy"
							@click="exportCsvTemplate"
						>
							<span class="ms" aria-hidden="true">download</span>
							<span>{{ t("stockOpname.exportShort") }}</span>
						</button>
						<label class="btn btn-secondary tool-btn upload-btn">
							<span class="ms" aria-hidden="true">upload</span>
							<span>{{ t("stockOpname.importTemplate") }}</span>
							<input
								type="file"
								accept=".csv,text/csv"
								class="sr-only"
								data-opname-import-input
								:disabled="busy"
								@change="importCsvTemplate"
							/>
						</label>
						<button
							type="button"
							class="btn btn-outline tool-btn danger-outline delete-draft-btn"
							data-opname-delete
							:aria-label="t('stockOpname.deleteDraft')"
							:disabled="busy"
							@click="confirmDeleteOpen = true"
						>
							<span class="ms" aria-hidden="true">delete</span>
							<span class="delete-draft-label">{{ t("stockOpname.deleteDraft") }}</span>
						</button>
					</div>
				</div>

				<div class="draft-filter-row">
					<div class="search-wrap">
						<span class="ms search-ico" aria-hidden="true">search</span>
						<input
							v-model="searchQuery"
							type="search"
							enterkeyhint="search"
							class="form-input search-input"
							data-opname-search
							:aria-label="t('stockOpname.searchPlaceholder')"
							:placeholder="t('stockOpname.searchPlaceholder')"
							@input="renderLimit = PAGE_BATCH"
						/>
						<button
							v-if="searchQuery"
							type="button"
							class="search-clear"
							:aria-label="t('stockOpname.clearSearch')"
							@click="clearSearch"
						>
							<span class="ms" aria-hidden="true">close</span>
						</button>
					</div>
					<label class="checkbox-control">
						<input
							v-model="onlyDiscrepancies"
							type="checkbox"
							data-opname-only-diff
							@change="renderLimit = PAGE_BATCH"
						/>
						<span>{{ t("stockOpname.onlyDiscrepancies") }}</span>
					</label>
				</div>
			</div>

			<div v-if="!visibleDraftItems.length" class="panel-card">
				<EmptyState
					icon="search_off"
					:title="t('stockOpname.noMatchTitle')"
					:message="t('stockOpname.noMatchBody')"
				/>
			</div>

			<div v-else class="panel-card opname-list-card">
				<div class="opname-head" aria-hidden="true">
					<span>{{ t("stockOpname.colProduct") }}</span>
					<span class="head-right">{{ t("stockOpname.colSystem") }}</span>
					<span class="head-center">{{ t("stockOpname.colPhysical") }}</span>
					<span class="head-right">{{ t("stockOpname.colDiff") }}</span>
				</div>

				<article
					v-for="item in renderedDraftItems"
					:key="item.product"
					class="opname-row"
					:class="{ 'has-diff': Math.abs(itemDiff(item)) > 1e-9 }"
					:data-opname-row="item.product"
				>
					<div class="col-product">
						<strong class="prod-name">{{ item.product_name }}</strong>
						<span v-if="productMeta(item)" class="prod-sub tabular-nums">
							{{ productMeta(item) }}
						</span>
					</div>

					<div class="col-system tabular-nums">
						<span class="mobile-label">{{ t("stockOpname.systemShort") }}</span>
						<strong>{{ formatQuantity(item.system_qty) }}{{ item.unit_name ? ` ${item.unit_name}` : "" }}</strong>
					</div>

					<div class="col-input">
						<div class="stepper-wrap">
							<button
								type="button"
								class="stepper-btn"
								:aria-label="t('stockOpname.decrementAria', { name: item.product_name })"
								:disabled="busy || toFiniteNumber(item.actual_qty, 0) <= 0"
								@click="stepActualQty(item, -1)"
							>
								<span class="ms" aria-hidden="true">remove</span>
							</button>
							<input
								v-model.number="item.actual_qty"
								type="number"
								inputmode="decimal"
								min="0"
								step="any"
								class="form-input qty-input tabular-nums"
								:data-opname-qty="item.product"
								:aria-label="`${t('stockOpname.colPhysical')} ${item.product_name}`"
							/>
							<button
								type="button"
								class="stepper-btn"
								:aria-label="t('stockOpname.incrementAria', { name: item.product_name })"
								:disabled="busy"
								@click="stepActualQty(item, 1)"
							>
								<span class="ms" aria-hidden="true">add</span>
							</button>
						</div>
					</div>

					<div class="col-diff-wrap">
						<span class="mobile-label">{{ t("stockOpname.diffShort") }}</span>
						<span
							class="diff-pill tabular-nums"
							:class="diffClass(itemDiff(item))"
							:data-opname-diff="item.product"
						>
							{{ formatSignedDiff(itemDiff(item)) }}
						</span>
					</div>
				</article>
			</div>

			<button
				v-if="remainingDraftCount > 0"
				type="button"
				class="btn btn-secondary show-more-btn"
				data-opname-show-more
				@click="renderLimit += PAGE_BATCH"
			>
				{{ t("stockOpname.showMore", { count: formatCount(remainingDraftCount) }) }}
			</button>

			<div class="panel-card notes-card">
				<label for="opn-notes" class="form-label">{{ t("stockOpname.notesLabel") }}</label>
				<textarea
					id="opn-notes"
					v-model="draftNotes"
					rows="2"
					maxlength="240"
					class="form-input form-textarea"
					data-opname-notes
					:placeholder="t('stockOpname.notesPlaceholder')"
				/>
			</div>

			<div class="opname-sticky-bar" data-opname-sticky-bar>
				<div class="opname-sticky-inner">
					<span class="sticky-summary tabular-nums">
						{{ t("stockOpname.discrepancyMeta", { count: formatCount(liveDiscrepancyCount) }) }}
					</span>
					<div class="sticky-actions">
						<button
							type="button"
							class="btn btn-secondary action-btn"
							data-opname-save-draft
							:disabled="busy"
							@click="saveDraft"
						>
							<span class="ms" aria-hidden="true">save</span>
							<span>{{ t("stockOpname.saveDraft") }}</span>
						</button>
						<button
							type="button"
							class="btn btn-primary action-btn"
							data-opname-finalize
							:disabled="busy"
							@click="confirmFinalizeOpen = true"
						>
							<span class="ms" aria-hidden="true">check_circle</span>
							<span>{{ t("stockOpname.finalize") }}</span>
						</button>
					</div>
				</div>
			</div>
		</template>

		<template v-else>
			<div v-if="!history.length" class="panel-card start-card">
				<EmptyState
					icon="fact_check"
					:title="t('stockOpname.idleTitle')"
					:message="t('stockOpname.idleBody')"
				/>
			</div>

			<div v-else class="panel-card idle-callout">
				<span class="ms idle-ico" aria-hidden="true">fact_check</span>
				<div class="idle-copy">
					<strong>{{ t("stockOpname.idleTitle") }}</strong>
					<p>{{ t("stockOpname.idleBody") }}</p>
				</div>
			</div>

			<div v-if="history.length" class="history-section">
				<h2 class="section-title">{{ t("stockOpname.historyTitle") }}</h2>
				<div class="history-list">
					<article
						v-for="row in renderedHistory"
						:key="row.name"
						class="panel-card history-card"
						:data-opname-history-row="row.name"
					>
						<div class="history-main">
							<strong class="history-no tabular-nums">{{ row.entry_no }}</strong>
							<span class="history-meta tabular-nums">
								{{
									t("stockOpname.historySummary", {
										items: formatCount(row.item_count),
										diff: formatCount(row.discrepancy_count),
									})
								}}
							</span>
							<p v-if="row.notes" class="history-notes">{{ row.notes }}</p>
						</div>
						<span class="history-date tabular-nums">
							{{ formatDateTime(row.posting_datetime) }}
						</span>
					</article>

					<button
						v-if="remainingHistoryCount > 0"
						type="button"
						class="btn btn-secondary show-more-btn"
						@click="historyLimit += PAGE_BATCH"
					>
						{{ t("stockOpname.showMore", { count: formatCount(remainingHistoryCount) }) }}
					</button>
				</div>
			</div>
		</template>

		<ConfirmDialog
			v-if="confirmFinalizeOpen"
			:title="t('stockOpname.finalizeConfirmTitle')"
			:message="
				t('stockOpname.finalizeConfirmMessage', {
					count: formatCount(liveDiscrepancyCount),
				})
			"
			:confirm-label="t('stockOpname.finalize')"
			:loading="busy"
			@confirm="finalizeOpname"
			@close="confirmFinalizeOpen = false"
		/>

		<ConfirmDialog
			v-if="confirmDeleteOpen"
			tone="danger"
			:title="t('stockOpname.deleteConfirmTitle')"
			:message="t('stockOpname.deleteConfirmMessage')"
			:confirm-label="t('common.delete')"
			:loading="busy"
			@confirm="deleteDraft"
			@close="confirmDeleteOpen = false"
		/>
	</section>
</template>

<script setup>
import { computed, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, t } from "@/utils/i18n"
import { formatQuantity, toFiniteNumber } from "@/utils/inventoryHelpers"

const PAGE_BATCH = 60

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const activeDraft = ref(null)
const draftItems = ref([])
const draftNotes = ref("")
const history = ref([])
const searchQuery = ref("")
const onlyDiscrepancies = ref(false)
const renderLimit = ref(PAGE_BATCH)
const historyLimit = ref(PAGE_BATCH)
const loading = ref(false)
const busy = ref(false)
const confirmFinalizeOpen = ref(false)
const confirmDeleteOpen = ref(false)
const notice = reactive({ type: "info", message: "" })

let loadSeq = 0

const visibleDraftItems = computed(() => {
	const needle = searchQuery.value.trim().toLowerCase()
	return draftItems.value.filter((item) => {
		if (onlyDiscrepancies.value && Math.abs(itemDiff(item)) < 1e-9) {
			return false
		}
		if (!needle) return true
		return (
			String(item.product_name || "").toLowerCase().includes(needle) ||
			String(item.sku || "").toLowerCase().includes(needle) ||
			String(item.barcode || "").toLowerCase().includes(needle)
		)
	})
})
const renderedDraftItems = computed(() =>
	visibleDraftItems.value.slice(0, renderLimit.value),
)
const remainingDraftCount = computed(() =>
	Math.max(0, visibleDraftItems.value.length - renderedDraftItems.value.length),
)
const renderedHistory = computed(() =>
	history.value.slice(0, historyLimit.value),
)
const remainingHistoryCount = computed(() =>
	Math.max(0, history.value.length - renderedHistory.value.length),
)
const liveDiscrepancyCount = computed(
	() => draftItems.value.filter((item) => Math.abs(itemDiff(item)) > 1e-9).length,
)

watch(
	activeOutlet,
	() => {
		searchQuery.value = ""
		onlyDiscrepancies.value = false
		renderLimit.value = PAGE_BATCH
		historyLimit.value = PAGE_BATCH
		confirmFinalizeOpen.value = false
		confirmDeleteOpen.value = false
		notice.message = ""
		loadState()
	},
	{ immediate: true },
)

function formatCount(value) {
	return Math.max(0, Math.round(Number(value) || 0)).toLocaleString("id-ID")
}

function productMeta(item) {
	return [item.sku, item.barcode, item.unit_name].filter(Boolean).join(" · ")
}

function clearSearch() {
	searchQuery.value = ""
	renderLimit.value = PAGE_BATCH
}

function stepActualQty(item, delta) {
	const next = Math.max(
		0,
		Math.round((toFiniteNumber(item.actual_qty, 0) + delta) * 1000) / 1000,
	)
	item.actual_qty = next
}

function itemDiff(item) {
	return toFiniteNumber(item.actual_qty, 0) - toFiniteNumber(item.system_qty, 0)
}

function diffClass(diff) {
	if (diff > 1e-9) return "is-plus"
	if (diff < -1e-9) return "is-minus"
	return "is-zero"
}

function formatSignedDiff(diff) {
	if (Math.abs(diff) < 1e-9) return "0"
	return `${diff > 0 ? "+" : ""}${formatQuantity(diff)}`
}

function applyDraft(opname) {
	activeDraft.value = opname || null
	draftNotes.value = opname?.notes || ""
	draftItems.value = (opname?.items || []).map((item) => ({ ...item }))
	renderLimit.value = PAGE_BATCH
}

async function loadState() {
	const outlet = activeOutlet.value
	if (!outlet) {
		applyDraft(null)
		history.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const res = await callMethod("ropi_pos_2.api.inventory.get_stock_opname_state", { outlet })
		if (seq !== loadSeq) return
		applyDraft(res?.active_draft || null)
		history.value = Array.isArray(res?.history) ? res.history : []
		historyLimit.value = PAGE_BATCH
	} catch (err) {
		if (seq !== loadSeq) return
		notice.type = "error"
		notice.message = err?.message || t("common.loadFailed")
	} finally {
		if (seq === loadSeq) loading.value = false
	}
}

async function startOpname() {
	if (busy.value || !activeOutlet.value) return
	busy.value = true
	try {
		const res = await callMethod("ropi_pos_2.api.inventory.start_stock_opname", {
			outlet: activeOutlet.value,
		})
		applyDraft(res?.opname || null)
		notice.type = "success"
		notice.message = res?.resumed ? t("stockOpname.resumedNotice") : t("stockOpname.startedNotice")
	} catch (err) {
		notice.type = "error"
		notice.message = err?.message || t("common.saveFailed")
	} finally {
		busy.value = false
	}
}

async function saveDraft({ silent = false } = {}) {
	if (!activeDraft.value || !activeOutlet.value) return false
	busy.value = true
	try {
		const updated = await callMethod("ropi_pos_2.api.inventory.update_stock_opname_draft", {
			outlet: activeOutlet.value,
			name: activeDraft.value.name,
			notes: draftNotes.value,
			items: draftItems.value.map((item) => ({
				product: item.product,
				actual_qty: Math.max(0, toFiniteNumber(item.actual_qty, 0)),
			})),
		})
		applyDraft(updated)
		if (!silent) {
			notice.type = "success"
			notice.message = t("stockOpname.draftSavedNotice")
		}
		return true
	} catch (err) {
		notice.type = "error"
		notice.message = err?.message || t("common.saveFailed")
		return false
	} finally {
		busy.value = false
	}
}

async function finalizeOpname() {
	if (!activeDraft.value || !activeOutlet.value) return
	const saved = await saveDraft({ silent: true })
	if (!saved) {
		confirmFinalizeOpen.value = false
		return
	}
	busy.value = true
	try {
		const finalized = await callMethod("ropi_pos_2.api.inventory.finalize_stock_opname", {
			outlet: activeOutlet.value,
			name: activeDraft.value.name,
			notes: draftNotes.value,
		})
		confirmFinalizeOpen.value = false
		notice.type = "success"
		notice.message = t("stockOpname.finalizedNotice", {
			no: finalized?.entry_no || "",
			changed: finalized?.changed_count ?? 0,
		})
		await loadState()
	} catch (err) {
		notice.type = "error"
		notice.message = err?.message || t("common.saveFailed")
	} finally {
		busy.value = false
	}
}

async function deleteDraft() {
	if (!activeDraft.value || !activeOutlet.value) return
	busy.value = true
	try {
		await callMethod("ropi_pos_2.api.inventory.delete_stock_opname_draft", {
			outlet: activeOutlet.value,
			name: activeDraft.value.name,
		})
		confirmDeleteOpen.value = false
		notice.type = "success"
		notice.message = t("stockOpname.draftDeletedNotice")
		await loadState()
	} catch (err) {
		notice.type = "error"
		notice.message = err?.message || t("common.deleteFailed")
	} finally {
		busy.value = false
	}
}

async function exportCsvTemplate() {
	if (!activeDraft.value || !activeOutlet.value) return
	busy.value = true
	try {
		const res = await callMethod("ropi_pos_2.api.inventory.export_stock_opname_template", {
			outlet: activeOutlet.value,
			name: activeDraft.value.name,
		})
		const blob = new Blob([res?.csv_content || ""], { type: "text/csv;charset=utf-8;" })
		const url = URL.createObjectURL(blob)
		const anchor = document.createElement("a")
		anchor.href = url
		anchor.download = res?.filename || "stock-opname.csv"
		document.body.appendChild(anchor)
		anchor.click()
		anchor.remove()
		URL.revokeObjectURL(url)
		notice.type = "success"
		notice.message = t("stockOpname.exportSuccess")
	} catch (err) {
		notice.type = "error"
		notice.message = err?.message || t("common.loadFailed")
	} finally {
		busy.value = false
	}
}

async function importCsvTemplate(event) {
	const file = event?.target?.files?.[0]
	if (event?.target) event.target.value = ""
	if (!file || !activeDraft.value || !activeOutlet.value) return
	busy.value = true
	try {
		const text = await file.text()
		const res = await callMethod("ropi_pos_2.api.inventory.import_stock_opname_template", {
			outlet: activeOutlet.value,
			name: activeDraft.value.name,
			csv_content: text,
		})
		applyDraft(res?.opname || null)
		notice.type = "success"
		notice.message = t("stockOpname.importSuccess", { updated: res?.updated_count ?? 0 })
	} catch (err) {
		notice.type = "error"
		notice.message = err?.message || t("common.saveFailed")
	} finally {
		busy.value = false
	}
}
</script>

<style scoped>
.opname-page {
	width: 100%;
	max-width: 1040px;
	margin: 0 auto;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.opname-page.has-sticky-bar {
	padding-bottom: 96px;
}
.page-notice {
	margin: 0;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 14px 16px;
}
.action-btn {
	min-height: 40px;
}
.draft-toolbar {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.draft-status-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.draft-badges,
.draft-tools {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.draft-meta {
	font-size: 13px;
	color: #475569;
	font-weight: 600;
}
.draft-meta.is-warning {
	color: #b45309;
}
.tool-btn {
	min-height: 38px;
	padding: 6px 10px;
	font-size: 12.5px;
	display: inline-flex;
	align-items: center;
	gap: 5px;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
}
.tool-btn .ms {
	font-size: 17px;
}
.upload-btn {
	cursor: pointer;
}
.danger-outline {
	color: #b91c1c;
	border-color: #fecaca;
}
.draft-filter-row {
	display: flex;
	align-items: center;
	gap: 12px;
	flex-wrap: wrap;
}
.search-wrap {
	position: relative;
	flex: 1 1 220px;
	min-width: 0;
	display: flex;
	align-items: center;
}
.search-ico {
	position: absolute;
	left: 12px;
	font-size: 19px;
	color: #475569;
	pointer-events: none;
}
.search-input {
	width: 100%;
	min-height: 42px;
	padding-left: 38px;
	padding-right: 36px;
}
.search-clear {
	position: absolute;
	right: 6px;
	width: 32px;
	height: 32px;
	border: none;
	border-radius: 8px;
	background: transparent;
	color: #475569;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
}
.search-clear .ms {
	font-size: 18px;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-height: 38px;
	font-size: 13px;
	font-weight: 500;
	color: #334155;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
}
.checkbox-control input[type="checkbox"] {
	width: 17px;
	height: 17px;
	accent-color: var(--primary, #0070cc);
}
.opname-list-card {
	padding: 0;
	overflow: hidden;
}
.opname-head {
	display: grid;
	grid-template-columns: minmax(0, 1fr) 110px 176px 96px;
	align-items: center;
	gap: 12px;
	padding: 10px 16px;
	background: #f8fafc;
	border-bottom: 1px solid #e8eef6;
	font-size: 12.5px;
	font-weight: 600;
	color: #475569;
}
.head-right {
	text-align: right;
}
.head-center {
	text-align: center;
}
.opname-row {
	display: grid;
	grid-template-columns: minmax(0, 1fr) 110px 176px 96px;
	align-items: center;
	gap: 12px;
	padding: 12px 16px;
	border-bottom: 1px solid #f1f5f9;
}
.opname-row:last-child {
	border-bottom: none;
}
.opname-row.has-diff {
	background: #fffdf7;
}
.col-product {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.prod-name {
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	line-height: 1.35;
	overflow-wrap: anywhere;
}
.prod-sub {
	font-size: 12px;
	color: #475569;
	overflow-wrap: anywhere;
}
.mobile-label {
	display: none;
	font-size: 11.5px;
	font-weight: 500;
	color: #475569;
}
.col-system {
	text-align: right;
	font-size: 13.5px;
	color: #334155;
}
.col-system strong {
	font-weight: 600;
}
.col-input {
	display: flex;
	justify-content: center;
}
.stepper-wrap {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	width: 100%;
	max-width: 176px;
}
.stepper-btn {
	width: 38px;
	height: 38px;
	border-radius: 9px;
	border: 1px solid #cbd5e1;
	background: #ffffff;
	color: #334155;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 120ms ease-out,
		transform 100ms ease-out;
}
.stepper-btn .ms {
	font-size: 18px;
}
.stepper-btn:active:not(:disabled) {
	transform: scale(0.95);
	background: #f1f5f9;
}
.stepper-btn:disabled {
	opacity: 0.45;
	cursor: not-allowed;
}
.qty-input {
	flex: 1;
	min-width: 68px;
	min-height: 38px;
	padding: 0 8px;
	text-align: center;
	font-weight: 600;
}
.col-diff-wrap {
	display: flex;
	align-items: center;
	justify-content: flex-end;
	gap: 6px;
}
.diff-pill {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	min-width: 44px;
	padding: 3px 9px;
	border-radius: 999px;
	font-size: 12.5px;
	font-weight: 700;
	white-space: nowrap;
}
.diff-pill.is-plus {
	background: #dcfce7;
	color: #166534;
}
.diff-pill.is-minus {
	background: #fee2e2;
	color: #b91c1c;
}
.diff-pill.is-zero {
	background: #f1f5f9;
	color: #475569;
}
.show-more-btn {
	width: 100%;
	min-height: 44px;
	justify-content: center;
}
.notes-card {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.opname-sticky-bar {
	position: fixed;
	left: 16px;
	right: 16px;
	bottom: calc(10px + var(--bottom-nav-space, 68px));
	z-index: 60;
	max-width: 1040px;
	margin: 0 auto;
	background: var(--v2-surface, #ffffff);
	border: 1px solid #cbd5e1;
	border-radius: 14px;
	box-shadow: 0 4px 16px rgba(15, 23, 42, 0.08);
	padding: 10px 14px;
}
.opname-sticky-inner {
	width: 100%;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.sticky-summary {
	font-size: 13px;
	font-weight: 600;
	color: #334155;
}
.sticky-actions {
	display: flex;
	align-items: center;
	gap: 8px;
	margin-left: auto;
}
.idle-callout {
	display: flex;
	align-items: flex-start;
	gap: 12px;
	background: #f8fafc;
}
.idle-ico {
	font-size: 22px;
	color: var(--primary, #0070cc);
	flex-shrink: 0;
	margin-top: 1px;
}
.idle-copy {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.idle-copy strong {
	font-size: 14px;
	color: var(--v2-ink, #0f172a);
}
.idle-copy p {
	margin: 0;
	font-size: 13px;
	color: #475569;
	line-height: 1.45;
}
.history-section {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.section-title {
	margin: 0;
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.history-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.history-card {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 12px;
}
.history-main {
	display: flex;
	flex-direction: column;
	gap: 4px;
	min-width: 0;
	flex: 1;
}
.history-no {
	font-size: 14px;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.history-meta {
	font-size: 12.5px;
	color: #475569;
}
.history-notes {
	margin: 0;
	font-size: 12.5px;
	color: #475569;
	overflow-wrap: anywhere;
}
.history-date {
	font-size: 12px;
	color: #475569;
	flex-shrink: 0;
	white-space: nowrap;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: #475569;
}
@media (hover: hover) and (pointer: fine) {
	.stepper-btn:hover:not(:disabled) {
		background: #f8fafc;
		border-color: #94a3b8;
	}
	.danger-outline:hover:not(:disabled) {
		background: #fef2f2;
	}
}
@media (pointer: coarse) {
	.search-input,
	.qty-input,
	.form-textarea {
		font-size: 16px;
	}
}
@media (max-width: 720px) {
	.opname-head {
		display: none;
	}
	.opname-row {
		grid-template-columns: minmax(0, 1fr) auto;
		grid-template-areas:
			"product diff"
			"system input";
		gap: 8px 10px;
		padding: 12px 14px;
	}
	.col-product {
		grid-area: product;
	}
	.col-diff-wrap {
		grid-area: diff;
		align-self: start;
	}
	.col-system {
		grid-area: system;
		text-align: left;
		display: flex;
		flex-direction: column;
		gap: 1px;
	}
	.col-input {
		grid-area: input;
		justify-content: flex-end;
	}
	.mobile-label {
		display: inline;
	}
	.col-diff-wrap .mobile-label {
		display: none;
	}
	.stepper-wrap {
		max-width: 168px;
	}
	.stepper-btn {
		width: 44px;
		height: 44px;
	}
	.qty-input {
		min-height: 44px;
	}
}
@media (max-width: 640px) {
	.opname-page.has-sticky-bar {
		padding-bottom: 106px;
	}
	.action-btn,
	.tool-btn,
	.search-input,
	.checkbox-control {
		min-height: 44px;
	}
	.draft-filter-row {
		flex-direction: column;
		align-items: stretch;
		gap: 8px;
	}
	.search-wrap {
		flex: 0 0 auto;
	}
	.opname-sticky-bar {
		left: 12px;
		right: 12px;
		padding: 8px 10px;
	}
	.opname-sticky-inner {
		gap: 8px;
	}
	.sticky-summary {
		display: none;
	}
	.sticky-actions {
		width: 100%;
		margin-left: 0;
	}
	.sticky-actions .action-btn {
		flex: 1;
		justify-content: center;
		padding: 0 10px;
		font-size: 13px;
	}
}
@media (max-width: 520px) {
	.draft-tools {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto;
		width: 100%;
		gap: 6px;
	}
	.draft-tools .tool-btn {
		justify-content: center;
		padding: 6px 8px;
	}
	.delete-draft-btn {
		width: 44px;
		padding: 0;
	}
	.delete-draft-label {
		display: none;
	}
	.history-card {
		flex-direction: column;
		gap: 6px;
	}
	.history-date {
		padding-top: 6px;
		border-top: 1px solid #f1f5f9;
		width: 100%;
	}
}
</style>
