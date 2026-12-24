<template>
	<input
		class="form-input id-number-input"
		type="text"
		inputmode="decimal"
		:value="display"
		@input="handleInput"
	/>
</template>

<script setup>
import { ref, watch } from "vue"

const PARTIAL_TOKENS = new Set(["", "-", ",", "-,"])

const props = defineProps({
	modelValue: { type: [Number, String], default: "" },
})

const emit = defineEmits(["update:modelValue"])

const display = ref(formatModelValue(props.modelValue))
let lastEmitted

watch(
	() => props.modelValue,
	(value) => {
		if (Object.is(value, lastEmitted)) {
			return
		}
		display.value = formatModelValue(value)
	},
)

function handleInput(event) {
	const input = event.target
	if (input.readOnly) {
		input.value = display.value
		return
	}
	const raw = input.value
	const position = input.selectionStart ?? raw.length
	const charsBeforeCaret = raw.slice(0, position).replaceAll(".", "").length
	const normalized = raw.replaceAll(".", "")

	if (!/^-?\d*(,\d*)?$/.test(normalized)) {
		input.value = display.value
		return
	}

	if (PARTIAL_TOKENS.has(normalized)) {
		display.value = normalized
		lastEmitted = ""
		emit("update:modelValue", "")
		return
	}

	const [integerPart, fractionPart] = normalized.split(",")
	const numericValue = Number(normalized.replace(",", "."))
	if (!Number.isFinite(numericValue)) {
		input.value = display.value
		return
	}

	const grouped = formatIntegerPart(integerPart)
	const formatted =
		fractionPart === undefined ? grouped : `${grouped},${fractionPart}`

	display.value = formatted
	input.value = formatted
	const insertedZeroOffset =
		integerPart === "" && fractionPart !== undefined && charsBeforeCaret > 0
			? 1
			: integerPart === "-" &&
					fractionPart !== undefined &&
					charsBeforeCaret > 1
				? 1
				: 0
	restoreCaret(input, formatted, charsBeforeCaret + insertedZeroOffset)

	lastEmitted = numericValue
	emit("update:modelValue", numericValue)
}

function formatModelValue(value) {
	if (value === "" || value === null || value === undefined) {
		return ""
	}
	const numeric = Number(value)
	if (!Number.isFinite(numeric)) {
		return ""
	}
	return numeric.toLocaleString("id-ID", { maximumFractionDigits: 20 })
}

function formatIntegerPart(integerPart) {
	// Keep explicit negative sign when user types "-,5" or "-0,5".
	if (integerPart === "-" || integerPart === "-0") {
		return "-0"
	}
	return Number(integerPart || 0).toLocaleString("id-ID", {
		maximumFractionDigits: 0,
	})
}

function restoreCaret(input, formatted, targetCount) {
	if (typeof input.setSelectionRange !== "function") {
		return
	}
	let caret = 0
	let count = 0
	while (caret < formatted.length && count < targetCount) {
		if (formatted[caret] !== ".") {
			count += 1
		}
		caret += 1
	}
	input.setSelectionRange(caret, caret)
}
</script>

<style scoped>
.id-number-input {
	font-variant-numeric: tabular-nums;
	min-height: 40px;
}
@media (max-width: 767px) {
	.id-number-input {
		min-height: 44px;
	}
}
</style>
