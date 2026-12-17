# User Guide — Local Inventory Management System

The application UI is in **Indonesian** (decision Q3); this guide is in
English and quotes the exact labels you will see. Menu names below match
the sidebar in `frontend/src/lib/locale.ts`.

- Open `http://127.0.0.1:8080` (or the port set as `NGINX_HTTP_PORT`).
- Login screen: **"Masuk"** — enter **"Nama pengguna"** and **"Kata sandi"**.
- The very first time, the bootstrap admin (from `BOOTSTRAP_ADMIN_*` in
  `.env`) must set a new password before entering: notice *"Kata sandi akun
  Anda harus diganti sebelum melanjutkan."* Password rule: at least 10
  characters, not a common password, and it must mix letters with digits or
  symbols (all-letters or all-digits is rejected).
- Sessions survive a page reload automatically. If you leave the browser
  open longer than a week without activity, you will be asked to log in
  again (*"Sesi berakhir. Silakan masuk kembali."*).
- After 5 wrong passwords the account is locked for 15 minutes.

The sidebar is grouped into **Operasional**, **Master Data**, and
**Administrasi**; entries you lack permission for are hidden (and blocked
server-side — the URL shows *"Akses ditolak"* instead).

## Who can do what (default roles)

Every user has exactly one role. The four built-in roles and their
permissions (from `backend/app/core/permissions.py`):

| Permission | Admin | Manager | Staff | Viewer |
|---|:---:|:---:|:---:|:---:|
| `dashboard:view` — view Dasbor | ✓ | ✓ | ✓ | ✓ |
| `item:view` — view Barang | ✓ | ✓ | ✓ | ✓ |
| `item:manage` — create/edit Barang | ✓ | ✓ | | |
| `category:view` — view Kategori | ✓ | ✓ | ✓ | ✓ |
| `category:manage` — create/edit Kategori | ✓ | ✓ | | |
| `warehouse:view` — view Gudang | ✓ | ✓ | ✓ | ✓ |
| `warehouse:manage` — create/edit Gudang | ✓ | ✓ | | |
| `stock:view` — view Stok / Stok Minimum | ✓ | ✓ | ✓ | ✓ |
| `stock_in:create` — post Penerimaan | ✓ | ✓ | ✓ | |
| `stock_out:create` — post Pengeluaran | ✓ | ✓ | ✓ | |
| `transaction:view` — view Transaksi | ✓ | ✓ | ✓ | ✓ |
| `transaction:void` — cancel transactions | ✓ | ✓ | | |
| `report:export` — Excel exports | ✓ | ✓ | ✓ | ✓ |
| `user:manage` — manage Pengguna | ✓ | | | |
| `role:manage` — manage Peran | ✓ | | | |
| `audit:view` — view Log Audit | ✓ | | | |

Only an Admin sees the whole **Administrasi** group. Admins can also
create custom roles (§Peran) — except the Admin role itself, which is
fixed.

---

## Dasbor (Dashboard)

*Route `/`. Needs `dashboard:view` (all roles).*

- Six summary cards: **"Barang Aktif"** (active items), **"Gudang"**
  (warehouses), **"Stok Minimum"** (count of low-stock items), **"Stok
  Habis"** (items at zero), **"Transaksi Masuk Hari Ini"** and **"Transaksi
  Keluar Hari Ini"** (documents posted with today's date).
- **"Grafik Masuk vs Keluar (30 hari)"** — stock-in vs stock-out quantity
  per day, last 30 days.
- **"Transaksi Terbaru"** — the latest 10 transactions (link to detail).
- **"Top 10 Stok Minimum"** — the ten worst shortfalls; each row links to
  the item.
- **"Distribusi Stok"** — split **"Per Gudang"** and **"Per Kategori"**.

All figures are computed live from current data; there is nothing to
"refresh" beyond reloading the page.

## Penerimaan (Stock In)

*Route `/stock-in/new`, menu "Penerimaan". Needs `stock_in:create`.*

Receiving goods into a warehouse.

1. Pick the **gudang** (warehouse), the **"Tanggal Transaksi"** (may be a
   past date; the date picker blocks future dates), optionally
   **"No. Referensi"** (delivery note / DO number) and **"Nama Pemasok"**
   (supplier name as free text — there is no supplier master in v1), and
   **"Catatan"**.
2. Fill the **"Baris Barang"** grid: search an item by SKU / name / barcode
   in *"Cari barang (SKU / nama / barcode)…"*, type the quantity, optionally
   a per-line *"Catatan baris"*. Add rows with **"Tambah Baris"**, remove
   with **"Hapus baris"**. The same item may not appear twice in one
   document (*"Barang tidak boleh ganda dalam satu transaksi."*).
   Quantities must be > 0 and allow up to 3 decimals (kg, litres, metres).
3. Press **"Simpan Penerimaan"**. The document gets a readable number
   `IN-YYYYMMDD-NNNN` and every line's stock moves atomically — all lines
   apply or none do. You see *"Tersimpan sebagai …"* with the number.

**Resubmit safety:** the form generates an idempotency key when it opens
and keeps the submit button disabled while the request is in flight. A
double click, an impatient re-click after a timeout, or a network retry
resends the same key and returns the already-created transaction — it never
duplicates the receipt.

## Pengeluaran (Stock Out)

*Route `/stock-out/new`, menu "Pengeluaran". Needs `stock_out:create`.*

Same grid as Penerimaan; header asks **"Diterima Oleh"** (recipient) instead
of supplier, and the button is **"Simpan Pengeluaran"**. Differences that
matter:

- Each line shows **"Tersedia"** — the quantity currently available of that
  item *in the selected warehouse*, refreshed as you pick items.
- Issuing more than available is refused: inline *"Melebihi stok tersedia
  (n)"*, or on a race the server returns a conflict listing every short
  line with requested vs available. Stock can never go negative.
- Two people issuing the same last units at the same moment: exactly one
  succeeds (row locks); the other gets the insufficient-stock error.

## Transaksi (Transaction history)

*Route `/transactions`, menu "Transaksi". View: `transaction:view`; void: `transaction:void`.*

- **"Riwayat Transaksi"** list with filters: **"Jenis"** (Masuk/Keluar),
  **"Status"** (Terekam/Dibatalkan), gudang, **"Rentang tanggal"**, creator,
  and search by transaction number or reference number. Server-side
  pagination; **"Ekspor Excel"** here needs a date range
  (*"Pilih rentang tanggal terlebih dahulu"*) and produces one row per line.
- Click a row for **"Detail Transaksi"**: header, **"Baris Barang"** with
  each line's **"Saldo Akhir"** (balance after that movement), **"Dibuat
  oleh"**, line and quantity totals, and any void stamp (**"Dibatalkan
  oleh"**, **"Waktu pembatalan"**, **"Alasan"**).
- **Voiding ("Batalkan Transaksi")** — posted transactions are immutable;
  a mistake is corrected by voiding:
  - the reason is mandatory (*"Alasan pembatalan (wajib)"*);
  - voiding reverses the stock effect (a reversed IN can be rejected with
    409 if the goods were already issued and stock would go negative —
    void the newer document first);
  - the document stays in history with status **"Dibatalkan"** and the
    stock card shows the reversal dated at the void time; nothing is
    edited or deleted.

## Stok (Current stock)

*Route `/stock`, menu "Stok". Needs `stock:view`. Page: "Stok Saat Ini".*

Balance per item × warehouse across the whole system. Filter by warehouse
(**"Semua gudang"**), category (**"Semua kategori"**), or search; sort any
column; **"Ekspor Excel"** for the filtered view.

## Stok Minimum (Low stock & out of stock)

*Route `/alerts/low-stock`, menu "Stok Minimum". Needs `stock:view`.
Page: "Stok Minimum & Habis".*

- Definition: an item is **low** when *total stock across all warehouses ≤
  its minimum stock, and its minimum stock is > 0*; **out of stock** when
  total = 0. Items with minimum 0 are never alerted. This is computed live
  — no alert state can drift.
- The list shows current total, the minimum, and **"Kekurangan"** (how much
  you are short: min − total). Status badges: **"Habis"** (zero),
  **"Rendah"** (low), **"Cukup"** (OK — appears when filtering broadly).
- The sidebar/top-bar **badge count** next to "Stok Minimum" equals the
  low+out count, refreshed every 60 seconds and right after you post or
  void a transaction.
- **"Ekspor Excel"** exports this list (FR-EXP-04).

## Barang (Items master)

*Route `/items`, menu "Barang". View: `item:view`; edit: `item:manage`.*

- List: search by SKU/name/barcode, filter **"Status"** (Aktif/Nonaktif)
  and **"Hanya stok minimum"**, columns include **"Total Stok"**.
  **"Ekspor Excel"** honours the current filters.
- **"Tambah Barang"**: **"SKU"** (unique; letters/digits then letters,
  digits, `. - _ /`), name, description, category (only active categories
  can be chosen), **"Satuan"** (free text: pcs, box, kg — no unit
  conversion in v1), **"Stok Minimum"** (per item, total across
  warehouses — not per warehouse), and an optional **"Barcode"**
  (3–64 chars, unique). Note: barcode is just a searchable field — there
  is no scanner integration or label printing in v1.
- **Photo (optional)**: pick an image with **"Pilih Foto"**; it is
  automatically downscaled to JPEG (longest side 1024 px, max ~700 KB)
  before upload, shown as a preview, and saved with the item. The photo
  appears as a thumbnail in the item list and on the detail page;
  replace it or press **"Hapus Foto"** to remove. Supported source
  formats: JPEG/PNG/WebP/GIF. Photos live in the database, so
  **backups include them** automatically.
- Edit: name/description/category/unit/min_stock/barcode. **The SKU cannot
  be changed once the item has any transaction** (*"SKU tidak dapat diubah
  setelah barang punya transaksi."* — the field is locked; create a new
  item instead).
- Deactivate (*"Nonaktifkan"*, confirm *"Barang nonaktif tidak bisa dipilih
  pada transaksi baru. Lanjutkan?"*): hidden from new transactions,
  history untouched. Reactivate anytime.
- Delete is only possible if the item **never appeared in a transaction**
  and holds no stock — otherwise use deactivate.
- Detail page: **"Stok per Gudang"**, the **"Kartu Stok"** tab
  (chronological movements with running **"Saldo saat ini"**, optional
  warehouse and **"Dari tanggal"/"Sampai tanggal"** range, voids shown as
  reversing rows), and **"Pergerakan Terakhir"**. Stock card also exports.

## Kategori (Categories)

*Route `/categories`, menu "Kategori". View: `category:view`; edit: `category:manage`.*

- **"Tambah Kategori"** / **"Ubah Kategori"**: **kode** (unique; pattern
  *"Diawali huruf/angka; hanya huruf, angka, titik, strip, dan
  underscore."*), **nama** (unique), **deskripsi**.
- **The code cannot be changed after creation** — edit only name,
  description, and active status. Wrong code ⇒ create the new one and
  deactivate the old (while no item uses it) or fix it before items use it.
- Deactivating keeps the category on existing items but removes it from the
  picker for new/edited items.
- Delete works only while **no item references it** (*"Data masih dipakai
  sehingga tidak dapat dihapus — nonaktifkan saja."*).

## Gudang (Warehouses)

*Route `/warehouses`, menu "Gudang". View: `warehouse:view`; edit: `warehouse:manage`.*

- Same rules as Kategori plus an **"Alamat"** field; **kode is immutable
  after creation**.
- Deactivated warehouses accept no new Penerimaan/Pengeluaran; their
  existing stock stays visible in "Stok".
- Delete works only if the warehouse has **no transactions and no stock**
  — which in practice means brand-new ones. Otherwise deactivate.
- Warehouse detail (*"Detail Gudang"*) shows *"Stok di gudang ini"*.

## Pengguna (Users)

*Route `/users`, menu "Pengguna". Admin only (`user:manage`).*

- List shows **"Peran"**, active status, **"Login Terakhir"**, and
  **"Wajib ganti sandi"** (forced change pending).
- **"Tambah Pengguna"**: username (free text, 1–50 characters — no
  character rules; leading/trailing spaces are trimmed; unique
  case-insensitively), **"Nama Lengkap"**, optional
  email, role, and an initial password (the new user must change it at
  first login).
- **"Ubah Pengguna"**: name, email, role, active — never the password
  directly; use **"Reset Kata Sandi"** for that: you set a temporary
  password, the user is forced to change it on next login, **all of that
  user's sessions are revoked immediately**.
- Guardrails: you cannot deactivate **your own** account, and the **last
  active Admin** cannot be deactivated or demoted. Users are never
  hard-deleted — history keeps its authors; deactivate instead.

## Peran (Roles)

*Route `/roles`, menu "Peran". Admin only (`role:manage`).
Page: "Peran & Izin".*

- Left: role list (built-ins are tagged **"Sistem"**). Pick a role to see
  the permission matrix (the 16 permissions from the table above, with
  Indonesian-free technical codes and descriptions); tick boxes and press
  **"Simpan Izin"**.
- **The Admin role is immutable**: it always holds every permission and
  cannot be edited (*"Peran Admin selalu memiliki seluruh izin dan tidak
  dapat diubah."*).
- Create custom roles (*"Tambah Peran"*) by cloning/choosing permissions;
  a role can be deleted only when it is not a system role **and no user
  still uses it**.
- Permission changes take effect on the user's next request (permissions
  are read per request, not baked into tokens).

## Log Audit (Audit trail)

*Route `/audit`, menu "Log Audit". Admin only (`audit:view`).*

Who did what and when: logins (success and failure — failures of unknown
users show as **"(anonim)"**), logouts, password changes/resets, token
reuse detections, every create/update/deactivate/delete of users, roles,
items, categories, warehouses, and every posting/void. Columns:
**"Waktu"**, **"Pengguna"**, **"Aksi"**, **"Entitas"**, **"Perubahan"**
(field-level old→new diff). Filter by user, action, entity, and date.
The log cannot be edited or deleted from the application.

## Profil (My profile)

*Top-bar user menu → "Profil", route `/profile`. Page: "Profil Saya".*

Shows your name, username, **"Peran"**, and the flat **"Daftar Izin"**
of your role. The **"Ganti Kata Sandi"** box changes your own password:
current + new + confirmation (*"Ulangi kata sandi baru"* must match).
Changing your password revokes your other sessions.

---

## A daily workflow

1. **Receive:** goods arrive → *Penerimaan*: pick gudang + date, add lines
   (item search), *Simpan Penerimaan*. Keep the supplier's DO number in
   *"No. Referensi"*.
2. **Issue:** a department requests stock → *Pengeluaran*: check
   **"Tersedia"** per line, *Simpan Pengeluaran*. If the server lists a
   short line, adjust the quantity or pick another warehouse.
3. **Check the pulse:** start the day on *Dasbor* — cards, 30-day
   in/out chart, today's documents.
4. **Handle alerts:** the *Stok Minimum* badge is non-zero → open the
   page, sort by *"Kekurangan"*, and pass the list (or *Ekspor Excel*)
   to purchasing. Set a sensible *"Stok Minimum"* on each item in *Barang*
   so the alert is meaningful.
5. **Fix mistakes:** never edit a posted document — *Transaksi* → detail →
   *Batalkan Transaksi* with a clear *"Alasan pembatalan"*, then post the
   corrected one.
6. **Report:** *Ekspor Excel* on Stok, Transaksi, Barang, or Stok Minimum
   — exports honour the on-screen filters and stamp generation time/user
   into the file. Exports are capped at `EXPORT_MAX_ROWS` (default
   100,000); narrow the filter if you hit the cap.

## What v1 deliberately does *not* do (REQUIREMENTS §1.2)

- **No warehouse-to-warehouse transfer document** — move stock as an
  *Pengeluaran* from A and a matching *Penerimaan* into B.
- No stock opname / adjustment documents; no purchase/sales orders; no
  supplier/customer master (names are free text on the document).
- No unit cost / valuation (FIFO/average) and no multi-currency.
- No barcode-scanner hardware integration or label printing (barcode is a
  searchable attribute only), no bulk Excel import of items.
- No email/WhatsApp notifications — alerts are in-app only (the badge and
  the *Stok Minimum* page).

Troubleshooting at the application level (locked account, port conflict,
restores) lives in [docs/operations.md](operations.md). API reference:
[docs/api.md](api.md).
