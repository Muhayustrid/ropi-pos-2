<template>
	<section class="master-page">
		<PageHeader title="expenses.title">
			<template #actions>
				<button
					v-if="activeTab === 'categories'"
					type="button"
					class="btn btn-primary action-btn"
					data-add-expense-category
					:disabled="!activeOutlet"
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("expenses.addCategory") }}</span>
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
			<div class="page-toolbar">
				<div
					class="page-tabs"
					role="tablist"
					:aria-label="t('expenses.tabsLabel')"
				>
					<button
						id="tab-expense-categories"
						type="button"
						role="tab"
						data-tab="categories"
						class="tab-btn"
						:class="{ active: activeTab === 'categories' }"
						:aria-selected="String(activeTab === 'categories')"
						aria-controls="panel-expense-categories"
						@click="activeTab = 'categories'"
					>
						<span class="ms" aria-hidden="true">category</span>
						<span>{{ t("expenses.tabCategories") }}</span>
						<span class="badge badge-gray">{{ categories.length }}</span>
					</button>
					<button
						id="tab-expense-entries"
						type="button"
						role="tab"
						data-tab="entries"
						class="tab-btn"
						:class="{ active: activeTab === 'entries' }"
						:aria-selected="String(activeTab === 'entries')"
						aria-controls="panel-expense-entries"
						@click="activeTab = 'entries'"
					>
						<span class="ms" aria-hidden="true">payments</span>
						<span>{{ t("expenses.tabEntries") }}</span>
					</button>
				</div>

				<div v-if="activeTab === 'categories'" class="toolbar-controls">
					<label class="checkbox-control">
						<input
							v-model="includeInactive"
							type="checkbox"
							data-include-inactive
							@change="loadCategories"
						/>
						<span>{{ t("common.showInactive") }}</span>
					</label>
					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						:aria-label="t('common.refresh')"
						:disabled="loading"
						@click="loadCategories"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</div>
			</div>

			<div
				id="panel-expense-categories"
				v-show="activeTab === 'categories'"
				role="tabpanel"
				aria-labelledby="tab-expense-categories"
				class="panel-card table-card"
			>
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<DataTable v-else :rows="categories" :columns="columns" row-key="name">
					<template #cell-category_name="{ row }">
						<strong class="cell-primary">{{ row.category_name }}</strong>
					</template>
					<template #cell-sort_order="{ row }">
						<span class="tabular-nums">{{ row.sort_order ?? 0 }}</span>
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
								:data-edit-expense-category="row.name"
								:aria-label="`${t('common.edit')} ${row.category_name}`"
								@click="openEditDialog(row)"
							>
								<span class="ms" aria-hidden="true">edit</span>
							</button>
							<button
								type="button"
								class="btn btn-outline btn-icon row-action-btn danger-outline"
								:data-delete-expense-category="row.name"
								:aria-label="`${t('common.delete')} ${row.category_name}`"
								@click="requestDelete(row)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
					</template>
					<template #empty>
						<EmptyState
							icon="category"
							:title="t('expenses.emptyCategoriesTitle')"
							:message="t('expenses.emptyCategoriesBody')"
						/>
					</template>
				</DataTable>
			</div>

			<div
				id="panel-expense-entries"
				v-show="activeTab === 'entries'"
				role="tabpanel"
				aria-labelledby="tab-expense-entries"
				class="panel-card entries-placeholder"
			>
				<NoticeBanner
					type="info"
					:inline="true"
					:dismissible="false"
					:message="t('expenses.phase5Banner')"
				/>
				<div class="entries-empty">
					<EmptyState
						icon="info"
						:title="t('expenses.phase5Title')"
						:message="t('expenses.phase5Body')"
					/>
				</div>
			</div>
		</template>

		<CashierDialog
			v-if="dialogOpen"
			form-sheet
			size="medium"
			:title="form.name ? t('expenses.editCategory') : t('expenses.addCategory')"
			:busy="saving"
			@close="closeDialog"
		>
			<form
				id="expense-category-form"
				data-expense-category-form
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
					<label for="exp-cat-name" class="form-label">
						{{ t("expenses.nameLabel") }} <span class="required">*</span>
					</label>
					<input
						id="exp-cat-name"
						v-model="form.category_name"
						type="text"
						class="form-input field-control"
						data-expense-category-name
						:placeholder="t('expenses.namePlaceholder')"
					/>
				</div>

				<div class="form-grid-2">
					<div class="form-field">
						<label for="exp-cat-sort" class="form-label">
							{{ t("common.sortOrder") }}
						</label>
						<input
							id="exp-cat-sort"
							v-model="form.sort_order"
							type="number"
							step="1"
							class="form-input field-control tabular-nums"
							data-expense-category-sort
						/>
					</div>
					<div class="form-field checkbox-field">
						<label class="checkbox-control">
							<input v-model="form.is_active" type="checkbox" />
							<span>{{ t("common.active") }}</span>
						</label>
					</div>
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
					form="expense-category-form"
					class="btn btn-primary action-btn"
					data-save-expense-category
					:disabled="saving"
				>
					{{ saving ? t("common.saving") : t("common.save") }}
				</button>
			</template>
		</CashierDialog>

		<ConfirmDialog
			v-if="pendingDelete"
			tone="danger"
			:title="t('expenses.deleteTitle')"
			:message="t('expenses.deleteMessage', { name: pendingDelete.category_name })"
			:confirm-label="t('common.delete')"
			:loading="deleting"
			@confirm="confirmDelete"
			@close="cancelDelete"
		/>
	</section>
</template>

<script setup>
import { computed, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"
import { parseCleanInteger } from "@/utils/masterHelpers"

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const activeTab = ref("categories")
const includeInactive = ref(false)
const categories = ref([])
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

const columns = computed(() => [
	{ key: "category_name", label: t("expenses.colCategory") },
	{ key: "sort_order", label: t("common.sortOrder"), class: "text-right", width: "100px" },
	{ key: "status", label: t("common.status"), width: "120px" },
	{ key: "actions", label: t("common.actions"), class: "text-right", width: "120px" },
])

function emptyForm() {
	return {
		name: "",
		category_name: "",
		sort_order: 0,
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

async function loadCategories() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		loading.value = false
		categories.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const rows = await callMethod("ropi_pos_2.api.finance.list_expense_categories", {
			outlet,
			include_inactive: includeInactive.value ? 1 : 0,
		})
		if (seq !== loadSeq || activeOutlet.value !== outlet) {
			return
		}
		categories.value = Array.isArray(rows) ? rows : []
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
		category_name: row.category_name || "",
		sort_order: Number(row.sort_order ?? 0),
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
	const categoryName = String(form.category_name || "").trim()
	if (!categoryName) {
		formError.value = t("expenses.nameRequired")
		return
	}
	const sortOrder = parseCleanInteger(form.sort_order)
	if (sortOrder === null) {
		formError.value = t("common.invalidSortOrder")
		return
	}

	const data = {
		...(form.name ? { name: form.name } : {}),
		category_name: categoryName,
		sort_order: sortOrder,
		is_active: form.is_active ? 1 : 0,
	}

	const reqOutlet = outlet
	const reqDialogSeq = dialogSeq
	const isCurrentSave = () =>
		activeOutlet.value === reqOutlet && dialogSeq === reqDialogSeq

	saving.value = true
	try {
		await callMethod("ropi_pos_2.api.finance.save_expense_category", {
			outlet: reqOutlet,
			data,
		})
		if (!isCurrentSave()) {
			return
		}
		saving.value = false
		dialogSeq += 1
		dialogOpen.value = false
		setNotice("success", t("expenses.saved", { name: categoryName }))
		await loadCategories()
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
	pendingDelete.value = { name: row.name, category_name: row.category_name }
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
		const result = await callMethod("ropi_pos_2.api.finance.delete_expense_category", {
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
			setNotice("warning", t("common.archivedNotice", { name: target.category_name }))
		} else {
			setNotice("success", t("common.deletedNotice", { name: target.category_name }))
		}
		await loadCategories()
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
		dialogSeq += 1
		deleteSeq += 1
		saving.value = false
		deleting.value = false
		dialogOpen.value = false
		pendingDelete.value = null
		formError.value = ""
		clearNotice()
		loadCategories()
	},
	{ immediate: true },
)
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
.page-toolbar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
	margin-bottom: 14px;
}
.page-tabs {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	padding: 4px;
	border-radius: 12px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
}
.tab-btn {
	min-height: 40px;
	padding: 0 14px;
	border: 0;
	border-radius: 9px;
	background: transparent;
	color: var(--v2-muted, #64748b);
	font: inherit;
	font-size: 13.5px;
	font-weight: 600;
	display: inline-flex;
	align-items: center;
	gap: 8px;
	cursor: pointer;
}
.tab-btn.active {
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
}
.tab-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 1px;
}
.toolbar-controls {
	display: flex;
	align-items: center;
	gap: 10px;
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
.entries-placeholder {
	display: flex;
	flex-direction: column;
	gap: 20px;
}
.entries-empty {
	padding: 20px 0;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
}
.cell-primary {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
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
.checkbox-field {
	justify-content: flex-end;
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
	.tab-btn,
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
}
</style>
