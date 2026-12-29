<template>
	<div v-if="compact" class="shift-summary shift-summary-compact" data-shift-summary-compact>
		<div class="compact-strip" :class="{ 'is-two-col': isBlindClosing }">
			<div class="compact-stat">
				<span class="compact-stat-label">{{ t("shifts.summaryStripOrders") }}</span>
				<strong class="compact-stat-value tabular-nums">
					{{ Number(shift.total_orders || 0) }}
				</strong>
			</div>
			<div class="compact-stat">
				<span class="compact-stat-label">{{ t("shifts.summaryStripSales") }}</span>
				<strong class="compact-stat-value tabular-nums">
					{{ formatRupiah(shift.total_net_sales) }}
				</strong>
			</div>
			<div v-if="!isBlindClosing" class="compact-stat is-primary" data-expected-cash-box>
				<span class="compact-stat-label">{{ t("shifts.summaryStripCash") }}</span>
				<strong class="compact-stat-value tabular-nums">
					{{ formatRupiah(shift.expected_cash) }}
				</strong>
			</div>
		</div>

		<div v-if="isBlindClosing" class="compact-blind-note" data-blind-closing-box>
			<span class="ms" aria-hidden="true">visibility_off</span>
			<span>{{ t("shifts.blindClosingHint") }}</span>
		</div>

		<div v-if="payments.length" class="compact-list" data-compact-payments>
			<div
				v-for="(row, index) in payments"
				:key="`${row.payment_method || row.payment_category}-${index}`"
				class="compact-row"
			>
				<span class="compact-row-label">
					{{ row.payment_method_name || row.payment_category || "-" }}
					<small class="count-chip tabular-nums">
						{{ t("shifts.paymentCount", { count: Number(row.order_count || 0) }) }}
					</small>
				</span>
				<strong class="tabular-nums">{{ formatRupiah(row.total_amount) }}</strong>
			</div>
		</div>
		<p v-else class="muted-note">{{ t("shifts.noPayments") }}</p>

		<div v-if="compactAdjustments.length" class="compact-adjustments" data-compact-adjustments>
			<div
				v-for="adj in compactAdjustments"
				:key="adj.key"
				class="compact-row is-subtle"
				:data-shift-cash-expenses-row="adj.isCashExpense ? '' : undefined"
			>
				<span>{{ adj.label }}</span>
				<span class="tabular-nums">{{ adj.amount }}</span>
			</div>
		</div>

		<div v-if="showClosingResult" class="compact-closing-result">
			<div class="compact-row">
				<span>{{ t("shifts.closingCashShort") }}</span>
				<strong class="tabular-nums">{{ formatRupiah(shift.closing_cash) }}</strong>
			</div>
			<div class="compact-row is-strong">
				<span>{{ t("shifts.cashDiffLabel") }}</span>
				<strong class="tabular-nums" :class="diffToneClass(shift.cash_difference)">
					{{ formatSignedRupiah(shift.cash_difference) }}
				</strong>
			</div>
			<p v-if="shift.closing_notes" class="compact-notes-line">
				{{ shift.closing_notes }}
			</p>
		</div>
	</div>

	<div v-else class="shift-summary">
		<dl class="shift-meta-grid">
			<div class="shift-meta-item">
				<dt>{{ t("shifts.cashierLabel") }}</dt>
				<dd>{{ shift.cashier_name || shift.cashier || "-" }}</dd>
			</div>
			<div class="shift-meta-item">
				<dt>{{ t("shifts.labelColumn") }}</dt>
				<dd>{{ shift.shift_label || shift.shift_slot || "-" }}</dd>
			</div>
			<div v-if="shift.shift_slot && shift.shift_slot !== shift.shift_label" class="shift-meta-item">
				<dt>{{ t("shifts.slotLabel") }}</dt>
				<dd>{{ shift.shift_slot }}</dd>
			</div>
			<div class="shift-meta-item">
				<dt>{{ t("shifts.openedAtLabel") }}</dt>
				<dd class="tabular-nums">{{ formatDateTime(shift.opened_at) || "-" }}</dd>
			</div>
			<div v-if="shift.closed_at" class="shift-meta-item">
				<dt>{{ t("shifts.closedAtLabel") }}</dt>
				<dd class="tabular-nums">{{ formatDateTime(shift.closed_at) }}</dd>
			</div>
			<div v-if="showClosedBy" class="shift-meta-item">
				<dt>{{ t("shifts.closedByLabel") }}</dt>
				<dd>{{ shift.closed_by_name || shift.closed_by }}</dd>
			</div>
			<div class="shift-meta-item">
				<dt>{{ t("shifts.openingCashShort") }}</dt>
				<dd class="tabular-nums">{{ formatRupiah(shift.opening_cash) }}</dd>
			</div>
		</dl>

		<div class="summary-section">
			<h3 class="section-heading">{{ t("shifts.paymentsHeading") }}</h3>
			<p v-if="!payments.length" class="muted-note">
				{{ t("shifts.noPayments") }}
			</p>
			<div v-else class="summary-rows">
				<div
					v-for="(row, index) in payments"
					:key="`${row.payment_method || row.payment_category}-${index}`"
					class="summary-row"
				>
					<span>
						{{ row.payment_method_name || row.payment_category || "-" }}
						<small class="count-chip tabular-nums">
							{{ t("shifts.paymentCount", { count: Number(row.order_count || 0) }) }}
						</small>
					</span>
					<strong class="tabular-nums">{{ formatRupiah(row.total_amount) }}</strong>
				</div>
			</div>
		</div>

		<div class="summary-section">
			<h3 class="section-heading">{{ t("shifts.salesSummaryHeading") }}</h3>
			<div class="summary-rows">
				<div class="summary-row">
					<span>{{ t("shifts.totalOrders") }}</span>
					<span class="tabular-nums">{{ Number(shift.total_orders || 0) }}</span>
				</div>
				<div class="summary-row">
					<span>{{ t("shifts.grossSales") }}</span>
					<span class="tabular-nums">{{ formatRupiah(shift.total_gross_sales) }}</span>
				</div>
				<div class="summary-row">
					<span>{{ t("shifts.discounts") }}</span>
					<span class="tabular-nums">{{ formatRupiah(shift.total_discounts) }}</span>
				</div>
				<div class="summary-row">
					<span>{{ t("shifts.voids") }}</span>
					<span class="tabular-nums">{{ formatRupiah(shift.total_voids) }}</span>
				</div>
				<div class="summary-row">
					<span>{{ t("shifts.returns") }}</span>
					<span class="tabular-nums">{{ formatRupiah(shift.total_returns) }}</span>
				</div>
				<div v-if="Number(shift.total_cash_expenses || 0) > 0" class="summary-row" data-shift-cash-expenses-row>
					<span>{{ t("shifts.cashExpensesLabel") }}</span>
					<span class="tabular-nums">-{{ formatRupiah(shift.total_cash_expenses) }}</span>
				</div>
				<div class="summary-row summary-row-strong">
					<span>{{ t("shifts.netSales") }}</span>
					<strong class="tabular-nums">{{ formatRupiah(shift.total_net_sales) }}</strong>
				</div>
			</div>
		</div>

		<div v-if="isBlindClosing" class="blind-closing-box" data-blind-closing-box>
			<span class="ms" aria-hidden="true">visibility_off</span>
			<div>
				<strong>{{ t("shifts.blindClosingBadge") }}</strong>
				<p>{{ t("shifts.blindClosingHint") }}</p>
			</div>
		</div>
		<div v-else class="expected-cash-box" data-expected-cash-box>
			<span>{{ t("shifts.expectedCash") }}</span>
			<strong class="tabular-nums">{{ formatRupiah(shift.expected_cash) }}</strong>
		</div>

		<div v-if="showClosingResult" class="summary-rows">
			<div class="summary-row">
				<span>{{ t("shifts.closingCashShort") }}</span>
				<strong class="tabular-nums">{{ formatRupiah(shift.closing_cash) }}</strong>
			</div>
			<div class="summary-row summary-row-strong">
				<span>{{ t("shifts.cashDiffLabel") }}</span>
				<strong class="tabular-nums" :class="diffToneClass(shift.cash_difference)">
					{{ formatSignedRupiah(shift.cash_difference) }}
				</strong>
			</div>
			<p v-if="shift.closing_notes" class="closing-notes-box">
				{{ shift.closing_notes }}
			</p>
		</div>
	</div>
</template>

<script setup>
import { computed } from "vue"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"

const props = defineProps({
	shift: { type: Object, required: true },
	showClosingResult: { type: Boolean, default: false },
	compact: { type: Boolean, default: false },
})

const payments = computed(() =>
	Array.isArray(props.shift.payments) ? props.shift.payments : [],
)
const isBlindClosing = computed(
	() => Boolean(props.shift.blind_closing) && !props.showClosingResult,
)
const showClosedBy = computed(
	() => props.shift.closed_by && props.shift.closed_by !== props.shift.cashier,
)
const compactAdjustments = computed(() => {
	const items = []
	if (Number(props.shift.total_discounts || 0) > 0) {
		items.push({
			key: "discounts",
			label: t("shifts.discounts"),
			amount: `-${formatRupiah(props.shift.total_discounts)}`,
		})
	}
	if (Number(props.shift.total_voids || 0) > 0) {
		items.push({
			key: "voids",
			label: t("shifts.voids"),
			amount: formatRupiah(props.shift.total_voids),
		})
	}
	if (Number(props.shift.total_returns || 0) > 0) {
		items.push({
			key: "returns",
			label: t("shifts.returns"),
			amount: `-${formatRupiah(props.shift.total_returns)}`,
		})
	}
	if (Number(props.shift.total_cash_expenses || 0) > 0) {
		items.push({
			key: "cash_expenses",
			label: t("shifts.cashExpensesLabel"),
			amount: `-${formatRupiah(props.shift.total_cash_expenses)}`,
			isCashExpense: true,
		})
	}
	return items
})

function formatSignedRupiah(value) {
	const rounded = Math.round(Number(value) || 0)
	if (rounded > 0) {
		return `+${formatRupiah(rounded)}`
	}
	return formatRupiah(rounded)
}

function diffToneClass(value) {
	const rounded = Math.round(Number(value) || 0)
	if (rounded > 0) {
		return "diff-positive"
	}
	if (rounded < 0) {
		return "diff-negative"
	}
	return "diff-zero"
}
</script>

<style scoped>
.shift-summary {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.shift-summary-compact {
	gap: 12px;
}
.compact-strip {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 12px;
	padding-bottom: 12px;
	border-bottom: 1px solid var(--v2-border, #e2e8f0);
}
.compact-strip.is-two-col {
	grid-template-columns: repeat(2, minmax(0, 1fr));
}
.compact-stat {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.compact-stat-label {
	font-size: 12px;
	font-weight: 500;
	color: var(--v2-muted, #64748b);
}
.compact-stat-value {
	font-size: 16px;
	font-weight: 700;
	letter-spacing: -0.015em;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.compact-stat.is-primary .compact-stat-value {
	color: var(--primary-dark, #005ba6);
}
.compact-blind-note {
	display: flex;
	align-items: flex-start;
	gap: 8px;
	font-size: 12.5px;
	line-height: 1.45;
	color: #475569;
}
.compact-blind-note .ms {
	font-size: 18px;
	color: var(--v2-muted, #64748b);
	flex-shrink: 0;
}
.compact-list,
.compact-adjustments,
.compact-closing-result {
	display: flex;
	flex-direction: column;
}
.compact-adjustments,
.compact-closing-result {
	padding-top: 8px;
	border-top: 1px solid #f1f5f9;
}
.compact-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 12px;
	padding: 5px 0;
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.compact-row + .compact-row {
	border-top: 1px solid #f8fafc;
}
.compact-row-label {
	min-width: 0;
	overflow-wrap: anywhere;
}
.compact-row.is-subtle {
	font-size: 12.5px;
	color: #475569;
}
.compact-row.is-strong {
	font-weight: 700;
}
.compact-notes-line {
	margin: 6px 0 0;
	font-size: 12.5px;
	line-height: 1.45;
	color: #475569;
	white-space: pre-wrap;
}
.shift-meta-grid {
	display: grid;
	grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
	gap: 10px 14px;
	margin: 0;
	padding: 12px 14px;
	border-radius: 12px;
	background: var(--v2-bg, #f7f9fc);
	border: 1px solid var(--v2-border, #e8eef6);
}
.shift-meta-item dt {
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
	margin-bottom: 2px;
}
.shift-meta-item dd {
	margin: 0;
	font-size: 13.5px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.summary-section {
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
.summary-rows {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.summary-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.summary-row-strong {
	padding-top: 6px;
	margin-top: 2px;
	border-top: 1px dashed var(--v2-border, #e8eef6);
	font-weight: 700;
}
.count-chip {
	margin-left: 6px;
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
}
.expected-cash-box {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 12px 14px;
	border-radius: 12px;
	background: var(--primary-light, #eaf2fb);
	border: 1px solid #bfdaf5;
	color: var(--primary-dark, #005ba6);
	font-size: 14px;
	font-weight: 700;
}
.blind-closing-box {
	display: flex;
	align-items: flex-start;
	gap: 10px;
	padding: 12px 14px;
	border-radius: 12px;
	background: #f8fafc;
	border: 1px solid var(--v2-border, #e2e8f0);
	color: var(--v2-ink, #0f172a);
}
.blind-closing-box strong {
	display: block;
	font-size: 13.5px;
}
.blind-closing-box p {
	margin: 2px 0 0;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.closing-notes-box {
	margin: 4px 0 0;
	padding: 10px 12px;
	border-radius: 10px;
	background: var(--v2-bg, #f7f9fc);
	border: 1px solid var(--v2-border, #e8eef6);
	font-size: 13px;
	color: var(--v2-ink, #0f172a);
	white-space: pre-wrap;
}
.muted-note {
	margin: 0;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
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
</style>
