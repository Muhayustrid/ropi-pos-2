<template>
	<Teleport to="body">
		<div
			class="slide-drawer-backdrop"
			v-bind="$attrs"
			role="dialog"
			aria-modal="true"
			:aria-label="title"
			@click.self="handleClose"
		>
			<div class="slide-drawer-panel" :class="sizeClass">
				<header class="drawer-head">
					<h2 class="drawer-title">{{ title }}</h2>
					<button
						type="button"
						class="drawer-close-btn"
						data-drawer-close
						:disabled="busy"
						:aria-label="t('common.close')"
						@click="handleClose"
					>
						<span class="ms" aria-hidden="true">close</span>
					</button>
				</header>

				<div class="drawer-body">
					<slot />
				</div>

				<footer v-if="$slots.footer" class="drawer-footer">
					<slot name="footer" />
				</footer>
			</div>
		</div>
	</Teleport>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted } from "vue"
import { t } from "@/utils/i18n"

defineOptions({ inheritAttrs: false })

const props = defineProps({
	title: { type: String, required: true },
	size: { type: String, default: "medium" },
	busy: { type: Boolean, default: false },
})

const emit = defineEmits(["close"])

const sizeClass = computed(() =>
	props.size === "large" ? "is-large" : "is-medium",
)

function handleClose() {
	if (!props.busy) {
		emit("close")
	}
}

function onKeydown(event) {
	if (event.key !== "Escape" || event.defaultPrevented) {
		return
	}
	// Do not dismiss the drawer while a top modal (e.g. Void/Return/ConfirmDialog) is active.
	if (globalThis.__ropiPos2DialogStack?.length) {
		return
	}
	handleClose()
}

onMounted(() => {
	document.addEventListener("keydown", onKeydown)
})

onBeforeUnmount(() => {
	document.removeEventListener("keydown", onKeydown)
})
</script>

<style scoped>
.slide-drawer-backdrop {
	position: fixed;
	inset: 0;
	z-index: 120;
	background: rgba(15, 23, 42, 0.45);
	backdrop-filter: blur(3px);
	-webkit-backdrop-filter: blur(3px);
	display: flex;
	justify-content: flex-end;
	animation: slideDrawerFadeIn 180ms var(--ease-out, cubic-bezier(0.23, 1, 0.32, 1));
}
.slide-drawer-panel {
	width: min(480px, 100vw);
	height: 100dvh;
	max-height: 100%;
	background: #ffffff;
	box-shadow: -12px 0 36px rgba(15, 23, 42, 0.14);
	display: flex;
	flex-direction: column;
	overflow: hidden;
	animation: slideDrawerIn 260ms var(--ease-drawer, cubic-bezier(0.32, 0.72, 0, 1));
}
@keyframes slideDrawerFadeIn {
	from {
		opacity: 0;
	}
	to {
		opacity: 1;
	}
}
@keyframes slideDrawerIn {
	from {
		transform: translateX(100%);
	}
	to {
		transform: translateX(0);
	}
}
@media (prefers-reduced-motion: reduce) {
	.slide-drawer-backdrop,
	.slide-drawer-panel {
		animation: none;
	}
}
.slide-drawer-panel.is-large {
	width: min(560px, 100vw);
}
.drawer-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 18px 20px 14px;
	border-bottom: 1px solid #f1f5f9;
	flex-shrink: 0;
}
.drawer-title {
	margin: 0;
	font-size: 17px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.drawer-close-btn {
	width: 34px;
	height: 34px;
	border: none;
	border-radius: 10px;
	background: #f1f5f9;
	color: #475569;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
	flex-shrink: 0;
}
.drawer-close-btn:hover:not(:disabled) {
	background: #e2e8f0;
	color: #0f172a;
}
.drawer-close-btn .ms {
	font-size: 18px;
}
.drawer-body {
	flex: 1;
	min-height: 0;
	overflow-y: auto;
	overscroll-behavior: contain;
	-webkit-overflow-scrolling: touch;
	padding: 16px 20px calc(24px + env(safe-area-inset-bottom, 0px));
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.drawer-footer {
	padding: 14px 20px calc(14px + env(safe-area-inset-bottom, 0px));
	border-top: 1px solid #f1f5f9;
	display: flex;
	flex-direction: column;
	gap: 8px;
	flex-shrink: 0;
	background: #ffffff;
}
</style>
