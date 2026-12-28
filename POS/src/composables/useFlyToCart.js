import { onBeforeUnmount } from "vue"

const MAX_GHOSTS = 6
const FLIGHT_MS = 340
const LAND_CALLBACK_MS = 230
const SAFETY_CLEANUP_MS = 480
const RECOIL_MS = 220
const CATCH_CLASS_MS = 280
const FLIGHT_X_EASE = "cubic-bezier(0.22, 0.61, 0.36, 1)"
const EASE_OUT = "cubic-bezier(0.23, 1, 0.32, 1)"

function prefersReducedMotion() {
	return (
		typeof window !== "undefined" &&
		typeof window.matchMedia === "function" &&
		window.matchMedia("(prefers-reduced-motion: reduce)").matches
	)
}

function isRectVisible(rect) {
	return Boolean(rect && rect.width > 0 && rect.height > 0)
}

function createGhostElement(imageSrc, isPackage) {
	const xWrap = document.createElement("div")
	xWrap.className = "pn-fly-x"
	xWrap.setAttribute("aria-hidden", "true")

	const yWrap = document.createElement("div")
	yWrap.className = "pn-fly-y"

	if (imageSrc) {
		const img = document.createElement("img")
		img.className = "pn-fly-thumb"
		img.src = imageSrc
		img.alt = ""
		yWrap.appendChild(img)
	} else {
		const icon = document.createElement("span")
		icon.className = "ms pn-fly-icon"
		icon.textContent = isPackage ? "shopping_bag" : "bakery_dining"
		yWrap.appendChild(icon)
	}

	xWrap.appendChild(yWrap)
	return { xWrap, yWrap }
}

export function useFlyToCart() {
	const activeGhosts = new Set()
	const timers = new Set()
	const pulseAnims = new WeakMap()
	const catchTimers = new WeakMap()

	function removeGhost(entry) {
		if (!activeGhosts.has(entry)) {
			return
		}
		activeGhosts.delete(entry)
		clearTimeout(entry.safetyTimer)
		try {
			entry.xAnim?.cancel?.()
		} catch {
			// Ignore cancel errors on detached nodes.
		}
		try {
			entry.yAnim?.cancel?.()
		} catch {
			// Ignore cancel errors on detached nodes.
		}
		entry.xWrap.remove()
	}

	function pulseTarget(el) {
		if (!el) {
			return
		}
		const prevTimer = catchTimers.get(el)
		if (prevTimer) {
			clearTimeout(prevTimer)
		}
		el.classList?.add?.("is-catching")
		catchTimers.set(
			el,
			setTimeout(() => {
				el.classList?.remove?.("is-catching")
				catchTimers.delete(el)
			}, CATCH_CLASS_MS),
		)

		if (prefersReducedMotion() || typeof el.animate !== "function") {
			return
		}
		const prev = pulseAnims.get(el)
		if (prev) {
			try {
				prev.cancel()
			} catch {
				// Ignore cancel errors.
			}
		}
		const anim = el.animate(
			[
				{ transform: "scale(1)", offset: 0 },
				{ transform: "scale(0.95)", offset: 0.28 },
				{ transform: "scale(1.025)", offset: 0.68 },
				{ transform: "scale(1)", offset: 1 },
			],
			{ duration: RECOIL_MS, easing: EASE_OUT },
		)
		pulseAnims.set(el, anim)
		anim.onfinish = () => {
			if (pulseAnims.get(el) === anim) {
				pulseAnims.delete(el)
			}
		}
	}

	function scheduleLand(onLand, delay) {
		if (typeof onLand !== "function") {
			return
		}
		const timer = setTimeout(() => {
			timers.delete(timer)
			onLand()
		}, delay)
		timers.add(timer)
	}

	function launch({
		sourceEl,
		sourceRect,
		getTargetEl,
		imageSrc,
		isPackage = false,
		onLand,
	}) {
		if (typeof document === "undefined") {
			onLand?.()
			return false
		}
		if (prefersReducedMotion() || activeGhosts.size >= MAX_GHOSTS) {
			scheduleLand(onLand, 0)
			return false
		}
		const startRect = sourceRect || sourceEl?.getBoundingClientRect?.()
		const targetEl =
			typeof getTargetEl === "function" ? getTargetEl() : getTargetEl
		const endRect = targetEl?.getBoundingClientRect?.()
		if (!isRectVisible(startRect) || !isRectVisible(endRect)) {
			scheduleLand(onLand, 0)
			return false
		}

		const startX = startRect.left + startRect.width / 2 - 22
		const startY = startRect.top + startRect.height / 2 - 22
		const endX = endRect.left + endRect.width / 2 - 22
		const endY = endRect.top + endRect.height / 2 - 22
		const dx = endX - startX
		const dy = endY - startY
		const lift = Math.max(40, Math.min(88, Math.abs(dx) * 0.15))
		const apexOffset = Math.min(startY, endY) - lift - startY

		const { xWrap, yWrap } = createGhostElement(imageSrc, isPackage)
		xWrap.style.left = `${startX}px`
		xWrap.style.top = `${startY}px`
		document.body.appendChild(xWrap)

		if (
			typeof xWrap.animate !== "function" ||
			typeof yWrap.animate !== "function"
		) {
			xWrap.remove()
			scheduleLand(onLand, 0)
			return false
		}

		const xAnim = xWrap.animate(
			[
				{ transform: "translate3d(0, 0, 0)" },
				{ transform: `translate3d(${dx}px, 0, 0)` },
			],
			{ duration: FLIGHT_MS, easing: FLIGHT_X_EASE, fill: "forwards" },
		)
		const yAnim = yWrap.animate(
			[
				{ transform: "translate3d(0, 0, 0) scale(1)", opacity: 1, offset: 0 },
				{
					transform: `translate3d(0, ${apexOffset}px, 0) scale(1.06)`,
					opacity: 1,
					offset: 0.36,
				},
				{
					transform: `translate3d(0, ${dy}px, 0) scale(0.68)`,
					opacity: 0.88,
					offset: 1,
				},
			],
			{ duration: FLIGHT_MS, easing: "linear", fill: "forwards" },
		)

		const entry = { xWrap, xAnim, yAnim, safetyTimer: null }
		entry.safetyTimer = setTimeout(() => removeGhost(entry), SAFETY_CLEANUP_MS)
		activeGhosts.add(entry)
		xAnim.onfinish = () => removeGhost(entry)
		xAnim.oncancel = () => removeGhost(entry)

		scheduleLand(onLand, LAND_CALLBACK_MS)
		return true
	}

	function cleanup() {
		for (const timer of timers) {
			clearTimeout(timer)
		}
		timers.clear()
		for (const entry of Array.from(activeGhosts)) {
			removeGhost(entry)
		}
	}

	onBeforeUnmount(cleanup)

	return { launch, pulseTarget, cleanup }
}
