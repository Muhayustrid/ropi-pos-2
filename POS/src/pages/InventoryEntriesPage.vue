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
							<option value="Production">{{ t("inventory.typeProduction") }}</option>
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

			<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>
			<div v-else-if="!entries.length" class="panel-card">
				<EmptyState
					icon="swap_horiz"
					:title="t('inventory.emptyEntriesTitle')"
					:message="t('inventory.emptyEntriesBody')"
				/>
			</div>
			<div v-else class="card-list">
				<article
					v-for="row in entries"
					:key="row.name"
					class="panel-card entry-card"
					:data-entry-row="row.name"
					tabindex="0"
					role="button"
					@click="openDetailDialog(row)"
					@keydown.enter.prevent="openDetailDialog(row)"
					@keydown.space.prevent="openDetailDialog(row)"
				>
					<div class="entry-main">
						<div class="entry-head">
							<strong class="cell-primary tabular-nums">{{ row.entry_no || row.name }}</strong>
							<StatusBadge
								:label="entryTypeMeta(row.entry_type).label"
								:tone="entryTypeMeta(row.entry_type).tone"
							/>
							<StatusBadge
								:label="entryStatusMeta(row.status).label"
								:tone="entryStatusMeta(row.status).tone"
							/>
						</div>
						<div class="entry-meta">
							<span class="tabular-nums">{{ formatDateTime(row.posting_datetime) || "-" }}</span>
							<span v-if="row.reason">{{ row.reason }}</span>
							<span v-if="row.created_by_name || row.created_by">
								{{ row.created_by_name || row.created_by }}
							</span>
						</div>
					</div>
					<div class="entry-side">
						<div class="entry-amounts tabular-nums">
							<strong class="cell-primary">{{ formatRupiah(row.total_amount) }}</strong>
							<span class="entry-items-count">{{ Number(row.item_count || 0) }} item</span>
						</div>
						<span class="row-chevron" aria-hidden="true">
							<span class="ms">chevron_right</span>
						</span>
					</div>
				</article>
			</div>
		</template>

		<SlideOverDrawer
			v-if="detailTarget"
			data-entry-detail-drawer
			size="large"
			:title="`${t('inventory.entryDetailHeading')}: ${detailTarget.entry_no || detailTarget.name}`"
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
			<div v-else-if="detailData" class="detail-stack entry-detail-max">
				<div class="info-card">
					<div class="info-row">
						<span class="info-label">{{ t("inventory.colEntryNo") }}</span>
						<span class="info-val tabular-nums">{{ detailData.entry_no || detailData.name }}</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("inventory.colEntryType") }}</span>
						<span class="info-val">
							<StatusBadge
								:label="entryTypeMeta(detailData.entry_type).label"
								:tone="entryTypeMeta(detailData.entry_type).tone"
							/>
						</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("common.status") }}</span>
						<span class="info-val">
							<StatusBadge
								:label="entryStatusMeta(detailData.status).label"
								:tone="entryStatusMeta(detailData.status).tone"
							/>
						</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("inventory.colPostingTime") }}</span>
						<span class="info-val tabular-nums">
							{{ formatDateTime(detailData.posting_datetime) || "-" }}
						</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("inventory.colReason") }}</span>
						<span class="info-val">{{ detailData.reason || "-" }}</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("inventory.colTotalAmount") }}</span>
						<span class="info-val tabular-nums">{{ formatRupiah(detailData.total_amount) }}</span>
					</div>
					<div v-if="detailData.notes" class="info-row">
						<span class="info-label">{{ t("inventory.colNotes") }}</span>
						<span class="info-val">{{ detailData.notes }}</span>
					</div>
				</div>

				<div class="drawer-section">
					<h3 class="section-heading">{{ t("inventory.detailItemsHeading") }}</h3>
					<div class="detail-item-list">
						<div
							v-for="item in detailData.items || []"
							:key="item.name || item.product"
							class="detail-item-card"
						>
							<div class="detail-item-head">
								<strong class="cell-primary">{{ item.product_name || item.product }}</strong>
								<span
									class="tabular-nums qty-value"
									:class="detailData.entry_type === 'Adjustment' ? qtyToneClass(item.qty) : ''"
								>
									{{
										detailData.entry_type === "Adjustment"
											? formatSignedQuantityWithUnit(item.qty, item.unit_name)
											: formatQuantityWithUnit(item.qty, item.unit_name)
									}}
								</span>
							</div>
							<div v-if="detailData.entry_type === 'Adjustment'" class="detail-item-meta tabular-nums">
								<span>
									{{ t("inventory.colSystemQty") }}:
									{{ formatQuantityWithUnit(item.system_qty, item.unit_name) }}
								</span>
								<span>
									{{ t("inventory.colActualQty") }}:
									{{ formatQuantityWithUnit(item.actual_qty, item.unit_name) }}
								</span>
							</div>
							<div v-else class="detail-item-meta tabular-nums">
								<span>{{ t("inventory.colUnitCost") }}: {{ formatRupiah(item.unit_cost) }}</span>
								<span>
									{{ t("inventory.colTotalCost") }}:
									<strong>{{ formatRupiah(item.total_cost) }}</strong>
								</span>
							</div>
						</div>
					</div>
				</div>

				<div class="drawer-section activity-section" data-activity-section>
					<h3 class="section-heading">{{ t("inventory.activityHeading") }}</h3>
					<ul class="activity-timeline">
						<li class="activity-item">
							<span class="activity-dot" aria-hidden="true"></span>
							<div class="activity-content">
								<span class="activity-text">
									{{
										t("inventory.activityCreated", {
											user: detailData.created_by_name || detailData.created_by || "-",
										})
									}}
								</span>
								<span class="activity-time tabular-nums">
									{{ formatDateTime(detailData.creation || detailData.posting_datetime) || "-" }}
								</span>
							</div>
						</li>
						<li class="activity-item">
							<span class="activity-dot" aria-hidden="true"></span>
							<div class="activity-content">
								<span class="activity-text">
									{{
										t("inventory.activityModified", {
											user:
												detailData.modified_by_name ||
												detailData.modified_by ||
												detailData.created_by_name ||
												detailData.created_by ||
												"-",
										})
									}}
								</span>
								<span class="activity-time tabular-nums">
									{{ formatDateTime(detailData.modified || detailData.posting_datetime) || "-" }}
								</span>
							</div>
						</li>
					</ul>
				</div>
			</div>
		</SlideOverDrawer>

		<FormPageSheet
			v-if="createOpen"
			data-entry-sheet
			:title="t('inventory.createEntry')"
			:busy="submitting"
			@close="closeCreateDialog"
		>
			<template #actions>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-close-entry-sheet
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
					<span class="ms" aria-hidden="true">save</span>
					<span>{{ submitting ? t("inventory.submitting") : t("inventory.submitEntry") }}</span>
				</button>
			</template>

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
								<p v-else-if="!form.items.length" class="empty-rows-hint" data-empty-items-hint>
									{{ t("inventory.emptyItemsHint") }}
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
											<SearchableSelect
												:id="`${uid}-prod-${row.key}`"
												v-model="row.product"
												:options="trackedProductOptions"
												:placeholder="t('inventory.selectProduct')"
												:data-row-product="idx"
												@change="handleProductPick(row)"
											/>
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
												<span class="form-label">{{ t("inventory.colUnit") }}</span>
												<div class="readonly-metric unit-metric" :data-row-unit="idx">
													{{ selectedProduct(row)?.unit_name || "-" }}
												</div>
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
													{{
														selectedProduct(row)
															? formatQuantityWithUnit(
																	selectedProduct(row).current_stock,
																	selectedProduct(row).unit_name,
																)
															: "-"
													}}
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
											<div class="form-field">
												<span class="form-label">{{ t("inventory.colUnit") }}</span>
												<div class="readonly-metric unit-metric" :data-row-unit="idx">
													{{ selectedProduct(row)?.unit_name || "-" }}
												</div>
											</div>
										</template>

										<template v-else>
											<div class="form-field">
												<span class="form-label">{{ t("inventory.colSystemQty") }}</span>
												<div class="readonly-metric tabular-nums">
													{{
														selectedProduct(row)
															? formatQuantityWithUnit(
																	selectedProduct(row).current_stock,
																	selectedProduct(row).unit_name,
																)
															: "-"
													}}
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
												<span class="form-label">{{ t("inventory.colUnit") }}</span>
												<div class="readonly-metric unit-metric" :data-row-unit="idx">
													{{ selectedProduct(row)?.unit_name || "-" }}
												</div>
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
													qty: formatQuantityWithUnit(
														stockInPreviews.get(row.key)?.stockBefore ??
															selectedProduct(row).current_stock,
														selectedProduct(row).unit_name,
													),
												})
											}}
										</span>
										<span class="tabular-nums">
											{{
												t("inventory.currentHppHint", {
													amount: formatRupiah(
														stockInPreviews.get(row.key)?.hppBefore ??
															selectedProduct(row).hpp,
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
													qty: formatQuantityWithUnit(
														stockOutWarnings.get(row.key).qty,
														selectedProduct(row)?.unit_name,
													),
													stock: formatQuantityWithUnit(
														stockOutWarnings.get(row.key).availableBeforeRow,
														selectedProduct(row)?.unit_name,
													),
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
		</FormPageSheet>
	</section>
</template>

<script setup>
import { computed, reactive, ref, useId, watch } from "vue"
import { callMethod } from "@/api/client"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import SearchableSelect from "@/components/ui/SearchableSelect.vue"
import SlideOverDrawer from "@/components/ui/SlideOverDrawer.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import {
	computeWeightedAverageHpp,
	entryStatusMeta,
	entryTypeMeta,
	formatQuantityWithUnit,
	formatSignedQuantityWithUnit,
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

const trackedProductOptions = computed(() =>
	trackedProducts.value.map((prod) => ({
		value: prod.name,
		label: formatProductOption(prod),
		searchText: [prod.sku, prod.barcode, prod.product_name, prod.unit_name]
			.filter(Boolean)
			.join(" "),
	})),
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
])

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

function formatProductOption(prod) {
	const unit = String(prod?.unit_name || "").trim()
	return unit ? `${prod.product_name} (${unit})` : prod.product_name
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
	if (index >= 0 && index < form.items.length) {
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
		text: formatSignedQuantityWithUnit(delta, product.unit_name),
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
			notes: "",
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
.entry-detail-max {
	max-width: 1080px;
	width: 100%;
	margin: 0 auto;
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
.info-card {
	background: #f8fafc;
	border-radius: 14px;
	padding: 14px 16px;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.info-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 12px;
	font-size: 13.5px;
}
.info-label {
	color: #64748b;
	flex-shrink: 0;
}
.info-val {
	color: #0f172a;
	font-weight: 600;
	text-align: right;
	word-break: break-word;
}
.drawer-section {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.detail-item-list {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.detail-item-card {
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	padding: 12px 14px;
	background: #ffffff;
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.detail-item-head,
.detail-item-meta {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	flex-wrap: wrap;
}
.detail-item-meta {
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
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
.empty-rows-hint {
	margin: 0 0 10px;
	padding: 16px;
	border: 1px dashed var(--v2-border, #cbd5e1);
	border-radius: 10px;
	text-align: center;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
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
	grid-template-columns: minmax(190px, 2fr) minmax(96px, 0.9fr) minmax(96px, 0.75fr) minmax(130px, 1.2fr) auto;
}
.entry-row-grid.mode-stock-out {
	grid-template-columns: minmax(190px, 2fr) minmax(105px, 0.9fr) minmax(96px, 0.9fr) minmax(96px, 0.75fr) auto;
}
.entry-row-grid.mode-adjustment {
	grid-template-columns:
		minmax(180px, 1.8fr)
		minmax(96px, 0.85fr)
		minmax(96px, 0.85fr)
		minmax(88px, 0.7fr)
		minmax(96px, 0.8fr)
		auto;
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
.unit-metric {
	color: var(--v2-muted, #475569);
	background: #f1f5f9;
}
/* Full content-body sheet: fills main body flush below the top header. */
.entry-sheet-overlay {
	position: fixed;
	top: calc(var(--header-height, 56px) + env(safe-area-inset-top, 0px));
	right: 0;
	bottom: 0;
	left: 0;
	z-index: 92;
	background: var(--v2-surface, #ffffff);
	display: flex;
	flex-direction: column;
	overflow: hidden;
}
.entry-sheet-header {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 16px;
	padding: 16px 28px;
	background: var(--v2-surface, #ffffff);
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	flex-shrink: 0;
}
.entry-sheet-header-left {
	display: flex;
	align-items: center;
	gap: 12px;
	min-width: 0;
}
.entry-sheet-back,
.entry-sheet-close {
	min-width: 40px;
	min-height: 40px;
	justify-content: center;
	flex-shrink: 0;
}
.entry-sheet-title {
	margin: 0;
	font-size: 18px;
	font-weight: 700;
	line-height: 1.25;
	color: var(--v2-ink, #0f172a);
}
.entry-sheet-body {
	flex: 1;
	min-height: 0;
	overflow-y: auto;
	overscroll-behavior: contain;
	-webkit-overflow-scrolling: touch;
	padding: 24px 28px calc(32px + env(safe-area-inset-bottom, 0px));
}
.entry-sheet-card {
	width: 100%;
	max-width: 1120px;
}
.entry-sheet-footer {
	padding: 14px 28px;
	background: var(--v2-surface, #ffffff);
	border-top: 1px solid var(--v2-border, #e8eef6);
	flex-shrink: 0;
}
.entry-sheet-footer-inner {
	width: 100%;
	max-width: 1120px;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
}
.activity-section {
	padding-top: 16px;
	border-top: 1px solid var(--v2-border, #e8eef6);
}
.activity-timeline {
	list-style: none;
	margin: 0;
	padding: 0;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.activity-item {
	position: relative;
	display: flex;
	align-items: flex-start;
	gap: 10px;
}
.activity-item:not(:last-child)::before {
	content: "";
	position: absolute;
	left: 3.5px;
	top: 14px;
	bottom: -14px;
	width: 1px;
	background: #dbe4ef;
}
.activity-dot {
	width: 8px;
	height: 8px;
	border-radius: 999px;
	background: #94a3b8;
	margin-top: 5px;
	flex-shrink: 0;
}
.activity-content {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.activity-text {
	font-size: 13px;
	color: var(--v2-ink, #0f172a);
}
.activity-time {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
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
.card-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.entry-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 13px 14px;
	cursor: pointer;
	touch-action: manipulation;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out;
}
.entry-card:active {
	background: #f8fafc;
}
.entry-card:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
.entry-main {
	display: flex;
	flex-direction: column;
	gap: 5px;
	min-width: 0;
	flex: 1;
}
.entry-head {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
}
.entry-meta {
	display: flex;
	align-items: center;
	gap: 4px 12px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: #475569;
	overflow-wrap: anywhere;
}
.entry-side {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
}
.entry-amounts {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
}
.entry-items-count {
	font-size: 12px;
	color: #475569;
}
.row-chevron {
	width: 22px;
	flex-shrink: 0;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	color: #64748b;
}
.row-chevron .ms {
	font-size: 20px;
}
@media (hover: hover) and (pointer: fine) {
	.entry-card:hover {
		border-color: #cbd5e1;
		background: #fafcff;
	}
}
@media (max-width: 1023px) {
	.entry-sheet-overlay {
		top: calc(var(--header-height, 64px) + env(safe-area-inset-top, 0px));
		left: 0;
	}
}
@media (max-width: 767px) {
	.entry-sheet-header,
	.entry-sheet-footer {
		padding: 12px 16px;
	}
	.entry-sheet-body {
		padding: 16px;
	}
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
@media (max-width: 520px) {
	.entry-card {
		flex-direction: column;
		align-items: stretch;
		gap: 8px;
	}
	.entry-side {
		justify-content: space-between;
		padding-top: 8px;
		border-top: 1px solid #f1f5f9;
	}
	.entry-amounts {
		align-items: flex-start;
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
</style>
