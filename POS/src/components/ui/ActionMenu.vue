<template>
	<div ref="rootEl" class="action-menu-wrap">
		<button
			type="button"
			class="btn btn-secondary btn-icon action-menu-trigger"
			data-action-menu-trigger
			aria-haspopup="menu"
			:aria-expanded="String(open)"
			:aria-label="resolvedLabel"
			:title="resolvedLabel"
			:disabled="disabled || !visibleItems.length"
			@click="toggle"
		>
			<span class="ms" aria-hidden="true">more_vert</span>
		</button>

		<Transition name="pn-popover">
			<div
				v-if="open"
				class="action-menu-dropdown"
				role="menu"
				data-action-menu
			>
				<button
					v-for="item in visibleItems"
					:key="item.key"
					type="button"
					role="menuitem"
					class="action-menu-item"
					:class="{ 'is-danger': item.tone === 'danger' }"
					:disabled="disabled || Boolean(item.disabled)"
					v-bind="item.attrs || {}"
					@click="handleSelect(item)"
				>
					<span v-if="item.icon" class="ms action-menu-item-icon" aria-hidden="true">
						{{ item.icon }}
					</span>
					<span class="action-menu-item-label">{{ item.label }}</span>
				</button>
			</div>
		</Transition>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { t } from "@/utils/i18n"

const props = defineProps({
	items: { type: Array, default: () => [] },
	disabled: { type: Boolean, default: false },
	label: { type: String, default: "" },
})

const emit = defineEmits(["select"])

const rootEl = ref(null)
const open = ref(false)

const visibleItems = computed(() =>
	(Array.isArray(props.items) ? props.items : []).filter((item) => item && item.show !== false),
)
const resolvedLabel = computed(() => props.label || t("common.moreActions"))

function toggle() {
	if (props.disabled || !visibleItems.value.length) {
		return
	}
	open.value = !open.value
}

function close() {
	open.value = false
}

function handleSelect(item) {
	if (props.disabled || item.disabled) {
		return
	}
	close()
	emit("select", item.key)
	item.onClick?.()
}

function onPointerDown(event) {
	if (open.value && rootEl.value && !rootEl.value.contains(event.target)) {
		close()
	}
}

function onKeydown(event) {
	if (event.key === "Escape" && open.value) {
		event.preventDefault()
		event.stopPropagation()
		close()
	}
}

watch(
	() => props.disabled,
	(isDisabled) => {
		if (isDisabled) {
			close()
		}
	},
)

onMounted(() => {
	document.addEventListener("pointerdown", onPointerDown)
	document.addEventListener("keydown", onKeydown, true)
})

onBeforeUnmount(() => {
	document.removeEventListener("pointerdown", onPointerDown)
	document.removeEventListener("keydown", onKeydown, true)
})
</script>

<style scoped>
.action-menu-wrap {
	position: relative;
	display: inline-flex;
	flex-shrink: 0;
}
.action-menu-trigger {
	min-width: 40px;
	min-height: 40px;
	padding: 0;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	touch-action: manipulation;
}
.action-menu-dropdown {
	position: absolute;
	top: calc(100% + 6px);
	right: 0;
	z-index: 40;
	min-width: 196px;
	max-width: min(260px, calc(100vw - 32px));
	padding: 6px;
	border-radius: 12px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e2e8f0);
	box-shadow: 0 12px 32px rgba(15, 23, 42, 0.14);
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.action-menu-item {
	width: 100%;
	min-height: 40px;
	padding: 8px 10px;
	border: 0;
	border-radius: 8px;
	background: transparent;
	color: var(--v2-ink, #0f172a);
	font: inherit;
	font-size: 13.5px;
	font-weight: 600;
	text-align: left;
	display: flex;
	align-items: center;
	gap: 10px;
	cursor: pointer;
	touch-action: manipulation;
	transition: background-color 120ms ease, color 120ms ease;
}
.action-menu-item:disabled {
	opacity: 0.45;
	cursor: not-allowed;
}
.action-menu-item-icon {
	font-size: 18px;
	color: #475569;
	flex-shrink: 0;
}
.action-menu-item-label {
	flex: 1;
	min-width: 0;
	overflow-wrap: anywhere;
}
.action-menu-item.is-danger {
	color: #b91c1c;
}
.action-menu-item.is-danger .action-menu-item-icon {
	color: #dc2626;
}
@media (hover: hover) and (pointer: fine) {
	.action-menu-item:hover:not(:disabled) {
		background: #f1f5f9;
	}
	.action-menu-item.is-danger:hover:not(:disabled) {
		background: #fef2f2;
	}
}
@media (max-width: 767px) {
	.action-menu-trigger {
		min-width: 44px;
		min-height: 44px;
	}
	.action-menu-item {
		min-height: 44px;
	}
}
</style>
