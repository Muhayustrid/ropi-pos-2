<template>
	<article class="report-kpi-card">
		<div class="rk-icon" :class="`tone-${tone}`" aria-hidden="true">
			<slot name="icon">
				<span class="ms">{{ icon }}</span>
			</slot>
		</div>
		<div class="rk-body">
			<span class="rk-label">{{ label }}</span>
			<strong class="rk-value tabular-nums" :class="valueClass">{{ value }}</strong>
			<span v-if="sub" class="rk-sub">{{ sub }}</span>
		</div>
	</article>
</template>

<script setup>
defineProps({
	icon: { type: String, default: "monitoring" },
	tone: {
		type: String,
		default: "blue",
		validator: (v) => ["cyan", "blue", "indigo", "amber", "green", "red", "slate"].includes(v),
	},
	label: { type: String, required: true },
	value: { type: [String, Number], required: true },
	sub: { type: String, default: "" },
	valueClass: { type: String, default: "" },
})
</script>

<style scoped>
.report-kpi-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 18px 20px;
	display: flex;
	align-items: center;
	gap: 14px;
	min-width: 0;
}
.rk-icon {
	width: 44px;
	height: 44px;
	border-radius: 12px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.rk-icon .ms {
	font-size: 22px;
}
.rk-icon.tone-cyan {
	background: #e6f7f8;
	color: #0e9aa7;
}
.rk-icon.tone-blue {
	background: #e8f3fd;
	color: #0070cc;
}
.rk-icon.tone-indigo {
	background: #eef2ff;
	color: #4f46e5;
}
.rk-icon.tone-amber {
	background: #fef3c7;
	color: #d97706;
}
.rk-icon.tone-green {
	background: #dcfce7;
	color: #16a34a;
}
.rk-icon.tone-red {
	background: #fee2e2;
	color: #dc2626;
}
.rk-icon.tone-slate {
	background: #f1f5f9;
	color: #475569;
}
.rk-body {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.rk-label {
	font-size: 11px;
	font-weight: 700;
	letter-spacing: 0.05em;
	text-transform: uppercase;
	color: var(--v2-muted, #64748b);
}
.rk-value {
	font-size: 22px;
	font-weight: 800;
	line-height: 1.2;
	color: var(--v2-ink, #0f172a);
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.rk-sub {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
	line-height: 1.35;
}
</style>
