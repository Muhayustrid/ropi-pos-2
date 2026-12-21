<template>
	<CashierDialog
		v-if="open && pkg"
		form-sheet
		size="medium"
		:title="pkg.package_name || t('packageBuilder.title')"
		@close="closeDialog"
	>
		<div class="pkg-builder">
			<div class="pkg-header">
				<div class="pkg-header-info">
					<p v-if="pkg.description" class="pkg-description">{{ pkg.description }}</p>
					<span class="pkg-base-price tabular-nums">
						{{ t("packageBuilder.basePrice") }}:
						<strong>{{ formatRupiah(basePrice) }}</strong>
					</span>
				</div>
			</div>

			<section v-if="fixedItems.length" class="pkg-section">
				<h3 class="pkg-section-title">{{ t("packageBuilder.fixedItems") }}</h3>
				<ul class="pkg-fixed-list">
					<li
						v-for="(item, index) in fixedItems"
						:key="item.name || `${item.product}-${index}`"
						class="pkg-fixed-row"
					>
						<span>{{ item.product_name || item.product }}</span>
						<span class="pkg-fixed-qty tabular-nums">× {{ formatQty(item.qty) }}</span>
					</li>
				</ul>
			</section>

			<section
				v-for="group in groups"
				:key="group.name || group.group_title"
				class="pkg-section"
				role="group"
				:aria-label="group.group_title"
				:data-pkg-group="group.group_title"
			>
				<div class="pkg-group-head">
					<h3 class="pkg-section-title">{{ group.group_title }}</h3>
					<span
						class="pkg-group-rule tabular-nums"
						:class="{ 'is-invalid': Boolean(groupValidationError(group)) }"
					>
						{{ formatGroupRule(group) }}
						<template v-if="selectedCount(group) > 0">
							· {{ t("packageBuilder.selectedCount", { count: selectedCount(group) }) }}
						</template>
					</span>
				</div>

				<div class="pkg-options-grid">
					<button
						v-for="opt in optionsForGroup(group)"
						:key="optionKey(opt)"
						type="button"
						class="pkg-option-btn"
						:class="{ 'is-selected': isOptionSelected(group, opt) }"
						:aria-pressed="String(isOptionSelected(group, opt))"
						:disabled="isOptionDisabled(group, opt)"
						:data-pkg-option="optionKey(opt)"
						@click="toggleOption(group, opt)"
					>
						<span
							class="pkg-option-indicator"
							:class="isSingleSelect(group) ? 'is-radio' : 'is-checkbox'"
							aria-hidden="true"
						>
							<span
								v-if="isOptionSelected(group, opt) && !isSingleSelect(group)"
								class="ms pkg-check-icon"
							>
								check
							</span>
						</span>
						<span class="pkg-option-name">{{ opt.product_name || opt.product }}</span>
						<span v-if="Number(opt.extra_price) > 0" class="pkg-option-extra tabular-nums">
							+{{ formatRupiah(opt.extra_price) }}
						</span>
					</button>
				</div>

				<p v-if="groupValidationError(group)" class="pkg-group-error">
					{{ groupValidationError(group) }}
				</p>
			</section>

			<div class="pkg-controls">
				<div class="pkg-qty-block">
					<span :id="qtyLabelId" class="form-label">{{ t("packageBuilder.qtyLabel") }}</span>
					<div class="pkg-stepper" role="group" :aria-labelledby="qtyLabelId">
						<button
							type="button"
							class="btn btn-secondary pkg-stepper-btn"
							data-pkg-qty-dec
							:disabled="qty <= 1"
							:aria-label="t('packageBuilder.decreaseQty')"
							@click="changeQty(-1)"
						>
							<span class="ms" aria-hidden="true">remove</span>
						</button>
						<span class="pkg-qty-value tabular-nums" data-pkg-qty-value>{{ qty }}</span>
						<button
							type="button"
							class="btn btn-secondary pkg-stepper-btn"
							data-pkg-qty-inc
							:aria-label="t('packageBuilder.increaseQty')"
							@click="changeQty(1)"
						>
							<span class="ms" aria-hidden="true">add</span>
						</button>
					</div>
				</div>

				<div class="pkg-note-block">
					<label :for="noteId" class="form-label">{{ t("packageBuilder.noteLabel") }}</label>
					<textarea
						:id="noteId"
						v-model="itemNote"
						rows="2"
						class="form-input pkg-note-input"
						data-pkg-note
						:placeholder="t('packageBuilder.notePlaceholder')"
					/>
				</div>
			</div>
		</div>

		<template #footer>
			<div class="pkg-footer-summary">
				<div class="pkg-price-row">
					<span class="pkg-price-label">{{ t("packageBuilder.unitPrice") }}</span>
					<span class="pkg-price-val tabular-nums" data-pkg-unit-price>
						{{ formatRupiah(unitPrice) }}
					</span>
				</div>
				<div class="pkg-price-row pkg-price-total">
					<span>{{ t("packageBuilder.lineTotal") }}</span>
					<strong class="tabular-nums" data-pkg-line-total>
						{{ formatRupiah(lineTotal) }}
					</strong>
				</div>
			</div>
			<div class="pkg-footer-actions">
				<button type="button" class="btn btn-secondary action-btn" @click="closeDialog">
					{{ t("common.cancel") }}
				</button>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-pkg-confirm
					:disabled="!canConfirm"
					@click="confirmSelection"
				>
					<span class="ms" aria-hidden="true">add_shopping_cart</span>
					<span>{{ t("packageBuilder.addToCart") }}</span>
				</button>
			</div>
		</template>
	</CashierDialog>
</template>

<script setup>
import { computed, ref, useId, watch } from "vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import { formatRupiah, t } from "@/utils/i18n"

const props = defineProps({
	open: { type: Boolean, default: false },
	pkg: { type: Object, default: null },
})

const emit = defineEmits(["update:open", "confirm"])

const uid = useId()
const qtyLabelId = `${uid}-qty-label`
const noteId = `${uid}-note`

const selectedByGroup = ref({})
const qty = ref(1)
const itemNote = ref("")

const fixedItems = computed(() =>
	Array.isArray(props.pkg?.items) ? props.pkg.items : [],
)
const groups = computed(() =>
	Array.isArray(props.pkg?.groups) ? props.pkg.groups : [],
)
const allOptions = computed(() =>
	Array.isArray(props.pkg?.options) ? props.pkg.options : [],
)
const basePrice = computed(() => Math.max(0, Number(props.pkg?.base_price) || 0))

const selectedOptions = computed(() => {
	const result = []
	for (const group of groups.value) {
		const pickedKeys = new Set(selectedByGroup.value[group.group_title] || [])
		for (const opt of optionsForGroup(group)) {
			if (pickedKeys.has(optionKey(opt))) {
				result.push({
					name: opt.name || "",
					group_title: opt.group_title,
					product: opt.product,
					product_name: opt.product_name || opt.product,
					extra_price: Number(opt.extra_price) || 0,
				})
			}
		}
	}
	return result
})

const unitPrice = computed(
	() =>
		basePrice.value +
		selectedOptions.value.reduce((sum, opt) => sum + opt.extra_price, 0),
)
const lineTotal = computed(() => unitPrice.value * qty.value)
const canConfirm = computed(
	() =>
		Boolean(props.pkg) &&
		qty.value >= 1 &&
		groups.value.every((group) => !groupValidationError(group)),
)

function resetState() {
	selectedByGroup.value = {}
	qty.value = 1
	itemNote.value = ""
}

function toggleOption(group, opt) {
	const title = group.group_title
	const key = optionKey(opt)
	const current = selectedByGroup.value[title] || []
	const min = Math.max(0, Number(group.min_select) || 0)
	const max = Math.max(0, Number(group.max_select) || 0)

	if (isSingleSelect(group)) {
		const alreadySelected = current.includes(key)
		const next = alreadySelected && min === 0 ? [] : [key]
		selectedByGroup.value = { ...selectedByGroup.value, [title]: next }
		return
	}

	if (current.includes(key)) {
		selectedByGroup.value = {
			...selectedByGroup.value,
			[title]: current.filter((item) => item !== key),
		}
		return
	}
	if (max > 0 && current.length >= max) {
		return
	}
	selectedByGroup.value = {
		...selectedByGroup.value,
		[title]: [...current, key],
	}
}

function changeQty(delta) {
	qty.value = Math.max(1, qty.value + delta)
}

function confirmSelection() {
	if (!canConfirm.value) {
		return
	}
	emit("confirm", {
		pkg: props.pkg,
		selectedOptions: selectedOptions.value,
		qty: qty.value,
		itemNote: itemNote.value.trim(),
	})
	emit("update:open", false)
}

function closeDialog() {
	emit("update:open", false)
}

function optionsForGroup(group) {
	return allOptions.value.filter((opt) => opt.group_title === group.group_title)
}

function optionKey(opt) {
	return opt.name || `${opt.group_title}::${opt.product}`
}

function isSingleSelect(group) {
	return Number(group.max_select) === 1
}

function selectedCount(group) {
	return (selectedByGroup.value[group.group_title] || []).length
}

function isOptionSelected(group, opt) {
	return (selectedByGroup.value[group.group_title] || []).includes(optionKey(opt))
}

function isOptionDisabled(group, opt) {
	if (isSingleSelect(group)) {
		return false
	}
	const max = Math.max(0, Number(group.max_select) || 0)
	if (max === 0 || isOptionSelected(group, opt)) {
		return false
	}
	return selectedCount(group) >= max
}

function groupValidationError(group) {
	const count = selectedCount(group)
	const min = Math.max(0, Number(group.min_select) || 0)
	const max = Math.max(0, Number(group.max_select) || 0)
	if (count < min) {
		return t("packageBuilder.unmetMin", { min })
	}
	if (max > 0 && count > max) {
		return t("packageBuilder.exceededMax", { max })
	}
	return ""
}

function formatGroupRule(group) {
	const min = Math.max(0, Number(group.min_select) || 0)
	const max = Math.max(0, Number(group.max_select) || 0)
	if (min > 0 && max === min) {
		return t("packageBuilder.ruleExact", { count: min })
	}
	if (min > 0 && max > min) {
		return t("packageBuilder.ruleRange", { min, max })
	}
	if (min > 0) {
		return t("packageBuilder.ruleMin", { min })
	}
	if (max > 0) {
		return t("packageBuilder.ruleMax", { max })
	}
	return t("packageBuilder.ruleOptional")
}

function formatQty(value) {
	const num = Number(value)
	return Number.isFinite(num) ? num.toLocaleString("id-ID") : "0"
}

watch(
	() => [props.open, props.pkg?.name],
	() => {
		resetState()
	},
	{ immediate: true },
)
</script>

<style scoped>
.pkg-builder {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.pkg-header {
	padding: 12px 14px;
	border-radius: 12px;
	background: var(--v2-bg, #f7f9fc);
	border: 1px solid var(--v2-border, #e8eef6);
}
.pkg-description {
	margin: 0 0 6px;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.pkg-base-price {
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.pkg-section {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.pkg-group-head {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.pkg-section-title {
	margin: 0;
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.pkg-group-rule {
	font-size: 12px;
	font-weight: 600;
	color: var(--v2-muted, #64748b);
}
.pkg-group-rule.is-invalid {
	color: #b91c1c;
}
.pkg-fixed-list {
	list-style: none;
	margin: 0;
	padding: 0;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 10px;
	overflow: hidden;
}
.pkg-fixed-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 8px 12px;
	font-size: 13.5px;
	background: #ffffff;
}
.pkg-fixed-row + .pkg-fixed-row {
	border-top: 1px solid var(--v2-border, #e8eef6);
}
.pkg-fixed-qty {
	font-weight: 600;
	color: var(--v2-muted, #64748b);
}
.pkg-options-grid {
	display: grid;
	grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
	gap: 8px;
}
.pkg-option-btn {
	display: flex;
	align-items: center;
	gap: 10px;
	min-height: 44px;
	padding: 10px 12px;
	border-radius: 10px;
	border: 1px solid var(--v2-border, #dce5f0);
	background: #ffffff;
	color: var(--v2-ink, #0f172a);
	font: inherit;
	font-size: 13.5px;
	text-align: left;
	cursor: pointer;
	transition: border-color 120ms ease, background 120ms ease;
}
.pkg-option-btn:hover:not(:disabled) {
	border-color: var(--primary, #0070cc);
}
.pkg-option-btn.is-selected {
	border-color: var(--primary, #0070cc);
	background: var(--primary-light, #eaf2fb);
}
.pkg-option-btn:disabled {
	opacity: 0.5;
	cursor: not-allowed;
}
.pkg-option-indicator {
	flex: 0 0 18px;
	width: 18px;
	height: 18px;
	border: 2px solid #94a3b8;
	display: grid;
	place-items: center;
	background: #ffffff;
}
.pkg-option-indicator.is-radio {
	border-radius: 999px;
}
.pkg-option-indicator.is-checkbox {
	border-radius: 5px;
}
.pkg-option-btn.is-selected .pkg-option-indicator {
	border-color: var(--primary, #0070cc);
}
.pkg-option-btn.is-selected .pkg-option-indicator.is-radio::after {
	content: "";
	width: 8px;
	height: 8px;
	border-radius: 999px;
	background: var(--primary, #0070cc);
}
.pkg-option-btn.is-selected .pkg-option-indicator.is-checkbox {
	background: var(--primary, #0070cc);
	color: #ffffff;
}
.pkg-check-icon {
	font-size: 14px;
	line-height: 1;
}
.pkg-option-name {
	flex: 1;
	min-width: 0;
	overflow-wrap: anywhere;
}
.pkg-option-extra {
	flex-shrink: 0;
	font-size: 12.5px;
	font-weight: 600;
	color: var(--primary-dark, #005ba6);
}
.pkg-group-error {
	margin: 0;
	font-size: 12.5px;
	color: #b91c1c;
}
.pkg-controls {
	display: grid;
	grid-template-columns: auto 1fr;
	gap: 14px;
	align-items: start;
	padding-top: 8px;
	border-top: 1px solid var(--v2-border, #e8eef6);
}
.pkg-qty-block,
.pkg-note-block {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.pkg-stepper {
	display: inline-flex;
	align-items: center;
	gap: 8px;
}
.pkg-stepper-btn {
	min-width: 40px;
	min-height: 40px;
	padding: 0;
	display: grid;
	place-items: center;
}
.pkg-qty-value {
	min-width: 34px;
	text-align: center;
	font-size: 16px;
	font-weight: 700;
}
.pkg-note-input {
	resize: vertical;
	min-height: 44px;
}
.pkg-footer-summary {
	flex: 1;
	min-width: 160px;
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.pkg-price-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.pkg-price-total {
	font-size: 15px;
	color: var(--v2-ink, #0f172a);
}
.pkg-footer-actions {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.action-btn {
	min-height: 40px;
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.pkg-controls {
		grid-template-columns: 1fr;
	}
	.pkg-stepper-btn,
	.action-btn {
		min-height: 44px;
	}
	.pkg-stepper-btn {
		min-width: 44px;
	}
	.pkg-footer-actions {
		width: 100%;
	}
	.pkg-footer-actions .action-btn {
		flex: 1;
		justify-content: center;
	}
}
</style>
