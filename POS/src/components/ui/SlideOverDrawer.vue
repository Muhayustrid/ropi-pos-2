<template>
	<Teleport to="body">
		<div
			:ref="(el) => { backdropRef = el }"
			class="slide-drawer-backdrop"
			:class="{ 'is-mobile-sheet': isMobileSheet }"
			v-bind="$attrs"
			role="dialog"
			aria-modal="true"
			:aria-label="title"
			@click.self="handleClose"
		>
			<div
				:ref="(el) => { panelRef = el }"
				class="slide-drawer-panel"
				:class="[
					sizeClass,
					{
						'is-sheet-expanded': isMobileSheet && sheetDrag.isExpanded.value,
						'is-sheet-dragging': isMobileSheet && sheetDrag.isDragging.value,
					},
				]"
				:style="sheetDrag.sheetStyle.value"
			>
				<button
					type="button"
					class="drawer-sheet-handle"
					data-sheet-handle
					:aria-expanded="String(sheetDrag.isExpanded.value)"
					:aria-label="t('common.sheetDragHandle')"
					@click="sheetDrag.toggleExpanded($event)"
					@pointerdown="sheetDrag.handlePointerDown"
					@pointermove="sheetDrag.handlePointerMove"
					@pointerup="sheetDrag.handlePointerUp"
					@pointercancel="sheetDrag.handlePointerCancel"
					@lostpointercapture="sheetDrag.handlePointerCancel"
				>
					<span aria-hidden="true" />
				</button>
				<header
					class="drawer-head"
					@pointerdown="sheetDrag.handlePointerDown"
					@pointermove="sheetDrag.handlePointerMove"
					@pointerup="sheetDrag.handlePointerUp"
					@pointercancel="sheetDrag.handlePointerCancel"
					@lostpointercapture="sheetDrag.handlePointerCancel"
				>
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
import { computed, onBeforeUnmount, onMounted, ref } from "vue"
import { useDraggableSheet } from "@/composables/useDraggableSheet"
import { t } from "@/utils/i18n"

defineOptions({ inheritAttrs: false })

const MOBILE_SHEET_QUERY = "(max-width: 767px)"

const props = defineProps({
	title: { type: String, required: true },
	size: { type: String, default: "medium" },
	busy: { type: Boolean, default: false },
})

const emit = defineEmits(["close"])

const backdropRef = ref(null)
const panelRef = ref(null)
const mediaQuery = globalThis.matchMedia?.(MOBILE_SHEET_QUERY)
const isMobileSheet = ref(Boolean(mediaQuery?.matches))

const sizeClass = computed(() =>
	props.size === "large" ? "is-large" : "is-medium",
)

function handleClose() {
	if (!props.busy) {
		emit("close")
	}
}

const sheetDrag = useDraggableSheet({
	sheetRef: panelRef,
	backdropRef,
	isOpen: true,
	enabled: () =>
		isMobileSheet.value &&
		!props.busy &&
		!(globalThis.__ropiPos2DialogStack?.length > 0),
	onClose: handleClose,
	initialHeightRatio: 0.82,
	fullHeightRatio: 1,
	dismissThresholdPx: 100,
	dismissVelocity: 0.55,
	expandDeltaPx: 48,
})

function syncMobileQuery() {
	isMobileSheet.value = Boolean(mediaQuery?.matches)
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
	mediaQuery?.addEventListener?.("change", syncMobileQuery)
})

onBeforeUnmount(() => {
	document.removeEventListener("keydown", onKeydown)
	mediaQuery?.removeEventListener?.("change", syncMobileQuery)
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
.drawer-sheet-handle {
	display: none;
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
@keyframes slideDrawerSheetUp {
	from {
		transform: translateY(32px);
		opacity: 0.7;
	}
	to {
		transform: translateY(0);
		opacity: 1;
	}
}
@media (max-width: 767px) {
	.slide-drawer-backdrop {
		align-items: flex-end;
		justify-content: center;
	}
	.slide-drawer-panel,
	.slide-drawer-panel.is-large {
		width: 100%;
		height: 82dvh;
		max-height: 82dvh;
		border-radius: 20px 20px 0 0;
		box-shadow: 0 -20px 50px rgba(15, 23, 42, 0.22);
		animation: slideDrawerSheetUp 280ms var(--ease-drawer, cubic-bezier(0.32, 0.72, 0, 1));
	}
	.slide-drawer-panel.is-sheet-expanded {
		height: 100dvh !important;
		max-height: 100dvh !important;
		border-radius: 0 !important;
		padding-top: env(safe-area-inset-top, 0px);
	}
	.slide-drawer-panel.is-sheet-dragging {
		transition: none !important;
	}
	.drawer-sheet-handle {
		position: relative;
		display: flex;
		align-items: center;
		justify-content: center;
		width: 100%;
		height: 32px;
		padding: 10px 0 6px;
		border: 0;
		background: transparent;
		cursor: grab;
		touch-action: none;
		flex-shrink: 0;
	}
	.drawer-sheet-handle::before {
		content: "";
		position: absolute;
		inset: -6px 0;
	}
	.drawer-sheet-handle:active {
		cursor: grabbing;
	}
	.drawer-sheet-handle span {
		width: 40px;
		height: 4px;
		border-radius: 999px;
		background: #cbd5e1;
	}
	.drawer-head {
		padding: 4px 16px 12px;
		touch-action: none;
	}
	.drawer-close-btn {
		width: 44px;
		height: 44px;
		border-radius: 12px;
	}
	.drawer-body {
		padding: 14px 16px calc(20px + env(safe-area-inset-bottom, 0px));
	}
	.drawer-footer {
		padding: 12px 16px calc(12px + env(safe-area-inset-bottom, 0px));
	}
}
@media (prefers-reduced-motion: reduce) {
	.slide-drawer-panel {
		animation: none !important;
	}
}
</style>
