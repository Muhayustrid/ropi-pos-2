import { describe, expect, test } from "vitest"
import { mount } from "@vue/test-utils"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"

async function typeValue(wrapper, value) {
	const input = wrapper.find("input")
	input.element.value = value
	input.element.setSelectionRange(value.length, value.length)
	await input.trigger("input")
	return input
}

describe("IndonesianNumberInput", () => {
	test("formats typed digits with Indonesian thousand separators and emits numeric value", async () => {
		const wrapper = mount(IndonesianNumberInput, {
			props: { modelValue: "" },
		})

		const input = await typeValue(wrapper, "1250000")
		expect(input.element.value).toBe("1.250.000")
		expect(wrapper.emitted("update:modelValue").at(-1)).toEqual([1250000])

		await typeValue(wrapper, "1.250.000,75")
		expect(input.element.value).toBe("1.250.000,75")
		expect(wrapper.emitted("update:modelValue").at(-1)).toEqual([1250000.75])
	})

	test("handles empty, partial, negative, invalid, and pasted inputs", async () => {
		const wrapper = mount(IndonesianNumberInput, {
			props: { modelValue: 5000 },
		})
		const input = wrapper.find("input")
		expect(input.element.value).toBe("5.000")

		await typeValue(wrapper, "")
		expect(input.element.value).toBe("")
		expect(wrapper.emitted("update:modelValue").at(-1)).toEqual([""])

		await typeValue(wrapper, "-")
		expect(input.element.value).toBe("-")
		expect(wrapper.emitted("update:modelValue").at(-1)).toEqual([""])

		await typeValue(wrapper, "-5000")
		expect(input.element.value).toBe("-5.000")
		expect(wrapper.emitted("update:modelValue").at(-1)).toEqual([-5000])

		await typeValue(wrapper, "-,5")
		expect(input.element.value).toBe("-0,5")
		expect(input.element.selectionStart).toBe(4)
		expect(wrapper.emitted("update:modelValue").at(-1)).toEqual([-0.5])

		await typeValue(wrapper, ",5")
		expect(input.element.value).toBe("0,5")
		expect(input.element.selectionStart).toBe(3)
		expect(wrapper.emitted("update:modelValue").at(-1)).toEqual([0.5])

		input.element.value = ",5"
		input.element.setSelectionRange(0, 0)
		await input.trigger("input")
		expect(input.element.value).toBe("0,5")
		expect(input.element.selectionStart).toBe(0)

		const countBeforeInvalid = wrapper.emitted("update:modelValue").length
		await typeValue(wrapper, "12abc")
		expect(input.element.value).toBe("0,5")
		expect(wrapper.emitted("update:modelValue").length).toBe(countBeforeInvalid)

		// Simulated paste of Indonesian-formatted amount.
		await typeValue(wrapper, "2.500.000,5")
		expect(input.element.value).toBe("2.500.000,5")
		expect(wrapper.emitted("update:modelValue").at(-1)).toEqual([2500000.5])
	})

	test("syncs display when modelValue changes externally including zero and null", async () => {
		const wrapper = mount(IndonesianNumberInput, {
			props: { modelValue: 1000 },
		})
		const input = wrapper.find("input")
		expect(input.element.value).toBe("1.000")

		await wrapper.setProps({ modelValue: 0 })
		expect(input.element.value).toBe("0")

		await wrapper.setProps({ modelValue: null })
		expect(input.element.value).toBe("")
	})
})
