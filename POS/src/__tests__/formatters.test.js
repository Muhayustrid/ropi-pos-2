import { describe, expect, test, vi } from "vitest"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"

describe("i18n and formatters", () => {
	test("formatRupiah formats IDR without decimals", () => {
		expect(formatRupiah(15000)).toBe("Rp 15.000")
		expect(formatRupiah(-5000)).toBe("-Rp 5.000")
		expect(formatRupiah(0)).toBe("Rp 0")
		expect(formatRupiah(-0)).toBe("Rp 0")
		expect(formatRupiah(15000.6)).toBe("Rp 15.001")
		expect(formatRupiah(null)).toBe("Rp 0")
		expect(formatRupiah("invalid")).toBe("Rp 0")
	})

	test("formatDateTime handles valid dates and empty inputs", () => {
		expect(formatDateTime(null)).toBe("")
		expect(formatDateTime("")).toBe("")
		expect(formatDateTime("not-a-date")).toBe("")
		const formatted = formatDateTime("2026-12-21T08:10:00")
		expect(formatted).toContain("2026")
		expect(formatted).toContain("21")
	})

	test("formatDateTime normalizes Frappe SQL datetime strings for WebKit", () => {
		const OriginalDate = globalThis.Date
		const seen = []
		const DateSpy = vi.fn(function (...args) {
			seen.push(args[0])
			return new OriginalDate(...args)
		})
		DateSpy.prototype = OriginalDate.prototype
		vi.stubGlobal("Date", DateSpy)

		try {
			const withMicros = formatDateTime("2026-12-21 08:10:00.123456")
			expect(withMicros).toContain("2026")
			expect(withMicros).toContain("21")
			expect(seen[0]).toBe("2026-12-21T08:10:00.123")

			formatDateTime("2026-12-21 08:10:00")
			expect(seen[1]).toBe("2026-12-21T08:10:00")
		} finally {
			vi.unstubAllGlobals()
		}
	})

	test("t translates known keys with interpolation and falls back to key", () => {
		expect(t("login.title", { app: "ROPI POS 2" })).toBe("Masuk ke ROPI POS 2")
		expect(t("missing.key")).toBe("missing.key")
	})
})
