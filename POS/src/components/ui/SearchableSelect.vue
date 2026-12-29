<template>
	<div ref="rootEl" class="ss-root">
		<div class="ss-control">
			<input
				ref="inputEl"
				v-bind="$attrs"
				type="text"
				role="combobox"
				autocomplete="off"
				spellcheck="false"
				aria-autocomplete="list"
				:aria-expanded="String(isOpen)"
				:aria-controls="listboxId"
				:aria-activedescendant="activeOptionId"
				:class="['ss-input', inputClass, { 'has-clear': showClear }]"
				:value="inputText"
				:placeholder="placeholder"
				:disabled="disabled"
				@focus="handleFocus"
				@click="handleClick"
				@mouseup="handleMouseUp"
				@input="handleInput"
				@keydown="handleKeydown"
				@blur="handleBlur"
			/>
			<div class="ss-actions">
				<button
					v-if="showClear"
					type="button"
					class="ss-icon-btn ss-clear-btn"
					tabindex="-1"
					data-combobox-clear
					:aria-label="t('common.clearSelection')"
					@mousedown.prevent="clearSelection"
				>
					<span class="ms" aria-hidden="true">close</span>
				</button>
				<button
					type="button"
					class="ss-icon-btn ss-caret-btn"
					:class="{ 'is-open': isOpen }"
					tabindex="-1"
					:disabled="disabled"
					aria-hidden="true"
					@mousedown.prevent="toggleOpen"
				>
					<span class="ms">expand_more</span>
				</button>
			</div>
		</div>

		<Transition name="pn-popover">
			<div
				v-if="isOpen"
				:id="listboxId"
				ref="menuEl"
				class="ss-menu"
				role="listbox"
				data-combobox-menu
				:style="menuStyle"
			>
				<button
					v-for="(opt, idx) in filteredOptions"
					:id="optionDomId(idx)"
					:key="`${idx}-${opt.value}`"
					type="button"
					role="option"
					class="ss-option"
					:class="{
						'is-highlighted': idx === highlightedIndex,
						'is-selected': opt.value === modelValue,
						'is-empty-opt': opt.value === '',
					}"
					:aria-selected="String(opt.value === modelValue)"
					:data-combobox-option="opt.value"
					@mousedown.prevent="selectOption(opt)"
					@mouseenter="highlightedIndex = idx"
				>
					<span class="ss-option-label">{{ opt.label }}</span>
					<span
						v-if="opt.value === modelValue && opt.value !== ''"
						class="ss-option-check"
						aria-hidden="true"
					>
						<span class="ms">check_circle</span>
					</span>
				</button>
				<div v-if="!filteredOptions.length" class="ss-empty" data-combobox-empty>
					{{ noResultsText || t("common.noResults") }}
				</div>
			</div>
		</Transition>
	</div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, useId, watch } from "vue"
import { t } from "@/utils/i18n"

defineOptions({ inheritAttrs: false })

const props = defineProps({
	modelValue: { type: String, default: "" },
	options: { type: Array, default: () => [] },
	placeholder: { type: String, default: "" },
	emptyLabel: { type: String, default: "" },
	noResultsText: { type: String, default: "" },
	disabled: { type: Boolean, default: false },
	clearable: { type: Boolean, default: true },
	inputClass: { type: String, default: "form-input field-control" },
})

const emit = defineEmits(["update:modelValue", "change"])

const uid = useId()
const listboxId = `${uid}-listbox`
const rootEl = ref(null)
const inputEl = ref(null)
const menuEl = ref(null)
const isOpen = ref(false)
const isFiltering = ref(false)
const inputText = ref("")
const highlightedIndex = ref(-1)
const menuStyle = ref({})
let justFocused = false

const allOptions = computed(() => {
	const list = []
	if (props.emptyLabel) {
		list.push({ value: "", label: props.emptyLabel, searchText: props.emptyLabel })
	}
	for (const opt of props.options || []) {
		if (!opt) continue
		list.push({
			value: String(opt.value ?? ""),
			label: String(opt.label ?? opt.value ?? ""),
			searchText: String(opt.searchText ?? ""),
		})
	}
	return list
})

const selectedOption = computed(
	() => allOptions.value.find((opt) => opt.value === props.modelValue) || null,
)

const selectedDisplayText = computed(() => {
	if (!props.modelValue) return ""
	return selectedOption.value?.label || props.modelValue
})

const showClear = computed(
	() => props.clearable && !props.disabled && String(props.modelValue || "") !== "",
)

const filteredOptions = computed(() => {
	if (!isFiltering.value) return allOptions.value
	const tokens = inputText.value.trim().toLowerCase().split(/\s+/).filter(Boolean)
	if (!tokens.length) return allOptions.value
	return allOptions.value.filter((opt) => {
		const haystack = `${opt.label} ${opt.searchText} ${opt.value}`.toLowerCase()
		return tokens.every((token) => haystack.includes(token))
	})
})

const activeOptionId = computed(() => {
	if (!isOpen.value || highlightedIndex.value < 0) return undefined
	if (highlightedIndex.value >= filteredOptions.value.length) return undefined
	return optionDomId(highlightedIndex.value)
})

watch(
	[() => props.modelValue, selectedDisplayText],
	() => {
		if (!isFiltering.value) {
			inputText.value = selectedDisplayText.value
		}
	},
	{ immediate: true },
)

watch(
	() => props.disabled,
	(disabled) => {
		if (disabled && isOpen.value) closeMenu(true)
	},
)

watch(isOpen, (open) => {
	if (open) {
		window.addEventListener("scroll", handleViewportChange, true)
		window.addEventListener("resize", handleViewportChange)
		document.addEventListener("mousedown", handleOutsideMouseDown)
		nextTick(() => {
			updateMenuPosition()
			scrollHighlightedIntoView()
		})
	} else {
		cleanupListeners()
	}
})

onBeforeUnmount(cleanupListeners)

function handleFocus() {
	if (props.disabled) return
	openMenu()
	if (inputText.value && typeof inputEl.value?.select === "function") {
		inputEl.value.select()
		justFocused = true
	}
}

function handleClick() {
	if (props.disabled) return
	if (!isOpen.value) {
		openMenu()
	}
}

function handleMouseUp(event) {
	if (justFocused) {
		event.preventDefault()
		justFocused = false
	}
}

function handleInput(event) {
	if (props.disabled) return
	inputText.value = event.target.value
	isFiltering.value = true
	if (!isOpen.value) isOpen.value = true
	highlightedIndex.value = filteredOptions.value.length ? 0 : -1
	nextTick(updateMenuPosition)
}

function handleKeydown(event) {
	if (props.disabled) return
	if (event.key === "ArrowDown") {
		event.preventDefault()
		if (!isOpen.value) {
			openMenu()
			return
		}
		moveHighlight(1)
		return
	}
	if (event.key === "ArrowUp") {
		event.preventDefault()
		if (!isOpen.value) {
			openMenu()
			return
		}
		moveHighlight(-1)
		return
	}
	if (event.key === "Enter" && isOpen.value) {
		event.preventDefault()
		const target = filteredOptions.value[highlightedIndex.value]
		if (target) selectOption(target)
		return
	}
	if (event.key === "Escape" && isOpen.value) {
		// Prevent parent FormPageSheet from closing when only dismissing this dropdown.
		event.preventDefault()
		event.stopPropagation()
		closeMenu(true)
		return
	}
	if (event.key === "Tab" && isOpen.value) {
		closeMenu(true)
	}
}

function handleBlur() {
	justFocused = false
	if (isOpen.value) {
		closeMenu(true)
	} else {
		inputText.value = selectedDisplayText.value
	}
}

function toggleOpen() {
	if (props.disabled) return
	if (isOpen.value) {
		closeMenu(true)
		return
	}
	inputEl.value?.focus()
	if (!isOpen.value) openMenu()
}

function selectOption(opt) {
	const nextVal = String(opt?.value ?? "")
	isFiltering.value = false
	isOpen.value = false
	highlightedIndex.value = -1
	inputText.value = nextVal ? opt.label : ""
	emit("update:modelValue", nextVal)
	emit("change", nextVal)
}

function clearSelection() {
	if (props.disabled) return
	isFiltering.value = false
	inputText.value = ""
	emit("update:modelValue", "")
	emit("change", "")
	inputEl.value?.focus()
	openMenu()
}

function openMenu() {
	isFiltering.value = false
	isOpen.value = true
	const idx = allOptions.value.findIndex((opt) => opt.value === props.modelValue)
	highlightedIndex.value = idx >= 0 ? idx : allOptions.value.length ? 0 : -1
}

function closeMenu(restoreText) {
	isOpen.value = false
	isFiltering.value = false
	highlightedIndex.value = -1
	if (restoreText) {
		inputText.value = selectedDisplayText.value
	}
}

function moveHighlight(step) {
	const count = filteredOptions.value.length
	if (!count) {
		highlightedIndex.value = -1
		return
	}
	const current = highlightedIndex.value
	highlightedIndex.value = current < 0 ? 0 : (current + step + count) % count
	nextTick(scrollHighlightedIntoView)
}

function scrollHighlightedIntoView() {
	if (!menuEl.value || highlightedIndex.value < 0) return
	const el = menuEl.value.children[highlightedIndex.value]
	el?.scrollIntoView?.({ block: "nearest" })
}

function handleOutsideMouseDown(event) {
	if (!isOpen.value) return
	if (rootEl.value && !rootEl.value.contains(event.target)) {
		closeMenu(true)
	}
}

function handleViewportChange(event) {
	if (!isOpen.value) return
	// Window resize delivers Window (not a DOM Node), so guard instanceof Node.
	if (event?.target instanceof Node && menuEl.value?.contains(event.target)) return
	updateMenuPosition()
}

function updateMenuPosition() {
	const trigger = inputEl.value
	if (!trigger) return
	const rect = trigger.getBoundingClientRect()
	// Fallback to absolute positioning in test environments without layout metrics.
	if (!rect.width && !rect.height) {
		menuStyle.value = {}
		return
	}
	const viewportH = window.innerHeight || 800
	const viewportW = window.innerWidth || 1280
	const menuMaxH = 248
	const gap = 4
	const spaceBelow = viewportH - rect.bottom - gap
	const spaceAbove = rect.top - gap
	const openUp = spaceBelow < 160 && spaceAbove > spaceBelow
	const width = Math.max(rect.width, Math.min(240, viewportW - 16))
	const left = Math.max(8, Math.min(rect.left, viewportW - width - 8))
	const style = {
		position: "fixed",
		left: `${Math.round(left)}px`,
		width: `${Math.round(width)}px`,
		maxHeight: `${Math.max(120, Math.min(menuMaxH, (openUp ? spaceAbove : spaceBelow) - 8))}px`,
	}
	if (openUp) {
		style.bottom = `${Math.round(viewportH - rect.top + gap)}px`
		style.top = "auto"
	} else {
		style.top = `${Math.round(rect.bottom + gap)}px`
		style.bottom = "auto"
	}
	menuStyle.value = style
}

function optionDomId(idx) {
	return `${uid}-opt-${idx}`
}

function cleanupListeners() {
	window.removeEventListener("scroll", handleViewportChange, true)
	window.removeEventListener("resize", handleViewportChange)
	document.removeEventListener("mousedown", handleOutsideMouseDown)
}
</script>

<style scoped>
.ss-root {
	position: relative;
	width: 100%;
	min-width: 0;
}
.ss-control {
	position: relative;
	width: 100%;
	display: flex;
	align-items: center;
}
.ss-input {
	width: 100%;
	padding-right: 34px;
	text-overflow: ellipsis;
}
.ss-input.field-control {
	min-height: 40px;
}
.ss-input.has-clear {
	padding-right: 58px;
}
.ss-actions {
	position: absolute;
	right: 6px;
	top: 50%;
	transform: translateY(-50%);
	display: inline-flex;
	align-items: center;
	gap: 2px;
	pointer-events: none;
}
.ss-icon-btn {
	pointer-events: auto;
	width: 24px;
	height: 24px;
	padding: 0;
	border: none;
	border-radius: 6px;
	background: transparent;
	color: var(--muted, #64748b);
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
	transition: background-color 0.12s ease, color 0.12s ease, transform 0.15s ease;
}
.ss-icon-btn:hover:not(:disabled) {
	background: rgba(100, 116, 139, 0.12);
	color: var(--text, #0f172a);
}
.ss-icon-btn:disabled {
	opacity: 0.45;
	cursor: not-allowed;
}
.ss-icon-btn .ms {
	font-size: 18px;
}
.ss-clear-btn .ms {
	font-size: 15px;
}
.ss-caret-btn.is-open .ms {
	transform: rotate(180deg);
}
.ss-menu {
	position: absolute;
	top: calc(100% + 4px);
	left: 0;
	right: 0;
	z-index: 60;
	max-height: 248px;
	overflow-y: auto;
	padding: 6px;
	background: var(--v2-surface, var(--surface, #ffffff));
	border: 1px solid var(--v2-border, var(--border, #e2e8f0));
	border-radius: 12px;
	box-shadow: 0 10px 28px rgba(15, 23, 42, 0.12);
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.ss-option {
	width: 100%;
	min-height: 36px;
	padding: 7px 10px;
	border: none;
	border-radius: 8px;
	background: transparent;
	color: var(--text, #0f172a);
	font-family: inherit;
	font-size: 13.5px;
	line-height: 1.35;
	text-align: left;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	cursor: pointer;
	transition: background-color 0.1s ease;
}
.ss-option.is-highlighted {
	background: var(--subtle-bg, #f1f5f9);
}
.ss-option.is-selected {
	background: var(--primary-light, #eaf2fb);
	color: var(--primary-dark, #005ba6);
	font-weight: 600;
}
.ss-option.is-empty-opt {
	color: var(--muted, #64748b);
}
.ss-option-label {
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.ss-option-check {
	flex-shrink: 0;
	display: inline-flex;
	align-items: center;
	color: var(--primary-dark, #005ba6);
}
.ss-option-check .ms {
	font-size: 16px;
}
.ss-empty {
	padding: 12px 10px;
	font-size: 13px;
	color: var(--muted, #64748b);
	text-align: center;
}
@media (pointer: coarse) {
	.ss-input {
		padding-right: 44px;
	}
	.ss-input.has-clear {
		padding-right: 80px;
	}
	.ss-icon-btn {
		width: 36px;
		height: 36px;
	}
}
</style>
