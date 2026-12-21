<template>
	<section class="master-page">
		<PageHeader title="expenses.title">
			<template #actions>
				<button
					v-if="activeTab === 'entries'"
					type="button"
					class="btn btn-primary action-btn"
					data-add-expense
					:disabled="!activeOutlet"
					@click="openCreateExpense"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("expenses.addExpense") }}</span>
				</button>
				<button
					v-else
					type="button"
					class="btn btn-primary action-btn"
					data-add-expense-category
					:disabled="!activeOutlet"
					@click="openCreateCategory"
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
						:id="`${uid}-tab-entries`"
						ref="entriesTabBtn"
						type="button"
						role="tab"
						data-tab="entries"
						class="tab-btn"
						:class="{ active: activeTab === 'entries' }"
						:aria-selected="String(activeTab === 'entries')"
						:tabindex="activeTab === 'entries' ? 0 : -1"
						:aria-controls="`${uid}-panel-entries`"
						@click="selectTab('entries')"
						@keydown="onTabKeydown"
					>
						<span class="ms" aria-hidden="true">payments</span>
						<span>{{ t("expenses.tabEntries") }}</span>
						<span class="badge badge-gray tabular-nums">{{ expenseSummary.count }}</span>
					</button>
					<button
						:id="`${uid}-tab-categories`"
						ref="categoriesTabBtn"
						type="button"
						role="tab"
						data-tab="categories"
						class="tab-btn"
						:class="{ active: activeTab === 'categories' }"
						:aria-selected="String(activeTab === 'categories')"
						:tabindex="activeTab === 'categories' ? 0 : -1"
						:aria-controls="`${uid}-panel-categories`"
						@click="selectTab('categories')"
						@keydown="onTabKeydown"
					>
						<span class="ms" aria-hidden="true">category</span>
						<span>{{ t("expenses.tabCategories") }}</span>
						<span class="badge badge-gray tabular-nums">{{ categories.length }}</span>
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
						:disabled="categoriesLoading"
						@click="loadCategories"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</div>
			</div>

			<div
				v-show="activeTab === 'entries'"
				:id="`${uid}-panel-entries`"
				role="tabpanel"
				:aria-labelledby="`${uid}-tab-entries`"
			>
				<div class="stats-grid">
					<StatCard
						data-expense-stat-count
						icon="receipt_long"
						tone="primary"
						:label="t('expenses.statCount')"
						:value="formatQuantity(expenseSummary.count)"
					/>
					<StatCard
						data-expense-stat-total
						icon="payments"
						tone="danger"
						:label="t('expenses.statTotal')"
						:value="formatRupiah(expenseSummary.total_amount)"
					/>
				</div>

				<FilterBar
					v-model:search="expenseSearch"
					v-model:open="expenseFilterOpen"
					:placeholder="t('expenses.searchPlaceholder')"
					:filter-count="expenseFilterCount"
					@update:search="scheduleExpenseLoad"
					@apply="applyExpenseFilters"
					@reset="resetExpenseFilters"
				>
					<template #filters>
						<div class="filter-fields">
							<div class="form-field filter-wide">
								<label :for="`${uid}-flt-cat`" class="form-label">
									{{ t("expenses.filterCategory") }}
								</label>
								<select
									:id="`${uid}-flt-cat`"
									v-model="expenseCategoryFilter"
									class="form-input form-select field-control"
									data-filter-expense-category
								>
									<option value="">{{ t("expenses.allCategories") }}</option>
									<option
										v-for="cat in filterCategoryOptions"
										:key="cat.name"
										:value="cat.name"
									>
										{{ formatOptionLabel(cat.category_name, cat.is_active) }}
									</option>
								</select>
							</div>
							<div class="form-field">
								<label :for="`${uid}-flt-from`" class="form-label">
									{{ t("expenses.filterDateFrom") }}
								</label>
								<input
									:id="`${uid}-flt-from`"
									v-model="expenseDateFrom"
									type="date"
									class="form-input field-control"
									data-filter-expense-date-from
								/>
							</div>
							<div class="form-field">
								<label :for="`${uid}-flt-to`" class="form-label">
									{{ t("expenses.filterDateTo") }}
								</label>
								<input
									:id="`${uid}-flt-to`"
									v-model="expenseDateTo"
									type="date"
									class="form-input field-control"
									data-filter-expense-date-to
								/>
							</div>
						</div>
					</template>
					<template #actions>
						<button
							type="button"
							class="btn btn-secondary btn-icon control-btn"
							:aria-label="t('common.refresh')"
							:disabled="expensesLoading"
							@click="loadExpenses"
						>
							<span class="ms" aria-hidden="true">refresh</span>
						</button>
					</template>
				</FilterBar>

				<div class="panel-card table-card">
					<div v-if="expensesLoading" class="loading-box">{{ t("common.loading") }}</div>
					<DataTable v-else :rows="expenses" :columns="expenseColumns" row-key="name">
						<template #cell-expense_no="{ row }">
							<strong class="cell-primary tabular-nums">{{ row.expense_no || row.name }}</strong>
						</template>
						<template #cell-expense_date="{ row }">
							<span class="tabular-nums">{{ formatPurchasingDate(row.expense_date) }}</span>
						</template>
						<template #cell-category_name="{ row }">
							<span>{{ row.category_name || row.category || "-" }}</span>
						</template>
						<template #cell-amount="{ row }">
							<span class="tabular-nums cell-primary">{{ formatRupiah(row.amount) }}</span>
						</template>
						<template #cell-proof_file="{ row }">
							<a
								v-if="safeProofUrl(row.proof_file)"
								:href="safeProofUrl(row.proof_file)"
								target="_blank"
								rel="noopener noreferrer"
								class="proof-link"
								data-expense-proof-link
							>
								<span class="ms" aria-hidden="true">open_in_new</span>
								<span>{{ t("expenses.viewProof") }}</span>
							</a>
							<span v-else class="muted-dash">-</span>
						</template>
						<template #cell-actions="{ row }">
							<div class="row-actions">
								<button
									type="button"
									class="btn btn-secondary btn-icon row-action-btn"
									:data-edit-expense="row.name"
									:aria-label="`${t('common.edit')} ${row.expense_no || row.name}`"
									@click="openEditExpense(row)"
								>
									<span class="ms" aria-hidden="true">edit</span>
								</button>
								<button
									type="button"
									class="btn btn-outline btn-icon row-action-btn danger-outline"
									:data-delete-expense="row.name"
									:aria-label="`${t('common.delete')} ${row.expense_no || row.name}`"
									@click="requestDeleteExpense(row)"
								>
									<span class="ms" aria-hidden="true">delete</span>
								</button>
							</div>
						</template>
						<template #empty>
							<EmptyState
								icon="payments"
								:title="t('expenses.emptyEntriesTitle')"
								:message="t('expenses.emptyEntriesBody')"
							/>
						</template>
					</DataTable>
				</div>
			</div>

			<div
				v-show="activeTab === 'categories'"
				:id="`${uid}-panel-categories`"
				role="tabpanel"
				:aria-labelledby="`${uid}-tab-categories`"
				class="panel-card table-card"
			>
				<div v-if="categoriesLoading" class="loading-box">{{ t("common.loading") }}</div>
				<DataTable v-else :rows="categories" :columns="categoryColumns" row-key="name">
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
								@click="openEditCategory(row)"
							>
								<span class="ms" aria-hidden="true">edit</span>
							</button>
							<button
								type="button"
								class="btn btn-outline btn-icon row-action-btn danger-outline"
								:data-delete-expense-category="row.name"
								:aria-label="`${t('common.delete')} ${row.category_name}`"
								@click="requestDeleteCategory(row)"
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
		</template>

		<ExpenseFormDialog
			v-if="expenseDialogOpen"
			:initial="expenseEditing"
			:categories="activeCategoryOptions"
			:payment-methods="paymentMethods"
			:submitting="expenseSaving"
			:uploading-proof="uploadingProof"
			:proof-url="expenseProofUrl"
			:proof-file-name="expenseProofFileName"
			:proof-changed="expenseProofChanged"
			:form-error="expenseFormError"
			@upload-proof="handleUploadExpenseProof"
			@clear-proof="clearExpenseProof"
			@clear-error="expenseFormError = ''"
			@submit="handleSaveExpense"
			@close="closeExpenseDialog"
		/>

		<CashierDialog
			v-if="catDialogOpen"
			form-sheet
			size="medium"
			:title="catForm.name ? t('expenses.editCategory') : t('expenses.addCategory')"
			:busy="catSaving"
			@close="closeCategoryDialog"
		>
			<form
				id="expense-category-form"
				data-expense-category-form
				class="dialog-form"
				@submit.prevent="submitCategoryForm"
			>
				<NoticeBanner
					v-if="catFormError"
					type="error"
					:inline="true"
					:message="catFormError"
					@close="catFormError = ''"
				/>
				<div class="form-field">
					<label for="exp-cat-name" class="form-label">
						{{ t("expenses.nameLabel") }} <span class="required">*</span>
					</label>
					<input
						id="exp-cat-name"
						v-model="catForm.category_name"
						type="text"
						class="form-input field-control"
						data-expense-category-name
						:placeholder="t('expenses.namePlaceholder')"
					/>
				</div>
				<div class="form-grid-2">
					<div class="form-field">
						<label for="exp-cat-sort" class="form-label">{{ t("common.sortOrder") }}</label>
						<input
							id="exp-cat-sort"
							v-model="catForm.sort_order"
							type="number"
							step="1"
							class="form-input field-control tabular-nums"
							data-expense-category-sort
						/>
					</div>
					<div class="form-field checkbox-field">
						<label class="checkbox-control">
							<input v-model="catForm.is_active" type="checkbox" />
							<span>{{ t("common.active") }}</span>
						</label>
					</div>
				</div>
			</form>
			<template #footer>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="catSaving"
					@click="closeCategoryDialog"
				>
					{{ t("common.cancel") }}
				</button>
				<button
					type="submit"
					form="expense-category-form"
					class="btn btn-primary action-btn"
					data-save-expense-category
					:disabled="catSaving"
				>
					{{ catSaving ? t("common.saving") : t("common.save") }}
				</button>
			</template>
		</CashierDialog>

		<ConfirmDialog
			v-if="pendingExpenseDelete"
			tone="danger"
			:title="t('expenses.deleteExpenseTitle')"
			:message="t('expenses.deleteExpenseMessage', { no: pendingExpenseDelete.expense_no || pendingExpenseDelete.name })"
			:confirm-label="t('common.delete')"
			:loading="expenseDeleting"
			@confirm="confirmDeleteExpense"
			@close="cancelDeleteExpense"
		/>

		<ConfirmDialog
			v-if="pendingCatDelete"
			tone="danger"
			:title="t('expenses.deleteTitle')"
			:message="t('expenses.deleteMessage', { name: pendingCatDelete.category_name })"
			:confirm-label="t('common.delete')"
			:loading="catDeleting"
			@confirm="confirmDeleteCategory"
			@close="cancelDeleteCategory"
		/>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, useId, watch } from "vue"
import { callMethod, uploadFile } from "@/api/client"
import ExpenseFormDialog from "@/components/finance/ExpenseFormDialog.vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatCard from "@/components/ui/StatCard.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, validateDateRange } from "@/utils/inventoryHelpers"
import { formatOptionLabel, parseCleanInteger } from "@/utils/masterHelpers"
import { formatPurchasingDate, safeProofUrl } from "@/utils/purchasingHelpers"

const SEARCH_DEBOUNCE_MS = 300

const uid = useId()
const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const activeTab = ref("entries")
const entriesTabBtn = ref(null)
const categoriesTabBtn = ref(null)
const notice = reactive({ type: "info", message: "" })

const expenses = ref([])
const expenseSummary = ref({ count: 0, total_amount: 0 })
const expensesLoading = ref(false)
const expenseFilterOpen = ref(false)
const expenseSearch = ref("")
const expenseCategoryFilter = ref("")
const expenseDateFrom = ref("")
const expenseDateTo = ref("")

const expenseDialogOpen = ref(false)
const expenseEditing = ref(null)
const expenseSaving = ref(false)
const uploadingProof = ref(false)
const expenseProofUrl = ref("")
const expenseProofFileName = ref("")
const expenseProofChanged = ref(false)
const expenseFormError = ref("")
const pendingExpenseDelete = ref(null)
const expenseDeleting = ref(false)

const includeInactive = ref(false)
const categories = ref([])
const allCategoryOptions = ref([])
const paymentMethods = ref([])
const categoriesLoading = ref(false)
const catSaving = ref(false)
const catDeleting = ref(false)
const catDialogOpen = ref(false)
const catFormError = ref("")
const pendingCatDelete = ref(null)
const catForm = reactive(emptyCategoryForm())

let expensesSeq = 0
let categoriesSeq = 0
let metaSeq = 0
let expenseDialogSeq = 0
let proofSeq = 0
let expenseSubmitSeq = 0
let expenseDeleteSeq = 0
let catDialogSeq = 0
let catDeleteSeq = 0
let searchTimer = null

const activeCategoryOptions = computed(() =>
	allCategoryOptions.value.filter((cat) => Number(cat.is_active) === 1),
)
const filterCategoryOptions = computed(() =>
	allCategoryOptions.value.length ? allCategoryOptions.value : categories.value,
)
const expenseFilterCount = computed(
	() => [expenseCategoryFilter.value, expenseDateFrom.value, expenseDateTo.value].filter(Boolean).length,
)

const expenseColumns = computed(() => [
	{ key: "expense_no", label: t("expenses.colExpenseNo") },
	{ key: "expense_date", label: t("expenses.colDate") },
	{ key: "category_name", label: t("expenses.colCategory") },
	{ key: "description", label: t("expenses.colDescription") },
	{ key: "payment_method_name", label: t("expenses.colPaymentMethod") },
	{ key: "amount", label: t("expenses.colAmount"), class: "text-right" },
	{ key: "proof_file", label: t("expenses.colProof") },
	{ key: "actions", label: t("common.actions"), class: "text-right", width: "120px" },
])

const categoryColumns = computed(() => [
	{ key: "category_name", label: t("expenses.colCategory") },
	{ key: "sort_order", label: t("common.sortOrder"), class: "text-right", width: "100px" },
	{ key: "status", label: t("common.status"), width: "120px" },
	{ key: "actions", label: t("common.actions"), class: "text-right", width: "120px" },
])

function emptyCategoryForm() {
	return { name: "", category_name: "", sort_order: 0, is_active: true }
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function clearSearchTimer() {
	if (searchTimer !== null) {
		clearTimeout(searchTimer)
		searchTimer = null
	}
}

function selectTab(tab) {
	expenseFilterOpen.value = false
	activeTab.value = tab
}

function onTabKeydown(event) {
	const tabs = ["entries", "categories"]
	const idx = tabs.indexOf(activeTab.value)
	let next = -1
	if (event.key === "ArrowRight") next = (idx + 1) % tabs.length
	else if (event.key === "ArrowLeft") next = (idx - 1 + tabs.length) % tabs.length
	else if (event.key === "Home") next = 0
	else if (event.key === "End") next = tabs.length - 1
	if (next < 0) return
	event.preventDefault()
	const targetTab = tabs[next]
	selectTab(targetTab)
	const btn = targetTab === "entries" ? entriesTabBtn.value : categoriesTabBtn.value
	btn?.focus()
}

function scheduleExpenseLoad() {
	clearSearchTimer()
	searchTimer = setTimeout(() => {
		searchTimer = null
		loadExpenses()
	}, SEARCH_DEBOUNCE_MS)
}

function applyExpenseFilters() {
	clearSearchTimer()
	expenseFilterOpen.value = false
	loadExpenses()
}

function resetExpenseFilters() {
	clearSearchTimer()
	expenseSearch.value = ""
	expenseCategoryFilter.value = ""
	expenseDateFrom.value = ""
	expenseDateTo.value = ""
	expenseFilterOpen.value = false
	loadExpenses()
}

async function loadMeta() {
	const outlet = activeOutlet.value
	if (!outlet) {
		metaSeq += 1
		allCategoryOptions.value = []
		paymentMethods.value = []
		return
	}
	const seq = ++metaSeq
	const [catRes, methodRes] = await Promise.allSettled([
		callMethod("ropi_pos_2.api.finance.list_expense_categories", { outlet, include_inactive: 1 }),
		callMethod("ropi_pos_2.api.catalog.list_payment_methods", { outlet, include_inactive: 0 }),
	])
	if (seq !== metaSeq || activeOutlet.value !== outlet) return
	if (catRes.status === "fulfilled") {
		allCategoryOptions.value = Array.isArray(catRes.value) ? catRes.value : []
	} else {
		allCategoryOptions.value = []
		setNotice("error", catRes.reason?.message || t("expenses.categoriesLoadFailed"))
	}
	if (methodRes.status === "fulfilled") {
		paymentMethods.value = Array.isArray(methodRes.value) ? methodRes.value : []
	} else {
		paymentMethods.value = []
		if (catRes.status === "fulfilled") {
			setNotice("warning", methodRes.reason?.message || t("expenses.methodsLoadFailed"))
		}
	}
}

async function loadExpenses({ preserveNotice = false } = {}) {
	const outlet = activeOutlet.value
	if (!outlet) {
		expensesSeq += 1
		expenses.value = []
		expenseSummary.value = { count: 0, total_amount: 0 }
		expensesLoading.value = false
		return
	}
	const rangeError = validateDateRange(expenseDateFrom.value, expenseDateTo.value)
	if (rangeError) {
		expensesSeq += 1
		expensesLoading.value = false
		if (!preserveNotice) setNotice("error", rangeError)
		return
	}
	const seq = ++expensesSeq
	expensesLoading.value = true
	if (!preserveNotice && notice.type === "error") clearNotice()
	try {
		const args = { outlet, limit: 100 }
		if (expenseCategoryFilter.value) args.category = expenseCategoryFilter.value
		if (expenseDateFrom.value) args.date_from = expenseDateFrom.value
		if (expenseDateTo.value) args.date_to = expenseDateTo.value
		if (expenseSearch.value.trim()) args.search = expenseSearch.value.trim()
		const result = await callMethod("ropi_pos_2.api.finance.list_expenses", args)
		if (seq !== expensesSeq || activeOutlet.value !== outlet) return
		expenses.value = Array.isArray(result?.items) ? result.items : []
		expenseSummary.value = {
			count: Number(result?.summary?.count ?? 0),
			total_amount: Number(result?.summary?.total_amount ?? 0),
		}
	} catch (error) {
		if (seq !== expensesSeq || activeOutlet.value !== outlet) return
		if (!preserveNotice) setNotice("error", error?.message || t("expenses.entriesLoadFailed"))
	} finally {
		if (seq === expensesSeq) expensesLoading.value = false
	}
}

async function loadCategories({ preserveNotice = false } = {}) {
	const outlet = activeOutlet.value
	if (!outlet) {
		categoriesSeq += 1
		categoriesLoading.value = false
		categories.value = []
		return
	}
	const seq = ++categoriesSeq
	categoriesLoading.value = true
	try {
		const rows = await callMethod("ropi_pos_2.api.finance.list_expense_categories", {
			outlet,
			include_inactive: includeInactive.value ? 1 : 0,
		})
		if (seq !== categoriesSeq || activeOutlet.value !== outlet) return
		categories.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== categoriesSeq || activeOutlet.value !== outlet) return
		if (!preserveNotice) setNotice("error", error?.message || t("common.loadFailed"))
	} finally {
		if (seq === categoriesSeq) categoriesLoading.value = false
	}
}

function openCreateExpense() {
	expenseDialogSeq += 1
	proofSeq += 1
	expenseSubmitSeq += 1
	expenseEditing.value = null
	expenseProofUrl.value = ""
	expenseProofFileName.value = ""
	expenseProofChanged.value = false
	expenseFormError.value = ""
	uploadingProof.value = false
	expenseSaving.value = false
	expenseDialogOpen.value = true
}

function openEditExpense(row) {
	expenseDialogSeq += 1
	proofSeq += 1
	expenseSubmitSeq += 1
	expenseEditing.value = { ...row }
	expenseProofUrl.value = row.proof_file || ""
	expenseProofFileName.value = row.proof_file ? row.proof_file.split("/").pop() : ""
	expenseProofChanged.value = false
	expenseFormError.value = ""
	uploadingProof.value = false
	expenseSaving.value = false
	expenseDialogOpen.value = true
}

function closeExpenseDialog({ force = false } = {}) {
	if (!force && (expenseSaving.value || uploadingProof.value)) return
	expenseDialogSeq += 1
	proofSeq += 1
	expenseSubmitSeq += 1
	expenseDialogOpen.value = false
	expenseEditing.value = null
	expenseProofUrl.value = ""
	expenseProofFileName.value = ""
	expenseProofChanged.value = false
	expenseFormError.value = ""
	uploadingProof.value = false
	expenseSaving.value = false
}

function clearExpenseProof() {
	proofSeq += 1
	uploadingProof.value = false
	expenseProofUrl.value = ""
	expenseProofFileName.value = ""
	expenseProofChanged.value = true
}

async function handleUploadExpenseProof({ file, category }) {
	const outlet = activeOutlet.value
	if (!outlet || !category || expenseSaving.value || uploadingProof.value) return
	const reqDialogSeq = expenseDialogSeq
	const seq = ++proofSeq
	uploadingProof.value = true
	expenseFormError.value = ""
	try {
		const result = await uploadFile("ropi_pos_2.api.catalog.upload_media", file, {
			outlet,
			purpose: "proof",
			attached_to_doctype: "POS 2 Expense Category",
			attached_to_name: category,
		})
		if (seq !== proofSeq || reqDialogSeq !== expenseDialogSeq || activeOutlet.value !== outlet) return
		const safeUrl = safeProofUrl(result?.file_url)
		if (!safeUrl) {
			expenseFormError.value = t("expenses.proofNoUrl")
			return
		}
		expenseProofUrl.value = safeUrl
		expenseProofFileName.value = result?.file_name || file.name || safeUrl
		expenseProofChanged.value = true
	} catch (error) {
		if (seq !== proofSeq || reqDialogSeq !== expenseDialogSeq || activeOutlet.value !== outlet) return
		expenseFormError.value = error?.message || t("expenses.proofUploadFailed")
	} finally {
		if (seq === proofSeq && reqDialogSeq === expenseDialogSeq) uploadingProof.value = false
	}
}

async function handleSaveExpense(data) {
	if (expenseSaving.value || uploadingProof.value) return
	const outlet = activeOutlet.value
	if (!outlet) {
		expenseFormError.value = t("common.noOutlet")
		return
	}
	const reqDialogSeq = expenseDialogSeq
	const seq = ++expenseSubmitSeq
	expenseSaving.value = true
	expenseFormError.value = ""
	try {
		const result = await callMethod("ropi_pos_2.api.finance.save_expense", { outlet, data })
		if (seq !== expenseSubmitSeq || reqDialogSeq !== expenseDialogSeq || activeOutlet.value !== outlet) return
		closeExpenseDialog({ force: true })
		setNotice("success", t("expenses.expenseSaved", { no: result?.expense_no || result?.name || "" }))
		await loadExpenses({ preserveNotice: true })
	} catch (error) {
		if (seq !== expenseSubmitSeq || reqDialogSeq !== expenseDialogSeq || activeOutlet.value !== outlet) return
		expenseFormError.value = error?.message || t("common.saveFailed")
	} finally {
		if (seq === expenseSubmitSeq && reqDialogSeq === expenseDialogSeq) expenseSaving.value = false
	}
}

function requestDeleteExpense(row) {
	expenseDeleteSeq += 1
	pendingExpenseDelete.value = { name: row.name, expense_no: row.expense_no }
}

function cancelDeleteExpense() {
	if (!expenseDeleting.value) {
		expenseDeleteSeq += 1
		pendingExpenseDelete.value = null
	}
}

async function confirmDeleteExpense() {
	if (!pendingExpenseDelete.value || !activeOutlet.value || expenseDeleting.value) return
	const reqOutlet = activeOutlet.value
	const reqSeq = expenseDeleteSeq
	const target = pendingExpenseDelete.value
	const isCurrent = () => activeOutlet.value === reqOutlet && expenseDeleteSeq === reqSeq
	expenseDeleting.value = true
	try {
		await callMethod("ropi_pos_2.api.finance.delete_expense", { outlet: reqOutlet, name: target.name })
		if (!isCurrent()) return
		expenseDeleting.value = false
		expenseDeleteSeq += 1
		pendingExpenseDelete.value = null
		setNotice("success", t("expenses.expenseDeleted", { no: target.expense_no || target.name }))
		await loadExpenses({ preserveNotice: true })
	} catch (error) {
		if (!isCurrent()) return
		expenseDeleting.value = false
		expenseDeleteSeq += 1
		pendingExpenseDelete.value = null
		setNotice("error", error?.message || t("common.deleteFailed"))
	} finally {
		if (isCurrent()) expenseDeleting.value = false
	}
}

function openCreateCategory() {
	catDialogSeq += 1
	catFormError.value = ""
	Object.assign(catForm, emptyCategoryForm())
	catDialogOpen.value = true
}

function openEditCategory(row) {
	catDialogSeq += 1
	catFormError.value = ""
	Object.assign(catForm, {
		name: row.name,
		category_name: row.category_name || "",
		sort_order: Number(row.sort_order ?? 0),
		is_active: Boolean(Number(row.is_active ?? 1)),
	})
	catDialogOpen.value = true
}

function closeCategoryDialog() {
	if (!catSaving.value) {
		catDialogSeq += 1
		catDialogOpen.value = false
		catFormError.value = ""
	}
}

async function submitCategoryForm() {
	if (catSaving.value) return
	catFormError.value = ""
	const outlet = activeOutlet.value
	if (!outlet) {
		catFormError.value = t("common.noOutlet")
		return
	}
	const categoryName = String(catForm.category_name || "").trim()
	if (!categoryName) {
		catFormError.value = t("expenses.nameRequired")
		return
	}
	const sortOrder = parseCleanInteger(catForm.sort_order)
	if (sortOrder === null) {
		catFormError.value = t("common.invalidSortOrder")
		return
	}
	const reqDialogSeq = catDialogSeq
	const isCurrentSave = () => activeOutlet.value === outlet && catDialogSeq === reqDialogSeq
	catSaving.value = true
	try {
		await callMethod("ropi_pos_2.api.finance.save_expense_category", {
			outlet,
			data: {
				...(catForm.name ? { name: catForm.name } : {}),
				category_name: categoryName,
				sort_order: sortOrder,
				is_active: catForm.is_active ? 1 : 0,
			},
		})
		if (!isCurrentSave()) return
		catSaving.value = false
		catDialogSeq += 1
		catDialogOpen.value = false
		setNotice("success", t("expenses.saved", { name: categoryName }))
		await Promise.all([
			loadCategories({ preserveNotice: true }),
			loadMeta(),
			loadExpenses({ preserveNotice: true }),
		])
	} catch (error) {
		if (!isCurrentSave()) return
		catFormError.value = error?.message || t("common.saveFailed")
	} finally {
		if (isCurrentSave()) catSaving.value = false
	}
}

function requestDeleteCategory(row) {
	catDeleteSeq += 1
	pendingCatDelete.value = { name: row.name, category_name: row.category_name }
}

function cancelDeleteCategory() {
	if (!catDeleting.value) {
		catDeleteSeq += 1
		pendingCatDelete.value = null
	}
}

async function confirmDeleteCategory() {
	if (!pendingCatDelete.value || !activeOutlet.value || catDeleting.value) return
	const reqOutlet = activeOutlet.value
	const reqDeleteSeq = catDeleteSeq
	const target = pendingCatDelete.value
	const isCurrentDelete = () => activeOutlet.value === reqOutlet && catDeleteSeq === reqDeleteSeq
	catDeleting.value = true
	try {
		const result = await callMethod("ropi_pos_2.api.finance.delete_expense_category", {
			outlet: reqOutlet,
			name: target.name,
		})
		if (!isCurrentDelete()) return
		catDeleting.value = false
		catDeleteSeq += 1
		pendingCatDelete.value = null
		setNotice(
			result?.action === "archived" ? "warning" : "success",
			result?.action === "archived"
				? t("common.archivedNotice", { name: target.category_name })
				: t("common.deletedNotice", { name: target.category_name }),
		)
		await Promise.all([
			loadCategories({ preserveNotice: true }),
			loadMeta(),
			loadExpenses({ preserveNotice: true }),
		])
	} catch (error) {
		if (!isCurrentDelete()) return
		catDeleting.value = false
		catDeleteSeq += 1
		pendingCatDelete.value = null
		setNotice("error", error?.message || t("common.deleteFailed"))
	} finally {
		if (isCurrentDelete()) catDeleting.value = false
	}
}

function resetOutletState() {
	clearSearchTimer()
	expensesSeq += 1
	categoriesSeq += 1
	metaSeq += 1
	catDialogSeq += 1
	catDeleteSeq += 1
	expenseDeleteSeq += 1
	expenses.value = []
	expenseSummary.value = { count: 0, total_amount: 0 }
	categories.value = []
	allCategoryOptions.value = []
	paymentMethods.value = []
	expenseSearch.value = ""
	expenseCategoryFilter.value = ""
	expenseDateFrom.value = ""
	expenseDateTo.value = ""
	expenseFilterOpen.value = false
	expensesLoading.value = false
	categoriesLoading.value = false
	catSaving.value = false
	catDeleting.value = false
	catDialogOpen.value = false
	pendingCatDelete.value = null
	catFormError.value = ""
	expenseDeleting.value = false
	pendingExpenseDelete.value = null
	closeExpenseDialog({ force: true })
	clearNotice()
}

watch(
	activeOutlet,
	() => {
		resetOutletState()
		loadMeta()
		loadExpenses()
		loadCategories()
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
	max-width: 1280px;
	margin: 0 auto;
}
.page-notice {
	margin-bottom: 14px;
}
.stats-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 14px;
	margin-bottom: 16px;
}
.stats-grid :deep(.stat-value) {
	font-variant-numeric: tabular-nums;
	font-size: 22px;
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
.muted-dash {
	color: var(--v2-muted, #64748b);
}
.proof-link {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	color: var(--primary, #0070cc);
	font-size: 13px;
	font-weight: 600;
	text-decoration: none;
	min-height: 40px;
}
.proof-link:hover {
	text-decoration: underline;
}
.filter-fields {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.filter-wide {
	grid-column: 1 / -1;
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
	.stats-grid,
	.filter-fields,
	.form-grid-2 {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn,
	.control-btn,
	.row-action-btn,
	.tab-btn,
	.checkbox-control,
	.field-control,
	.proof-link {
		min-height: 44px;
	}
	.control-btn,
	.row-action-btn {
		min-width: 44px;
	}
}
</style>
