import { mount } from "@vue/test-utils"
import { defineComponent, ref } from "vue"
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { usePullToRefresh } from "@/composables/usePullToRefresh"

function makeTouchEvent(type, touches, { cancelable = true } = {}) {
	const ev = new Event(type, { bubbles: true, cancelable })
	Object.defineProperty(ev, "touches", {
		value: touches.map(([clientX, clientY]) => ({ clientX, clientY })),
		configurable: true,
	})
	return ev
}

function mountHost({ onRefresh = vi.fn(async () => {}), enabled = true } = {}) {
	const Host = defineComponent({
		setup() {
			const containerRef = ref(null)
			const indicatorRef = ref(null)
			const iconRef = ref(null)
			const ptr = usePullToRefresh({
				containerRef,
				indicatorRef,
				iconRef,
				onRefresh,
				enabled,
			})
			return { containerRef, indicatorRef, iconRef, ptr }
		},
		template: `
			<div>
				<div ref="indicatorRef" data-ptr-indicator>
					<span ref="iconRef" data-ptr-icon>refresh</span>
				</div>
				<main ref="containerRef" data-ptr-container>
					<div class="content-area" data-content>
						<button type="button" data-card-btn>Item</button>
						<button type="button" data-sheet-handle>Handle</button>
						<button type="button" data-mobile-cart-bar>Lihat Keranjang</button>
						<input data-form-input type="text" />
						<div data-inner-scroll style="overflow-y: auto; height: 200px">
							<div data-inner-child style="height: 800px">Scrollable</div>
						</div>
					</div>
				</main>
			</div>
		`,
	})
	return mount(Host, { attachTo: document.body })
}

describe("usePullToRefresh", () => {
	beforeEach(() => {
		vi.useFakeTimers()
		Object.defineProperty(window, "scrollY", { value: 0, writable: true, configurable: true })
		document.documentElement.scrollTop = 0
		document.body.innerHTML = ""
	})

	afterEach(() => {
		vi.useRealTimers()
		document.body.innerHTML = ""
	})

	test("triggers onRefresh when pulled down past threshold at top of page", async () => {
		const onRefresh = vi.fn(async () => {})
		const wrapper = mountHost({ onRefresh })
		const target = wrapper.find("[data-content]").element

		target.dispatchEvent(makeTouchEvent("touchstart", [[180, 120]]))
		target.dispatchEvent(makeTouchEvent("touchmove", [[180, 290]]))
		expect(wrapper.vm.ptr.isPulling.value).toBe(true)
		expect(wrapper.vm.ptr.isArmed.value).toBe(true)

		target.dispatchEvent(makeTouchEvent("touchend", []))
		expect(onRefresh).toHaveBeenCalledTimes(1)
		expect(wrapper.vm.ptr.isRefreshing.value).toBe(true)

		await vi.advanceTimersByTimeAsync(400)
		expect(wrapper.vm.ptr.isRefreshing.value).toBe(false)
		wrapper.unmount()
	})

	test("does not trigger when released below threshold", () => {
		const onRefresh = vi.fn(async () => {})
		const wrapper = mountHost({ onRefresh })
		const target = wrapper.find("[data-content]").element

		target.dispatchEvent(makeTouchEvent("touchstart", [[180, 120]]))
		target.dispatchEvent(makeTouchEvent("touchmove", [[180, 160]]))
		expect(wrapper.vm.ptr.isPulling.value).toBe(true)
		expect(wrapper.vm.ptr.isArmed.value).toBe(false)

		target.dispatchEvent(makeTouchEvent("touchend", []))
		expect(onRefresh).not.toHaveBeenCalled()
		expect(wrapper.vm.ptr.isPulling.value).toBe(false)
		wrapper.unmount()
	})

	test("never conflicts with sheet handle, mobile cart sheet button, or inputs", () => {
		const onRefresh = vi.fn(async () => {})
		const wrapper = mountHost({ onRefresh })

		for (const selector of ["[data-sheet-handle]", "[data-mobile-cart-bar]", "[data-form-input]"]) {
			const el = wrapper.find(selector).element
			el.dispatchEvent(makeTouchEvent("touchstart", [[180, 120]]))
			el.dispatchEvent(makeTouchEvent("touchmove", [[180, 320]]))
			el.dispatchEvent(makeTouchEvent("touchend", []))
		}

		expect(onRefresh).not.toHaveBeenCalled()
		expect(wrapper.vm.ptr.isPulling.value).toBe(false)
		wrapper.unmount()
	})

	test("never triggers while any dialog, sheet, or mobile cart overlay is open", () => {
		const onRefresh = vi.fn(async () => {})
		const wrapper = mountHost({ onRefresh })
		const target = wrapper.find("[data-content]").element

		const modal = document.createElement("div")
		modal.setAttribute("role", "dialog")
		modal.setAttribute("aria-modal", "true")
		document.body.appendChild(modal)

		target.dispatchEvent(makeTouchEvent("touchstart", [[180, 120]]))
		target.dispatchEvent(makeTouchEvent("touchmove", [[180, 320]]))
		target.dispatchEvent(makeTouchEvent("touchend", []))

		expect(onRefresh).not.toHaveBeenCalled()
		expect(wrapper.vm.ptr.isPulling.value).toBe(false)
		modal.remove()
		wrapper.unmount()
	})

	test("does not trigger when window or inner scrollable ancestor is scrolled down", () => {
		const onRefresh = vi.fn(async () => {})
		const wrapper = mountHost({ onRefresh })

		// Case 1: window scrolled down
		Object.defineProperty(window, "scrollY", { value: 45, writable: true, configurable: true })
		const target = wrapper.find("[data-content]").element
		target.dispatchEvent(makeTouchEvent("touchstart", [[180, 120]]))
		target.dispatchEvent(makeTouchEvent("touchmove", [[180, 320]]))
		target.dispatchEvent(makeTouchEvent("touchend", []))
		expect(onRefresh).not.toHaveBeenCalled()

		// Case 2: inner scrollable container scrolled down
		Object.defineProperty(window, "scrollY", { value: 0, writable: true, configurable: true })
		const innerScroll = wrapper.find("[data-inner-scroll]").element
		Object.defineProperty(innerScroll, "scrollHeight", { value: 800, configurable: true })
		Object.defineProperty(innerScroll, "clientHeight", { value: 200, configurable: true })
		innerScroll.scrollTop = 30
		const innerChild = wrapper.find("[data-inner-child]").element
		innerChild.dispatchEvent(makeTouchEvent("touchstart", [[180, 120]]))
		innerChild.dispatchEvent(makeTouchEvent("touchmove", [[180, 320]]))
		innerChild.dispatchEvent(makeTouchEvent("touchend", []))
		expect(onRefresh).not.toHaveBeenCalled()
		wrapper.unmount()
	})

	test("ignores horizontal swipes and multi-touch pinch gestures", () => {
		const onRefresh = vi.fn(async () => {})
		const wrapper = mountHost({ onRefresh })
		const target = wrapper.find("[data-content]").element

		// Horizontal swipe
		target.dispatchEvent(makeTouchEvent("touchstart", [[100, 120]]))
		target.dispatchEvent(makeTouchEvent("touchmove", [[220, 140]]))
		target.dispatchEvent(makeTouchEvent("touchend", []))
		expect(onRefresh).not.toHaveBeenCalled()

		// Pinch-to-zoom (2 fingers)
		target.dispatchEvent(makeTouchEvent("touchstart", [[180, 120]]))
		target.dispatchEvent(makeTouchEvent("touchmove", [[180, 260], [210, 280]]))
		target.dispatchEvent(makeTouchEvent("touchend", []))
		expect(onRefresh).not.toHaveBeenCalled()
		wrapper.unmount()
	})

	test("suppresses accidental card click after pull drag, while normal taps still click", () => {
		const onRefresh = vi.fn(async () => {})
		const wrapper = mountHost({ onRefresh })
		const cardBtn = wrapper.find("[data-card-btn]").element
		const clicked = vi.fn()
		cardBtn.addEventListener("click", clicked)

		// Normal tap (< deadzone): click passes through
		cardBtn.dispatchEvent(makeTouchEvent("touchstart", [[180, 120]]))
		cardBtn.dispatchEvent(makeTouchEvent("touchmove", [[180, 124]]))
		cardBtn.dispatchEvent(makeTouchEvent("touchend", []))
		cardBtn.click()
		expect(clicked).toHaveBeenCalledTimes(1)

		// Pull gesture (> deadzone): synthetic follow-up click is suppressed
		cardBtn.dispatchEvent(makeTouchEvent("touchstart", [[180, 120]]))
		cardBtn.dispatchEvent(makeTouchEvent("touchmove", [[180, 200]]))
		cardBtn.dispatchEvent(makeTouchEvent("touchend", []))
		cardBtn.click()
		expect(clicked).toHaveBeenCalledTimes(1)
		wrapper.unmount()
	})
})
