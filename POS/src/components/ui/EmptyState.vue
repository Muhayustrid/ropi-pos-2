<template>
	<div class="empty-state template-empty">
		<span v-if="icon" class="ms empty-state-icon" aria-hidden="true">{{ icon }}</span>
		<p v-if="title" class="empty-state-title">{{ title }}</p>
		<p v-if="$slots.default || message" class="empty-state-message">
			<slot>{{ message }}</slot>
		</p>
		<div v-if="$slots.action" class="empty-state-action">
			<slot name="action" />
		</div>
	</div>
</template>

<script setup>
defineProps({
	message: { type: String, default: "" },
	title: { type: String, default: "" },
	icon: { type: String, default: "" },
})
</script>

<style scoped>
.empty-state {
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	gap: 8px;
	text-align: center;
}
.empty-state-icon {
	font-size: 32px;
	color: var(--v2-muted, #64748b);
}
.empty-state-title {
	font-size: 15px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.empty-state-message {
	font-size: 13px;
	color: var(--v2-muted, #64748b);
	max-width: 420px;
}
.empty-state-action {
	margin-top: 8px;
}
</style>
