<template>
	<section class="inventory-page">
		<PageHeader title="inventory.ledgerTitle" />

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:message="notice.message"
			class="page-notice"
			@close="clearNotice"
		/>

		<div v-if="!activeOutlet" class="panel-card">
			<EmptyState icon="storefront" :message="t('common.noOutlet')" />
		</div>

		<template v-else>
			<div class="stats-grid">
				<StatCard
					data-stat-moved-products
					icon="inventory_2"
					tone="primary"
					:label="t('inventory.statMovedProducts')"
					:value="formatQuantity(summary.product_count)"
				/>
				<StatCard
					data-stat-total-in
					icon="add"
					tone="success"
					:label="t('inventory.statTotalIn')"
					:value="`+${formatQuantity(summary.total_qty_in)}`"
				/>
				<StatCard
					data-stat-total-out
					icon="remove"
					tone="danger"
					:label="t('inventory.statTotalOut')"
					:value="toFiniteNumber(summary.total_qty_out) > 0 ? `-${formatQuantity(summary.total_qty_out)}` : '0'"
				/>
				<StatCard
					data-stat-total-movements
					icon="swap_horiz"
					tone="warning"
					:label="t('inventory.statTotalMovements')"
					:value="formatQuantity(summary.total_movements)"
				/>
			</div>

			<FilterBar
				v-model:search="searchQuery"
				v-model:open="filterOpen"
				:placeholder="t('inventory.movementSearchPlaceholder')"
				:filter-count="filterCount"
				@update:search="scheduleLoad"
				@apply="applyFilters"
				@reset="resetFilters"
			>
				<template #filters>
					<div class="filter-fields">
						<div class="form-field">
							<label :for="`${uid}-led-type`" class="form-label">
								{{ t("inventory.filterVoucherType") }}
							</label>
							<select
								:id="`${uid}-led-type`"
								v-model="voucherType"
								class="form-input form-select field-control"
								data-ledger-voucher-type
							>
								<option value="">{{ t("inventory.allVoucherTypes") }}</option>
								<option value="POS 2 Order">{{ t("inventory.voucherOrder") }}</option>
								<option value="POS 2 Purchase Receipt">{{ t("inventory.voucherReceipt") }}</option>
								<option value="POS 2 Stock Entry">{{ t("inventory.voucherStockEntry") }}</option>
							</select>
						</div>
						<div class="form-field">
							<label :for="`${uid}-led-from`" class="form-label">
								{{ t("inventory.filterDateFrom") }}
							</label>
							<input
								:id="`${uid}-led-from`"
								v-model="dateFrom"
								type="date"
								class="form-input field-control"
								data-ledger-date-from
							/>
						</div>
						<div class="form-field">
							<label :for="`${uid}-led-to`" class="form-label">
								{{ t("inventory.filterDateTo") }}
							</label>
							<input
								:id="`${uid}-led-to`"
								v-model="dateTo"
								type="date"
								class="form-input field-control"
								data-ledger-date-to
							/>
						</div>
					</div>
				</template>
				<template #actions>
					<button
						v-if="productFilter"
						type="button"
						class="btn btn-secondary action-btn"
						data-clear-product-filter
						@click="clearProductFilter"
					>
						<span class="ms" aria-hidden="true">close</span>
						<span>{{ t("inventory.allProducts") }}</span>
					</button>
					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						:aria-label="t('common.refresh')"
						:disabled="loading"
						@click="loadSummary"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</template>
			</FilterBar>

			<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>
			<div v-else-if="!movementRows.length" class="panel-card">
				<EmptyState
					icon="swap_horiz"
					:title="t('inventory.emptyLedgerTitle')"
					:message="t('inventory.emptyLedgerBody')"
				/>
			</div>
			<div v-else class="card-list">
				<article
					v-for="row in movementRows"
					:key="row.product"
					class="panel-card ledger-card"
					:data-movement-row="row.product"
					tabindex="0"
					role="button"
					@click="openMovementDetail(row)"
					@keydown.enter.prevent="openMovementDetail(row)"
					@keydown.space.prevent="openMovementDetail(row)"
				>
					<div class="ledger-main">
						<div class="ledger-head">
							<strong class="cell-primary">{{ row.product_name || row.product }}</strong>
							<StatusBadge
								:label="rowStatusMeta(row).label"
								:tone="rowStatusMeta(row).tone"
							/>
						</div>
						<div class="ledger-sub">
							<span v-if="row.sku" class="tabular-nums">{{ row.sku }}</span>
							<span v-if="row.category_name">{{ row.category_name }}</span>
							<span v-if="row.unit_name">{{ row.unit_name }}</span>
						</div>
						<div class="ledger-chips tabular-nums">
							<span class="meta-pill">
								{{ t("reports.colCurrentStock") }}:
								<strong>{{ formatQuantity(row.current_stock) }}</strong>
							</span>
							<span class="meta-pill">
								{{ t("reports.colQtyIn") }}:
								<strong :class="toFiniteNumber(row.qty_in) > 0 ? 'qty-positive' : 'qty-zero'">
									{{ formatQuantity(row.qty_in) }}
								</strong>
							</span>
							<span class="meta-pill">
								{{ t("reports.colQtyOut") }}:
								<strong :class="toFiniteNumber(row.qty_out) > 0 ? 'qty-negative' : 'qty-zero'">
									{{ formatQuantity(row.qty_out) }}
								</strong>
							</span>
							<span class="meta-pill">
								{{ t("reports.colPrice") }}: {{ formatRupiah(row.price) }}
							</span>
						</div>
					</div>
					<div class="ledger-side">
						<div class="ledger-val tabular-nums">
							<span class="ledger-val-label">{{ t("inventory.colStockValue") }}</span>
							<strong class="cell-primary">{{ formatRupiah(rowStockValue(row)) }}</strong>
						</div>
						<span class="row-chevron" aria-hidden="true">
							<span class="ms">chevron_right</span>
						</span>
					</div>
				</article>
			</div>
		</template>

		<StockDetailModal
			v-if="detailProduct"
			data-ledger-detail-drawer
			:initial-maximized="false"
			:title="detailProduct.product_name || detailProduct.product"
			@close="closeMovementDetail"
		>
			<template #header>
				<div class="sc-header-block">
					<div class="sc-title-row">
						<span v-if="detailProduct.sku" class="sc-sku-pill tabular-nums">
							{{ detailProduct.sku }}
						</span>
						<h2 class="sc-product-title">
							{{ detailProduct.product_name || detailProduct.product }}
						</h2>
						<span v-if="detailProduct.unit_name" class="sc-unit-slash">
							/ {{ detailProduct.unit_name }}
						</span>
					</div>
					<p class="sc-outlet-line">
						{{ t("inventory.atOutlet", { outlet: activeOutletName }) }} · {{ modalPeriodText }}
					</p>
				</div>
			</template>

			<div class="sc-stack">
				<section class="sc-accordion">
					<button
						type="button"
						class="sc-accordion-trigger is-tinted"
						:aria-expanded="String(infoExpanded)"
						data-toggle-inventory-info
						@click="infoExpanded = !infoExpanded"
					>
						<span>{{ t("inventory.sectionInventoryInfo") }}</span>
						<svg
							class="sc-chevron"
							:class="{ rotated: infoExpanded }"
							width="16"
							height="16"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="2"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
						>
							<polyline points="6 9 12 15 18 9" />
						</svg>
					</button>
					<div v-if="infoExpanded" class="sc-info-grid">
						<div class="sc-info-item">
							<span class="sc-info-label">{{ t("inventory.colSku") }}</span>
							<strong class="tabular-nums">{{ detailProduct.sku || "-" }}</strong>
						</div>
						<div class="sc-info-item">
							<span class="sc-info-label">{{ t("inventory.colCategory") }}</span>
							<strong>{{ detailProduct.category_name || "-" }}</strong>
						</div>
						<div class="sc-info-item">
							<span class="sc-info-label">{{ t("inventory.colUnit") }}</span>
							<strong>{{ detailProduct.unit_name || "-" }}</strong>
						</div>
						<div class="sc-info-item">
							<span class="sc-info-label">{{ t("inventory.colHpp") }}</span>
							<strong class="tabular-nums">{{ formatRupiah(detailProduct.hpp) }}</strong>
						</div>
						<div class="sc-info-item">
							<span class="sc-info-label">{{ t("inventory.colCurrentStock") }}</span>
							<strong class="tabular-nums">
								{{ formatQuantityWithUnit(detailProduct.current_stock, detailProduct.unit_name) }}
							</strong>
						</div>
						<div class="sc-info-item">
							<span class="sc-info-label">{{ t("inventory.colStockValue") }}</span>
							<strong class="tabular-nums">{{ formatRupiah(rowEndingValue(detailProduct)) }}</strong>
						</div>
					</div>
				</section>

				<section class="sc-accordion">
					<button
						type="button"
						class="sc-accordion-trigger"
						:aria-expanded="String(summaryExpanded)"
						@click="summaryExpanded = !summaryExpanded"
					>
						<span>{{ t("inventory.sectionMovementSummary") }}</span>
						<svg
							class="sc-chevron"
							:class="{ rotated: summaryExpanded }"
							width="16"
							height="16"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="2"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
						>
							<polyline points="6 9 12 15 18 9" />
						</svg>
					</button>

					<div v-if="summaryExpanded" class="sc-summary-grid" data-movement-summary-cards>
						<div class="sc-kpi-card">
							<span class="sc-kpi-head">{{ t("inventory.colBeginning") }}</span>
							<div class="sc-kpi-qty tabular-nums">
								<strong>{{ formatQuantity(detailSummary.beginningQty) }}</strong>
								<span v-if="detailProduct.unit_name" class="sc-kpi-unit">
									{{ detailProduct.unit_name }}
								</span>
							</div>
							<div class="sc-kpi-val tabular-nums">
								{{ formatRupiah(detailSummary.beginningValue) }}
							</div>
						</div>

						<div class="sc-kpi-card">
							<span class="sc-kpi-head">
								<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
									<path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4" />
									<polyline points="10 17 15 12 10 7" />
									<line x1="15" y1="12" x2="3" y2="12" />
								</svg>
								<span>{{ t("inventory.colCardIn") }}</span>
							</span>
							<div class="sc-kpi-qty tabular-nums">
								<strong class="qty-positive">{{ formatQuantity(detailSummary.qtyIn) }}</strong>
								<span v-if="detailProduct.unit_name" class="sc-kpi-unit">
									{{ detailProduct.unit_name }}
								</span>
							</div>
							<div class="sc-kpi-val tabular-nums">
								{{ formatRupiah(detailSummary.valueIn) }}
							</div>
						</div>

						<div class="sc-kpi-card">
							<span class="sc-kpi-head">
								<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
									<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
									<polyline points="16 17 21 12 16 7" />
									<line x1="21" y1="12" x2="9" y2="12" />
								</svg>
								<span>{{ t("inventory.colCardOut") }}</span>
							</span>
							<div class="sc-kpi-qty tabular-nums">
								<strong class="qty-negative">{{ formatQuantity(detailSummary.qtyOut) }}</strong>
								<span v-if="detailProduct.unit_name" class="sc-kpi-unit">
									{{ detailProduct.unit_name }}
								</span>
							</div>
							<div class="sc-kpi-val tabular-nums">
								{{ formatRupiah(detailSummary.valueOut) }}
							</div>
						</div>

						<div class="sc-kpi-card">
							<span class="sc-kpi-head">{{ t("inventory.colEnding") }}</span>
							<div class="sc-kpi-qty tabular-nums">
								<strong>{{ formatQuantity(detailSummary.endingQty) }}</strong>
								<span v-if="detailProduct.unit_name" class="sc-kpi-unit">
									{{ detailProduct.unit_name }}
								</span>
							</div>
							<div class="sc-kpi-val tabular-nums">
								{{ formatRupiah(detailSummary.endingValue) }}
							</div>
						</div>
					</div>
				</section>

				<section class="sc-accordion">
					<button
						type="button"
						class="sc-accordion-trigger"
						:aria-expanded="String(cardsExpanded)"
						@click="cardsExpanded = !cardsExpanded"
					>
						<span>{{ t("inventory.sectionStockCards") }}</span>
						<svg
							class="sc-chevron"
							:class="{ rotated: cardsExpanded }"
							width="16"
							height="16"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="2"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
						>
							<polyline points="6 9 12 15 18 9" />
						</svg>
					</button>

					<div v-if="cardsExpanded" class="sc-cards-body">
						<div class="sc-cards-toolbar">
							<span class="sc-cards-count tabular-nums">
								{{ stockCards.length }} {{ t("inventory.colMovements").toLowerCase() }}
							</span>

							<button
								type="button"
								class="btn btn-secondary sc-export-btn"
								data-export-stock-cards
								:disabled="!stockCards.length"
								@click="exportStockCardsCsv"
							>
								<span class="ms" aria-hidden="true">download</span>
								<span>{{ t("inventory.exportStockCards") }}</span>
							</button>
						</div>

						<div v-if="detailLoading" class="loading-box">{{ t("common.loading") }}</div>
						<NoticeBanner
							v-else-if="detailError"
							type="error"
							:inline="true"
							:dismissible="false"
							:message="detailError"
						/>
						<EmptyState
							v-else-if="!stockCards.length"
							icon="swap_horiz"
							:title="t('inventory.emptyMovementDetailTitle')"
							:message="t('inventory.emptyMovementDetailBody')"
						/>
						<div v-else class="sc-table-wrap">
							<table class="sc-table" data-stock-cards-table>
								<thead>
									<tr>
										<th>{{ t("inventory.colCardDate") }}</th>
										<th>{{ t("inventory.colCardReference") }}</th>
										<th class="text-right">{{ t("inventory.colCardBeginning") }}</th>
										<th class="text-right">{{ t("inventory.colCardIn") }}</th>
										<th class="text-right">{{ t("inventory.colCardOut") }}</th>
										<th class="text-right">{{ t("inventory.colCardEnding") }}</th>
									</tr>
								</thead>
								<tbody>
									<tr
										v-for="card in stockCards"
										:key="card.name"
										data-movement-item
										:data-movement-item-id="card.name"
									>
										<td class="sc-date-col tabular-nums">
											<span class="sc-date-line">{{ card.dateLabel }}</span>
											<span v-if="card.timeLabel" class="sc-time-line">
												<span class="ms" aria-hidden="true">schedule</span>
												<span>{{ card.timeLabel }}</span>
											</span>
										</td>
										<td>
											<div class="sc-ref-cell">
												<span
													class="sc-ref-icon"
													:class="card.isIn ? 'is-in' : 'is-out'"
													aria-hidden="true"
												>
													<span class="ms">{{ card.icon }}</span>
												</span>
												<div class="sc-ref-text">
													<strong class="sc-ref-title">{{ card.voucherLabel }}</strong>
													<span class="sc-ref-no tabular-nums">{{ card.voucher_display || card.voucher_no || "-" }}</span>
													<span v-if="card.notes" class="sc-ref-note">{{ card.notes }}</span>
												</div>
											</div>
										</td>
										<td class="text-right tabular-nums">
											<div class="metric-cell">
												<span class="metric-qty">
													{{ formatQuantity(card.beginningQty) }}
													<span v-if="card.unit" class="sc-unit-muted">{{ card.unit }}</span>
												</span>
												<span class="metric-val">{{ formatRupiah(card.beginningValue) }}</span>
											</div>
										</td>
										<td class="text-right tabular-nums">
											<div v-if="card.inQty > 0" class="metric-cell">
												<span class="metric-qty qty-positive">
													{{ formatQuantity(card.inQty) }}
													<span v-if="card.unit" class="sc-unit-muted">{{ card.unit }}</span>
												</span>
												<span class="metric-val">{{ formatRupiah(card.inValue) }}</span>
											</div>
											<span v-else class="qty-zero">-</span>
										</td>
										<td class="text-right tabular-nums">
											<div v-if="card.outQty > 0" class="metric-cell">
												<span class="metric-qty qty-negative">
													{{ formatQuantity(card.outQty) }}
													<span v-if="card.unit" class="sc-unit-muted">{{ card.unit }}</span>
												</span>
												<span class="metric-val">{{ formatRupiah(card.outValue) }}</span>
											</div>
											<span v-else class="qty-zero">-</span>
										</td>
										<td class="text-right tabular-nums">
											<div class="metric-cell">
												<strong class="metric-qty metric-strong">
													{{ formatQuantity(card.endingQty) }}
													<span v-if="card.unit" class="sc-unit-muted">{{ card.unit }}</span>
												</strong>
												<span class="metric-val">{{ formatRupiah(card.endingValue) }}</span>
											</div>
										</td>
									</tr>
								</tbody>
							</table>
						</div>
					</div>
				</section>
			</div>
		</StockDetailModal>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, useId, watch } from "vue"
import { useRoute, useRouter } from "vue-router"
import { callMethod } from "@/api/client"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatCard from "@/components/ui/StatCard.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import StockDetailModal from "@/components/ui/StockDetailModal.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import {
	formatQuantity,
	formatQuantityWithUnit,
	roundQty,
	toFiniteNumber,
	validateDateRange,
	voucherTypeLabel,
} from "@/utils/inventoryHelpers"
import { formatShortDate } from "@/utils/masterHelpers"

const DETAIL_LEDGER_LIMIT = 200

const uid = useId()
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const activeOutletName = computed(() => auth.activeOutlet?.outlet_name || activeOutlet.value)

const notice = reactive({ type: "info", message: "" })
const movementRows = ref([])
const summary = ref(emptySummary())
const loading = ref(false)
const filterOpen = ref(false)
const searchQuery = ref("")
const productFilter = ref(readQueryProduct())
const voucherType = ref("")
const dateFrom = ref("")
const dateTo = ref("")

const detailProduct = ref(null)
const detailMovements = ref([])
const detailLoading = ref(false)
const detailError = ref("")
const infoExpanded = ref(false)
const summaryExpanded = ref(true)
const cardsExpanded = ref(true)

let summarySeq = 0
let detailSeq = 0
let searchTimer = null
let pendingAutoOpenProduct = readQueryProduct()

const columns = computed(() => [
	{ key: "product_name", label: t("inventory.colProduct") },
	{ key: "category_name", label: t("inventory.colCategory") },
	{ key: "unit_name", label: t("inventory.colUnit") },
	{ key: "current_stock", label: t("reports.colCurrentStock"), class: "text-right" },
	{ key: "qty_in", label: t("reports.colQtyIn"), class: "text-right" },
	{ key: "qty_out", label: t("reports.colQtyOut"), class: "text-right" },
	{ key: "hpp", label: t("inventory.colHpp"), class: "text-right" },
	{ key: "price", label: t("reports.colPrice"), class: "text-right" },
	{ key: "stock_value", label: t("inventory.colStockValue"), class: "text-right" },
	{ key: "status", label: t("common.status") },
])

const filterCount = computed(() =>
	[voucherType.value, dateFrom.value, dateTo.value].filter(Boolean).length,
)

const modalPeriodText = computed(() => {
	if (dateFrom.value && dateTo.value) {
		return t("inventory.periodLabel", {
			range: `${formatShortDate(dateFrom.value)} ~ ${formatShortDate(dateTo.value)}`,
		})
	}
	if (dateFrom.value) {
		return t("inventory.periodLabel", { range: `>= ${formatShortDate(dateFrom.value)}` })
	}
	if (dateTo.value) {
		return t("inventory.periodLabel", { range: `<= ${formatShortDate(dateTo.value)}` })
	}
	return t("inventory.periodAll")
})

const stockCards = computed(() => {
	const rows = detailMovements.value
	const fallbackUnit = detailProduct.value?.unit_name || ""
	const fallbackHpp = toFiniteNumber(detailProduct.value?.hpp, 0)
	return rows.map((row, idx) => {
		const qtyChange = toFiniteNumber(row.qty_change, 0)
		const endingQty = toFiniteNumber(row.balance_after, 0)
		const beginningQty = roundQty(endingQty - qtyChange)
		const inQty = qtyChange > 0 ? qtyChange : 0
		const outQty = qtyChange < 0 ? Math.abs(qtyChange) : 0
		const unitCost = toFiniteNumber(row.unit_cost, fallbackHpp)
		const hppAfter = toFiniteNumber(row.hpp_after, fallbackHpp)
		// Rows are descending, so idx + 1 is the chronologically prior movement.
		const prevRow = rows[idx + 1]
		const prevHpp = prevRow ? toFiniteNumber(prevRow.hpp_after, hppAfter) : unitCost || hppAfter
		const { dateLabel, timeLabel } = splitPostingDateTime(row.posting_datetime)
		return {
			...row,
			unit: row.unit_name || fallbackUnit,
			isIn: qtyChange >= 0,
			icon: voucherIcon(row.voucher_type),
			voucherLabel: voucherTypeLabel(row.voucher_type),
			dateLabel,
			timeLabel,
			beginningQty,
			beginningValue: Math.round(beginningQty * prevHpp),
			inQty,
			inValue: Math.round(inQty * unitCost),
			outQty,
			outValue: Math.round(outQty * unitCost),
			endingQty,
			endingValue: Math.round(endingQty * hppAfter),
		}
	})
})

const detailSummary = computed(() => {
	const product = detailProduct.value
	if (!product) {
		return {
			beginningQty: 0,
			beginningValue: 0,
			qtyIn: 0,
			valueIn: 0,
			qtyOut: 0,
			valueOut: 0,
			endingQty: 0,
			endingValue: 0,
		}
	}
	const cards = stockCards.value
	if (!cards.length) {
		return {
			beginningQty: rowBeginningQty(product),
			beginningValue: rowBeginningValue(product),
			qtyIn: toFiniteNumber(product.qty_in, 0),
			valueIn: rowValueIn(product),
			qtyOut: toFiniteNumber(product.qty_out, 0),
			valueOut: rowValueOut(product),
			endingQty: rowEndingQty(product),
			endingValue: rowEndingValue(product),
		}
	}
	const newest = cards[0]
	const oldest = cards[cards.length - 1]
	const qtyIn = roundQty(cards.reduce((sum, c) => sum + c.inQty, 0))
	const valueIn = cards.reduce((sum, c) => sum + c.inValue, 0)
	const qtyOut = roundQty(cards.reduce((sum, c) => sum + c.outQty, 0))
	const valueOut = cards.reduce((sum, c) => sum + c.outValue, 0)
	return {
		beginningQty: oldest.beginningQty,
		beginningValue: oldest.beginningValue,
		qtyIn,
		valueIn,
		qtyOut,
		valueOut,
		endingQty: newest.endingQty,
		endingValue: newest.endingValue,
	}
})

function rowStockValue(row) {
	const qty = toFiniteNumber(row.current_stock, 0)
	if (qty <= 0) return 0
	return Math.round(qty * toFiniteNumber(row.hpp, 0))
}

function rowStatusMeta(row) {
	const qty = toFiniteNumber(row.current_stock, 0)
	if (qty <= 0) {
		return { label: t("inventory.statusOut"), tone: "danger" }
	}
	if (qty <= 5) {
		return { label: t("inventory.statusLow"), tone: "warning" }
	}
	return { label: t("inventory.statusSafe"), tone: "success" }
}

function emptySummary() {
	return {
		product_count: 0,
		total_qty_in: 0,
		total_qty_out: 0,
		total_beginning_value: null,
		total_value_in: null,
		total_value_out: null,
		total_ending_value: null,
		total_movements: 0,
	}
}

function rowEndingQty(row) {
	return row.ending_qty !== undefined && row.ending_qty !== null
		? toFiniteNumber(row.ending_qty, 0)
		: toFiniteNumber(row.current_stock, 0)
}

function rowBeginningQty(row) {
	if (row.beginning_qty !== undefined && row.beginning_qty !== null) {
		return toFiniteNumber(row.beginning_qty, 0)
	}
	return roundQty(rowEndingQty(row) - toFiniteNumber(row.net_change, 0))
}

function rowBeginningValue(row) {
	if (row.beginning_value !== undefined && row.beginning_value !== null) {
		return toFiniteNumber(row.beginning_value, 0)
	}
	return Math.round(rowBeginningQty(row) * toFiniteNumber(row.hpp, 0))
}

function rowValueIn(row) {
	if (row.value_in !== undefined && row.value_in !== null) {
		return toFiniteNumber(row.value_in, 0)
	}
	return Math.round(toFiniteNumber(row.qty_in, 0) * toFiniteNumber(row.hpp, 0))
}

function rowValueOut(row) {
	if (row.value_out !== undefined && row.value_out !== null) {
		return toFiniteNumber(row.value_out, 0)
	}
	return Math.round(toFiniteNumber(row.qty_out, 0) * toFiniteNumber(row.hpp, 0))
}

function rowEndingValue(row) {
	if (row.ending_value !== undefined && row.ending_value !== null) {
		return toFiniteNumber(row.ending_value, 0)
	}
	return Math.round(rowEndingQty(row) * toFiniteNumber(row.hpp, 0))
}

function voucherIcon(type) {
	if (type === "POS 2 Order") return "send"
	if (type === "POS 2 Purchase Receipt") return "inventory_2"
	return "swap_horiz"
}

function splitPostingDateTime(raw) {
	const formatted = formatDateTime(raw)
	if (!formatted) return { dateLabel: "-", timeLabel: "" }
	const parts = formatted.split(",")
	if (parts.length >= 2) {
		return { dateLabel: parts[0].trim(), timeLabel: parts.slice(1).join(",").trim() }
	}
	return { dateLabel: formatted, timeLabel: "" }
}

function readQueryProduct() {
	const raw = route?.query?.product
	return typeof raw === "string" ? raw.trim() : ""
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function scheduleLoad() {
	if (searchTimer) clearTimeout(searchTimer)
	searchTimer = setTimeout(() => {
		loadSummary()
	}, 250)
}

function applyFilters() {
	filterOpen.value = false
	loadSummary()
}

function resetFilters() {
	searchQuery.value = ""
	productFilter.value = ""
	voucherType.value = ""
	dateFrom.value = ""
	dateTo.value = ""
	filterOpen.value = false
	if (route?.query?.product) {
		router.replace({ name: "InventoryLedger" }).catch(() => {})
	}
	loadSummary()
}

function clearProductFilter() {
	productFilter.value = ""
	pendingAutoOpenProduct = ""
	if (route?.query?.product) {
		router.replace({ name: "InventoryLedger" }).catch(() => {})
	}
	loadSummary()
}

async function loadSummary() {
	const outlet = activeOutlet.value
	if (!outlet) {
		summarySeq += 1
		movementRows.value = []
		summary.value = emptySummary()
		loading.value = false
		return
	}
	const rangeError = validateDateRange(dateFrom.value, dateTo.value)
	if (rangeError) {
		summarySeq += 1
		loading.value = false
		setNotice("error", rangeError)
		return
	}
	const seq = ++summarySeq
	loading.value = true
	if (notice.type === "error") clearNotice()
	try {
		const args = { outlet }
		const cleanSearch = searchQuery.value.trim()
		if (cleanSearch) args.search = cleanSearch
		if (productFilter.value) args.product = productFilter.value
		if (voucherType.value) args.voucher_type = voucherType.value
		if (dateFrom.value) args.date_from = dateFrom.value
		if (dateTo.value) args.date_to = dateTo.value
		const result = await callMethod("ropi_pos_2.api.inventory.get_stock_movement_summary", args)
		if (seq !== summarySeq || activeOutlet.value !== outlet) return
		movementRows.value = Array.isArray(result?.items) ? result.items : []
		summary.value = { ...emptySummary(), ...(result?.summary || {}) }
		if (pendingAutoOpenProduct) {
			const match = movementRows.value.find((row) => row.product === pendingAutoOpenProduct)
			pendingAutoOpenProduct = ""
			if (match) openMovementDetail(match)
		}
	} catch (error) {
		if (seq !== summarySeq || activeOutlet.value !== outlet) return
		setNotice("error", error?.message || t("inventory.ledgerLoadFailed"))
	} finally {
		if (seq === summarySeq) loading.value = false
	}
}

async function openMovementDetail(row) {
	if (!activeOutlet.value || !row?.product) return
	detailProduct.value = row
	infoExpanded.value = false
	summaryExpanded.value = true
	cardsExpanded.value = true
	await reloadDetailMovements()
}

async function reloadDetailMovements() {
	const outlet = activeOutlet.value
	const row = detailProduct.value
	if (!outlet || !row?.product) return
	const seq = ++detailSeq
	detailMovements.value = []
	detailError.value = ""
	detailLoading.value = true
	try {
		const args = {
			outlet,
			product: row.product,
			limit: DETAIL_LEDGER_LIMIT,
		}
		if (voucherType.value) args.voucher_type = voucherType.value
		if (dateFrom.value) args.date_from = dateFrom.value
		if (dateTo.value) args.date_to = dateTo.value
		const rows = await callMethod("ropi_pos_2.api.inventory.get_stock_ledger", args)
		if (seq !== detailSeq || activeOutlet.value !== outlet) return
		detailMovements.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== detailSeq || activeOutlet.value !== outlet) return
		detailError.value = error?.message || t("inventory.ledgerLoadFailed")
	} finally {
		if (seq === detailSeq) detailLoading.value = false
	}
}

function closeMovementDetail() {
	detailSeq += 1
	detailProduct.value = null
	detailMovements.value = []
	detailError.value = ""
	detailLoading.value = false
}

function csvCell(value) {
	const text = String(value ?? "")
	return /[",\n\r]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text
}

function exportStockCardsCsv() {
	if (!stockCards.value.length || !detailProduct.value) return
	const header = ["Tanggal", "Sumber", "Referensi", "Catatan", "Awal", "Masuk", "Keluar", "Akhir", "Satuan", "Nilai Akhir"]
	const lines = [header.map(csvCell).join(",")]
	for (const card of stockCards.value) {
		lines.push(
			[
				card.posting_datetime || "",
				card.voucherLabel,
				card.voucher_display || card.voucher_no || "",
				card.notes || "",
				card.beginningQty,
				card.inQty,
				card.outQty,
				card.endingQty,
				card.unit || "",
				card.endingValue,
			]
				.map(csvCell)
				.join(","),
		)
	}
	const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" })
	const url = URL.createObjectURL(blob)
	const link = document.createElement("a")
	const slug = String(detailProduct.value.sku || detailProduct.value.product || "kartu-stok")
		.replace(/[^a-zA-Z0-9_-]+/g, "-")
	link.href = url
	link.download = `kartu-stok-${slug}.csv`
	link.click()
	URL.revokeObjectURL(url)
}

watch(
	() => route?.query?.product,
	(nextProduct) => {
		const clean = typeof nextProduct === "string" ? nextProduct.trim() : ""
		if (clean === productFilter.value) return
		productFilter.value = clean
		pendingAutoOpenProduct = clean
		closeMovementDetail()
		loadSummary()
	},
)

watch(
	activeOutlet,
	() => {
		if (searchTimer) {
			clearTimeout(searchTimer)
			searchTimer = null
		}
		movementRows.value = []
		summary.value = emptySummary()
		closeMovementDetail()
		clearNotice()
		loadSummary()
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	if (searchTimer) clearTimeout(searchTimer)
})
</script>

<style scoped>
.inventory-page {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.page-notice {
	margin-bottom: 0;
}
.stats-grid {
	display: grid;
	grid-template-columns: repeat(4, minmax(0, 1fr));
	gap: 14px;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: var(--v2-radius-lg, 14px);
	padding: 18px;
}
.table-card {
	padding: 0;
	overflow: hidden;
}
.loading-box {
	padding: 36px 20px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
}
.filter-fields {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.sku-code {
	font-size: 12.5px;
	font-weight: 600;
	color: var(--v2-muted, #64748b);
}
.product-cell {
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.cell-primary {
	color: var(--v2-ink, #0f172a);
	font-weight: 600;
}
.cell-sub {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.metric-cell {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
}
.metric-qty {
	font-size: 13.5px;
	font-weight: 500;
	color: var(--v2-ink, #0f172a);
}
.metric-strong {
	font-weight: 700;
}
.metric-val {
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
}
.qty-positive {
	color: var(--success-text, #15803d);
	font-weight: 600;
}
.qty-negative {
	color: var(--danger-text, #b91c1c);
	font-weight: 600;
}
.qty-zero {
	color: var(--v2-muted, #94a3b8);
}
.ledger-total-bar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 16px;
	padding: 14px 18px;
	background: #f1f5f9;
	border-top: 1px solid var(--v2-border, #e2e8f0);
	flex-wrap: wrap;
}
.total-bar-left {
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.total-bar-left strong {
	font-size: 14px;
	color: var(--v2-ink, #0f172a);
}
.total-bar-left span {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.total-bar-metrics {
	display: flex;
	align-items: center;
	gap: 24px;
	flex-wrap: wrap;
}
.total-metric {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
}
.total-metric-label {
	font-size: 11px;
	font-weight: 600;
	text-transform: uppercase;
	letter-spacing: 0.03em;
	color: var(--v2-muted, #64748b);
}
.total-metric strong {
	font-size: 14px;
	color: var(--v2-ink, #0f172a);
}
.action-btn,
.control-btn,
.field-control {
	min-height: 44px;
}
.control-btn {
	min-width: 44px;
	justify-content: center;
}

/* Stock Card Detail Modal (Image 1 layout) */
.sc-header-block {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.sc-title-row {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.sc-sku-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 9px;
	border-radius: 6px;
	background: #f1f5f9;
	border: 1px solid #e2e8f0;
	font-size: 12px;
	font-weight: 600;
	color: #475569;
}
.sc-product-title {
	margin: 0;
	font-size: 20px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	line-height: 1.25;
}
.sc-unit-slash {
	font-size: 16px;
	font-weight: 500;
	color: var(--v2-muted, #64748b);
}
.sc-outlet-line {
	margin: 0;
	font-size: 13.5px;
	font-weight: 600;
	color: #b91c1c;
}
.sc-period-text {
	margin: 0;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.sc-date-bar {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	margin-top: 4px;
	flex-wrap: wrap;
}
.sc-date-input {
	min-height: 36px;
	padding: 6px 10px;
	font-size: 13px;
	width: 152px;
}
.sc-date-sep {
	color: var(--v2-muted, #94a3b8);
	font-weight: 600;
}
.sc-stack {
	display: flex;
	flex-direction: column;
	gap: 18px;
	max-width: 1240px;
	width: 100%;
	margin: 0 auto;
}
.sc-accordion {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.sc-accordion-trigger {
	display: flex;
	align-items: center;
	justify-content: space-between;
	width: 100%;
	padding: 10px 4px;
	border: none;
	background: transparent;
	font-size: 15px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	cursor: pointer;
	text-align: left;
}
.sc-accordion-trigger.is-tinted {
	padding: 12px 16px;
	border-radius: 10px;
	background: #f1f5f9;
}
.sc-chevron {
	color: var(--v2-muted, #64748b);
	transition: transform 0.16s ease;
	flex-shrink: 0;
}
.sc-chevron.rotated {
	transform: rotate(180deg);
}
.sc-info-grid {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 12px;
	padding: 14px 16px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	background: #ffffff;
}
.sc-info-item {
	display: flex;
	flex-direction: column;
	gap: 3px;
}
.sc-info-label {
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
}
.sc-info-item strong {
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.sc-summary-grid {
	display: grid;
	grid-template-columns: repeat(4, minmax(0, 1fr));
	gap: 14px;
}
.sc-kpi-card {
	display: flex;
	flex-direction: column;
	align-items: center;
	text-align: center;
	border: 1px solid var(--v2-border, #e2e8f0);
	border-radius: 12px;
	background: #ffffff;
	padding: 16px 14px 12px;
	gap: 8px;
}
.sc-kpi-head {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	font-size: 13px;
	font-weight: 600;
	color: #334155;
}
.sc-kpi-qty {
	display: inline-flex;
	align-items: baseline;
	gap: 5px;
	padding: 4px 0 8px;
}
.sc-kpi-qty strong {
	font-size: 26px;
	font-weight: 700;
	line-height: 1.1;
	color: var(--v2-ink, #0f172a);
}
.sc-kpi-qty strong.qty-positive {
	color: var(--success-text, #15803d);
}
.sc-kpi-qty strong.qty-negative {
	color: var(--danger-text, #b91c1c);
}
.sc-kpi-unit {
	font-size: 13.5px;
	color: var(--v2-muted, #64748b);
	font-weight: 500;
}
.sc-kpi-val {
	width: 100%;
	padding-top: 10px;
	border-top: 1px solid #f1f5f9;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.sc-cards-body {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.sc-cards-toolbar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.nowrap-cell {
	white-space: nowrap;
}
.sc-cards-count {
	font-size: 13px;
	font-weight: 600;
	color: var(--v2-muted, #64748b);
}
.sc-export-btn {
	min-height: 36px;
	padding: 0 12px;
	font-size: 13px;
	gap: 6px;
}
.sc-table-wrap {
	border: 1px solid var(--v2-border, #e2e8f0);
	border-radius: 12px;
	overflow-x: auto;
	background: #ffffff;
}
.sc-table {
	width: 100%;
	border-collapse: collapse;
	min-width: 720px;
}
.sc-table th {
	padding: 11px 14px;
	font-size: 11px;
	font-weight: 700;
	letter-spacing: 0.04em;
	text-transform: uppercase;
	color: var(--v2-muted, #64748b);
	background: #f8fafc;
	border-bottom: 1px solid var(--v2-border, #e2e8f0);
	text-align: left;
}
.sc-table th.text-right,
.sc-table td.text-right {
	text-align: right;
}
.sc-table td {
	padding: 14px;
	border-bottom: 1px solid #f1f5f9;
	vertical-align: middle;
	font-size: 13.5px;
}
.sc-table tbody tr:last-child td {
	border-bottom: none;
}
.sc-date-col {
	white-space: nowrap;
	width: 128px;
}
.sc-date-line {
	display: block;
	font-size: 13px;
	font-weight: 600;
	color: #334155;
}
.sc-time-line {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	font-size: 12px;
	color: var(--v2-muted, #64748b);
	margin-top: 2px;
}
.sc-time-line .ms {
	font-size: 13px;
}
.sc-ref-cell {
	display: flex;
	align-items: center;
	gap: 12px;
}
.sc-ref-icon {
	width: 36px;
	height: 36px;
	border-radius: 50%;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	background: #f1f5f9;
	color: #475569;
	flex-shrink: 0;
}
.sc-ref-icon.is-in {
	background: #ecfdf5;
	color: #15803d;
}
.sc-ref-icon.is-out {
	background: #f1f5f9;
	color: #475569;
}
.sc-ref-icon .ms {
	font-size: 18px;
}
.sc-ref-text {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.sc-ref-title {
	font-size: 13.5px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.sc-ref-no {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.sc-ref-note {
	font-size: 12px;
	color: #475569;
}
.sc-unit-muted {
	font-weight: 400;
	color: var(--v2-muted, #64748b);
	font-size: 12px;
	margin-left: 2px;
}
.section-heading {
	margin: 0 0 10px;
	font-size: 12px;
	font-weight: 700;
	letter-spacing: 0.03em;
	color: var(--v2-muted, #64748b);
	text-transform: uppercase;
}
.activity-section {
	padding-top: 14px;
	border-top: 1px solid var(--v2-border, #e8eef6);
}
.activity-timeline {
	list-style: none;
	margin: 0;
	padding: 0;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.activity-item {
	display: flex;
	align-items: flex-start;
	gap: 10px;
	font-size: 13px;
}
.activity-dot {
	width: 8px;
	height: 8px;
	border-radius: 50%;
	background: #cbd5e1;
	margin-top: 6px;
	flex-shrink: 0;
}
.activity-content {
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.activity-text {
	color: var(--v2-ink, #0f172a);
}
.activity-time {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}

@media (hover: hover) and (pointer: fine) {
	.ledger-card:hover {
		border-color: #cbd5e1;
		background: #fafcff;
	}
}
.card-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.ledger-card {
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
.ledger-card:active {
	background: #f8fafc;
}
.ledger-card:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
.ledger-main {
	display: flex;
	flex-direction: column;
	gap: 5px;
	min-width: 0;
	flex: 1;
}
.ledger-head {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
}
.ledger-sub {
	display: flex;
	align-items: center;
	gap: 4px 10px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: #475569;
}
.ledger-chips {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
}
.meta-pill {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	padding: 2px 8px;
	border-radius: 999px;
	background: #f1f5f9;
	color: #334155;
	font-size: 11.5px;
	font-weight: 500;
}
.ledger-side {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
}
.ledger-val {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
}
.ledger-val-label {
	font-size: 11px;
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

@media (max-width: 1024px) {
	.stats-grid {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.sc-summary-grid {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
}
@media (max-width: 768px) {
	.filter-fields,
	.sc-info-grid {
		grid-template-columns: 1fr;
	}
}
@media (max-width: 560px) {
	.ledger-card {
		flex-direction: column;
		align-items: stretch;
		gap: 8px;
	}
	.ledger-side {
		justify-content: space-between;
		padding-top: 8px;
		border-top: 1px solid #f1f5f9;
	}
	.ledger-val {
		align-items: flex-start;
	}
}
@media (max-width: 350px) {
	.stats-grid,
	.sc-summary-grid {
		grid-template-columns: 1fr;
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
</style>
