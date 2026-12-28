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
	border-radius: 14px;
	padding: 14px 16px;
	display: flex;
	align-items: center;
	gap: 12px;
	min-width: 0;
}
.rk-icon {
	width: 40px;
	height: 40px;
	border-radius: 10px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.rk-icon .ms {
	font-size: 20px;
}
.rk-icon.tone-cyan {
	background: #e6f7f8;
	color: #0e7490;
}
.rk-icon.tone-blue {
	background: #e8f3fd;
	color: #0070cc;
}
.rk-icon.tone-indigo {
	background: #eef2ff;
	color: #4338ca;
}
.rk-icon.tone-amber {
	background: #fef3c7;
	color: #b45309;
}
.rk-icon.tone-green {
	background: #dcfce7;
	color: #15803d;
}
.rk-icon.tone-red {
	background: #fee2e2;
	color: #b91c1c;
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
	flex: 1;
}
.rk-label {
	font-size: 11.5px;
	font-weight: 600;
	color: #475569;
	line-height: 1.25;
}
.rk-value {
	font-size: clamp(15px, 4.2vw, 20px);
	font-weight: 800;
	line-height: 1.2;
	color: var(--v2-ink, #0f172a);
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.rk-sub {
	font-size: 11.5px;
	color: #475569;
	line-height: 1.3;
	overflow-wrap: break-word;
}
@media (max-width: 640px) {
	.report-kpi-card {
		padding: 12px;
		gap: 10px;
		align-items: flex-start;
	}
	.rk-icon {
		width: 34px;
		height: 34px;
		border-radius: 9px;
	}
	.rk-icon .ms {
		font-size: 18px;
	}
}
</style>
