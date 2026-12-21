<template>
	<CashierDialog
		v-if="open"
		form-sheet
		size="compact"
		role="alertdialog"
		:title="t('recovery.title')"
		:busy="busy"
		@close="closeDialog"
	>
		<div class="recovery-body">
			<NoticeBanner
				v-if="!attemptCleared"
				type="warning"
				:inline="true"
				:dismissible="false"
				:message="t('recovery.warningBanner')"
			/>

			<NoticeBanner
				v-if="errorMessage"
				type="error"
				:inline="true"
				:dismissible="false"
				:message="errorMessage"
			/>

			<NoticeBanner
				v-if="infoMessage"
				type="info"
				:inline="true"
				:dismissible="false"
				:message="infoMessage"
			/>

			<NoticeBanner
				v-if="attemptCleared"
				type="info"
				:inline="true"
				:dismissible="false"
				:message="t('recovery.clearedInfo')"
			/>

			<dl v-if="displayedAttempt" class="recovery-meta">
				<div class="recovery-meta-row">
					<dt>{{ t("recovery.requestIdLabel") }}</dt>
					<dd class="recovery-req-id">{{ displayedAttempt.client_request_id || "-" }}</dd>
				</div>
				<div v-if="formattedCreatedAt" class="recovery-meta-row">
					<dt>{{ t("recovery.createdAtLabel") }}</dt>
					<dd class="tabular-nums">{{ formattedCreatedAt }}</dd>
				</div>
				<div class="recovery-meta-row">
					<dt>{{ t("recovery.totalLabel") }}</dt>
					<dd class="tabular-nums">{{ formatRupiah(displayedAttempt.total) }}</dd>
				</div>
				<div class="recovery-meta-row">
					<dt>{{ t("recovery.itemCountLabel") }}</dt>
					<dd class="tabular-nums">
						{{ t("recovery.itemCountValue", { count: Number(displayedAttempt.item_count || 0) }) }}
					</dd>
				</div>
				<div class="recovery-meta-row">
					<dt>{{ t("recovery.paymentMethodLabel") }}</dt>
					<dd>{{ displayedAttempt.payment_method_name || "-" }}</dd>
				</div>
			</dl>
		</div>

		<template #footer>
			<button
				v-if="attemptCleared"
				type="button"
				class="btn btn-primary action-btn"
				data-recovery-dismiss
				@click="closeDialog"
			>
				{{ t("common.close") }}
			</button>
			<template v-else>
				<button
					type="button"
					class="btn btn-danger action-btn"
					data-recovery-cancel
					:disabled="busy || !attempt"
					@click="handleCancelAttempt"
				>
					{{ activeAction === "cancel" ? t("recovery.cancelling") : t("recovery.cancel") }}
				</button>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-recovery-check
					:disabled="busy || !attempt"
					@click="handleCheckStatus"
				>
					<span class="ms" aria-hidden="true">refresh</span>
					<span>{{ activeAction === "check" ? t("recovery.checking") : t("recovery.checkStatus") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-recovery-retry
					:disabled="busy || !attempt"
					@click="handleRetrySubmit"
				>
					<span class="ms" aria-hidden="true">replay</span>
					<span>{{ activeAction === "retry" ? t("recovery.retrying") : t("recovery.retry") }}</span>
				</button>
			</template>
		</template>
	</CashierDialog>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { useCartStore } from "@/stores/cart"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"

const props = defineProps({
	open: { type: Boolean, default: false },
	outlet: { type: String, default: "" },
	attempt: { type: Object, default: null },
})

const emit = defineEmits(["update:open", "recovered", "cancelled"])

const cart = useCartStore()

const activeAction = ref("")
const errorMessage = ref("")
const infoMessage = ref("")
const attemptCleared = ref(false)
const clearedSnapshot = ref(null)

let actionSeq = 0

const busy = computed(() => Boolean(activeAction.value))
const displayedAttempt = computed(() => props.attempt || clearedSnapshot.value)
const formattedCreatedAt = computed(() =>
	formatDateTime(displayedAttempt.value?.created_at),
)

async function handleCheckStatus() {
	if (busy.value || !props.outlet || !props.attempt || attemptCleared.value) {
		return
	}
	const seq = actionSeq
	const targetOutlet = props.outlet
	const targetAttempt = props.attempt
	startAction("check")
	try {
		const res = await callMethod("ropi_pos_2.api.cashier.check_order_attempt", {
			outlet: targetOutlet,
			client_request_id: targetAttempt.client_request_id,
		})
		if (seq !== actionSeq) {
			return
		}
		if (res?.found && res.order) {
			completeRecovery(targetOutlet, res.order)
		} else if (res && res.found === false) {
			infoMessage.value = t("recovery.notFoundInfo")
		} else {
			errorMessage.value = t("recovery.checkFailed")
		}
	} catch (error) {
		if (seq !== actionSeq) {
			return
		}
		errorMessage.value = error?.message || t("recovery.checkFailed")
	} finally {
		finishAction(seq)
	}
}

async function handleRetrySubmit() {
	if (busy.value || !props.outlet || !props.attempt || attemptCleared.value) {
		return
	}
	const seq = actionSeq
	const targetOutlet = props.outlet
	const targetAttempt = props.attempt
	startAction("retry")
	try {
		const res = await callMethod("ropi_pos_2.api.cashier.submit_order", {
			outlet: targetOutlet,
			payload: targetAttempt.payload,
		})
		if (seq !== actionSeq) {
			return
		}
		if (!res?.order) {
			throw new Error(t("recovery.retryFailed"))
		}
		completeRecovery(targetOutlet, res.order)
	} catch (error) {
		if (seq !== actionSeq) {
			return
		}
		if (isDefinitiveClientError(error?.status)) {
			// Clear the rejected attempt so cashier cannot loop on a permanently invalid payload.
			clearedSnapshot.value = targetAttempt
			cart.clearPendingAttempt(targetOutlet)
			attemptCleared.value = true
			errorMessage.value = error?.message || t("recovery.retryRejected")
		} else {
			errorMessage.value = error?.message || t("recovery.retryFailed")
		}
	} finally {
		finishAction(seq)
	}
}

async function handleCancelAttempt() {
	if (busy.value || !props.outlet || !props.attempt || attemptCleared.value) {
		return
	}
	const seq = actionSeq
	const targetOutlet = props.outlet
	const targetAttempt = props.attempt
	startAction("cancel")
	try {
		// Always verify against the server before clearing a pending attempt.
		const res = await callMethod("ropi_pos_2.api.cashier.check_order_attempt", {
			outlet: targetOutlet,
			client_request_id: targetAttempt.client_request_id,
		})
		if (seq !== actionSeq) {
			return
		}
		if (res?.found && res.order) {
			completeRecovery(targetOutlet, res.order)
		} else if (res && res.found === false) {
			cart.clearPendingAttempt(targetOutlet)
			emit("cancelled")
			emit("update:open", false)
		} else {
			errorMessage.value = t("recovery.cancelCheckFailed")
		}
	} catch (error) {
		if (seq !== actionSeq) {
			return
		}
		errorMessage.value = error?.message || t("recovery.cancelCheckFailed")
	} finally {
		finishAction(seq)
	}
}

function completeRecovery(targetOutlet, order) {
	cart.clearPendingAttempt(targetOutlet)
	cart.clearCart()
	emit("recovered", order)
	emit("update:open", false)
}

function startAction(name) {
	activeAction.value = name
	errorMessage.value = ""
	infoMessage.value = ""
}

function finishAction(seq) {
	if (seq === actionSeq) {
		activeAction.value = ""
	}
}

function closeDialog() {
	if (busy.value) {
		return
	}
	if (attemptCleared.value) {
		emit("cancelled")
	}
	emit("update:open", false)
}

function resetState() {
	actionSeq += 1
	activeAction.value = ""
	errorMessage.value = ""
	infoMessage.value = ""
	attemptCleared.value = false
	clearedSnapshot.value = null
}

function isDefinitiveClientError(status) {
	// Treat HTTP 408 Request Timeout as ambiguous so the pending attempt stays recoverable.
	return typeof status === "number" && status >= 400 && status < 500 && status !== 408
}

watch(
	() => [props.open, props.outlet, props.attempt?.client_request_id || ""],
	([isOpen, outlet, reqId], prev = []) => {
		const [wasOpen, prevOutlet] = prev
		// Keep the 4xx rejection notice visible after clearing cart.pendingAttempt turns prop null.
		if (isOpen && wasOpen && outlet === prevOutlet && !reqId && attemptCleared.value) {
			return
		}
		resetState()
	},
	{ immediate: true },
)
</script>

<style scoped>
.recovery-body {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.recovery-meta {
	margin: 0;
	padding: 12px 14px;
	border-radius: 12px;
	background: var(--v2-bg, #f7f9fc);
	border: 1px solid var(--v2-border, #e8eef6);
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.recovery-meta-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 12px;
	font-size: 13.5px;
}
.recovery-meta-row dt {
	color: var(--v2-muted, #64748b);
	flex-shrink: 0;
}
.recovery-meta-row dd {
	margin: 0;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	text-align: right;
	overflow-wrap: anywhere;
}
.recovery-req-id {
	font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
	font-size: 12.5px;
}
.action-btn {
	min-height: 40px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
}
.btn-danger {
	background: #b91c1c;
	color: #ffffff;
	border: 1px solid #b91c1c;
}
.btn-danger:hover:not(:disabled) {
	background: #991b1b;
}
.btn-danger:disabled {
	opacity: 0.55;
	cursor: not-allowed;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.action-btn {
		min-height: 44px;
		flex: 1 1 auto;
	}
}
</style>
