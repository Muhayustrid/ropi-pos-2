<template>
	<section class="master-page">
		<PageHeader title="shifts.historyTitle" />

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
				v-model:search="cashierFilter"
				v-model:open="filterOpen"
				:placeholder="t('shifts.filterCashierPlaceholder')"
				:filter-count="activeFilterCount"
				@update:search="scheduleLoad"
				@apply="applyFilters"
				@reset="resetFilters"
			>
				<template #filters>
					<div class="filter-fields">
						<div class="form-field">
							<label for="shift-filter-status" class="form-label">
								{{ t("shifts.filterStatusLabel") }}
							</label>
							<select
								id="shift-filter-status"
								v-model="statusFilter"
								class="form-input form-select field-control"
								data-filter-status
							>
								<option value="">{{ t("shifts.allStatuses") }}</option>
								<option value="Open">{{ t("shifts.statusOpen") }}</option>
								<option value="Closed">{{ t("shifts.statusClosed") }}</option>
							</select>
						</div>

						<div class="form-field">
							<label for="shift-filter-from" class="form-label">
								{{ t("shifts.filterDateFrom") }}
							</label>
							<input
								id="shift-filter-from"
								v-model="dateFrom"
								type="date"
								class="form-input field-control"
								data-filter-date-from
							/>
						</div>

						<div class="form-field">
							<label for="shift-filter-to" class="form-label">
								{{ t("shifts.filterDateTo") }}
							</label>
							<input
								id="shift-filter-to"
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
						@click="loadShifts"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</template>
			</FilterBar>

			<div class="panel-card table-card">
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<DataTable v-else :rows="shifts" :columns="columns" row-key="name">
					<template #cell-opened_at="{ row }">
						<span class="tabular-nums">{{ formatDateTime(row.opened_at) || "-" }}</span>
					</template>
					<template #cell-closed_at="{ row }">
						<span class="tabular-nums">{{ formatDateTime(row.closed_at) || "-" }}</span>
					</template>
					<template #cell-cashier_name="{ row }">
						<strong class="cell-primary">{{ row.cashier_name || row.cashier }}</strong>
					</template>
					<template #cell-shift_label="{ row }">
						<span>{{ row.shift_label || "-" }}</span>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge
							:label="row.status === 'Open' ? t('shifts.statusOpen') : t('shifts.statusClosed')"
							:tone="row.status === 'Open' ? 'success' : 'gray'"
						/>
					</template>
					<template #cell-total_orders="{ row }">
						<span class="tabular-nums">{{ Number(row.total_orders || 0) }}</span>
					</template>
					<template #cell-total_net_sales="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.total_net_sales) }}</span>
					</template>
					<template #cell-expected_cash="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.expected_cash) }}</span>
					</template>
					<template #cell-closing_cash="{ row }">
						<span class="tabular-nums">
							{{ row.status === "Closed" ? formatRupiah(row.closing_cash) : "-" }}
						</span>
					</template>
					<template #cell-cash_difference="{ row }">
						<span
							v-if="row.status === 'Closed'"
							class="tabular-nums diff-value"
							:class="diffToneClass(row.cash_difference)"
						>
							{{ formatSignedRupiah(row.cash_difference) }}
						</span>
						<span v-else>-</span>
					</template>
					<template #cell-actions="{ row }">
						<div class="row-actions">
							<button
								type="button"
								class="btn btn-secondary action-btn row-btn"
								:data-shift-detail="row.name"
								:aria-label="`${t('shifts.detailAction')} ${row.name}`"
								@click="openDetailDialog(row)"
							>
								<span class="ms" aria-hidden="true">visibility</span>
								<span>{{ t("shifts.detailAction") }}</span>
							</button>
							<button
								type="button"
								class="btn btn-secondary action-btn row-btn"
								:data-shift-print="row.name"
								:disabled="Boolean(printingShiftName)"
								:aria-label="`${t('shifts.printAction')} ${row.name}`"
								@click="printRowRecap(row)"
							>
								<span class="ms" aria-hidden="true">print</span>
								<span>{{ t("shifts.printAction") }}</span>
							</button>
							<button
								v-if="row.status === 'Open'"
								type="button"
								class="btn btn-outline action-btn row-btn danger-outline"
								:data-force-close="row.name"
								:aria-label="`${t('shifts.forceCloseAction')} ${row.name}`"
								@click="openForceClose(row)"
							>
								<span class="ms" aria-hidden="true">lock_clock</span>
								<span>{{ t("shifts.forceCloseAction") }}</span>
							</button>
						</div>
					</template>
					<template #empty>
						<EmptyState
							icon="history"
							:title="t('shifts.emptyTitle')"
							:message="t('shifts.emptyBody')"
						/>
					</template>
				</DataTable>
			</div>
		</template>

		<CashierDialog
			v-if="detailTarget"
			size="large"
			data-shift-detail-dialog
			:busy="detailPrinting"
			:title="t('shifts.detailTitle', { name: detailTarget.name })"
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
				<NoticeBanner
					v-if="detailPrintError"
					type="error"
					:inline="true"
					:message="detailPrintError"
					@close="detailPrintError = ''"
				/>
				<ShiftSummaryMetrics
					:shift="detailData"
					:show-closing-result="detailData.status === 'Closed'"
				/>
				<div class="orders-section">
					<h3 class="section-heading">{{ t("shifts.ordersHeading") }}</h3>
					<DataTable
						:rows="detailData.orders || []"
						:columns="orderColumns"
						row-key="name"
					>
						<template #cell-order_no="{ row }">
							<strong class="cell-primary tabular-nums">{{ row.order_no || row.name }}</strong>
						</template>
						<template #cell-order_datetime="{ row }">
							<span class="tabular-nums">{{ formatDateTime(row.order_datetime) || "-" }}</span>
						</template>
						<template #cell-status="{ row }">
							<StatusBadge :label="orderStatusLabel(row.status)" :tone="orderStatusTone(row.status)" />
						</template>
						<template #cell-grand_total="{ row }">
							<span class="tabular-nums">{{ formatRupiah(row.grand_total) }}</span>
						</template>
						<template #empty>
							<p class="muted-note">{{ t("shifts.ordersEmpty") }}</p>
						</template>
					</DataTable>
				</div>
			</div>

			<template #footer>
				<button type="button" class="btn btn-secondary action-btn" @click="closeDetailDialog">
					{{ t("common.close") }}
				</button>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-detail-print
					:disabled="!detailData || detailPrinting"
					@click="printDetail"
				>
					<span class="ms" aria-hidden="true">print</span>
					<span>{{ detailPrinting ? t("shifts.printing") : t("shifts.printClosing") }}</span>
				</button>
			</template>
		</CashierDialog>

		<ShiftActionDialogs
			v-model:open="forceCloseOpen"
			mode="force-close"
			:outlet="activeOutlet"
			:shift="forceCloseShift"
			@completed="handleForceCloseCompleted"
		/>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import ShiftActionDialogs from "@/components/shifts/ShiftActionDialogs.vue"
import ShiftSummaryMetrics from "@/components/shifts/ShiftSummaryMetrics.vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import { printShiftClosing } from "@/utils/print/printService"

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const shifts = ref([])
const loading = ref(false)
const filterOpen = ref(false)
const statusFilter = ref("")
const dateFrom = ref("")
const dateTo = ref("")
const cashierFilter = ref("")
const notice = reactive({ type: "info", message: "" })

const detailTarget = ref(null)
const detailData = ref(null)
const detailLoading = ref(false)
const detailError = ref("")
const detailPrintError = ref("")
const detailPrinting = ref(false)
const printingShiftName = ref("")

const forceCloseOpen = ref(false)
const forceCloseShift = ref(null)

let listSeq = 0
let detailSeq = 0
let detailPrintSeq = 0
let printSeq = 0
let searchTimer = null

const columns = computed(() => [
	{ key: "opened_at", label: t("shifts.colOpenedAt") },
	{ key: "closed_at", label: t("shifts.colClosedAt") },
	{ key: "cashier_name", label: t("shifts.colCashier") },
	{ key: "shift_label", label: t("shifts.colLabel") },
	{ key: "status", label: t("common.status") },
	{ key: "total_orders", label: t("shifts.colOrders"), class: "text-right" },
	{ key: "total_net_sales", label: t("shifts.colNetSales"), class: "text-right" },
	{ key: "expected_cash", label: t("shifts.colExpectedCash"), class: "text-right" },
	{ key: "closing_cash", label: t("shifts.colClosingCash"), class: "text-right" },
	{ key: "cash_difference", label: t("shifts.colDifference"), class: "text-right" },
	{ key: "actions", label: t("common.actions"), class: "text-right" },
])

const orderColumns = computed(() => [
	{ key: "order_no", label: t("shifts.colOrderNo") },
	{ key: "order_datetime", label: t("shifts.colOrderTime") },
	{ key: "status", label: t("common.status") },
	{ key: "payment_method_name", label: t("shifts.colPayment") },
	{ key: "grand_total", label: t("shifts.colTotal"), class: "text-right" },
])

const activeFilterCount = computed(
	() => [statusFilter.value, dateFrom.value, dateTo.value].filter(Boolean).length,
)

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

function scheduleLoad() {
	clearSearchTimer()
	searchTimer = setTimeout(() => {
		searchTimer = null
		loadShifts()
	}, 250)
}

function applyFilters() {
	filterOpen.value = false
	clearSearchTimer()
	loadShifts()
}

function resetFilters() {
	statusFilter.value = ""
	dateFrom.value = ""
	dateTo.value = ""
	cashierFilter.value = ""
	filterOpen.value = false
	clearSearchTimer()
	loadShifts()
}

async function loadShifts() {
	const outlet = activeOutlet.value
	if (!outlet) {
		listSeq += 1
		shifts.value = []
		loading.value = false
		return
	}
	const seq = ++listSeq
	loading.value = true
	if (notice.type === "error") {
		clearNotice()
	}
	try {
		const args = { outlet }
		if (statusFilter.value) {
			args.status = statusFilter.value
		}
		if (dateFrom.value) {
			args.date_from = dateFrom.value
		}
		if (dateTo.value) {
			args.date_to = dateTo.value
		}
		if (cashierFilter.value.trim()) {
			args.cashier = cashierFilter.value.trim()
		}
		const rows = await callMethod("ropi_pos_2.api.shifts.list_shifts", args)
		if (seq !== listSeq || activeOutlet.value !== outlet) {
			return
		}
		shifts.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== listSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("shifts.listLoadFailed"))
	} finally {
		if (seq === listSeq) {
			loading.value = false
		}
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
	detailPrintError.value = ""
	detailLoading.value = true
	try {
		const result = await callMethod("ropi_pos_2.api.shifts.get_shift_detail", {
			outlet,
			shift: row.name,
		})
		if (seq !== detailSeq || activeOutlet.value !== outlet) {
			return
		}
		detailData.value = result
	} catch (error) {
		if (seq !== detailSeq || activeOutlet.value !== outlet) {
			return
		}
		detailError.value = error?.message || t("shifts.detailLoadFailed")
	} finally {
		if (seq === detailSeq) {
			detailLoading.value = false
		}
	}
}

function closeDetailDialog() {
	detailSeq += 1
	detailPrintSeq += 1
	detailTarget.value = null
	detailData.value = null
	detailError.value = ""
	detailPrintError.value = ""
	detailLoading.value = false
	detailPrinting.value = false
}

async function printDetail() {
	if (!detailData.value || detailPrinting.value) {
		return
	}
	const seq = ++detailPrintSeq
	const outlet = activeOutlet.value
	detailPrinting.value = true
	detailPrintError.value = ""
	try {
		await printShiftClosing(
			detailData.value,
			detailData.value.outlet_info || auth.activeOutlet,
		)
	} catch (error) {
		if (seq !== detailPrintSeq || activeOutlet.value !== outlet) {
			return
		}
		detailPrintError.value = error?.message || t("shifts.printFailed")
	} finally {
		if (seq === detailPrintSeq) {
			detailPrinting.value = false
		}
	}
}

async function printRowRecap(row) {
	const outlet = activeOutlet.value
	if (!outlet || !row?.name || printingShiftName.value) {
		return
	}
	const seq = ++printSeq
	printingShiftName.value = row.name
	clearNotice()
	try {
		const detail = await callMethod("ropi_pos_2.api.shifts.get_shift_detail", {
			outlet,
			shift: row.name,
		})
		if (seq !== printSeq || activeOutlet.value !== outlet) {
			return
		}
		await printShiftClosing(detail, detail.outlet_info || auth.activeOutlet)
	} catch (error) {
		if (seq !== printSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("shifts.printFailed"))
	} finally {
		if (seq === printSeq) {
			printingShiftName.value = ""
		}
	}
}

function openForceClose(row) {
	forceCloseShift.value = row
	forceCloseOpen.value = true
}

function handleForceCloseCompleted(result) {
	setNotice(
		"success",
		t("shifts.forceCloseSuccess", {
			name: result?.name || forceCloseShift.value?.name || "",
			cashier: result?.cashier_name || result?.cashier || "",
		}),
	)
	loadShifts()
}

function formatSignedRupiah(value) {
	const rounded = Math.round(Number(value) || 0)
	return rounded > 0 ? `+${formatRupiah(rounded)}` : formatRupiah(rounded)
}

function diffToneClass(value) {
	const rounded = Math.round(Number(value) || 0)
	if (rounded > 0) {
		return "diff-positive"
	}
	return rounded < 0 ? "diff-negative" : "diff-zero"
}

function orderStatusLabel(status) {
	if (status === "Voided") {
		return t("customers.orderStatusVoided")
	}
	if (status === "Returned") {
		return t("customers.orderStatusReturned")
	}
	return t("customers.orderStatusPaid")
}

function orderStatusTone(status) {
	if (status === "Voided") {
		return "danger"
	}
	if (status === "Returned") {
		return "warning"
	}
	return "success"
}

watch(
	activeOutlet,
	() => {
		clearSearchTimer()
		printSeq += 1
		printingShiftName.value = ""
		shifts.value = []
		closeDetailDialog()
		forceCloseOpen.value = false
		forceCloseShift.value = null
		clearNotice()
		loadShifts()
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
.detail-stack {
	display: flex;
	flex-direction: column;
	gap: 12px;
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
.row-actions {
	display: inline-flex;
	align-items: center;
	justify-content: flex-end;
	flex-wrap: wrap;
	gap: 6px;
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
.orders-section {
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	padding: 12px 14px;
}
.section-heading {
	margin: 0 0 8px;
	font-size: 12.5px;
	font-weight: 700;
	letter-spacing: 0.02em;
	color: var(--v2-muted, #64748b);
	text-transform: uppercase;
}
.muted-note {
	margin: 0;
	padding: 12px 0;
	text-align: center;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.diff-value {
	font-weight: 600;
}
.diff-zero {
	color: #15803d;
}
.diff-positive {
	color: var(--primary-dark, #005ba6);
}
.diff-negative {
	color: #b91c1c;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.action-btn,
	.control-btn,
	.field-control {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
</style>
