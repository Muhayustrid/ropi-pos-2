<template>
	<div
		v-bind="$attrs"
		class="form-page-sheet"
		role="dialog"
		aria-modal="true"
		:aria-labelledby="`${uid}-title`"
	>
		<div class="fps-scroll">
			<div class="fps-card-shell" :style="{ maxWidth }">
				<header class="fps-header">
					<div class="fps-header-left">
						<button
							type="button"
							class="btn btn-secondary btn-icon fps-back-btn"
							data-sheet-back
							:disabled="busy"
							:aria-label="t('common.back')"
							@click="handleClose"
						>
							<span class="ms" aria-hidden="true">arrow_back</span>
						</button>
						<div class="fps-title-wrap">
							<h2 :id="`${uid}-title`" class="fps-title">{{ title }}</h2>
							<slot name="title-meta" />
						</div>
					</div>

					<div class="fps-header-actions">
						<slot name="actions">
							<button
								type="button"
								class="btn btn-secondary btn-icon fps-close-btn"
								data-sheet-close
								:disabled="busy"
								:aria-label="t('common.close')"
								@click="handleClose"
							>
								<span class="ms" aria-hidden="true">close</span>
							</button>
						</slot>
					</div>
				</header>

				<div class="fps-body">
					<slot />
				</div>
			</div>
		</div>
	</div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, useId } from "vue"
import { t } from "@/utils/i18n"

defineOptions({ inheritAttrs: false })

const props = defineProps({
	title: { type: String, required: true },
	busy: { type: Boolean, default: false },
	maxWidth: { type: String, default: "1080px" },
})

const emit = defineEmits(["close"])
const uid = useId()

function handleClose() {
	if (!props.busy) {
		emit("close")
	}
}

function onKeydown(event) {
	if (event.key !== "Escape" || event.defaultPrevented) {
		return
	}
	// Do not dismiss the underlying sheet while a top modal (e.g. ConfirmDialog) is active.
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
/* Full content-body sheet with a single unified card so header actions sit cleanly inside the card. */
.form-page-sheet {
	position: fixed;
	top: var(--header-height, 64px);
	right: 0;
	bottom: 0;
	left: var(--shell-sidebar-offset, var(--sidebar-width, 260px));
	z-index: 25;
	background: var(--v2-bg, #f7f9fc);
	display: flex;
	flex-direction: column;
	overflow: hidden;
	transition: left 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}
.fps-scroll {
	flex: 1;
	min-height: 0;
	display: flex;
	flex-direction: column;
	overflow: hidden;
	padding: 20px 24px calc(24px + env(safe-area-inset-bottom, 0px));
}
.fps-card-shell {
	width: 100%;
	margin: 0 auto;
	max-height: 100%;
	display: flex;
	flex-direction: column;
	overflow: hidden;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
}
.fps-header {
	flex-shrink: 0;
	position: relative;
	z-index: 2;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 16px 24px;
	background: var(--v2-surface, #ffffff);
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	flex-wrap: wrap;
}
.fps-header-left {
	display: flex;
	align-items: center;
	gap: 12px;
	min-width: 0;
	flex: 1 1 200px;
}
.fps-back-btn,
.fps-close-btn {
	min-width: 38px;
	min-height: 38px;
	justify-content: center;
	flex-shrink: 0;
}
.fps-title-wrap {
	display: flex;
	align-items: center;
	gap: 10px;
	min-width: 0;
	flex-wrap: wrap;
}
.fps-title {
	margin: 0;
	font-size: 18px;
	font-weight: 700;
	line-height: 1.25;
	color: var(--v2-ink, #0f172a);
}
.fps-header-actions {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
	flex-wrap: wrap;
}
.fps-body {
	flex: 1;
	min-height: 0;
	overflow-y: auto;
	-webkit-overflow-scrolling: touch;
	padding: 20px 24px 24px;
}

@media (max-width: 1023px) {
	.form-page-sheet {
		left: 0;
		top: calc(var(--header-height, 64px) + env(safe-area-inset-top, 0px));
	}
	.fps-scroll {
		padding: 12px 12px calc(16px + env(safe-area-inset-bottom, 0px));
	}
	.fps-header {
		padding: 12px 16px;
	}
	.fps-body {
		padding: 16px;
	}
}
@media (max-width: 640px) {
	.fps-card-shell {
		border-radius: 12px;
	}
	.fps-title {
		font-size: 16px;
	}
}
</style>
