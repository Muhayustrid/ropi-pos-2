const ESC = 0x1b
const GS = 0x1d
const LF = 0x0a
const BASE64_CHUNK_SIZE = 0x2000

const ALIGN_CODES = {
	left: 0x00,
	center: 0x01,
	right: 0x02,
}

const ASCII_REPLACEMENTS = [
	[/[\u2014\u2013\u2212]/g, "-"],
	[/[\u00b7\u2022]/g, "."],
	[/[\u201c\u201d\u201e\u201f]/g, '"'],
	[/[\u2018\u2019\u201a\u201b]/g, "'"],
	[/[\u00a0\u202f\u2007]/g, " "],
	[/\u2026/g, "..."],
	[/\u00d7/g, "x"],
	[/\u00f7/g, "/"],
	[/\u00b1/g, "+/-"],
]

export function columnsForPaper(paperWidth) {
	return paperWidth === "80mm" ? 48 : 32
}

export function sanitizeAscii(text) {
	if (text === null || text === undefined) {
		return ""
	}
	let out = String(text)
	for (const [pattern, replacement] of ASCII_REPLACEMENTS) {
		out = out.replace(pattern, replacement)
	}
	out = out
		.normalize("NFD")
		.replace(/[\u0300-\u036f]/g, "")
		.replace(/\r\n?/g, "\n")
		.replace(/\t/g, " ")
		// Strip non-printable control characters while preserving newline boundaries.
		.replace(/[\x00-\x09\x0b\x0c\x0e-\x1f\x7f]/g, "")
		.replace(/[^\x20-\x7e\n]/g, "")
	return out
}

export function wrapText(text, cols = 32) {
	const width = normalizeCols(cols)
	const clean = sanitizeAscii(text)
	if (!clean) {
		return [""]
	}

	const lines = []
	for (const paragraph of clean.split("\n")) {
		const trimmed = paragraph.trim()
		if (!trimmed) {
			lines.push("")
			continue
		}
		let current = ""
		for (const word of trimmed.split(/\s+/)) {
			if (!current) {
				pushWord(word, width, lines, (next) => {
					current = next
				})
			} else if (current.length + 1 + word.length <= width) {
				current += ` ${word}`
			} else {
				lines.push(current)
				current = ""
				pushWord(word, width, lines, (next) => {
					current = next
				})
			}
		}
		if (current) {
			lines.push(current)
		}
	}
	return lines
}

export function formatTwoColumn(left, right, cols = 32) {
	const width = normalizeCols(cols)
	const cleanLeft = sanitizeAscii(left).replace(/\n+/g, " ").trim()
	const cleanRight = sanitizeAscii(right).replace(/\n+/g, " ").trim()

	if (cleanRight.length >= width) {
		return [...wrapText(cleanLeft, width), ...wrapText(cleanRight, width)]
	}
	if (cleanLeft.length + 1 + cleanRight.length <= width) {
		const gap = width - cleanLeft.length - cleanRight.length
		return [`${cleanLeft}${" ".repeat(gap)}${cleanRight}`]
	}

	const wrappedLeft = wrapText(cleanLeft, width)
	const lastLine = wrappedLeft[wrappedLeft.length - 1] || ""
	if (lastLine.length + 1 + cleanRight.length <= width) {
		const gap = width - lastLine.length - cleanRight.length
		wrappedLeft[wrappedLeft.length - 1] = `${lastLine}${" ".repeat(gap)}${cleanRight}`
		return wrappedLeft
	}
	wrappedLeft.push(cleanRight.padStart(width, " "))
	return wrappedLeft
}

export class EscPosBuilder {
	constructor() {
		this.bytes = []
	}

	init() {
		this.bytes.push(ESC, 0x40)
		return this
	}

	align(mode = "left") {
		const code = ALIGN_CODES[mode] ?? ALIGN_CODES.left
		this.bytes.push(ESC, 0x61, code)
		return this
	}

	bold(on = true) {
		this.bytes.push(ESC, 0x45, on ? 0x01 : 0x00)
		return this
	}

	doubleSize(on = true) {
		this.bytes.push(GS, 0x21, on ? 0x11 : 0x00)
		return this
	}

	textLine(text = "") {
		const clean = sanitizeAscii(text)
		for (let i = 0; i < clean.length; i += 1) {
			this.bytes.push(clean.charCodeAt(i))
		}
		this.bytes.push(LF)
		return this
	}

	wrappedLines(text, cols = 32) {
		for (const line of wrapText(text, cols)) {
			this.textLine(line)
		}
		return this
	}

	twoColumn(left, right, cols = 32) {
		for (const line of formatTwoColumn(left, right, cols)) {
			this.textLine(line)
		}
		return this
	}

	divider(char = "-", cols = 32) {
		const width = normalizeCols(cols)
		const sanitized = sanitizeAscii(char).replace(/\n/g, "")
		const glyph = sanitized ? sanitized[0] : "-"
		return this.textLine(glyph.repeat(width))
	}

	feed(lines = 3) {
		const count = Math.max(0, Math.floor(Number(lines) || 0))
		for (let i = 0; i < count; i += 1) {
			this.bytes.push(LF)
		}
		return this
	}

	cut() {
		this.bytes.push(GS, 0x56, 0x42, 0x00)
		return this
	}

	build() {
		return new Uint8Array(this.bytes)
	}
}

export function toBase64(bytes) {
	const data = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes || 0)
	if (typeof globalThis.btoa === "function") {
		let binary = ""
		for (let offset = 0; offset < data.length; offset += BASE64_CHUNK_SIZE) {
			const chunk = data.subarray(offset, offset + BASE64_CHUNK_SIZE)
			binary += String.fromCharCode.apply(null, chunk)
		}
		return globalThis.btoa(binary)
	}
	return Buffer.from(data).toString("base64")
}

function normalizeCols(cols) {
	const parsed = Math.floor(Number(cols) || 32)
	return parsed > 0 ? parsed : 32
}

function pushWord(word, width, lines, setCurrent) {
	if (word.length <= width) {
		setCurrent(word)
		return
	}
	let remaining = word
	while (remaining.length > width) {
		lines.push(remaining.slice(0, width))
		remaining = remaining.slice(width)
	}
	setCurrent(remaining)
}
