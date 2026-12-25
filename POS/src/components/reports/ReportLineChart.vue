<template>
	<div class="report-chart-card">
		<div class="rl-head">
			<div class="rl-head-left">
				<h2 class="rl-title">{{ title }}</h2>
				<span v-if="badge" class="rl-badge tabular-nums">{{ badge }}</span>
			</div>
			<div v-if="$slots.controls" class="rl-controls">
				<slot name="controls" />
			</div>
		</div>

		<EmptyState
			v-if="!items.length"
			icon="monitoring"
			:title="emptyTitle"
			:message="emptyMessage"
		/>

		<div v-else class="rl-chart-wrap" @mouseleave="hoveredIdx = -1">
			<div class="rl-scroll">
				<svg
					class="rl-svg"
					:viewBox="`0 0 ${chart.width} ${chart.height}`"
					role="img"
					:aria-label="title"
					preserveAspectRatio="xMidYMid meet"
					data-report-line-chart
				>
					<defs>
						<linearGradient :id="gradId" x1="0" y1="0" x2="0" y2="1">
							<stop offset="0%" stop-color="#0070cc" stop-opacity="0.16" />
							<stop offset="100%" stop-color="#0070cc" stop-opacity="0.01" />
						</linearGradient>
					</defs>

					<g>
						<template v-for="tick in chart.yTicks" :key="tick.label">
							<line
								:x1="chart.padLeft"
								:x2="chart.width - chart.padRight"
								:y1="tick.y"
								:y2="tick.y"
								:class="tick.value === 0 ? 'rl-axis-zero' : 'rl-grid-line'"
							/>
							<text
								:x="chart.padLeft - 10"
								:y="tick.y + 4"
								text-anchor="end"
								class="rl-axis-text tabular-nums"
							>
								{{ tick.label }}
							</text>
						</template>
					</g>

					<path v-if="chart.areaPath" :d="chart.areaPath" :fill="`url(#${gradId})`" />
					<path
						v-if="chart.linePath"
						:d="chart.linePath"
						fill="none"
						stroke="#0070cc"
						stroke-width="2.2"
						stroke-linecap="round"
						stroke-linejoin="round"
					/>

					<line
						v-if="activePoint"
						:x1="activePoint.x"
						:x2="activePoint.x"
						:y1="chart.padTop"
						:y2="chart.plotBottom"
						class="rl-hover-guide"
					/>

					<g v-for="(pt, idx) in chart.points" :key="pt.key">
						<circle
							:cx="pt.x"
							:cy="pt.y"
							:r="hoveredIdx === idx ? 5.5 : 3.4"
							:fill="hoveredIdx === idx ? '#0070cc' : '#ffffff'"
							stroke="#0070cc"
							stroke-width="2"
							class="rl-point"
						/>
						<rect
							:x="pt.hitX"
							:y="chart.padTop"
							:width="pt.hitW"
							:height="chart.plotBottom - chart.padTop"
							fill="transparent"
							class="rl-hit"
							@mouseenter="hoveredIdx = idx"
							@focus="hoveredIdx = idx"
						>
							<title>{{ pt.tooltip }}</title>
						</rect>
						<text
							v-if="pt.showLabel"
							:x="chart.rotateLabels ? pt.x + 3 : pt.x"
							:y="chart.rotateLabels ? chart.plotBottom + 16 : chart.plotBottom + 20"
							:text-anchor="chart.rotateLabels ? 'end' : 'middle'"
							:transform="chart.rotateLabels ? `rotate(-38 ${pt.x + 3} ${chart.plotBottom + 16})` : undefined"
							class="rl-x-label tabular-nums"
						>
							{{ pt.label }}
						</text>
					</g>
				</svg>
			</div>

			<div
				v-if="activePoint"
				class="rl-tooltip tabular-nums"
				:style="{ left: `${Math.min(82, Math.max(12, (activePoint.x / chart.width) * 100))}%` }"
			>
				<span class="rl-tip-label">{{ activePoint.label }}</span>
				<strong class="rl-tip-val">{{ formatRupiah(activePoint.value) }}</strong>
				<span v-if="activePoint.sub" class="rl-tip-sub">{{ activePoint.sub }}</span>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, ref, useId } from "vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import { formatRupiah } from "@/utils/i18n"
import { formatAxisRupiah, niceUpperBound } from "@/utils/reportFormat"

const props = defineProps({
	title: { type: String, required: true },
	badge: { type: String, default: "" },
	items: { type: Array, default: () => [] },
	rotateLabels: { type: [Boolean, String], default: "auto" },
	emptyTitle: { type: String, default: "Belum ada data tren" },
	emptyMessage: { type: String, default: "Grafik akan tampil saat ada transaksi pada periode terpilih." },
})

const gradId = `rl-grad-${useId()}`
const hoveredIdx = ref(-1)

function buildMonotonePath(pts, baselineY) {
	if (!pts.length) return { linePath: "", areaPath: "" }
	if (pts.length === 1) {
		const p = pts[0]
		return {
			linePath: `M ${p.x.toFixed(1)} ${p.y.toFixed(1)}`,
			areaPath: "",
		}
	}
	const n = pts.length
	const d = []
	const m = new Array(n).fill(0)
	for (let i = 0; i < n - 1; i += 1) {
		const dx = pts[i + 1].x - pts[i].x
		d.push(dx !== 0 ? (pts[i + 1].y - pts[i].y) / dx : 0)
	}
	m[0] = d[0]
	m[n - 1] = d[n - 2]
	for (let i = 1; i < n - 1; i += 1) {
		if (d[i - 1] * d[i] <= 0) {
			m[i] = 0
		} else {
			m[i] = (d[i - 1] + d[i]) / 2
		}
	}
	for (let i = 0; i < n - 1; i += 1) {
		if (d[i] === 0) {
			m[i] = 0
			m[i + 1] = 0
		} else {
			const a = m[i] / d[i]
			const b = m[i + 1] / d[i]
			const h = Math.hypot(a, b)
			if (h > 3) {
				const t = 3 / h
				m[i] = t * a * d[i]
				m[i + 1] = t * b * d[i]
			}
		}
	}

	let line = `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`
	for (let i = 0; i < n - 1; i += 1) {
		const p0 = pts[i]
		const p1 = pts[i + 1]
		const dx = (p1.x - p0.x) / 3
		const cp1x = p0.x + dx
		const cp1y = Math.min(baselineY, p0.y + m[i] * dx)
		const cp2x = p1.x - dx
		const cp2y = Math.min(baselineY, p1.y - m[i + 1] * dx)
		line += ` C ${cp1x.toFixed(1)} ${cp1y.toFixed(1)}, ${cp2x.toFixed(1)} ${cp2y.toFixed(1)}, ${p1.x.toFixed(1)} ${p1.y.toFixed(1)}`
	}
	const last = pts[n - 1]
	const area = `${line} L ${last.x.toFixed(1)} ${baselineY.toFixed(1)} L ${pts[0].x.toFixed(1)} ${baselineY.toFixed(1)} Z`
	return { linePath: line, areaPath: area }
}

const chart = computed(() => {
	const list = props.items || []
	const count = list.length
	const shouldRotate =
		props.rotateLabels === "auto"
			? count > 10 && !list.every((item) => /^\d{2}:\d{2}$/.test(String(item.label || "")))
			: Boolean(props.rotateLabels)

	const padLeft = 72
	const padRight = 22
	const padTop = 16
	const padBottom = shouldRotate ? 52 : 34
	const width = 920
	const height = 276
	const plotWidth = width - padLeft - padRight
	const plotBottom = height - padBottom
	const plotHeight = plotBottom - padTop

	const maxRaw = Math.max(0, ...list.map((d) => Math.max(0, Number(d?.value || 0))))
	const maxVal = niceUpperBound(maxRaw, 100000)

	const tickCount = 5
	const yTicks = []
	for (let i = 0; i <= tickCount; i += 1) {
		const value = (maxVal / tickCount) * i
		const y = plotBottom - (value / maxVal) * plotHeight
		yTicks.push({ value, y, label: formatAxisRupiah(value) })
	}

	const step = count > 1 ? plotWidth / (count - 1) : plotWidth
	const labelStride = count > 34 ? 2 : 1
	const points = list.map((item, idx) => {
		const value = Math.max(0, Number(item?.value || 0))
		const x = count === 1 ? padLeft + plotWidth / 2 : padLeft + idx * step
		const y = plotBottom - (value / maxVal) * plotHeight
		const hitW = count > 1 ? step : plotWidth
		return {
			key: item.key || `${item.label}-${idx}`,
			label: item.label || "",
			sub: item.sub || "",
			value,
			x,
			y,
			hitX: x - hitW / 2,
			hitW,
			showLabel: idx % labelStride === 0 || idx === count - 1,
			tooltip: item.tooltip || `${item.label}: ${formatRupiah(value)}`,
		}
	})

	const { linePath, areaPath } = buildMonotonePath(points, plotBottom)
	return { width, height, padLeft, padRight, padTop, plotBottom, rotateLabels: shouldRotate, yTicks, points, linePath, areaPath }
})

const activePoint = computed(() =>
	hoveredIdx.value >= 0 ? chart.value.points[hoveredIdx.value] || null : null,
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
.rl-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.rl-head-left {
	display: flex;
	align-items: center;
	gap: 10px;
	flex-wrap: wrap;
}
.rl-title {
	margin: 0;
	font-size: 16px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.rl-badge {
	display: inline-flex;
	align-items: center;
	padding: 4px 11px;
	border-radius: 999px;
	background: #e6f2ff;
	color: #0066cc;
	font-size: 12px;
	font-weight: 600;
}
.rl-controls {
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.rl-chart-wrap {
	position: relative;
	width: 100%;
}
.rl-scroll {
	width: 100%;
	overflow-x: auto;
}
.rl-svg {
	width: 100%;
	min-width: 560px;
	height: auto;
	display: block;
}
.rl-grid-line {
	stroke: #eef2f7;
	stroke-width: 1;
}
.rl-axis-zero {
	stroke: #d7e0ec;
	stroke-width: 1.2;
}
.rl-axis-text {
	font-size: 11px;
	fill: #64748b;
}
.rl-x-label {
	font-size: 11px;
	fill: #64748b;
}
.rl-hover-guide {
	stroke: #93c5fd;
	stroke-width: 1;
	stroke-dasharray: 4 3;
}
.rl-point {
	transition: r 0.12s ease, fill 0.12s ease;
	pointer-events: none;
}
.rl-hit {
	cursor: pointer;
}
.rl-tooltip {
	position: absolute;
	top: 6px;
	transform: translateX(-50%);
	background: #0f172a;
	color: #ffffff;
	padding: 8px 12px;
	border-radius: 10px;
	display: flex;
	flex-direction: column;
	gap: 2px;
	pointer-events: none;
	box-shadow: 0 8px 20px rgba(15, 23, 42, 0.18);
	z-index: 4;
	white-space: nowrap;
}
.rl-tip-label {
	font-size: 11px;
	color: #cbd5e1;
}
.rl-tip-val {
	font-size: 13.5px;
	font-weight: 700;
}
.rl-tip-sub {
	font-size: 11px;
	color: #93c5fd;
}
</style>
