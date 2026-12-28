import { readdirSync, readFileSync } from "node:fs"
import { resolve } from "node:path"
import { mount } from "@vue/test-utils"
import { describe, expect, test } from "vitest"
import { defineComponent, nextTick, ref } from "vue"
import AnimatedNumber from "@/components/ui/AnimatedNumber.vue"
import { useSlidingIndicator } from "@/composables/useSlidingIndicator"

const SRC_ROOT = resolve(import.meta.dirname, "..")

describe("useSlidingIndicator & AnimatedNumber", () => {
	test("measures active element offset and updates when active selection changes", async () => {
		const Host = defineComponent({
			setup() {
				const track = ref(null)
				const active = ref("a")
				const indicator = useSlidingIndicator(track, ".tab.is-active", [active], {
					insetX: 2,
				})
				return { track, active, indicator }
			},
			template: `
				<div ref="track" class="track">
					<button class="tab" :class="{ 'is-active': active === 'a' }">A</button>
					<button class="tab" :class="{ 'is-active': active === 'b' }">B</button>
				</div>
			`,
		})

		const wrapper = mount(Host)
		const buttons = wrapper.findAll(".tab")
		Object.defineProperty(buttons[0].element, "offsetLeft", { value: 4, configurable: true })
		Object.defineProperty(buttons[0].element, "offsetWidth", { value: 80, configurable: true })
		Object.defineProperty(buttons[1].element, "offsetLeft", { value: 88, configurable: true })
		Object.defineProperty(buttons[1].element, "offsetWidth", { value: 92, configurable: true })

		wrapper.vm.indicator.measure()
		expect(wrapper.vm.indicator.visible.value).toBe(true)
		expect(wrapper.vm.indicator.style.value).toEqual({
			width: "76px",
			transform: "translate3d(6px, 0, 0)",
		})

		wrapper.vm.active = "b"
		await nextTick()
		await nextTick()
		expect(wrapper.vm.indicator.style.value).toEqual({
			width: "88px",
			transform: "translate3d(90px, 0, 0)",
		})
		wrapper.unmount()
	})

	test("AnimatedNumber renders exact currency text without whitespace artifacts", async () => {
		const wrapper = mount(AnimatedNumber, {
			props: { text: "Rp 45.000", value: 45000 },
		})
		expect(wrapper.text()).toBe("Rp 45.000")
		expect(wrapper.findAll(".pn-an-digit")).toHaveLength(5)

		await wrapper.setProps({ text: "Rp 120.000", value: 120000 })
		expect(wrapper.text()).toBe("Rp 120.000")
		expect(wrapper.findAll(".pn-an-digit")).toHaveLength(6)
		wrapper.unmount()
	})
})

describe("POS Next visual design, motion invariants, and blank dropdown defaults", () => {
	test("removes 'Tanpa pilihan' and common.noneOption from all POS source files", () => {
		function collectFiles(dir) {
			const out = []
			for (const entry of readdirSync(dir, { withFileTypes: true })) {
				if (entry.name === "__tests__") continue
				const full = resolve(dir, entry.name)
				if (entry.isDirectory()) {
					out.push(...collectFiles(full))
				} else if (entry.name.endsWith(".vue") || entry.name.endsWith(".js")) {
					out.push(full)
				}
			}
			return out
		}
		const sourceFiles = collectFiles(SRC_ROOT)
		expect(sourceFiles.length).toBeGreaterThan(20)
		for (const file of sourceFiles) {
			const src = readFileSync(file, "utf8")
			expect(src, file).not.toContain("Tanpa pilihan")
			expect(src, file).not.toContain("common.noneOption")
		}
	})

	test("uses POS Next blue primary palette in app.css and pos2-motion.css", () => {
		const appCss = readFileSync(resolve(SRC_ROOT, "styles/app.css"), "utf8")
		const motionCss = readFileSync(resolve(SRC_ROOT, "styles/pos2-motion.css"), "utf8")
		const mainJs = readFileSync(resolve(SRC_ROOT, "main.js"), "utf8")

		expect(appCss).toContain("--primary: #0070cc;")
		expect(appCss).toContain("--primary-dark: #005ba6;")
		expect(appCss).toContain("--primary-light: #eaf2fb;")
		expect(mainJs).toContain('import "./styles/pos2-motion.css"')

		expect(motionCss).toContain("--ease-out: cubic-bezier(0.23, 1, 0.32, 1);")
		expect(motionCss).toContain("--ease-in-out: cubic-bezier(0.77, 0, 0.175, 1);")
		expect(motionCss).toContain("--ease-drawer: cubic-bezier(0.32, 0.72, 0, 1);")
		expect(motionCss).toContain("@media (prefers-reduced-motion: reduce)")
		expect(motionCss).toContain("@media (hover: hover) and (pointer: fine)")
		expect(motionCss).toContain("@media (hover: none)")
		expect(motionCss).not.toMatch(/transition:\s*all\b/)
		expect(motionCss).not.toMatch(/scale\(\s*0\s*\)/)
	})
})
