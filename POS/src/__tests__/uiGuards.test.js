import { describe, expect, test } from "vitest"
import { mount } from "@vue/test-utils"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"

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
})
