<template>
	<section class="expenses-page">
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
						<span>{{ t("expenses.tabEntries") }}</span>
						<span class="tab-count tabular-nums">{{ formatCount(expenseSummary.count) }}</span>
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
						<span>{{ t("expenses.tabCategories") }}</span>
						<span class="tab-count tabular-nums">{{ formatCount(categories.length) }}</span>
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
				class="tab-panel"
			>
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

				<div class="summary-strip" data-expense-summary>
					<strong class="summary-total tabular-nums" data-expense-stat-total>
						{{ formatRupiah(expenseSummary.total_amount) }}
					</strong>
					<span class="summary-sep" aria-hidden="true">·</span>
					<span class="summary-count tabular-nums" data-expense-stat-count>
						{{ t("expenses.countUnit", { count: formatQuantity(expenseSummary.count) }) }}
					</span>
				</div>

				<div v-if="expensesLoading" class="panel-card loading-box">
					{{ t("common.loading") }}
				</div>

				<div v-else-if="!expenses.length" class="panel-card">
					<EmptyState
						icon="payments"
						:title="t('expenses.emptyEntriesTitle')"
						:message="t('expenses.emptyEntriesBody')"
					/>
				</div>

				<div v-else class="card-list">
					<article
						v-for="row in renderedExpenses"
						:key="row.name"
						class="panel-card expense-card"
						:data-expense-row="row.name"
					>
						<div class="expense-main">
							<div class="expense-head">
								<strong class="expense-desc">
									{{ row.description || row.expense_no || row.name }}
								</strong>
								<span v-if="row.category_name || row.category" class="cat-chip">
									{{ row.category_name || row.category }}
								</span>
							</div>
							<div class="expense-meta">
								<span class="tabular-nums">{{ row.expense_no || row.name }}</span>
								<span class="tabular-nums">{{ formatPurchasingDate(row.expense_date) }}</span>
								<span v-if="row.payment_method_name">{{ row.payment_method_name }}</span>
								<a
									v-if="safeProofUrl(row.proof_file)"
									:href="safeProofUrl(row.proof_file)"
									target="_blank"
									rel="noopener noreferrer"
									class="proof-link"
									data-expense-proof-link
								>
									<span class="ms" aria-hidden="true">attach_file</span>
									<span>{{ t("expenses.viewProof") }}</span>
								</a>
							</div>
						</div>

						<div class="expense-side">
							<strong class="expense-amount tabular-nums">
								{{ formatRupiah(row.amount) }}
							</strong>
							<div class="row-actions">
								<button
									type="button"
									class="icon-action-btn"
									:data-edit-expense="row.name"
									:aria-label="`${t('common.edit')} ${row.expense_no || row.name}`"
									@click="openEditExpense(row)"
								>
									<span class="ms" aria-hidden="true">edit</span>
								</button>
								<button
									type="button"
									class="icon-action-btn is-danger"
									:data-delete-expense="row.name"
									:aria-label="`${t('common.delete')} ${row.expense_no || row.name}`"
									@click="requestDeleteExpense(row)"
								>
									<span class="ms" aria-hidden="true">delete</span>
								</button>
							</div>
						</div>
					</article>

					<button
						v-if="remainingExpenseCount > 0"
						type="button"
						class="btn btn-secondary show-more-btn"
						data-expenses-show-more
						@click="renderLimit += PAGE_BATCH"
					>
						{{ t("expenses.showMore", { count: formatCount(remainingExpenseCount) }) }}
					</button>
				</div>
			</div>

			<div
				v-show="activeTab === 'categories'"
				:id="`${uid}-panel-categories`"
				role="tabpanel"
				:aria-labelledby="`${uid}-tab-categories`"
				class="tab-panel"
			>
				<div v-if="categoriesLoading" class="panel-card loading-box">
					{{ t("common.loading") }}
				</div>

				<div v-else-if="!categories.length" class="panel-card">
					<EmptyState
						icon="category"
						:title="t('expenses.emptyCategoriesTitle')"
						:message="t('expenses.emptyCategoriesBody')"
					/>
				</div>

				<div v-else class="card-list">
					<article
						v-for="row in categories"
						:key="row.name"
						class="panel-card cat-card"
						:data-expense-category-row="row.name"
					>
						<div class="cat-main">
							<strong class="cat-title">{{ row.category_name }}</strong>
							<StatusBadge
								v-if="!Number(row.is_active)"
								:label="t('common.inactive')"
								tone="gray"
							/>
						</div>
						<div class="row-actions">
							<button
								type="button"
								class="icon-action-btn"
								:data-edit-expense-category="row.name"
								:aria-label="`${t('common.edit')} ${row.category_name}`"
								@click="openEditCategory(row)"
							>
								<span class="ms" aria-hidden="true">edit</span>
							</button>
							<button
								type="button"
								class="icon-action-btn is-danger"
								:data-delete-expense-category="row.name"
								:aria-label="`${t('common.delete')} ${row.category_name}`"
								@click="requestDeleteCategory(row)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
					</article>
				</div>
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

		<SlideOverDrawer
			v-if="catDialogOpen"
			data-expense-category-drawer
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
						maxlength="80"
						class="form-input field-control"
						data-expense-category-name
						:placeholder="t('expenses.namePlaceholder')"
					/>
				</div>
				<div class="form-field checkbox-field">
					<label class="checkbox-control">
						<input v-model="catForm.is_active" type="checkbox" />
						<span>{{ t("common.active") }}</span>
					</label>
				</div>
			</form>

			<template #footer>
				<div class="drawer-footer-row">
					<button
						type="button"
						class="btn btn-secondary drawer-action-btn"
						data-cancel-expense-category
						:disabled="catSaving"
						@click="closeCategoryDialog"
					>
						{{ t("common.cancel") }}
					</button>
					<button
						type="submit"
						form="expense-category-form"
						class="btn btn-primary drawer-action-btn"
						data-save-expense-category
						:disabled="catSaving"
					>
						<span class="ms" aria-hidden="true">save</span>
						<span>{{ catSaving ? t("common.saving") : t("common.save") }}</span>
					</button>
				</div>
			</template>
		</SlideOverDrawer>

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
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import SlideOverDrawer from "@/components/ui/SlideOverDrawer.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, validateDateRange } from "@/utils/inventoryHelpers"
import { formatOptionLabel } from "@/utils/masterHelpers"
import { formatPurchasingDate, safeProofUrl } from "@/utils/purchasingHelpers"

const SEARCH_DEBOUNCE_MS = 300
const PAGE_BATCH = 60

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
const renderLimit = ref(PAGE_BATCH)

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

const renderedExpenses = computed(() => expenses.value.slice(0, renderLimit.value))
const remainingExpenseCount = computed(() =>
	Math.max(0, expenses.value.length - renderedExpenses.value.length),
)
const activeCategoryOptions = computed(() =>
	allCategoryOptions.value.filter((cat) => Number(cat.is_active) === 1),
)
const filterCategoryOptions = computed(() =>
	allCategoryOptions.value.length ? allCategoryOptions.value : categories.value,
)
const expenseFilterCount = computed(
	() => [expenseCategoryFilter.value, expenseDateFrom.value, expenseDateTo.value].filter(Boolean).length,
)

function emptyCategoryForm() {
	return { name: "", category_name: "", is_active: true }
}

function formatCount(value) {
	return Math.max(0, Math.round(Number(value) || 0)).toLocaleString("id-ID")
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
	renderLimit.value = PAGE_BATCH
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
	const reqDialogSeq = catDialogSeq
	const isCurrentSave = () => activeOutlet.value === outlet && catDialogSeq === reqDialogSeq
	catSaving.value = true
	try {
		await callMethod("ropi_pos_2.api.finance.save_expense_category", {
			outlet,
			data: {
				...(catForm.name ? { name: catForm.name } : {}),
				category_name: categoryName,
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
	renderLimit.value = PAGE_BATCH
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
.expenses-page {
	width: 100%;
	max-width: 1040px;
	margin: 0 auto;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.page-notice {
	margin: 0;
}
.tab-panel {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.page-toolbar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.page-tabs {
	display: inline-flex;
	align-items: center;
	gap: 3px;
	padding: 3px;
	border-radius: 10px;
	background: #eef2f6;
	border: 1px solid #e2e8f0;
}
.tab-btn {
	min-height: 36px;
	padding: 0 12px;
	border: 0;
	border-radius: 7px;
	background: transparent;
	color: #475569;
	font: inherit;
	font-size: 13px;
	font-weight: 500;
	display: inline-flex;
	align-items: center;
	gap: 6px;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		box-shadow 120ms ease-out;
}
.tab-btn.active {
	background: #ffffff;
	color: #0f172a;
	font-weight: 600;
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.tab-count {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	min-width: 20px;
	padding: 1px 6px;
	border-radius: 999px;
	font-size: 11.5px;
	font-weight: 700;
	background: rgba(255, 255, 255, 0.72);
	color: #475569;
}
.tab-btn.active .tab-count {
	background: #eef2f6;
	color: #0f172a;
}
.toolbar-controls {
	display: flex;
	align-items: center;
	gap: 10px;
}
.summary-strip {
	display: flex;
	align-items: baseline;
	gap: 8px;
	flex-wrap: wrap;
	padding: 10px 14px;
	border-radius: 12px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
}
.summary-total {
	font-size: 16px;
	font-weight: 700;
	color: #b91c1c;
}
.summary-sep,
.summary-count {
	font-size: 13px;
	color: #475569;
	font-weight: 500;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 14px 16px;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: #475569;
	font-size: 14px;
}
.card-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.expense-card {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 14px;
}
.expense-main {
	display: flex;
	flex-direction: column;
	gap: 5px;
	min-width: 0;
	flex: 1;
}
.expense-head {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
	min-width: 0;
}
.expense-desc {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	line-height: 1.35;
	overflow-wrap: anywhere;
}
.cat-chip {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 999px;
	background: #f1f5f9;
	color: #334155;
	font-size: 11.5px;
	font-weight: 600;
	max-width: 100%;
	overflow-wrap: anywhere;
}
.expense-meta {
	display: flex;
	align-items: center;
	gap: 4px 12px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: #475569;
	min-width: 0;
}
.proof-link {
	display: inline-flex;
	align-items: center;
	gap: 3px;
	color: var(--primary, #0070cc);
	font-size: 12.5px;
	font-weight: 600;
	text-decoration: none;
	touch-action: manipulation;
}
.proof-link .ms {
	font-size: 15px;
}
.expense-side {
	display: flex;
	align-items: center;
	gap: 12px;
	flex-shrink: 0;
}
.expense-amount {
	font-size: 15px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	white-space: nowrap;
}
.cat-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
}
.cat-main {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
	min-width: 0;
	flex: 1;
}
.cat-title {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.row-actions {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-shrink: 0;
}
.icon-action-btn {
	width: 38px;
	height: 38px;
	border: 1px solid #e2e8f0;
	border-radius: 10px;
	background: #ffffff;
	color: #334155;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 120ms ease-out,
		border-color 120ms ease-out,
		transform 100ms ease-out;
}
.icon-action-btn .ms {
	font-size: 18px;
}
.icon-action-btn:active {
	transform: scale(0.95);
}
.icon-action-btn.is-danger {
	color: #b91c1c;
	border-color: #fecaca;
}
.show-more-btn {
	width: 100%;
	min-height: 44px;
	justify-content: center;
}
.filter-fields {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.filter-wide {
	grid-column: 1 / -1;
}
.action-btn,
.control-btn,
.checkbox-control,
.field-control {
	min-height: 40px;
}
.control-btn {
	min-width: 40px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.dialog-form {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.drawer-action-btn {
	width: 100%;
	min-height: 44px;
	justify-content: center;
	font-size: 14px;
	font-weight: 600;
	border-radius: 10px;
}
.drawer-action-btn .ms {
	font-size: 18px;
}
.drawer-footer-row {
	display: flex;
	align-items: center;
	gap: 10px;
}
.drawer-footer-row > .drawer-action-btn {
	flex: 1 1 0;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
	min-width: 0;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	font-size: 13.5px;
	font-weight: 500;
	color: var(--v2-ink, #0f172a);
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
@media (hover: hover) and (pointer: fine) {
	.tab-btn:hover:not(.active) {
		background: #f1f5f9;
		color: var(--v2-ink, #0f172a);
	}
	.proof-link:hover {
		text-decoration: underline;
	}
	.icon-action-btn:hover {
		background: #f8fafc;
		border-color: #cbd5e1;
	}
	.icon-action-btn.is-danger:hover {
		background: #fef2f2;
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
@media (max-width: 640px) {
	.filter-fields {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn,
	.control-btn,
	.tab-btn,
	.checkbox-control,
	.field-control {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
	.icon-action-btn {
		width: 44px;
		height: 44px;
	}
}
@media (max-width: 560px) {
	.expense-card {
		flex-direction: column;
		gap: 10px;
		padding: 12px 14px;
	}
	.expense-side {
		width: 100%;
		justify-content: space-between;
		padding-top: 8px;
		border-top: 1px solid #f1f5f9;
	}
}
</style>
