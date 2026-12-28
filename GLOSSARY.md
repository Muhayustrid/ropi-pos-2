# ROPI POS 2

Aplikasi kasir dan operasional outlet mandiri yang terhubung selektif dengan kantor pusat (HQ) untuk identitas mitra franchise dan pemesanan stok, sementara transaksi penjualan dan persediaan setiap outlet berdiri sendiri.

## Organisasi & Akses

**Outlet**:
Unit toko atau cabang fisik yang memiliki katalog, harga, kas, shift, dan persediaan terpisah dari outlet lain.
_Avoid_: Cabang, store, POS Profile, company

**Outlet FRC**:
Outlet milik mitra franchise yang identitasnya terhubung ke pelanggan franchise di pusat agar dapat melihat katalog beli pusat dan mengirim pesanan pembelian ke HQ.
_Avoid_: Customer FRC, franchise store

**Outlet Training**:
Outlet khusus latihan kasir yang terisolasi dari data operasional nyata dan dapat diisi data contoh maupun direset kapan saja.
_Avoid_: Sandbox, demo store, outlet dummy

**Kesiapan Outlet**:
Status kelengkapan prasyarat minimum suatu outlet sebelum dapat bertransaksi, yaitu memiliki minimal satu metode pembayaran aktif dan satu produk siap jual.
_Avoid_: Onboarding status, setup state

**Admin**:
Pengguna dengan kewenangan global atas seluruh outlet, aktivasi Outlet FRC, Jembatan HQ, supplier, Profil Role, pengaturan aplikasi, dan seluruh akun pengguna.
_Avoid_: Superadmin, Admin Global, owner pusat

**Admin Outlet**:
Penanggung jawab operasional pada satu atau beberapa outlet yang mengelola produk, HPP, Inventory Mandiri, belanja HQ, pengeluaran, promosi, kode refund, laporan, Shift Kasir, serta tim di outletnya.
_Avoid_: Manajer, manager, supervisor, SPV, kepala toko, area manager

**Cashier**:
Petugas garis depan pada outlet yang membuka dan menutup Shift Kasir, melayani transaksi Faktur POS, melihat riwayat faktur, serta mengatur printer perangkat.
_Avoid_: Staff, operator, user POS

**Profil Role**:
Templat kumpulan hak akses fitur dan izin akses Desk yang dapat diubah kapan saja atau ditambah sebagai role kustom selain Cashier, lalu dipasangkan ke akun pengguna secara fleksibel.
_Avoid_: Role level, permission set, grup izin

## Shift & Kas Laci

**Shift Kasir**:
Sesi kerja kasir pada satu outlet sejak laci kas dibuka hingga ditutup dan direkonsiliasi.
_Avoid_: Sesi kasir, opening shift, closing shift

**Laci Tunggal**:
Aturan bahwa satu outlet hanya boleh memiliki satu Shift Kasir yang aktif pada waktu bersamaan agar saldo kas laci tidak terpecah antar kasir.
_Avoid_: Single register, single drawer lock

**Slot Shift**:
Jadwal kerja shift yang ditetapkan opsional pada suatu outlet (misalnya Shift 1 dan Shift 2 beserta jam mulai dan selesai) untuk mengarahkan pemilihan shift.
_Avoid_: Shift group, shift schedule, jadwal kasir

**Handover Kas**:
Serah terima saldo kas laci dari Shift Kasir sebelumnya yang telah ditutup pada hari yang sama ke Shift Kasir berikutnya disertai verifikasi hitung fisik.
_Avoid_: Carry-over cash, modal estafet

**Hitung Buta**:
Kebijakan opsional outlet yang menyembunyikan angka ekspektasi kas sistem saat penutupan shift hingga kasir menginput hasil hitung uang fisik terlebih dahulu.
_Avoid_: Blind closing, hidden expected cash

**Pengeluaran Shift**:
Pengeluaran operasional tunai yang dikeluarkan dari laci kas selama Shift Kasir berjalan dan otomatis mengurangi ekspektasi kas penutupan.
_Avoid_: Petty cash, kas keluar, spend

## Penjualan & Faktur

**Faktur POS**:
Catatan resmi transaksi penjualan pada outlet, baik yang masih berupa draf, sudah lunas, dibatalkan, maupun diretur.
_Avoid_: Order, struk, bon, bill, sales invoice

**Draf / Open Bill**:
Faktur POS yang keranjangnya disimpan sementara untuk dilanjutkan pembayarannya nanti dalam shift berjalan atau dipindahkan saat serah terima shift.
_Avoid_: Pending order, hold cart, park sale

**Batal (Void)**:
Pembatalan penuh atas Faktur POS yang sudah lunas dalam batas kebijakan outlet beserta pemulihan stok terkait.
_Avoid_: Cancel, hapus transaksi

**Retur**:
Pengembalian penuh atau sebagian item dari Faktur POS yang sudah lunas beserta pencatatan pengembalian dana dan opsi pemulihan stok.
_Avoid_: Refund, credit note

**Kode Refund**:
Kode otorisasi sekali pakai atau berotasi per hari/shift yang diterbitkan oleh Admin Outlet (atau role berizin) apabila kebijakan outlet mewajibkan persetujuan untuk Batal atau Retur oleh Cashier.
_Avoid_: PIN supervisor, void code

**Harga Produk**:
Harga jual standar yang melekat langsung pada setiap produk sehingga produk segera dapat dijual tanpa perlu membuat daftar harga terpisah.
_Avoid_: Base price, item rate

**Daftar Harga Override**:
Daftar harga opsional tingkat outlet yang menimpa Harga Produk standar untuk kebutuhan khusus seperti saluran penjualan atau acara tertentu.
_Avoid_: Active price list, selling price list

## Inventory Mandiri & Pembelian HQ

**Inventory Mandiri**:
Sistem pencatatan stok dan HPP milik masing-masing outlet yang sepenuhnya terpisah dari buku besar stok dan akuntansi kantor pusat.
_Avoid_: Local stock, mode inventory penuh, mode simpel

**Stok Masuk**:
Pencatatan penambahan persediaan produk dari pembelian atau penerimaan barang yang sekaligus memperbarui HPP Rata-Rata.
_Avoid_: Stock receipt, barang masuk, purchase receipt

**Stok Keluar**:
Pencatatan pengurangan persediaan di luar penjualan disertai alasan terstruktur seperti rusak, hilang, kedaluwarsa, retur ke supplier, atau pemakaian sendiri.
_Avoid_: Stock issue, waste, barang keluar

**Stock Opname**:
Proses penghitungan fisik persediaan secara berkala untuk membandingkan stok nyata dengan catatan sistem dan menyesuaikan selisihnya.
_Avoid_: Stock reconciliation, audit stok, stok harian

**HPP Rata-Rata**:
Harga pokok per satuan produk yang dihitung ulang otomatis menggunakan rata-rata tertimbang setiap kali terjadi Stok Masuk.
_Avoid_: Valuation rate, COGS, harga beli terakhir

**Order Pembelian HQ**:
Pesanan pembelian barang dari outlet ke kantor pusat yang dapat diteruskan menjadi pesanan penjualan di pusat dan dikonfirmasi penerimaannya menjadi Stok Masuk outlet.
_Avoid_: Purchase Order, PO pusat, material request

**Jembatan HQ**:
Jalur integrasi opsional antara outlet dan sistem pusat yang terbatas pada sinkronisasi identitas Outlet FRC, katalog produk pusat, dan status Order Pembelian HQ tanpa menyentuh Inventory Mandiri maupun penjualan outlet.
_Avoid_: ERP sync, HQ connector
