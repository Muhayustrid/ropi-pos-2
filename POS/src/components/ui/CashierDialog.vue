<template>
	<Teleport to="body" :disabled="inline">
		<div
			v-bind="$attrs"
			class="cashier-modal-backdrop"
			:class="{
				'drawer-backdrop': size === 'drawer',
				'compact-backdrop': size === 'compact',
				'form-sheet-backdrop': isSheet,
			}"
			@click.self="requestClose"
			@keydown="handleKeydown"
		>
			<section
				ref="panel"
				class="cashier-modal-window"
				:class="[size, { 'form-sheet': isSheet, 'form-sheet-full': expanded }]"
				:style="dragStyle"
				:role="role"
				aria-modal="true"
				:aria-labelledby="titleId"
				:aria-describedby="describedBy || undefined"
				tabindex="-1"
			>
				<button
					v-if="isSheet"
					type="button"
					class="form-sheet-handle"
					:aria-expanded="expanded"
					:aria-controls="bodyId"
					:aria-label="
						expanded ? t('common.collapsePanel') : t('common.expandPanel')
					"
					@click="toggleSheet"
					@pointerdown="startDrag"
					@pointermove="moveDrag"
					@pointerup="finishDrag"
					@pointercancel="cancelDrag"
				>
					<span aria-hidden="true" />
				</button>
				<div class="cashier-modal-header">
					<div :id="titleId" class="cashier-modal-title">{{ title }}</div>
					<button
						v-if="!footerClose && dismissible"
						type="button"
						class="cashier-modal-close"
						:aria-label="resolvedCloseLabel"
						:disabled="busy"
						@click="requestClose"
					>
						<span class="ms" aria-hidden="true">close</span>
					</button>
				</div>
				<slot name="before-body" />
				<div :id="bodyId" ref="bodyEl" class="cashier-modal-body">
					<slot />
				</div>
				<div v-if="$slots.footer" class="cashier-modal-footer">
					<slot name="footer" />
				</div>
			</section>
		</div>
	</Teleport>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, useId } from "vue"
import { useFormSheetLayout } from "@/composables/useFormSheetLayout"
import { t } from "@/utils/i18n"

defineOptions({ inheritAttrs: false })

const FOCUSABLE_SELECTOR =
	'button:not(:disabled), a[href], input:not(:disabled):not([type="hidden"]), select:not(:disabled), textarea:not(:disabled), [tabindex="0"]'

const props = defineProps({
	title: { type: String, required: true },
	size: {
		type: String,
		default: "medium",
		validator: (value) =>
			["compact", "medium", "large", "drawer"].includes(value),
	},
	formSheet: { type: Boolean, default: false },
	inline: { type: Boolean, default: false },
	dismissible: { type: Boolean, default: true },
	busy: { type: Boolean, default: false },
	closeLabel: { type: String, default: "" },
	footerClose: { type: Boolean, default: false },
	role: { type: String, default: "dialog" },
	describedBy: { type: String, default: "" },
})

const emit = defineEmits(["close"])

const panel = ref(null)
const bodyEl = ref(null)
const titleId = useId()
const bodyId = `${titleId}-body`
const touchLayout = useFormSheetLayout()
const isSheet = computed(
	() =>
		props.formSheet &&
		props.dismissible &&
		touchLayout.value &&
		props.size !== "drawer",
)
const resolvedCloseLabel = computed(() => props.closeLabel || t("common.close"))
// Scoped non-dismissible gates stay below global body modals and leave shell navigation reachable.
const managesDialogStack = !(props.inline && !props.dismissible)

const expanded = ref(false)
const dragOffset = ref(0)
let dragOrigin
let dragPointer
let startHeight
let ignoreClick = false
let opener

// Global stack ensures Escape closes only the topmost dialog even when focus is on <body>.
globalThis.__ropiPos2DialogStack ??= []
const dialogStack = globalThis.__ropiPos2DialogStack
const stackToken = {}

const dragStyle = computed(() => {
	if (!isSheet.value || !dragOffset.value) {
		return null
	}
	return dragOffset.value < 0
		? { "--form-sheet-drag-height": `${startHeight - dragOffset.value}px` }
		: { transform: `translateY(${dragOffset.value}px)` }
})

function isTopDialog() {
	return managesDialogStack ? dialogStack.at(-1) === stackToken : dialogStack.length === 0
}

function requestClose() {
	if (!props.dismissible || props.busy || !isTopDialog()) {
		return
	}
	emit("close")
}

function onDocumentKeydown(event) {
	if (!props.dismissible || event.key !== "Escape" || !isTopDialog() || event.defaultPrevented) {
		return
	}
	if (panel.value?.contains(event.target)) {
		return
	}
	event.stopPropagation()
	requestClose()
}

function handleKeydown(event) {
	if (!isTopDialog() || event.defaultPrevented) {
		return
	}
	if (event.key === "Escape") {
		if (!props.dismissible) {
			return
		}
		event.stopPropagation()
		requestClose()
		return
	}
	if (!managesDialogStack || event.key !== "Tab" || !panel.value) {
		return
	}
	const controls = [...panel.value.querySelectorAll(FOCUSABLE_SELECTOR)]
	if (!controls.length) {
		event.preventDefault()
		return
	}
	const first = controls[0]
	const last = controls.at(-1)
	if (
		event.shiftKey &&
		(document.activeElement === first || document.activeElement === panel.value)
	) {
		event.preventDefault()
		last.focus()
	} else if (
		!event.shiftKey &&
		(document.activeElement === last || document.activeElement === panel.value)
	) {
		event.preventDefault()
		first.focus()
	}
}

function startDrag(event) {
	if (event.button !== 0 || !isTopDialog() || dragOrigin !== undefined) {
		return
	}
	dragOrigin = event.clientY
	startHeight = panel.value?.getBoundingClientRect().height || 0
	dragPointer = event.pointerId
	ignoreClick = false
	event.currentTarget.setPointerCapture?.(dragPointer)
}

function moveDrag(event) {
	if (dragOrigin === undefined || event.pointerId !== dragPointer) {
		return
	}
	const delta = event.clientY - dragOrigin
	if (Math.abs(delta) > 8) {
		ignoreClick = true
	}
	dragOffset.value = expanded.value ? Math.max(0, delta) : delta
}

function cancelDrag() {
	dragOrigin = undefined
	dragPointer = undefined
	dragOffset.value = 0
}

function finishDrag(event) {
	if (dragOrigin === undefined || event.pointerId !== dragPointer) {
		return
	}
	const delta = event.clientY - dragOrigin
	cancelDrag()
	if (Math.abs(delta) > 8) {
		ignoreClick = true
	}
	if (!isTopDialog()) {
		return
	}
	if (delta <= -64) {
		expanded.value = true
	} else if (delta >= 64 && expanded.value) {
		expanded.value = false
	} else if (delta >= 96) {
		requestClose()
	}
}

function toggleSheet(event) {
	if (!isTopDialog()) {
		return
	}
	if (!ignoreClick || event.detail === 0) {
		expanded.value = !expanded.value
	}
	ignoreClick = false
}

function scrollToTop() {
	if (bodyEl.value) {
		bodyEl.value.scrollTop = 0
	}
}

defineExpose({ scrollToTop })

onMounted(() => {
	opener = document.activeElement
	if (managesDialogStack) {
		dialogStack.push(stackToken)
		document.addEventListener("keydown", onDocumentKeydown)
		panel.value?.focus()
	} else if (dialogStack.length === 0) {
		panel.value?.focus()
	}
})

onBeforeUnmount(() => {
	if (managesDialogStack) {
		document.removeEventListener("keydown", onDocumentKeydown)
		const idx = dialogStack.indexOf(stackToken)
		if (idx >= 0) {
			dialogStack.splice(idx, 1)
		}
	}
	if (opener?.isConnected && typeof opener.focus === "function") {
		opener.focus()
	}
})
</script>

<style scoped>
.cashier-modal-backdrop {
	background: rgba(15, 23, 42, 0.45);
	backdrop-filter: blur(3px);
	-webkit-backdrop-filter: blur(3px);
	animation: pn-dialog-fade 180ms var(--ease-out, cubic-bezier(0.23, 1, 0.32, 1));
}
.cashier-modal-window {
	border: 1px solid #e2e8f0;
	border-radius: 18px;
	box-shadow: 0 24px 64px rgba(15, 23, 42, 0.2);
	animation: pn-dialog-in 220ms var(--ease-out, cubic-bezier(0.23, 1, 0.32, 1));
}
.drawer-backdrop {
	justify-content: flex-end;
	padding: 0;
}
.cashier-modal-window.compact {
	width: min(460px, calc(100vw - 24px));
	max-width: 460px;
	max-height: calc(100dvh - 24px);
	display: flex;
	flex-direction: column;
}
.cashier-modal-window.medium {
	width: min(680px, calc(100vw - 24px));
	max-width: 680px;
	max-height: calc(100dvh - 24px);
	display: flex;
	flex-direction: column;
}
.cashier-modal-window.large {
	width: min(860px, calc(100vw - 48px));
	max-width: 860px;
	max-height: calc(100dvh - 48px);
	display: flex;
	flex-direction: column;
}
.cashier-modal-window.drawer {
	width: min(100%, 520px);
	max-width: none;
	height: 100dvh;
	max-height: none;
	border-radius: 0;
	animation: none;
	display: flex;
	flex-direction: column;
}
.cashier-modal-body {
	flex: 1;
	min-height: 0;
	overflow-y: auto;
	overscroll-behavior: contain;
	-webkit-overflow-scrolling: touch;
}
.cashier-modal-close {
	min-width: 40px;
	min-height: 40px;
	flex-shrink: 0;
}
.cashier-modal-footer :deep(> button) {
	min-height: 42px;
}
.cashier-modal-footer :deep(> button.btn-secondary:first-child),
.cashier-modal-footer :deep(> button.btn-cancel:first-child) {
	margin-right: auto;
}
@keyframes pn-dialog-fade {
	from {
		opacity: 0;
	}
	to {
		opacity: 1;
	}
}
@keyframes pn-dialog-in {
	from {
		opacity: 0;
		transform: translateY(10px) scale(0.975);
	}
	to {
		opacity: 1;
		transform: translateY(0) scale(1);
	}
}
.form-sheet-backdrop {
	align-items: flex-end !important;
	justify-content: center;
	padding: 0 !important;
}
.cashier-modal-window.form-sheet {
	display: flex;
	flex-direction: column;
	width: 100% !important;
	max-width: none !important;
	height: var(--form-sheet-drag-height, auto) !important;
	max-height: min(var(--form-sheet-drag-height, 86dvh), 100dvh) !important;
	border-radius: 18px 18px 0 0 !important;
	overflow: hidden;
	animation: pn-sheet-up 240ms var(--ease-drawer, cubic-bezier(0.32, 0.72, 0, 1));
}
@keyframes pn-sheet-up {
	from {
		transform: translateY(28px);
		opacity: 0.7;
	}
	to {
		transform: translateY(0);
		opacity: 1;
	}
}
.cashier-modal-window.form-sheet-full {
	height: 100dvh !important;
	max-height: 100dvh !important;
	border-radius: 0 !important;
}
.form-sheet-handle {
	display: grid;
	place-items: center;
	flex: 0 0 36px;
	width: 100%;
	border: 0;
	background: transparent;
	cursor: grab;
	touch-action: none;
}
.form-sheet-handle span {
	width: 44px;
	height: 4px;
	border-radius: 2px;
	background: #94a3b8;
	opacity: 0.45;
}
@media (max-width: 767px) {
	.cashier-modal-close {
		min-width: 44px;
		min-height: 44px;
	}
	.cashier-modal-footer {
		flex-wrap: wrap;
		gap: 10px;
		padding-bottom: calc(14px + env(safe-area-inset-bottom, 0px));
	}
	.cashier-modal-footer :deep(> button) {
		min-height: 44px;
	}
}
@media (prefers-reduced-motion: reduce) {
	.cashier-modal-backdrop,
	.cashier-modal-window,
	.cashier-modal-window.form-sheet {
		animation: none;
	}
}
</style>
