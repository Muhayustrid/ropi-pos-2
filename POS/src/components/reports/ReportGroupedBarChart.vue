<template>
	<div class="report-chart-card">
		<div class="rgb-head">
			<h2 class="rgb-title">{{ title }}</h2>
			<span v-if="badge" class="rgb-badge tabular-nums" :class="`tone-${badgeTone}`">{{ badge }}</span>
		</div>

		<EmptyState
			v-if="!hasData"
			icon="monitoring"
			:title="emptyTitle"
			:message="emptyMessage"
		/>

		<template v-else>
			<div class="rgb-legend" role="list">
				<span class="rgb-legend-item" role="listitem">
					<span class="rgb-dot" :style="{ background: primaryColor }" aria-hidden="true" />
					<span>{{ primaryLabel }}</span>
				</span>
				<span class="rgb-legend-item" role="listitem">
					<span class="rgb-dot" :style="{ background: secondaryColor }" aria-hidden="true" />
					<span>{{ secondaryLabel }}</span>
				</span>
			</div>

			<div class="rgb-wrap" @mouseleave="hoveredIdx = -1">
				<div class="rgb-scroll">
					<svg
						class="rgb-svg"
						:class="{ 'is-compact': chart.groups.length <= 2 }"
						:viewBox="`0 0 ${chart.width} ${chart.height}`"
						role="img"
						:aria-label="title"
						preserveAspectRatio="xMidYMid meet"
						data-report-grouped-bar-chart
					>
						<g>
							<template v-for="tick in chart.yTicks" :key="tick.label">
								<line
									:x1="chart.padLeft"
									:x2="chart.width - chart.padRight"
									:y1="tick.y"
									:y2="tick.y"
									:class="tick.value === 0 ? 'rgb-axis-zero' : 'rgb-grid-line'"
								/>
								<text
									:x="chart.padLeft - 10"
									:y="tick.y + 4"
									text-anchor="end"
									class="rgb-axis-text tabular-nums"
								>
									{{ tick.label }}
								</text>
							</template>
						</g>

						<g v-for="(grp, idx) in chart.groups" :key="grp.key">
							<rect
								:x="grp.x1"
								:y="grp.y1"
								:width="grp.barW"
								:height="grp.h1"
								:fill="primaryColor"
								rx="6"
								class="rgb-bar"
								@mouseenter="hoveredIdx = idx"
							>
								<title>{{ grp.label }} — {{ primaryLabel }}: {{ formatRupiah(grp.primary) }}</title>
							</rect>
							<rect
								:x="grp.x2"
								:y="grp.y2"
								:width="grp.barW"
								:height="grp.h2"
								:fill="secondaryColor"
								rx="6"
								class="rgb-bar"
								@mouseenter="hoveredIdx = idx"
							>
								<title>{{ grp.label }} — {{ secondaryLabel }}: {{ formatRupiah(grp.secondary) }}</title>
							</rect>
							<text
								:x="grp.centerX"
								:y="chart.plotBottom + 22"
								text-anchor="middle"
								class="rgb-x-label"
							>
								{{ grp.label }}
							</text>
						</g>
					</svg>
				</div>

				<div
					v-if="activeGroup"
					class="rgb-tooltip tabular-nums"
					:style="{ left: `${Math.min(82, Math.max(16, (activeGroup.centerX / chart.width) * 100))}%` }"
				>
					<strong class="rgb-tip-title">{{ activeGroup.label }}</strong>
					<div class="rgb-tip-row">
						<span class="rgb-dot-sm" :style="{ background: primaryColor }" />
						<span>{{ primaryLabel }}</span>
						<strong>{{ formatRupiah(activeGroup.primary) }}</strong>
					</div>
					<div class="rgb-tip-row">
						<span class="rgb-dot-sm" :style="{ background: secondaryColor }" />
						<span>{{ secondaryLabel }}</span>
						<strong>{{ formatRupiah(activeGroup.secondary) }}</strong>
					</div>
					<div v-if="activeGroup.net !== undefined" class="rgb-tip-row is-net">
						<span>Laba Bersih</span>
						<strong>{{ formatRupiah(activeGroup.net) }}</strong>
					</div>
				</div>
			</div>
		</template>
	</div>
</template>

<script setup>
import { computed, ref } from "vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import { formatRupiah } from "@/utils/i18n"
import { formatAxisRupiah, niceUpperBound } from "@/utils/reportFormat"

const props = defineProps({
	title: { type: String, required: true },
	badge: { type: String, default: "" },
	badgeTone: { type: String, default: "green" },
	items: { type: Array, default: () => [] },
	primaryLabel: { type: String, default: "Pendapatan" },
	secondaryLabel: { type: String, default: "Beban & Biaya" },
	primaryColor: { type: String, default: "#0070cc" },
	secondaryColor: { type: String, default: "#b45309" },
	emptyTitle: { type: String, default: "Belum ada data perbandingan" },
	emptyMessage: { type: String, default: "Grafik akan tampil saat ada pendapatan atau beban pada periode terpilih." },
})

const hoveredIdx = ref(-1)

const hasData = computed(() =>
	(props.items || []).some((item) => Number(item?.primary || 0) > 0 || Number(item?.secondary || 0) > 0),
)

const chart = computed(() => {
	const list = props.items || []
	const count = Math.max(1, list.length)
	const padLeft = 72
	const padRight = 24
	const padTop = 14
	const padBottom = 38
	const width = 920
	const height = 270
	const plotWidth = width - padLeft - padRight
	const plotBottom = height - padBottom
	const plotHeight = plotBottom - padTop

	const maxRaw = Math.max(
		0,
		...list.flatMap((item) => [Math.max(0, Number(item?.primary || 0)), Math.max(0, Number(item?.secondary || 0))]),
	)
	const maxVal = niceUpperBound(maxRaw, 100000)

	const tickCount = 5
	const yTicks = []
	for (let i = 0; i <= tickCount; i += 1) {
		const value = (maxVal / tickCount) * i
		const y = plotBottom - (value / maxVal) * plotHeight
		yTicks.push({ value, y, label: formatAxisRupiah(value) })
	}

	const slotW = plotWidth / count
	const innerGap = Math.min(28, Math.max(8, slotW * 0.06))
	const barW = Math.min(240, Math.max(18, (slotW * 0.72 - innerGap) / 2))

	const groups = list.map((item, idx) => {
		const primary = Math.max(0, Number(item?.primary || 0))
		const secondary = Math.max(0, Number(item?.secondary || 0))
		const h1 = primary > 0 ? Math.max(4, (primary / maxVal) * plotHeight) : 0
		const h2 = secondary > 0 ? Math.max(4, (secondary / maxVal) * plotHeight) : 0
		const centerX = padLeft + idx * slotW + slotW / 2
		const pairW = barW * 2 + innerGap
		const x1 = centerX - pairW / 2
		const x2 = x1 + barW + innerGap
		return {
			key: item.key || `${item.label}-${idx}`,
			label: item.label || "",
			primary,
			secondary,
			net: item.net,
			centerX,
			barW,
			x1,
			y1: plotBottom - h1,
			h1,
			x2,
			y2: plotBottom - h2,
			h2,
		}
	})

	return { width, height, padLeft, padRight, plotBottom, yTicks, groups }
})

const activeGroup = computed(() =>
	hoveredIdx.value >= 0 ? chart.value.groups[hoveredIdx.value] || null : null,
)
</script>

<style scoped>
.report-chart-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 20px 22px;
	display: flex;
	flex-direction: column;
	gap: 12px;
	min-width: 0;
}
.rgb-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.rgb-title {
	margin: 0;
	font-size: 16px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.rgb-badge {
	display: inline-flex;
	align-items: center;
	padding: 4px 12px;
	border-radius: 999px;
	font-size: 12px;
	font-weight: 600;
}
.rgb-badge.tone-green {
	background: #dcfce7;
	color: #15803d;
}
.rgb-badge.tone-blue {
	background: #e6f2ff;
	color: #0066cc;
}
.rgb-legend {
	display: flex;
	align-items: center;
	justify-content: center;
	gap: 18px;
	font-size: 12.5px;
	font-weight: 600;
	color: var(--v2-muted, #475569);
}
.rgb-legend-item {
	display: inline-flex;
	align-items: center;
	gap: 7px;
}
.rgb-dot {
	width: 11px;
	height: 11px;
	border-radius: 999px;
	flex-shrink: 0;
}
.rgb-wrap {
	position: relative;
	width: 100%;
}
.rgb-scroll {
	width: 100%;
	overflow-x: auto;
}
.rgb-svg {
	width: 100%;
	min-width: 520px;
	height: auto;
	display: block;
}
.rgb-svg.is-compact {
	min-width: 0;
}
.rgb-grid-line {
	stroke: #eef2f7;
	stroke-width: 1;
}
.rgb-axis-zero {
	stroke: #d7e0ec;
	stroke-width: 1.2;
}
.rgb-axis-text {
	font-size: 11px;
	fill: #64748b;
}
.rgb-x-label {
	font-size: 12px;
	font-weight: 600;
	fill: #475569;
}
.rgb-bar {
	cursor: pointer;
	transition: opacity 0.14s ease;
}
.rgb-bar:hover {
	opacity: 0.88;
}
.rgb-tooltip {
	position: absolute;
	top: 6px;
	transform: translateX(-50%);
	background: #0f172a;
	color: #ffffff;
	padding: 9px 13px;
	border-radius: 10px;
	display: flex;
	flex-direction: column;
	gap: 4px;
	pointer-events: none;
	box-shadow: 0 8px 20px rgba(15, 23, 42, 0.18);
	z-index: 4;
	white-space: nowrap;
}
.rgb-tip-title {
	font-size: 12px;
	color: #cbd5e1;
	margin-bottom: 2px;
}
.rgb-tip-row {
	display: flex;
	align-items: center;
	gap: 8px;
	font-size: 12.5px;
}
.rgb-tip-row strong {
	margin-left: auto;
	padding-left: 10px;
}
.rgb-tip-row.is-net {
	margin-top: 2px;
	padding-top: 4px;
	border-top: 1px solid rgba(255, 255, 255, 0.15);
	color: #86efac;
}
.rgb-dot-sm {
	width: 8px;
	height: 8px;
	border-radius: 999px;
}
</style>
