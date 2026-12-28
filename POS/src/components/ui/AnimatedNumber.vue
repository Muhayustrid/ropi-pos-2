<template>
	<span ref="rootRef" class="pn-an"
		><template v-for="tok in tokens" :key="tok.key"
			><span
				v-if="tok.isDigit"
				:ref="(el) => setDigitRef(tok.key, el)"
				class="pn-an-digit"
				><span class="pn-an-digit-cur">{{ tok.ch }}</span></span
			><span v-else class="pn-an-sep">{{ tok.ch }}</span></template
		></span
	>
</template>

<script setup>
import {
	computed,
	nextTick,
	onBeforeUnmount,
	onMounted,
	ref,
	watch,
} from "vue"

const props = defineProps({
	text: { type: String, required: true },
	value: { type: Number, default: null },
	animateOnMount: { type: Boolean, default: false },
	stagger: { type: Boolean, default: false },
})
const emit = defineEmits(["change"])

const rootRef = ref(null)
const digitEls = new Map()
const activeAnims = new WeakMap()
const cleanupTimers = new WeakMap()

const DIGIT_DURATION_MS = 220
const STAGGER_DIGIT_DURATION_MS = 280
const MOUNT_DIGIT_DURATION_MS = 300
const MOUNT_TEXT_DURATION_MS = 220
const SWAP_DURATION_MS = 160
const EASE_OUT = "cubic-bezier(0.23, 1, 0.32, 1)"

function prefersReducedMotion() {
	return (
		typeof window !== "undefined" &&
		typeof window.matchMedia === "function" &&
		window.matchMedia("(prefers-reduced-motion: reduce)").matches
	)
}

function parseNumeric(str) {
	const raw = String(str ?? "").trim()
	if (!raw || raw === "-") {
		return null
	}
	const match = raw.match(/([+-])?\s*(?:Rp\.?\s*)?([+-])?\s*(\d[\d.,]*)/i)
	if (!match) {
		return null
	}
	const sign = match[1] === "-" || match[2] === "-" ? -1 : 1
	let numText = match[3]
	const hasComma = numText.includes(",")
	const hasDot = numText.includes(".")
	if (hasComma && hasDot) {
		numText = numText.replace(/\./g, "").replace(",", ".")
	} else if (hasComma) {
		numText = numText.replace(",", ".")
	} else if (hasDot && /^\d{1,3}(?:\.\d{3})+$/.test(numText)) {
		numText = numText.replace(/\./g, "")
	}
	const num = Number(numText)
	return Number.isFinite(num) ? sign * num : null
}

function numericDirection(prevText, nextText, prevVal, nextVal) {
	if (
		typeof prevVal === "number" &&
		Number.isFinite(prevVal) &&
		typeof nextVal === "number" &&
		Number.isFinite(nextVal) &&
		prevVal !== nextVal
	) {
		return nextVal > prevVal ? "up" : "down"
	}
	const prevNum = parseNumeric(prevText)
	const nextNum = parseNumeric(nextText)
	if (prevNum !== null && nextNum !== null && prevNum !== nextNum) {
		return nextNum > prevNum ? "up" : "down"
	}
	return null
}

function tokenize(str) {
	const chars = Array.from(String(str ?? ""))
	const groups = []
	for (let i = 0; i < chars.length; i += 1) {
		const ch = chars[i]
		const isDigit = ch >= "0" && ch <= "9"
		if (isDigit) {
			groups.push({ ch, isDigit: true })
		} else if (groups.length && !groups.at(-1).isDigit) {
			groups.at(-1).ch += ch
		} else {
			groups.push({ ch, isDigit: false })
		}
	}
	let digitFromRight = 0
	let sepFromRight = 0
	for (let i = groups.length - 1; i >= 0; i -= 1) {
		groups[i].key = groups[i].isDigit
			? `d${digitFromRight++}`
			: `s${sepFromRight++}`
	}
	return groups
}

const tokens = computed(() => tokenize(props.text))

function setDigitRef(key, el) {
	if (el) {
		digitEls.set(key, el)
	} else {
		digitEls.delete(key)
	}
}

function stopAnim(el) {
	const prevAnim = activeAnims.get(el)
	if (prevAnim) {
		try {
			prevAnim.cancel()
		} catch {
			// Ignore cancel errors on detached nodes.
		}
		activeAnims.delete(el)
	}
	const timer = cleanupTimers.get(el)
	if (timer) {
		clearTimeout(timer)
		cleanupTimers.delete(el)
	}
}

function animateDigitRoll(slotEl, prevCh, dir, duration, delay) {
	const curEl = slotEl?.querySelector?.(".pn-an-digit-cur")
	if (!curEl || typeof curEl.animate !== "function") {
		return
	}
	stopAnim(curEl)
	curEl.setAttribute("data-prev", prevCh)
	curEl.setAttribute("data-roll", dir)
	const fromY = dir === "up" ? "100%" : "-100%"
	const anim = curEl.animate(
		[{ transform: `translateY(${fromY})` }, { transform: "translateY(0)" }],
		{ duration, delay, easing: EASE_OUT, fill: "backwards" },
	)
	activeAnims.set(curEl, anim)
	const clear = () => {
		if (activeAnims.get(curEl) === anim) {
			activeAnims.delete(curEl)
		}
		curEl.removeAttribute("data-roll")
		curEl.removeAttribute("data-prev")
	}
	anim.onfinish = clear
	anim.oncancel = clear
	cleanupTimers.set(curEl, setTimeout(clear, duration + delay + 80))
}

function animateMountDigits() {
	let idx = 0
	for (const tok of tokens.value) {
		if (!tok.isDigit) {
			continue
		}
		const slotEl = digitEls.get(tok.key)
		const curEl = slotEl?.querySelector?.(".pn-an-digit-cur")
		if (!curEl || typeof curEl.animate !== "function") {
			idx += 1
			continue
		}
		stopAnim(curEl)
		const delay = Math.min(idx++ * 20, 100)
		const anim = curEl.animate(
			[
				{ transform: "translateY(105%)", opacity: 0.15 },
				{ transform: "translateY(0)", opacity: 1 },
			],
			{
				duration: MOUNT_DIGIT_DURATION_MS,
				delay,
				easing: EASE_OUT,
				fill: "backwards",
			},
		)
		activeAnims.set(curEl, anim)
		anim.onfinish = () => {
			if (activeAnims.get(curEl) === anim) {
				activeAnims.delete(curEl)
			}
		}
		anim.oncancel = () => {
			if (activeAnims.get(curEl) === anim) {
				activeAnims.delete(curEl)
			}
		}
	}
}

function animateTextSwap(
	fromOpacity = 0.45,
	fromY = -3,
	duration = SWAP_DURATION_MS,
) {
	const root = rootRef.value
	if (!root || typeof root.animate !== "function") {
		return
	}
	stopAnim(root)
	const anim = root.animate(
		[
			{ opacity: fromOpacity, transform: `translateY(${fromY}px)` },
			{ opacity: 1, transform: "translateY(0)" },
		],
		{ duration, easing: EASE_OUT },
	)
	activeAnims.set(root, anim)
	anim.onfinish = () => {
		if (activeAnims.get(root) === anim) {
			activeAnims.delete(root)
		}
	}
}

onMounted(async () => {
	if (!props.animateOnMount || prefersReducedMotion()) {
		return
	}
	await nextTick()
	if (parseNumeric(props.text) !== null) {
		animateMountDigits()
	} else {
		animateTextSwap(0, 5, MOUNT_TEXT_DURATION_MS)
	}
})

watch(
	() => [props.text, props.value],
	async ([nextText, nextVal], [prevText, prevVal]) => {
		if (nextText === prevText || prefersReducedMotion()) {
			return
		}
		const prevTokens = tokenize(prevText)
		const nextTokens = tokenize(nextText)
		const prevNum = parseNumeric(prevText)
		const nextNum = parseNumeric(nextText)
		const dir = numericDirection(prevText, nextText, prevVal, nextVal)
		await nextTick()

		if (prevNum === null && nextNum !== null) {
			animateMountDigits()
			emit("change", "up")
			return
		}
		if (nextNum === null || !dir) {
			animateTextSwap()
			emit("change", "swap")
			return
		}

		const prevMap = new Map(
			prevTokens.filter((tok) => tok.isDigit).map((tok) => [tok.key, tok.ch]),
		)
		const changed = []
		for (const tok of nextTokens) {
			if (!tok.isDigit) {
				continue
			}
			const prevCh = prevMap.get(tok.key) ?? ""
			if (prevCh !== tok.ch) {
				const el = digitEls.get(tok.key)
				if (el) {
					changed.push({ el, prevCh })
				}
			}
		}
		const duration = props.stagger
			? STAGGER_DIGIT_DURATION_MS
			: DIGIT_DURATION_MS
		const useStagger = props.stagger && changed.length > 1
		changed.forEach(({ el, prevCh }, idx) => {
			const delay = useStagger ? Math.min(idx * 16, 72) : 0
			animateDigitRoll(el, prevCh, dir, duration, delay)
		})
		emit("change", dir)
	},
)

onBeforeUnmount(() => {
	for (const slotEl of digitEls.values()) {
		const curEl = slotEl?.querySelector?.(".pn-an-digit-cur")
		if (curEl) {
			stopAnim(curEl)
		}
	}
	if (rootRef.value) {
		stopAnim(rootRef.value)
	}
	digitEls.clear()
})
</script>

<style scoped>
.pn-an {
	display: inline-block;
	font-variant-numeric: tabular-nums;
	white-space: pre;
}
.pn-an-digit {
	position: relative;
	display: inline-block;
	overflow: hidden;
	vertical-align: bottom;
}
.pn-an-digit-cur {
	position: relative;
	display: inline-block;
}
.pn-an-digit-cur::after {
	content: attr(data-prev);
	position: absolute;
	left: 0;
	right: 0;
	opacity: 0;
	pointer-events: none;
}
.pn-an-digit-cur[data-roll="up"]::after {
	top: -100%;
	opacity: 1;
}
.pn-an-digit-cur[data-roll="down"]::after {
	top: 100%;
	opacity: 1;
}
.pn-an-sep {
	display: inline;
}
</style>
