"""
Sistem Pakar Identifikasi Kerusakan Komponen PC (v9)
Tabel    : Otomatis memakai `tabulate` bila terpasang, jika tidak memakai perender bawaan
Metode   : Forward Chaining + Certainty Factor
Acuan    : Alfarizi (2026) & Referensi Jurnal Daring (Basis Pengetahuan Read-Only)
CRUD     : Data Customer (SQLite) + Riwayat Diagnosa Tertaut
Platform : Lintas OS (Windows, macOS, Linux) | Interaktif & Argumen CLI
Institusi: Universitas Indraprasta PGRI (UNINDRA) - S1 Teknik Informatika
Kelompok :
  1. Rizki Fadhilah (202343500303)
  2. Daniel Christian (202343500319)
  3. Muhammad Daffa Ramadhan (202343500321)
  4. Rizky Sulaiman Fadillah Hantono (202343500325)
  5. Dinovan Ramadhani (202343500327)
"""
# %% impor
import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import sys
import textwrap
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pakar_pc_v9.db")
LEBAR = 80
VERSI = "9.0"

# %% skala_dan_data
SKALA_CF = {
    "Tidak yakin": 0.0,
    "Kurang yakin": 0.2,
    "Cukup yakin": 0.4,
    "Yakin": 0.6,
    "Sangat yakin": 0.8,
    "Pasti": 1.0,
}

LEVEL = {"0": 0.0, "1": 0.2, "2": 0.4, "3": 0.6, "4": 0.8, "5": 1.0}
KODE_LEVEL = {v: k for k, v in LEVEL.items()}
NAMA_LEVEL = {v: k for k, v in SKALA_CF.items()}

SUMBER_UTAMA = "Alfarizi (2026), SNISIS Vol. 11 No. 1, hal. 184-200, Univ. Pamulang"
INSTITUSI = "Universitas Indraprasta PGRI (UNINDRA) - S1 Teknik Informatika"
ANGGOTA_KELOMPOK = [
    ("1", "Rizki Fadhilah", "202343500303"),
    ("2", "Daniel Christian", "202343500319"),
    ("3", "Muhammad Daffa Ramadhan", "202343500321"),
    ("4", "Rizky Sulaiman Fadillah Hantono", "202343500325"),
    ("5", "Dinovan Ramadhani", "202343500327"),
]

GEJALA = [
    ("G01", "Komputer menyala namun layar monitor tidak menampilkan gambar", SUMBER_UTAMA),
    ("G02", "Tampilan monitor menunjukkan garis horizontal atau vertikal", SUMBER_UTAMA),
    ("G03", "Layar tidak menampilkan menu BIOS", SUMBER_UTAMA),
    ("G05", "Sistem mengeluarkan bunyi peringatan (beep) dari BIOS", SUMBER_UTAMA),
    ("G06", "Terdengar suara tidak normal dari harddisk", SUMBER_UTAMA),
    ("G07", "Aplikasi sering berhenti atau gagal berjalan", SUMBER_UTAMA),
    ("G08", "Pemeriksaan disk (chkdsk) selalu berjalan saat komputer dinyalakan", SUMBER_UTAMA),
    ("G09", "Muncul pesan kesalahan pada aplikasi berbasis grafis", SUMBER_UTAMA),
    ("G11", "Sistem restart secara tiba-tiba", SUMBER_UTAMA),
    ("G12", "Muncul layar biru (Blue Screen of Death)", SUMBER_UTAMA),
    ("G13", "Terjadi kesalahan saat proses booting OS dari harddisk", SUMBER_UTAMA),
    ("G14", "Sebagian atau seluruh perangkat komputer tidak menyala", SUMBER_UTAMA),
    ("G15", "Komputer sering mati mendadak", SUMBER_UTAMA),
    ("G16", "Muncul peringatan kekurangan memori", SUMBER_UTAMA),
    ("G17", "Kinerja aplikasi berjalan lambat", SUMBER_UTAMA),
    ("G18", "Performa grafis tidak optimal", SUMBER_UTAMA),
    ("G24", "Tampilan layar terganggu atau gambar acak (artefak)", SUMBER_UTAMA),
    ("G25", "Terdengar bunyi beep panjang saat proses booting", SUMBER_UTAMA),
    ("G29", "Sistem restart sebelum masuk ke sistem operasi", SUMBER_UTAMA),
    ("G52", "Tampilan grafis pecah atau terdistorsi", SUMBER_UTAMA),
]

DIAGNOSIS = [
    ("K01", "Kerusakan Monitor",
     "Cek kabel VGA/HDMI/DP, uji monitor di PC lain, cek lampu indikator daya monitor",
     "Ganti kabel display, periksa modul daya/panel monitor, atau ganti unit monitor.",
     "Gunakan stabilizer/UPS, hindari benturan fisik, bersihkan ventilasi monitor berkala.",
     SUMBER_UTAMA),
    ("K02", "Kerusakan Memori (RAM)",
     "Jalankan MemTest86 / Windows Memory Diagnostic, uji keping RAM satu per satu",
     "Lepas-pasang ulang RAM, bersihkan pin kontak, uji tiap slot, ganti modul RAM rusak.",
     "Pasang RAM hingga klip terkunci sempurna, bersihkan debu slot berkala.",
     SUMBER_UTAMA),
    ("K03", "Kerusakan Harddisk / Media Penyimpanan",
     "Cek S.M.A.R.T. dengan CrystalDiskInfo, periksa kabel SATA/NVMe dan deteksi BIOS",
     "Backup data segera, cek bad sector, ganti harddisk/SSD yang bermasalah.",
     "Backup data rutin, hindari mati mendadak dan guncangan fisik saat beroperasi.",
     SUMBER_UTAMA),
    ("K04", "Kerusakan VGA / Kartu Grafis",
     "Uji VGA di PC lain, cek konektor PCIe & daya eksternal, pantau suhu GPU",
     "Instal ulang driver resmi, bersihkan kipas/heatsink VGA, ganti thermal paste atau unit VGA.",
     "Jaga sirkulasi udara casing, bersihkan debu kipas berkala, gunakan driver resmi.",
     SUMBER_UTAMA),
    ("K05", "Kerusakan Motherboard / Sistem Utama",
     "Reset CMOS, cek kapasitor/jalur PCB, uji konfigurasi minimal (CPU + 1 RAM + PSU normal)",
     "Reset/update BIOS, servis jalur daya atau chipset motherboard, atau ganti motherboard.",
     "Gunakan PSU stabil (80 Plus) dan UPS, jangan bongkar-pasang saat listrik tersambung.",
     SUMBER_UTAMA),
    ("K06", "Kerusakan Power Supply (PSU)",
     "Cek kabel power & stop kontak, uji tegangan dengan PSU tester atau coba PSU lain",
     "Periksa/ganti kabel power, uji dengan PSU normal, ganti unit PSU sesuai kebutuhan daya.",
     "Gunakan PSU bersertifikasi 80 Plus sesuai beban komponen dan pasang stabilizer/UPS.",
     SUMBER_UTAMA),
]

RULES = [
    ("R1", "K01", ["G01", "G02", "G03"], SUMBER_UTAMA),
    ("R2", "K02", ["G05", "G12", "G16", "G17", "G25"], SUMBER_UTAMA),
    ("R3", "K03", ["G06", "G07", "G08", "G13"], SUMBER_UTAMA),
    ("R4", "K04", ["G01", "G09", "G18", "G24", "G52"], SUMBER_UTAMA),
    ("R5", "K05", ["G11", "G29"], SUMBER_UTAMA),
    ("R6", "K06", ["G14", "G15"], SUMBER_UTAMA),
]

BOBOT = {
    "K01": {"G01": 0.8, "G02": 0.8, "G03": 0.7},
    "K02": {"G05": 0.7, "G12": 0.9, "G16": 0.8, "G17": 0.6, "G25": 0.8},
    "K03": {"G06": 0.8, "G07": 0.6, "G08": 0.8, "G13": 0.8},
    "K04": {"G01": 0.8, "G09": 0.7, "G18": 0.7, "G24": 0.8, "G52": 0.8},
    "K05": {"G11": 0.7, "G29": 0.7},
    "K06": {"G14": 0.9, "G15": 0.8},
}

DATA_PERBANDINGAN = [
    ("Alfarizi (2026)", "Certainty Factor", "Web",
     "Acuan utama v9 (K01-K06); uji kasus RAM 99.41% & PSU 100%"),
    ("Kalyzta & Syafrullah (2023)", "Certainty Factor (MB-MD)", "Web (Lab ICT)",
     "Blackbox 100%, akurasi 100% (10 sampel); Monitor 98.80%, RAM 99.93%, CPU 97.60%"),
    ("Saputra et al. (2022)", "Forward Chaining + CF", "Website",
     "Hibrida aturan Forward Chaining & CF untuk BSOD, visual, dan performa grafis"),
    ("Guftamal et al. (2022)", "Forward Chaining + CF", "Desktop",
     "Sistem bantu teknisi untuk diagnosa hardware PC milik customer"),
    ("Aldisa (2022)", "Certainty Factor", "Android",
     "Deteksi kerusakan perangkat keras komputer laboratorium berbasis mobile"),
    ("Solecha et al. (2021)", "Forward Chaining murni", "Web",
     "Alur aturan IF-THEN transparan tanpa peringkat kepastian numerik"),
    ("Sianturi (2019)", "Certainty Factor", "Aplikasi PC",
     "Pemetaan persentase keyakinan dan skala kepastian pengguna hingga 1.0"),
    ("Simare-Mare (JIKOM)", "Certainty Factor (Net Belief)", "Aplikasi PC",
     "Pemisahan nilai MB dan MD berdasarkan formulasi Shortliffe & Buchanan"),
    ("Kajian RIGGS (IlmuData)", "Komparasi FC, CF, Fuzzy", "Literatur",
     "FC unggul di alur fakta->kesimpulan; CF unggul memberi tingkat kepastian"),
]

REFERENSI_PAPER = [
    ("1", "Alfarizi, G. A. (2026). Implementasi Pendekatan Certainty Factor Untuk Diagnosa Kerusakan Komputer Berbasis Web. SNISIS, 11(1), 184-200. https://openjournal.unpam.ac.id/index.php/SNISIS/article/view/60055"),
    ("2", "Kalyzta, J., & Syafrullah, M. (2023). Sistem Pakar Diagnosa Kerusakan Komputer Dengan Algoritma Certainty Factor Pada Lab ICT Budi Luhur. SKANIKA, 6(1), 12-21. https://jom.fti.budiluhur.ac.id/index.php/SKANIKA/article/view/2996"),
    ("3", "Saputra, O., Fitri, I., & Handayani, E. T. E. (2022). Sistem Pakar Diagnosa Kerusakan Hardware Komputer Menggunakan Metode Forward Chaining dan Certainty Factor Berbasis Website. Jurnal JTIK, 6(2), 234-242. DOI: 10.35870/jtik.v6i2.416"),
    ("4", "Guftamal, M. H., Astuti, I. F., & Islamiyah (2022). Rancang Bangun Sistem Pakar Diagnosis Kerusakan Hardware Komputer Dengan Metode Forward Chaining Dan Certainty Factor Berbasis Desktop. JURTI, Univ. Mulawarman. https://e-journals.unmul.ac.id/index.php/INF/article/view/9455"),
    ("5", "Aldisa, R. T. (2022). Penggunaan Metode Certainty Factor Pada Sistem Pakar Deteksi Kerusakan Perangkat Keras (Hardware) Komputer di Laboratorium Berbasis Android. JOSH, 3(3), 314-323. DOI: 10.47065/josh.v3i3.1528"),
    ("6", "Solecha, K., Jefi, Hendri, H., Badri, E., & Haidir, A. (2021). Sistem Pakar Untuk Mendeteksi Kerusakan Komputer Dengan Metode Forward Chaining. Jurnal Infortech, 3(2), 164-170. DOI: 10.31294/infortech.v3i2.11801"),
    ("7", "Sianturi, F. A. (2019). Implementasi Metode Certainty Factor untuk Diagnosa Kerusakan Komputer. MEANS, 4(2), 176-184. DOI: 10.54367/means.v4i2.569"),
    ("8", "Simare-Mare, Y. Sistem Pakar Untuk Mendiagnosa Kerusakan Personal Computer (PC) Menggunakan Metode Certainty Factor. JIKOM, SISFOKOMTEK. https://ejournal.sisfokomtek.org/index.php/jikom/article/download/167/138"),
    ("9", "Jurnal RIGGS (IlmuData). Perbandingan Metode Forward Chaining, Certainty Factor, dan Fuzzy pada Sistem Pakar. https://journal.ilmudata.co.id/index.php/RIGGS/article/download/6072/4448"),
]

CUSTOMER_AWAL = [
    ("C01", "Andi Pratama", "081234567801", "andi.pratama@email.com", "Depok",
     "PC Rakitan Core i5-12400 / 16GB DDR4 / GTX 1660", "Keluhan awal BSOD saat multitasking"),
    ("C02", "Siti Rahmawati", "081398765402", "siti.rahma@email.com", "Jakarta Selatan",
     "PC Kantor Core i3-10100 / 8GB / HDD 1TB", "Booting lambat dan disk check berulang"),
    ("C03", "Budi Santoso", "085611223303", "budi.santoso@email.com", "Bogor",
     "PC Desain Ryzen 5 5600 / 16GB / RTX 3060", "Sering mati mendadak saat render"),
]


def urut_alami(kode):
    m = re.match(r"([A-Za-z]*)(\d+)", str(kode))
    return (m.group(1), int(m.group(2))) if m else (str(kode), 0)


def hitung_hash_kb():
    muatan = json.dumps(
        {"versi": VERSI, "gejala": GEJALA, "diagnosis": DIAGNOSIS, "rules": RULES, "bobot": BOBOT},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(muatan.encode("utf-8")).hexdigest()

# %% database
SKEMA = """
CREATE TABLE IF NOT EXISTS meta(
    kunci TEXT PRIMARY KEY,
    nilai TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gejala(
    kode TEXT PRIMARY KEY,
    nama TEXT NOT NULL,
    kategori TEXT NOT NULL DEFAULT 'Skala CF (0-5)',
    sumber_paper TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS diagnosis(
    kode TEXT PRIMARY KEY,
    nama TEXT NOT NULL,
    pengujian TEXT DEFAULT '',
    solusi TEXT DEFAULT '',
    pencegahan TEXT DEFAULT '',
    sumber_paper TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rule(
    kode TEXT PRIMARY KEY,
    diagnosis_kode TEXT NOT NULL
        REFERENCES diagnosis(kode) ON DELETE CASCADE ON UPDATE CASCADE,
    sumber_paper TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rule_gejala(
    rule_kode TEXT NOT NULL
        REFERENCES rule(kode) ON DELETE CASCADE ON UPDATE CASCADE,
    gejala_kode TEXT NOT NULL
        REFERENCES gejala(kode) ON DELETE CASCADE ON UPDATE CASCADE,
    PRIMARY KEY(rule_kode, gejala_kode)
);
CREATE TABLE IF NOT EXISTS bobot_cf(
    diagnosis_kode TEXT NOT NULL
        REFERENCES diagnosis(kode) ON DELETE CASCADE ON UPDATE CASCADE,
    gejala_kode TEXT NOT NULL
        REFERENCES gejala(kode) ON DELETE CASCADE ON UPDATE CASCADE,
    cf REAL NOT NULL CHECK(cf >= 0 AND cf <= 1),
    sumber_paper TEXT NOT NULL,
    PRIMARY KEY(diagnosis_kode, gejala_kode)
);
CREATE TABLE IF NOT EXISTS customer(
    kode TEXT PRIMARY KEY,
    nama TEXT NOT NULL,
    telepon TEXT NOT NULL,
    email TEXT DEFAULT '',
    alamat TEXT DEFAULT '',
    perangkat TEXT NOT NULL,
    catatan TEXT DEFAULT '',
    dibuat_pada TEXT NOT NULL,
    diperbarui_pada TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS riwayat(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    waktu TEXT NOT NULL,
    customer_kode TEXT
        REFERENCES customer(kode) ON DELETE SET NULL ON UPDATE CASCADE,
    nama_customer TEXT NOT NULL DEFAULT '',
    perangkat TEXT NOT NULL DEFAULT '',
    input TEXT NOT NULL,
    diagnosis_utama TEXT,
    cf_utama REAL,
    laporan TEXT
);
"""


TABEL_KB_ALLOWED = ("rule_gejala", "rule", "bobot_cf", "diagnosis", "gejala")
TABEL_HITUNG_ALLOWED = ("gejala", "diagnosis", "rule", "bobot_cf", "customer", "riwayat")


def validasi_kode_customer(teks, db=None):
    t = str(teks).strip().upper()
    if not re.fullmatch(r"(?:C)?0*[1-9]\d*", t):
        return "Format kode customer harus C diikuti angka (contoh: C04 atau 4)."
    kode = normal_kode(t, "C", 2)
    if db is not None and db.ambil_customer(kode) is not None:
        return f"Kode customer {kode} sudah terdaftar. Gunakan kode lain."
    return None


def waktu_kini():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def normal_kode(teks, prefix, pad):
    t = str(teks).strip().upper()
    if t.isdigit():
        return f"{prefix}{int(t):0{pad}d}"
    m = re.fullmatch(prefix + r"0*(\d+)", t)
    return f"{prefix}{int(m.group(1)):0{pad}d}" if m else t


class Database:
    def __init__(self, path=None):
        self.path = DB_PATH if path is None else path
        self.con = sqlite3.connect(self.path)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.executescript(SKEMA)
        self._sinkron_pengetahuan_readonly()
        self._seed_customer_awal()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False

    def close(self):
        if self.con is not None:
            self.con.close()
            self.con = None

    def q(self, sql, args=()):
        return self.con.execute(sql, args).fetchall()

    def x(self, sql, args=()):
        with self.con:
            return self.con.execute(sql, args)

    def _kb_sesuai(self, hash_target):
        meta = {r["kunci"]: r["nilai"] for r in self.q("SELECT kunci, nilai FROM meta")}
        if meta.get("kb_hash") != hash_target or meta.get("kb_version") != VERSI:
            return False
        cek_jumlah = {
            "gejala": len(GEJALA),
            "diagnosis": len(DIAGNOSIS),
            "rule": len(RULES),
            "rule_gejala": sum(len(gl) for _, _, gl, _ in RULES),
            "bobot_cf": sum(len(gd) for gd in BOBOT.values()),
        }
        for tabel_nama, target in cek_jumlah.items():
            if self.q(f"SELECT COUNT(*) AS n FROM {tabel_nama}")[0]["n"] != target:
                return False
        return True

    def _sinkron_pengetahuan_readonly(self):
        hash_target = hitung_hash_kb()
        if self._kb_sesuai(hash_target):
            return
        with self.con:
            for t in TABEL_KB_ALLOWED:
                self.con.execute(f"DELETE FROM {t}")
            self.con.executemany(
                "INSERT INTO gejala VALUES(?,?,?,?)",
                [(k, n, "Skala CF (0-5)", s) for k, n, s in GEJALA],
            )
            self.con.executemany(
                "INSERT INTO diagnosis VALUES(?,?,?,?,?,?)", DIAGNOSIS
            )
            self.con.executemany(
                "INSERT INTO rule VALUES(?,?,?)",
                [(r, d, s) for r, d, _, s in RULES],
            )
            self.con.executemany(
                "INSERT INTO rule_gejala VALUES(?,?)",
                [(r, g) for r, _, gl, _ in RULES for g in gl],
            )
            self.con.executemany(
                "INSERT INTO bobot_cf VALUES(?,?,?,?)",
                [
                    (d, g, cf, SUMBER_UTAMA)
                    for d, gd in BOBOT.items()
                    for g, cf in gd.items()
                ],
            )
            self.con.execute(
                "INSERT OR REPLACE INTO meta(kunci, nilai) VALUES('kb_version', ?)",
                (VERSI,),
            )
            self.con.execute(
                "INSERT OR REPLACE INTO meta(kunci, nilai) VALUES('kb_hash', ?)",
                (hash_target,),
            )

    def _seed_customer_awal(self):
        cek = self.q("SELECT nilai FROM meta WHERE kunci='customer_seeded'")
        if cek:
            return
        sekarang = waktu_kini()
        with self.con:
            if self.q("SELECT COUNT(*) AS n FROM customer")[0]["n"] == 0:
                self.con.executemany(
                    "INSERT INTO customer VALUES(?,?,?,?,?,?,?,?,?)",
                    [
                        (k, nm, tel, em, al, pr, cat, sekarang, sekarang)
                        for k, nm, tel, em, al, pr, cat in CUSTOMER_AWAL
                    ],
                )
            self.con.execute(
                "INSERT OR REPLACE INTO meta(kunci, nilai) VALUES('customer_seeded', '1')"
            )

    def hitung_tabel(self, nama_tabel):
        if nama_tabel not in TABEL_HITUNG_ALLOWED:
            raise ValueError(f"Tabel tidak dikenal: {nama_tabel}")
        return self.q(f"SELECT COUNT(*) AS n FROM {nama_tabel}")[0]["n"]

    def jumlah_riwayat_customer(self, kode):
        k = normal_kode(kode, "C", 2)
        return self.q("SELECT COUNT(*) AS n FROM riwayat WHERE customer_kode=?", (k,))[0]["n"]

    def kode_customer_berikut(self):
        nomor = [urut_alami(r["kode"])[1] for r in self.q("SELECT kode FROM customer")]
        return normal_kode(str(max(nomor, default=0) + 1), "C", 2)

    def daftar_customer(self, kata_kunci=""):
        if kata_kunci.strip():
            like = f"%{kata_kunci.strip()}%"
            rows = self.q(
                "SELECT * FROM customer "
                "WHERE kode LIKE ? OR nama LIKE ? OR telepon LIKE ? OR email LIKE ? OR perangkat LIKE ? OR alamat LIKE ? OR catatan LIKE ?",
                (like, like, like, like, like, like, like),
            )
        else:
            rows = self.q("SELECT * FROM customer")
        return sorted((dict(r) for r in rows), key=lambda r: urut_alami(r["kode"]))

    def ambil_customer(self, kode):
        k = normal_kode(kode, "C", 2)
        rows = self.q("SELECT * FROM customer WHERE kode=?", (k,))
        return dict(rows[0]) if rows else None

    def tambah_customer(self, nama, telepon, perangkat, email="", alamat="", catatan="", kode=None):
        if kode is not None:
            err_k = validasi_kode_customer(kode)
            if err_k:
                raise ValueError(err_k)
            k = normal_kode(kode, "C", 2)
        else:
            k = self.kode_customer_berikut()
        sekarang = waktu_kini()
        self.x(
            "INSERT INTO customer(kode, nama, telepon, email, alamat, perangkat, catatan, dibuat_pada, diperbarui_pada) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (k, nama.strip(), telepon.strip(), email.strip(), alamat.strip(),
             perangkat.strip(), catatan.strip(), sekarang, sekarang),
        )
        return self.ambil_customer(k)

    def ubah_customer(self, kode, nama, telepon, perangkat, email="", alamat="", catatan=""):
        k = normal_kode(kode, "C", 2)
        sekarang = waktu_kini()
        cur = self.x(
            "UPDATE customer SET nama=?, telepon=?, email=?, alamat=?, perangkat=?, catatan=?, diperbarui_pada=? "
            "WHERE kode=?",
            (nama.strip(), telepon.strip(), email.strip(), alamat.strip(),
             perangkat.strip(), catatan.strip(), sekarang, k),
        )
        return cur.rowcount > 0

    def hapus_customer(self, kode):
        k = normal_kode(kode, "C", 2)
        cur = self.x("DELETE FROM customer WHERE kode=?", (k,))
        return cur.rowcount > 0


# %% inferensi
def gabung_cf(cf_lama, cf_baru):
    return cf_lama + cf_baru * (1 - cf_lama)


def inferensi(db, fakta):
    fakta = {k: v for k, v in fakta.items() if v > 0}
    semua_rule = sorted(
        db.q("SELECT kode, diagnosis_kode FROM rule"),
        key=lambda r: urut_alami(r["kode"]),
    )
    gejala_per_rule = {}
    for rg in db.q("SELECT rule_kode, gejala_kode FROM rule_gejala"):
        gejala_per_rule.setdefault(rg["rule_kode"], []).append(rg["gejala_kode"])

    bobot_per_diag = {}
    for b in db.q("SELECT diagnosis_kode, gejala_kode, cf FROM bobot_cf"):
        bobot_per_diag.setdefault(b["diagnosis_kode"], []).append((b["gejala_kode"], b["cf"]))

    hasil_rule = []
    gejala_rule_per_diag = {}
    rule_penuh_diag = set()

    for r in semua_rule:
        gl = sorted(gejala_per_rule.get(r["kode"], ()), key=urut_alami)
        if not gl:
            continue
        gejala_rule_per_diag.setdefault(r["diagnosis_kode"], set()).update(gl)
        cocok = [g for g in gl if g in fakta]
        if not cocok:
            continue
        penuh = len(cocok) == len(gl)
        if penuh:
            rule_penuh_diag.add(r["diagnosis_kode"])
        hasil_rule.append({
            "rule": r["kode"], "diagnosis": r["diagnosis_kode"], "gejala": gl,
            "cocok": len(cocok), "total": len(gl), "penuh": penuh,
            "persen": round(len(cocok) / len(gl) * 100),
        })

    hasil = []
    for d in db.q("SELECT kode, nama, pengujian, solusi, pencegahan FROM diagnosis"):
        gejala_valid = gejala_rule_per_diag.get(d["kode"])
        if not gejala_valid:
            continue
        bobot = sorted(bobot_per_diag.get(d["kode"], ()), key=lambda x: urut_alami(x[0]))
        langkah, cf = [], 0.0
        for g, cf_pakar in bobot:
            if g not in fakta or g not in gejala_valid:
                continue
            cf_gejala = cf_pakar * fakta[g]
            sebelum = cf if langkah else None
            cf = gabung_cf(cf, cf_gejala) if langkah else cf_gejala
            langkah.append({
                "gejala": g, "cf_pakar": cf_pakar, "cf_user": fakta[g],
                "cf_gejala": cf_gejala, "sebelum": sebelum, "gabungan": cf,
            })
        if not langkah:
            continue
        hasil.append({
            "kode": d["kode"], "nama": d["nama"], "pengujian": d["pengujian"],
            "solusi": d["solusi"], "pencegahan": d["pencegahan"],
            "cf": cf, "persen": cf * 100, "cocok": len(langkah), "langkah": langkah,
            "rule_penuh": d["kode"] in rule_penuh_diag,
        })
    hasil.sort(key=lambda h: (round(h["cf"], 6), h["cocok"]), reverse=True)
    return hasil_rule, hasil


def buat_laporan(db, fakta, hasil_rule, hasil, customer=None):
    nama_g = {g["kode"]: g["nama"] for g in db.q("SELECT kode, nama FROM gejala")}
    L = []
    if customer:
        L += [
            "DATA CUSTOMER",
            f"  Kode      : {customer.get('kode') or '-'}",
            f"  Nama      : {customer.get('nama') or '-'}",
            f"  Telepon   : {customer.get('telepon') or '-'}",
            f"  Perangkat : {customer.get('perangkat') or '-'}",
            "",
        ]
    L.append("GEJALA YANG DIPILIH")
    for k in sorted(fakta, key=urut_alami):
        if fakta[k] > 0:
            L.append(f"  {k} ({NAMA_LEVEL.get(fakta[k], fakta[k])}) - {nama_g.get(k, '')}")

    L += ["", "PENCOCOKAN RULE (READ-ONLY BERBASIS PAPER)"]
    if not hasil_rule:
        L.append("  Tidak ada rule yang cocok.")
    for r in hasil_rule:
        status = "Terpenuhi penuh" if r["penuh"] else f"Sebagian ({r['persen']}%)"
        L.append(
            f"  {r['rule']:<4} -> {r['diagnosis']} | {', '.join(r['gejala'])} | "
            f"{r['cocok']} dari {r['total']} | {status}"
        )

    L += ["", "PERHITUNGAN CF"]
    for h in hasil:
        L.append(f"  {h['kode']} - {h['nama']}")
        for s in h["langkah"]:
            L.append(f"    {s['gejala']}: {s['cf_pakar']:.2f} x {s['cf_user']:.2f} = {s['cf_gejala']:.3f}")
            if s["sebelum"] is not None:
                L.append(
                    f"      gabungan: {s['sebelum']:.3f} + {s['cf_gejala']:.3f} x "
                    f"(1 - {s['sebelum']:.3f}) = {s['gabungan']:.3f}"
                )
        L.append(f"    CF akhir = {h['cf']:.4f} ({h['persen']:.2f}%)")

    L.append("")
    if not hasil:
        L += [
            "HASIL DIAGNOSIS (K00)",
            "  Tidak ada kerusakan komponen yang terdeteksi dari gejala yang dipilih.",
            f"  Acuan Basis Pengetahuan: {SUMBER_UTAMA}",
            "",
            f"TIM PENGEMBANG ({INSTITUSI})",
            *[f"  {no}. {nama} ({npm})" for no, nama, npm in ANGGOTA_KELOMPOK],
        ]
        return "\n".join(L)

    u = hasil[0]
    L += [
        "DIAGNOSIS UTAMA",
        f"  {u['kode']} - {u['nama']}",
        f"  Keyakinan : {u['persen']:.2f}%"
        + ("  (rule terpenuhi penuh)" if u["rule_penuh"] else "  (rule terpenuhi sebagian)"),
        f"  Pengujian : {u['pengujian']}",
        f"  Solusi    : {u['solusi']}",
        f"  Pencegahan: {u['pencegahan']}",
        f"  Acuan     : {SUMBER_UTAMA}",
    ]
    if len(hasil) > 1:
        L += ["", "DIAGNOSIS ALTERNATIF"]
        for h in hasil[1:]:
            L.append(f"  {h['kode']} - {h['nama']} ({h['persen']:.2f}%)")
            L.append(f"    Solusi: {h['solusi']}")
    L += ["", f"TIM PENGEMBANG ({INSTITUSI})"]
    for no, nama, npm in ANGGOTA_KELOMPOK:
        L.append(f"  {no}. {nama} ({npm})")
    return "\n".join(L)


def simpan_riwayat(db, customer, fakta, hasil, laporan):
    utama = f"{hasil[0]['kode']} - {hasil[0]['nama']}" if hasil else "K00 - Tidak terdeteksi"
    cf = hasil[0]["cf"] if hasil else 0.0
    cust_kode = customer.get("kode") if customer else None
    cust_nama = (customer.get("nama") if customer else "") or "Tamu"
    cust_perangkat = (customer.get("perangkat") if customer else "") or "-"
    cur = db.x(
        "INSERT INTO riwayat(waktu, customer_kode, nama_customer, perangkat, input, diagnosis_utama, cf_utama, laporan) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (
            waktu_kini(),
            cust_kode,
            cust_nama,
            cust_perangkat,
            json.dumps({k: v for k, v in fakta.items() if v > 0}),
            utama,
            cf,
            laporan,
        ),
    )
    return cur.lastrowid


def ekspor_csv(path, header, baris):
    folder = os.path.dirname(os.path.abspath(path))
    if folder and not os.path.exists(folder):
        raise FileNotFoundError(f"Folder tujuan tidak ditemukan: {folder}")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        wr.writerow(header)
        wr.writerows(baris)

# %% panduan
PANDUAN = """CARA MEMAKAI SISTEM PAKAR KERUSAKAN PC (VERSI 9)

RINGKASAN
Sistem pakar ini mendiagnosis kerusakan komponen PC (Monitor, RAM, Harddisk, VGA,
Motherboard/Sistem Utama, dan Power Supply) dengan metode Forward Chaining +
Certainty Factor berdasarkan basis pengetahuan referensi paper ilmiah (read-only
dengan proteksi hash SHA-256) serta dilengkapi modul CRUD Data Customer.

SKALA KEYAKINAN GEJALA (ACUAN ALFARIZI, 2026)
  0 = Tidak yakin (0.0)   3 = Yakin (0.6)
  1 = Kurang yakin (0.2)  4 = Sangat yakin (0.8)
  2 = Cukup yakin (0.4)   5 = Pasti (1.0)

INTERPRETASI PERSENTASE KEYAKINAN
  80% - 100% : Sangat yakin
  60% - 79%  : Yakin
  40% - 59%  : Kemungkinan, perlu pengecekan lanjutan
  < 40%      : Lemah, lengkapi gejala atau lakukan pemeriksaan fisik

NAVIGASI CLI LINTAS OS
  - Ketik '0' atau 'batal' (atau tekan Ctrl+C) untuk membatalkan langkah tanpa crash.
  - Ketik 'b' atau 'back' pada langkah input untuk mundur ke isian sebelumnya.
  - Ketik '-' pada kolom opsional saat mengubah data untuk mengosongkan nilainya.
  - Basis pengetahuan (gejala, diagnosis, rule, bobot CF) bersifat read-only agar
    tetap konsisten dengan paper acuan; operasi CRUD ditujukan untuk Data Customer.
  - Mode argumen CLI tersedia; jalankan: python sistem_pakar_pc_v9.py --help
  - Tabel otomatis memakai `tabulate` bila terpasang (atur PAKAR_TABEL=klasik untuk perender bawaan).

TIM PENGEMBANG (UNIVERSITAS INDRAPRASTA PGRI - S1 TEKNIK INFORMATIKA)
  1. Rizki Fadhilah (202343500303)
  2. Daniel Christian (202343500319)
  3. Muhammad Daffa Ramadhan (202343500321)
  4. Rizky Sulaiman Fadillah Hantono (202343500325)
  5. Dinovan Ramadhani (202343500327)
"""


# %% konsol
def deteksi_warna():
    if os.environ.get("NO_COLOR"):
        return False
    if "google.colab" in sys.modules:
        return True
    if not getattr(sys.stdout, "isatty", lambda: False)():
        return False
    if os.name == "nt":
        if any(os.environ.get(k) for k in ("WT_SESSION", "ANSICON", "TERM_PROGRAM")):
            return True
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.GetStdHandle(-11)
            mode = ctypes.c_uint32()
            if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
        except (OSError, AttributeError, ImportError):
            return False
        return False
    return os.environ.get("TERM", "") != "dumb"


WARNA = deteksi_warna()
_GAYA = {"tebal": "1", "merah": "31", "hijau": "32", "kuning": "33", "cyan": "36", "abu": "90"}


class Batal(Exception):
    pass


class Mundur(Exception):
    pass


def warna(teks, *gaya):
    if not WARNA or not gaya:
        return str(teks)
    kode_gaya = [_GAYA[g] for g in gaya if g in _GAYA]
    if not kode_gaya:
        return str(teks)
    return f"\033[{';'.join(kode_gaya)}m{teks}\033[0m"


def judul_kotak(teks, gaya=None):
    g = (gaya,) if isinstance(gaya, str) else tuple(gaya or ())
    garis = warna("=" * LEBAR, *g)
    print(garis)
    for baris in textwrap.wrap(teks, LEBAR) or [""]:
        print(warna(baris.upper(), *g))
    print(garis)


def bar(persen, panjang=20):
    isi = round(max(0, min(100, persen)) / 100 * panjang)
    return "#" * isi + "." * (panjang - isi)


def bar_warna(persen):
    return warna(bar(persen), "hijau" if persen >= 60 else "kuning" if persen >= 40 else "merah")


def label_cf(persen):
    if persen >= 80:
        return "Sangat yakin"
    if persen >= 60:
        return "Yakin"
    if persen >= 40:
        return "Kemungkinan, perlu dicek lebih lanjut"
    return "Lemah, perlu pemeriksaan tambahan"


def _modul_tabulate():
    """Ambil library `tabulate` bila terpasang dan tidak dimatikan.

    Atur PAKAR_TABEL=klasik untuk memaksa perender bawaan.
    Import ditulis di sini (malas) supaya script tetap tanpa dependensi.
    """
    if os.environ.get("PAKAR_TABEL", "").strip().lower() == "klasik":
        return None
    try:
        import tabulate as mod
        return mod
    except ImportError:
        return None


def tabel(baris, kolom, nomor=True, judul=None):
    """Cetak daftar dict sebagai tabel teks.

    v9: memakai `tabulate` (format grid) bila terpasang, jika tidak
    memakai perender bawaan supaya tetap jalan tanpa library tambahan.
    """
    if judul:
        print(warna(judul, "tebal"))
    if not baris:
        print(warna("  (belum ada data)", "abu"))
        return
    kolom = ([("_no", "No", "r")] if nomor else []) + list(kolom)
    kepala = [k[1] for k in kolom]
    data = []
    for i, b in enumerate(baris, 1):
        data.append([str(i) if k == "_no" else ("" if b.get(k) is None else str(b[k])) for k, _, _ in kolom])
    mod = _modul_tabulate()
    if mod is not None:
        print(mod.tabulate(data, headers=kepala, tablefmt="grid", maxcolwidths=57))
        return
    n = len(kolom)
    lebar = [min(max(len(kolom[j][1]), *(len(r[j]) for r in data)), 60) for j in range(n)]
    batas = LEBAR - (3 * n + 1)
    while sum(lebar) > batas:
        j = max(range(n), key=lambda x: lebar[x])
        if lebar[j] <= 6:
            break
        lebar[j] -= 1
    bungkus = [[textwrap.wrap(s, lebar[j]) or [""] for j, s in enumerate(r)] for r in data]
    banyak_baris = any(max(len(s) for s in r) > 1 for r in bungkus)

    def pagar(kiri, tengah, kanan):
        return kiri + tengah.join("-" * (x + 2) for x in lebar) + kanan

    def cetak(sel, tebal=False):
        for t in range(max(len(s) for s in sel)):
            bagian = []
            for j, s in enumerate(sel):
                teks = s[t] if t < len(s) else ""
                rata = kolom[j][2]
                teks = (
                    teks.rjust(lebar[j]) if rata == "r"
                    else teks.center(lebar[j]) if rata == "c"
                    else teks.ljust(lebar[j])
                )
                bagian.append(warna(teks, "tebal", "cyan") if tebal else teks)
            print("| " + " | ".join(bagian) + " |")

    print(pagar("+", "+", "+"))
    cetak([textwrap.wrap(k[1], lebar[j]) or [""] for j, k in enumerate(kolom)], tebal=True)
    print(pagar("+", "+", "+"))
    for i, r in enumerate(bungkus):
        cetak(r)
        if banyak_baris and i < len(bungkus) - 1:
            print(pagar("+", "+", "+"))
    print(pagar("+", "+", "+"))


def menu(judul, opsi, kembali="Kembali", petunjuk=None):
    print()
    judul_kotak(judul)
    if petunjuk:
        for t in textwrap.wrap(petunjuk, LEBAR - 2):
            print(warna(t, "abu"))
    for i, (label, ket) in enumerate(opsi, 1):
        print(f"  {warna(f'[{i}]', 'tebal', 'cyan')} {warna(label, 'tebal')}")
        for t in textwrap.wrap(ket or "", LEBAR - 8):
            print("      " + warna(t, "abu"))
    print(f"  {warna('[0]', 'tebal', 'cyan')} {kembali} (atau ketik 'b'/'back'/'batal')")
    while True:
        p = input(warna("\nPilih nomor menu: ", "tebal")).strip().lower()
        if p in ("0", "b", "back", "batal"):
            return 0
        if p.isdigit() and 1 <= int(p) <= len(opsi):
            return int(p)
        print(warna(f"  Pilihan tidak valid. Ketik angka 0 sampai {len(opsi)}.", "merah"))


def tanya(teks, default=None, bantuan=None, wajib=True, izinkan_mundur=True, nol_batal=True):
    if bantuan:
        for t in textwrap.wrap(bantuan, LEBAR - 4):
            print(warna("  " + t, "abu"))
    d = "" if default is None else str(default)
    if d:
        sufiks = f" [{d[:40] + '...' if len(d) > 40 else d}]"
    else:
        sufiks = "" if wajib else " (boleh kosong)"
    while True:
        v = input(f"  {warna(teks, 'tebal')}{sufiks}: ").strip()
        vl = v.lower()
        if vl == "batal" or (nol_batal and vl == "0"):
            raise Batal()
        if izinkan_mundur and vl in ("b", "back"):
            raise Mundur()
        if v == "-" and not wajib:
            return ""
        if v:
            return v
        if default is not None:
            return d
        if not wajib:
            return ""
        print(warna("  Isian wajib diisi (ketik 'b'/'back' untuk mundur atau '0'/'batal' untuk batal).", "merah"))


def yakin(teks):
    while True:
        v = input(f"  {teks} (y/n, 'b'=mundur, '0'/'batal'=batal): ").strip().lower()
        if v in ("0", "batal"):
            raise Batal()
        if v in ("b", "back"):
            raise Mundur()
        if v in ("y", "ya"):
            return True
        if v in ("n", "tidak", ""):
            return False
        print(warna("  Ketik y atau n.", "merah"))


def pilih_baris(rows):
    while True:
        v = tanya(
            "Nomor baris yang dipilih",
            bantuan="Lihat kolom 'No' pada tabel. Ketik 'b'/'back' atau '0'/'batal' untuk kembali.",
        )
        if v.isdigit() and 1 <= int(v) <= len(rows):
            return rows[int(v) - 1]
        print(warna(f"  Masukkan angka 1 sampai {len(rows)}.", "merah"))


def pilih_customer_dari_daftar(db, judul="Pilih Customer"):
    """Tampilkan daftar customer lalu minta pilih satu baris.

    Mengembalikan dict customer, atau None bila daftar masih kosong.
    """
    rows = db.daftar_customer()
    if not rows:
        print(warna("  Belum ada data customer.", "kuning"))
        return None
    tabel(rows, KOLOM_CUSTOMER, judul=judul)
    return pilih_baris(rows)


def pilih_baris_dari(rows, kolom, pesan_kosong, judul=None):
    """Tampilkan tabel rows lalu minta pilih satu baris.

    Mengembalikan baris terpilih, atau None bila rows kosong.
    """
    if not rows:
        print(warna(f"  {pesan_kosong}", "kuning"))
        return None
    if judul:
        tabel(rows, kolom, judul=judul)
    else:
        tabel(rows, kolom)
    return pilih_baris(rows)


def minta_path_csv(db, nama_berkas):
    """Minta path ekspor CSV dengan nilai bawaan di folder database."""
    bawaan = os.path.join(folder_ekspor_default(db), nama_berkas)
    return tanya("Lokasi file CSV", default=bawaan)


def isi_wizard(langkah, nilai_awal=None):
    hasil = dict(nilai_awal or {})
    print(warna("  Navigasi: 'b'/'back'=mundur | '0'/'batal'=batal | '-'=kosongkan kolom opsional", "abu"))
    i = 0
    while i < len(langkah):
        cfg = langkah[i]
        kunci = cfg["nama"]
        default = hasil.get(kunci)
        if default is None:
            default = cfg.get("default")
        try:
            v = tanya(
                f"[{i + 1}/{len(langkah)}] {cfg['label']}",
                default=default,
                bantuan=cfg.get("bantuan"),
                wajib=cfg.get("wajib", False),
                izinkan_mundur=True,
                nol_batal=True,
            )
            validasi = cfg.get("validasi")
            if validasi:
                pesan_err = validasi(v)
                if pesan_err:
                    print(warna("  " + pesan_err, "merah"))
                    continue
            hasil[kunci] = v
            i += 1
        except Mundur:
            if i == 0:
                raise Batal()
            i -= 1
    return hasil


def validasi_telepon(teks):
    bersih = re.sub(r"[\s\-+()]", "", teks)
    if not bersih.isdigit() or len(bersih) < 8:
        return "Nomor telepon harus terdiri dari minimal 8 digit angka."
    return None


def validasi_email(teks):
    if not teks:
        return None
    if "@" not in teks or "." not in teks.split("@")[-1] or teks.startswith("@"):
        return "Format email tidak valid (contoh: nama@domain.com)."
    return None


def folder_ekspor_default(db):
    if db.path and db.path != ":memory:":
        return os.path.dirname(os.path.abspath(db.path)) or "."
    return os.getcwd()


# %% customer_crud
KOLOM_CUSTOMER = [
    ("kode", "Kode", "l"),
    ("nama", "Nama Customer", "l"),
    ("telepon", "Telepon", "l"),
    ("perangkat", "Perangkat PC", "l"),
    ("alamat", "Alamat", "l"),
]


def tampil_detail_customer(db, c):
    jml_riw = db.jumlah_riwayat_customer(c["kode"])
    judul_kotak(f"DETAIL CUSTOMER - {c['kode']}")
    tabel(
        [
            {"a": "Kode Customer", "b": c["kode"]},
            {"a": "Nama Lengkap", "b": c["nama"]},
            {"a": "Telepon / WA", "b": c["telepon"]},
            {"a": "Email", "b": c["email"] or "-"},
            {"a": "Alamat / Kota", "b": c["alamat"] or "-"},
            {"a": "Perangkat PC", "b": c["perangkat"]},
            {"a": "Catatan Awal", "b": c["catatan"] or "-"},
            {"a": "Jumlah Diagnosa", "b": f"{jml_riw} kali"},
            {"a": "Dibuat Pada", "b": c["dibuat_pada"]},
            {"a": "Diperbarui Pada", "b": c["diperbarui_pada"]},
        ],
        [("a", "Atribut", "l"), ("b", "Informasi", "l")],
        nomor=False,
    )


def form_customer(db, lama=None):
    langkah = []
    if lama is None:
        langkah.append({
            "nama": "kode",
            "label": "Kode customer",
            "default": db.kode_customer_berikut(),
            "validasi": lambda v: validasi_kode_customer(v, db=db),
            "bantuan": "Tekan Enter untuk kode otomatis (misal C04), atau ketik angka/kode unik.",
            "wajib": True,
        })
    langkah += [
        {"nama": "nama", "label": "Nama lengkap customer", "wajib": True,
         "bantuan": "Contoh: Ahmad Fauzi"},
        {"nama": "telepon", "label": "Nomor telepon / WhatsApp", "wajib": True,
         "validasi": validasi_telepon, "bantuan": "Minimal 8 digit, contoh: 081234567890"},
        {"nama": "email", "label": "Email", "wajib": False, "validasi": validasi_email},
        {"nama": "alamat", "label": "Alamat / Kota", "wajib": False},
        {"nama": "perangkat", "label": "Spesifikasi / Label Perangkat PC", "wajib": True,
         "bantuan": "Contoh: PC Rakitan Core i5 / RAM 16GB / SSD 512GB"},
        {"nama": "catatan", "label": "Catatan keluhan awal", "wajib": False},
    ]
    return isi_wizard(langkah, nilai_awal=lama)


def tambah_customer_interaktif(db):
    print()
    print(warna("TAMBAH DATA CUSTOMER BARU", "tebal", "cyan"))
    d = form_customer(db)
    try:
        cust = db.tambah_customer(
            nama=d["nama"],
            telepon=d["telepon"],
            perangkat=d["perangkat"],
            email=d.get("email", ""),
            alamat=d.get("alamat", ""),
            catatan=d.get("catatan", ""),
            kode=d.get("kode"),
        )
        print(warna(f"  Customer {cust['kode']} ({cust['nama']}) berhasil ditambahkan.", "hijau"))
        return cust
    except (sqlite3.IntegrityError, ValueError) as err:
        print(warna(f"  Gagal menambah customer: {err}", "merah"))
        return None


def customer_cli(db):
    while True:
        p = menu("Kelola Data Customer (CRUD)", [
            ("Lihat semua customer", "Tampilkan seluruh daftar pelanggan yang tersimpan."),
            ("Lihat detail customer", "Tampilkan seluruh atribut customer termasuk email, catatan, dan waktu."),
            ("Cari customer", "Cari berdasarkan kode, nama, telepon, email, alamat, perangkat, atau catatan."),
            ("Tambah customer baru", "Daftarkan customer baru (kode otomatis C01, C02, ...)."),
            ("Ubah data customer", "Perbarui informasi customer terdaftar."),
            ("Hapus customer", "Hapus data customer (riwayat diagnosa tetap tersimpan aman)."),
            ("Riwayat diagnosa customer", "Lihat seluruh riwayat diagnosa milik customer tertentu."),
            ("Ekspor customer ke CSV", "Simpan daftar customer ke file CSV (bisa dibuka di Excel)."),
        ], petunjuk="Operasi CRUD difokuskan pada data customer. Basis pengetahuan bersifat read-only.")
        if p == 0:
            return
        try:
            if p == 1:
                rows = db.daftar_customer()
                tabel(rows, KOLOM_CUSTOMER, judul=f"Daftar Customer ({len(rows)} data)")
            elif p == 3:
                kata = tanya("Kata kunci pencarian", bantuan="Ketik sebagian kode, nama, nomor HP, kota, atau perangkat.")
                rows = db.daftar_customer(kata)
                tabel(rows, KOLOM_CUSTOMER, judul=f"Hasil pencarian '{kata}' ({len(rows)} data)")
            elif p == 4:
                tambah_customer_interaktif(db)
            elif p in (2, 5, 6, 7):
                c = pilih_customer_dari_daftar(db)
                if c is None:
                    continue
                if p == 2:
                    tampil_detail_customer(db, c)
                elif p == 5:
                    print(warna(f"\nUbah data customer {c['kode']} (Enter=pertahankan, '-'=kosongkan opsional).", "abu"))
                    d = form_customer(db, lama=c)
                    db.ubah_customer(
                        c["kode"],
                        nama=d["nama"],
                        telepon=d["telepon"],
                        perangkat=d["perangkat"],
                        email=d.get("email", ""),
                        alamat=d.get("alamat", ""),
                        catatan=d.get("catatan", ""),
                    )
                    print(warna(f"  Data customer {c['kode']} berhasil diperbarui.", "hijau"))
                elif p == 6:
                    if yakin(f"Hapus customer {c['kode']} - {c['nama']}? Riwayat diagnosa tetap disimpan."):
                        db.hapus_customer(c["kode"])
                        print(warna(f"  Customer {c['kode']} berhasil dihapus.", "hijau"))
                    else:
                        print(warna("  Penghapusan dibatalkan.", "kuning"))
                else:
                    riw = [dict(r) for r in db.q(
                        "SELECT id, waktu, perangkat, diagnosis_utama, cf_utama "
                        "FROM riwayat WHERE customer_kode=? ORDER BY id DESC",
                        (c["kode"],),
                    )]
                    for r in riw:
                        r["cf"] = f"{(r['cf_utama'] or 0) * 100:.2f}%"
                    tabel(
                        riw,
                        [("waktu", "Waktu", "l"), ("perangkat", "Perangkat", "l"),
                         ("diagnosis_utama", "Diagnosis Utama", "l"), ("cf", "CF", "r")],
                        judul=f"Riwayat Diagnosa: {c['kode']} - {c['nama']}",
                    )
            elif p == 8:
                path = minta_path_csv(db, "data_customer_v9.csv")
                rows = db.daftar_customer()
                try:
                    ekspor_csv(
                        path,
                        ["kode", "nama", "telepon", "email", "alamat", "perangkat", "catatan", "dibuat_pada", "diperbarui_pada"],
                        [[r[k] for k in ("kode", "nama", "telepon", "email", "alamat", "perangkat", "catatan", "dibuat_pada", "diperbarui_pada")] for r in rows],
                    )
                    print(warna(f"  Berhasil mengekspor {len(rows)} customer ke {path}", "hijau"))
                except OSError as err:
                    print(warna(f"  Gagal mengekspor CSV ke '{path}': {err.strerror or err}", "merah"))
        except (Batal, Mundur):
            print(warna("  Kembali ke menu customer.", "kuning"))


# %% pengetahuan_readonly
def daftar_rule_readonly(db):
    nama_d = {r["kode"]: r["nama"] for r in db.q("SELECT kode, nama FROM diagnosis")}
    gejala_per_rule = {}
    for rg in db.q("SELECT rule_kode, gejala_kode FROM rule_gejala"):
        gejala_per_rule.setdefault(rg["rule_kode"], []).append(rg["gejala_kode"])
    out = []
    for r in sorted(db.q("SELECT kode, diagnosis_kode, sumber_paper FROM rule"), key=lambda x: urut_alami(x["kode"])):
        gl = sorted(gejala_per_rule.get(r["kode"], ()), key=urut_alami)
        out.append({
            "kode": r["kode"],
            "jika": " DAN ".join(gl),
            "maka": f"{r['diagnosis_kode']} - {nama_d.get(r['diagnosis_kode'], '')}",
            "sumber": "Alfarizi (2026)",
        })
    return out


def tampil_pengetahuan(db, bagian):
    if bagian == "gejala":
        rows = sorted((dict(r) for r in db.q("SELECT kode, nama, kategori FROM gejala")), key=lambda x: urut_alami(x["kode"]))
        tabel(rows, [("kode", "Kode", "l"), ("nama", "Gejala (Alfarizi, 2026)", "l"), ("kategori", "Skala", "l")],
              nomor=False, judul="Data Gejala (Read-Only - Berbasis Paper)")
    elif bagian == "diagnosis":
        rows = sorted((dict(r) for r in db.q("SELECT kode, nama, pengujian, solusi FROM diagnosis")), key=lambda x: urut_alami(x["kode"]))
        tabel(rows, [("kode", "Kode", "l"), ("nama", "Kerusakan", "l"), ("solusi", "Solusi", "l")],
              nomor=False, judul="Data Diagnosis & Penanganan (Read-Only - Berbasis Paper)")
    elif bagian == "rule":
        tabel(
            daftar_rule_readonly(db),
            [("kode", "Rule", "l"), ("jika", "JIKA (Gejala)", "l"), ("maka", "MAKA (Diagnosis)", "l"), ("sumber", "Acuan", "l")],
            nomor=False, judul="Basis Aturan Forward Chaining (Read-Only / Terkunci)",
        )
    elif bagian == "bobot":
        rows = [dict(r) for r in db.q(
            "SELECT b.diagnosis_kode, b.gejala_kode, g.nama AS gejala, b.cf "
            "FROM bobot_cf b JOIN gejala g ON g.kode=b.gejala_kode"
        )]
        rows.sort(key=lambda r: (urut_alami(r["diagnosis_kode"]), urut_alami(r["gejala_kode"])))
        for r in rows:
            r["cf_str"] = f"{r['cf']:.2f}"
        tabel(rows, [("diagnosis_kode", "Diag.", "l"), ("gejala_kode", "Gejala", "l"),
                     ("gejala", "Deskripsi Gejala", "l"), ("cf_str", "CF Pakar", "r")],
              nomor=False, judul="Bobot Certainty Factor Pakar (Read-Only - Alfarizi, 2026)")
    elif bagian == "perbandingan":
        rows = [{"p": a, "m": b, "pl": c, "t": d} for a, b, c, d in DATA_PERBANDINGAN]
        tabel(rows, [("p", "Peneliti", "l"), ("m", "Metode", "l"), ("pl", "Platform", "l"), ("t", "Temuan / Perbandingan", "l")],
              nomor=True, judul="Perbandingan Referensi Jurnal Daring")
    elif bagian == "referensi":
        rows = [{"no": a, "ref": b} for a, b in REFERENSI_PAPER]
        tabel(rows, [("no", "No", "r"), ("ref", "Daftar Pustaka / Sumber Referensi Daring", "l")],
              nomor=False, judul="Sumber Paper & Referensi Daring")
    elif bagian == "ringkasan":
        isi = [
            ("Gejala (Read-Only)", "gejala"),
            ("Diagnosis (Read-Only)", "diagnosis"),
            ("Rule Forward Chaining (Read-Only)", "rule"),
            ("Bobot CF Pakar (Read-Only)", "bobot_cf"),
            ("Data Customer (CRUD)", "customer"),
            ("Riwayat Diagnosa", "riwayat"),
        ]
        tabel(
            [{"a": n, "b": db.hitung_tabel(t)} for n, t in isi],
            [("a", "Entitas Data", "l"), ("b", "Jumlah", "r")],
            nomor=False, judul="Ringkasan Basis Data",
        )
        print(warna(f"  Integritas KB SHA-256: {hitung_hash_kb()[:16]}... (Terkunci v{VERSI})", "abu"))
    elif bagian == "kelompok":
        rows = [{"no": no, "nama": nama, "npm": npm} for no, nama, npm in ANGGOTA_KELOMPOK]
        tabel(
            rows,
            [("no", "No", "r"), ("nama", "Nama Anggota", "l"), ("npm", "NPM", "l")],
            nomor=False,
            judul=f"Atribusi Kelompok - {INSTITUSI}",
        )


def pengetahuan_cli(db):
    while True:
        p = menu("Basis Pengetahuan & Referensi Paper (Read-Only)", [
            ("Data gejala", "Lihat 20 gejala kerusakan PC dari paper acuan Alfarizi (2026)."),
            ("Data diagnosis & solusi", "Lihat 6 jenis kerusakan komponen beserta pengujian dan solusi."),
            ("Basis aturan (rules)", "Lihat 6 rule Forward Chaining (terkunci, tidak dapat diubah/dihapus)."),
            ("Bobot CF pakar", "Lihat bobot Certainty Factor per pasangan diagnosis-gejala."),
            ("Data perbandingan referensi", "Lihat komparasi 9 studi jurnal daring (akurasi & metode)."),
            ("Daftar pustaka / sumber", "Lihat seluruh sumber jurnal ilmiah beserta tautan/DOI."),
            ("Ringkasan statistik data", "Lihat jumlah data basis pengetahuan, customer, dan riwayat."),
            ("Atribusi kelompok pengembang", "Lihat daftar anggota kelompok UNINDRA S1 Teknik Informatika."),
        ], petunjuk="Basis pengetahuan bersifat READ-ONLY sesuai standar validasi paper ilmiah.")
        if p == 0:
            return
        peta = {
            1: "gejala", 2: "diagnosis", 3: "rule", 4: "bobot",
            5: "perbandingan", 6: "referensi", 7: "ringkasan", 8: "kelompok",
        }
        tampil_pengetahuan(db, peta[p])


# %% diagnosa
def panduan_jawaban():
    print(
        warna("  Skala CF: ", "tebal")
        + "0=Tidak yakin  1=Kurang yakin  2=Cukup yakin  3=Yakin  4=Sangat yakin  5=Pasti"
    )


def tanya_pemandu(gejala, fakta):
    n, i = len(gejala), 0
    print()
    print(warna("MODE PEMANDU", "tebal", "cyan") + " - jawab sesuai kondisi PC customer saat ini.")
    panduan_jawaban()
    print(warna("  Enter=pertahankan/lewat | b/back=mundur | s=selesai | x/batal=batal", "abu"))
    while i < n:
        g = gejala[i]
        sekarang = fakta.get(g["kode"], 0.0)
        print()
        print(warna(f"Pertanyaan {i + 1} dari {n}", "tebal", "cyan") + "  " + bar(i / n * 100))
        for t in textwrap.wrap(f"{g['kode']}  {g['nama']}", LEBAR - 2):
            print(warna(t, "tebal"))
        v = input(f"  Tingkat keyakinan [{NAMA_LEVEL[sekarang]}]: ").strip().lower()
        if v in ("x", "batal"):
            raise Batal()
        if v == "s":
            break
        if v in ("b", "back"):
            if i == 0:
                raise Mundur()
            i -= 1
        elif v == "":
            i += 1
        elif v in LEVEL:
            fakta[g["kode"]] = LEVEL[v]
            i += 1
        else:
            print(warna("  Jawaban tidak valid. Ketik 0-5, b/back, s, atau x/batal.", "merah"))
    return fakta


def format_fakta_cepat(fakta):
    item = [
        f"{k}={KODE_LEVEL[v]}"
        for k, v in sorted(fakta.items(), key=lambda x: urut_alami(x[0]))
        if v > 0 and v in KODE_LEVEL
    ]
    return ", ".join(item)


def parse_input_cepat(teks, valid_kode):
    hasil, salah = {}, []
    for item in teks.split(","):
        if not item.strip():
            continue
        try:
            k, lv = (x.strip() for x in item.split("="))
            k = normal_kode(k, "G", 2)
            if k not in valid_kode or lv not in LEVEL:
                raise ValueError
            hasil[k] = LEVEL[lv]
        except ValueError:
            salah.append(item.strip())
    return hasil, salah


def tanya_cepat(gejala, fakta):
    print()
    print(warna("MODE CEPAT", "tebal", "cyan") + " - ketik kode gejala dan tingkat keyakinan (0-5) sekaligus.")
    tabel([{"kode": g["kode"], "nama": g["nama"]} for g in gejala],
          [("kode", "Kode", "l"), ("nama", "Gejala", "l")], nomor=False)
    panduan_jawaban()
    print(warna("  Format: G05=5, G12=5, G16=4  |  'b'/'back'=mundur  |  '0'/'batal'=batal", "abu"))
    bawaan = format_fakta_cepat(fakta) or None
    if bawaan:
        print(warna(f"  Isian sebelumnya: {bawaan} (tekan Enter untuk mempertahankan)", "abu"))
    valid = {g["kode"] for g in gejala}
    while True:
        teks = tanya("Gejala yang dialami", default=bawaan)
        hasil, salah = parse_input_cepat(teks, valid)
        if salah:
            print(warna(f"  Isian tidak valid: {', '.join(salah)}. Contoh: G05=5, G12=4 (kode dikenal, angka 0-5).", "merah"))
            continue
        return hasil


def pilih_customer_diagnosa(db):
    while True:
        p = menu("Langkah 1: Data Customer", [
            ("Pilih customer terdaftar", "Pilih dari daftar customer di database."),
            ("Tambah customer baru", "Daftarkan customer baru lalu langsung lanjut diagnosa."),
            ("Lanjut sebagai Tamu", "Diagnosa cepat tanpa menyimpan master customer."),
        ], kembali="Kembali ke menu utama")
        if p == 0:
            raise Batal()
        if p == 1:
            try:
                c = pilih_customer_dari_daftar(db, "Daftar Customer Terdaftar")
            except Mundur:
                continue
            if c is None:
                print(warna("  Silakan tambah customer baru.", "kuning"))
                continue
            return c
        elif p == 2:
            try:
                cust = tambah_customer_interaktif(db)
                if cust:
                    return cust
            except (Batal, Mundur):
                continue
        elif p == 3:
            try:
                tamu = isi_wizard([
                    {"nama": "nama", "label": "Nama tamu (opsional)", "default": "Tamu", "wajib": False},
                    {"nama": "perangkat", "label": "Label perangkat (opsional)", "default": "PC Umum", "wajib": False},
                ])
                return {
                    "kode": None,
                    "nama": tamu.get("nama") or "Tamu",
                    "telepon": "-",
                    "perangkat": tamu.get("perangkat") or "PC Umum",
                }
            except (Batal, Mundur):
                continue


def tampil_hasil(hasil_rule, hasil, customer=None, interaktif=True):
    print()
    judul_kotak("HASIL DIAGNOSIS", ("tebal", "hijau"))
    if customer:
        kode_txt = f" ({customer['kode']})" if customer.get("kode") else ""
        print(f"Customer : {warna(customer.get('nama', 'Tamu') + kode_txt, 'tebal')} | Perangkat: {customer.get('perangkat', '-')}")
    if not hasil:
        print(warna("  Tidak ada kerusakan komponen yang terdeteksi dari gejala yang dipilih (K00).", "kuning"))
        return
    u = hasil[0]
    print(warna(f"{u['kode']} - {u['nama']}", "tebal", "hijau"))
    print(f"Keyakinan: {bar_warna(u['persen'])} {u['persen']:.2f}%  ({label_cf(u['persen'])})\n")
    rule_u = [r["rule"] for r in hasil_rule if r["diagnosis"] == u["kode"] and r["penuh"]]
    dasar = f"Rule {', '.join(rule_u)} terpenuhi penuh" if rule_u else "Rule terpenuhi sebagian (gejala belum lengkap)"
    tabel(
        [
            {"a": "Dasar", "b": dasar},
            {"a": "Pengujian", "b": u["pengujian"]},
            {"a": "Solusi", "b": u["solusi"]},
            {"a": "Pencegahan", "b": u["pencegahan"]},
            {"a": "Acuan Paper", "b": SUMBER_UTAMA},
        ],
        [("a", "Informasi", "l"), ("b", "Keterangan", "l")],
        nomor=False,
    )
    if len(hasil) > 1:
        print()
        tabel(
            [{"k": h["kode"], "n": h["nama"], "c": f"{h['persen']:.2f}%", "b": bar(h["persen"], 10), "g": h["cocok"]} for h in hasil],
            [("k", "Kode", "l"), ("n", "Komponen Rusak", "l"), ("c", "CF", "r"), ("b", "Keyakinan", "l"), ("g", "Cocok", "r")],
            judul="Semua kemungkinan (urut keyakinan)",
        )
    print()
    tabel(
        [{"r": r["rule"], "d": r["diagnosis"], "g": ", ".join(r["gejala"]), "c": f"{r['cocok']} dari {r['total']}",
          "s": "Terpenuhi penuh" if r["penuh"] else f"Sebagian ({r['persen']}%)"} for r in hasil_rule],
        [("r", "Rule", "l"), ("d", "Hasil", "l"), ("g", "Gejala Rule", "l"), ("c", "Cocok", "c"), ("s", "Status", "l")],
        nomor=False, judul="Pencocokan rule (Forward Chaining)",
    )
    if interaktif:
        print()
        try:
            if yakin("Tampilkan rincian langkah perhitungan CF?"):
                for h in hasil:
                    print()
                    tabel(
                        [{"g": s["gejala"], "p": f"{s['cf_pakar']:.2f}", "u": f"{s['cf_user']:.2f}",
                          "x": f"{s['cf_gejala']:.3f}", "y": f"{s['gabungan']:.4f}"} for s in h["langkah"]],
                        [("g", "Gejala", "l"), ("p", "CF Pakar", "r"), ("u", "CF User", "r"),
                         ("x", "CF Gejala", "r"), ("y", "CF Gabungan", "r")],
                        nomor=False, judul=f"{h['kode']} - {h['nama']} -> {h['persen']:.2f}%",
                    )
        except (Batal, Mundur):
            pass
    print(warna("\nCatatan: Hasil adalah perkiraan sistem pakar berbasis paper acuan. Lakukan pengujian fisik sebelum mengganti komponen.", "abu"))


def diagnosa_cli(db):
    gejala = [dict(r) for r in sorted(db.q("SELECT kode, nama FROM gejala"), key=lambda r: urut_alami(r["kode"]))]
    nama_g = {g["kode"]: g["nama"] for g in gejala}
    try:
        while True:
            customer = pilih_customer_diagnosa(db)
            fakta = {}
            while True:
                p = menu("Langkah 2: Metode Input Gejala", [
                    ("Mode pemandu (disarankan)", "Sistem menanyakan 20 gejala satu per satu (skala 0-5)."),
                    ("Mode cepat", "Ketik kode gejala dan skala sekaligus, misal: G05=5, G12=5, G16=4."),
                ], kembali="Mundur ke pilih customer",
                   petunjuk=f"Customer aktif: {customer['nama']} ({customer.get('kode') or 'Tamu'}) - {customer['perangkat']}")
                if p == 0:
                    break
                while True:
                    try:
                        fakta = tanya_pemandu(gejala, fakta) if p == 1 else tanya_cepat(gejala, fakta)
                    except Mundur:
                        break
                    terpilih = {k: v for k, v in fakta.items() if v > 0}
                    if not terpilih:
                        print(warna("  Belum ada gejala yang dipilih (minimal satu gejala bernilai 1 sampai 5).", "kuning"))
                        try:
                            if not yakin("Ulangi pengisian gejala?"):
                                break
                        except Mundur:
                            break
                        continue
                    print()
                    tabel(
                        [{"k": k, "n": nama_g.get(k, ""), "l": NAMA_LEVEL[v]}
                         for k, v in sorted(terpilih.items(), key=lambda x: urut_alami(x[0]))],
                        [("k", "Kode", "l"), ("n", "Gejala Dipilih", "l"), ("l", "Keyakinan", "l")],
                        nomor=False, judul="Ringkasan Jawaban Gejala",
                    )
                    q = menu("Langkah 3: Konfirmasi Diagnosa", [
                        ("Proses diagnosa sekarang", "Hitung Forward Chaining + Certainty Factor dan simpan ke riwayat."),
                        ("Ubah jawaban gejala", "Kembali mengubah daftar gejala yang dipilih."),
                    ], kembali="Mundur ke pilih metode")
                    if q == 0:
                        break
                    if q == 1:
                        hasil_rule, hasil = inferensi(db, terpilih)
                        lap = buat_laporan(db, terpilih, hasil_rule, hasil, customer=customer)
                        simpan_riwayat(db, customer, terpilih, hasil, lap)
                        tampil_hasil(hasil_rule, hasil, customer=customer, interaktif=True)
                        return
    except Batal:
        print(warna("  Diagnosa dibatalkan.", "kuning"))


# %% riwayat
def riwayat_cli(db):
    while True:
        p = menu("Riwayat Diagnosa", [
            ("Lihat seluruh riwayat", "Daftar seluruh hasil diagnosa beserta customer."),
            ("Lihat detail laporan", "Buka laporan lengkap satu riwayat diagnosa."),
            ("Filter berdasarkan customer", "Tampilkan riwayat milik customer tertentu."),
            ("Hapus satu riwayat", "Hapus satu catatan riwayat."),
            ("Hapus seluruh riwayat", "Kosongkan seluruh tabel riwayat."),
            ("Ekspor riwayat ke CSV", "Simpan daftar riwayat ke file CSV."),
        ])
        if p == 0:
            return
        try:
            rows = [dict(r) for r in db.q(
                "SELECT id, waktu, customer_kode, nama_customer, perangkat, diagnosis_utama, cf_utama "
                "FROM riwayat ORDER BY id DESC"
            )]
            for r in rows:
                r["cf"] = f"{(r['cf_utama'] or 0) * 100:.2f}%"
                r["cust"] = f"{r['customer_kode']} - {r['nama_customer']}" if r["customer_kode"] else r["nama_customer"]
            kolom = [
                ("waktu", "Waktu", "l"),
                ("cust", "Customer", "l"),
                ("diagnosis_utama", "Diagnosis Utama", "l"),
                ("cf", "CF", "r"),
            ]
            if p == 1:
                tabel(rows, kolom, judul="Riwayat Diagnosa")
            elif p in (2, 4):
                r = pilih_baris_dari(rows, kolom, "Belum ada riwayat diagnosa.")
                if r is None:
                    continue
                if p == 2:
                    lap = db.q("SELECT laporan FROM riwayat WHERE id=?", (r["id"],))[0]["laporan"] or ""
                    print()
                    judul_kotak(f"Detail Riwayat - {r['waktu']}")
                    print(lap)
                else:
                    if yakin(f"Hapus riwayat #{r['id']} ({r['cust']})?"):
                        db.x("DELETE FROM riwayat WHERE id=?", (r["id"],))
                        print(warna("  Riwayat berhasil dihapus.", "hijau"))
            elif p == 3:
                kata = tanya("Kode atau nama customer", bantuan="Contoh: C01 atau Andi")
                cocok = [
                    r for r in rows
                    if kata.lower() in (r["customer_kode"] or "").lower()
                    or kata.lower() in (r["nama_customer"] or "").lower()
                ]
                tabel(cocok, kolom, judul=f"Riwayat untuk '{kata}' ({len(cocok)} data)")
            elif p == 5:
                if yakin("Hapus seluruh riwayat diagnosa?"):
                    db.x("DELETE FROM riwayat")
                    print(warna("  Seluruh riwayat berhasil dihapus.", "hijau"))
            elif p == 6:
                path = minta_path_csv(db, "riwayat_diagnosis_v9.csv")
                try:
                    data_csv = db.q(
                        "SELECT id, waktu, customer_kode, nama_customer, perangkat, diagnosis_utama, cf_utama, input "
                        "FROM riwayat ORDER BY id"
                    )
                    ekspor_csv(
                        path,
                        ["id", "waktu", "customer_kode", "nama_customer", "perangkat", "diagnosis_utama", "cf_utama", "input"],
                        [list(r) for r in data_csv],
                    )
                    print(warna(f"  Berhasil diekspor ke {path}", "hijau"))
                except OSError as err:
                    print(warna(f"  Gagal mengekspor CSV ke '{path}': {err.strerror or err}", "merah"))
        except (Batal, Mundur):
            print(warna("  Kembali ke menu riwayat.", "kuning"))


# %% menu_dan_cli
def jalankan_cli(db=None):
    milik_sendiri = db is None
    db = db or Database()
    try:
        print()
        judul_kotak("SISTEM PAKAR IDENTIFIKASI KERUSAKAN KOMPONEN PC (V9)", ("tebal", "cyan"))
        print("Metode : Forward Chaining + Certainty Factor")
        print(f"Acuan  : {SUMBER_UTAMA}")
        print(f"Tim    : {INSTITUSI}")
        print("Anggota: " + ", ".join(f"{nama} ({npm})" for _, nama, npm in ANGGOTA_KELOMPOK))
        print(warna("Basis pengetahuan bersifat READ-ONLY (terproteksi SHA-256). Gunakan menu [2] untuk CRUD Customer.", "abu"))
        while True:
            p = menu("MENU UTAMA", [
                ("Diagnosa kerusakan PC", "Pilih customer, isi gejala (skala 0-5), lihat hasil & simpan riwayat."),
                ("Kelola data customer (CRUD)", "Tambah, lihat, cari, ubah, hapus, dan ekspor data customer."),
                ("Riwayat diagnosa", "Lihat, filter per customer, hapus, atau ekspor laporan diagnosa."),
                ("Basis pengetahuan & referensi", "Lihat gejala, diagnosis, rules (read-only), bobot CF, & sumber paper."),
                ("Panduan penggunaan", "Skala keyakinan, alur navigasi, dan cara membaca hasil."),
            ], kembali="Keluar")
            if p == 0:
                print("\nTerima kasih. Basis data tersimpan di " + str(db.path))
                return
            if p == 1:
                diagnosa_cli(db)
            elif p == 2:
                customer_cli(db)
            elif p == 3:
                riwayat_cli(db)
            elif p == 4:
                pengetahuan_cli(db)
            elif p == 5:
                print()
                judul_kotak("PANDUAN PENGGUNAAN", ("tebal", "cyan"))
                print(PANDUAN)
    except (KeyboardInterrupt, EOFError):
        print("\nProgram dihentikan dengan aman.")
    finally:
        if milik_sendiri:
            db.close()


def bangun_parser():
    p = argparse.ArgumentParser(
        prog="sistem_pakar_pc_v9.py",
        description="Sistem Pakar Identifikasi Kerusakan Komponen PC v9 (Forward Chaining + CF, CRUD Customer, KB Read-Only, tabel tabulate opsional).",
    )
    p.add_argument("--db", help="Path database SQLite (mendukung :memory:).")
    p.add_argument("--no-color", action="store_true", help="Nonaktifkan warna ANSI konsol.")
    p.add_argument("--versi", action="store_true", help="Tampilkan versi dan sumber paper acuan.")
    p.add_argument("--diagnosa", metavar="GEJALA", help="Diagnosa non-interaktif, contoh: 'G05=5,G12=5,G16=4'.")
    p.add_argument("--simpan", action="store_true", help="Simpan hasil --diagnosa ke tabel riwayat.")
    p.add_argument("--customer-kode", help="Tautkan kode customer saat menjalankan --diagnosa atau filter --riwayat.")
    p.add_argument("--customer", choices=["list", "detail", "add", "update", "delete", "search", "export"], help="Operasi CRUD customer via CLI.")
    p.add_argument("--kode", help="Kode customer (untuk --customer add/update/delete).")
    p.add_argument("--nama", help="Nama customer.")
    p.add_argument("--telepon", help="Telepon customer.")
    p.add_argument("--email", default=None, help="Email customer (gunakan '' untuk kosongkan saat update).")
    p.add_argument("--alamat", default=None, help="Alamat customer (gunakan '' untuk kosongkan saat update).")
    p.add_argument("--perangkat", help="Spesifikasi/label perangkat customer.")
    p.add_argument("--catatan", default=None, help="Catatan customer (gunakan '' untuk kosongkan saat update).")
    p.add_argument("--cari", default="", help="Kata kunci untuk --customer search.")
    p.add_argument("--riwayat", choices=["list", "detail", "delete", "export"], help="Operasi riwayat via CLI.")
    p.add_argument("--id", type=int, help="ID riwayat (untuk --riwayat detail/delete).")
    p.add_argument("--pengetahuan", choices=["gejala", "diagnosis", "rule", "bobot", "perbandingan", "referensi", "ringkasan", "kelompok"],
                   help="Tampilkan basis pengetahuan read-only, referensi paper, atau atribusi kelompok.")
    p.add_argument("--out", help="Path output CSV untuk aksi export.")
    return p


def jalankan_argumen(argv=None):
    global WARNA
    parser = bangun_parser()
    args = parser.parse_args(argv)
    if args.no_color:
        WARNA = False
    if args.versi:
        print(f"Sistem Pakar Kerusakan PC v{VERSI} | Acuan: {SUMBER_UTAMA}")
        print(f"Hash KB  : {hitung_hash_kb()[:16]}...")
        print(f"Institusi: {INSTITUSI}")
        for no, nama, npm in ANGGOTA_KELOMPOK:
            print(f"  {no}. {nama} ({npm})")
        return 0

    ada_aksi = any([args.diagnosa is not None, args.customer, args.riwayat, args.pengetahuan])
    with Database(args.db) as db:
        if not ada_aksi:
            jalankan_cli(db)
            return 0

        if args.pengetahuan:
            tampil_pengetahuan(db, args.pengetahuan)
            return 0

        if args.customer:
            aksi = args.customer
            if aksi == "list":
                rows = db.daftar_customer()
                tabel(rows, KOLOM_CUSTOMER, judul=f"Daftar Customer ({len(rows)} data)")
                return 0
            if aksi == "detail":
                if not args.kode:
                    print(warna("Error: --kode wajib diisi untuk --customer detail.", "merah"))
                    return 2
                c = db.ambil_customer(args.kode)
                if not c:
                    print(warna(f"Error: Customer {args.kode} tidak ditemukan.", "merah"))
                    return 1
                tampil_detail_customer(db, c)
                return 0
            if aksi == "search":
                rows = db.daftar_customer(args.cari)
                tabel(rows, KOLOM_CUSTOMER, judul=f"Hasil Pencarian '{args.cari}' ({len(rows)} data)")
                return 0
            if aksi == "add":
                if not (args.nama and args.telepon and args.perangkat):
                    print(warna("Error: --nama, --telepon, dan --perangkat wajib diisi untuk --customer add.", "merah"))
                    return 2
                email_val = args.email or ""
                alamat_val = args.alamat or ""
                catatan_val = args.catatan or ""
                err_k = validasi_kode_customer(args.kode, db=db) if args.kode else None
                err_t = validasi_telepon(args.telepon)
                err_e = validasi_email(email_val)
                if err_k or err_t or err_e:
                    print(warna(f"Error: {err_k or err_t or err_e}", "merah"))
                    return 2
                try:
                    c = db.tambah_customer(args.nama, args.telepon, args.perangkat, email_val, alamat_val, catatan_val, args.kode)
                    print(warna(f"Customer {c['kode']} ({c['nama']}) berhasil ditambahkan.", "hijau"))
                    return 0
                except (sqlite3.IntegrityError, ValueError) as err:
                    print(warna(f"Error: {err}", "merah"))
                    return 1
            if aksi == "update":
                if not args.kode:
                    print(warna("Error: --kode wajib diisi untuk --customer update.", "merah"))
                    return 2
                lama = db.ambil_customer(args.kode)
                if not lama:
                    print(warna(f"Error: Customer {args.kode} tidak ditemukan.", "merah"))
                    return 1
                nama = args.nama if args.nama is not None else lama["nama"]
                telepon = args.telepon if args.telepon is not None else lama["telepon"]
                perangkat = args.perangkat if args.perangkat is not None else lama["perangkat"]
                email = args.email if args.email is not None else lama["email"]
                alamat = args.alamat if args.alamat is not None else lama["alamat"]
                catatan = args.catatan if args.catatan is not None else lama["catatan"]
                if not nama.strip() or not perangkat.strip():
                    print(warna("Error: --nama dan --perangkat tidak boleh kosong.", "merah"))
                    return 2
                err_t = validasi_telepon(telepon)
                err_e = validasi_email(email)
                if err_t or err_e:
                    print(warna(f"Error: {err_t or err_e}", "merah"))
                    return 2
                db.ubah_customer(lama["kode"], nama, telepon, perangkat, email, alamat, catatan)
                print(warna(f"Customer {lama['kode']} berhasil diperbarui.", "hijau"))
                return 0
            if aksi == "delete":
                if not args.kode:
                    print(warna("Error: --kode wajib diisi untuk --customer delete.", "merah"))
                    return 2
                if db.hapus_customer(args.kode):
                    print(warna(f"Customer {normal_kode(args.kode, 'C', 2)} berhasil dihapus.", "hijau"))
                    return 0
                print(warna(f"Error: Customer {args.kode} tidak ditemukan.", "merah"))
                return 1
            if aksi == "export":
                path = args.out or os.path.join(folder_ekspor_default(db), "data_customer_v9.csv")
                rows = db.daftar_customer()
                try:
                    ekspor_csv(
                        path,
                        ["kode", "nama", "telepon", "email", "alamat", "perangkat", "catatan", "dibuat_pada", "diperbarui_pada"],
                        [[r[k] for k in ("kode", "nama", "telepon", "email", "alamat", "perangkat", "catatan", "dibuat_pada", "diperbarui_pada")] for r in rows],
                    )
                    print(warna(f"Berhasil mengekspor {len(rows)} customer ke {path}", "hijau"))
                    return 0
                except OSError as err:
                    print(warna(f"Gagal ekspor CSV: {err}", "merah"))
                    return 1

        if args.diagnosa is not None:
            valid = {r["kode"] for r in db.q("SELECT kode FROM gejala")}
            fakta, salah = parse_input_cepat(args.diagnosa, valid)
            if salah:
                print(warna(f"Error input gejala tidak valid: {', '.join(salah)}", "merah"))
                return 2
            terpilih = {k: v for k, v in fakta.items() if v > 0}
            if not terpilih:
                print(warna("Error: Minimal satu gejala harus memiliki tingkat keyakinan 1 sampai 5.", "merah"))
                return 2
            customer = None
            if args.customer_kode:
                customer = db.ambil_customer(args.customer_kode)
                if not customer:
                    print(warna(f"Error: Customer {args.customer_kode} tidak ditemukan.", "merah"))
                    return 1
            hasil_rule, hasil = inferensi(db, terpilih)
            tampil_hasil(hasil_rule, hasil, customer=customer, interaktif=False)
            if args.simpan or customer:
                lap = buat_laporan(db, terpilih, hasil_rule, hasil, customer=customer)
                rid = simpan_riwayat(db, customer, terpilih, hasil, lap)
                print(warna(f"Tersimpan ke riwayat (ID #{rid}).", "hijau"))
            return 0

        if args.riwayat:
            aksi = args.riwayat
            if aksi == "list":
                if args.customer_kode:
                    ck = normal_kode(args.customer_kode, "C", 2)
                    rows = [dict(r) for r in db.q(
                        "SELECT id, waktu, customer_kode, nama_customer, diagnosis_utama, cf_utama "
                        "FROM riwayat WHERE customer_kode=? ORDER BY id DESC", (ck,)
                    )]
                else:
                    rows = [dict(r) for r in db.q(
                        "SELECT id, waktu, customer_kode, nama_customer, diagnosis_utama, cf_utama "
                        "FROM riwayat ORDER BY id DESC"
                    )]
                for r in rows:
                    r["cf"] = f"{(r['cf_utama'] or 0) * 100:.2f}%"
                    r["cust"] = f"{r['customer_kode']} - {r['nama_customer']}" if r["customer_kode"] else r["nama_customer"]
                tabel(rows, [("id", "ID", "r"), ("waktu", "Waktu", "l"), ("cust", "Customer", "l"),
                             ("diagnosis_utama", "Diagnosis Utama", "l"), ("cf", "CF", "r")], nomor=False, judul="Riwayat Diagnosa")
                return 0
            if aksi == "detail":
                if not args.id:
                    print(warna("Error: --id wajib diisi untuk --riwayat detail.", "merah"))
                    return 2
                rows = db.q("SELECT waktu, laporan FROM riwayat WHERE id=?", (args.id,))
                if not rows:
                    print(warna(f"Error: Riwayat #{args.id} tidak ditemukan.", "merah"))
                    return 1
                judul_kotak(f"Detail Riwayat #{args.id} - {rows[0]['waktu']}")
                print(rows[0]["laporan"])
                return 0
            if aksi == "delete":
                if not args.id:
                    print(warna("Error: --id wajib diisi untuk --riwayat delete.", "merah"))
                    return 2
                cur = db.x("DELETE FROM riwayat WHERE id=?", (args.id,))
                if cur.rowcount:
                    print(warna(f"Riwayat #{args.id} dihapus.", "hijau"))
                    return 0
                print(warna(f"Error: Riwayat #{args.id} tidak ditemukan.", "merah"))
                return 1
            if aksi == "export":
                path = args.out or os.path.join(folder_ekspor_default(db), "riwayat_diagnosis_v9.csv")
                data_csv = db.q(
                    "SELECT id, waktu, customer_kode, nama_customer, perangkat, diagnosis_utama, cf_utama, input "
                    "FROM riwayat ORDER BY id"
                )
                try:
                    ekspor_csv(
                        path,
                        ["id", "waktu", "customer_kode", "nama_customer", "perangkat", "diagnosis_utama", "cf_utama", "input"],
                        [list(r) for r in data_csv],
                    )
                    print(warna(f"Berhasil diekspor ke {path}", "hijau"))
                    return 0
                except OSError as err:
                    print(warna(f"Gagal ekspor CSV: {err}", "merah"))
                    return 1
    return 0


# %% main
if __name__ == "__main__":
    try:
        sys.exit(jalankan_argumen())
    except KeyboardInterrupt:
        print("\nProgram dihentikan dengan aman.")
        sys.exit(0)
