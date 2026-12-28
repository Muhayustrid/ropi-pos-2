<template>
	<div class="shift-summary">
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
