<template>
	<section class="master-page">
		<PageHeader title="customers.title">
			<template #actions>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-add-customer
					:disabled="!activeOutlet"
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("customers.add") }}</span>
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
				:placeholder="t('customers.searchPlaceholder')"
				:filter-count="activeFilterCount"
				@update:search="scheduleSearch"
				@apply="applyFilters"
				@reset="resetFilters"
			>
				<template #filters>
					<div class="filter-fields">
						<label v-if="canManage" class="checkbox-control">
							<input
								v-model="includeInactive"
								type="checkbox"
								data-filter-inactive
							/>
							<span>{{ t("common.showInactive") }}</span>
						</label>
						<p v-else class="filter-hint">
							{{ t("customers.cashierFilterHint") }}
						</p>
					</div>
				</template>
				<template #actions>
					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						:aria-label="t('common.refresh')"
						:disabled="loading"
						@click="loadCustomers"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</template>
			</FilterBar>

			<div class="panel-card table-card">
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<DataTable v-else :rows="customers" :columns="columns" row-key="name">
					<template #cell-customer_name="{ row }">
						<strong class="cell-primary">{{ row.customer_name }}</strong>
					</template>
					<template #cell-phone="{ row }">
						<span class="tabular-nums">{{ row.phone || "-" }}</span>
					</template>
					<template #cell-notes="{ row }">
						<span class="cell-notes">{{ row.notes || "-" }}</span>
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
								class="btn btn-secondary action-btn history-btn"
								:data-customer-history="row.name"
								:aria-label="t('customers.historyAria', { name: row.customer_name })"
								@click="openHistoryDialog(row)"
							>
								<span class="ms" aria-hidden="true">history</span>
								<span class="history-label">{{ t("customers.historyAction") }}</span>
							</button>
							<button
								v-if="canManage"
								type="button"
								class="btn btn-secondary btn-icon row-action-btn"
								:data-edit-customer="row.name"
								:aria-label="`${t('common.edit')} ${row.customer_name}`"
								@click="openEditDialog(row)"
							>
								<span class="ms" aria-hidden="true">edit</span>
							</button>
							<button
								v-if="canManage"
								type="button"
								class="btn btn-outline btn-icon row-action-btn danger-outline"
								:data-delete-customer="row.name"
								:aria-label="`${t('common.delete')} ${row.customer_name}`"
								@click="requestDelete(row)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
					</template>
					<template #empty>
						<EmptyState
							icon="people"
							:title="t('customers.emptyTitle')"
							:message="t('customers.emptyBody')"
						/>
					</template>
				</DataTable>
			</div>
		</template>

		<CashierDialog
			v-if="dialogOpen"
			form-sheet
			size="medium"
			:title="form.name ? t('customers.edit') : t('customers.add')"
			:busy="saving"
			@close="closeDialog"
		>
			<form
				id="customer-form"
				data-customer-form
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
					<label for="cust-name" class="form-label">
						{{ t("customers.nameLabel") }} <span class="required">*</span>
					</label>
					<input
						id="cust-name"
						v-model="form.customer_name"
						type="text"
						class="form-input field-control"
						data-customer-name
						:placeholder="t('customers.namePlaceholder')"
					/>
				</div>

				<div class="form-field">
					<label for="cust-phone" class="form-label">
						{{ t("customers.phoneLabel") }}
					</label>
					<input
						id="cust-phone"
						v-model="form.phone"
						type="tel"
						class="form-input field-control tabular-nums"
						data-customer-phone
						:placeholder="t('customers.phonePlaceholder')"
					/>
				</div>

				<div class="form-field">
					<label for="cust-notes" class="form-label">
						{{ t("customers.notesLabel") }}
					</label>
					<textarea
						id="cust-notes"
						v-model="form.notes"
						rows="3"
						class="form-input form-textarea"
						:placeholder="t('customers.notesPlaceholder')"
					/>
				</div>

				<label v-if="canManage" class="checkbox-control">
					<input v-model="form.is_active" type="checkbox" />
					<span>{{ t("common.active") }}</span>
				</label>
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
					form="customer-form"
					class="btn btn-primary action-btn"
					data-save-customer
					:disabled="saving"
				>
					{{ saving ? t("common.saving") : t("common.save") }}
				</button>
			</template>
		</CashierDialog>

		<CashierDialog
			v-if="historyCustomer"
			size="large"
			data-history-dialog
			:title="t('customers.historyTitle', { name: historyCustomer.customer_name })"
			@close="closeHistoryDialog"
		>
			<div v-if="historyLoading" class="loading-box">{{ t("common.loading") }}</div>
			<NoticeBanner
				v-else-if="historyError"
				type="error"
				:inline="true"
				:dismissible="false"
				:message="historyError"
			/>
			<DataTable
				v-else
				:rows="historyRows"
				:columns="historyColumns"
				row-key="name"
			>
				<template #cell-order_no="{ row }">
					<strong class="cell-primary tabular-nums">{{ row.order_no || row.name }}</strong>
				</template>
				<template #cell-order_datetime="{ row }">
					<span class="tabular-nums">{{ formatDateTime(row.order_datetime) || "-" }}</span>
				</template>
				<template #cell-status="{ row }">
					<StatusBadge
						:label="orderStatusBadge(row).label"
						:tone="orderStatusBadge(row).tone"
					/>
				</template>
				<template #cell-grand_total="{ row }">
					<span class="tabular-nums cell-strong">{{ formatRupiah(row.grand_total) }}</span>
				</template>
				<template #cell-payment_method_name="{ row }">
					<span>{{ row.payment_method_name || "-" }}</span>
				</template>
				<template #empty>
					<EmptyState
						icon="history"
						:title="t('customers.historyEmptyTitle')"
						:message="t('customers.historyEmptyBody')"
					/>
				</template>
			</DataTable>

			<template #footer>
				<button
					v-if="historyError"
					type="button"
					class="btn btn-secondary action-btn"
					@click="loadHistory(historyCustomer)"
				>
					<span class="ms" aria-hidden="true">refresh</span>
					<span>{{ t("context.retry") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-primary action-btn"
					@click="closeHistoryDialog"
				>
					{{ t("common.close") }}
				</button>
			</template>
		</CashierDialog>

		<ConfirmDialog
			v-if="pendingDelete && canManage"
			tone="danger"
			:title="t('customers.deleteTitle')"
			:message="t('customers.deleteMessage', { name: pendingDelete.customer_name })"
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
import { ROLE_ADMIN, ROLE_MANAGER } from "@/router"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"

const HISTORY_LIMIT = 50

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const canManage = computed(() => auth.canAccess([ROLE_MANAGER, ROLE_ADMIN]))

const customers = ref([])
const searchQuery = ref("")
const includeInactive = ref(false)
const filterOpen = ref(false)
const loading = ref(false)
const saving = ref(false)
const deleting = ref(false)
const dialogOpen = ref(false)
const formError = ref("")
const pendingDelete = ref(null)
const historyCustomer = ref(null)
const historyRows = ref([])
const historyLoading = ref(false)
const historyError = ref("")
const notice = reactive({ type: "info", message: "" })
const form = reactive(emptyForm())

let loadSeq = 0
let dialogSeq = 0
let deleteSeq = 0
let historySeq = 0
let searchTimer = null

const activeFilterCount = computed(() =>
	canManage.value && includeInactive.value ? 1 : 0,
)

const columns = computed(() => [
	{ key: "customer_name", label: t("customers.colName") },
	{ key: "phone", label: t("customers.colPhone"), width: "160px" },
	{ key: "notes", label: t("customers.colNotes") },
	{ key: "status", label: t("common.status"), width: "110px" },
	{
		key: "actions",
		label: t("common.actions"),
		class: "text-right",
		width: canManage.value ? "210px" : "120px",
	},
])

const historyColumns = computed(() => [
	{ key: "order_no", label: t("customers.historyOrderNo"), width: "170px" },
	{ key: "order_datetime", label: t("customers.historyDate"), width: "170px" },
	{ key: "status", label: t("customers.historyStatus"), width: "110px" },
	{ key: "grand_total", label: t("customers.historyTotal"), class: "text-right", width: "140px" },
	{ key: "payment_method_name", label: t("customers.historyPayment"), width: "140px" },
])

function emptyForm() {
	return {
		name: "",
		customer_name: "",
		phone: "",
		notes: "",
		is_active: true,
	}
}

function orderStatusBadge(row) {
	if (Number(row.is_return) || row.status === "Returned") {
		return { label: t("customers.orderStatusReturned"), tone: "warning" }
	}
	if (row.status === "Voided") {
		return { label: t("customers.orderStatusVoided"), tone: "danger" }
	}
	if (row.status === "Paid") {
		return { label: t("customers.orderStatusPaid"), tone: "success" }
	}
	return { label: row.status || "-", tone: "gray" }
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
		loadCustomers()
	}, 250)
}

function applyFilters() {
	clearSearchTimer()
	filterOpen.value = false
	loadCustomers()
}

function resetFilters() {
	clearSearchTimer()
	searchQuery.value = ""
	includeInactive.value = false
	filterOpen.value = false
	loadCustomers()
}

async function loadCustomers() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		loading.value = false
		customers.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const rows = await callMethod("ropi_pos_2.api.catalog.list_customers", {
			outlet,
			search: searchQuery.value.trim() || null,
			include_inactive: canManage.value && includeInactive.value ? 1 : 0,
		})
		if (seq !== loadSeq || activeOutlet.value !== outlet) {
			return
		}
		customers.value = Array.isArray(rows) ? rows : []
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
	if (!canManage.value) {
		return
	}
	dialogSeq += 1
	formError.value = ""
	Object.assign(form, {
		name: row.name,
		customer_name: row.customer_name || "",
		phone: row.phone || "",
		notes: row.notes || "",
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
	if (form.name && !canManage.value) {
		return
	}
	const customerName = String(form.customer_name || "").trim()
	if (!customerName) {
		formError.value = t("customers.nameRequired")
		return
	}

	const data = {
		...(form.name ? { name: form.name } : {}),
		customer_name: customerName,
		phone: String(form.phone || "").trim(),
		notes: String(form.notes || "").trim(),
		...(canManage.value ? { is_active: form.is_active ? 1 : 0 } : {}),
	}

	const reqOutlet = outlet
	const reqDialogSeq = dialogSeq
	const isCurrentSave = () =>
		activeOutlet.value === reqOutlet && dialogSeq === reqDialogSeq

	saving.value = true
	try {
		await callMethod("ropi_pos_2.api.catalog.save_customer", {
			outlet: reqOutlet,
			data,
		})
		if (!isCurrentSave()) {
			return
		}
		saving.value = false
		dialogSeq += 1
		dialogOpen.value = false
		setNotice("success", t("customers.saved", { name: customerName }))
		await loadCustomers()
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

function openHistoryDialog(row) {
	historyCustomer.value = row
	loadHistory(row)
}

function closeHistoryDialog() {
	historySeq += 1
	historyCustomer.value = null
	historyRows.value = []
	historyError.value = ""
	historyLoading.value = false
}

async function loadHistory(row) {
	const outlet = activeOutlet.value
	if (!outlet || !row?.name) {
		historySeq += 1
		historyLoading.value = false
		historyRows.value = []
		return
	}
	const reqOutlet = outlet
	const reqHistorySeq = ++historySeq
	historyLoading.value = true
	historyError.value = ""
	historyRows.value = []
	try {
		const rows = await callMethod("ropi_pos_2.api.catalog.get_customer_history", {
			outlet: reqOutlet,
			customer: row.name,
			limit: HISTORY_LIMIT,
		})
		if (reqHistorySeq !== historySeq || activeOutlet.value !== reqOutlet) {
			return
		}
		historyRows.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (reqHistorySeq !== historySeq || activeOutlet.value !== reqOutlet) {
			return
		}
		historyError.value = error?.message || t("customers.historyLoadFailed")
	} finally {
		if (reqHistorySeq === historySeq) {
			historyLoading.value = false
		}
	}
}

function requestDelete(row) {
	if (!canManage.value) {
		return
	}
	deleteSeq += 1
	pendingDelete.value = { name: row.name, customer_name: row.customer_name }
}

function cancelDelete() {
	if (!deleting.value) {
		deleteSeq += 1
		pendingDelete.value = null
	}
}

async function confirmDelete() {
	if (!canManage.value || !pendingDelete.value || !activeOutlet.value || deleting.value) {
		return
	}
	const reqOutlet = activeOutlet.value
	const reqDeleteSeq = deleteSeq
	const target = pendingDelete.value
	const isCurrentDelete = () =>
		activeOutlet.value === reqOutlet && deleteSeq === reqDeleteSeq

	deleting.value = true
	try {
		const result = await callMethod("ropi_pos_2.api.catalog.delete_customer", {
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
			setNotice("warning", t("common.archivedNotice", { name: target.customer_name }))
		} else {
			setNotice("success", t("common.deletedNotice", { name: target.customer_name }))
		}
		await loadCustomers()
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
		historySeq += 1
		saving.value = false
		deleting.value = false
		dialogOpen.value = false
		pendingDelete.value = null
		historyCustomer.value = null
		historyRows.value = []
		historyError.value = ""
		historyLoading.value = false
		formError.value = ""
		clearNotice()
		loadCustomers()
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
.filter-fields {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.filter-hint {
	margin: 0;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
	line-height: 1.45;
}
.cell-primary,
.cell-strong {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.cell-notes {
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
.history-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	padding: 0 12px;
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
	.cell-notes {
		max-width: 180px;
	}
}
</style>
