import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from "vue"

function scheduleFrame(cb) {
	if (typeof requestAnimationFrame === "function") {
		return { kind: "raf", id: requestAnimationFrame(cb) }
	}
	return { kind: "timeout", id: setTimeout(cb, 0) }
}

function cancelFrame(handle) {
	if (!handle) {
		return
	}
	if (handle.kind === "raf" && typeof cancelAnimationFrame === "function") {
		cancelAnimationFrame(handle.id)
		return
	}
	clearTimeout(handle.id)
}

export function useSlidingIndicator(
	containerRef,
	activeSelector,
	deps,
	options = {},
) {
	const insetX = options.insetX ?? 0
	const insetY = options.insetY ?? 0
	const visible = ref(false)
	const ready = ref(false)
	const rect = reactive({ left: 0, width: 0, top: 0, height: 0 })

	let observer = null
	let observedEl = null
	let frame = null

	const style = computed(() => {
		const y = options.trackY ? `${rect.top}px` : "0"
		const css = {
			width: `${rect.width}px`,
			transform: `translate3d(${rect.left}px, ${y}, 0)`,
		}
		if (options.trackHeight || options.trackY) {
			css.height = `${rect.height}px`
		}
		return css
	})

	function measure() {
		const container = containerRef.value
		const active = container?.querySelector?.(activeSelector)
		if (!active || active.offsetWidth <= 0) {
			visible.value = false
			return
		}
		let left = active.offsetLeft
		let top = active.offsetTop
		if (
			active.offsetParent &&
			active.offsetParent !== container &&
			typeof active.getBoundingClientRect === "function"
		) {
			const cRect = container.getBoundingClientRect()
			const aRect = active.getBoundingClientRect()
			left = aRect.left - cRect.left + (container.scrollLeft || 0)
			top = aRect.top - cRect.top + (container.scrollTop || 0)
		}
		rect.left = left + insetX
		rect.width = Math.max(0, active.offsetWidth - insetX * 2)
		rect.top = top + insetY
		rect.height = Math.max(0, active.offsetHeight - insetY * 2)
		visible.value = true

		if (!ready.value && !frame) {
			frame = scheduleFrame(() => {
				frame = null
				if (visible.value) {
					ready.value = true
				}
			})
		}
	}

	function bindObserver(el) {
		if (observedEl === el) {
			return
		}
		observer?.disconnect()
		observedEl = el
		if (el && observer) {
			observer.observe(el)
		}
	}

	if (typeof ResizeObserver !== "undefined") {
		observer = new ResizeObserver(() => measure())
	}

	watch(
		containerRef,
		(el) => {
			bindObserver(el)
			if (!el) {
				ready.value = false
			}
			nextTick(measure)
		},
		{ immediate: true, flush: "post" },
	)

	watch(
		deps,
		() => {
			nextTick(measure)
		},
		{ flush: "post" },
	)

	if (typeof window !== "undefined") {
		window.addEventListener("resize", measure, { passive: true })
	}

	onBeforeUnmount(() => {
		cancelFrame(frame)
		frame = null
		observer?.disconnect()
		observer = null
		observedEl = null
		if (typeof window !== "undefined") {
			window.removeEventListener("resize", measure)
		}
	})

	return { visible, ready, rect, style, measure }
}
