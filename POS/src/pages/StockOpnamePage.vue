<template>
	<section class="opname-page">
		<PageHeader title="stockOpname.title">
			<template #actions>
				<template v-if="activeDraft">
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
				</template>
				<button
					v-else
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
							{{ t("stockOpname.itemCountMeta", { count: draftItems.length }) }}
						</span>
						<span
							class="draft-meta tabular-nums"
							:class="{ 'is-warning': liveDiscrepancyCount > 0 }"
							data-opname-discrepancy-count
						>
							{{ t("stockOpname.discrepancyMeta", { count: liveDiscrepancyCount }) }}
						</span>
					</div>
					<div class="draft-tools">
						<button
							type="button"
							class="btn btn-secondary btn-sm"
							data-opname-export
							:disabled="busy"
							@click="exportCsvTemplate"
						>
							<span class="ms" aria-hidden="true">download</span>
							<span>{{ t("stockOpname.exportTemplate") }}</span>
						</button>
						<label class="btn btn-secondary btn-sm upload-btn">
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
							class="btn btn-outline btn-sm danger-outline"
							data-opname-delete
							:disabled="busy"
							@click="confirmDeleteOpen = true"
						>
							<span class="ms" aria-hidden="true">delete</span>
							<span>{{ t("stockOpname.deleteDraft") }}</span>
						</button>
					</div>
				</div>

				<div class="draft-filter-row">
					<input
						v-model="searchQuery"
						type="search"
						class="form-input search-input"
						data-opname-search
						:placeholder="t('stockOpname.searchPlaceholder')"
					/>
					<label class="checkbox-control">
						<input v-model="onlyDiscrepancies" type="checkbox" data-opname-only-diff />
						<span>{{ t("stockOpname.onlyDiscrepancies") }}</span>
					</label>
				</div>
			</div>

			<div class="panel-card opname-table-wrap">
				<div class="opname-row opname-head">
					<span class="col-product">{{ t("stockOpname.colProduct") }}</span>
					<span class="col-num">{{ t("stockOpname.colSystem") }}</span>
					<span class="col-input">{{ t("stockOpname.colPhysical") }}</span>
					<span class="col-diff">{{ t("stockOpname.colDiff") }}</span>
				</div>
				<div
					v-for="item in visibleDraftItems"
					:key="item.product"
					class="opname-row"
					:data-opname-row="item.product"
				>
					<div class="col-product">
						<strong class="prod-name">{{ item.product_name }}</strong>
						<span class="prod-sub">
							{{ [item.sku, item.barcode, item.unit_name].filter(Boolean).join(" · ") || "-" }}
						</span>
					</div>
					<span class="col-num tabular-nums">{{ formatQuantity(item.system_qty) }}</span>
					<div class="col-input">
						<input
							v-model.number="item.actual_qty"
							type="number"
							min="0"
							step="any"
							class="form-input qty-input tabular-nums"
							:data-opname-qty="item.product"
							:aria-label="`${t('stockOpname.colPhysical')} ${item.product_name}`"
						/>
					</div>
					<span
						class="col-diff tabular-nums"
						:class="diffClass(itemDiff(item))"
						:data-opname-diff="item.product"
					>
						{{ formatSignedDiff(itemDiff(item)) }}
					</span>
				</div>
			</div>

			<div class="panel-card notes-card">
				<label for="opn-notes" class="form-label">{{ t("stockOpname.notesLabel") }}</label>
				<textarea
					id="opn-notes"
					v-model="draftNotes"
					rows="2"
					class="form-input form-textarea"
					data-opname-notes
					:placeholder="t('stockOpname.notesPlaceholder')"
				/>
			</div>
		</template>

		<template v-else>
			<div class="panel-card start-card">
				<EmptyState
					icon="fact_check"
					:title="t('stockOpname.idleTitle')"
					:message="t('stockOpname.idleBody')"
				/>
			</div>

			<div v-if="history.length" class="history-section">
				<h2 class="section-title">{{ t("stockOpname.historyTitle") }}</h2>
				<div class="history-list">
					<div
						v-for="row in history"
						:key="row.name"
						class="panel-card history-card"
						:data-opname-history-row="row.name"
					>
						<div class="history-main">
							<strong class="tabular-nums">{{ row.entry_no }}</strong>
							<span class="history-meta tabular-nums">
								{{ t("stockOpname.historySummary", { items: row.item_count, diff: row.discrepancy_count }) }}
							</span>
							<p v-if="row.notes" class="history-notes">{{ row.notes }}</p>
						</div>
						<span class="history-date tabular-nums">{{ formatDateTime(row.posting_datetime) }}</span>
					</div>
				</div>
			</div>
		</template>

		<ConfirmDialog
			v-if="confirmFinalizeOpen"
			:title="t('stockOpname.finalizeConfirmTitle')"
			:message="t('stockOpname.finalizeConfirmMessage', { count: liveDiscrepancyCount })"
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

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const activeDraft = ref(null)
const draftItems = ref([])
const draftNotes = ref("")
const history = ref([])
const searchQuery = ref("")
const onlyDiscrepancies = ref(false)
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

const liveDiscrepancyCount = computed(
	() => draftItems.value.filter((item) => Math.abs(itemDiff(item)) > 1e-9).length,
)

watch(activeOutlet, () => loadState(), { immediate: true })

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
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.draft-toolbar {
	padding: 14px 16px;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.draft-status-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.draft-badges,
.draft-tools {
	display: flex;
	align-items: center;
	gap: 10px;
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
.upload-btn {
	cursor: pointer;
}
.draft-filter-row {
	display: flex;
	align-items: center;
	gap: 14px;
	flex-wrap: wrap;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	font-size: 13.5px;
	color: #334155;
	cursor: pointer;
	user-select: none;
}
.search-input {
	flex: 1;
	min-width: 220px;
}
.opname-table-wrap {
	overflow-x: auto;
}
.opname-row {
	display: grid;
	grid-template-columns: minmax(180px, 1fr) 96px 132px 92px;
	align-items: center;
	gap: 12px;
	padding: 12px 16px;
	border-bottom: 1px solid #f1f5f9;
}
.opname-head {
	font-size: 12px;
	font-weight: 700;
	text-transform: uppercase;
	letter-spacing: 0.03em;
	color: #64748b;
	background: #f8fafc;
}
.col-product {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.prod-name {
	font-size: 14px;
	color: #0f172a;
}
.prod-sub {
	font-size: 12px;
	color: #64748b;
}
.col-num,
.col-diff {
	text-align: right;
	font-size: 14px;
	font-weight: 600;
}
.col-diff.is-plus {
	color: #15803d;
}
.col-diff.is-minus {
	color: #b91c1c;
}
.col-diff.is-zero {
	color: #94a3b8;
}
.qty-input {
	width: 100%;
	text-align: right;
}
.notes-card {
	padding: 14px 16px;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.history-section {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.section-title {
	margin: 0;
	font-size: 15px;
	font-weight: 700;
	color: #0f172a;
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
	padding: 12px 16px;
}
.history-main {
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.history-meta {
	font-size: 12.5px;
	color: #475569;
}
.history-notes {
	margin: 0;
	font-size: 12.5px;
	color: #64748b;
}
.history-date {
	font-size: 12px;
	color: #64748b;
	flex-shrink: 0;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: #64748b;
}
</style>
