import { onBeforeUnmount, onMounted, ref, unref } from "vue"

const OVERLAY_OPEN_SELECTOR = [
	'[aria-modal="true"]',
	'[role="dialog"]',
	'[role="alertdialog"]',
	".is-mobile-open",
	".is-sheet-dragging",
	".form-sheet-dragging",
	".slide-drawer-backdrop",
	".cashier-modal-backdrop",
	".form-page-sheet",
	".cart-mobile-backdrop",
	"[data-user-menu]",
	"[data-action-menu-panel]",
	".filter-popover",
	'[role="listbox"]',
	'[role="menu"]',
].join(", ")

const BLOCKED_TARGET_SELECTOR = [
	"[data-sheet-handle]",
	"[data-sheet-no-drag]",
	"[data-no-pull-refresh]",
	"[data-mobile-cart-bar]",
	".pn-bottom-nav",
	".shell-header",
	".cashier-cart-panel",
	".slide-drawer-panel",
	".form-sheet",
	".form-page-sheet",
	".cashier-modal-window",
	"input",
	"textarea",
	"select",
	'[contenteditable="true"]',
	'[role="slider"]',
].join(", ")

const PTR_EASE = "cubic-bezier(0.32, 0.72, 0, 1)"
const SETTLE_MS = 220
const REST_Y_PX = 14
const HIDDEN_Y_PX = -56
const MIN_REFRESH_VISUAL_MS = 320
const CLICK_SUPPRESS_MS = 140

function resolveElement(target) {
	if (!target) {
		return null
	}
	return typeof target === "function" ? target() || null : unref(target) || null
}

function resolveOption(option, fallback = true) {
	if (option === undefined) {
		return fallback
	}
	return typeof option === "function" ? Boolean(option()) : Boolean(unref(option))
}

function prefersReducedMotion() {
	return Boolean(globalThis.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches)
}

function readWindowScrollTop() {
	if (typeof window === "undefined") {
		return 0
	}
	return Math.max(
		window.scrollY || 0,
		document.documentElement?.scrollTop || 0,
		document.body?.scrollTop || 0,
	)
}

function isScrollableVertically(el) {
	if (!el || typeof window === "undefined") {
		return false
	}
	if (el.scrollHeight <= el.clientHeight + 1) {
		return false
	}
	const overflowY = window.getComputedStyle?.(el)?.overflowY || ""
	return overflowY === "auto" || overflowY === "scroll" || overflowY === "overlay"
}

export function hasBlockingOverlay() {
	if (typeof document === "undefined") {
		return false
	}
	const nodes = document.querySelectorAll(OVERLAY_OPEN_SELECTOR)
	for (const el of nodes) {
		const style = window.getComputedStyle?.(el)
		if (style && (style.display === "none" || style.visibility === "hidden")) {
			continue
		}
		return true
	}
	return false
}

export function isBlockedPullTarget(target) {
	if (!target || typeof target.closest !== "function") {
		return false
	}
	return Boolean(target.closest(BLOCKED_TARGET_SELECTOR))
}

export function isAtTopForTarget(target) {
	if (readWindowScrollTop() > 1) {
		return false
	}
	let node = target && target.nodeType === 1 ? target : target?.parentElement || null
	while (node && node !== document.body && node !== document.documentElement) {
		if (node.scrollTop > 1 && isScrollableVertically(node)) {
			return false
		}
		node = node.parentElement
	}
	return true
}

export function usePullToRefresh({
	containerRef,
	indicatorRef,
	iconRef = null,
	onRefresh,
	enabled = true,
	thresholdPx = 64,
	maxPullPx = 104,
	deadzonePx = 14,
} = {}) {
	const isPulling = ref(false)
	const isArmed = ref(false)
	const isRefreshing = ref(false)

	let candidate = false
	let active = false
	let startX = 0
	let startY = 0
	let pullPx = 0
	let startTarget = null
	let boundContainer = null
	let hideTimer = null
	let suppressClickUntil = 0
	let mounted = true

	function clearHideTimer() {
		if (hideTimer !== null) {
			clearTimeout(hideTimer)
			hideTimer = null
		}
	}

	function writeIndicator(yPx, opacity, { animate = false, rotationDeg = null } = {}) {
		const indicator = resolveElement(indicatorRef)
		const icon = resolveElement(iconRef)
		const duration = animate && !prefersReducedMotion() ? SETTLE_MS : 0
		if (indicator?.style) {
			indicator.style.transition =
				duration > 0
					? `transform ${duration}ms ${PTR_EASE}, opacity ${duration}ms ${PTR_EASE}`
					: "none"
			indicator.style.transform = `translate3d(-50%, ${Math.round(yPx)}px, 0)`
			indicator.style.opacity = String(Math.max(0, Math.min(1, opacity)))
		}
		if (icon?.style) {
			if (rotationDeg === null || prefersReducedMotion()) {
				icon.style.removeProperty("transform")
			} else {
				icon.style.transform = `rotate(${Math.round(rotationDeg)}deg)`
			}
		}
	}

	function resetVisual(animate = true) {
		clearHideTimer()
		isPulling.value = false
		isArmed.value = false
		pullPx = 0
		writeIndicator(HIDDEN_Y_PX, 0, { animate, rotationDeg: null })
	}

	function cancelGesture() {
		const wasActive = active
		candidate = false
		active = false
		startTarget = null
		if (wasActive && !isRefreshing.value) {
			resetVisual(true)
		}
	}

	function handleCaptureClick(event) {
		if (Date.now() <= suppressClickUntil) {
			event.preventDefault()
			event.stopPropagation()
			suppressClickUntil = 0
		}
	}

	function onTouchStart(event) {
		if (isRefreshing.value || !resolveOption(enabled, true) || typeof onRefresh !== "function") {
			candidate = false
			return
		}
		if (!event.touches || event.touches.length !== 1) {
			cancelGesture()
			return
		}
		const target = event.target
		if (hasBlockingOverlay() || isBlockedPullTarget(target) || !isAtTopForTarget(target)) {
			candidate = false
			return
		}
		clearHideTimer()
		candidate = true
		active = false
		pullPx = 0
		startTarget = target
		startX = event.touches[0].clientX
		startY = event.touches[0].clientY
	}

	function onTouchMove(event) {
		if (!candidate && !active) {
			return
		}
		if (
			isRefreshing.value ||
			!event.touches ||
			event.touches.length !== 1 ||
			hasBlockingOverlay()
		) {
			cancelGesture()
			return
		}

		const touch = event.touches[0]
		const dx = touch.clientX - startX
		const dy = touch.clientY - startY

		if (!active) {
			if (dy <= 0) {
				candidate = false
				return
			}
			if (Math.abs(dx) > 10 && Math.abs(dx) * 1.35 >= dy) {
				candidate = false
				return
			}
			if (!isAtTopForTarget(startTarget)) {
				candidate = false
				return
			}
			if (dy < deadzonePx) {
				return
			}
			active = true
			isPulling.value = true
		}

		if (event.cancelable) {
			event.preventDefault()
		}

		const effectiveDy = Math.max(0, dy - deadzonePx)
		pullPx = maxPullPx * (1 - Math.exp(-effectiveDy / 140))
		const progress = Math.min(1, pullPx / thresholdPx)
		const armedNow = pullPx >= thresholdPx
		if (isArmed.value !== armedNow) {
			isArmed.value = armedNow
		}
		writeIndicator(pullPx - 44, Math.min(1, pullPx / 26), {
			animate: false,
			rotationDeg: progress * 270,
		})
	}

	async function triggerRefresh() {
		isRefreshing.value = true
		isPulling.value = false
		isArmed.value = false
		writeIndicator(REST_Y_PX, 1, { animate: true, rotationDeg: null })

		const startedAt = Date.now()
		try {
			await onRefresh()
		} catch {
			// Caller handles user-facing errors; never leave the refresh indicator stuck.
		} finally {
			const elapsed = Date.now() - startedAt
			const remaining = Math.max(0, MIN_REFRESH_VISUAL_MS - elapsed)
			const finish = () => {
				if (!mounted) {
					return
				}
				isRefreshing.value = false
				resetVisual(true)
			}
			if (remaining > 0) {
				clearHideTimer()
				hideTimer = setTimeout(finish, remaining)
			} else {
				finish()
			}
		}
	}

	function onTouchEnd() {
		if (!active) {
			candidate = false
			startTarget = null
			return
		}
		const shouldRefresh = pullPx >= thresholdPx && !hasBlockingOverlay()
		candidate = false
		active = false
		startTarget = null
		suppressClickUntil = Date.now() + CLICK_SUPPRESS_MS

		if (shouldRefresh) {
			void triggerRefresh()
		} else {
			resetVisual(true)
		}
	}

	function onTouchCancel() {
		cancelGesture()
	}

	function bind() {
		const el = resolveElement(containerRef)
		if (!el || el === boundContainer) {
			return
		}
		unbind()
		boundContainer = el
		el.addEventListener("touchstart", onTouchStart, { passive: true })
		el.addEventListener("touchmove", onTouchMove, { passive: false })
		el.addEventListener("touchend", onTouchEnd, { passive: true })
		el.addEventListener("touchcancel", onTouchCancel, { passive: true })
		el.addEventListener("click", handleCaptureClick, { capture: true })
		resetVisual(false)
	}

	function unbind() {
		if (!boundContainer) {
			return
		}
		boundContainer.removeEventListener("touchstart", onTouchStart)
		boundContainer.removeEventListener("touchmove", onTouchMove)
		boundContainer.removeEventListener("touchend", onTouchEnd)
		boundContainer.removeEventListener("touchcancel", onTouchCancel)
		boundContainer.removeEventListener("click", handleCaptureClick, { capture: true })
		boundContainer = null
	}

	onMounted(() => {
		mounted = true
		bind()
	})

	onBeforeUnmount(() => {
		mounted = false
		clearHideTimer()
		unbind()
	})

	return {
		isPulling,
		isArmed,
		isRefreshing,
		bind,
		unbind,
	}
}
