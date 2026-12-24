<template>
	<SlideOverDrawer
		v-if="entry"
		data-history-detail-drawer
		size="medium"
		:title="t('dailyStock.detailHeading')"
		@close="emit('close')"
	>
		<div class="info-card">
			<div class="info-row">
				<span class="info-label">{{ t("dailyStock.detailMetaType") }}</span>
				<StatusBadge :label="typeLabel" :tone="typeTone" />
			</div>
			<div class="info-row">
				<span class="info-label">{{ t("dailyStock.detailMetaTime") }}</span>
				<span class="info-val tabular-nums">
					{{ formatDateTime(entry.posting_datetime) || "-" }}
				</span>
			</div>
			<div class="info-row">
				<span class="info-label">{{ t("dailyStock.detailMetaUser") }}</span>
				<span class="info-val">{{ entry.created_by_name || entry.created_by || "-" }}</span>
			</div>
			<div class="info-row">
				<span class="info-label">{{ t("dailyStock.detailMetaSummary") }}</span>
				<span class="info-val tabular-nums">{{ summaryText }}</span>
			</div>
			<div v-if="entry.notes" class="info-row">
				<span class="info-label">{{ t("dailyStock.detailMetaNotes") }}</span>
				<span class="info-val info-notes">{{ entry.notes }}</span>
			</div>
			<div v-if="entry.entry_no" class="info-row">
				<span class="info-label">{{ t("dailyStock.detailMetaRef") }}</span>
				<span class="info-val info-ref tabular-nums">{{ entry.entry_no }}</span>
			</div>
		</div>

		<div class="items-section">
			<h3 class="section-label">
				{{ t("dailyStock.detailItemsHeading", { count: items.length }) }}
			</h3>
			<ul class="item-card-list">
				<li
					v-for="(line, idx) in items"
					:key="`${entry.name}-${line.product}-${idx}`"
					class="item-card"
					:data-history-item="line.product"
				>
					<div class="item-card-left">
						<strong class="item-name">{{ line.product_name }}</strong>
						<span class="item-flow tabular-nums">
							{{ t("dailyStock.detailStockFlow", { before: formatQuantity(line.stock_before) }) }}
							<strong class="item-after">
								{{ formatQuantityWithUnit(line.stock_after, line.unit_name) }}
							</strong>
						</span>
					</div>
					<span
						class="item-delta tabular-nums"
						:class="Number(line.qty) >= 0 ? 'is-pos' : 'is-neg'"
					>
						{{ formatSignedQuantityWithUnit(line.qty, line.unit_name) }}
					</span>
				</li>
			</ul>
		</div>
	</SlideOverDrawer>
</template>

<script setup>
import { computed } from "vue"
import SlideOverDrawer from "@/components/ui/SlideOverDrawer.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { formatDateTime, t } from "@/utils/i18n"
import {
	formatQuantity,
	formatQuantityWithUnit,
	formatSignedQuantityWithUnit,
} from "@/utils/inventoryHelpers"

const props = defineProps({
	entry: { type: Object, default: null },
	qtySummary: { type: String, default: "" },
})

const emit = defineEmits(["close"])

const items = computed(() => (Array.isArray(props.entry?.items) ? props.entry.items : []))

const typeLabel = computed(() =>
	props.entry?.entry_type === "Stock In"
		? t("dailyStock.badgeStockIn")
		: t("dailyStock.badgeAdjustment"),
)

const typeTone = computed(() => (props.entry?.entry_type === "Stock In" ? "success" : "info"))

const summaryText = computed(() => {
	const countPart = t("dailyStock.historyItemCount", { count: items.value.length })
	return props.qtySummary ? `${countPart} · ${props.qtySummary}` : countPart
})
</script>

<style scoped>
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
	align-items: flex-start;
	justify-content: space-between;
	gap: 14px;
	font-size: 13.5px;
	line-height: 1.4;
}
.info-label {
	color: #64748b;
	font-weight: 500;
	flex-shrink: 0;
}
.info-val {
	color: #0f172a;
	font-weight: 600;
	text-align: right;
	min-width: 0;
	word-break: break-word;
}
.info-notes {
	font-weight: 500;
	color: #334155;
}
.info-ref {
	font-size: 12.5px;
	color: #64748b;
	font-weight: 500;
}
.items-section {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.section-label {
	margin: 0;
	font-size: 12.5px;
	font-weight: 700;
	text-transform: uppercase;
	letter-spacing: 0.04em;
	color: #64748b;
}
.item-card-list {
	list-style: none;
	margin: 0;
	padding: 0;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.item-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 12px 14px;
	border-radius: 12px;
	border: 1px solid #e2e8f0;
	background: #ffffff;
}
.item-card-left {
	display: flex;
	flex-direction: column;
	gap: 3px;
	min-width: 0;
	flex: 1 1 auto;
}
.item-name {
	font-size: 14px;
	font-weight: 700;
	color: #0f172a;
	line-height: 1.3;
}
.item-flow {
	font-size: 12.5px;
	color: #64748b;
	line-height: 1.35;
}
.item-after {
	color: #0f172a;
	font-weight: 600;
}
.item-delta {
	flex-shrink: 0;
	padding: 4px 10px;
	border-radius: 8px;
	font-size: 13.5px;
	font-weight: 700;
	white-space: nowrap;
}
.item-delta.is-pos {
	background: #f0fdf4;
	color: #15803d;
}
.item-delta.is-neg {
	background: #fef2f2;
	color: #b91c1c;
}
</style>
