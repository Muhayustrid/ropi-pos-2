<template>
	<span class="badge" :class="`badge-${tone}`">{{ label }}</span>
</template>

<script setup>
defineProps({
	label: { type: String, required: true },
	tone: { type: String, default: "gray" },
})
</script>

<style scoped>
.badge-primary {
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
}
</style>
