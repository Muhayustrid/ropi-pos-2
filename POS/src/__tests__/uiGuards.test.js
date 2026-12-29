import { afterEach, describe, expect, test, vi } from "vitest"
import { mount } from "@vue/test-utils"
import { nextTick } from "vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import SlideOverDrawer from "@/components/ui/SlideOverDrawer.vue"

function mockMatchMedia(predicate) {
	vi.stubGlobal(
		"matchMedia",
		vi.fn((query) => ({
			matches: Boolean(predicate(query)),
			media: query,
			addEventListener: vi.fn(),
			removeEventListener: vi.fn(),
			addListener: vi.fn(),
			removeListener: vi.fn(),
		})),
	)
}

describe("UI component guards", () => {
	test("DataTable ignores Enter and Space from nested interactive controls", async () => {
		const wrapper = mount(DataTable, {
			props: {
				rows: [{ id: 1, name: "Roti" }],
				columns: [{ key: "name", label: "Produk" }],
				clickable: true,
			},
			slots: {
				"cell-name": '<button type="button" data-nested-btn>Ubah</button>',
			},
		})

		await wrapper.find("[data-nested-btn]").trigger("keydown", { key: "Enter" })
		await wrapper.find("[data-nested-btn]").trigger("keydown", { key: " " })
		expect(wrapper.emitted("row-click")).toBeUndefined()

		await wrapper.find("tbody tr").trigger("keydown", { key: "Enter" })
		expect(wrapper.emitted("row-click")).toHaveLength(1)
	})

	test("FilterBar emits update:open only on toggle click", async () => {
		const wrapper = mount(FilterBar, {
			props: { open: false },
			global: { stubs: { Teleport: true } },
		})

		await wrapper.find("[data-pn-filter-toggle]").trigger("click")
		expect(wrapper.emitted("update:open")).toEqual([[true]])
		expect(wrapper.emitted("toggle")).toBeUndefined()
	})

	test("CashierDialog skips hidden inputs when wrapping Tab focus", async () => {
		const wrapper = mount(CashierDialog, {
			props: { title: "Uji", inline: true, footerClose: true },
			slots: {
				default: '<input type="hidden" value="secret" /><button type="button" data-only-btn>OK</button>',
			},
			attachTo: document.body,
		})

		const onlyBtn = wrapper.find("[data-only-btn]")
		onlyBtn.element.focus()
		await wrapper.find(".cashier-modal-backdrop").trigger("keydown", { key: "Tab" })
		expect(document.activeElement).toBe(onlyBtn.element)
		wrapper.unmount()
	})

	test("NoticeBanner stops Escape propagation so underlying CashierDialog stays open", async () => {
		const dialog = mount(CashierDialog, {
			props: { title: "Dialog Utama", inline: true },
			attachTo: document.body,
		})
		const notice = mount(NoticeBanner, {
			props: { message: "Terjadi kesalahan.", type: "error", prominent: true },
			global: { stubs: { Teleport: true } },
			attachTo: document.body,
		})

		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", cancelable: true, bubbles: true }))
		expect(notice.emitted("close")).toHaveLength(1)
		expect(dialog.emitted("close")).toBeUndefined()

		notice.unmount()
		dialog.unmount()
	})

	test("FormPageSheet stays open on Escape while a top CashierDialog is active", () => {
		const sheet = mount(FormPageSheet, {
			props: { title: "Edit Produk" },
			attachTo: document.body,
		})
		const confirm = mount(CashierDialog, {
			props: { title: "Hapus Produk", inline: true },
			attachTo: document.body,
		})

		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", cancelable: true, bubbles: true }))
		expect(confirm.emitted("close")).toHaveLength(1)
		expect(sheet.emitted("close")).toBeUndefined()

		confirm.unmount()
		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", cancelable: true, bubbles: true }))
		expect(sheet.emitted("close")).toHaveLength(1)
		sheet.unmount()
	})

	test("SlideOverDrawer stays open on Escape while a top CashierDialog is active", () => {
		const drawer = mount(SlideOverDrawer, {
			props: { title: "Detail Transaksi" },
			global: { stubs: { Teleport: true } },
			attachTo: document.body,
		})
		const modal = mount(CashierDialog, {
			props: { title: "Void Transaksi", inline: true },
			attachTo: document.body,
		})

		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", cancelable: true, bubbles: true }))
		expect(modal.emitted("close")).toHaveLength(1)
		expect(drawer.emitted("close")).toBeUndefined()

		modal.unmount()
		document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", cancelable: true, bubbles: true }))
		expect(drawer.emitted("close")).toHaveLength(1)
		drawer.unmount()
	})
})

describe("useDraggableSheet integration across mobile sheets", () => {
	afterEach(() => {
		vi.unstubAllGlobals()
		document.body.innerHTML = ""
		globalThis.__ropiPos2DialogStack = []
	})

	test("CashierDialog form-sheet supports pull-up full screen, header drag, backdrop fade, cancel recovery, and dismiss", async () => {
		mockMatchMedia((q) => q.includes("max-width: 1023px"))
		const wrapper = mount(CashierDialog, {
			props: { title: "Tutup Shift", formSheet: true, inline: true },
			slots: { default: "<p>Isi form</p>" },
			attachTo: document.body,
		})

		const sheet = wrapper.find(".cashier-modal-window")
		const backdrop = wrapper.find(".cashier-modal-backdrop")
		const handle = wrapper.find("[data-sheet-handle]")
		const header = wrapper.find(".cashier-modal-header")
		const closeBtn = wrapper.find(".cashier-modal-close")

		expect(sheet.classes()).toContain("form-sheet")
		expect(handle.exists()).toBe(true)

		// Pulling UP on handle expands to full screen (100dvh, flat corners).
		await handle.trigger("pointerdown", { pointerId: 1, button: 0, clientY: 400 })
		await handle.trigger("pointermove", { pointerId: 1, clientY: 320 })
		expect(sheet.classes()).toContain("form-sheet-dragging")
		await handle.trigger("pointerup", { pointerId: 1, clientY: 320 })
		await nextTick()
		expect(sheet.classes()).toContain("form-sheet-full")
		expect(sheet.classes()).not.toContain("form-sheet-dragging")
		expect(sheet.element.style.borderRadius).toBe("0px")

		// Pointercancel / lostpointercapture while dragging recovers cleanly without leaving sheet stuck.
		await header.trigger("pointerdown", { pointerId: 2, button: 0, clientY: 120 })
		await header.trigger("pointermove", { pointerId: 2, clientY: 180 })
		expect(sheet.classes()).toContain("form-sheet-dragging")
		await header.trigger("lostpointercapture", { pointerId: 2 })
		await nextTick()
		expect(sheet.classes()).not.toContain("form-sheet-dragging")
		expect(sheet.classes()).toContain("form-sheet-full")

		// Moderate pull DOWN on header collapses full screen back to default without closing.
		await header.trigger("pointerdown", { pointerId: 3, button: 0, clientY: 120 })
		await header.trigger("pointermove", { pointerId: 3, clientY: 200 })
		await header.trigger("pointerup", { pointerId: 3, clientY: 200 })
		await nextTick()
		expect(sheet.classes()).not.toContain("form-sheet-full")
		expect(wrapper.emitted("close")).toBeUndefined()

		// Interactive close button inside header does NOT start a sheet drag.
		await closeBtn.trigger("pointerdown", { pointerId: 4, button: 0, clientY: 100 })
		expect(sheet.classes()).not.toContain("form-sheet-dragging")

		// Pulling DOWN from default fades backdrop opacity linked to progress and dismisses past threshold.
		await handle.trigger("pointerdown", { pointerId: 5, button: 0, clientY: 200 })
		await handle.trigger("pointermove", { pointerId: 5, clientY: 280 })
		expect(Number(backdrop.element.style.opacity)).toBeLessThan(1)
		await handle.trigger("pointermove", { pointerId: 5, clientY: 340 })
		await handle.trigger("pointerup", { pointerId: 5, clientY: 340 })
		await nextTick()
		expect(wrapper.emitted("close")).toHaveLength(1)

		wrapper.unmount()
	})

	test("CashierDialog form-sheet supports fast flick up to expand and fast flick down to dismiss", async () => {
		mockMatchMedia((q) => q.includes("max-width: 1023px"))
		const wrapper = mount(CashierDialog, {
			props: { title: "Form Cepat", formSheet: true, inline: true },
			slots: { default: "<p>Konten</p>" },
			attachTo: document.body,
		})
		const sheet = wrapper.find(".cashier-modal-window")
		const handle = wrapper.find("[data-sheet-handle]")

		// Short distance (-30px < 48px) but fast upward flick (30px / 20ms = -1.5 px/ms) expands.
		const downUp = new Event("pointerdown", { bubbles: true })
		Object.assign(downUp, { pointerId: 10, button: 0, clientY: 300 })
		Object.defineProperty(downUp, "timeStamp", { value: 100 })
		handle.element.dispatchEvent(downUp)

		const moveUp = new Event("pointermove", { bubbles: true })
		Object.assign(moveUp, { pointerId: 10, clientY: 270 })
		Object.defineProperty(moveUp, "timeStamp", { value: 120 })
		handle.element.dispatchEvent(moveUp)

		const endUp = new Event("pointerup", { bubbles: true })
		Object.assign(endUp, { pointerId: 10, clientY: 270 })
		Object.defineProperty(endUp, "timeStamp", { value: 125 })
		handle.element.dispatchEvent(endUp)
		await nextTick()
		expect(sheet.classes()).toContain("form-sheet-full")

		// Tap on handle toggles back to default without double-toggle from trailing click.
		await handle.trigger("pointerdown", { pointerId: 11, button: 0, clientY: 100 })
		await handle.trigger("pointerup", { pointerId: 11, clientY: 102 })
		await handle.trigger("click", { detail: 1 })
		await nextTick()
		expect(sheet.classes()).not.toContain("form-sheet-full")

		// Short distance (+40px < 100px) but fast downward flick (+40px / 20ms = 2.0 px/ms) dismisses.
		const downDismiss = new Event("pointerdown", { bubbles: true })
		Object.assign(downDismiss, { pointerId: 12, button: 0, clientY: 200 })
		Object.defineProperty(downDismiss, "timeStamp", { value: 300 })
		handle.element.dispatchEvent(downDismiss)

		const moveDismiss = new Event("pointermove", { bubbles: true })
		Object.assign(moveDismiss, { pointerId: 12, clientY: 240 })
		Object.defineProperty(moveDismiss, "timeStamp", { value: 320 })
		handle.element.dispatchEvent(moveDismiss)

		const endDismiss = new Event("pointerup", { bubbles: true })
		Object.assign(endDismiss, { pointerId: 12, clientY: 240 })
		Object.defineProperty(endDismiss, "timeStamp", { value: 325 })
		handle.element.dispatchEvent(endDismiss)
		await nextTick()
		expect(wrapper.emitted("close")).toHaveLength(1)

		wrapper.unmount()
	})

	test("SlideOverDrawer acts as draggable bottom sheet on mobile and stays static drawer on desktop", async () => {
		// Mobile <= 767px (real Teleport to document.body)
		mockMatchMedia((q) => q.includes("max-width: 767px"))
		const mobileDrawer = mount(SlideOverDrawer, {
			props: { title: "Detail Faktur" },
			attachTo: document.body,
		})
		const backdrop = document.body.querySelector(".slide-drawer-backdrop")
		const panel = document.body.querySelector(".slide-drawer-panel")
		const handle = document.body.querySelector("[data-sheet-handle]")
		expect(backdrop.classList.contains("is-mobile-sheet")).toBe(true)
		expect(handle).toBeTruthy()

		// Pull UP expands to full screen.
		const dispatchPtr = (el, type, init) => {
			const evt = new Event(type, { bubbles: true, cancelable: true })
			Object.assign(evt, init)
			el.dispatchEvent(evt)
		}
		dispatchPtr(handle, "pointerdown", { pointerId: 1, button: 0, clientY: 400 })
		dispatchPtr(handle, "pointermove", { pointerId: 1, clientY: 320 })
		dispatchPtr(handle, "pointerup", { pointerId: 1, clientY: 320 })
		await nextTick()
		expect(panel.classList.contains("is-sheet-expanded")).toBe(true)

		// Big pull DOWN (> 45% viewport) directly dismisses from full screen.
		dispatchPtr(handle, "pointerdown", { pointerId: 2, button: 0, clientY: 40 })
		dispatchPtr(handle, "pointermove", { pointerId: 2, clientY: 500 })
		dispatchPtr(handle, "pointerup", { pointerId: 2, clientY: 500 })
		await nextTick()
		expect(mobileDrawer.emitted("close")).toHaveLength(1)
		mobileDrawer.unmount()

		// Desktop > 767px
		mockMatchMedia(() => false)
		const desktopDrawer = mount(SlideOverDrawer, {
			props: { title: "Detail Faktur" },
			attachTo: document.body,
		})
		const desktopBackdrop = document.body.querySelector(".slide-drawer-backdrop")
		const desktopHead = document.body.querySelector(".drawer-head")
		expect(desktopBackdrop.classList.contains("is-mobile-sheet")).toBe(false)
		dispatchPtr(desktopHead, "pointerdown", { pointerId: 3, button: 0, clientY: 100 })
		dispatchPtr(desktopHead, "pointermove", { pointerId: 3, clientY: 300 })
		dispatchPtr(desktopHead, "pointerup", { pointerId: 3, clientY: 300 })
		await nextTick()
		expect(desktopDrawer.emitted("close")).toBeUndefined()
		desktopDrawer.unmount()
	})

	test("useDraggableSheet tracks visualViewport height, applies rubber-band past full, honors reduced motion, and resets when closed", async () => {
		mockMatchMedia((q) => q.includes("prefers-reduced-motion: reduce"))
		const vvListeners = new Map()
		const fakeVisualViewport = {
			height: 700,
			addEventListener: vi.fn((evt, cb) => vvListeners.set(evt, cb)),
			removeEventListener: vi.fn((evt) => vvListeners.delete(evt)),
		}
		vi.stubGlobal("visualViewport", fakeVisualViewport)

		const { defineComponent, h, ref } = await import("vue")
		const { useDraggableSheet } = await import("@/composables/useDraggableSheet")
		const isOpen = ref(true)
		const onClose = vi.fn()
		let api

		const Host = defineComponent({
			setup() {
				const sheetRef = ref(null)
				const backdropRef = ref(null)
				api = useDraggableSheet({ sheetRef, backdropRef, isOpen, onClose })
				return () =>
					h("div", { ref: backdropRef, class: "backdrop" }, [
						h(
							"div",
							{
								ref: sheetRef,
								class: "sheet",
								style: api.sheetStyle.value,
							},
							[
								h("button", {
									"data-sheet-handle": "",
									onPointerdown: api.handlePointerDown,
									onPointermove: api.handlePointerMove,
									onPointerup: api.handlePointerUp,
									onPointercancel: api.handlePointerCancel,
								}),
							],
						),
					])
			},
		})

		const wrapper = mount(Host, { attachTo: document.body })
		const sheet = wrapper.find(".sheet")
		const handle = wrapper.find("[data-sheet-handle]")

		// Initial maxHeight follows visualViewport (700 * 0.78 = 546px).
		expect(sheet.element.style.maxHeight).toBe("546px")

		// Pulling past full screen applies rubber-band damping (< raw overshoot) and keeps flat corners.
		await handle.trigger("pointerdown", { pointerId: 1, button: 0, clientY: 500 })
		await handle.trigger("pointermove", { pointerId: 1, clientY: 100 })
		const draggedHeight = Number.parseInt(sheet.element.style.height, 10)
		expect(draggedHeight).toBeGreaterThan(700)
		expect(draggedHeight).toBeLessThanOrEqual(728)
		expect(sheet.element.style.borderRadius).toBe("0px")

		// Reduced motion settles immediately without lingering inline transition, while keeping
		// animation: none locked so CSS entrance keyframes never replay on settle.
		await handle.trigger("pointerup", { pointerId: 1, clientY: 100 })
		await nextTick()
		expect(api.isExpanded.value).toBe(true)
		expect(sheet.element.style.transition).toBe("")
		expect(sheet.element.style.animation).toBe("none")

		// Visual viewport shrink (e.g. mobile keyboard opens) updates expanded height live.
		fakeVisualViewport.height = 460
		vvListeners.get("resize")?.()
		await nextTick()
		expect(sheet.element.style.height).toBe("460px")

		// Closing resets expanded state and clears inline styles (including animation lock) cleanly.
		isOpen.value = false
		await nextTick()
		expect(api.isExpanded.value).toBe(false)
		expect(api.isDragging.value).toBe(false)
		expect(sheet.element.style.height).toBe("")
		expect(sheet.element.style.transform).toBe("")
		expect(sheet.element.style.animation).toBe("")

		wrapper.unmount()
		expect(fakeVisualViewport.removeEventListener).toHaveBeenCalled()
	})
})
