<template>
	<div ref="rootEl" class="report-action-menu">
		<button
			type="button"
			class="btn action-trigger"
			:class="[variant === 'secondary' ? 'btn-secondary' : 'btn-primary', `is-${size}`]"
			data-export-menu-toggle
			:aria-expanded="String(open)"
			aria-haspopup="menu"
			:disabled="disabled"
			@click="open = !open"
		>
			<span class="ms" aria-hidden="true">{{ icon }}</span>
			<span>{{ label }}</span>
			<span class="ms caret-ico" aria-hidden="true">expand_more</span>
		</button>

		<div v-if="open" class="action-popover" role="menu">
			<template v-for="item in items" :key="item.key">
				<div v-if="item.dividerBefore" class="action-divider" role="separator" />
				<button
					type="button"
					class="action-item"
					role="menuitem"
					v-bind="item.attrs || {}"
					:disabled="Boolean(item.disabled)"
					@click="selectItem(item)"
				>
					<span class="ms" aria-hidden="true">{{ item.icon }}</span>
					<span>{{ item.label }}</span>
				</button>
			</template>
		</div>
	</div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue"

defineProps({
	items: { type: Array, default: () => [] },
	label: { type: String, default: "Export & Cetak" },
	icon: { type: String, default: "download" },
	variant: { type: String, default: "primary" },
	size: { type: String, default: "md" },
	disabled: { type: Boolean, default: false },
})

const rootEl = ref(null)
const open = ref(false)

function selectItem(item) {
	open.value = false
	if (typeof item.onClick === "function") {
		item.onClick()
	}
}

function handleOutsideClick(event) {
	if (!open.value) return
	if (rootEl.value && !rootEl.value.contains(event.target)) {
		open.value = false
	}
}

function handleKeydown(event) {
	if (open.value && event.key === "Escape") {
		open.value = false
	}
}

onMounted(() => {
	document.addEventListener("mousedown", handleOutsideClick)
	document.addEventListener("keydown", handleKeydown)
})

onBeforeUnmount(() => {
	document.removeEventListener("mousedown", handleOutsideClick)
	document.removeEventListener("keydown", handleKeydown)
})
</script>

<style scoped>
.report-action-menu {
	position: relative;
	display: inline-flex;
	flex-shrink: 0;
}
.action-trigger {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	font-weight: 700;
	white-space: nowrap;
}
.action-trigger.is-sm {
	height: 34px;
	padding: 0 11px;
	border-radius: 9px;
	font-size: 12.5px;
}
.action-trigger.is-md {
	height: 40px;
	padding: 0 14px;
	border-radius: 10px;
	font-size: 13.5px;
}
.action-trigger.is-lg {
	height: 46px;
	padding: 0 16px;
	border-radius: 12px;
	font-size: 13.5px;
}
.action-trigger .ms {
	font-size: 18px;
}
.action-trigger.is-sm .ms {
	font-size: 16px;
}
.action-trigger .caret-ico {
	font-size: 17px;
	margin-left: -2px;
}
.action-popover {
	position: absolute;
	top: calc(100% + 6px);
	right: 0;
	z-index: 45;
	min-width: 210px;
	background: #ffffff;
	border: 1px solid #e2e8f0;
	border-radius: 12px;
	box-shadow: 0 12px 28px rgba(15, 23, 42, 0.12);
	padding: 6px;
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.action-divider {
	height: 1px;
	background: #eef2f7;
	margin: 4px 6px;
}
.action-item {
	display: flex;
	align-items: center;
	gap: 8px;
	width: 100%;
	padding: 9px 10px;
	border: none;
	border-radius: 8px;
	background: transparent;
	color: #0f172a;
	font: inherit;
	font-size: 13px;
	font-weight: 600;
	text-align: left;
	cursor: pointer;
}
.action-item:hover:not(:disabled) {
	background: #f1f5f9;
}
.action-item:disabled {
	opacity: 0.5;
	cursor: not-allowed;
}
.action-item .ms {
	font-size: 17px;
	color: #475569;
}
</style>
