import { computed, onBeforeUnmount, onMounted, ref, unref, watch } from "vue"

const INTERACTIVE_SELECTOR = "button, input, select, textarea, a, [data-sheet-no-drag]"
const SHEET_HANDLE_SELECTOR = "[data-sheet-handle]"
const SHEET_EASE = "cubic-bezier(0.32, 0.72, 0, 1)"
const SETTLE_MS = 320
const TAP_SLOP_PX = 8
const EXPAND_FLICK_VELOCITY = -0.45
const FULL_DISMISS_VELOCITY = 1.1
const FULL_DISMISS_RATIO = 0.45
const RUBBER_BAND_FACTOR = 0.2
const MAX_OVERSHOOT_PX = 28
const DEFAULT_RADIUS_PX = 20

function readViewportHeight() {
	if (typeof window === "undefined") {
		return 800
	}
	const visualHeight = window.visualViewport?.height
	if (typeof visualHeight === "number" && Number.isFinite(visualHeight) && visualHeight > 0) {
		return Math.round(visualHeight)
	}
	const innerHeight = window.innerHeight
	if (typeof innerHeight === "number" && Number.isFinite(innerHeight) && innerHeight > 0) {
		return Math.round(innerHeight)
	}
	return 800
}

function prefersReducedMotion() {
	return Boolean(globalThis.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches)
}

function resolveOption(option, fallback = true) {
	if (option === undefined) {
		return fallback
	}
	if (typeof option === "function") {
		return Boolean(option())
	}
	return Boolean(unref(option))
}

function resolveElement(target) {
	if (!target) {
		return null
	}
	if (typeof target === "function") {
		return target() || null
	}
	return unref(target) || null
}

function readEventTime(event) {
	if (typeof event?.timeStamp === "number" && event.timeStamp > 0) {
		return event.timeStamp
	}
	return typeof performance !== "undefined" ? performance.now() : Date.now()
}

export function useDraggableSheet({
	sheetRef,
	backdropRef = null,
	isOpen = true,
	onClose = null,
	enabled = true,
	initialHeightRatio = 0.78,
	fullHeightRatio = 1,
	dismissThresholdPx = 100,
	dismissVelocity = 0.55,
	expandDeltaPx = 48,
} = {}) {
	const isExpanded = ref(false)
	const isDragging = ref(false)
	const viewportHeight = ref(readViewportHeight())
	const settlingHeightPx = ref(null)

	let activePointerId = null
	let captureTarget = null
	let startY = 0
	let lastY = 0
	let lastMoveTime = 0
	let samples = []
	let startHeight = 0
	let defaultHeightPx = 0
	let fullHeightPx = 0
	let startedExpanded = false
	let startedOnHandle = false
	let movedBeyondTap = false
	let modifiedHeight = false
	let ignoreNextClick = false
	let settleTimer = null
	let clickResetTimer = null

	const isSheetEnabled = () => resolveOption(enabled, true) && resolveOption(isOpen, true)

	const sheetStyle = computed(() => {
		if (!isSheetEnabled()) {
			return {}
		}
		const vpH = viewportHeight.value
		const fullPx = Math.round(vpH * fullHeightRatio)
		const defaultPx = Math.round(vpH * initialHeightRatio)
		if (isExpanded.value) {
			return {
				height: `${fullPx}px`,
				maxHeight: `${fullPx}px`,
				borderRadius: "0px",
			}
		}
		if (settlingHeightPx.value !== null) {
			return {
				height: `${settlingHeightPx.value}px`,
				maxHeight: `${defaultPx}px`,
			}
		}
		return {
			maxHeight: `${defaultPx}px`,
		}
	})

	function clearSettleTimer() {
		if (settleTimer !== null) {
			clearTimeout(settleTimer)
			settleTimer = null
		}
	}

	function clearClickResetTimer() {
		if (clickResetTimer !== null) {
			clearTimeout(clickResetTimer)
			clickResetTimer = null
		}
	}

	function scheduleIgnoreClickReset() {
		clearClickResetTimer()
		clickResetTimer = setTimeout(() => {
			ignoreNextClick = false
			clickResetTimer = null
		}, 0)
	}

	function syncViewportHeight() {
		const nextHeight = readViewportHeight()
		viewportHeight.value = nextHeight
		if (isExpanded.value && !isDragging.value && isSheetEnabled()) {
			const sheet = resolveElement(sheetRef)
			if (sheet?.style) {
				const fullPx = Math.round(nextHeight * fullHeightRatio)
				sheet.style.setProperty("height", `${fullPx}px`, "important")
				sheet.style.setProperty("max-height", `${fullPx}px`, "important")
			}
		}
	}

	function clearInlineStyles(sheet, backdrop) {
		if (sheet?.style) {
			sheet.style.removeProperty("transition")
			sheet.style.removeProperty("animation")
			sheet.style.removeProperty("transform")
			sheet.style.removeProperty("height")
			sheet.style.removeProperty("max-height")
			sheet.style.removeProperty("border-radius")
		}
		if (backdrop?.style) {
			backdrop.style.removeProperty("transition")
			backdrop.style.removeProperty("opacity")
		}
	}

	function releaseCapture() {
		if (captureTarget && activePointerId !== null) {
			try {
				if (captureTarget.hasPointerCapture?.(activePointerId)) {
					captureTarget.releasePointerCapture?.(activePointerId)
				}
			} catch {
				// Synthetic PointerEvent in test environments has no active pointer capture.
			}
		}
		captureTarget = null
		activePointerId = null
	}

	function settleToState(nextExpanded, { animateHeight = false } = {}) {
		const sheet = resolveElement(sheetRef)
		const backdrop = resolveElement(backdropRef)
		const vpH = readViewportHeight()
		viewportHeight.value = vpH
		const fullPx = Math.round(vpH * fullHeightRatio)
		const defaultPx = Math.round(vpH * initialHeightRatio)
		const durationMs = prefersReducedMotion() ? 0 : SETTLE_MS

		isExpanded.value = nextExpanded
		isDragging.value = false
		clearSettleTimer()

		if (!sheet?.style) {
			settlingHeightPx.value = null
			if (backdrop?.style) {
				backdrop.style.removeProperty("transition")
				backdrop.style.removeProperty("opacity")
			}
			return
		}

		if (durationMs > 0) {
			sheet.style.setProperty("animation", "none")
			sheet.style.setProperty(
				"transition",
				`transform ${durationMs}ms ${SHEET_EASE}, height ${durationMs}ms ${SHEET_EASE}, max-height ${durationMs}ms ${SHEET_EASE}, border-radius ${durationMs}ms ${SHEET_EASE}`,
			)
			if (backdrop?.style) {
				backdrop.style.setProperty("transition", `opacity ${durationMs}ms ${SHEET_EASE}`)
				backdrop.style.removeProperty("opacity")
			}
		} else {
			sheet.style.setProperty("animation", "none")
			sheet.style.setProperty("transition", "none")
			if (backdrop?.style) {
				backdrop.style.removeProperty("transition")
				backdrop.style.removeProperty("opacity")
			}
		}

		sheet.style.setProperty("transform", "translate3d(0, 0, 0)")

		if (nextExpanded) {
			settlingHeightPx.value = null
			sheet.style.setProperty("height", `${fullPx}px`, "important")
			sheet.style.setProperty("max-height", `${fullPx}px`, "important")
			sheet.style.setProperty("border-radius", "0px", "important")
		} else if (animateHeight && durationMs > 0) {
			const targetPx = startedExpanded ? defaultPx : Math.min(startHeight || defaultPx, defaultPx)
			settlingHeightPx.value = targetPx
			sheet.style.setProperty("height", `${targetPx}px`, "important")
			sheet.style.setProperty("max-height", `${defaultPx}px`, "important")
			sheet.style.setProperty("border-radius", `${DEFAULT_RADIUS_PX}px ${DEFAULT_RADIUS_PX}px 0 0`, "important")
		} else {
			settlingHeightPx.value = null
			sheet.style.removeProperty("height")
			sheet.style.removeProperty("max-height")
			sheet.style.removeProperty("border-radius")
		}

		const finalize = () => {
			settleTimer = null
			settlingHeightPx.value = null
			if (sheet?.style) {
				sheet.style.removeProperty("transition")
				sheet.style.removeProperty("transform")
				// Keep inline animation: none until reset() so CSS entrance keyframes never replay on settle.
				if (!isExpanded.value) {
					sheet.style.removeProperty("height")
					sheet.style.removeProperty("max-height")
					sheet.style.removeProperty("border-radius")
				}
			}
			if (backdrop?.style) {
				backdrop.style.removeProperty("transition")
				backdrop.style.removeProperty("opacity")
			}
		}

		if (durationMs === 0) {
			finalize()
		} else {
			settleTimer = setTimeout(finalize, durationMs + 20)
		}
	}

	function handlePointerDown(event) {
		if (!isSheetEnabled()) {
			return
		}
		if (event.button !== undefined && event.button !== 0) {
			return
		}
		if (activePointerId !== null) {
			return
		}
		const sheet = resolveElement(sheetRef)
		if (!sheet) {
			return
		}

		const target = event.target
		const onHandle = Boolean(target?.closest?.(SHEET_HANDLE_SELECTOR))
		if (!onHandle && target?.closest?.(INTERACTIVE_SELECTOR)) {
			return
		}

		clearSettleTimer()
		settlingHeightPx.value = null

		const vpH = readViewportHeight()
		viewportHeight.value = vpH
		defaultHeightPx = Math.round(vpH * initialHeightRatio)
		fullHeightPx = Math.round(vpH * fullHeightRatio)
		const measured = sheet.getBoundingClientRect?.().height || 0
		startHeight = measured > 0 ? Math.round(measured) : isExpanded.value ? fullHeightPx : defaultHeightPx

		activePointerId = event.pointerId ?? 0
		captureTarget = event.currentTarget || null
		startY = event.clientY
		lastY = event.clientY
		lastMoveTime = readEventTime(event)
		samples = [{ y: startY, t: lastMoveTime }]
		startedExpanded = isExpanded.value
		startedOnHandle = onHandle
		movedBeyondTap = false
		modifiedHeight = false
		isDragging.value = true

		try {
			captureTarget?.setPointerCapture?.(activePointerId)
		} catch {
			// Ignore in environments without real pointer capture.
		}

		sheet.style.setProperty("transition", "none")
		sheet.style.setProperty("animation", "none")
		const backdrop = resolveElement(backdropRef)
		if (backdrop?.style) {
			backdrop.style.setProperty("transition", "none")
		}
	}

	function handlePointerMove(event) {
		if (activePointerId === null) {
			return
		}
		if (event.pointerId !== undefined && event.pointerId !== activePointerId) {
			return
		}
		const sheet = resolveElement(sheetRef)
		if (!sheet?.style) {
			return
		}
		const backdrop = resolveElement(backdropRef)

		const currentY = event.clientY
		const deltaY = currentY - startY
		const now = readEventTime(event)
		if (currentY !== lastY) {
			lastY = currentY
			lastMoveTime = now
		}
		samples.push({ y: currentY, t: now })
		while (samples.length > 2 && now - samples[0].t > 120) {
			samples.shift()
		}

		if (Math.abs(deltaY) >= TAP_SLOP_PX) {
			movedBeyondTap = true
		}

		if (!startedExpanded) {
			if (deltaY < 0) {
				// Pulling UP from default toward full screen, with rubber-band past full.
				const rawHeight = startHeight - deltaY
				let nextHeight = rawHeight
				let radius = DEFAULT_RADIUS_PX
				if (rawHeight <= fullHeightPx) {
					const span = Math.max(1, fullHeightPx - startHeight)
					const progress = Math.min(1, Math.max(0, (rawHeight - startHeight) / span))
					radius = Math.round(DEFAULT_RADIUS_PX * (1 - progress))
				} else {
					const overshoot = rawHeight - fullHeightPx
					nextHeight = fullHeightPx + Math.min(MAX_OVERSHOOT_PX, overshoot * RUBBER_BAND_FACTOR)
					radius = 0
				}
				modifiedHeight = true
				sheet.style.setProperty("transform", "translate3d(0, 0, 0)")
				sheet.style.setProperty("height", `${Math.round(nextHeight)}px`, "important")
				sheet.style.setProperty("max-height", `${Math.round(Math.max(nextHeight, fullHeightPx))}px`, "important")
				sheet.style.setProperty(
					"border-radius",
					radius === 0 ? "0px" : `${radius}px ${radius}px 0 0`,
					"important",
				)
				if (backdrop?.style) {
					backdrop.style.setProperty("opacity", "1")
				}
			} else {
				// Pulling DOWN from default to dismiss, linking backdrop opacity 1:1.
				if (modifiedHeight) {
					sheet.style.removeProperty("height")
					sheet.style.removeProperty("max-height")
					sheet.style.removeProperty("border-radius")
					modifiedHeight = false
				}
				sheet.style.setProperty("transform", `translate3d(0, ${Math.round(deltaY)}px, 0)`)
				if (backdrop?.style) {
					const travel = Math.max(startHeight, 240)
					const progress = Math.min(1, Math.max(0, deltaY / travel))
					backdrop.style.setProperty("opacity", String(Number((1 - progress).toFixed(3))))
				}
			}
			return
		}

		// Dragging while already at full screen.
		if (deltaY < 0) {
			const damped = Math.min(MAX_OVERSHOOT_PX, Math.abs(deltaY) * RUBBER_BAND_FACTOR)
			const nextHeight = fullHeightPx + damped
			modifiedHeight = true
			sheet.style.setProperty("transform", "translate3d(0, 0, 0)")
			sheet.style.setProperty("height", `${Math.round(nextHeight)}px`, "important")
			sheet.style.setProperty("max-height", `${Math.round(nextHeight)}px`, "important")
			sheet.style.setProperty("border-radius", "0px", "important")
			if (backdrop?.style) {
				backdrop.style.setProperty("opacity", "1")
			}
			return
		}

		const collapseRange = Math.max(1, fullHeightPx - defaultHeightPx)
		modifiedHeight = true
		if (deltaY <= collapseRange) {
			const nextHeight = fullHeightPx - deltaY
			const progress = Math.min(1, Math.max(0, deltaY / collapseRange))
			const radius = Math.round(DEFAULT_RADIUS_PX * progress)
			sheet.style.setProperty("transform", "translate3d(0, 0, 0)")
			sheet.style.setProperty("height", `${Math.round(nextHeight)}px`, "important")
			sheet.style.setProperty("max-height", `${fullHeightPx}px`, "important")
			sheet.style.setProperty(
				"border-radius",
				radius === 0 ? "0px" : `${radius}px ${radius}px 0 0`,
				"important",
			)
			if (backdrop?.style) {
				backdrop.style.setProperty("opacity", "1")
			}
		} else {
			const extraDown = deltaY - collapseRange
			sheet.style.setProperty("height", `${defaultHeightPx}px`, "important")
			sheet.style.setProperty("max-height", `${defaultHeightPx}px`, "important")
			sheet.style.setProperty("border-radius", `${DEFAULT_RADIUS_PX}px ${DEFAULT_RADIUS_PX}px 0 0`, "important")
			sheet.style.setProperty("transform", `translate3d(0, ${Math.round(extraDown)}px, 0)`)
			if (backdrop?.style) {
				const travel = Math.max(defaultHeightPx, 240)
				const progress = Math.min(1, Math.max(0, extraDown / travel))
				backdrop.style.setProperty("opacity", String(Number((1 - progress).toFixed(3))))
			}
		}
	}

	function computeReleaseVelocity(currentY, now) {
		if (currentY !== lastY) {
			lastY = currentY
			lastMoveTime = now
			samples.push({ y: currentY, t: now })
		}
		if (now - lastMoveTime > 60) {
			return 0
		}
		let refSample = null
		for (let i = samples.length - 1; i >= 0; i -= 1) {
			const sample = samples[i]
			const dt = lastMoveTime - sample.t
			if (dt > 80) {
				break
			}
			if (dt >= 8) {
				refSample = sample
			}
		}
		if (!refSample) {
			return 0
		}
		return (lastY - refSample.y) / (lastMoveTime - refSample.t)
	}

	function handlePointerUp(event) {
		if (activePointerId === null) {
			return
		}
		if (event.pointerId !== undefined && event.pointerId !== activePointerId) {
			return
		}

		const currentY = event.clientY
		const deltaY = currentY - startY
		const now = readEventTime(event)
		const releaseVelocity = computeReleaseVelocity(currentY, now)

		const wasTap = !movedBeyondTap && Math.abs(deltaY) < TAP_SLOP_PX
		const wasOnHandle = startedOnHandle
		const hadHeightChange = modifiedHeight
		const vpH = viewportHeight.value || readViewportHeight()

		releaseCapture()

		if (wasTap) {
			if (wasOnHandle) {
				ignoreNextClick = true
				scheduleIgnoreClickReset()
				settleToState(!startedExpanded, { animateHeight: true })
			} else {
				settleToState(startedExpanded, { animateHeight: false })
			}
			return
		}

		if (wasOnHandle) {
			ignoreNextClick = true
			scheduleIgnoreClickReset()
		}

		if (!startedExpanded) {
			if (releaseVelocity < EXPAND_FLICK_VELOCITY || deltaY <= -expandDeltaPx) {
				settleToState(true, { animateHeight: true })
				return
			}
			if (releaseVelocity > dismissVelocity || deltaY >= dismissThresholdPx) {
				reset()
				onClose?.()
				return
			}
			settleToState(false, { animateHeight: hadHeightChange })
			return
		}

		// Released while starting from full screen.
		if (
			(releaseVelocity > FULL_DISMISS_VELOCITY && deltaY >= dismissThresholdPx) ||
			deltaY >= vpH * FULL_DISMISS_RATIO
		) {
			reset()
			onClose?.()
			return
		}
		if (releaseVelocity > dismissVelocity || deltaY >= expandDeltaPx) {
			settleToState(false, { animateHeight: true })
			return
		}
		settleToState(true, { animateHeight: true })
	}

	function handlePointerCancel(event) {
		if (activePointerId === null) {
			return
		}
		if (event?.pointerId !== undefined && event.pointerId !== activePointerId) {
			return
		}
		const hadHeightChange = modifiedHeight
		releaseCapture()
		settleToState(startedExpanded, { animateHeight: hadHeightChange })
	}

	function toggleExpanded(event) {
		if (!isSheetEnabled()) {
			return
		}
		const isKeyboard = event?.detail === 0
		if (!isKeyboard && ignoreNextClick) {
			ignoreNextClick = false
			clearClickResetTimer()
			return
		}
		ignoreNextClick = false
		clearClickResetTimer()
		startedExpanded = isExpanded.value
		settleToState(!isExpanded.value, { animateHeight: true })
	}

	function reset() {
		clearSettleTimer()
		clearClickResetTimer()
		releaseCapture()
		ignoreNextClick = false
		movedBeyondTap = false
		modifiedHeight = false
		samples = []
		isDragging.value = false
		isExpanded.value = false
		settlingHeightPx.value = null
		clearInlineStyles(resolveElement(sheetRef), resolveElement(backdropRef))
	}

	watch(
		() => resolveOption(isOpen, true),
		(openNow) => {
			if (!openNow) {
				reset()
			} else {
				syncViewportHeight()
			}
		},
	)

	watch(
		() => resolveOption(enabled, true),
		(enabledNow) => {
			if (!enabledNow) {
				reset()
			} else {
				syncViewportHeight()
			}
		},
	)

	onMounted(() => {
		syncViewportHeight()
		if (typeof window !== "undefined") {
			window.addEventListener("resize", syncViewportHeight)
			window.visualViewport?.addEventListener?.("resize", syncViewportHeight)
		}
	})

	onBeforeUnmount(() => {
		reset()
		if (typeof window !== "undefined") {
			window.removeEventListener("resize", syncViewportHeight)
			window.visualViewport?.removeEventListener?.("resize", syncViewportHeight)
		}
	})

	return {
		isExpanded,
		isDragging,
		sheetStyle,
		handlePointerDown,
		handlePointerMove,
		handlePointerUp,
		handlePointerCancel,
		toggleExpanded,
		reset,
	}
}
