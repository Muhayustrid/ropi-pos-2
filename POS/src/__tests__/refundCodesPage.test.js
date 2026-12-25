import { afterEach, beforeEach, describe, expect, test, vi } from "vitest"
import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import RefundCodesPage from "@/pages/RefundCodesPage.vue"
import { useAuthStore } from "@/stores/auth"

function jsonResponse(body, status = 200) {
	return new Response(JSON.stringify(body), {
		status,
		headers: { "Content-Type": "application/json" },
	})
}

function parseMethodFromUrl(url) {
	const raw = String(url)
	const idx = raw.indexOf("/api/method/")
	if (idx === -1) return ""
	return raw.slice(idx + "/api/method/".length).split("?")[0]
}

function parseJsonBody(options) {
	if (!options?.body || typeof options.body !== "string") return {}
	try {
		return JSON.parse(options.body)
	} catch {
		return {}
	}
}

function deferred() {
	let resolve
	let reject
	const promise = new Promise((res, rej) => {
		resolve = res
		reject = rej
	})
	return { promise, resolve, reject }
}

function seedManager(overrides = {}) {
	window.boot = { csrf_token: "test-csrf" }
	const auth = useAuthStore()
	auth.applyContext({
		user: {
			name: "mgr@outlet.id",
			full_name: "Manajer",
			role_level: "POS 2 Manager",
		},
		outlets: [
			{
				name: "OUT-1",
				outlet_name: "Outlet Satu",
				require_cashier_refund_code: 0,
				...overrides,
			},
			{
				name: "OUT-2",
				outlet_name: "Outlet Dua",
				require_cashier_refund_code: 1,
			},
		],
		active_outlet: {
			name: "OUT-1",
			outlet_name: "Outlet Satu",
			require_cashier_refund_code: 0,
			...overrides,
		},
		active_shift: null,
	})
	return auth
}

function makeCodeRow(overrides = {}) {
	return {
		name: "RC-1",
		outlet: "OUT-1",
		refund_code: "RF8899",
		description: "Rotasi manual",
		is_auto_generated: 1,
		shift: null,
		shift_label: "",
		rotation_date: "2026-12-22",
		max_uses: 0,
		used_count: 1,
		valid_from: "2026-12-22 00:00:00",
		valid_upto: null,
		is_active: 1,
		effective_status: "Active",
		last_used_at: "2026-12-22 09:00:00",
		last_used_by: "kasir@outlet.id",
		last_used_by_name: "Siti",
		last_used_order: "ORD-1",
		creation: "2026-12-22 08:00:00",
		...overrides,
	}
}

describe("RefundCodesPage", () => {
	beforeEach(() => {
		setActivePinia(createPinia())
		vi.stubGlobal("fetch", vi.fn())
	})

	afterEach(() => {
		delete window.boot
		vi.restoreAllMocks()
		vi.unstubAllGlobals()
	})

	test("renders Image 1 two-column layout, 1-click generate expires old code, supports ERPNext filter and settings dialog", async () => {
		const calls = []
		const auth = seedManager()
		let activeCode = null
		let codes = []
		let settings = {
			require_cashier_refund_code: 0,
			refund_code_auto_mode: "Off",
			refund_code_length: 6,
		}

		fetch.mockImplementation(async (url, options) => {
			const method = parseMethodFromUrl(url)
			const body = parseJsonBody(options)
			calls.push({ method, body })

			if (method === "ropi_pos_2.api.refund_codes.get_refund_code_overview") {
				return jsonResponse({
					message: { settings, active_code: activeCode, codes },
				})
			}
			if (method === "ropi_pos_2.api.refund_codes.rotate_refund_code_now") {
				const prev = codes.map((c) => ({
					...c,
					is_active: 0,
					effective_status: "Inactive",
				}))
				const fresh = makeCodeRow({
					name: prev.length ? "RC-2" : "RC-1",
					refund_code: prev.length ? "NEW777" : "RF8899",
					used_count: 0,
					last_used_by_name: "",
				})
				activeCode = fresh
				codes = [fresh, ...prev]
				return jsonResponse({ message: fresh })
			}
			if (method === "ropi_pos_2.api.refund_codes.update_refund_code_settings") {
				settings = {
					require_cashier_refund_code: Number(body.require_cashier_refund_code),
					refund_code_auto_mode: body.refund_code_auto_mode,
					refund_code_length: Number(body.refund_code_length),
				}
				return jsonResponse({ message: { settings, active_auto_code: activeCode } })
			}
			return jsonResponse({ message: {} })
		})

		const wrapper = mount(RefundCodesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		// Defaults to "Hari ini" period and sends date_from/date_to.
		expect(wrapper.find('[data-period-preset="today"]').classes()).toContain("is-active")
		const firstOverview = calls.find((c) => c.method.endsWith(".get_refund_code_overview"))
		expect(firstOverview.body.date_from).toBeTruthy()
		expect(firstOverview.body.date_to).toBe(firstOverview.body.date_from)

		// Empty state matches Image 1.
		expect(wrapper.find("[data-rc-active-value]").text()).toContain("Tidak tersedia")
		expect(wrapper.find("[data-rc-copy-active]").attributes("disabled")).toBeDefined()
		expect(wrapper.find("[data-rc-history-empty]").text()).toContain(
			"Tidak ada kode refund yang sesuai.",
		)

		// 1-click "Buat baru" calls rotate_refund_code_now directly and updates active card + history.
		await wrapper.find("[data-rc-generate-now]").trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-rc-active-value]").text()).toBe("RF8899")
		expect(wrapper.find("[data-rc-copy-active]").attributes("disabled")).toBeUndefined()
		expect(wrapper.findAll("[data-rc-history-item]")).toHaveLength(1)

		// Second 1-click "Buat baru" replaces active code and marks previous code Hangus.
		await wrapper.find("[data-rc-generate-now]").trigger("click")
		await flushPromises()

		expect(wrapper.find("[data-rc-active-value]").text()).toBe("NEW777")
		expect(wrapper.findAll("[data-rc-history-item]")).toHaveLength(2)
		expect(wrapper.find("[data-rc-history-panel]").text()).toContain("Hangus")

		// ERPNext-style filter narrows history to Active only.
		await wrapper.find("[data-erp-filter-toggle]").trigger("click")
		await wrapper.find("[data-erp-filter-field='0']").setValue("effective_status")
		await wrapper.find("[data-erp-filter-op='0']").setValue("=")
		await wrapper.find("[data-erp-filter-val='0']").setValue("Active")
		await wrapper.find("[data-erp-filter-apply]").trigger("click")
		await flushPromises()

		expect(wrapper.findAll("[data-rc-history-item]")).toHaveLength(1)
		expect(wrapper.find("[data-rc-history-panel]").text()).toContain("NEW777")
		expect(wrapper.find("[data-rc-history-panel]").text()).not.toContain("RF8899")

		// Compact Settings dialog updates outlet policy and syncs to auth store.
		await wrapper.find("[data-rc-open-settings]").trigger("click")
		await wrapper.find("[data-refund-require-toggle]").setValue(true)
		await wrapper.find("[data-refund-auto-mode]").setValue("Daily")
		await wrapper.find("[data-refund-length]").setValue(8)
		await wrapper.find("[data-refund-save-settings]").trigger("click")
		await flushPromises()

		expect(auth.activeOutlet.require_cashier_refund_code).toBe(1)
		expect(auth.activeOutlet.refund_code_auto_mode).toBe("Daily")
		expect(auth.activeOutlet.refund_code_length).toBe(8)
	})

	test("drops stale overview response when switching outlets mid-load", async () => {
		const auth = seedManager()
		const first = deferred()
		const second = deferred()

		fetch.mockImplementation((url, options) => {
			const body = parseJsonBody(options)
			if (body.outlet === "OUT-1") return first.promise
			return second.promise
		})

		const wrapper = mount(RefundCodesPage, {
			global: { stubs: { Teleport: true } },
		})
		await flushPromises()

		auth.activeOutlet = auth.outlets[1]
		await flushPromises()

		const out2Code = makeCodeRow({ name: "RC-OUT2", outlet: "OUT-2", refund_code: "OUT2AA" })
		second.resolve(
			jsonResponse({
				message: {
					settings: {
						require_cashier_refund_code: 1,
						refund_code_auto_mode: "Per Shift",
						refund_code_length: 6,
					},
					active_code: out2Code,
					codes: [out2Code],
				},
			}),
		)
		await flushPromises()

		const out1Code = makeCodeRow({ name: "RC-OUT1", outlet: "OUT-1", refund_code: "STALE1" })
		first.resolve(
			jsonResponse({
				message: {
					settings: {
						require_cashier_refund_code: 0,
						refund_code_auto_mode: "Off",
						refund_code_length: 6,
					},
					active_code: out1Code,
					codes: [out1Code],
				},
			}),
		)
		await flushPromises()

		expect(wrapper.find("[data-rc-active-value]").text()).toBe("OUT2AA")
		expect(wrapper.text()).not.toContain("STALE1")
	})
})
