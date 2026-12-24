<template>
	<section class="master-page">
		<PageHeader title="suppliers.title">
			<template #actions>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-add-supplier
					:disabled="!activeOutlet"
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("suppliers.add") }}</span>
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

		<div v-if="!activeOutlet" class="panel-card">
			<EmptyState icon="storefront" :message="t('common.noOutlet')" />
		</div>

		<template v-else>
			<FilterBar
				v-model:search="searchQuery"
				v-model:open="filterOpen"
				:placeholder="t('suppliers.searchPlaceholder')"
				:filter-count="includeInactive ? 1 : 0"
				@update:search="scheduleSearch"
				@apply="applyFilters"
				@reset="resetFilters"
			>
				<template #filters>
					<label class="checkbox-control">
						<input
							v-model="includeInactive"
							type="checkbox"
							data-filter-inactive
						/>
						<span>{{ t("common.showInactive") }}</span>
					</label>
				</template>
				<template #actions>
					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						:aria-label="t('common.refresh')"
						:disabled="loading"
						@click="loadSuppliers"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</template>
			</FilterBar>

			<div class="panel-card table-card">
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<DataTable
					v-else
					:rows="suppliers"
					:columns="columns"
					row-key="name"
					clickable
					@row-click="openEditDialog"
				>
					<template #cell-supplier_name="{ row }">
						<div class="supplier-name-cell">
							<strong class="cell-primary">{{ row.supplier_name }}</strong>
							<StatusBadge
								v-if="Number(row.is_hq_supplier)"
								data-hq-badge
								:label="t('suppliers.hqBadge')"
								tone="primary"
							/>
						</div>
					</template>
					<template #cell-scope="{ row }">
						<StatusBadge
							v-if="Number(row.is_global)"
							data-scope-badge
							:label="formatGlobalScope(row)"
							tone="primary"
						/>
						<StatusBadge
							v-else
							data-scope-badge
							:label="t('suppliers.scopeLocal')"
							tone="gray"
						/>
					</template>
					<template #cell-phone="{ row }">
						<span class="tabular-nums">{{ row.phone || "-" }}</span>
					</template>
					<template #cell-address="{ row }">
						<span class="cell-address">{{ row.address || "-" }}</span>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge
							:label="Number(row.is_active) ? t('common.active') : t('common.inactive')"
							:tone="Number(row.is_active) ? 'success' : 'gray'"
						/>
					</template>
					<template #empty>
						<EmptyState
							icon="local_shipping"
							:title="t('suppliers.emptyTitle')"
							:message="t('suppliers.emptyBody')"
						/>
					</template>
				</DataTable>
			</div>
		</template>

		<FormPageSheet
			v-if="dialogOpen"
			data-supplier-sheet
			max-width="820px"
			:title="sheetTitle"
			:busy="saving || deleting"
			@close="closeDialog"
		>
			<template #actions>
				<template v-if="isReadOnly">
					<button
						type="button"
						class="btn btn-secondary action-btn"
						@click="closeDialog"
					>
						{{ t("common.close") }}
					</button>
				</template>
				<template v-else>
					<button
						v-if="form.name"
						type="button"
						class="btn btn-outline danger-outline action-btn"
						:data-delete-supplier="form.name"
						:disabled="saving || deleting"
						@click="requestDelete(form)"
					>
						<span class="ms" aria-hidden="true">delete</span>
						<span>{{ t("common.delete") }}</span>
					</button>
					<button
						type="button"
						class="btn btn-secondary action-btn"
						:disabled="saving || deleting"
						@click="closeDialog"
					>
						{{ t("common.cancel") }}
					</button>
					<button
						type="submit"
						form="supplier-form"
						class="btn btn-primary action-btn"
						data-save-supplier
						:disabled="saving || deleting"
					>
						<span class="ms" aria-hidden="true">save</span>
						<span>{{ saving ? t("common.saving") : t("common.save") }}</span>
					</button>
				</template>
			</template>

			<form
				id="supplier-form"
				data-supplier-form
				class="dialog-form"
				@submit.prevent="submitForm"
			>
				<NoticeBanner
					v-if="isReadOnly"
					data-global-readonly-notice
					type="info"
					:inline="true"
					:message="t('suppliers.globalReadOnlyNotice')"
				/>

				<NoticeBanner
					v-if="formError"
					type="error"
					:inline="true"
					:message="formError"
					@close="formError = ''"
				/>

				<div class="form-field">
					<label for="sup-name" class="form-label">
						{{ t("suppliers.nameLabel") }} <span class="required">*</span>
					</label>
					<input
						id="sup-name"
						v-model="form.supplier_name"
						type="text"
						class="form-input field-control"
						data-supplier-name
						:disabled="isReadOnly"
						:placeholder="t('suppliers.namePlaceholder')"
					/>
				</div>

				<div class="form-field">
					<label for="sup-phone" class="form-label">
						{{ t("suppliers.phoneLabel") }}
					</label>
					<input
						id="sup-phone"
						v-model="form.phone"
						type="tel"
						class="form-input field-control tabular-nums"
						data-supplier-phone
						:disabled="isReadOnly"
						:placeholder="t('suppliers.phonePlaceholder')"
					/>
				</div>

				<div class="form-field">
					<label for="sup-address" class="form-label">
						{{ t("suppliers.addressLabel") }}
					</label>
					<textarea
						id="sup-address"
						v-model="form.address"
						rows="2"
						class="form-input form-textarea"
						:disabled="isReadOnly"
						:placeholder="t('suppliers.addressPlaceholder')"
					/>
				</div>

				<div class="form-field">
					<label for="sup-notes" class="form-label">
						{{ t("suppliers.notesLabel") }}
					</label>
					<textarea
						id="sup-notes"
						v-model="form.notes"
						rows="2"
						class="form-input form-textarea"
						:disabled="isReadOnly"
						:placeholder="t('suppliers.notesPlaceholder')"
					/>
				</div>

				<div class="form-grid-2">
					<label class="checkbox-control">
						<input
							v-model="form.is_hq_supplier"
							type="checkbox"
							data-supplier-hq
							:disabled="isReadOnly"
						/>
						<span>{{ t("suppliers.hqLabel") }}</span>
					</label>
					<label class="checkbox-control">
						<input
							v-model="form.is_active"
							type="checkbox"
							:disabled="isReadOnly"
						/>
						<span>{{ t("common.active") }}</span>
					</label>
				</div>

				<div v-if="isGlobalAdmin" class="scope-box">
					<label class="checkbox-control">
						<input
							v-model="form.is_global"
							type="checkbox"
							data-supplier-global
							:disabled="Boolean(form.name)"
						/>
						<span>{{ t("suppliers.globalLabel") }}</span>
					</label>
					<p class="scope-hint">{{ t("suppliers.globalHint") }}</p>

					<NoticeBanner
						v-if="form.is_global && form.is_hq_supplier"
						data-all-frc-auto-hint
						type="info"
						:inline="true"
						:message="t('suppliers.allFrcAutoHint')"
					/>

					<div
						v-if="form.is_global"
						data-allowed-outlets-panel
						class="allowed-outlets-panel"
					>
						<div class="allowed-outlets-head">
							<div class="allowed-outlets-title">
								<strong>{{ t("suppliers.allowedOutletsTitle") }}</strong>
								<span class="count-pill tabular-nums" data-allowed-outlets-count>
									{{ t("suppliers.allowedOutletsCount", { count: form.allowed_outlets.length }) }}
								</span>
							</div>
							<div class="allowed-outlets-quick">
								<button
									type="button"
									class="btn btn-secondary quick-btn"
									data-select-all-frc
									:disabled="loadingOutlets || saving"
									@click="selectAllFrcOutlets"
								>
									{{ t("suppliers.selectAllFrc") }}
								</button>
								<button
									type="button"
									class="btn btn-secondary quick-btn"
									data-clear-allowed-outlets
									:disabled="loadingOutlets || saving || !form.allowed_outlets.length"
									@click="clearAllowedOutlets"
								>
									{{ t("suppliers.clearAllowedOutlets") }}
								</button>
							</div>
						</div>

						<input
							v-model="outletSearch"
							type="search"
							class="form-input field-control"
							data-allowed-outlets-search
							:placeholder="t('suppliers.allowedOutletsSearch')"
						/>

						<div v-if="loadingOutlets" class="outlet-list-empty">
							{{ t("suppliers.loadingOutlets") }}
						</div>
						<div v-else-if="!filteredOutlets.length" class="outlet-list-empty">
							{{ t("suppliers.allowedOutletsEmpty") }}
						</div>
						<div v-else class="outlet-checklist">
							<label
								v-for="item in filteredOutlets"
								:key="item.name"
								class="outlet-check-row"
							>
								<input
									type="checkbox"
									:data-allowed-outlet="item.name"
									:checked="form.allowed_outlets.includes(item.name)"
									:disabled="saving"
									@change="toggleAllowedOutlet(item.name)"
								/>
								<span class="outlet-check-meta">
									<span class="outlet-check-name">{{ item.outlet_name || item.name }}</span>
									<span class="outlet-check-code tabular-nums">{{ item.outlet_code || item.name }}</span>
								</span>
								<span class="outlet-check-tags">
									<StatusBadge
										v-if="isFrcOutlet(item)"
										:label="t('suppliers.frcTag')"
										tone="primary"
									/>
									<StatusBadge
										v-if="!Number(item.is_active)"
										:label="t('common.inactive')"
										tone="gray"
									/>
								</span>
							</label>
						</div>
					</div>
				</div>
			</form>
		</FormPageSheet>

		<ConfirmDialog
			v-if="pendingDelete"
			tone="danger"
			:title="t('suppliers.deleteTitle')"
			:message="t('suppliers.deleteMessage', { name: pendingDelete.supplier_name })"
			:confirm-label="t('common.delete')"
			:loading="deleting"
			@confirm="confirmDelete"
			@close="cancelDelete"
		/>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const isGlobalAdmin = computed(() => auth.isGlobalAdmin)

const suppliers = ref([])
const allOutlets = ref([])
const loadingOutlets = ref(false)
const outletSearch = ref("")
const searchQuery = ref("")
const includeInactive = ref(false)
const filterOpen = ref(false)
const loading = ref(false)
const saving = ref(false)
const deleting = ref(false)
const dialogOpen = ref(false)
const formError = ref("")
const pendingDelete = ref(null)
const notice = reactive({ type: "info", message: "" })
const form = reactive(emptyForm())

let loadSeq = 0
let dialogSeq = 0
let deleteSeq = 0
let searchTimer = null

const columns = computed(() => [
	{ key: "supplier_name", label: t("suppliers.colName") },
	{ key: "scope", label: t("suppliers.colScope"), width: "160px" },
	{ key: "phone", label: t("suppliers.colPhone"), width: "150px" },
	{ key: "address", label: t("suppliers.colAddress") },
	{ key: "status", label: t("common.status"), width: "110px" },
])

const isReadOnly = computed(() => Boolean(form.name) && !form.can_edit)

const sheetTitle = computed(() => {
	if (!form.name) {
		return t("suppliers.add")
	}
	return isReadOnly.value ? t("suppliers.detail") : t("suppliers.edit")
})

const filteredOutlets = computed(() => {
	const needle = outletSearch.value.trim().toLowerCase()
	if (!needle) {
		return allOutlets.value
	}
	return allOutlets.value.filter((row) => {
		const name = String(row.outlet_name || "").toLowerCase()
		const code = String(row.outlet_code || row.name || "").toLowerCase()
		return name.includes(needle) || code.includes(needle)
	})
})

function emptyForm() {
	return {
		name: "",
		supplier_name: "",
		phone: "",
		address: "",
		notes: "",
		is_hq_supplier: false,
		is_global: false,
		is_active: true,
		allowed_outlets: [],
		can_edit: true,
	}
}

function isFrcOutlet(row) {
	return Boolean(
		String(row?.hq_customer_name || "").trim() ||
			(row?.hq_bridge_mode && row.hq_bridge_mode !== "Off"),
	)
}

function formatGlobalScope(row) {
	if (Number(row.applies_to_all_frc) || (Number(row.is_global) && Number(row.is_hq_supplier))) {
		return t("suppliers.scopeAllFrc")
	}
	if (!isGlobalAdmin.value) {
		return t("suppliers.scopeGlobal")
	}
	const count = Number(row.allowed_outlet_count ?? row.allowed_outlets?.length ?? 0)
	return t("suppliers.scopeGlobalCount", { count })
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function clearSearchTimer() {
	if (searchTimer) {
		clearTimeout(searchTimer)
		searchTimer = null
	}
}

function scheduleSearch() {
	clearSearchTimer()
	searchTimer = setTimeout(() => {
		loadSuppliers()
	}, 250)
}

function applyFilters() {
	clearSearchTimer()
	filterOpen.value = false
	loadSuppliers()
}

function resetFilters() {
	clearSearchTimer()
	searchQuery.value = ""
	includeInactive.value = false
	filterOpen.value = false
	loadSuppliers()
}

async function ensureOutletsLoaded() {
	if (!isGlobalAdmin.value || loadingOutlets.value) {
		return
	}
	loadingOutlets.value = true
	try {
		const rows = await callMethod("ropi_pos_2.api.admin.list_outlets", {
			include_inactive: 1,
		})
		allOutlets.value = Array.isArray(rows) ? rows : []
	} catch {
		allOutlets.value = auth.outlets || []
	} finally {
		loadingOutlets.value = false
	}
}

function toggleAllowedOutlet(outletCode) {
	const idx = form.allowed_outlets.indexOf(outletCode)
	if (idx >= 0) {
		form.allowed_outlets.splice(idx, 1)
	} else {
		form.allowed_outlets.push(outletCode)
	}
}

function selectAllFrcOutlets() {
	const frcCodes = allOutlets.value
		.filter((row) => Number(row.is_active) && isFrcOutlet(row))
		.map((row) => row.name)
	form.allowed_outlets = Array.from(new Set([...form.allowed_outlets, ...frcCodes]))
}

function clearAllowedOutlets() {
	form.allowed_outlets = []
}

async function loadSuppliers() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		loading.value = false
		suppliers.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const rows = await callMethod("ropi_pos_2.api.purchasing.list_suppliers", {
			outlet,
			search: searchQuery.value.trim() || null,
			include_inactive: includeInactive.value ? 1 : 0,
			include_all_global: isGlobalAdmin.value ? 1 : 0,
		})
		if (seq !== loadSeq || activeOutlet.value !== outlet) {
			return
		}
		suppliers.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== loadSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("common.loadFailed"))
	} finally {
		if (seq === loadSeq) {
			loading.value = false
		}
	}
}

function openCreateDialog() {
	dialogSeq += 1
	formError.value = ""
	outletSearch.value = ""
	Object.assign(form, emptyForm())
	dialogOpen.value = true
	if (isGlobalAdmin.value) {
		ensureOutletsLoaded()
	}
}

function openEditDialog(row) {
	dialogSeq += 1
	formError.value = ""
	outletSearch.value = ""
	const isGlobal = Boolean(Number(row.is_global))
	const canEdit =
		row.can_edit !== undefined
			? Boolean(Number(row.can_edit))
			: isGlobalAdmin.value || !isGlobal
	Object.assign(form, {
		name: row.name,
		supplier_name: row.supplier_name || "",
		phone: row.phone || "",
		address: row.address || "",
		notes: row.notes || "",
		is_hq_supplier: Boolean(Number(row.is_hq_supplier)),
		is_global: isGlobal,
		is_active: Boolean(Number(row.is_active ?? 1)),
		allowed_outlets: Array.isArray(row.allowed_outlets) ? [...row.allowed_outlets] : [],
		can_edit: canEdit,
	})
	dialogOpen.value = true
	if (isGlobalAdmin.value && isGlobal) {
		ensureOutletsLoaded()
	}
}

function closeDialog() {
	if (!saving.value && !deleting.value) {
		dialogSeq += 1
		dialogOpen.value = false
		formError.value = ""
	}
}

async function submitForm() {
	if (saving.value || isReadOnly.value) {
		return
	}
	formError.value = ""
	const outlet = activeOutlet.value
	if (!outlet) {
		formError.value = t("common.noOutlet")
		return
	}
	const supplierName = String(form.supplier_name || "").trim()
	if (!supplierName) {
		formError.value = t("suppliers.nameRequired")
		return
	}

	const data = {
		...(form.name ? { name: form.name } : {}),
		supplier_name: supplierName,
		phone: String(form.phone || "").trim(),
		address: String(form.address || "").trim(),
		notes: String(form.notes || "").trim(),
		is_hq_supplier: form.is_hq_supplier ? 1 : 0,
		is_active: form.is_active ? 1 : 0,
	}
	if (isGlobalAdmin.value) {
		if (!form.name) {
			data.is_global = form.is_global ? 1 : 0
		}
		if (form.is_global) {
			data.allowed_outlets = [...form.allowed_outlets]
		}
	}

	const reqOutlet = outlet
	const reqDialogSeq = dialogSeq
	const isCurrentSave = () =>
		activeOutlet.value === reqOutlet && dialogSeq === reqDialogSeq

	saving.value = true
	try {
		await callMethod("ropi_pos_2.api.purchasing.save_supplier", {
			outlet: reqOutlet,
			data,
		})
		if (!isCurrentSave()) {
			return
		}
		saving.value = false
		dialogSeq += 1
		dialogOpen.value = false
		setNotice("success", t("suppliers.saved", { name: supplierName }))
		await loadSuppliers()
	} catch (error) {
		if (!isCurrentSave()) {
			return
		}
		formError.value = error?.message || t("common.saveFailed")
	} finally {
		if (isCurrentSave()) {
			saving.value = false
		}
	}
}

function requestDelete(row) {
	deleteSeq += 1
	pendingDelete.value = { name: row.name, supplier_name: row.supplier_name }
}

function cancelDelete() {
	if (!deleting.value) {
		deleteSeq += 1
		pendingDelete.value = null
	}
}

async function confirmDelete() {
	if (!pendingDelete.value || !activeOutlet.value || deleting.value) {
		return
	}
	const reqOutlet = activeOutlet.value
	const reqDeleteSeq = deleteSeq
	const target = pendingDelete.value
	const isCurrentDelete = () =>
		activeOutlet.value === reqOutlet && deleteSeq === reqDeleteSeq

	deleting.value = true
	try {
		const result = await callMethod("ropi_pos_2.api.purchasing.delete_supplier", {
			outlet: reqOutlet,
			name: target.name,
		})
		if (!isCurrentDelete()) {
			return
		}
		deleting.value = false
		deleteSeq += 1
		pendingDelete.value = null
		dialogSeq += 1
		dialogOpen.value = false
		if (result?.action === "archived") {
			setNotice("warning", t("common.archivedNotice", { name: target.supplier_name }))
		} else {
			setNotice("success", t("common.deletedNotice", { name: target.supplier_name }))
		}
		await loadSuppliers()
	} catch (error) {
		if (!isCurrentDelete()) {
			return
		}
		deleting.value = false
		deleteSeq += 1
		pendingDelete.value = null
		setNotice("error", error?.message || t("common.deleteFailed"))
	} finally {
		if (isCurrentDelete()) {
			deleting.value = false
		}
	}
}

watch(
	() => form.is_global,
	(enabled) => {
		if (enabled && isGlobalAdmin.value && !allOutlets.value.length) {
			ensureOutletsLoaded()
		}
	},
)

watch(
	activeOutlet,
	() => {
		clearSearchTimer()
		dialogSeq += 1
		deleteSeq += 1
		saving.value = false
		deleting.value = false
		dialogOpen.value = false
		pendingDelete.value = null
		formError.value = ""
		clearNotice()
		loadSuppliers()
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	clearSearchTimer()
})
</script>

<style scoped>
.master-page {
	width: 100%;
	max-width: 1120px;
	margin: 0 auto;
}
.page-notice {
	margin-bottom: 14px;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 20px;
}
.table-card {
	padding: 0;
	overflow: hidden;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
}
.supplier-name-cell {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.cell-primary {
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.cell-address {
	color: var(--v2-muted, #64748b);
	font-size: 13px;
}
.action-btn {
	min-height: 44px;
	padding: 0 14px;
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.control-btn {
	min-height: 44px;
	min-width: 44px;
}
.danger-outline {
	border-color: rgba(239, 68, 68, 0.35);
	color: var(--danger, #dc2626);
}
.danger-outline:hover:not(:disabled) {
	background: rgba(239, 68, 68, 0.08);
	border-color: var(--danger, #dc2626);
}
.dialog-form {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.form-label {
	font-size: 13px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.required {
	color: var(--danger, #dc2626);
}
.field-control {
	min-height: 44px;
}
.form-textarea {
	padding: 10px 12px;
	min-height: 68px;
	resize: vertical;
	font-family: inherit;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 10px;
	min-height: 44px;
	font-size: 14px;
	font-weight: 500;
	color: var(--v2-ink, #0f172a);
	cursor: pointer;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
.scope-box {
	border-top: 1px solid var(--v2-border, #e8eef6);
	padding-top: 12px;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.scope-hint {
	margin: 0;
	font-size: 12px;
	color: var(--v2-muted, #64748b);
	line-height: 1.45;
}
.allowed-outlets-panel {
	margin-top: 6px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	padding: 14px;
	background: var(--v2-surface-subtle, #f8fafc);
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.allowed-outlets-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.allowed-outlets-title {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	font-size: 13px;
	color: var(--v2-ink, #0f172a);
}
.count-pill {
	font-size: 12px;
	font-weight: 600;
	padding: 2px 8px;
	border-radius: 999px;
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
}
.allowed-outlets-quick {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.quick-btn {
	min-height: 34px;
	padding: 0 10px;
	font-size: 12px;
}
.outlet-checklist {
	max-height: 240px;
	overflow-y: auto;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 10px;
	background: #ffffff;
	divide-y: 1px solid var(--v2-border, #e8eef6);
}
.outlet-check-row {
	display: flex;
	align-items: center;
	gap: 10px;
	padding: 10px 12px;
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	cursor: pointer;
}
.outlet-check-row:last-child {
	border-bottom: none;
}
.outlet-check-row:hover {
	background: #f8fafc;
}
.outlet-check-row input[type="checkbox"] {
	width: 18px;
	height: 18px;
	flex-shrink: 0;
	accent-color: var(--primary, #0070cc);
}
.outlet-check-meta {
	display: flex;
	flex-direction: column;
	min-width: 0;
	flex: 1;
}
.outlet-check-name {
	font-size: 13px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.outlet-check-code {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.outlet-check-tags {
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.outlet-list-empty {
	padding: 18px;
	text-align: center;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
	background: #ffffff;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 10px;
}
@media (max-width: 640px) {
	.form-grid-2 {
		grid-template-columns: 1fr;
	}
}
</style>
