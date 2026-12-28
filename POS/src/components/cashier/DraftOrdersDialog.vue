<template>
	<CashierDialog
		v-if="open"
		form-sheet
		size="medium"
		:title="t('cashier.draftsDialogTitle')"
		:busy="deleting"
		@close="emit('update:open', false)"
	>
		<div class="drafts-dialog-body" data-drafts-dialog>
			<NoticeBanner
				v-if="errorMessage"
				type="error"
				:inline="true"
				:message="errorMessage"
				@close="errorMessage = ''"
			/>

			<div v-if="loading" class="drafts-loading">{{ t("common.loading") }}</div>

			<EmptyState
				v-else-if="!drafts.length"
				icon="receipt_long"
				:title="t('cashier.draftsEmptyTitle')"
				:message="t('cashier.draftsEmptyBody')"
			/>

			<ul v-else class="drafts-list">
				<li
					v-for="draft in drafts"
					:key="draft.name"
					class="draft-card"
					:data-draft-row="draft.name"
				>
					<div class="draft-card-head">
						<div class="draft-card-title">
							<strong>{{ displayLabel(draft) }}</strong>
							<span class="draft-no tabular-nums">{{ draft.order_no || draft.name }}</span>
							<span v-if="draft.transferred_from_shift" class="draft-badge">
								{{ t("cashier.draftTransferredBadge") }}
							</span>
						</div>
						<strong class="draft-total tabular-nums">{{ formatRupiah(draft.grand_total) }}</strong>
					</div>

					<div class="draft-card-meta">
						<span class="tabular-nums">
							{{ t("cashier.mobileBarItems", { count: formatQty(draft.item_count || draft.items?.length || 0) }) }}
						</span>
						<span v-if="draft.buyer_name && draft.table_label">· {{ draft.buyer_name }}</span>
						<span class="tabular-nums">· {{ formatDateTime(draft.order_datetime) }}</span>
					</div>

					<div class="draft-card-actions">
						<button
							type="button"
							class="btn btn-secondary btn-sm"
							:data-draft-load="draft.name"
							@click="emit('load-draft', draft)"
						>
							<span class="ms" aria-hidden="true">edit</span>
							<span>{{ t("cashier.draftLoadBtn") }}</span>
						</button>
						<button
							type="button"
							class="btn btn-primary btn-sm"
							:data-draft-pay="draft.name"
							@click="emit('pay-draft', draft)"
						>
							<span class="ms" aria-hidden="true">payments</span>
							<span>{{ t("cashier.draftPayBtn") }}</span>
						</button>
						<button
							type="button"
							class="btn btn-ghost btn-sm draft-delete-btn"
							:data-draft-delete="draft.name"
							:aria-label="t('cashier.draftDeleteBtn')"
							@click="confirmTarget = draft"
						>
							<span class="ms" aria-hidden="true">delete</span>
						</button>
					</div>
				</li>
			</ul>
		</div>

		<template #footer>
			<button
				type="button"
				class="btn btn-secondary"
				@click="emit('update:open', false)"
			>
				{{ t("common.close") }}
			</button>
		</template>

		<ConfirmDialog
			v-if="confirmTarget"
			tone="danger"
			:title="t('cashier.draftDeleteConfirmTitle')"
			:message="t('cashier.draftDeleteConfirmMsg', { label: displayLabel(confirmTarget) })"
			:confirm-label="t('cashier.draftDeleteBtn')"
			:loading="deleting"
			@confirm="handleDeleteDraft"
			@close="confirmTarget = null"
		/>
	</CashierDialog>
</template>

<script setup>
import { ref, watch } from "vue"
import { callGetMethod, callMethod } from "@/api/client"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"

const props = defineProps({
	open: { type: Boolean, default: false },
	outlet: { type: String, default: "" },
})

const emit = defineEmits(["update:open", "load-draft", "pay-draft", "changed"])

const drafts = ref([])
const loading = ref(false)
const deleting = ref(false)
const errorMessage = ref("")
const confirmTarget = ref(null)

let loadSeq = 0

function displayLabel(draft) {
	return draft?.table_label || draft?.buyer_name || draft?.customer_name || draft?.order_no || draft?.name || "-"
}

function formatQty(val) {
	const num = Number(val) || 0
	return Number.isInteger(num) ? String(num) : String(Number(num.toFixed(2)))
}

async function loadDrafts() {
	if (!props.outlet) {
		drafts.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	errorMessage.value = ""
	try {
		const rows = await callGetMethod("ropi_pos_2.api.cashier.list_draft_orders", {
			outlet: props.outlet,
		})
		if (seq !== loadSeq) {
			return
		}
		drafts.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== loadSeq) {
			return
		}
		errorMessage.value = error?.message || t("cashier.draftLoadFailed")
	} finally {
		if (seq === loadSeq) {
			loading.value = false
		}
	}
}

async function handleDeleteDraft() {
	if (!confirmTarget.value || deleting.value) {
		return
	}
	const target = confirmTarget.value
	deleting.value = true
	errorMessage.value = ""
	try {
		await callMethod("ropi_pos_2.api.cashier.delete_draft_order", {
			outlet: props.outlet,
			order: target.name,
		})
		confirmTarget.value = null
		drafts.value = drafts.value.filter((row) => row.name !== target.name)
		emit("changed", drafts.value.length)
	} catch (error) {
		errorMessage.value = error?.message || t("cashier.draftLoadFailed")
		confirmTarget.value = null
	} finally {
		deleting.value = false
	}
}

watch(
	() => [props.open, props.outlet],
	([isOpen]) => {
		if (isOpen) {
			loadDrafts()
		} else {
			confirmTarget.value = null
			errorMessage.value = ""
		}
	},
	{ immediate: true },
)
</script>

<style scoped>
.drafts-dialog-body {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.drafts-loading {
	padding: 28px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
}
.drafts-list {
	list-style: none;
	margin: 0;
	padding: 0;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.draft-card {
	display: flex;
	flex-direction: column;
	gap: 8px;
	padding: 12px 14px;
	border-radius: 12px;
	border: 1px solid var(--v2-border, #e2e8f0);
	background: #ffffff;
}
.draft-card-head {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 10px;
}
.draft-card-title {
	display: flex;
	flex-wrap: wrap;
	align-items: center;
	gap: 6px;
}
.draft-card-title strong {
	font-size: 14.5px;
	color: var(--v2-ink, #0f172a);
}
.draft-no {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.draft-badge {
	padding: 2px 7px;
	border-radius: 999px;
	background: #eff6ff;
	color: #1d4ed8;
	font-size: 11px;
	font-weight: 600;
}
.draft-total {
	font-size: 15px;
	color: var(--primary-dark, #005ba6);
	white-space: nowrap;
}
.draft-card-meta {
	display: flex;
	flex-wrap: wrap;
	gap: 6px;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.draft-card-actions {
	display: flex;
	align-items: center;
	gap: 8px;
}
.draft-delete-btn {
	margin-left: auto;
	color: #b91c1c;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
</style>
