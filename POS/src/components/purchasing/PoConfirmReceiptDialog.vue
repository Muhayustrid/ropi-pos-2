<template>
	<FormPageSheet
		max-width="760px"
		data-confirm-receipt-sheet
		:title="t('purchasing.confirmReceiptTitle', { no: po.po_no || po.name })"
		:busy="submitting || uploadingProof"
		@close="!submitting && !uploadingProof && emit('close')"
	>
		<template #actions>
			<button
				type="button"
				class="btn btn-secondary action-btn"
				:disabled="submitting || uploadingProof"
				@click="emit('close')"
			>
				{{ t("common.cancel") }}
			</button>
			<button
				type="submit"
				:form="`${uid}-confirm-form`"
				class="btn btn-primary action-btn"
				data-confirm-receipt-submit
				:disabled="submitting || uploadingProof"
			>
				<span class="ms" aria-hidden="true">check_circle</span>
				<span>{{ submitting ? t("purchasing.savingPo") : t("purchasing.confirmReceiptSubmit") }}</span>
			</button>
		</template>

		<form
			:id="`${uid}-confirm-form`"
			data-confirm-receipt-form
			class="dialog-form"
			@submit.prevent="handleSubmit"
		>
			<fieldset :disabled="submitting" class="dialog-fieldset">
				<NoticeBanner
					type="info"
					:inline="true"
					:dismissible="false"
					:message="t('purchasing.confirmReceiptHint')"
				/>

				<NoticeBanner
					v-if="displayError"
					type="error"
					:inline="true"
					:message="displayError"
					@close="localError = ''; emit('clear-error')"
				/>

				<div class="form-field">
					<label :for="`${uid}-date`" class="form-label">
						{{ t("purchasing.receiptDateLabel") }} <span class="required">*</span>
					</label>
					<input
						:id="`${uid}-date`"
						v-model="receiptDate"
						type="date"
						:max="maxToday"
						class="form-input field-control"
						data-confirm-date
					/>
				</div>

				<div class="items-section">
					<h3 class="section-heading">{{ t("purchasing.itemsHeading") }}</h3>
					<div
						v-for="(line, idx) in lines"
						:key="line.po_item_ref"
						class="item-row-card"
						data-confirm-row
					>
						<div class="item-meta">
							<strong class="cell-primary">{{ line.item_name_snapshot }}</strong>
							<div class="item-sub tabular-nums">
								<span>{{ t("purchasing.colQtyOrdered") }}: {{ formatQuantity(line.ordered) }}</span>
								<span>{{ t("purchasing.colQtyRemaining") }}: {{ formatQuantity(line.remaining) }} {{ line.unitLabel }}</span>
							</div>
						</div>
						<div class="item-qty-box">
							<label :for="`${uid}-qty-${idx}`" class="form-label">
								{{ t("purchasing.receiptQtyLabel") }}
							</label>
							<input
								:id="`${uid}-qty-${idx}`"
								v-model="line.qty"
								type="number"
								min="0"
								:max="line.remaining"
								step="any"
								class="form-input field-control tabular-nums"
								:data-confirm-qty="idx"
							/>
							<StatusBadge
								v-if="lineShortage(line) > 0"
								:label="t('purchasing.shortageBadge', { qty: formatQuantity(lineShortage(line)) })"
								tone="warning"
							/>
						</div>
					</div>
				</div>

				<div class="form-field">
					<label :for="`${uid}-notes`" class="form-label">
						{{ t("purchasing.confirmNotesLabel") }}
						<span v-if="hasShortage" class="required">*</span>
					</label>
					<textarea
						:id="`${uid}-notes`"
						v-model="notes"
						rows="3"
						class="form-input form-textarea"
						data-confirm-notes
						:placeholder="t('purchasing.confirmNotesPlaceholder')"
					/>
				</div>

				<div class="form-field">
					<label :for="`${uid}-proof`" class="form-label">
						{{ t("purchasing.receiptProofFileLabel") }}
					</label>
					<div class="proof-box">
						<input
							:id="`${uid}-proof`"
							type="file"
							class="proof-input"
							data-confirm-proof-input
							:accept="PROOF_ACCEPT"
							:disabled="uploadingProof || submitting"
							@change="handleProofPick"
						/>
						<p class="proof-hint">{{ t("purchasing.proofHint") }}</p>
						<div v-if="uploadingProof" class="proof-status">
							<span class="ms" aria-hidden="true">cloud_upload</span>
							<span>{{ t("purchasing.proofUploading") }}</span>
						</div>
						<div v-else-if="proofUrl" class="proof-selected">
							<span class="ms" aria-hidden="true">attach_file</span>
							<span class="proof-name">{{ proofFileName || proofUrl }}</span>
							<button
								type="button"
								class="btn btn-outline btn-sm"
								data-confirm-clear-proof
								@click="emit('clear-proof')"
							>
								{{ t("purchasing.proofClear") }}
							</button>
						</div>
					</div>
				</div>
			</fieldset>
		</form>
	</FormPageSheet>
</template>

<script setup>
import { computed, ref, useId } from "vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { t } from "@/utils/i18n"
import { formatQuantity, parseStrictNumber, roundQty, toFiniteNumber } from "@/utils/inventoryHelpers"
import { PROOF_ACCEPT, isIsoDate, todayIsoDate, validateProofFile } from "@/utils/purchasingHelpers"

const props = defineProps({
	po: { type: Object, required: true },
	submitting: { type: Boolean, default: false },
	uploadingProof: { type: Boolean, default: false },
	proofUrl: { type: String, default: "" },
	proofFileName: { type: String, default: "" },
	formError: { type: String, default: "" },
})

const emit = defineEmits(["upload-proof", "clear-proof", "clear-error", "submit", "close"])

const uid = useId()
const maxToday = computed(() => todayIsoDate())
const receiptDate = ref(todayIsoDate())
const notes = ref("")
const localError = ref("")

const lines = ref(
	(props.po?.items || [])
		.map((item) => {
			const ordered = toFiniteNumber(item.qty, 0)
			const received = toFiniteNumber(item.received_qty, 0)
			const remaining = Math.max(0, roundQty(ordered - received))
			return {
				po_item_ref: item.name,
				item_name_snapshot: item.item_name_snapshot || item.product,
				unitLabel: (item.purchase_uom || item.unit_name || "").trim(),
				ordered,
				remaining,
				qty: String(remaining),
			}
		})
		.filter((line) => line.remaining > 0),
)

const displayError = computed(() => localError.value || props.formError)

function parseLineQty(line) {
	const parsed = parseStrictNumber(line.qty)
	return parsed === null ? NaN : parsed
}

function lineShortage(line) {
	const qty = parseLineQty(line)
	if (!Number.isFinite(qty) || qty < 0) return 0
	return Math.max(0, roundQty(line.remaining - qty))
}

const hasShortage = computed(() => lines.value.some((line) => lineShortage(line) > 0))

function handleProofPick(event) {
	localError.value = ""
	emit("clear-error")
	const file = event?.target?.files?.[0]
	if (event?.target) event.target.value = ""
	if (!file) return
	const err = validateProofFile(file)
	if (err) {
		localError.value = err
		return
	}
	emit("upload-proof", file)
}

function handleSubmit() {
	if (props.submitting || props.uploadingProof) return
	localError.value = ""
	emit("clear-error")

	if (!isIsoDate(receiptDate.value)) {
		localError.value = t("purchasing.receiptDateRequired")
		return
	}
	if (receiptDate.value > maxToday.value) {
		localError.value = t("purchasing.receiptDateFutureError")
		return
	}

	const payloadItems = []
	for (const line of lines.value) {
		const qty = parseLineQty(line)
		if (!Number.isFinite(qty) || qty < 0) {
			localError.value = t("purchasing.receiptQtyInvalid", { name: line.item_name_snapshot })
			return
		}
		if (qty > line.remaining + 1e-9) {
			localError.value = t("purchasing.receiptQtyExceedsRemaining", {
				name: line.item_name_snapshot,
				qty: formatQuantity(qty),
				remaining: formatQuantity(line.remaining),
			})
			return
		}
		if (qty > 0) {
			payloadItems.push({ po_item_ref: line.po_item_ref, qty })
		}
	}

	if (!payloadItems.length) {
		localError.value = t("purchasing.receiptSelectAtLeastOne")
		return
	}
	if (hasShortage.value && !notes.value.trim()) {
		localError.value = t("purchasing.confirmNotesRequiredShortage")
		return
	}

	emit("submit", {
		purchase_order: props.po.name,
		receipt_date: receiptDate.value,
		notes: notes.value.trim(),
		proof_file: props.proofUrl || null,
		items: payloadItems,
	})
}
</script>

<style scoped>
.dialog-form,
.dialog-fieldset {
	display: flex;
	flex-direction: column;
	gap: 14px;
	border: none;
	margin: 0;
	padding: 0;
}
.items-section {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.section-heading {
	margin: 0;
	font-size: 14px;
	font-weight: 700;
	color: #0f172a;
}
.item-row-card {
	border: 1px solid #e2e8f0;
	border-radius: 12px;
	padding: 12px 14px;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 14px;
	flex-wrap: wrap;
	background: #ffffff;
}
.item-meta {
	display: flex;
	flex-direction: column;
	gap: 4px;
	min-width: 180px;
	flex: 1;
}
.item-sub {
	display: flex;
	gap: 12px;
	font-size: 12.5px;
	color: #64748b;
	flex-wrap: wrap;
}
.item-qty-box {
	display: flex;
	flex-direction: column;
	gap: 4px;
	width: 160px;
}
.proof-box {
	border: 1px dashed #cbd5e1;
	border-radius: 10px;
	padding: 12px;
	background: #f8fafc;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.proof-hint {
	margin: 0;
	font-size: 12px;
	color: #64748b;
}
.proof-status,
.proof-selected {
	display: flex;
	align-items: center;
	gap: 8px;
	font-size: 13px;
}
.proof-name {
	flex: 1;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
</style>
