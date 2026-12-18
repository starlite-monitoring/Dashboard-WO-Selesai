# Cek Status ONU Pelanggan WO Visit

Skrip ini mengecek status ONU (aktif atau tidak) untuk setiap pelanggan WO Visit melalui API Eksternal OLT Inventory. Hasilnya ditulis ke sheet **STATUS_ONU**, lalu Dashboard WO Visit menampilkannya di menu Dashboard, Detail WO Visit, dan Follow Up Mitra.

```
Sheet WO VISIT + SN_PELANGGAN  →  cek_onu.py (komputer kantor)  →  API OLT Inventory
                                          ↓
                               Apps Script (status_onu.gs)  →  sheet STATUS_ONU  →  Dashboard
```

Kunci API hanya disimpan di komputer kantor. Kunci tidak dimasukkan ke dashboard atau GitHub.

## Yang perlu disiapkan

1. **Komputer atau server kantor** yang IP-nya sudah didaftarkan admin API, dengan Python 3.8 atau lebih baru. Tidak perlu memasang paket tambahan.
2. **Kunci API** dari admin OLT Inventory.
3. **Sheet SN_PELANGGAN** di spreadsheet WO VISIT, berisi dua kolom:

   | ID Pelanggan | SN ONU |
   |---|---|
   | 1234567 | HWTC11111111 |

   - ID Pelanggan harus sama dengan kolom ID Pelanggan di sheet WO VISIT.
   - Kalau satu pelanggan punya lebih dari satu SN, pisahkan dengan koma.
   - Kalau nanti sheet WO VISIT sudah punya kolom "SN ONU", skrip otomatis memakai kolom itu.

## Langkah pemasangan

### 1. Pasang Apps Script penerima hasil
1. Buka spreadsheet WO VISIT, lalu pilih **Ekstensi > Apps Script**.
2. Buat file baru, lalu tempel isi `status_onu.gs`.
3. Buka **Setelan proyek > Properti skrip** dan tambahkan:
   - Nama: `ONU_SECRET`
   - Nilai: kata sandi panjang acak buatan Anda sendiri
4. Pilih **Deploy > Deployment baru > Aplikasi web**, dengan pengaturan:
   - Jalankan sebagai: **Saya**
   - Yang memiliki akses: **Siapa saja**
5. Salin **URL Web App** yang muncul.

### 2. Siapkan skrip di komputer kantor
1. Salin folder `cek-onu` ke komputer kantor.
2. Salin `cek_onu_config.contoh.json` menjadi `cek_onu_config.json`, lalu isi:
   - `api_key`: kunci dari admin
   - `apps_script_url`: URL Web App dari langkah 1
   - `apps_script_secret`: kata sandi yang sama dengan `ONU_SECRET`
3. Coba jalankan sekali:
   ```
   python cek_onu.py
   ```
   Kalau berhasil, muncul tulisan `Sheet STATUS_ONU diperbarui: ... baris.`

> Jangan upload `cek_onu_config.json` ke GitHub atau mengirimnya lewat chat, karena berisi kunci API.

### 3. Jadwalkan otomatis setiap 15 menit
- **Windows (Task Scheduler):**
  1. Buat tugas baru dengan pemicu Harian, lalu aktifkan "Ulangi tugas setiap 15 menit".
  2. Aksi: Program `python`, argumen `cek_onu.py`, dan "Mulai di" diisi folder `cek-onu`.
- **Linux (cron):**
  ```
  */15 * * * * cd /path/cek-onu && python3 cek_onu.py >> cek_onu.log 2>&1
  ```

## Pelanggan yang dicek
Secara bawaan, skrip mengecek pelanggan dengan **WO OPEN** dan pelanggan dengan WO yang dibuat dalam **7 hari terakhir**. Pengaturannya ada di `cek_onu_config.json`:
- `hari_terakhir`: jumlah hari ke belakang.
- `cek_semua_wo: true`: cek semua pelanggan di sheet WO VISIT. Bisa makan waktu lama, karena batas API 1.500 SN per menit.

## Arti status di dashboard

| Status | Arti |
|---|---|
| Aktif | ONU online |
| Tidak aktif | ONU offline |
| Tidak aktif (PON loss) | ONU offline dan PON terdeteksi loss atau kemungkinan loss |
| Data belum terbaru | Data dari OLT sudah lewat batas kesegaran, sehingga tidak dipakai untuk menyimpulkan kondisi saat ini |
| SN tidak ditemukan | SN tidak terdaftar di OLT Inventory |
| SN belum tercatat | Pelanggan belum ada di sheet SN_PELANGGAN |
| Belum dicek | Pelanggan belum ada di sheet STATUS_ONU |

## Jika terjadi masalah
- **API menolak (401/403):** kunci salah atau kedaluwarsa, atau IP komputer belum didaftarkan admin.
- **Apps Script menolak: secret tidak cocok:** samakan `apps_script_secret` dengan `ONU_SECRET`.
- **Sheet SN_PELANGGAN tidak bisa dibaca:** pastikan nama sheet tepat `SN_PELANGGAN` dan spreadsheet bisa dibuka oleh siapa saja yang memiliki link, sama seperti sheet WO VISIT.
- **Status ONU tidak muncul di dashboard:** pastikan sheet STATUS_ONU sudah terisi. Dashboard membacanya ulang setiap 5 menit.
