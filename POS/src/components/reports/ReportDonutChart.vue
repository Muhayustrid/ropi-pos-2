<template>
	<div class="report-donut-card">
		<div class="rd-head">
			<h2 class="rd-title">{{ title }}</h2>
			<span v-if="badge" class="rd-badge tabular-nums" :class="`tone-${badgeTone}`">{{ badge }}</span>
		</div>

		<EmptyState
			v-if="!slices.length"
			icon="payments"
			:title="emptyTitle"
			:message="emptyMessage"
		/>

		<div v-else class="rd-body" :class="{ 'is-ring-only': !showLegend }">
			<div class="rd-ring-wrap" :style="{ width: `${ringSize}px`, height: `${ringSize}px` }">
				<svg
					class="rd-svg"
					viewBox="0 0 200 200"
					role="img"
					:aria-label="title"
					data-report-donut-chart
				>
					<circle
						cx="100"
						cy="100"
						:r="RADIUS"
						fill="none"
						stroke="#f1f5f9"
						:stroke-width="STROKE"
					/>
					<circle
						v-for="slice in slices"
						:key="slice.key"
						cx="100"
						cy="100"
						:r="RADIUS"
						fill="none"
						:stroke="slice.color"
						:stroke-width="STROKE"
						:stroke-dasharray="`${slice.dash} ${CIRCUMFERENCE}`"
						:stroke-dashoffset="slice.offset"
						transform="rotate(-90 100 100)"
					>
						<title>{{ slice.label }}: {{ formatSliceValue(slice.value) }} ({{ slice.pct }}%)</title>
					</circle>
				</svg>
			</div>

			<ul v-if="showLegend" class="rd-legend">
				<li v-for="slice in slices" :key="slice.key" class="rd-legend-row">
					<span class="rd-legend-left">
						<span class="rd-dot" :style="{ background: slice.color }" aria-hidden="true" />
						<span class="rd-label">{{ slice.label }}</span>
					</span>
					<strong class="rd-val tabular-nums">{{ formatSliceValue(slice.value) }}</strong>
				</li>
			</ul>
		</div>
	</div>
</template>

<script setup>
import { computed } from "vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import { formatRupiah } from "@/utils/i18n"

const PALETTE = ["#0070cc", "#059669", "#f59e0b", "#6366f1", "#ef4444", "#06b6d4", "#8b5cf6"]
const RADIUS = 72
const STROKE = 28
const CIRCUMFERENCE = 2 * Math.PI * RADIUS

const props = defineProps({
	title: { type: String, required: true },
	badge: { type: String, default: "" },
	badgeTone: { type: String, default: "slate" }, // "slate" | "blue"
	items: { type: Array, default: () => [] },
	showLegend: { type: Boolean, default: true },
	valueFormat: { type: String, default: "currency" }, // "currency" | "count"
	countSuffix: { type: String, default: "barang" },
	ringSize: { type: Number, default: 184 },
	emptyTitle: { type: String, default: "Belum ada data" },
	emptyMessage: { type: String, default: "Rincian akan tampil saat ada transaksi pada periode terpilih." },
})

function formatSliceValue(value) {
	if (props.valueFormat === "count") {
		const num = Math.round(Number(value) || 0).toLocaleString("id-ID")
		return props.countSuffix ? `${num} ${props.countSuffix}` : num
	}
	return formatRupiah(value)
}

const slices = computed(() => {
	const positive = (props.items || [])
		.map((item, idx) => ({
			key: item.key || `${item.label}-${idx}`,
			label: item.label || "-",
			value: Math.max(0, Number(item.value || 0)),
			color: item.color || PALETTE[idx % PALETTE.length],
		}))
		.filter((item) => item.value > 0)
	const total = positive.reduce((acc, item) => acc + item.value, 0)
	if (total <= 0) {
		return []
	}
	let cursor = 0
	return positive.map((item) => {
		const ratio = item.value / total
		const dash = ratio * CIRCUMFERENCE
		const offset = -cursor
		cursor += dash
		return {
			...item,
			dash,
			offset,
			pct: Math.round(ratio * 100),
		}
	})
})
</script>

<style scoped>
.report-donut-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 20px 22px;
	display: flex;
	flex-direction: column;
	gap: 14px;
	min-width: 0;
}
.rd-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
}
.rd-title {
	margin: 0;
	font-size: 16px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.rd-badge {
	padding: 4px 11px;
	border-radius: 999px;
	font-size: 12px;
	font-weight: 600;
}
.rd-badge.tone-slate {
	background: #f1f5f9;
	color: #475569;
}
.rd-badge.tone-blue {
	background: #e6f2ff;
	color: #0066cc;
}
.rd-body {
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: 18px;
	flex: 1;
	justify-content: space-between;
}
.rd-body.is-ring-only {
	justify-content: center;
	padding: 8px 0;
}
.rd-ring-wrap {
	display: flex;
	align-items: center;
	justify-content: center;
}
.rd-svg {
	width: 100%;
	height: 100%;
}
.rd-legend {
	width: 100%;
	margin: 0;
	padding: 0;
	list-style: none;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.rd-legend-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	font-size: 13.5px;
}
.rd-legend-left {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-width: 0;
	color: var(--v2-muted, #475569);
}
.rd-dot {
	width: 9px;
	height: 9px;
	border-radius: 999px;
	flex-shrink: 0;
}
.rd-label {
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.rd-val {
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	white-space: nowrap;
}
</style>
