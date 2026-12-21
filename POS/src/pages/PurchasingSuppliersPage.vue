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
				<DataTable v-else :rows="suppliers" :columns="columns" row-key="name">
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
					<template #cell-actions="{ row }">
						<div class="row-actions">
							<button
								type="button"
								class="btn btn-secondary btn-icon row-action-btn"
								:data-edit-supplier="row.name"
								:aria-label="`${t('common.edit')} ${row.supplier_name}`"
								@click="openEditDialog(row)"
							>
								<span class="ms" aria-hidden="true">edit</span>
							</button>
							<button
								type="button"
								class="btn btn-outline btn-icon row-action-btn danger-outline"
								:data-delete-supplier="row.name"
								:aria-label="`${t('common.delete')} ${row.supplier_name}`"
								@click="requestDelete(row)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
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

		<CashierDialog
			v-if="dialogOpen"
			form-sheet
			size="medium"
			:title="form.name ? t('suppliers.edit') : t('suppliers.add')"
			:busy="saving"
			@close="closeDialog"
		>
			<form
				id="supplier-form"
				data-supplier-form
				class="dialog-form"
				@submit.prevent="submitForm"
			>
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
						:placeholder="t('suppliers.notesPlaceholder')"
					/>
				</div>

				<div class="form-grid-2">
					<label class="checkbox-control">
						<input
							v-model="form.is_hq_supplier"
							type="checkbox"
							data-supplier-hq
						/>
						<span>{{ t("suppliers.hqLabel") }}</span>
					</label>
					<label class="checkbox-control">
						<input v-model="form.is_active" type="checkbox" />
						<span>{{ t("common.active") }}</span>
					</label>
				</div>
			</form>

			<template #footer>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="saving"
					@click="closeDialog"
				>
					{{ t("common.cancel") }}
				</button>
				<button
					type="submit"
					form="supplier-form"
					class="btn btn-primary action-btn"
					data-save-supplier
					:disabled="saving"
				>
					{{ saving ? t("common.saving") : t("common.save") }}
				</button>
			</template>
		</CashierDialog>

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
import CashierDialog from "@/components/ui/CashierDialog.vue"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const suppliers = ref([])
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
	{ key: "phone", label: t("suppliers.colPhone"), width: "160px" },
	{ key: "address", label: t("suppliers.colAddress") },
	{ key: "status", label: t("common.status"), width: "110px" },
	{ key: "actions", label: t("common.actions"), class: "text-right", width: "112px" },
])

function emptyForm() {
	return {
		name: "",
		supplier_name: "",
		phone: "",
		address: "",
		notes: "",
		is_hq_supplier: false,
		is_active: true,
	}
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
	Object.assign(form, emptyForm())
	dialogOpen.value = true
}

function openEditDialog(row) {
	dialogSeq += 1
	formError.value = ""
	Object.assign(form, {
		name: row.name,
		supplier_name: row.supplier_name || "",
		phone: row.phone || "",
		address: row.address || "",
		notes: row.notes || "",
		is_hq_supplier: Boolean(Number(row.is_hq_supplier)),
		is_active: Boolean(Number(row.is_active ?? 1)),
	})
	dialogOpen.value = true
}

function closeDialog() {
	if (!saving.value) {
		dialogSeq += 1
		dialogOpen.value = false
		formError.value = ""
	}
}

async function submitForm() {
	if (saving.value) {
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
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.cell-address {
	display: inline-block;
	max-width: 280px;
	color: var(--v2-muted, #64748b);
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
.row-actions {
	display: inline-flex;
	align-items: center;
	justify-content: flex-end;
	gap: 6px;
}
.action-btn,
.control-btn,
.row-action-btn,
.checkbox-control,
.field-control {
	min-height: 40px;
}
.control-btn,
.row-action-btn {
	min-width: 40px;
	justify-content: center;
}
.danger-outline {
	color: #b91c1c;
	border-color: #fecaca;
}
.danger-outline:hover:not(:disabled) {
	background: #fef2f2;
}
.dialog-form {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 14px;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 8px;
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
@media (max-width: 767px) {
	.action-btn,
	.control-btn,
	.row-action-btn,
	.checkbox-control,
	.field-control {
		min-height: 44px;
	}
	.control-btn,
	.row-action-btn {
		min-width: 44px;
	}
	.form-grid-2 {
		grid-template-columns: minmax(0, 1fr);
	}
	.cell-address {
		max-width: 180px;
	}
}
</style>
