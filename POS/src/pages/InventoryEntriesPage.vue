<template>
	<section class="inventory-page">
		<PageHeader title="inventory.entriesTitle">
			<template #actions>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-create-entry
					:disabled="!activeOutlet"
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("inventory.createEntry") }}</span>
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
				v-model:open="filterOpen"
				:filter-count="activeFilterCount"
				@apply="applyFilters"
				@reset="resetFilters"
			>
				<template #search>
					<div class="toolbar-select-wrap">
						<label :for="`${uid}-filter-type`" class="sr-only">
							{{ t("inventory.filterEntryType") }}
						</label>
						<select
							:id="`${uid}-filter-type`"
							v-model="entryTypeFilter"
							class="form-input form-select field-control"
							data-filter-entry-type
							@change="loadEntries"
						>
							<option value="">{{ t("inventory.allEntryTypes") }}</option>
							<option value="Stock In">{{ t("inventory.typeStockIn") }}</option>
							<option value="Stock Out">{{ t("inventory.typeStockOut") }}</option>
							<option value="Adjustment">{{ t("inventory.typeAdjustment") }}</option>
						</select>
					</div>
				</template>
				<template #filters>
					<div class="filter-fields">
						<div class="form-field">
							<label :for="`${uid}-filter-from`" class="form-label">
								{{ t("inventory.filterDateFrom") }}
							</label>
							<input
								:id="`${uid}-filter-from`"
								v-model="dateFrom"
								type="date"
								class="form-input field-control"
								data-filter-date-from
							/>
						</div>
						<div class="form-field">
							<label :for="`${uid}-filter-to`" class="form-label">
								{{ t("inventory.filterDateTo") }}
							</label>
							<input
								:id="`${uid}-filter-to`"
								v-model="dateTo"
								type="date"
								class="form-input field-control"
								data-filter-date-to
							/>
						</div>
					</div>
				</template>
				<template #actions>
					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						:aria-label="t('common.refresh')"
						:disabled="loading"
						@click="loadEntries"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</template>
			</FilterBar>

			<div class="panel-card table-card">
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<DataTable v-else :rows="entries" :columns="columns" row-key="name">
					<template #cell-entry_no="{ row }">
						<strong class="cell-primary tabular-nums">{{ row.entry_no || row.name }}</strong>
					</template>
					<template #cell-posting_datetime="{ row }">
						<span class="tabular-nums">{{ formatDateTime(row.posting_datetime) || "-" }}</span>
					</template>
					<template #cell-entry_type="{ row }">
						<StatusBadge
							:label="entryTypeMeta(row.entry_type).label"
							:tone="entryTypeMeta(row.entry_type).tone"
						/>
					</template>
					<template #cell-reason="{ row }">
						<span>{{ row.reason || "-" }}</span>
					</template>
					<template #cell-item_count="{ row }">
						<span class="tabular-nums">{{ Number(row.item_count || 0) }}</span>
					</template>
					<template #cell-total_amount="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.total_amount) }}</span>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge
							:label="entryStatusMeta(row.status).label"
							:tone="entryStatusMeta(row.status).tone"
						/>
					</template>
					<template #cell-created_by_name="{ row }">
						<span>{{ row.created_by_name || row.created_by || "-" }}</span>
					</template>
					<template #cell-actions="{ row }">
						<button
							type="button"
							class="btn btn-secondary action-btn row-btn"
							:data-entry-detail="row.name"
							@click="openDetailDialog(row)"
						>
							<span class="ms" aria-hidden="true">visibility</span>
							<span>{{ t("inventory.actionDetail") }}</span>
						</button>
					</template>
					<template #empty>
						<EmptyState
							icon="swap_horiz"
							:title="t('inventory.emptyEntriesTitle')"
							:message="t('inventory.emptyEntriesBody')"
						/>
					</template>
				</DataTable>
			</div>
		</template>

		<CashierDialog
			v-if="detailTarget"
			size="large"
			data-entry-detail-dialog
			:title="t('inventory.detailTitle', { name: detailTarget.entry_no || detailTarget.name })"
			@close="closeDetailDialog"
		>
			<div v-if="detailLoading" class="loading-box">{{ t("common.loading") }}</div>
			<NoticeBanner
				v-else-if="detailError"
				type="error"
				:inline="true"
				:dismissible="false"
				:message="detailError"
			/>
			<div v-else-if="detailData" class="detail-stack">
				<dl class="detail-meta-grid">
					<div>
						<dt>{{ t("inventory.colEntryType") }}</dt>
						<dd>
							<StatusBadge
								:label="entryTypeMeta(detailData.entry_type).label"
								:tone="entryTypeMeta(detailData.entry_type).tone"
							/>
						</dd>
					</div>
					<div>
						<dt>{{ t("common.status") }}</dt>
						<dd>
							<StatusBadge
								:label="entryStatusMeta(detailData.status).label"
								:tone="entryStatusMeta(detailData.status).tone"
							/>
						</dd>
					</div>
					<div>
						<dt>{{ t("inventory.colPostingTime") }}</dt>
						<dd class="tabular-nums">{{ formatDateTime(detailData.posting_datetime) || "-" }}</dd>
					</div>
					<div>
						<dt>{{ t("inventory.colUser") }}</dt>
						<dd>{{ detailData.created_by_name || detailData.created_by || "-" }}</dd>
					</div>
					<div>
						<dt>{{ t("inventory.colReason") }}</dt>
						<dd>{{ detailData.reason || "-" }}</dd>
					</div>
					<div>
						<dt>{{ t("inventory.colTotalAmount") }}</dt>
						<dd class="tabular-nums cell-primary">{{ formatRupiah(detailData.total_amount) }}</dd>
					</div>
					<div v-if="detailData.notes" class="span-full">
						<dt>{{ t("inventory.colNotes") }}</dt>
						<dd>{{ detailData.notes }}</dd>
					</div>
				</dl>

				<div class="detail-items-box">
					<h3 class="section-heading">{{ t("inventory.detailItemsHeading") }}</h3>
					<DataTable
						:rows="detailData.items || []"
						:columns="detailItemColumns"
						row-key="name"
					>
						<template #cell-product_name="{ row }">
							<strong class="cell-primary">{{ row.product_name || row.product }}</strong>
						</template>
						<template #cell-unit_name="{ row }">
							<span>{{ row.unit_name || "-" }}</span>
						</template>
						<template #cell-system_qty="{ row }">
							<span class="tabular-nums">{{ formatQuantity(row.system_qty) }}</span>
						</template>
						<template #cell-actual_qty="{ row }">
							<span class="tabular-nums">{{ formatQuantity(row.actual_qty) }}</span>
						</template>
						<template #cell-qty="{ row }">
							<span
								class="tabular-nums"
								:class="detailData.entry_type === 'Adjustment' ? ['qty-value', qtyToneClass(row.qty)] : ''"
							>
								{{
									detailData.entry_type === "Adjustment"
										? formatSignedQuantity(row.qty)
										: formatQuantity(row.qty)
								}}
							</span>
						</template>
						<template #cell-unit_cost="{ row }">
							<span class="tabular-nums">{{ formatRupiah(row.unit_cost) }}</span>
						</template>
						<template #cell-total_cost="{ row }">
							<span class="tabular-nums">{{ formatRupiah(row.total_cost) }}</span>
						</template>
					</DataTable>
				</div>
			</div>

			<template #footer>
				<button type="button" class="btn btn-secondary action-btn" @click="closeDetailDialog">
					{{ t("common.close") }}
				</button>
			</template>
		</CashierDialog>

		<CashierDialog
			v-if="createOpen"
			form-sheet
			size="large"
			:busy="submitting"
			:title="t('inventory.createEntry')"
			@close="closeCreateDialog"
		>
			<form
				:id="`${uid}-entry-form`"
				data-entry-form
				class="dialog-form"
				@submit.prevent="submitEntry"
			>
				<fieldset :disabled="submitting" class="dialog-fieldset">
					<NoticeBanner
						v-if="formError"
						type="error"
						:inline="true"
						:message="formError"
						@close="formError = ''"
					/>

					<NoticeBanner
						v-if="productsLoadError"
						type="error"
						:inline="true"
						:dismissible="false"
						data-products-load-error
						:message="productsLoadError"
					/>

					<NoticeBanner
						v-if="hasDuplicateAdjustmentProducts"
						type="error"
						:inline="true"
						:dismissible="false"
						data-duplicate-error
						:message="t('inventory.duplicateProductError')"
					/>

					<div class="form-grid-2">
						<div class="form-field">
							<label :for="`${uid}-entry-type`" class="form-label">
								{{ t("inventory.entryTypeLabel") }}
							</label>
							<select
								:id="`${uid}-entry-type`"
								v-model="form.entry_type"
								class="form-input form-select field-control"
								data-entry-type
								@change="handleEntryTypeChange"
							>
								<option value="Stock In">{{ t("inventory.typeStockIn") }}</option>
								<option value="Stock Out">{{ t("inventory.typeStockOut") }}</option>
								<option value="Adjustment">{{ t("inventory.typeAdjustment") }}</option>
							</select>
						</div>

						<div class="form-field">
							<label :for="`${uid}-entry-reason`" class="form-label">
								{{ t("inventory.reasonLabel") }}
							</label>
							<input
								:id="`${uid}-entry-reason`"
								v-model="form.reason"
								type="text"
								class="form-input field-control"
								data-entry-reason
								:placeholder="t('inventory.reasonPlaceholder')"
							/>
						</div>
					</div>

					<div class="form-field">
						<label :for="`${uid}-entry-notes`" class="form-label">
							{{ t("inventory.notesLabel") }}
						</label>
						<textarea
							:id="`${uid}-entry-notes`"
							v-model="form.notes"
							rows="2"
							class="form-input form-textarea"
							data-entry-notes
							:placeholder="t('inventory.notesPlaceholder')"
						/>
					</div>

					<div class="items-section">
						<div class="items-head">
							<h3 class="section-heading">{{ t("inventory.itemsHeading") }}</h3>
							<button
								type="button"
								class="btn btn-secondary action-btn"
								data-add-row
								:disabled="!trackedProducts.length"
								@click="addRow"
							>
								<span class="ms" aria-hidden="true">add</span>
								<span>{{ t("inventory.addRow") }}</span>
							</button>
						</div>

						<p v-if="!productsLoadError && !trackedProducts.length" class="empty-hint">
							{{ t("inventory.noTrackedProducts") }}
						</p>

						<div
							v-for="(row, idx) in form.items"
							:key="row.key"
							class="entry-row-card"
							:class="{ 'row-has-error': isDuplicateRow(row) }"
						>
							<div class="entry-row-grid" :class="`mode-${entryModeClass}`">
								<div class="form-field product-field">
									<label :for="`${uid}-prod-${row.key}`" class="form-label">
										{{ t("inventory.colProduct") }}
									</label>
									<select
										:id="`${uid}-prod-${row.key}`"
										v-model="row.product"
										class="form-input form-select field-control"
										:data-row-product="idx"
										@change="handleProductPick(row)"
									>
										<option value="">{{ t("inventory.selectProduct") }}</option>
										<option
											v-for="prod in trackedProducts"
											:key="prod.name"
											:value="prod.name"
										>
											{{ prod.product_name }}
										</option>
									</select>
								</div>

								<template v-if="form.entry_type === 'Stock In'">
									<div class="form-field">
										<label :for="`${uid}-qty-${row.key}`" class="form-label">
											{{ t("inventory.qtyLabel") }}
										</label>
										<IndonesianNumberInput
											:id="`${uid}-qty-${row.key}`"
											v-model="row.qty"
											class="field-control"
											:data-row-qty="idx"
										/>
									</div>
									<div class="form-field">
										<label :for="`${uid}-cost-${row.key}`" class="form-label">
											{{ t("inventory.unitCostLabel") }}
										</label>
										<IndonesianNumberInput
											:id="`${uid}-cost-${row.key}`"
											v-model="row.unit_cost"
											class="field-control"
											:data-row-unit-cost="idx"
										/>
									</div>
								</template>

								<template v-else-if="form.entry_type === 'Stock Out'">
									<div class="form-field">
										<span class="form-label">{{ t("inventory.colCurrentStock") }}</span>
										<div class="readonly-metric tabular-nums">
											{{ selectedProduct(row) ? formatQuantity(selectedProduct(row).current_stock) : "-" }}
										</div>
									</div>
									<div class="form-field">
										<label :for="`${uid}-qty-${row.key}`" class="form-label">
											{{ t("inventory.qtyLabel") }}
										</label>
										<IndonesianNumberInput
											:id="`${uid}-qty-${row.key}`"
											v-model="row.qty"
											class="field-control"
											:data-row-qty="idx"
										/>
									</div>
								</template>

								<template v-else>
									<div class="form-field">
										<span class="form-label">{{ t("inventory.colSystemQty") }}</span>
										<div class="readonly-metric tabular-nums">
											{{ selectedProduct(row) ? formatQuantity(selectedProduct(row).current_stock) : "-" }}
										</div>
									</div>
									<div class="form-field">
										<label :for="`${uid}-actual-${row.key}`" class="form-label">
											{{ t("inventory.actualQtyLabel") }}
										</label>
										<IndonesianNumberInput
											:id="`${uid}-actual-${row.key}`"
											v-model="row.actual_qty"
											class="field-control"
											:data-row-actual-qty="idx"
										/>
									</div>
									<div class="form-field">
										<span class="form-label">{{ t("inventory.colDelta") }}</span>
										<div
											class="readonly-metric tabular-nums qty-value"
											:class="adjustmentDeltaMeta(row).toneClass"
											:data-row-delta="idx"
										>
											{{ adjustmentDeltaMeta(row).text }}
										</div>
									</div>
								</template>

								<div class="row-remove-wrap">
									<button
										type="button"
										class="btn btn-outline btn-icon control-btn danger-outline"
										:data-remove-row="idx"
										:disabled="form.items.length <= 1"
										:aria-label="t('inventory.removeRow', { index: idx + 1 })"
										@click="removeRow(idx)"
									>
										<span class="ms" aria-hidden="true">delete</span>
									</button>
								</div>
							</div>

							<div
								v-if="form.entry_type === 'Stock In' && selectedProduct(row)"
								class="row-preview"
							>
								<span class="tabular-nums">
									{{
										t("inventory.currentStockHint", {
											qty: formatQuantity(
												stockInPreviews.get(row.key)?.stockBefore ?? selectedProduct(row).current_stock,
											),
										})
									}}
								</span>
								<span class="tabular-nums">
									{{
										t("inventory.currentHppHint", {
											amount: formatRupiah(
												stockInPreviews.get(row.key)?.hppBefore ?? selectedProduct(row).hpp,
											),
										})
									}}
								</span>
								<span
									v-if="stockInPreviews.get(row.key)"
									:data-row-hpp-preview="idx"
									class="preview-highlight tabular-nums"
								>
									{{ t("inventory.projectedHppLabel") }}
									<strong>{{ formatRupiah(stockInPreviews.get(row.key).projectedHpp) }}</strong>
								</span>
								<span
									v-if="stockInPreviews.get(row.key)"
									:data-row-line-total="idx"
									class="preview-highlight tabular-nums"
								>
									{{ t("inventory.lineTotalLabel") }}
									<strong>{{ formatRupiah(stockInPreviews.get(row.key).lineTotal) }}</strong>
								</span>
							</div>

							<div
								v-if="form.entry_type === 'Stock Out' && stockOutWarnings.get(row.key)"
								class="row-warning"
								role="status"
								:data-row-negative-warning="idx"
							>
								<span class="ms" aria-hidden="true">warning</span>
								<span>
									{{
										t("inventory.negativeStockWarning", {
											qty: formatQuantity(stockOutWarnings.get(row.key).qty),
											stock: formatQuantity(stockOutWarnings.get(row.key).availableBeforeRow),
										})
									}}
								</span>
							</div>
						</div>

						<div v-if="form.entry_type !== 'Adjustment'" class="estimated-total-bar">
							<span>{{ t("inventory.estimatedTotalLabel") }}</span>
							<strong class="tabular-nums">{{ formatRupiah(estimatedTotal) }}</strong>
						</div>
					</div>
				</fieldset>
			</form>

			<template #footer>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="submitting"
					@click="closeCreateDialog"
				>
					{{ t("common.cancel") }}
				</button>
				<button
					type="submit"
					:form="`${uid}-entry-form`"
					class="btn btn-primary action-btn"
					data-submit-entry
					:disabled="submitting || hasDuplicateAdjustmentProducts || !trackedProducts.length"
				>
					{{ submitting ? t("inventory.submitting") : t("inventory.submitEntry") }}
				</button>
			</template>
		</CashierDialog>
	</section>
</template>

<script setup>
import { computed, reactive, ref, useId, watch } from "vue"
import { callMethod } from "@/api/client"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import {
	computeWeightedAverageHpp,
	entryStatusMeta,
	entryTypeMeta,
	formatQuantity,
	formatSignedQuantity,
	parseStrictNumber,
	qtyToneClass,
	roundQty,
	toFiniteNumber,
	validateDateRange,
} from "@/utils/inventoryHelpers"

const uid = useId()
const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const allowNegativeStock = computed(() => Boolean(Number(auth.activeOutlet?.allow_negative_stock)))

const entries = ref([])
const products = ref([])
const productsLoadError = ref("")
const loading = ref(false)
const filterOpen = ref(false)
const entryTypeFilter = ref("")
const dateFrom = ref("")
const dateTo = ref("")
const notice = reactive({ type: "info", message: "" })

const detailTarget = ref(null)
const detailData = ref(null)
const detailLoading = ref(false)
const detailError = ref("")

const createOpen = ref(false)
const submitting = ref(false)
const formError = ref("")
let nextRowKey = 1
const form = reactive(emptyForm())

let listSeq = 0
let productsSeq = 0
let detailSeq = 0
let submitSeq = 0

const trackedProducts = computed(() =>
	products.value.filter((prod) => Number(prod.track_stock) === 1),
)

const trackedProductsById = computed(() =>
	Object.fromEntries(trackedProducts.value.map((prod) => [prod.name, prod])),
)

const columns = computed(() => [
	{ key: "entry_no", label: t("inventory.colEntryNo") },
	{ key: "posting_datetime", label: t("inventory.colPostingTime") },
	{ key: "entry_type", label: t("inventory.colEntryType") },
	{ key: "reason", label: t("inventory.colReason") },
	{ key: "item_count", label: t("inventory.colItemCount"), class: "text-right" },
	{ key: "total_amount", label: t("inventory.colTotalAmount"), class: "text-right" },
	{ key: "status", label: t("common.status") },
	{ key: "created_by_name", label: t("inventory.colUser") },
	{ key: "actions", label: t("common.actions"), class: "text-right" },
])

const detailItemColumns = computed(() => {
	const base = [
		{ key: "product_name", label: t("inventory.colProduct") },
		{ key: "unit_name", label: t("inventory.colUnit") },
	]
	if (detailData.value?.entry_type === "Adjustment") {
		return [
			...base,
			{ key: "system_qty", label: t("inventory.colSystemQty"), class: "text-right" },
			{ key: "actual_qty", label: t("inventory.colActualQty"), class: "text-right" },
			{ key: "qty", label: t("inventory.colDelta"), class: "text-right" },
		]
	}
	return [
		...base,
		{ key: "qty", label: t("inventory.colQty"), class: "text-right" },
		{ key: "unit_cost", label: t("inventory.colUnitCost"), class: "text-right" },
		{ key: "total_cost", label: t("inventory.colTotalCost"), class: "text-right" },
	]
})

const activeFilterCount = computed(() =>
	[dateFrom.value, dateTo.value].filter(Boolean).length,
)

const entryModeClass = computed(() => {
	if (form.entry_type === "Stock In") return "stock-in"
	if (form.entry_type === "Stock Out") return "stock-out"
	return "adjustment"
})

const duplicateProductIds = computed(() => {
	if (form.entry_type !== "Adjustment") {
		return new Set()
	}
	const counts = new Map()
	for (const row of form.items) {
		if (!row.product) continue
		counts.set(row.product, (counts.get(row.product) || 0) + 1)
	}
	return new Set([...counts.entries()].filter(([, count]) => count > 1).map(([id]) => id))
})

const hasDuplicateAdjustmentProducts = computed(() => duplicateProductIds.value.size > 0)

// Track running stock/HPP sequentially per product to mirror inventory_engine.py.
const stockInPreviews = computed(() => {
	const map = new Map()
	if (form.entry_type !== "Stock In") {
		return map
	}
	const running = new Map()
	for (const row of form.items) {
		const product = selectedProduct(row)
		if (!product) continue
		const qty = parseStrictNumber(row.qty, { allowZero: false })
		const unitCost = parseStrictNumber(row.unit_cost, { allowZero: true })
		if (qty === null || unitCost === null) continue
		const state = running.get(product.name) || {
			stock: toFiniteNumber(product.current_stock, 0),
			hpp: toFiniteNumber(product.hpp, 0),
		}
		const projectedHpp = computeWeightedAverageHpp(state.stock, state.hpp, qty, unitCost)
		map.set(row.key, {
			stockBefore: state.stock,
			hppBefore: state.hpp,
			projectedHpp,
			lineTotal: Math.round(qty * unitCost),
		})
		running.set(product.name, {
			stock: roundQty(state.stock + qty),
			hpp: projectedHpp,
		})
	}
	return map
})

const stockOutWarnings = computed(() => {
	const map = new Map()
	if (form.entry_type !== "Stock Out" || allowNegativeStock.value) {
		return map
	}
	const runningStock = new Map()
	for (const row of form.items) {
		const product = selectedProduct(row)
		if (!product) continue
		const qty = parseStrictNumber(row.qty, { allowZero: false })
		if (qty === null) continue
		const availableBeforeRow = runningStock.has(product.name)
			? runningStock.get(product.name)
			: toFiniteNumber(product.current_stock, 0)
		if (qty > availableBeforeRow) {
			map.set(row.key, { qty, availableBeforeRow })
		}
		runningStock.set(product.name, roundQty(availableBeforeRow - qty))
	}
	return map
})

const estimatedTotal = computed(() => {
	let total = 0
	for (const row of form.items) {
		const product = selectedProduct(row)
		if (!product) continue
		const qty = parseStrictNumber(row.qty, { allowZero: false })
		if (qty === null) continue
		if (form.entry_type === "Stock In") {
			const unitCost = parseStrictNumber(row.unit_cost, { allowZero: true })
			if (unitCost !== null) {
				total += Math.round(qty * unitCost)
			}
		} else if (form.entry_type === "Stock Out") {
			total += Math.round(qty * toFiniteNumber(product.hpp, 0))
		}
	}
	return total
})

function emptyRow() {
	return {
		key: nextRowKey++,
		product: "",
		qty: "",
		unit_cost: "",
		actual_qty: "",
	}
}

function emptyForm(entryType = "Stock In") {
	return {
		entry_type: entryType,
		reason: "",
		notes: "",
		items: [emptyRow()],
	}
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function selectedProduct(row) {
	return row.product ? trackedProductsById.value[row.product] || null : null
}

function isDuplicateRow(row) {
	return Boolean(row.product && duplicateProductIds.value.has(row.product))
}

function handleEntryTypeChange() {
	formError.value = ""
	form.items = [emptyRow()]
}

function handleProductPick(row) {
	const product = selectedProduct(row)
	if (form.entry_type === "Stock In") {
		row.unit_cost = product ? toFiniteNumber(product.hpp, 0) : ""
	}
}

function addRow() {
	form.items.push(emptyRow())
}

function removeRow(index) {
	if (form.items.length > 1) {
		form.items.splice(index, 1)
	}
}

function adjustmentDeltaMeta(row) {
	const product = selectedProduct(row)
	const actual = parseStrictNumber(row.actual_qty, { allowZero: true })
	if (!product || actual === null) {
		return { text: "-", toneClass: "qty-zero" }
	}
	const delta = roundQty(actual - toFiniteNumber(product.current_stock, 0))
	return {
		text: formatSignedQuantity(delta),
		toneClass: qtyToneClass(delta),
	}
}

function applyFilters() {
	filterOpen.value = false
	loadEntries()
}

function resetFilters() {
	entryTypeFilter.value = ""
	dateFrom.value = ""
	dateTo.value = ""
	filterOpen.value = false
	loadEntries()
}

async function loadEntries() {
	const outlet = activeOutlet.value
	if (!outlet) {
		listSeq += 1
		entries.value = []
		loading.value = false
		return
	}
	const rangeError = validateDateRange(dateFrom.value, dateTo.value)
	if (rangeError) {
		listSeq += 1
		loading.value = false
		setNotice("error", rangeError)
		return
	}
	const seq = ++listSeq
	loading.value = true
	if (notice.type === "error") {
		clearNotice()
	}
	try {
		const args = { outlet }
		if (entryTypeFilter.value) {
			args.entry_type = entryTypeFilter.value
		}
		if (dateFrom.value) {
			args.date_from = dateFrom.value
		}
		if (dateTo.value) {
			args.date_to = dateTo.value
		}
		const rows = await callMethod("ropi_pos_2.api.inventory.list_stock_entries", args)
		if (seq !== listSeq || activeOutlet.value !== outlet) {
			return
		}
		entries.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== listSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("inventory.entriesLoadFailed"))
	} finally {
		if (seq === listSeq) {
			loading.value = false
		}
	}
}

async function loadProducts() {
	const outlet = activeOutlet.value
	if (!outlet) {
		productsSeq += 1
		products.value = []
		productsLoadError.value = ""
		return
	}
	const seq = ++productsSeq
	productsLoadError.value = ""
	try {
		const rows = await callMethod("ropi_pos_2.api.catalog.list_products", {
			outlet,
			include_inactive: 0,
		})
		if (seq !== productsSeq || activeOutlet.value !== outlet) {
			return
		}
		products.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== productsSeq || activeOutlet.value !== outlet) {
			return
		}
		products.value = []
		productsLoadError.value = error?.message || t("inventory.productsLoadFailed")
		setNotice("error", productsLoadError.value)
	}
}

async function openDetailDialog(row) {
	const outlet = activeOutlet.value
	if (!outlet || !row?.name) {
		return
	}
	const seq = ++detailSeq
	detailTarget.value = row
	detailData.value = null
	detailError.value = ""
	detailLoading.value = true
	try {
		const result = await callMethod("ropi_pos_2.api.inventory.get_stock_entry", {
			outlet,
			name: row.name,
		})
		if (seq !== detailSeq || activeOutlet.value !== outlet) {
			return
		}
		detailData.value = result
	} catch (error) {
		if (seq !== detailSeq || activeOutlet.value !== outlet) {
			return
		}
		detailError.value = error?.message || t("inventory.detailLoadFailed")
	} finally {
		if (seq === detailSeq) {
			detailLoading.value = false
		}
	}
}

function closeDetailDialog() {
	detailSeq += 1
	detailTarget.value = null
	detailData.value = null
	detailError.value = ""
	detailLoading.value = false
}

function openCreateDialog() {
	submitSeq += 1
	submitting.value = false
	formError.value = ""
	Object.assign(form, emptyForm())
	createOpen.value = true
}

function closeCreateDialog({ force = false } = {}) {
	if (!force && submitting.value) {
		return
	}
	submitSeq += 1
	submitting.value = false
	formError.value = ""
	createOpen.value = false
}

function buildEntryPayload() {
	if (!form.items.length) {
		return { error: t("inventory.itemsRequired") }
	}
	if (hasDuplicateAdjustmentProducts.value) {
		return { error: t("inventory.duplicateProductError") }
	}
	const items = []
	for (let i = 0; i < form.items.length; i += 1) {
		const row = form.items[i]
		const index = i + 1
		if (!row.product || !trackedProductsById.value[row.product]) {
			return { error: t("inventory.rowProductRequired", { index }) }
		}
		if (form.entry_type === "Stock In") {
			const qty = parseStrictNumber(row.qty, { allowZero: false })
			if (qty === null) {
				return { error: t("inventory.rowQtyInvalid", { index }) }
			}
			const unitCost = parseStrictNumber(row.unit_cost, { allowZero: true })
			if (unitCost === null) {
				return { error: t("inventory.rowUnitCostInvalid", { index }) }
			}
			items.push({ product: row.product, qty, unit_cost: unitCost })
		} else if (form.entry_type === "Stock Out") {
			const qty = parseStrictNumber(row.qty, { allowZero: false })
			if (qty === null) {
				return { error: t("inventory.rowQtyInvalid", { index }) }
			}
			items.push({ product: row.product, qty })
		} else {
			const actualQty = parseStrictNumber(row.actual_qty, { allowZero: true })
			if (actualQty === null) {
				return { error: t("inventory.rowActualQtyInvalid", { index }) }
			}
			items.push({ product: row.product, actual_qty: actualQty })
		}
	}
	return {
		data: {
			entry_type: form.entry_type,
			reason: String(form.reason || "").trim(),
			notes: String(form.notes || "").trim(),
			items,
		},
	}
}

async function submitEntry() {
	if (submitting.value) {
		return
	}
	formError.value = ""
	const outlet = activeOutlet.value
	if (!outlet) {
		formError.value = t("common.noOutlet")
		return
	}
	const built = buildEntryPayload()
	if (built.error) {
		formError.value = built.error
		return
	}
	const seq = ++submitSeq
	submitting.value = true
	try {
		const result = await callMethod("ropi_pos_2.api.inventory.create_stock_entry", {
			outlet,
			data: built.data,
		})
		if (seq !== submitSeq || activeOutlet.value !== outlet) {
			return
		}
		closeCreateDialog({ force: true })
		setNotice("success", t("inventory.entryCreated", { name: result?.entry_no || result?.name || "" }))
		await Promise.all([loadEntries(), loadProducts()])
	} catch (error) {
		if (seq !== submitSeq || activeOutlet.value !== outlet) {
			return
		}
		formError.value = error?.message || t("inventory.entrySaveFailed")
	} finally {
		if (seq === submitSeq) {
			submitting.value = false
		}
	}
}

function resetOutletState() {
	listSeq += 1
	productsSeq += 1
	entries.value = []
	products.value = []
	productsLoadError.value = ""
	loading.value = false
	filterOpen.value = false
	closeDetailDialog()
	closeCreateDialog({ force: true })
	clearNotice()
}

watch(
	activeOutlet,
	() => {
		resetOutletState()
		loadEntries()
		loadProducts()
	},
	{ immediate: true },
)
</script>

<style scoped>
.inventory-page {
	width: 100%;
	max-width: 1280px;
	margin: 0 auto;
}
.page-notice {
	margin-bottom: 14px;
}
.toolbar-select-wrap {
	flex: 1 1 220px;
	min-width: 180px;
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
.filter-fields,
.detail-stack,
.dialog-form {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.dialog-fieldset {
	display: flex;
	flex-direction: column;
	gap: 14px;
	border: 0;
	padding: 0;
	margin: 0;
	min-width: 0;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 14px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.cell-primary {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.action-btn,
.control-btn,
.field-control {
	min-height: 40px;
}
.control-btn {
	min-width: 40px;
	justify-content: center;
}
.row-btn {
	display: inline-flex;
	align-items: center;
	gap: 5px;
	padding: 0 10px;
	font-size: 12.5px;
}
.danger-outline {
	color: #b91c1c;
	border-color: #fecaca;
}
.danger-outline:hover:not(:disabled) {
	background: #fef2f2;
}
.detail-meta-grid {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 12px;
	margin: 0;
	padding: 14px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	background: var(--v2-bg, #f7f9fc);
}
.detail-meta-grid dt {
	font-size: 11.5px;
	font-weight: 600;
	text-transform: uppercase;
	letter-spacing: 0.03em;
	color: var(--v2-muted, #64748b);
	margin-bottom: 4px;
}
.detail-meta-grid dd {
	margin: 0;
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.span-full {
	grid-column: 1 / -1;
}
.detail-items-box,
.items-section {
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	padding: 14px;
}
.items-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	margin-bottom: 12px;
}
.section-heading {
	margin: 0;
	font-size: 12.5px;
	font-weight: 700;
	letter-spacing: 0.02em;
	color: var(--v2-muted, #64748b);
	text-transform: uppercase;
}
.empty-hint {
	margin: 0 0 10px;
	font-size: 13px;
	color: #92400e;
}
.entry-row-card {
	padding: 12px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	background: var(--v2-bg, #f7f9fc);
	margin-bottom: 10px;
}
.entry-row-card.row-has-error {
	border-color: #fca5a5;
	background: #fef2f2;
}
.entry-row-grid {
	display: grid;
	gap: 10px;
	align-items: end;
}
.entry-row-grid.mode-stock-in {
	grid-template-columns: minmax(180px, 2fr) minmax(100px, 1fr) minmax(130px, 1.2fr) auto;
}
.entry-row-grid.mode-stock-out {
	grid-template-columns: minmax(180px, 2fr) minmax(100px, 0.9fr) minmax(110px, 1fr) auto;
}
.entry-row-grid.mode-adjustment {
	grid-template-columns: minmax(180px, 2fr) minmax(90px, 0.8fr) minmax(110px, 1fr) minmax(90px, 0.8fr) auto;
}
.readonly-metric {
	min-height: 40px;
	display: flex;
	align-items: center;
	padding: 0 12px;
	border-radius: 10px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	font-size: 13.5px;
	font-weight: 600;
}
.row-preview {
	display: flex;
	flex-wrap: wrap;
	gap: 8px 16px;
	margin-top: 8px;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.preview-highlight {
	color: var(--v2-ink, #0f172a);
}
.row-warning {
	display: flex;
	align-items: center;
	gap: 6px;
	margin-top: 8px;
	padding: 8px 10px;
	border-radius: 8px;
	background: #fef3c7;
	color: #92400e;
	font-size: 12.5px;
	font-weight: 500;
}
.row-warning .ms {
	font-size: 18px;
}
.estimated-total-bar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	padding: 10px 14px;
	border-radius: 10px;
	background: var(--primary-light, #eaf2fb);
	color: var(--primary-dark, #005ba6);
	font-size: 14px;
}
.qty-value {
	font-weight: 600;
}
.qty-positive {
	color: #15803d;
}
.qty-negative {
	color: #b91c1c;
}
.qty-zero {
	color: var(--v2-muted, #64748b);
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
.sr-only {
	position: absolute;
	width: 1px;
	height: 1px;
	padding: 0;
	margin: -1px;
	overflow: hidden;
	clip: rect(0, 0, 0, 0);
	white-space: nowrap;
	border: 0;
}
@media (max-width: 767px) {
	.form-grid-2,
	.detail-meta-grid,
	.entry-row-grid.mode-stock-in,
	.entry-row-grid.mode-stock-out,
	.entry-row-grid.mode-adjustment {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn,
	.control-btn,
	.field-control,
	.readonly-metric {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
</style>
