<template>
	<div class="history-panel">
		<PeriodBar
			v-model:preset="preset"
			v-model:date-from="dateFrom"
			v-model:date-to="dateTo"
			:aria-label="t('dailyStock.tabHistory')"
			@change="loadHistory"
		/>

		<div class="panel-card history-card">
			<div class="history-toolbar">
				<div class="search-wrap">
					<span class="ms search-ico" aria-hidden="true">search</span>
					<input
						v-model="search"
						type="search"
						enterkeyhint="search"
						class="form-input search-input"
						data-history-search
						:placeholder="t('dailyStock.historySearchPlaceholder')"
						@keyup.enter="loadHistory"
					/>
				</div>
				<button
					type="button"
					class="btn btn-secondary btn-icon control-btn"
					data-history-refresh
					:aria-label="t('common.refresh')"
					:disabled="loading"
					@click="loadHistory"
				>
					<span class="ms" aria-hidden="true">refresh</span>
				</button>
			</div>

			<div
				v-if="!loading && entries.length > 0"
				class="history-summary-bar"
				data-history-summary
			>
				<span class="summary-item tabular-nums" data-history-stat-count>
					{{ t("dailyStock.statEntriesValue", { count: formatQuantity(summary.entryCount) }) }}
				</span>
				<span class="summary-sep" aria-hidden="true">·</span>
				<span class="summary-item is-pos tabular-nums" data-history-stat-qty>
					+{{ formatQuantity(summary.totalInQty) }}
				</span>
				<span class="summary-sep" aria-hidden="true">·</span>
				<span class="summary-muted tabular-nums">
					{{ t("dailyStock.statEntriesSub", { items: formatQuantity(summary.itemLines) }) }}
				</span>
			</div>

			<p v-if="loading" class="loading-box">{{ t("common.loading") }}</p>

			<EmptyState
				v-else-if="entries.length === 0"
				icon="history"
				:title="t('dailyStock.historyEmptyTitle')"
				:message="t('dailyStock.historyEmptyBody')"
			/>

			<ul v-else class="history-list">
				<li v-for="entry in entries" :key="entry.name" class="history-list-item">
					<button
						type="button"
						class="history-row"
						:data-history-entry="entry.name"
						@click="selectedEntry = entry"
					>
						<span class="history-row-main">
							<span class="history-products-line">
								<strong class="history-products-text">
									{{ formatEntryProducts(entry).primary }}
								</strong>
								<span
									v-if="formatEntryProducts(entry).moreCount > 0"
									class="more-chip tabular-nums"
								>
									{{
										t("dailyStock.historyMoreProducts", {
											count: formatEntryProducts(entry).moreCount,
										})
									}}
								</span>
							</span>
							<span class="history-meta-line">
								<span class="tabular-nums">{{ formatDateTime(entry.posting_datetime) || "-" }}</span>
								<span aria-hidden="true">·</span>
								<span>{{ entry.created_by_name || entry.created_by || "-" }}</span>
								<StatusBadge
									:label="
										entry.entry_type === 'Stock In'
											? t('dailyStock.badgeStockIn')
											: t('dailyStock.badgeAdjustment')
									"
									:tone="entry.entry_type === 'Stock In' ? 'success' : 'info'"
								/>
							</span>
							<span v-if="entry.notes" class="history-note">{{ entry.notes }}</span>
						</span>

						<span class="history-row-right">
							<strong
								class="history-qty-val tabular-nums"
								:class="formatEntryQtySummary(entry).tone"
							>
								{{ formatEntryQtySummary(entry).text }}
							</strong>
							<span class="history-qty-sub tabular-nums">
								{{
									t("dailyStock.historyItemCount", {
										count: entry.item_count || (entry.items?.length ?? 0),
									})
								}}
							</span>
						</span>
						<span class="history-chevron ms" aria-hidden="true">chevron_right</span>
					</button>
				</li>
			</ul>
		</div>

		<DailyStockHistoryDrawer
			:entry="selectedEntry"
			:qty-summary="selectedEntry ? formatEntryQtySummary(selectedEntry).text : ''"
			@close="selectedEntry = null"
		/>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import DailyStockHistoryDrawer from "@/components/inventory/DailyStockHistoryDrawer.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import PeriodBar from "@/components/ui/PeriodBar.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { formatDateTime, t } from "@/utils/i18n"
import {
	formatQuantity,
	formatSignedQuantity,
	toFiniteNumber,
} from "@/utils/inventoryHelpers"
import { resolvePresetRange } from "@/utils/periodPresets"
import { todayIsoDate } from "@/utils/purchasingHelpers"

const DEFAULT_PRESET = "7d"

const props = defineProps({
	outlet: { type: String, required: true },
	refreshKey: { type: Number, default: 0 },
})

const emit = defineEmits(["error"])

const initialRange = resolvePresetRange(DEFAULT_PRESET)
const entries = ref([])
const loading = ref(false)
const search = ref("")
const preset = ref(DEFAULT_PRESET)
const dateFrom = ref(initialRange.dateFrom)
const dateTo = ref(initialRange.dateTo)
const selectedEntry = ref(null)

let historySeq = 0
let searchTimer = null

const summary = computed(() => {
	let itemLines = 0
	let totalInQty = 0
	for (const entry of entries.value) {
		const lines = Array.isArray(entry.items) ? entry.items : []
		itemLines += lines.length || Number(entry.item_count || 0)
		for (const line of lines) {
			const qty = toFiniteNumber(line?.qty, 0)
			if (qty > 0) totalInQty += qty
		}
	}
	return {
		entryCount: entries.value.length,
		itemLines,
		totalInQty: roundQty(totalInQty),
	}
})

async function loadHistory() {
	if (!props.outlet) {
		entries.value = []
		return
	}
	const seq = ++historySeq
	loading.value = true
	selectedEntry.value = null
	try {
		const res = await callMethod("ropi_pos_2.api.inventory.get_daily_stock_history", {
			outlet: props.outlet,
			date_from: dateFrom.value || undefined,
			date_to: dateTo.value || undefined,
			search: search.value.trim() || undefined,
			limit: 50,
		})
		if (seq !== historySeq) return
		entries.value = Array.isArray(res?.items) ? res.items : []
	} catch (error) {
		if (seq !== historySeq) return
		emit("error", error?.message || t("dailyStock.historyLoadError"))
	} finally {
		if (seq === historySeq) {
			loading.value = false
		}
	}
}

function formatEntryProducts(entry) {
	const lines = Array.isArray(entry?.items) ? entry.items : []
	const names = lines.map((line) => line?.product_name || line?.product).filter(Boolean)
	return {
		primary: names.slice(0, 2).join(", ") || "-",
		moreCount: Math.max(0, names.length - 2),
	}
}

function formatEntryQtySummary(entry) {
	const lines = Array.isArray(entry?.items) ? entry.items : []
	const net = roundQty(lines.reduce((sum, line) => sum + toFiniteNumber(line?.qty, 0), 0))
	const units = [...new Set(lines.map((line) => String(line?.unit_name || "").trim()).filter(Boolean))]
	const unitSuffix = units.length === 1 ? ` ${units[0]}` : ""
	const text =
		net === 0
			? `${formatQuantity(0)}${unitSuffix}`
			: `${formatSignedQuantity(net)}${unitSuffix}`
	return {
		text,
		tone: net > 0 ? "is-pos" : net < 0 ? "is-neg" : "",
	}
}

function roundQty(value) {
	return Math.round(Number(value) * 1000) / 1000
}

watch(search, () => {
	clearTimeout(searchTimer)
	searchTimer = setTimeout(() => {
		loadHistory()
	}, 250)
})

watch(
	() => props.refreshKey,
	(nextVal, prevVal) => {
		if (nextVal === prevVal) return
		// Ensure a newly saved entry is visible even if the user previously picked a past range.
		if (dateTo.value && dateTo.value < todayIsoDate()) {
			const range = resolvePresetRange(DEFAULT_PRESET)
			preset.value = DEFAULT_PRESET
			dateFrom.value = range.dateFrom
			dateTo.value = range.dateTo
		}
		loadHistory()
	},
)

watch(
	() => props.outlet,
	() => {
		search.value = ""
		const range = resolvePresetRange(DEFAULT_PRESET)
		preset.value = DEFAULT_PRESET
		dateFrom.value = range.dateFrom
		dateTo.value = range.dateTo
		entries.value = []
		selectedEntry.value = null
		loadHistory()
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	clearTimeout(searchTimer)
})
</script>

<style scoped>
.history-panel {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	overflow: hidden;
}
.history-toolbar {
	display: flex;
	align-items: center;
	gap: 8px;
	padding: 12px 16px;
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	background: #f8fafc;
}
.search-wrap {
	position: relative;
	flex: 1 1 auto;
	max-width: 400px;
	min-width: 0;
}
.search-ico {
	position: absolute;
	left: 11px;
	top: 50%;
	transform: translateY(-50%);
	font-size: 18px;
	color: #94a3b8;
	pointer-events: none;
}
.search-input {
	width: 100%;
	height: 40px;
	min-height: 40px;
	padding: 0 12px 0 36px;
	font-size: 14px;
}
.control-btn {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	width: 40px;
	height: 40px;
	min-width: 40px;
	min-height: 40px;
	padding: 0;
	flex-shrink: 0;
}
.history-summary-bar {
	display: flex;
	align-items: center;
	flex-wrap: wrap;
	gap: 8px;
	padding: 10px 16px;
	border-bottom: 1px solid #f1f5f9;
	background: #ffffff;
	font-size: 13px;
}
.summary-item {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.summary-item.is-pos {
	color: #15803d;
}
.summary-sep,
.summary-muted {
	color: var(--v2-muted, #64748b);
}
.loading-box {
	margin: 0;
	padding: 28px 16px;
	text-align: center;
	font-size: 13.5px;
	color: var(--v2-muted, #64748b);
}
.history-list {
	list-style: none;
	margin: 0;
	padding: 0;
}
.history-list-item {
	border-bottom: 1px solid #f1f5f9;
}
.history-list-item:last-child {
	border-bottom: 0;
}
.history-row {
	width: 100%;
	padding: 14px 16px;
	border: 0;
	background: transparent;
	font: inherit;
	color: inherit;
	text-align: left;
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 12px;
	cursor: pointer;
	transition: background-color 120ms ease-out;
}
.history-row:active {
	background: #f1f5f9;
}
.history-row-main {
	display: flex;
	flex-direction: column;
	gap: 4px;
	min-width: 0;
	flex: 1 1 auto;
}
.history-products-line {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
	min-width: 0;
}
.history-products-text {
	font-size: 14px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	line-height: 1.35;
	overflow-wrap: anywhere;
}
.more-chip {
	display: inline-flex;
	align-items: center;
	padding: 1px 7px;
	border-radius: 999px;
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
	font-size: 11.5px;
	font-weight: 600;
	white-space: nowrap;
	flex-shrink: 0;
}
.history-meta-line {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.history-note {
	font-size: 12.5px;
	color: #475569;
	overflow-wrap: anywhere;
	display: -webkit-box;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
}
.history-row-right {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
	flex-shrink: 0;
}
.history-qty-val {
	font-size: 14px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	white-space: nowrap;
}
.history-qty-val.is-pos {
	color: #15803d;
}
.history-qty-val.is-neg {
	color: #b91c1c;
}
.history-qty-sub {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
	white-space: nowrap;
}
.history-chevron {
	font-size: 18px;
	color: #94a3b8;
	flex-shrink: 0;
	margin-top: 2px;
}

@media (hover: hover) and (pointer: fine) {
	.history-row:hover {
		background: #f8fafc;
	}
}

@media (max-width: 767px) {
	.history-toolbar {
		padding: 12px;
	}
	.search-wrap {
		max-width: none;
	}
	.search-input,
	.control-btn {
		height: 44px;
		min-height: 44px;
	}
	.control-btn {
		width: 44px;
		min-width: 44px;
	}
	.history-summary-bar,
	.history-row {
		padding-left: 12px;
		padding-right: 12px;
	}
}
</style>
