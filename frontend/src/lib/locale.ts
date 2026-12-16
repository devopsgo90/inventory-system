/**
 * Locale file (T-609). All UI text lives here so the language can be
 * switched later without touching components.
 */
export const LOCALE = "id-ID";

export const t = {
  app: {
    name: "Inventory Management System",
    shortName: "Inventory",
  },
  common: {
    loading: "Memuat…",
    retry: "Coba lagi",
    search: "Cari",
    reset: "Atur ulang",
    actions: "Aksi",
    yes: "Ya",
    no: "Tidak",
    cancel: "Batal",
    close: "Tutup",
    back: "Kembali",
    total: "total",
    rowsPerPage: "baris/hal",
  },
  auth: {
    loginTitle: "Masuk",
    username: "Nama pengguna",
    password: "Kata sandi",
    newPassword: "Kata sandi baru",
    confirmPassword: "Ulangi kata sandi baru",
    currentPassword: "Kata sandi saat ini",
    login: "Masuk",
    loggingIn: "Memproses…",
    logout: "Keluar",
    changePassword: "Ganti kata sandi",
    changePasswordTitle: "Ganti Kata Sandi",
    forcedChangeNotice: "Kata sandi akun Anda harus diganti sebelum melanjutkan.",
    changePasswordDone: "Kata sandi berhasil diganti.",
    passwordRule: "Minimal 10 karakter.",
    passwordMismatch: "Konfirmasi tidak sama dengan kata sandi baru.",
    loginFailed: "Gagal masuk",
  },
  nav: {
    dashboard: "Dasbor",
    items: "Barang",
    categories: "Kategori",
    warehouses: "Gudang",
    stock: "Stok",
    stockIn: "Penerimaan",
    stockOut: "Pengeluaran",
    transactions: "Transaksi",
    lowStock: "Stok Minimum",
    users: "Pengguna",
    roles: "Peran",
    audit: "Log Audit",
    profile: "Profil",
    sectionOperational: "Operasional",
    sectionMaster: "Master Data",
    sectionAdmin: "Administrasi",
  },
  pages: {
    underConstruction: "Modul ini dibangun pada fase berikutnya (Phase 7).",
    forbiddenTitle: "Akses ditolak",
    forbiddenText: "Anda tidak memiliki izin untuk membuka halaman ini.",
    notFoundTitle: "Halaman tidak ditemukan",
    notFoundText: "Periksa kembali alamat yang Anda buka.",
    errorTitle: "Terjadi kesalahan",
    errorText:
      "Aplikasi mengalami masalah saat merender halaman ini. Muat ulang untuk melanjutkan.",
  },
  errors: {
    network: "Tidak dapat terhubung ke server. Periksa koneksi Anda.",
    requestFailed: "Permintaan gagal",
    sessionExpired: "Sesi berakhir. Silakan masuk kembali.",
    validation: "Periksa isian formulir.",
  },
  alerts: {
    lowStock: "Stok minimum",
  },
  export: {
    button: "Ekspor Excel",
    started: "Berkas sedang diunduh.",
    failed: "Ekspor gagal",
  },
  table: {
    empty: "Belum ada data.",
  },
  itemSelect: {
    placeholder: "Cari barang (SKU / nama / barcode)…",
    empty: "Tidak ada barang yang cocok.",
  },
} as const;
