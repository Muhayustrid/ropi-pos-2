<template>
	<div class="stat-card">
		<div class="stat-card-icon" :class="`icon-bg-${tone}`">
			<span class="ms" aria-hidden="true">{{ icon }}</span>
		</div>
		<div class="stat-card-body">
			<div class="stat-label">{{ label }}</div>
			<div :id="valueId || undefined" class="stat-value">{{ value }}</div>
			<div v-if="sub" class="stat-sub-label">{{ sub }}</div>
		</div>
	</div>
</template>

<script setup>
defineProps({
	label: { type: String, required: true },
	value: { type: [String, Number], required: true },
	sub: { type: String, default: "" },
	icon: { type: String, default: "insights" },
	tone: { type: String, default: "primary" },
	valueId: { type: String, default: "" },
})
</script>
