<template>
	<CashierDialog
		v-if="open"
		ref="dialogRef"
		:class="{ 'shift-mandatory-backdrop': isMandatoryOpen }"
		:form-sheet="!isMandatoryOpen"
		:inline="inline"
		:dismissible="!isMandatoryOpen"
		:size="mode === 'open' ? 'compact' : 'medium'"
		:title="dialogTitle"
		:busy="submitting || printing || joining"
		@close="closeDialog"
	>
		<div v-if="closedShift" class="closed-step">
			<div class="closed-banner" :class="{ 'is-print-failed': Boolean(printError) }">
				<span class="ms closed-icon" aria-hidden="true">
					{{ printError ? "warning" : "check_circle" }}
				</span>
				<div>
					<strong>
						{{ printError ? t("shifts.printRecoveryTitle") : t("shifts.closedSuccessTitle") }}
					</strong>
					<p>
						{{
							printError
								? t("shifts.printRecoveryBody")
								: t("shifts.closedSuccessBody", { name: closedShiftDisplayName })
						}}
					</p>
				</div>
			</div>

			<NoticeBanner
				v-if="printError"
				type="error"
				:inline="true"
				data-print-recovery-panel
				:message="printError"
				@close="printError = ''"
			/>

			<ShiftSummaryMetrics :shift="closedShift" :show-closing-result="true" />
		</div>

		<div v-else-if="mode === 'open'" class="dialog-form">
			<NoticeBanner
				v-if="errorMessage"
				type="error"
				:inline="true"
				:message="errorMessage"
				@close="errorMessage = ''"
			/>

			<div v-if="loadingOpeningContext" class="loading-box" data-opening-context-loading>
				{{ t("common.loading") }}
			</div>

			<div v-else-if="occupiedShift" class="occupied-card" data-occupied-shift-card>
				<div class="occupied-head">
					<span class="ms" aria-hidden="true">lock_clock</span>
					<div>
						<strong>{{ t("shifts.occupiedTitle") }}</strong>
						<p>
							{{
								t("shifts.occupiedBy", {
									cashier: occupiedShift.cashier_name || occupiedShift.cashier,
									label: occupiedShift.shift_label || occupiedShift.shift_slot || t("shell.shiftDefaultLabel"),
								})
							}}
						</p>
					</div>
				</div>
				<div v-if="canJoinOccupied" class="occupied-actions">
					<button
						type="button"
						class="btn btn-primary action-btn"
						data-join-active-shift
						:disabled="joining"
						@click="submitJoin"
					>
						<span class="ms" aria-hidden="true">lock_open</span>
						<span>{{ joining ? t("shifts.joining") : t("shifts.joinShiftAction") }}</span>
					</button>
				</div>
				<p v-else class="occupied-hint">{{ t("shifts.occupiedBlockedHint") }}</p>
			</div>

			<form
				v-else
				:id="formId"
				data-shift-form
				class="dialog-form"
				@submit.prevent="submitOpen"
			>
				<div v-if="showHandoverCard" class="handover-card" data-handover-card>
					<div class="handover-copy">
						<span class="handover-caption">{{ t("shifts.handoverTitle") }}</span>
						<div class="handover-main">
							<strong class="handover-amount tabular-nums">
								{{ formatRupiah(handoverInfo.closing_cash) }}
							</strong>
							<span v-if="handoverMeta" class="handover-meta">{{ handoverMeta }}</span>
						</div>
					</div>
					<button
						v-if="handoverDiff !== 0"
						type="button"
						class="btn btn-secondary btn-sm handover-use-btn"
						data-use-handover-cash
						@click="applyHandoverCash"
					>
						{{ t("shifts.handoverUseBtn") }}
					</button>
				</div>

				<NoticeBanner
					v-if="transferredDraftsCount > 0"
					type="info"
					:inline="true"
					:dismissible="false"
					data-transferred-drafts-notice
					:message="t('shifts.transferredDraftsInfo', { count: transferredDraftsCount })"
				/>

				<div v-if="shiftSlots.length" class="form-field" data-shift-slots-section>
					<span class="form-label">{{ t("shifts.slotLabel") }}</span>
					<div class="slot-grid">
						<button
							v-for="slot in shiftSlots"
							:key="slot.slot_name"
							type="button"
							class="slot-card"
							:class="{ 'is-selected': selectedSlot === slot.slot_name }"
							:data-shift-slot="slot.slot_name"
							:aria-pressed="String(selectedSlot === slot.slot_name)"
							@click="selectShiftSlot(slot)"
						>
							<span class="slot-name">{{ slot.slot_name }}</span>
							<small v-if="slot.start_time && slot.end_time" class="slot-time tabular-nums">
								{{ slot.start_time }} - {{ slot.end_time }}
							</small>
							<span v-if="slot.is_suggested" class="slot-suggested-chip">
								{{ t("shifts.slotSuggested") }}
							</span>
						</button>
					</div>
				</div>

				<div class="form-field">
					<label :for="openingCashId" class="form-label">
						{{ t("shifts.openingCashLabel") }}
						<span v-if="isOpeningCashRequired" class="required">*</span>
					</label>
					<IndonesianNumberInput
						:id="openingCashId"
						v-model="openingCash"
						class="field-control"
						data-opening-cash
					/>
					<div
						v-if="showHandoverCard && handoverDiff !== null && handoverDiff !== 0"
						class="live-diff-row"
						data-handover-diff
					>
						<span>{{ t("shifts.handoverDiffLabel") }}</span>
						<strong class="tabular-nums" :class="toneClassForValue(handoverDiff)">
							{{ formatSignedRupiah(handoverDiff) }}
						</strong>
					</div>
				</div>
			</form>
		</div>

		<div v-else class="dialog-form">
			<NoticeBanner
				v-if="errorMessage"
				type="error"
				:inline="true"
				:message="errorMessage"
				@close="errorMessage = ''"
			/>

			<div v-if="loadingSummary" class="loading-box">
				{{ t("common.loading") }}
			</div>

			<template v-else-if="summary">
				<NoticeBanner
					v-if="mode === 'force-close'"
					type="warning"
					:inline="true"
					:dismissible="false"
					:message="
						t('shifts.forceCloseWarning', {
							name: summary.cashier_name || summary.cashier,
						})
					"
				/>

				<ShiftSummaryMetrics :shift="summary" />

				<div
					v-if="summaryCashExpenses.length || canRecordShiftExpense"
					class="collapsible-card"
					data-closing-expenses-list
				>
					<div class="collapsible-head-static">
						<span>{{ t("shifts.cashExpensesHeading", { count: summaryCashExpenses.length }) }}</span>
						<div class="expense-head-right">
							<strong v-if="summaryCashExpenses.length" class="tabular-nums">
								-{{ formatRupiah(summary.total_cash_expenses) }}
							</strong>
							<button
								v-if="canRecordShiftExpense"
								type="button"
								class="btn btn-secondary btn-sm expense-toggle-btn"
								data-toggle-shift-expense
								:aria-expanded="String(expenseFormOpen)"
								:disabled="expenseSaving"
								@click="toggleShiftExpenseForm"
							>
								<span class="ms" aria-hidden="true">{{ expenseFormOpen ? "close" : "add" }}</span>
								<span>{{ expenseFormOpen ? t("common.cancel") : t("shifts.recordExpenseBtn") }}</span>
							</button>
						</div>
					</div>
					<NoticeBanner
						v-if="expenseNotice"
						type="success"
						:inline="true"
						class="expense-inline-banner"
						data-shift-expense-notice
						:message="expenseNotice"
						@close="expenseNotice = ''"
					/>
					<div v-if="expenseFormOpen && canRecordShiftExpense" class="shift-expense-form" data-shift-expense-form>
						<NoticeBanner
							v-if="expenseError"
							type="error"
							:inline="true"
							:message="expenseError"
							@close="expenseError = ''"
						/>
						<p v-if="!shiftExpenseCategories.length" class="field-hint">
							{{ t("shifts.expenseNoCategory") }}
						</p>
						<template v-else>
							<div class="expense-grid">
								<div class="form-field">
									<label :for="expenseCatId" class="form-label">
										{{ t("shifts.expenseCategoryLabel") }} <span class="required">*</span>
									</label>
									<select
										:id="expenseCatId"
										v-model="expenseCategory"
										class="form-input form-select field-control"
										data-shift-expense-category
										:disabled="expenseSaving"
									>
										<option
											v-for="cat in shiftExpenseCategories"
											:key="cat.name"
											:value="cat.name"
										>
											{{ cat.category_name }}
										</option>
									</select>
								</div>
								<div class="form-field">
									<label :for="expenseAmountId" class="form-label">
										{{ t("shifts.expenseAmountLabel") }} <span class="required">*</span>
									</label>
									<IndonesianNumberInput
										:id="expenseAmountId"
										v-model="expenseAmount"
										class="field-control"
										data-shift-expense-amount
										:disabled="expenseSaving"
									/>
								</div>
							</div>
							<div class="form-field">
								<label :for="expenseDescId" class="form-label">
									{{ t("shifts.expenseDescLabel") }} <span class="required">*</span>
								</label>
								<input
									:id="expenseDescId"
									v-model="expenseDescription"
									type="text"
									maxlength="160"
									class="form-input field-control"
									data-shift-expense-desc
									:disabled="expenseSaving"
									:placeholder="t('shifts.expenseDescPlaceholder')"
									@keydown.enter.prevent="submitShiftExpense"
								/>
							</div>
							<div class="expense-form-actions">
								<button
									type="button"
									class="btn btn-primary btn-sm"
									data-shift-expense-submit
									:disabled="expenseSaving"
									@click="submitShiftExpense"
								>
									<span class="ms" aria-hidden="true">save</span>
									<span>{{ expenseSaving ? t("shifts.expenseSaving") : t("shifts.expenseSaveBtn") }}</span>
								</button>
							</div>
						</template>
					</div>
					<ul v-if="summaryCashExpenses.length" class="mini-list">
						<li v-for="exp in summaryCashExpenses" :key="exp.name" class="mini-list-row">
							<span>{{ exp.description }} <small>({{ exp.category_name }})</small></span>
							<strong class="tabular-nums">{{ formatRupiah(exp.amount) }}</strong>
						</li>
					</ul>
				</div>

				<div v-if="summaryOrders.length" class="collapsible-card">
					<button
						type="button"
						class="collapsible-toggle"
						data-closing-orders-toggle
						:aria-expanded="String(ordersExpanded)"
						@click="ordersExpanded = !ordersExpanded"
					>
						<span>{{ t("shifts.ordersCollapsible", { count: summaryOrders.length }) }}</span>
						<span class="ms" aria-hidden="true">
							{{ ordersExpanded ? "expand_less" : "expand_more" }}
						</span>
					</button>
					<ul v-if="ordersExpanded" class="mini-list" data-closing-orders-list>
						<li v-for="ord in summaryOrders" :key="ord.name" class="mini-list-row">
							<span class="tabular-nums">
								{{ ord.order_no || ord.name }}
								<small>{{ ord.payment_method_name || ord.status }}</small>
							</span>
							<strong class="tabular-nums">{{ formatRupiah(ord.grand_total) }}</strong>
						</li>
					</ul>
				</div>

				<div v-if="pendingDrafts.length" class="pending-drafts-card" data-pending-drafts-panel>
					<div class="pending-drafts-head">
						<span class="ms" aria-hidden="true">receipt_long</span>
						<div>
							<strong>{{ t("shifts.pendingDraftsTitle", { count: pendingDrafts.length }) }}</strong>
							<p>{{ t("shifts.pendingDraftsBody") }}</p>
						</div>
					</div>
					<ul class="mini-list">
						<li v-for="draft in pendingDrafts" :key="draft.name" class="mini-list-row">
							<span>{{ draft.table_label || draft.buyer_name || draft.order_no }}</span>
							<strong class="tabular-nums">{{ formatRupiah(draft.grand_total) }}</strong>
						</li>
					</ul>
					<div class="draft-action-group" role="radiogroup" :aria-label="t('shifts.pendingDraftsBody')">
						<button
							type="button"
							class="btn btn-sm draft-action-btn"
							:class="draftAction === 'transfer_next_shift' ? 'btn-primary' : 'btn-secondary'"
							data-draft-action="transfer_next_shift"
							:aria-pressed="String(draftAction === 'transfer_next_shift')"
							@click="draftAction = 'transfer_next_shift'"
						>
							{{ t("shifts.draftActionTransfer") }}
						</button>
						<button
							type="button"
							class="btn btn-sm draft-action-btn"
							:class="draftAction === 'cancel_all' ? 'btn-danger' : 'btn-secondary'"
							data-draft-action="cancel_all"
							:aria-pressed="String(draftAction === 'cancel_all')"
							@click="draftAction = 'cancel_all'"
						>
							{{ t("shifts.draftActionCancelAll") }}
						</button>
					</div>
				</div>

				<form
					:id="formId"
					data-shift-form
					class="dialog-form"
					@submit.prevent="submitClose"
				>
					<div class="form-field">
						<label :for="closingCashId" class="form-label">
							{{ t("shifts.closingCashLabel") }} <span class="required">*</span>
						</label>
						<IndonesianNumberInput
							:id="closingCashId"
							v-model="closingCash"
							class="field-control"
							data-closing-cash
						/>
						<div v-if="!isBlindClosing" class="live-diff-row" data-cash-diff>
							<span>{{ t("shifts.cashDiffLabel") }}</span>
							<strong class="tabular-nums" :class="diffToneClass">
								{{ formattedLiveDiff }}
							</strong>
						</div>
					</div>

					<div class="form-field">
						<label :for="closingNotesId" class="form-label">
							{{ t("shifts.closingNotesLabel") }}
							<span v-if="mode === 'force-close'" class="required">*</span>
						</label>
						<textarea
							:id="closingNotesId"
							v-model="closingNotes"
							rows="3"
							class="form-input form-textarea"
							data-closing-notes
							:aria-required="mode === 'force-close' ? 'true' : undefined"
							:aria-invalid="isForceCloseNotesMissing ? 'true' : undefined"
							:aria-describedby="
								isForceCloseNotesMissing ? closingNotesErrorId : undefined
							"
							:placeholder="
								mode === 'force-close'
									? t('shifts.closingNotesRequiredPlaceholder')
									: t('shifts.closingNotesPlaceholder')
							"
						/>
						<p
							v-if="isForceCloseNotesMissing"
							:id="closingNotesErrorId"
							class="field-hint-error"
						>
							{{ t("shifts.forceCloseNotesRequired") }}
						</p>
					</div>
				</form>
			</template>
		</div>

		<template #footer>
			<template v-if="closedShift">
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-close-after-shift
					:disabled="printing"
					@click="closeDialog"
				>
					{{ printError ? t("shifts.closeWithoutPrint") : t("common.close") }}
				</button>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-print-closing
					:disabled="printing"
					@click="handlePrintClosing"
				>
					<span class="ms" aria-hidden="true">print</span>
					<span>
						{{
							printing
								? t("shifts.printing")
								: printError
									? t("shifts.printRetry")
									: t("shifts.printClosing")
						}}
					</span>
				</button>
			</template>
			<template v-else-if="mode === 'open' && occupiedShift">
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="joining"
					@click="closeDialog"
				>
					{{ t("common.close") }}
				</button>
			</template>
			<template v-else>
				<button
					v-if="!isMandatoryOpen"
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="submitting"
					@click="closeDialog"
				>
					{{ t("common.cancel") }}
				</button>
				<button
					type="submit"
					:form="formId"
					class="btn action-btn"
					:class="[
						mode === 'force-close' ? 'btn-danger' : 'btn-primary',
						{ 'action-btn-full': isMandatoryOpen },
					]"
					data-shift-submit
					:disabled="submitDisabled"
				>
					{{ submitLabel }}
				</button>
			</template>
		</template>
	</CashierDialog>
</template>

<script setup>
import { computed, nextTick, ref, useId, watch } from "vue"
import { callGetMethod, callMethod } from "@/api/client"
import ShiftSummaryMetrics from "@/components/shifts/ShiftSummaryMetrics.vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"
import { getDevicePrintSettings, printShiftClosing } from "@/utils/print/printService"

const props = defineProps({
	open: { type: Boolean, default: false },
	mode: {
		type: String,
		default: "open",
		validator: (value) => ["open", "close", "force-close"].includes(value),
	},
	outlet: { type: String, default: "" },
	shift: { type: Object, default: null },
	openingContext: { type: Object, default: null },
	loadOpeningContext: { type: Boolean, default: false },
	mandatory: { type: Boolean, default: false },
	inline: { type: Boolean, default: false },
})

const emit = defineEmits(["update:open", "completed"])

const auth = useAuthStore()
const dialogRef = ref(null)
const formId = useId()
const openingCashId = `${formId}-opening-cash`
const closingCashId = `${formId}-closing-cash`
const closingNotesId = `${formId}-closing-notes`
const closingNotesErrorId = `${formId}-closing-notes-error`
const expenseCatId = `${formId}-expense-category`
const expenseAmountId = `${formId}-expense-amount`
const expenseDescId = `${formId}-expense-desc`

const openingCash = ref(0)
const shiftLabel = ref("")
const selectedSlot = ref("")
const fetchedOpeningCtx = ref(null)
const closingCash = ref(0)
const closingNotes = ref("")
const draftAction = ref("")
const ordersExpanded = ref(false)
const summary = ref(null)
const closedShift = ref(null)
const loadingOpeningContext = ref(false)
const loadingSummary = ref(false)
const submitting = ref(false)
const joining = ref(false)
const printing = ref(false)
const errorMessage = ref("")
const printError = ref("")
const expenseFormOpen = ref(false)
const expenseCategory = ref("")
const expenseAmount = ref("")
const expenseDescription = ref("")
const expenseSaving = ref(false)
const expenseError = ref("")
const expenseNotice = ref("")

let loadSeq = 0

const effectiveOpeningCtx = computed(() => props.openingContext || fetchedOpeningCtx.value)
const occupiedShift = computed(() => {
	const active = effectiveOpeningCtx.value?.active_shift
	if (!active || active.is_owner || active.is_joined) {
		return null
	}
	return active
})
const canJoinOccupied = computed(() => Boolean(effectiveOpeningCtx.value?.can_join))
const handoverInfo = computed(() => effectiveOpeningCtx.value?.handover || null)
const showHandoverCard = computed(
	() => Boolean(handoverInfo.value && Number(handoverInfo.value.closing_cash || 0) > 0),
)
const handoverMeta = computed(() => {
	if (!handoverInfo.value) {
		return ""
	}
	const parts = []
	const label = String(handoverInfo.value.shift_label || "").trim()
	if (label) {
		parts.push(/^shift\b/i.test(label) ? label : `Shift ${label}`)
	}
	const cashier = String(handoverInfo.value.cashier_name || handoverInfo.value.cashier || "").trim()
	if (cashier) {
		parts.push(cashier)
	}
	return parts.join(" · ")
})
const shiftSlots = computed(() =>
	Array.isArray(effectiveOpeningCtx.value?.slots) ? effectiveOpeningCtx.value.slots : [],
)
const selectedSlotObj = computed(
	() => shiftSlots.value.find((slot) => slot.slot_name === selectedSlot.value) || null,
)
const isOpeningCashRequired = computed(() =>
	Boolean(selectedSlotObj.value && Number(selectedSlotObj.value.require_opening_cash ?? 1) === 1),
)
const transferredDraftsCount = computed(() =>
	Number(effectiveOpeningCtx.value?.pending_transferred_drafts || 0),
)

const isMandatoryOpen = computed(
	() => props.mandatory && props.mode === "open" && !closedShift.value,
)
const isBlindClosing = computed(() => Boolean(summary.value?.blind_closing))
const summaryCashExpenses = computed(() =>
	Array.isArray(summary.value?.cash_expenses) ? summary.value.cash_expenses : [],
)
const shiftExpenseCategories = computed(() =>
	Array.isArray(summary.value?.expense_categories) ? summary.value.expense_categories : [],
)
const canRecordShiftExpense = computed(
	() =>
		props.mode === "close" &&
		Boolean(summary.value) &&
		summary.value?.status === "Open" &&
		auth.hasAnyCapability(["can_sell", "can_join_shift", "can_manage_expenses"]),
)
const summaryOrders = computed(() =>
	Array.isArray(summary.value?.orders) ? summary.value.orders : [],
)
const pendingDrafts = computed(() =>
	Array.isArray(summary.value?.pending_drafts) ? summary.value.pending_drafts : [],
)

const dialogTitle = computed(() => {
	if (closedShift.value) {
		return printError.value ? t("shifts.printRecoveryTitle") : t("shifts.closedSuccessTitle")
	}
	if (props.mode === "open") {
		return props.mandatory ? t("cashier.shiftGateTitle") : t("shifts.openTitle")
	}
	return props.mode === "force-close"
		? t("shifts.forceCloseTitle")
		: t("shifts.closeTitle")
})

const closedShiftDisplayName = computed(() => {
	const label = String(closedShift.value?.shift_label || closedShift.value?.shift_slot || "").trim()
	if (!label) {
		return t("shifts.unnamedLabel")
	}
	return /^shift\b/i.test(label) ? label : `Shift ${label}`
})

const handoverDiff = computed(() => {
	if (!handoverInfo.value) {
		return null
	}
	const current = parseNonNegativeCash(openingCash.value, !isOpeningCashRequired.value)
	if (current === null) {
		return null
	}
	return Math.round(current - Number(handoverInfo.value.closing_cash || 0))
})

const liveDiff = computed(() => {
	if (isBlindClosing.value) {
		return null
	}
	const actual = parseNonNegativeCash(closingCash.value, false)
	if (actual === null || !summary.value) {
		return null
	}
	return Math.round(actual - Number(summary.value.expected_cash || 0))
})

const formattedLiveDiff = computed(() => {
	if (liveDiff.value === null) {
		return "-"
	}
	return formatSignedRupiah(liveDiff.value)
})

const diffToneClass = computed(() => toneClassForValue(liveDiff.value))

const isForceCloseNotesMissing = computed(
	() => props.mode === "force-close" && !closingNotes.value.trim(),
)

const submitDisabled = computed(() => {
	if (submitting.value) {
		return true
	}
	if (props.mode === "open") {
		return !props.outlet || loadingOpeningContext.value || Boolean(occupiedShift.value)
	}
	if (loadingSummary.value || !summary.value) {
		return true
	}
	if (parseNonNegativeCash(closingCash.value, false) === null) {
		return true
	}
	if (pendingDrafts.value.length > 0 && !draftAction.value) {
		return true
	}
	if (props.mode === "force-close" && !closingNotes.value.trim()) {
		return true
	}
	return false
})

const submitLabel = computed(() => {
	if (props.mode === "open") {
		return submitting.value ? t("shifts.opening") : t("shifts.openSubmit")
	}
	if (submitting.value) {
		return t("shifts.closing")
	}
	return props.mode === "force-close"
		? t("shifts.forceCloseSubmit")
		: t("shifts.closeSubmit")
})

function formatSignedRupiah(value) {
	if (value === null || value === undefined) {
		return "-"
	}
	if (value > 0) {
		return `+${formatRupiah(value)}`
	}
	return formatRupiah(value)
}

function toneClassForValue(value) {
	if (value === null || value === 0) {
		return "diff-zero"
	}
	return value > 0 ? "diff-positive" : "diff-negative"
}

function selectShiftSlot(slot) {
	selectedSlot.value = slot.slot_name
	shiftLabel.value = slot.slot_name
	errorMessage.value = ""
	if (Number(slot.require_opening_cash ?? 1) === 1 && !handoverInfo.value && openingCash.value === 0) {
		openingCash.value = ""
	}
}

function applyHandoverCash() {
	if (!handoverInfo.value) {
		return
	}
	openingCash.value = Number(handoverInfo.value.closing_cash || 0)
}

function applyOpeningDefaults(ctx) {
	if (!ctx) {
		return
	}
	if (ctx.server_now) {
		auth.syncServerTime(ctx.server_now)
	}
	const slots = Array.isArray(ctx.slots) ? ctx.slots : []
	if (slots.length && !selectedSlot.value) {
		const suggested = slots.find((s) => s.is_suggested) || slots[0]
		selectedSlot.value = suggested.slot_name
		shiftLabel.value = suggested.slot_name
		if (Number(suggested.require_opening_cash ?? 1) === 1 && !ctx.handover) {
			openingCash.value = ""
		}
	}
	if (ctx.handover && (openingCash.value === "" || Number(openingCash.value || 0) === 0)) {
		openingCash.value = Number(ctx.handover.closing_cash || 0)
	}
}

function resetState() {
	loadSeq += 1
	openingCash.value = 0
	shiftLabel.value = ""
	selectedSlot.value = ""
	fetchedOpeningCtx.value = null
	closingCash.value = 0
	closingNotes.value = ""
	draftAction.value = ""
	ordersExpanded.value = false
	summary.value = null
	closedShift.value = null
	loadingOpeningContext.value = false
	loadingSummary.value = false
	submitting.value = false
	joining.value = false
	printing.value = false
	errorMessage.value = ""
	printError.value = ""
	expenseFormOpen.value = false
	expenseCategory.value = ""
	expenseAmount.value = ""
	expenseDescription.value = ""
	expenseSaving.value = false
	expenseError.value = ""
	expenseNotice.value = ""
}

function toggleShiftExpenseForm() {
	expenseError.value = ""
	expenseNotice.value = ""
	expenseFormOpen.value = !expenseFormOpen.value
	if (expenseFormOpen.value && !expenseCategory.value && shiftExpenseCategories.value.length) {
		expenseCategory.value = shiftExpenseCategories.value[0].name
	}
}

async function submitShiftExpense() {
	if (expenseSaving.value || !props.outlet) {
		return
	}
	expenseError.value = ""
	expenseNotice.value = ""
	const category = expenseCategory.value || shiftExpenseCategories.value[0]?.name || ""
	const amount = Number(expenseAmount.value)
	const description = expenseDescription.value.trim()
	if (!category || !Number.isFinite(amount) || amount <= 0 || !description) {
		expenseError.value = t("shifts.expenseInvalid")
		return
	}
	expenseSaving.value = true
	try {
		await callMethod("ropi_pos_2.api.shifts.record_shift_expense", {
			outlet: props.outlet,
			data: {
				category,
				amount,
				description,
			},
		})
		expenseFormOpen.value = false
		expenseAmount.value = ""
		expenseDescription.value = ""
		expenseNotice.value = t("shifts.expenseSaved")
		await loadSummary()
	} catch (error) {
		expenseError.value = error?.message || t("common.saveFailed")
	} finally {
		expenseSaving.value = false
	}
}

async function fetchOpeningContext() {
	if (!props.outlet || props.openingContext || !props.loadOpeningContext) {
		loadingOpeningContext.value = false
		applyOpeningDefaults(props.openingContext)
		return
	}
	const seq = ++loadSeq
	loadingOpeningContext.value = true
	try {
		const ctx = await callGetMethod("ropi_pos_2.api.shifts.get_opening_context", {
			outlet: props.outlet,
		})
		if (seq !== loadSeq) {
			return
		}
		fetchedOpeningCtx.value = ctx
		applyOpeningDefaults(ctx)
	} catch {
		// Opening context is progressive enhancement; basic open form remains usable.
	} finally {
		if (seq === loadSeq) {
			loadingOpeningContext.value = false
		}
	}
}

async function loadSummary() {
	const targetOutlet = props.outlet
	const fallbackShift =
		props.mode === "close" && targetOutlet === auth.activeOutlet?.name
			? auth.activeShift?.name
			: undefined
	const shiftName = props.shift?.name || fallbackShift
	if (!targetOutlet || (props.mode === "force-close" && !shiftName)) {
		return
	}
	const seq = ++loadSeq
	loadingSummary.value = true
	errorMessage.value = ""
	try {
		const args = { outlet: targetOutlet }
		if (shiftName) {
			args.shift = shiftName
		}
		if (props.mode === "force-close") {
			args.force = 1
		}
		const result = await callMethod("ropi_pos_2.api.shifts.get_shift_summary", args)
		if (seq !== loadSeq) {
			return
		}
		summary.value = result
		if (result?.server_now) {
			auth.syncServerTime(result.server_now)
		}
	} catch (error) {
		if (seq !== loadSeq) {
			return
		}
		errorMessage.value = error?.message || t("shifts.summaryLoadFailed")
	} finally {
		if (seq === loadSeq) {
			loadingOpeningContext.value = false
	loadingSummary.value = false
		}
	}
}

async function submitJoin() {
	if (joining.value || !props.outlet) {
		return
	}
	const seq = loadSeq
	const targetOutlet = props.outlet
	joining.value = true
	errorMessage.value = ""
	try {
		const result = await callMethod("ropi_pos_2.api.shifts.join_shift", {
			outlet: targetOutlet,
		})
		if (result?.server_now) {
			auth.syncServerTime(result.server_now)
		}
		if (targetOutlet === auth.activeOutlet?.name) {
			auth.activeShift = result
			auth.outletOpenShift = result
		}
		if (seq !== loadSeq) {
			return
		}
		emit("completed", result)
		emit("update:open", false)
	} catch (error) {
		if (seq !== loadSeq) {
			return
		}
		errorMessage.value = error?.message || t("shifts.joinFailed")
	} finally {
		if (seq === loadSeq) {
			joining.value = false
		}
	}
}

async function submitOpen() {
	if (submitting.value || !props.outlet) {
		return
	}
	if (shiftSlots.value.length && !selectedSlot.value) {
		errorMessage.value = t("shifts.slotSelectRequired")
		return
	}
	const rawCash = openingCash.value
	if (isOpeningCashRequired.value && (rawCash === "" || rawCash === null || rawCash === undefined)) {
		errorMessage.value = t("shifts.openingCashRequired")
		return
	}
	const cash = parseNonNegativeCash(rawCash, !isOpeningCashRequired.value)
	if (cash === null) {
		errorMessage.value = isOpeningCashRequired.value
			? t("shifts.openingCashRequired")
			: t("shifts.openingCashInvalid")
		return
	}
	const seq = loadSeq
	const targetOutlet = props.outlet
	submitting.value = true
	errorMessage.value = ""
	try {
		const args = { outlet: targetOutlet, opening_cash: cash }
		if (shiftSlots.value.length) {
			args.shift_slot = selectedSlot.value
			args.shift_label = selectedSlot.value
		} else {
			const cleanLabel = shiftLabel.value.trim()
			if (cleanLabel) {
				args.shift_label = cleanLabel
			}
		}
		const result = await callMethod("ropi_pos_2.api.shifts.open_shift", args)
		if (result?.server_now) {
			auth.syncServerTime(result.server_now)
		}
		if (targetOutlet === auth.activeOutlet?.name) {
			auth.activeShift = result
			auth.outletOpenShift = result
		}
		if (seq !== loadSeq) {
			return
		}
		emit("completed", result)
		emit("update:open", false)
	} catch (error) {
		if (seq !== loadSeq) {
			return
		}
		errorMessage.value = error?.message || t("shifts.openFailed")
	} finally {
		if (seq === loadSeq) {
			submitting.value = false
		}
	}
}

async function submitClose() {
	if (submitting.value || !summary.value || !props.outlet) {
		return
	}
	const cash = parseNonNegativeCash(closingCash.value, false)
	if (cash === null) {
		errorMessage.value = t("shifts.closingCashInvalid")
		return
	}
	if (pendingDrafts.value.length > 0 && !draftAction.value) {
		errorMessage.value = t("shifts.draftActionRequired")
		return
	}
	const notes = closingNotes.value.trim()
	if (props.mode === "force-close" && !notes) {
		errorMessage.value = t("shifts.forceCloseNotesRequired")
		return
	}
	const seq = loadSeq
	const targetOutlet = props.outlet
	const shiftName = summary.value.name
	const method =
		props.mode === "force-close"
			? "ropi_pos_2.api.shifts.force_close_shift"
			: "ropi_pos_2.api.shifts.close_shift"
	const args = {
		outlet: targetOutlet,
		shift: shiftName,
		closing_cash: cash,
	}
	if (notes) {
		args.closing_notes = notes
	}
	if (draftAction.value) {
		args.draft_action = draftAction.value
	}

	submitting.value = true
	errorMessage.value = ""
	try {
		const result = await callMethod(method, args)
		if (shiftName === auth.activeShift?.name) {
			auth.activeShift = null
		}
		if (shiftName === auth.outletOpenShift?.name) {
			auth.outletOpenShift = null
		}
		if (seq !== loadSeq) {
			return
		}
		closedShift.value = result
		emit("completed", result)
		const devicePrint = getDevicePrintSettings(result?.outlet_info || auth.activeOutlet)
		if (devicePrint.auto_print_receipt) {
			await handlePrintClosing()
		}
	} catch (error) {
		if (seq !== loadSeq) {
			return
		}
		errorMessage.value = error?.message || t("shifts.closeFailed")
	} finally {
		if (seq === loadSeq) {
			submitting.value = false
		}
	}
}

async function handlePrintClosing() {
	if (!closedShift.value || printing.value) {
		return
	}
	const seq = loadSeq
	printing.value = true
	printError.value = ""
	try {
		await printShiftClosing(
			closedShift.value,
			closedShift.value.outlet_info || auth.activeOutlet,
		)
	} catch (error) {
		if (seq !== loadSeq) {
			return
		}
		printError.value = error?.message || t("shifts.printFailed")
	} finally {
		if (seq === loadSeq) {
			printing.value = false
		}
	}
}

function closeDialog() {
	if (isMandatoryOpen.value || submitting.value || printing.value || joining.value || expenseSaving.value) {
		return
	}
	emit("update:open", false)
}

function parseNonNegativeCash(value, allowBlankAsZero) {
	if (value === "" || value === null || value === undefined) {
		return allowBlankAsZero ? 0 : null
	}
	const numeric = Number(value)
	if (!Number.isFinite(numeric) || numeric < 0) {
		return null
	}
	return numeric
}

watch(closedShift, async (value) => {
	if (value) {
		await nextTick()
		dialogRef.value?.scrollToTop?.()
	}
})

watch(
	() => [props.open, props.mode, props.outlet, props.shift?.name],
	([isOpen, mode, outlet, shiftName], prev = []) => {
		const [wasOpen, prevMode, prevOutlet, prevShiftName] = prev
		const onlyShiftChangedWhileOpen =
			isOpen &&
			wasOpen &&
			mode === prevMode &&
			outlet === prevOutlet &&
			shiftName !== prevShiftName
		if (onlyShiftChangedWhileOpen && (closedShift.value || submitting.value)) {
			return
		}
		resetState()
		if (!isOpen) {
			return
		}
		if (mode === "open") {
			fetchOpeningContext()
		} else if (mode === "close" || mode === "force-close") {
			loadSummary()
		}
	},
	{ immediate: true },
)
</script>

<style scoped>
.dialog-form,
.closed-step {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.preset-row {
	display: flex;
	flex-wrap: wrap;
	gap: 8px;
}
.slot-grid {
	display: grid;
	grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
	gap: 8px;
}
.slot-card {
	display: flex;
	flex-direction: column;
	align-items: flex-start;
	gap: 3px;
	padding: 10px 12px;
	border-radius: 10px;
	border: 1.5px solid var(--v2-border, #e2e8f0);
	background: #ffffff;
	cursor: pointer;
	text-align: left;
}
.slot-card.is-selected {
	border-color: var(--primary, #0070cc);
	background: var(--primary-light, #eaf2fb);
}
.slot-name {
	font-size: 13.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.slot-time {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.slot-suggested-chip {
	margin-top: 2px;
	padding: 1px 6px;
	border-radius: 999px;
	background: #dcfce7;
	color: #166534;
	font-size: 11px;
	font-weight: 600;
}
.handover-card,
.occupied-card,
.pending-drafts-card {
	display: flex;
	flex-direction: column;
	gap: 10px;
	padding: 12px 14px;
	border-radius: 12px;
	border: 1px solid var(--v2-border, #e2e8f0);
	background: var(--v2-bg, #f8fafc);
}
.handover-card {
	flex-direction: row;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 10px 14px;
	border-color: #bfdaf5;
	background: var(--primary-light, #eaf2fb);
}
.handover-copy {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.handover-caption {
	font-size: 12px;
	font-weight: 500;
	color: #475569;
}
.handover-main {
	display: flex;
	align-items: baseline;
	flex-wrap: wrap;
	gap: 4px 8px;
}
.handover-amount {
	font-size: 15px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.handover-meta {
	font-size: 12.5px;
	color: #475569;
}
.handover-use-btn {
	flex-shrink: 0;
	min-height: 34px;
	padding: 0 12px;
}
.pending-drafts-card {
	border-color: #fde68a;
	background: #fffbeb;
}
.handover-copy strong,
.occupied-head strong,
.pending-drafts-head strong {
	display: block;
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.handover-copy p,
.occupied-head p,
.occupied-hint,
.pending-drafts-head p {
	margin: 2px 0 0;
	font-size: 12.5px;
	color: var(--v2-muted, #475569);
}
.occupied-head,
.pending-drafts-head {
	display: flex;
	align-items: flex-start;
	gap: 10px;
}
.occupied-actions,
.draft-action-group {
	display: flex;
	flex-wrap: wrap;
	gap: 8px;
}
.draft-action-btn {
	flex: 1 1 0;
	min-height: 38px;
}
.collapsible-card {
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	overflow: hidden;
}
.collapsible-toggle,
.collapsible-head-static {
	width: 100%;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	padding: 10px 14px;
	background: var(--v2-bg, #f7f9fc);
	border: 0;
	font-size: 13px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.collapsible-toggle {
	cursor: pointer;
}
.expense-head-right {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
	justify-content: flex-end;
}
.expense-toggle-btn {
	min-height: 32px;
	padding: 0 10px;
	font-size: 12px;
	display: inline-flex;
	align-items: center;
	gap: 4px;
}
.expense-toggle-btn .ms {
	font-size: 16px;
}
.expense-inline-banner {
	margin: 8px 12px 0;
}
.shift-expense-form {
	padding: 12px 14px;
	border-top: 1px solid var(--v2-border, #e8eef6);
	background: #ffffff;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.expense-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 10px;
}
.expense-form-actions {
	display: flex;
	justify-content: flex-end;
}
@media (max-width: 640px) {
	.expense-grid {
		grid-template-columns: minmax(0, 1fr);
	}
}
.mini-list {
	list-style: none;
	margin: 0;
	padding: 8px 14px;
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.mini-list-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	font-size: 12.5px;
	color: var(--v2-ink, #0f172a);
}
.mini-list-row small {
	color: var(--v2-muted, #64748b);
	margin-left: 4px;
}
.preset-btn,
.field-control,
.action-btn {
	min-height: 40px;
}
.preset-btn {
	flex: 1 1 0;
	justify-content: center;
}
.action-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.action-btn-full {
	width: 100%;
	justify-content: center;
}
.shift-mandatory-backdrop {
	position: absolute !important;
	inset: 0 !important;
	z-index: 60 !important;
	align-items: center !important;
	justify-content: center !important;
	padding: 16px !important;
	background: rgba(15, 23, 42, 0.48) !important;
	backdrop-filter: blur(4px) !important;
}
.shift-mandatory-backdrop :deep(.cashier-modal-window.compact) {
	max-height: calc(100% - 8px) !important;
}
.loading-box {
	padding: 24px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
}
.live-diff-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 8px 12px;
	border-radius: 10px;
	background: var(--v2-bg, #f7f9fc);
	border: 1px solid var(--v2-border, #e8eef6);
	font-size: 13.5px;
}
.diff-zero {
	color: #15803d;
}
.diff-positive {
	color: var(--primary-dark, #005ba6);
}
.diff-negative {
	color: #b91c1c;
}
.field-hint-error {
	margin: 0;
	font-size: 12.5px;
	color: #b91c1c;
}
.field-hint {
	margin: 4px 0 0;
	font-size: 12.5px;
	color: #475569;
	line-height: 1.45;
}
.optional-tag {
	font-weight: 500;
	font-size: 12px;
	color: #475569;
	margin-left: 4px;
}
.closed-banner {
	display: flex;
	align-items: flex-start;
	gap: 10px;
	padding: 12px 14px;
	border-radius: 12px;
	background: #ecfdf3;
	border: 1px solid #bbf7d0;
	color: #15803d;
}
.closed-banner.is-print-failed {
	background: #fffbeb;
	border-color: #fde68a;
	color: #92400e;
}
.closed-banner strong {
	display: block;
	font-size: 14px;
}
.closed-banner p {
	margin: 2px 0 0;
	font-size: 13px;
}
.closed-icon {
	font-size: 22px;
	flex-shrink: 0;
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
	.slot-card,
	.field-control,
	.action-btn {
		min-height: 44px;
	}
}
</style>
