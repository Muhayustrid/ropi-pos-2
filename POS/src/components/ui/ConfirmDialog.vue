<template>
	<CashierDialog
		:title="title"
		size="compact"
		role="alertdialog"
		:busy="loading"
		:inline="inline"
		:described-by="messageId"
		@close="!loading && emit('close')"
	>
		<div class="confirm-dialog-strip" :class="tone === 'danger' ? 'is-danger' : 'is-info'">
			<span class="confirm-dialog-icon" aria-hidden="true">
				<span class="ms">{{ tone === "danger" ? "warning" : "info" }}</span>
			</span>
			<p :id="messageId" class="confirm-dialog-message">{{ displayMessage }}</p>
		</div>
		<template #footer>
			<button
				type="button"
				class="btn btn-secondary confirm-btn"
				data-confirm-cancel
				:disabled="loading"
				@click="!loading && emit('close')"
			>
				{{ resolvedCancelLabel }}
			</button>
			<button
				type="button"
				class="btn confirm-btn"
				:class="[
					tone === 'danger' ? 'btn-danger' : 'btn-primary',
					{ 'is-loading': loading },
				]"
				data-confirm
				:disabled="loading"
				:aria-busy="loading ? 'true' : undefined"
				@click="!loading && emit('confirm')"
			>
				<span
					v-if="loading"
					class="confirm-spinner"
					data-confirm-spinner
					aria-hidden="true"
				/>
				{{ loading ? resolvedLoadingLabel : resolvedConfirmLabel }}
			</button>
		</template>
	</CashierDialog>
</template>

<script setup>
import { computed, useId } from "vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import { t } from "@/utils/i18n"

const props = defineProps({
	title: { type: String, required: true },
	message: { type: String, default: "" },
	confirmLabel: { type: String, default: "" },
	cancelLabel: { type: String, default: "" },
	tone: { type: String, default: "primary" },
	loading: { type: Boolean, default: false },
	loadingLabel: { type: String, default: "" },
	inline: { type: Boolean, default: false },
})

const emit = defineEmits(["confirm", "close"])

const messageId = useId()
const resolvedConfirmLabel = computed(
	() => props.confirmLabel || t("common.continue"),
)
const resolvedCancelLabel = computed(
	() => props.cancelLabel || t("common.cancel"),
)
const resolvedLoadingLabel = computed(
	() => props.loadingLabel || t("common.sending"),
)
const displayMessage = computed(() =>
	String(props.message || "").replace(/<[^>]+>/g, "").trim(),
)
</script>

<style scoped>
.confirm-dialog-strip {
	display: flex;
	align-items: flex-start;
	gap: 12px;
	padding: 12px 14px;
	border-radius: 12px;
	border: 1px solid #dbeafe;
	background: #f0f7ff;
}
.confirm-dialog-strip.is-danger {
	border-color: #fecaca;
	background: #fef2f2;
}
.confirm-dialog-icon {
	width: 34px;
	height: 34px;
	border-radius: 9px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
	background: #dbeafe;
	color: var(--primary, #0070cc);
}
.confirm-dialog-strip.is-danger .confirm-dialog-icon {
	background: #fee2e2;
	color: #dc2626;
}
.confirm-dialog-icon .ms {
	font-size: 20px;
}
.confirm-dialog-message {
	margin: 2px 0 0;
	font-size: 14px;
	line-height: 1.5;
	color: var(--v2-ink, #0f172a);
}
.confirm-btn {
	min-height: 42px;
	padding: 0 18px;
}
.confirm-spinner {
	display: inline-block;
	width: 14px;
	height: 14px;
	border: 2px solid color-mix(in srgb, currentColor 30%, transparent);
	border-top-color: currentColor;
	border-radius: 50%;
	animation: confirm-spin 0.7s linear infinite;
}
@keyframes confirm-spin {
	to {
		transform: rotate(360deg);
	}
}
@media (max-width: 767px) {
	.confirm-btn {
		min-height: 44px;
	}
}
@media (prefers-reduced-motion: reduce) {
	.confirm-spinner {
		animation-duration: 2.4s;
	}
}
</style>
