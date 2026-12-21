const MESSAGES = {
	"app.defaultName": "ROPI POS 2",
	"app.tagline": "Sistem kasir & operasional outlet mandiri",
	"login.title": "Masuk ke {app}",
	"login.subtitle": "Akses sistem kasir dan operasional outlet Anda",
	"login.usernameLabel": "Username atau Email",
	"login.usernamePlaceholder": "Masukkan username atau email",
	"login.usernameRequired": "Username atau email wajib diisi.",
	"login.passwordLabel": "Kata Sandi",
	"login.passwordPlaceholder": "Masukkan kata sandi",
	"login.passwordRequired": "Kata sandi wajib diisi.",
	"login.showPassword": "Tampilkan kata sandi",
	"login.hidePassword": "Sembunyikan kata sandi",
	"login.rememberMe": "Ingat username di perangkat ini",
	"login.submit": "Masuk",
	"login.submitting": "Sedang masuk…",
	"login.failed": "Gagal masuk. Periksa kembali akun Anda dan coba lagi.",
	"login.contextFailed": "Gagal memuat profil akun. Silakan coba lagi.",
	"context.errorTitle": "Gagal Memuat Sesi",
	"context.loadFailed": "Tidak dapat terhubung ke server. Periksa koneksi Anda lalu coba lagi.",
	"context.retry": "Coba Lagi",
	"placeholder.body": "Halaman ini sedang disiapkan dan akan tersedia pada fase berikutnya.",
	"placeholder.activeOutlet": "Outlet aktif: {outlet}",
	"placeholder.backToCashier": "Kembali ke Kasir",
	"common.back": "Kembali",
	"common.close": "Tutup",
	"common.continue": "Lanjutkan",
	"common.cancel": "Batal",
	"common.sending": "Mengirim…",
	"common.filter": "Filter",
	"common.reset": "Reset",
	"common.apply": "Terapkan",
	"common.searchPlaceholder": "Cari…",
	"common.sort": "Urutkan",
	"common.sortDefault": "Urutan awal",
	"common.sortAsc": "Urutkan menaik",
	"common.sortDesc": "Urutkan menurun",
	"common.indexColumn": "No.",
	"common.expandPanel": "Perluas panel",
	"common.collapsePanel": "Perkecil panel",
	"notice.error": "Periksa kembali",
	"notice.success": "Berhasil",
	"notice.warning": "Perhatian",
	"notice.info": "Informasi",
	"notice.acknowledge": "Mengerti",
	"notice.close": "Tutup pemberitahuan",
	"shell.brandSubtitle": "OUTLET POS MANDIRI",
	"shell.mainNav": "Navigasi utama",
	"shell.openMenu": "Buka menu navigasi",
	"shell.closeMenu": "Tutup menu navigasi",
	"shell.outletSwitcher": "Pilih outlet aktif",
	"shell.outletTrainingSuffix": "(Training)",
	"shell.trainingBadge": "MODE TRAINING",
	"shell.switchOutletError": "Gagal berpindah outlet. Silakan coba lagi.",
	"shell.shiftOpen": "Shift: {label}",
	"shell.shiftOpenWithTime": "Shift: {label} · {time}",
	"shell.shiftDefaultLabel": "Buka",
	"shell.shiftClosed": "Shift belum dibuka",
	"shell.userMenu": "Menu pengguna",
	"shell.logout": "Keluar",
	"shell.loggingOut": "Keluar…",
	"role.POS 2 Cashier": "Kasir",
	"role.POS 2 Manager": "Manajer",
	"role.POS 2 Admin": "Admin",
}

const DATE_TIME_FORMATTER = new Intl.DateTimeFormat("id-ID", {
	day: "2-digit",
	month: "short",
	year: "numeric",
	hour: "2-digit",
	minute: "2-digit",
})

export function t(key, params = {}) {
	const template = MESSAGES[key]
	if (!template) {
		return key
	}
	return template.replace(/\{(\w+)\}/g, (_match, name) =>
		params[name] === undefined || params[name] === null ? "" : String(params[name]),
	)
}

export function formatRupiah(value) {
	const numeric = Number(value)
	if (!Number.isFinite(numeric)) {
		return "Rp 0"
	}
	const rounded = Math.round(numeric)
	if (rounded === 0) {
		return "Rp 0"
	}
	const sign = rounded < 0 ? "-" : ""
	const digits = Math.abs(rounded)
		.toString()
		.replace(/\B(?=(\d{3})+(?!\d))/g, ".")
	return `${sign}Rp ${digits}`
}

export function formatDateTime(value) {
	if (!value) {
		return ""
	}
	const normalized = normalizeDateInput(value)
	if (!normalized) {
		return ""
	}
	const date = normalized instanceof Date ? normalized : new Date(normalized)
	if (Number.isNaN(date.getTime())) {
		return ""
	}
	return DATE_TIME_FORMATTER.format(date).replace(/\u00a0/g, " ")
}

function normalizeDateInput(value) {
	if (typeof value !== "string") {
		return value
	}
	const trimmed = value.trim()
	if (!trimmed) {
		return ""
	}
	// Replace SQL space separator with "T" and trim microseconds for Safari/WebKit Date parsing.
	return trimmed
		.replace(/^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})/, "$1T$2")
		.replace(/(\.\d{3})\d+/, "$1")
}
