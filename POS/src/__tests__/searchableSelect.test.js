import { describe, expect, test } from "vitest"
import { mount } from "@vue/test-utils"
import SearchableSelect from "@/components/ui/SearchableSelect.vue"

const SAMPLE_OPTIONS = [
	{ value: "PROD-1", label: "Roti Coklat (Pcs)", searchText: "SKU-RC01 Roti Coklat" },
	{ value: "PROD-2", label: "Roti Keju Manis (Pcs)", searchText: "SKU-RK02 Roti Keju" },
	{ value: "PROD-3", label: "Tepung Terigu HQ (Kg)", searchText: "HQ-TPG-01 Tepung" },
]

describe("SearchableSelect", () => {
	test("opens on focus, filters by name/SKU/multi-word query, and selects on mousedown", async () => {
		const wrapper = mount(SearchableSelect, {
			props: {
				modelValue: "",
				options: SAMPLE_OPTIONS,
				placeholder: "Pilih produk…",
			},
			attrs: { id: "prod-field", "data-test-combo": "1" },
		})

		const input = wrapper.find('[data-test-combo="1"]')
		expect(input.attributes("id")).toBe("prod-field")
		expect(wrapper.find("[data-combobox-menu]").exists()).toBe(false)

		await input.trigger("focus")
		expect(wrapper.findAll("[data-combobox-option]")).toHaveLength(3)

		// Multi-word filter matches across label words
		await input.setValue("roti manis")
		const matched = wrapper.findAll("[data-combobox-option]")
		expect(matched).toHaveLength(1)
		expect(matched[0].attributes("data-combobox-option")).toBe("PROD-2")

		// Matches SKU via searchText
		await input.setValue("HQ-TPG")
		const skuMatched = wrapper.findAll("[data-combobox-option]")
		expect(skuMatched).toHaveLength(1)
		expect(skuMatched[0].attributes("data-combobox-option")).toBe("PROD-3")

		// Selecting emits update:modelValue and change and closes menu
		await skuMatched[0].trigger("mousedown")
		expect(wrapper.emitted("update:modelValue")).toEqual([["PROD-3"]])
		expect(wrapper.emitted("change")).toEqual([["PROD-3"]])
		expect(wrapper.find("[data-combobox-menu]").exists()).toBe(false)
		expect(input.element.value).toBe("Tepung Terigu HQ (Kg)")
	})

	test("supports keyboard navigation (ArrowDown, ArrowUp, Enter, Escape) and prevents Escape propagation", async () => {
		const wrapper = mount(SearchableSelect, {
			props: {
				modelValue: "PROD-1",
				options: SAMPLE_OPTIONS,
			},
		})

		const input = wrapper.find('input[role="combobox"]')
		expect(input.element.value).toBe("Roti Coklat (Pcs)")

		await input.trigger("focus")
		await input.setValue("roti")
		expect(wrapper.findAll("[data-combobox-option]")).toHaveLength(2)

		// ArrowDown moves from index 0 (PROD-1) to index 1 (PROD-2), Enter selects it
		await input.trigger("keydown", { key: "ArrowDown" })
		await input.trigger("keydown", { key: "Enter" })
		expect(wrapper.emitted("update:modelValue")).toEqual([["PROD-2"]])
		expect(wrapper.find("[data-combobox-menu]").exists()).toBe(false)

		// Sync prop then test Escape restores label and prevents default
		await wrapper.setProps({ modelValue: "PROD-2" })
		await input.trigger("focus")
		await input.setValue("tidak ada")
		expect(wrapper.find("[data-combobox-empty]").exists()).toBe(true)

		let defaultPrevented = false
		const escEvent = new KeyboardEvent("keydown", { key: "Escape", cancelable: true })
		input.element.dispatchEvent(escEvent)
		defaultPrevented = escEvent.defaultPrevented
		await wrapper.vm.$nextTick()

		expect(defaultPrevented).toBe(true)
		expect(wrapper.find("[data-combobox-menu]").exists()).toBe(false)
		expect(input.element.value).toBe("Roti Keju Manis (Pcs)")
	})

	test("clears selection via clear button, reverts unmatched text on blur, and supports emptyLabel", async () => {
		const wrapper = mount(SearchableSelect, {
			props: {
				modelValue: "PROD-1",
				options: SAMPLE_OPTIONS,
				emptyLabel: "Semua",
			},
		})

		const input = wrapper.find('input[role="combobox"]')
		expect(wrapper.find("[data-combobox-clear]").exists()).toBe(true)

		// Unmatched typing reverts on blur
		await input.trigger("focus")
		await input.setValue("zzz")
		await input.trigger("blur")
		expect(input.element.value).toBe("Roti Coklat (Pcs)")

		// Clear button resets to empty string
		await wrapper.find("[data-combobox-clear]").trigger("mousedown")
		expect(wrapper.emitted("update:modelValue")).toEqual([[""]])
		expect(wrapper.emitted("change")).toEqual([[""]])

		// Empty label appears as first option
		await wrapper.setProps({ modelValue: "" })
		const options = wrapper.findAll("[data-combobox-option]")
		expect(options[0].attributes("data-combobox-option")).toBe("")
		expect(options[0].text()).toContain("Semua")
	})

	test("handles window resize without TypeError and reopens dropdown on click while focused", async () => {
		const wrapper = mount(SearchableSelect, {
			props: {
				modelValue: "",
				options: SAMPLE_OPTIONS,
			},
		})
		const input = wrapper.find('input[role="combobox"]')
		await input.trigger("focus")
		expect(wrapper.find("[data-combobox-menu]").exists()).toBe(true)

		// Window resize delivers Window (not a DOM Node) as event.target; must not throw.
		expect(() => window.dispatchEvent(new Event("resize"))).not.toThrow()

		// Select an option (input remains focused while menu closes), then click input again.
		await wrapper.find('[data-combobox-option="PROD-2"]').trigger("mousedown")
		expect(wrapper.find("[data-combobox-menu]").exists()).toBe(false)

		await input.trigger("click")
		expect(wrapper.find("[data-combobox-menu]").exists()).toBe(true)
	})
})
