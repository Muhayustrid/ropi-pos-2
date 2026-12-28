<template>
	<Teleport to="body">
		<div
			v-bind="$attrs"
			class="stock-modal-backdrop"
			:class="{ 'is-fullscreen': maximized }"
			role="dialog"
			aria-modal="true"
			:aria-label="title"
			@click.self="handleClose"
		>
			<section class="stock-modal-panel" :class="{ 'is-fullscreen': maximized }">
				<header class="stock-modal-head">
					<div class="stock-modal-head-main">
						<slot name="header">
							<h2 class="stock-modal-title">{{ title }}</h2>
						</slot>
					</div>

					<div class="stock-modal-head-actions">
						<slot name="header-actions" />
						<button
							type="button"
							class="modal-pill-btn desktop-only-btn"
							data-modal-maximize
							:aria-pressed="String(maximized)"
							@click="maximized = !maximized"
						>
							<svg
								v-if="!maximized"
								width="14"
								height="14"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								stroke-width="2"
								stroke-linecap="round"
								stroke-linejoin="round"
								aria-hidden="true"
							>
								<polyline points="15 3 21 3 21 9" />
								<polyline points="9 21 3 21 3 15" />
								<line x1="21" y1="3" x2="14" y2="10" />
								<line x1="3" y1="21" x2="10" y2="14" />
							</svg>
							<svg
								v-else
								width="14"
								height="14"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								stroke-width="2"
								stroke-linecap="round"
								stroke-linejoin="round"
								aria-hidden="true"
							>
								<polyline points="4 14 10 14 10 20" />
								<polyline points="20 10 14 10 14 4" />
								<line x1="14" y1="10" x2="21" y2="3" />
								<line x1="3" y1="21" x2="10" y2="14" />
							</svg>
							<span>{{ maximized ? t("inventory.modalMinimize") : t("inventory.modalMaximize") }}</span>
						</button>
						<button
							type="button"
							class="modal-pill-btn"
							data-drawer-close
							:disabled="busy"
							:aria-label="t('common.close')"
							@click="handleClose"
						>
							<span class="ms" aria-hidden="true">close</span>
							<span>{{ t("common.close") }}</span>
						</button>
					</div>
				</header>

				<div class="stock-modal-body">
					<slot />
				</div>

				<footer v-if="$slots.footer" class="stock-modal-footer">
					<slot name="footer" />
				</footer>
			</section>
		</div>
	</Teleport>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue"
import { t } from "@/utils/i18n"

defineOptions({ inheritAttrs: false })

const props = defineProps({
	title: { type: String, required: true },
	busy: { type: Boolean, default: false },
	initialMaximized: { type: Boolean, default: true },
})

const emit = defineEmits(["close"])
const maximized = ref(props.initialMaximized)

function handleClose() {
	if (!props.busy) {
		emit("close")
	}
}

function onKeydown(event) {
	if (event.key === "Escape") {
		handleClose()
	}
}

onMounted(() => {
	document.addEventListener("keydown", onKeydown)
})

onBeforeUnmount(() => {
	document.removeEventListener("keydown", onKeydown)
})
</script>

<style scoped>
.stock-modal-backdrop {
	position: fixed;
	inset: 0;
	z-index: 120;
	background: rgba(15, 23, 42, 0.42);
	backdrop-filter: blur(2px);
	display: flex;
	align-items: center;
	justify-content: center;
	padding: 20px;
}
.stock-modal-backdrop.is-fullscreen {
	padding: 0;
}
.stock-modal-panel {
	width: min(940px, 100%);
	max-height: min(88dvh, 100%);
	background: #ffffff;
	border-radius: 16px;
	box-shadow: 0 24px 60px rgba(15, 23, 42, 0.2);
	display: flex;
	flex-direction: column;
	overflow: hidden;
}
.stock-modal-panel.is-fullscreen {
	width: 100vw;
	height: 100dvh;
	max-height: 100dvh;
	border-radius: 0;
	box-shadow: none;
}
.stock-modal-head {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 16px;
	padding: 18px 24px 16px;
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	background: #ffffff;
	flex-shrink: 0;
}
.stock-modal-head-main {
	flex: 1 1 auto;
	min-width: 0;
}
.stock-modal-title {
	margin: 0;
	font-size: 20px;
	font-weight: 700;
	line-height: 1.3;
	color: var(--v2-ink, #0f172a);
}
.stock-modal-head-actions {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
	flex-wrap: wrap;
}
.modal-pill-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	min-height: 36px;
	padding: 0 12px;
	border-radius: 8px;
	border: 1px solid var(--v2-border, #dbe3ef);
	background: #ffffff;
	color: var(--v2-ink, #1e293b);
	font-size: 13px;
	font-weight: 600;
	cursor: pointer;
	transition: background-color 0.14s ease, border-color 0.14s ease;
}
.modal-pill-btn:hover:not(:disabled) {
	background: #f8fafc;
	border-color: #cbd5e1;
}
.modal-pill-btn .ms {
	font-size: 16px;
}
.stock-modal-body {
	flex: 1;
	min-height: 0;
	overflow-y: auto;
	overscroll-behavior: contain;
	-webkit-overflow-scrolling: touch;
	padding: 20px 24px calc(28px + env(safe-area-inset-bottom, 0px));
	display: flex;
	flex-direction: column;
	gap: 18px;
}
.stock-modal-footer {
	padding: 14px 24px;
	border-top: 1px solid var(--v2-border, #e8eef6);
	display: flex;
	align-items: center;
	justify-content: flex-end;
	gap: 10px;
	flex-shrink: 0;
	background: #ffffff;
}

@media (max-width: 768px) {
	.stock-modal-backdrop {
		padding: 0;
	}
	.stock-modal-panel {
		width: 100vw;
		height: 100dvh;
		border-radius: 0;
		box-shadow: none;
	}
	.desktop-only-btn {
		display: none;
	}
	.stock-modal-head {
		padding: 14px 16px;
	}
	.stock-modal-body {
		padding: 16px 16px calc(32px + env(safe-area-inset-bottom, 0px));
	}
}
</style>
