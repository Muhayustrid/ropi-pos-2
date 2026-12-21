<template>
	<section class="master-page">
		<PageHeader title="payments.title">
			<template #actions>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-add-payment
					:disabled="!activeOutlet || reordering"
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("payments.add") }}</span>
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
				<label class="checkbox-control" :class="{ 'is-disabled': reordering }">
					<input
						v-model="includeInactive"
						type="checkbox"
						data-include-inactive
						:disabled="reordering"
						@change="loadMethods"
					/>
					<span>{{ t("common.showInactive") }}</span>
				</label>
				<button
					type="button"
					class="btn btn-secondary btn-icon control-btn"
					:aria-label="t('common.refresh')"
					:disabled="loading || reordering"
					@click="loadMethods"
				>
					<span class="ms" aria-hidden="true">refresh</span>
				</button>
			</div>

			<div class="panel-card table-card">
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>

				<DataTable v-else :rows="methods" :columns="columns" row-key="name">
					<template #cell-icon="{ row }">
						<span class="method-chip" aria-hidden="true">
							<span class="ms">{{ resolveMethodIcon(row) }}</span>
						</span>
					</template>
					<template #cell-method_name="{ row }">
						<div class="method-name-cell">
							<strong class="cell-primary">{{ row.method_name }}</strong>
							<StatusBadge
								v-if="Number(row.is_default)"
								:label="t('payments.defaultBadge')"
								tone="primary"
							/>
						</div>
					</template>
					<template #cell-payment_category="{ row }">
						<StatusBadge :label="row.payment_category" tone="info" />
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
					<template #cell-reorder="{ row, index }">
						<div class="row-actions">
							<button
								type="button"
								class="btn btn-secondary btn-icon row-action-btn"
								:data-move-up="row.name"
								:aria-label="t('payments.moveUp', { name: row.method_name })"
								:disabled="index === 0 || reordering || saving || deleting"
								@click="moveMethod(index, -1)"
							>
								<span class="ms" aria-hidden="true">arrow_upward</span>
							</button>
							<button
								type="button"
								class="btn btn-secondary btn-icon row-action-btn"
								:data-move-down="row.name"
								:aria-label="t('payments.moveDown', { name: row.method_name })"
								:disabled="index === methods.length - 1 || reordering || saving || deleting"
								@click="moveMethod(index, 1)"
							>
								<span class="ms" aria-hidden="true">arrow_downward</span>
							</button>
						</div>
					</template>
					<template #cell-actions="{ row }">
						<div class="row-actions">
							<button
								type="button"
								class="btn btn-secondary btn-icon row-action-btn"
								:data-edit-payment="row.name"
								:aria-label="`${t('common.edit')} ${row.method_name}`"
								:disabled="reordering"
								@click="openEditDialog(row)"
							>
								<span class="ms" aria-hidden="true">edit</span>
							</button>
							<button
								type="button"
								class="btn btn-outline btn-icon row-action-btn danger-outline"
								:data-delete-payment="row.name"
								:aria-label="`${t('common.delete')} ${row.method_name}`"
								:disabled="reordering"
								@click="requestDelete(row)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
					</template>
					<template #empty>
						<EmptyState
							icon="payments"
							:title="t('payments.emptyTitle')"
							:message="t('payments.emptyBody')"
						/>
					</template>
				</DataTable>
			</div>
		</template>

		<CashierDialog
			v-if="dialogOpen"
			form-sheet
			size="medium"
			:title="form.name ? t('payments.edit') : t('payments.add')"
			:busy="saving"
			@close="closeDialog"
		>
			<form
				id="payment-form"
				data-payment-form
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
					<label for="pm-name" class="form-label">
						{{ t("payments.nameLabel") }} <span class="required">*</span>
					</label>
					<input
						id="pm-name"
						v-model="form.method_name"
						type="text"
						class="form-input field-control"
						data-payment-name
						:placeholder="t('payments.namePlaceholder')"
					/>
				</div>

				<div class="form-grid-2">
					<div class="form-field">
						<label for="pm-category" class="form-label">
							{{ t("payments.categoryLabel") }} <span class="required">*</span>
						</label>
						<select
							id="pm-category"
							:value="form.payment_category"
							class="form-input form-select field-control"
							data-payment-category
							@change="handleCategoryChange($event.target.value)"
						>
							<option v-for="category in PAYMENT_CATEGORIES" :key="category" :value="category">
								{{ category }}
							</option>
						</select>
					</div>

					<div class="form-field">
						<label for="pm-sort" class="form-label">
							{{ t("common.sortOrder") }}
						</label>
						<input
							id="pm-sort"
							v-model="form.sort_order"
							type="number"
							step="1"
							class="form-input field-control tabular-nums"
							data-payment-sort
						/>
					</div>
				</div>

				<div class="form-field">
					<span class="form-label">{{ t("payments.iconLabel") }}</span>
					<div class="icon-grid">
						<button
							v-for="iconName in ICON_OPTIONS"
							:key="iconName"
							type="button"
							class="icon-option"
							:class="{ selected: form.icon === iconName }"
							:data-icon-option="iconName"
							:aria-label="iconName"
							:aria-pressed="String(form.icon === iconName)"
							@click="form.icon = iconName"
						>
							<span class="ms" aria-hidden="true">{{ iconName }}</span>
						</button>
					</div>
				</div>

				<div class="form-grid-2">
					<div class="form-field">
						<label class="checkbox-control">
							<input
								:checked="form.is_active"
								type="checkbox"
								data-payment-active
								@change="handleActiveChange($event.target.checked)"
							/>
							<span>{{ t("common.active") }}</span>
						</label>
					</div>
					<div class="form-field">
						<label class="checkbox-control" :class="{ 'is-disabled': !form.is_active }">
							<input
								v-model="form.is_default"
								type="checkbox"
								data-payment-default
								:disabled="!form.is_active"
							/>
							<span>{{ t("payments.defaultLabel") }}</span>
						</label>
						<small v-if="!form.is_active" class="field-hint">
							{{ t("payments.defaultInactiveHint") }}
						</small>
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
					form="payment-form"
					class="btn btn-primary action-btn"
					data-save-payment
					:disabled="saving"
				>
					{{ saving ? t("common.saving") : t("common.save") }}
				</button>
			</template>
		</CashierDialog>

		<ConfirmDialog
			v-if="pendingDelete"
			tone="danger"
			:title="t('payments.deleteTitle')"
			:message="t('payments.deleteMessage', { name: pendingDelete.method_name })"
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
import { PAYMENT_CATEGORY_ICONS } from "@/constants/icons"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"
import { parseCleanInteger } from "@/utils/masterHelpers"

const PAYMENT_CATEGORIES = Object.freeze(Object.keys(PAYMENT_CATEGORY_ICONS))
const ICON_OPTIONS = Object.freeze(Object.values(PAYMENT_CATEGORY_ICONS))

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const methods = ref([])
const includeInactive = ref(false)
const loading = ref(false)
const saving = ref(false)
const reordering = ref(false)
const deleting = ref(false)
const dialogOpen = ref(false)
const formError = ref("")
const pendingDelete = ref(null)
const notice = reactive({ type: "info", message: "" })
const form = reactive(emptyForm())

let loadSeq = 0
let dialogSeq = 0
let deleteSeq = 0
let reorderSeq = 0
let lastCategoryIcon = PAYMENT_CATEGORY_ICONS.Tunai

const columns = computed(() => [
	{ key: "icon", label: t("payments.colIcon"), width: "72px" },
	{ key: "method_name", label: t("payments.colName") },
	{ key: "payment_category", label: t("payments.colCategory"), width: "130px" },
	{ key: "sort_order", label: t("common.sortOrder"), class: "text-right", width: "90px" },
	{ key: "status", label: t("common.status"), width: "110px" },
	{ key: "reorder", label: t("payments.colReorder"), class: "text-right", width: "112px" },
	{ key: "actions", label: t("common.actions"), class: "text-right", width: "112px" },
])

function emptyForm() {
	return {
		name: "",
		method_name: "",
		payment_category: "Tunai",
		icon: PAYMENT_CATEGORY_ICONS.Tunai,
		sort_order: 0,
		is_active: true,
		is_default: false,
	}
}

function resolveMethodIcon(row) {
	return row.icon || PAYMENT_CATEGORY_ICONS[row.payment_category] || "payments"
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function handleCategoryChange(nextCategory) {
	form.payment_category = nextCategory
	const nextDefault = PAYMENT_CATEGORY_ICONS[nextCategory] || "payments"
	if (!form.name || form.icon === lastCategoryIcon) {
		form.icon = nextDefault
	}
	lastCategoryIcon = nextDefault
}

function handleActiveChange(isActive) {
	form.is_active = Boolean(isActive)
	if (!form.is_active) {
		form.is_default = false
	}
}

async function loadMethods() {
	if (reordering.value) {
		return
	}
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		loading.value = false
		methods.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const rows = await callMethod("ropi_pos_2.api.catalog.list_payment_methods", {
			outlet,
			include_inactive: includeInactive.value ? 1 : 0,
		})
		if (seq !== loadSeq || activeOutlet.value !== outlet) {
			return
		}
		methods.value = Array.isArray(rows) ? rows : []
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
	lastCategoryIcon = form.icon
	dialogOpen.value = true
}

function openEditDialog(row) {
	dialogSeq += 1
	formError.value = ""
	const isActive = Boolean(Number(row.is_active ?? 1))
	const category = PAYMENT_CATEGORIES.includes(row.payment_category)
		? row.payment_category
		: "Tunai"
	const icon = resolveMethodIcon(row)
	Object.assign(form, {
		name: row.name,
		method_name: row.method_name || "",
		payment_category: category,
		icon,
		sort_order: Number(row.sort_order ?? 0),
		is_active: isActive,
		is_default: isActive && Boolean(Number(row.is_default)),
	})
	lastCategoryIcon = PAYMENT_CATEGORY_ICONS[category] || "payments"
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
	const methodName = String(form.method_name || "").trim()
	if (!methodName) {
		formError.value = t("payments.nameRequired")
		return
	}
	const sortOrder = parseCleanInteger(form.sort_order)
	if (sortOrder === null) {
		formError.value = t("common.invalidSortOrder")
		return
	}

	const isActive = form.is_active ? 1 : 0
	const data = {
		...(form.name ? { name: form.name } : {}),
		method_name: methodName,
		payment_category: form.payment_category,
		icon: String(form.icon || PAYMENT_CATEGORY_ICONS[form.payment_category] || "payments").trim(),
		sort_order: sortOrder,
		is_active: isActive,
		is_default: isActive && form.is_default ? 1 : 0,
	}

	const reqOutlet = outlet
	const reqDialogSeq = dialogSeq
	const isCurrentSave = () =>
		activeOutlet.value === reqOutlet && dialogSeq === reqDialogSeq

	saving.value = true
	try {
		await callMethod("ropi_pos_2.api.catalog.save_payment_method", {
			outlet: reqOutlet,
			data,
		})
		if (!isCurrentSave()) {
			return
		}
		saving.value = false
		dialogSeq += 1
		dialogOpen.value = false
		setNotice("success", t("payments.saved", { name: methodName }))
		await loadMethods()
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

async function moveMethod(index, delta) {
	const targetIndex = index + delta
	if (
		reordering.value ||
		saving.value ||
		deleting.value ||
		!activeOutlet.value ||
		targetIndex < 0 ||
		targetIndex >= methods.value.length
	) {
		return
	}

	const reordered = [...methods.value]
	const [moved] = reordered.splice(index, 1)
	reordered.splice(targetIndex, 0, moved)
	const orderedNames = reordered.map((row) => row.name)

	const reqOutlet = activeOutlet.value
	const reqReorderSeq = ++reorderSeq
	loadSeq += 1
	loading.value = false
	const isCurrentReorder = () =>
		activeOutlet.value === reqOutlet && reorderSeq === reqReorderSeq

	reordering.value = true
	try {
		const rows = await callMethod("ropi_pos_2.api.catalog.reorder_payment_methods", {
			outlet: reqOutlet,
			ordered_names: orderedNames,
		})
		if (!isCurrentReorder()) {
			return
		}
		const updatedList = Array.isArray(rows) ? rows : reordered
		methods.value = includeInactive.value
			? updatedList
			: updatedList.filter((row) => Number(row.is_active))
		setNotice("success", t("payments.reordered"))
	} catch (error) {
		if (!isCurrentReorder()) {
			return
		}
		setNotice("error", error?.message || t("payments.reorderFailed"))
	} finally {
		if (isCurrentReorder()) {
			reordering.value = false
		}
	}
}

function requestDelete(row) {
	deleteSeq += 1
	pendingDelete.value = { name: row.name, method_name: row.method_name }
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
		const result = await callMethod("ropi_pos_2.api.catalog.delete_payment_method", {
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
			setNotice("warning", t("common.archivedNotice", { name: target.method_name }))
		} else {
			setNotice("success", t("common.deletedNotice", { name: target.method_name }))
		}
		await loadMethods()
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
		reorderSeq += 1
		saving.value = false
		deleting.value = false
		reordering.value = false
		dialogOpen.value = false
		pendingDelete.value = null
		formError.value = ""
		clearNotice()
		loadMethods()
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
.method-chip {
	width: 36px;
	height: 36px;
	border-radius: 10px;
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.method-chip .ms {
	font-size: 20px;
}
.method-name-cell {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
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
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	font-size: 13.5px;
	font-weight: 500;
	color: var(--v2-ink, #0f172a);
	cursor: pointer;
}
.checkbox-control.is-disabled {
	opacity: 0.6;
	cursor: not-allowed;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
.field-hint {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.icon-grid {
	display: grid;
	grid-template-columns: repeat(5, minmax(0, 1fr));
	gap: 8px;
}
.icon-option {
	min-width: 40px;
	min-height: 40px;
	border-radius: 10px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-bg, #f7f9fc);
	color: var(--v2-ink, #0f172a);
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
}
.icon-option.selected {
	border-color: var(--primary, #0070cc);
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
}
@media (max-width: 767px) {
	.action-btn,
	.control-btn,
	.row-action-btn,
	.checkbox-control,
	.field-control,
	.icon-option {
		min-height: 44px;
	}
	.control-btn,
	.row-action-btn,
	.icon-option {
		min-width: 44px;
	}
	.form-grid-2 {
		grid-template-columns: minmax(0, 1fr);
	}
}
</style>
