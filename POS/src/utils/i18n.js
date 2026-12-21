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
	"common.save": "Simpan",
	"common.saving": "Menyimpan…",
	"common.add": "Tambah",
	"common.edit": "Ubah",
	"common.delete": "Hapus",
	"common.remove": "Hapus baris",
	"common.refresh": "Muat Ulang",
	"common.loading": "Memuat data…",
	"common.active": "Aktif",
	"common.inactive": "Nonaktif",
	"common.inactiveSuffix": "(Nonaktif)",
	"common.status": "Status",
	"common.actions": "Aksi",
	"common.showInactive": "Tampilkan nonaktif",
	"common.sortOrder": "Urutan",
	"common.noOutlet": "Pilih outlet aktif terlebih dahulu untuk mengelola data.",
	"common.loadFailed": "Gagal memuat data. Silakan coba lagi.",
	"common.saveFailed": "Gagal menyimpan data. Silakan periksa kembali isian Anda.",
	"common.deleteFailed": "Gagal menghapus data. Silakan coba lagi.",
	"common.archivedNotice": "{name}: Diarsipkan karena sudah digunakan.",
	"common.deletedNotice": "{name}: Berhasil dihapus.",
	"common.noneOption": "— Tanpa pilihan —",
	"upload.defaultLabel": "Gambar",
	"upload.choose": "Unggah Gambar",
	"upload.change": "Ganti Gambar",
	"upload.remove": "Hapus",
	"upload.uploading": "Mengunggah…",
	"upload.hint": "Format JPG, PNG, atau WEBP. Maksimal 5 MB.",
	"upload.emptyPlaceholder": "Belum ada gambar",
	"upload.invalidType": "Format file tidak didukung. Gunakan JPG, PNG, atau WEBP.",
	"upload.emptyFile": "File gambar tidak boleh kosong.",
	"upload.maxSize": "Ukuran file melebihi batas maksimum 5 MB.",
	"upload.failed": "Gagal mengunggah gambar. Silakan coba lagi.",
	"upload.noUrl": "Server tidak mengembalikan alamat gambar yang valid.",
	"taxonomy.title": "Kategori & Satuan",
	"taxonomy.tabsLabel": "Kelola taksonomi katalog",
	"taxonomy.tabCategories": "Kategori",
	"taxonomy.tabUnits": "Satuan",
	"taxonomy.addCategory": "Tambah Kategori",
	"taxonomy.editCategory": "Ubah Kategori",
	"taxonomy.addUnit": "Tambah Satuan",
	"taxonomy.editUnit": "Ubah Satuan",
	"taxonomy.categoryPreview": "Ikon",
	"taxonomy.categoryName": "Nama Kategori",
	"taxonomy.categoryNamePlaceholder": "Contoh: Roti Manis",
	"taxonomy.categoryNameRequired": "Nama kategori wajib diisi.",
	"taxonomy.categoryColor": "Warna Kategori",
	"taxonomy.colorHexLabel": "Kode hex warna",
	"taxonomy.colorHexPlaceholder": "#0070cc",
	"taxonomy.categoryIcon": "Ikon Kategori",
	"taxonomy.emptyCategoriesTitle": "Belum ada kategori",
	"taxonomy.emptyCategoriesBody": "Tambahkan kategori produk agar kasir lebih mudah menemukan menu.",
	"taxonomy.unitName": "Nama Satuan",
	"taxonomy.unitNamePlaceholder": "Contoh: Pcs, Box, Loyang",
	"taxonomy.unitNameRequired": "Nama satuan wajib diisi.",
	"taxonomy.emptyUnitsTitle": "Belum ada satuan",
	"taxonomy.emptyUnitsBody": "Tambahkan satuan seperti Pcs, Box, atau Pack untuk produk outlet.",
	"taxonomy.categorySaved": "Kategori \"{name}\" berhasil disimpan.",
	"taxonomy.unitSaved": "Satuan \"{name}\" berhasil disimpan.",
	"taxonomy.deleteCategoryTitle": "Hapus Kategori?",
	"taxonomy.deleteCategoryMessage": "Kategori \"{name}\" akan dihapus, atau diarsipkan jika sudah digunakan pada produk, paket, atau promo.",
	"taxonomy.deleteUnitTitle": "Hapus Satuan?",
	"taxonomy.deleteUnitMessage": "Satuan \"{name}\" akan dihapus, atau diarsipkan jika sudah digunakan pada produk.",
	"taxonomy.invalidSortOrder": "Urutan harus berupa bilangan bulat yang valid.",
	"products.title": "Produk, Harga & HPP",
	"products.add": "Tambah Produk",
	"products.edit": "Ubah Produk",
	"products.searchPlaceholder": "Cari nama produk, SKU, atau barcode…",
	"products.filterCategory": "Kategori",
	"products.allCategories": "Semua kategori",
	"products.colProduct": "Produk",
	"products.colCategory": "Kategori",
	"products.colUnit": "Satuan",
	"products.colPrice": "Harga Jual",
	"products.colHpp": "HPP",
	"products.colMargin": "Margin",
	"products.colStock": "Stok",
	"products.tracked": "Lacak stok",
	"products.untracked": "Tidak dilacak",
	"products.emptyTitle": "Belum ada produk",
	"products.emptyBody": "Tambahkan produk outlet beserta harga jual dan HPP untuk mulai berjualan.",
	"products.nameLabel": "Nama Produk",
	"products.namePlaceholder": "Contoh: Roti Coklat Klasik",
	"products.nameRequired": "Nama produk wajib diisi.",
	"products.skuLabel": "SKU",
	"products.skuPlaceholder": "Opsional, unik per outlet",
	"products.barcodeLabel": "Barcode",
	"products.barcodePlaceholder": "Opsional",
	"products.categoryLabel": "Kategori",
	"products.unitLabel": "Satuan",
	"products.priceLabel": "Harga Jual (Rp)",
	"products.priceRequired": "Harga jual wajib berupa angka 0 atau lebih.",
	"products.hppLabel": "HPP (Rp)",
	"products.hppInvalid": "HPP wajib berupa angka 0 atau lebih.",
	"products.marginPreviewTitle": "Estimasi Margin",
	"products.marginPreviewEmpty": "—",
	"products.marginNegativeNote": "Perhatian: harga jual lebih rendah dari HPP.",
	"products.trackStockLabel": "Lacak stok produk ini",
	"products.currentStockLabel": "Stok saat ini (hanya baca)",
	"products.currentStockHint": "Stok berubah melalui transaksi, penerimaan barang, atau penyesuaian stok.",
	"products.hqItemCodeLabel": "Kode Item HQ",
	"products.hqItemCodePlaceholder": "Opsional, untuk sinkronisasi pusat",
	"products.imageLabel": "Foto Produk",
	"products.descriptionLabel": "Deskripsi",
	"products.descriptionPlaceholder": "Catatan singkat produk (opsional)",
	"products.saved": "Produk \"{name}\" berhasil disimpan.",
	"products.deleteTitle": "Hapus Produk?",
	"products.deleteMessage": "Produk \"{name}\" akan dihapus, atau diarsipkan jika sudah digunakan pada paket, promo, stok, atau transaksi.",
	"packages.title": "Paket / Combo",
	"packages.add": "Tambah Paket",
	"packages.edit": "Ubah Paket",
	"packages.colPackage": "Paket",
	"packages.colCategory": "Kategori",
	"packages.colBasePrice": "Harga Dasar",
	"packages.colItems": "Item Tetap",
	"packages.colGroups": "Grup Pilihan",
	"packages.colValidity": "Masa Berlaku",
	"packages.countItems": "{count} item",
	"packages.countGroups": "{count} grup",
	"packages.alwaysValid": "Selamanya",
	"packages.emptyTitle": "Belum ada paket",
	"packages.emptyBody": "Buat paket atau combo berisi item tetap maupun grup pilihan varian.",
	"packages.nameLabel": "Nama Paket",
	"packages.namePlaceholder": "Contoh: Paket Sarapan Hemat",
	"packages.nameRequired": "Nama paket wajib diisi.",
	"packages.categoryLabel": "Kategori",
	"packages.basePriceLabel": "Harga Dasar Paket (Rp)",
	"packages.basePriceRequired": "Harga dasar paket wajib berupa angka 0 atau lebih.",
	"packages.validFromLabel": "Berlaku Dari",
	"packages.validUptoLabel": "Berlaku Sampai",
	"packages.invalidDateRange": "Tanggal mulai tidak boleh melewati tanggal berakhir.",
	"packages.imageLabel": "Foto Paket",
	"packages.descriptionLabel": "Deskripsi",
	"packages.descriptionPlaceholder": "Keterangan isi paket (opsional)",
	"packages.sectionItems": "Item Tetap",
	"packages.sectionItemsHint": "Produk yang selalu termasuk dalam paket.",
	"packages.addItem": "Tambah Item",
	"packages.noItems": "Belum ada item tetap.",
	"packages.itemProduct": "Produk",
	"packages.itemQty": "Qty",
	"packages.selectProduct": "Pilih produk…",
	"packages.itemProductRequired": "Pilih produk untuk setiap baris item tetap.",
	"packages.itemQtyInvalid": "Qty item tetap harus lebih besar dari 0.",
	"packages.sectionGroups": "Grup Pilihan",
	"packages.sectionGroupsHint": "Atur pilihan varian; isi max pilihan 0 untuk pilihan bebas.",
	"packages.addGroup": "Tambah Grup",
	"packages.noGroups": "Belum ada grup pilihan.",
	"packages.groupTitle": "Judul Grup",
	"packages.groupTitlePlaceholder": "Contoh: Pilih Rasa Roti",
	"packages.minSelect": "Min Pilih",
	"packages.maxSelect": "Max Pilih (0 = bebas)",
	"packages.groupTitleRequired": "Judul grup pilihan wajib diisi.",
	"packages.groupTitleDuplicate": "Judul grup \"{title}\" tidak boleh duplikat.",
	"packages.groupRangeInvalid": "Batas pilihan grup \"{title}\" tidak valid (min tidak boleh melebihi max jika max > 0).",
	"packages.sectionOptions": "Opsi Pilihan",
	"packages.sectionOptionsHint": "Hubungkan produk ke grup pilihan beserta tambahan harga bila ada.",
	"packages.addOption": "Tambah Opsi",
	"packages.needGroupHint": "Tambahkan grup pilihan terlebih dahulu sebelum menambah opsi.",
	"packages.noOptions": "Belum ada opsi pilihan.",
	"packages.optionGroup": "Grup",
	"packages.selectGroup": "Pilih grup…",
	"packages.optionProduct": "Produk Opsi",
	"packages.optionExtraPrice": "Tambahan Harga (Rp)",
	"packages.optionGroupInvalid": "Pilih grup yang valid untuk setiap opsi pilihan.",
	"packages.optionProductRequired": "Pilih produk untuk setiap opsi pilihan.",
	"packages.optionExtraInvalid": "Tambahan harga opsi wajib berupa angka 0 atau lebih.",
	"packages.saved": "Paket \"{name}\" berhasil disimpan.",
	"packages.deleteTitle": "Hapus Paket?",
	"packages.deleteMessage": "Paket \"{name}\" akan dihapus, atau diarsipkan jika sudah pernah digunakan pada transaksi.",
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
