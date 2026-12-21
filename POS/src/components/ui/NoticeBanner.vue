<template>
	<div
		v-if="inline"
		class="notice-inline"
		:class="`notice-inline-${type}`"
		:role="type === 'error' ? 'alert' : 'status'"
	>
		<div class="notice-inline-body">
			<strong v-if="resolvedTitle">{{ resolvedTitle }}: </strong>
			<span>{{ displayMessage }}</span>
		</div>
		<button
			v-if="dismissible"
			type="button"
			class="notice-inline-close"
			:aria-label="resolvedCloseLabel"
			@click="$emit('close')"
		>
			<span class="ms" aria-hidden="true">close</span>
		</button>
	</div>

	<Teleport
		v-else
		to="body"
		:disabled="withinDialog || (!isProminent && !mobile)"
	>
		<div
			:class="isProminent ? 'toast-backdrop' : 'notice-toast-container'"
			@click.self="isProminent && $emit('close')"
			@keydown="onNoticeKeydown"
		>
			<div
				class="toast"
				:class="[`toast-${type}`, { 'toast-prominent': isProminent }]"
				:role="
					isProminent ? 'alertdialog' : type === 'error' ? 'alert' : 'status'
				"
				:aria-modal="isProminent ? 'true' : undefined"
				:aria-labelledby="isProminent ? titleId : undefined"
				:aria-describedby="isProminent ? messageId : undefined"
				@keydown="onNoticeKeydown"
			>
				<div class="toast-icon">
					<svg
						width="20"
						height="20"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="2.5"
						stroke-linecap="round"
						aria-hidden="true"
					>
						<template v-if="type === 'error'">
							<path d="M18 6 6 18M6 6l12 12" />
						</template>
						<template v-else>
							<circle cx="12" cy="12" r="10" />
							<path d="M12 8v4m0 4h.01" />
						</template>
					</svg>
				</div>
				<div class="toast-body">
					<div :id="isProminent ? titleId : undefined" class="toast-title">
						{{ resolvedTitle }}
					</div>
					<div :id="isProminent ? messageId : undefined" class="toast-message">
						{{ displayMessage }}
					</div>
					<button
						v-if="isProminent"
						ref="ackButton"
						type="button"
						class="toast-ack"
						@click="$emit('close')"
					>
						{{ resolvedAckLabel }}
					</button>
				</div>
				<button
					v-if="!isProminent && dismissible"
					type="button"
					class="toast-close"
					:aria-label="resolvedCloseLabel"
					@click="$emit('close')"
				>
					<span class="ms" aria-hidden="true">close</span>
				</button>
			</div>
		</div>
	</Teleport>
</template>

<script setup>
import {
	computed,
	nextTick,
	onBeforeUnmount,
	onMounted,
	ref,
	useId,
	watch,
} from "vue"
import { t } from "@/utils/i18n"

const props = defineProps({
	message: { type: String, required: true },
	type: { type: String, default: "info" },
	duration: { type: Number, default: 4000 },
	prominent: { type: Boolean, default: undefined },
	inline: { type: Boolean, default: false },
	dismissible: { type: Boolean, default: true },
	withinDialog: Boolean,
	acknowledgeLabel: { type: String, default: "" },
	closeLabel: { type: String, default: "" },
	titles: { type: Object, default: () => ({}) },
})

const emit = defineEmits(["close"])

const media = globalThis.matchMedia?.("(max-width: 767px)")
const mobile = ref(Boolean(media?.matches))
const ackButton = ref(null)
const uid = useId()
const titleId = `notice-title-${uid}`
const messageId = `notice-message-${uid}`

const displayMessage = computed(() =>
	String(props.message || "").replace(/<[^>]+>/g, "").trim(),
)
const resolvedTitle = computed(() => {
	const defaults = {
		error: t("notice.error"),
		success: t("notice.success"),
		warning: t("notice.warning"),
		info: t("notice.info"),
	}
	return props.titles[props.type] || defaults[props.type] || defaults.info
})
const resolvedAckLabel = computed(
	() => props.acknowledgeLabel || t("notice.acknowledge"),
)
const resolvedCloseLabel = computed(() => props.closeLabel || t("notice.close"))
const isProminent = computed(
	() =>
		!props.inline &&
		(props.prominent ??
			(!mobile.value && (props.type === "error" || props.type === "warning"))),
)
const effectiveDuration = computed(() =>
	props.duration === 4000 && mobile.value && props.type === "error"
		? 8000
		: props.duration,
)

let timer
let previousFocus

function onViewportChange(event) {
	mobile.value = event.matches
}

function onNoticeKeydown(event) {
	if (!isProminent.value || event.defaultPrevented) {
		return
	}
	if (event.key === "Escape") {
		event.preventDefault()
		event.stopPropagation()
		emit("close")
	}
}

function onDocumentKeydown(event) {
	onNoticeKeydown(event)
}

function startTimer() {
	if (!props.inline && effectiveDuration.value > 0) {
		timer = setTimeout(() => emit("close"), effectiveDuration.value)
	}
}

function releaseFocus() {
	if (previousFocus?.isConnected && typeof previousFocus.focus === "function") {
		previousFocus.focus()
	}
	previousFocus = null
}

onMounted(() => {
	if (props.inline) {
		return
	}
	media?.addEventListener?.("change", onViewportChange)
	document.addEventListener("keydown", onDocumentKeydown, true)
	if (isProminent.value) {
		previousFocus = document.activeElement
		nextTick(() => ackButton.value?.focus())
	} else {
		startTimer()
	}
})

watch(isProminent, (prominentNow) => {
	clearTimeout(timer)
	if (prominentNow) {
		previousFocus = document.activeElement
		nextTick(() => ackButton.value?.focus())
	} else {
		releaseFocus()
		startTimer()
	}
})

onBeforeUnmount(() => {
	media?.removeEventListener?.("change", onViewportChange)
	document.removeEventListener("keydown", onDocumentKeydown, true)
	clearTimeout(timer)
	releaseFocus()
})
</script>

<style scoped>
.notice-inline {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 10px 14px;
	border-radius: 12px;
	border: 1px solid var(--v2-border, #e8eef6);
	font-size: 13px;
	line-height: 1.4;
}
.notice-inline-info {
	background: var(--primary-light, #eaf2fb);
	border-color: #bfdaf5;
	color: var(--primary-dark, #005ba6);
}
.notice-inline-success {
	background: #ecfdf3;
	border-color: #bbf7d0;
	color: #15803d;
}
.notice-inline-warning {
	background: #fef3c7;
	border-color: #fcd34d;
	color: #92400e;
}
.notice-inline-error {
	background: #fef2f2;
	border-color: #fecaca;
	color: #b91c1c;
}
.notice-inline-close {
	flex: 0 0 auto;
	min-width: 40px;
	min-height: 40px;
	border: 0;
	border-radius: 8px;
	background: transparent;
	color: inherit;
	cursor: pointer;
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.notice-toast-container {
	position: fixed;
	right: 24px;
	bottom: 24px;
	z-index: 1001;
	max-width: calc(100vw - 32px);
	pointer-events: none;
}
.toast {
	width: 420px;
	max-width: calc(100vw - 32px);
	pointer-events: auto;
}
.toast-body {
	flex: 1;
	min-width: 0;
	overflow-wrap: anywhere;
}
.toast-close {
	width: 44px;
	height: 44px;
	display: grid;
	place-items: center;
}
.toast-title {
	font-size: 14px;
	font-weight: 600;
	color: var(--text, #0f172a);
}
.toast-message {
	font-size: 13px;
	color: var(--v2-muted, #64748b);
	margin-top: 2px;
}
.toast-backdrop {
	position: fixed;
	inset: 0;
	z-index: 1000;
	display: flex;
	align-items: center;
	justify-content: center;
	padding: 16px;
	background: rgba(15, 23, 42, 0.45);
}
.toast-prominent {
	width: min(480px, calc(100vw - 32px));
	min-width: 0;
	padding: 20px 22px;
	gap: 14px;
}
.toast-ack {
	width: 100%;
	min-height: 48px;
	margin-top: 16px;
	padding: 0 18px;
	border: none;
	border-radius: 10px;
	background: var(--primary, #0070cc);
	color: #fff;
	font: inherit;
	font-size: 15px;
	font-weight: 600;
	cursor: pointer;
}
.toast-ack:hover {
	background: var(--primary-dark, #005ba6);
}
.toast-ack:focus-visible {
	outline: 3px solid rgba(0, 112, 204, 0.35);
	outline-offset: 2px;
}
@media (max-width: 767px) {
	.notice-inline-close {
		min-width: 44px;
		min-height: 44px;
	}
	.notice-toast-container {
		top: calc(env(safe-area-inset-top) + 12px);
		bottom: auto;
		right: 16px;
		left: 16px;
	}
	.notice-toast-container .toast {
		width: 100%;
		min-width: 0;
	}
}
</style>
