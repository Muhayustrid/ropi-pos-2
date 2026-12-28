<template>
	<div class="report-chart-card">
		<div class="rc-head">
			<h2 class="rc-title">{{ title }}</h2>
			<span v-if="badge" class="rc-badge tabular-nums">{{ badge }}</span>
		</div>

		<EmptyState
			v-if="!hasBars"
			icon="monitoring"
			:title="emptyTitle"
			:message="emptyMessage"
		/>

		<div v-else class="rc-wrap" @mouseleave="hoveredIdx = -1">
			<div class="rc-scroll">
				<svg
					class="rc-svg"
					:viewBox="`0 0 ${chart.width} ${chart.height}`"
					:style="chart.width > 820 ? { minWidth: `${chart.width}px` } : undefined"
					role="img"
					:aria-label="title"
					preserveAspectRatio="xMidYMid meet"
					data-report-bar-chart
				>
					<g>
						<template v-for="tick in chart.yTicks" :key="tick.label">
							<line
								:x1="chart.padLeft"
								:x2="chart.width - chart.padRight"
								:y1="tick.y"
								:y2="tick.y"
								:class="tick.value === 0 ? 'rc-axis-zero' : 'rc-grid-line'"
							/>
							<text
								:x="chart.padLeft - 10"
								:y="tick.y + 4"
								text-anchor="end"
								class="rc-axis-text tabular-nums"
							>
								{{ tick.label }}
							</text>
						</template>
					</g>

					<g>
						<g v-for="(bar, idx) in chart.bars" :key="bar.key">
							<rect
								:x="bar.x"
								:y="bar.y"
								:width="bar.width"
								:height="bar.height"
								:fill="barColor"
								rx="4"
								class="rc-bar"
								@mouseenter="hoveredIdx = idx"
							>
								<title>{{ bar.tooltip }}</title>
							</rect>
							<rect
								:x="bar.slotX"
								:y="chart.padTop"
								:width="bar.slotW"
								:height="chart.plotBottom - chart.padTop"
								fill="transparent"
								class="rc-hit"
								@mouseenter="hoveredIdx = idx"
							>
								<title>{{ bar.tooltip }}</title>
							</rect>
							<text
								v-if="bar.showLabel"
								:x="chart.rotate ? bar.labelX : bar.centerX"
								:y="chart.rotate ? chart.plotBottom + 16 : chart.plotBottom + 20"
								:text-anchor="chart.rotate ? 'end' : 'middle'"
								:transform="chart.rotate ? `rotate(-40 ${bar.labelX} ${chart.plotBottom + 16})` : undefined"
								class="rc-x-label tabular-nums"
							>
								{{ bar.shortLabel }}
							</text>
						</g>
					</g>
				</svg>
			</div>

			<div
				v-if="activeBar"
				class="rc-tooltip tabular-nums"
				:style="{ left: `${Math.min(84, Math.max(12, (activeBar.centerX / chart.width) * 100))}%` }"
			>
				<span class="rc-tip-label">{{ activeBar.shortLabel }}</span>
				<strong class="rc-tip-val">{{ activeBar.formattedValue }}</strong>
				<span v-if="activeBar.sub" class="rc-tip-sub">{{ activeBar.sub }}</span>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, ref } from "vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import { formatRupiah } from "@/utils/i18n"
import { formatAxisRupiah, formatShortDayMonth, niceUpperBound } from "@/utils/reportFormat"

const props = defineProps({
	title: { type: String, required: true },
	badge: { type: String, default: "" },
	items: { type: Array, default: () => [] },
	barColor: { type: String, default: "#0070cc" },
	valueFormat: { type: String, default: "currency" }, // "currency" | "count"
	countSuffix: { type: String, default: "faktur" },
	rotateLabels: { type: [Boolean, String], default: "auto" },
	emptyTitle: { type: String, default: "Belum ada data grafik" },
	emptyMessage: { type: String, default: "Data grafik akan tampil saat ada transaksi pada periode terpilih." },
})

const hoveredIdx = ref(-1)

const hasBars = computed(() => props.items.some((item) => Number(item?.value || 0) > 0))

function formatAxisVal(value) {
	if (props.valueFormat === "count") {
		return Math.round(Number(value) || 0).toLocaleString("id-ID")
	}
	return formatAxisRupiah(value)
}

function formatTooltipVal(value) {
	if (props.valueFormat === "count") {
		const n = Math.round(Number(value) || 0).toLocaleString("id-ID")
		return props.countSuffix ? `${n} ${props.countSuffix}` : n
	}
	return formatRupiah(value)
}

const chart = computed(() => {
	const list = props.items || []
	const count = list.length
	const rotate =
		props.rotateLabels === "auto"
			? !list.every((item) => /^\d{2}:\d{2}$/.test(String(item.shortLabel || item.label || "")))
			: Boolean(props.rotateLabels)

	const padLeft = props.valueFormat === "count" ? 46 : 72
	const padRight = 18
	const padTop = 14
	const padBottom = rotate ? 52 : 34
	const height = 264
	const plotBottom = height - padBottom
	const plotHeight = plotBottom - padTop

	const targetWidth = props.valueFormat === "count" ? 860 : 580
	const step = count > 0 ? Math.max(20, Math.min(44, Math.floor(targetWidth / count))) : 28
	const width = Math.max(targetWidth, padLeft + padRight + count * step)
	const maxRaw = Math.max(0, ...list.map((d) => Number(d?.value || 0)))
	const maxVal =
		props.valueFormat === "count"
			? Math.max(1, Math.ceil(niceUpperBound(maxRaw, 1)))
			: niceUpperBound(maxRaw, 1000)

	const tickCount =
		props.valueFormat === "count" ? Math.min(5, Math.max(1, Math.round(maxVal))) : 5
	const yTicks = []
	const seenLabels = new Set()
	for (let i = 0; i <= tickCount; i += 1) {
		const rawVal = (maxVal / tickCount) * i
		const value = props.valueFormat === "count" ? Math.round(rawVal) : rawVal
		const label = formatAxisVal(value)
		if (seenLabels.has(label)) {
			continue
		}
		seenLabels.add(label)
		const y = plotBottom - (value / maxVal) * plotHeight
		yTicks.push({ value, y, label })
	}

	const labelStride = count > 32 ? 2 : 1
	const barW = Math.max(8, Math.min(22, step * 0.62))
	const bars = list.map((item, idx) => {
		const val = Math.max(0, Number(item?.value || 0))
		const barH = val > 0 ? Math.max(3, (val / maxVal) * plotHeight) : 0
		const slotX = padLeft + idx * step
		const centerX = slotX + step / 2
		const shortLabel = item.shortLabel || formatShortDayMonth(item.label || item.date || "")
		const formattedValue = formatTooltipVal(val)
		return {
			key: item.key || item.date || String(idx),
			x: centerX - barW / 2,
			y: plotBottom - barH,
			width: barW,
			height: barH,
			slotX,
			slotW: step,
			centerX,
			labelX: centerX + 4,
			shortLabel,
			formattedValue,
			sub: item.sub || "",
			showLabel: idx % labelStride === 0,
			tooltip: item.tooltip || `${shortLabel}: ${formattedValue}`,
		}
	})

	return { width, height, padLeft, padRight, padTop, plotBottom, rotate, yTicks, bars }
})

const activeBar = computed(() =>
	hoveredIdx.value >= 0 ? chart.value.bars[hoveredIdx.value] || null : null,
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
	gap: 14px;
	min-width: 0;
}
.rc-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.rc-title {
	margin: 0;
	font-size: 16px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.rc-badge {
	display: inline-flex;
	align-items: center;
	padding: 4px 12px;
	border-radius: 999px;
	background: #e6f2ff;
	color: #0066cc;
	font-size: 12px;
	font-weight: 600;
}
.rc-wrap {
	position: relative;
	width: 100%;
}
.rc-scroll {
	width: 100%;
	overflow-x: auto;
}
.rc-svg {
	width: 100%;
	height: auto;
	display: block;
}
.rc-grid-line {
	stroke: #eef2f7;
	stroke-width: 1;
}
.rc-axis-zero {
	stroke: #d7e0ec;
	stroke-width: 1.2;
}
.rc-axis-text,
.rc-x-label {
	font-size: 11px;
	fill: #64748b;
}
.rc-bar {
	transition: opacity 0.14s ease;
}
.rc-hit {
	cursor: pointer;
}
.rc-tooltip {
	position: absolute;
	top: 4px;
	transform: translateX(-50%);
	background: #0f172a;
	color: #ffffff;
	padding: 7px 11px;
	border-radius: 10px;
	display: flex;
	flex-direction: column;
	gap: 2px;
	pointer-events: none;
	box-shadow: 0 8px 20px rgba(15, 23, 42, 0.18);
	z-index: 4;
	white-space: nowrap;
}
.rc-tip-label {
	font-size: 11px;
	color: #cbd5e1;
}
.rc-tip-val {
	font-size: 13px;
	font-weight: 700;
}
.rc-tip-sub {
	font-size: 11px;
	color: #93c5fd;
}
</style>
