# 🧠 Sistem Pakar Kerusakan Komponen PC — Tugas SBP Kelompok

> Mata kuliah Sistem Berbasis Pengetahuan · Kelas Selasa Luring
> **Status: SELESAI ✅** — arsip full dari v2 sampai v9 + laporan + panduan tim.

![Python](https://img.shields.io/badge/Python-3-3776AB?style=for-the-badge&logo=python&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-DB-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![Colab](https://img.shields.io/badge/Colab-Ready-F9AB00?style=for-the-badge&logo=googlecolab&logoColor=white)
![Status](https://img.shields.io/badge/Tugas-SELESAI-success?style=for-the-badge)

---

## ✨ Tentang

Sistem pakar untuk **mengidentifikasi kerusakan komponen pada PC** memakai **Forward Chaining + Certainty Factor (CF)**. User memilih gejala yang dialami, sistem mencocokkan dengan rule, lalu memberi skor keyakinan persen untuk tiap kemungkinan kerusakan. Basis pengetahuan **read-only** dan mengacu ke paper yang bisa dilacak (bukan karangan). Semua data dummy, silakan pakai. 🤝

## 👥 Kelompok

Tugas kelompok SBP — S1 Teknik Informatika, UNINDRA:

| Nama | NIM |
|---|---|
| Rizki Fadhilah | 202343500303 |
| Daniel Christian | 202343500319 |
| Muhammad Daffa Ramadhan | 202343500321 |
| Rizky Sulaiman F. Hantono | 202343500325 |
| Dinovan Ramadhani | 202343500327 |

## 🗂️ Isi repo

```text
├── 01-Materi-Kuliah/        # PPT P5, modul Forward Chaining, catatan, latihan
├── 02-Tugas/                # Tugas individu + kelompok (docx, pdf)
├── 03-UTS/                  # Soal + jawaban UTS (duplikat dipisah ke Duplikat-Identik/)
├── 04-Laporan-Sistem-Pakar/ # Laporan v4, v5, v6, v8 (docx+pdf)
├── 05-Kode-Sistem-Pakar/    # v2 → v9; folder v9 = bundle lengkap (py + ipynb + pdf + docx + panduan + bat + zip)
├── 06-Media/                # Screenshot WhatsApp + logo UNINDRA
├── sbp/                     # Arsip UTS + latihan
└── README.md                # kamu sedang membacanya 😎
```

### Versi program

| Versi | Baris kode | Isi paket | Catatan |
|---|---|---|---|
| v2 | 1093 | py + ipynb | Prototype awal (SQLite sudah dipakai) |
| v3 | 1554 | py + ipynb | Iterasi pengembangan |
| v4 | 1004 | py + ipynb | + laporan PDF |
| v5 | 1084 | py + ipynb | + laporan PDF |
| v6 | 1089 | py + ipynb + paket zip | + laporan PDF |
| v8 | 1748 | py + ipynb + paket zip + `.bat` | **Lompatan besar:** CRUD customer, KB read-only + hash SHA-256, validasi UX |
| v9 | 1801 | py + ipynb + paket zip + `.bat` | **Terbaru:** mode tabel `tabulate` otomatis, helper CRUD, docs disederhanakan |

> Angka dan logika v9 identik dengan v8 (7/7 kasus uji sama). v9 hanya menambah tampilan + kerapian kode.

## 🚀 Cara pakai (pilih satu)

**Windows paling gampang:**
```bat
REM klik 2x file ini di folder v9:
05-Kode-Sistem-Pakar\v9\Jalankan-Sistem-Pakar.bat
```

**Terminal (semua OS):**
```bash
cd 05-Kode-Sistem-Pakar/v9
python sistem_pakar_pc_v9.py            # mode interaktif
python sistem_pakar_pc_v9.py --help    # semua argumen
python sistem_pakar_pc_v9.py --diagnosa "G05=5,G12=5,G16=5,G17=5,G25=5" --simpan
```

**Google Colab:** unggah `sistem_pakar_pc_v9.ipynb` ke Drive → Run all → database tersimpan otomatis di Drive.

## 🧮 Metode singkat

1. **Forward Chaining:** fakta gejala user dicocokkan ke 6 rule IF-THEN (R1–R6 → K01–K06).
2. **Certainty Factor:** tiap diagnosis dapat skor angka.

```text
CF gejala  = CF pakar × CF user
CF gabungan = CF lama + CF baru × (1 − CF lama)
```

**Contoh konkret (K02, semua keyakinan 1):** G05 → 0,7000 · G12 → 0,9700 · G16 → 0,9940 · G17 → 0,9976 · G25 → **0,9995 = 99,95% (Sangat yakin)**.

Basis pengetahuan: **20 gejala · 6 diagnosis (+K00) · 6 rule · 21 bobot CF**, skala keyakinan 0–5. Kasus iris G01 (Monitor vs VGA) diselesaikan lewat peringkat CF: K01 92,80% > K04 88,40%.

## 🗄️ Database

File `pakar_pc_v9.db` (SQLite, dibuat otomatis). 8 tabel: `meta, gejala, diagnosis, rule, rule_gejala, bobot_cf` (terkunci) + `customer` (CRUD penuh: tambah/lihat/cari/ubah/hapus/ekspor CSV) + `riwayat` (tertaut `customer_kode`, aman dari hapus data).

## 📚 Paper acuan

- **Utama:** Alfarizi, G. A. (2026). Implementasi Pendekatan Certainty Factor Untuk Diagnosa Kerusakan Komputer Berbasis Web. *SNISIS, 11*(1), 184–200.
- **Pembanding (8):** Kalyzta & Syafrullah (2023) · Saputra dkk. (2022) · Guftamal dkk. (2022) · Aldisa (2022) · Solecha dkk. (2021) · Sianturi (2019) · Simare-Mare (JIKOM) · kajian RIGGS. Daftar lengkap + tautan: laporan bab 10.

## 📖 Buat anggota tim yang mau presentasi

Baca **`05-Kode-Sistem-Pakar/v9/Panduan Tim v9 - Cara Baca dan Jawab Dosen.pdf`**: cara baca output, cara jawab soal database/metode/paper, 8 simulasi tanya-jawab dosen, checklist demo.

## ✅ Checklist kelar

- [x] Program v2 → v9 jalan (interaktif + CLI + Colab)
- [x] CRUD data klien + riwayat diagnosa
- [x] Perhitungan CF terverifikasi angka (7 kasus uji)
- [x] Paper acuan dicantumkan dan bisa dilacak
- [x] Laporan + panduan tim (docx + pdf)
- [x] Repo ini dipush full sebagai bukti tugas selesai

---

<p align="center">Dibuat dengan ☕ dan revisi berkali-kali.<br/>SBP — <i>tugas selesai, ilmu nempel.</i> 🚀</p>
