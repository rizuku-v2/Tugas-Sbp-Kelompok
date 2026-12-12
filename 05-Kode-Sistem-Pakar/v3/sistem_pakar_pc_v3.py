"""
Sistem Pakar Identifikasi Kerusakan Komponen PC (v3)
Metode    : Forward Chaining + Certainty Factor
Database  : SQLite (pakar_pc.db, dibuat otomatis di folder file ini)
Antarmuka : GUI Tkinter bila tersedia; jika tidak, otomatis mode konsol dengan pemandu.
Jalankan  : python sistem_pakar_pc_v3.py        (tambah --cli untuk paksa mode konsol)
"""
# %% impor
import csv
import json
import os
import re
import shutil
import sqlite3
import sys
import textwrap
from datetime import datetime

try:
    import tkinter as tk
    from tkinter import ttk, messagebox, filedialog
except ImportError:
    tk = None

if os.name == "nt":
    os.system("")  # aktifkan warna ANSI di Windows
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pakar_pc.db")
LEBAR = min(max(shutil.get_terminal_size((90, 24)).columns, 70), 110) if sys.stdout.isatty() else 90

# %% skala
SKALA_CF = {
    "Tidak": 0.0,
    "Ragu-ragu": 0.4,
    "Cukup yakin": 0.6,
    "Hampir pasti": 0.8,
    "Pasti": 1.0,
}


def urut_alami(kode):
    m = re.match(r"([A-Za-z]*)(\d+)", str(kode))
    return (m.group(1), int(m.group(2))) if m else (str(kode), 0)


# ---------------------------------------------------------------- DATABASE


# %% skema
SKEMA = """
CREATE TABLE IF NOT EXISTS gejala(
    kode TEXT PRIMARY KEY,
    nama TEXT NOT NULL,
    kategori TEXT NOT NULL DEFAULT 'Ya / Tidak',
    sumber TEXT NOT NULL DEFAULT 'Asli'
);
CREATE TABLE IF NOT EXISTS diagnosis(
    kode TEXT PRIMARY KEY,
    nama TEXT NOT NULL,
    pengujian TEXT DEFAULT '',
    solusi TEXT DEFAULT '',
    pencegahan TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS rule(
    kode TEXT PRIMARY KEY,
    diagnosis_kode TEXT NOT NULL
        REFERENCES diagnosis(kode) ON DELETE CASCADE ON UPDATE CASCADE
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
    PRIMARY KEY(diagnosis_kode, gejala_kode)
);
CREATE TABLE IF NOT EXISTS riwayat(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    waktu TEXT NOT NULL,
    pengguna TEXT,
    input TEXT NOT NULL,
    diagnosis_utama TEXT,
    cf_utama REAL,
    laporan TEXT
);
"""


# %% data
GEJALA = [
    ("G01", "PC tidak menyala sama sekali (tidak ada lampu indikator atau kipas berputar)", "Asli"),
    ("G02", "PC menyala (kipas berputar) tetapi tidak ada tampilan di monitor", "Asli"),
    ("G03", "Terdengar bunyi beep berulang saat proses booting", "Asli"),
    ("G04", "Muncul layar biru (Blue Screen of Death) berulang kali", "Asli"),
    ("G05", "PC restart atau mati sendiri secara tiba-tiba", "Asli"),
    ("G06", "Terdengar bunyi klik/berdecit dari harddisk dan booting atau loading file sangat lambat", "Asli"),
    ("G07", 'Muncul pesan "No bootable device" atau "Operating system not found"', "Asli"),
    ("G08", "Tampilan layar bergaris, berkedip, atau muncul artefak warna (glitch)", "Asli"),
    ("G09", "Suhu CPU/GPU sangat tinggi dan kipas berputar sangat kencang", "Asli"),
    ("G10", "Aplikasi sering crash/hang, terutama pada beban grafis atau tugas berat", "Asli"),
    ("G11", "Jam dan tanggal sistem/BIOS kembali ke pengaturan awal setiap PC dimatikan", "Tambahan"),
    ("G12", "Tercium bau terbakar atau casing PSU terasa sangat panas", "Tambahan"),
    ("G13", "Harddisk/SSD tidak terdeteksi di BIOS", "Tambahan"),
    ("G14", "Suhu CPU sangat tinggi (di atas 85 C) saat beban ringan atau idle", "Tambahan"),
    ("G15", "Suhu GPU sangat tinggi (di atas 85 C) saat beban grafis", "Tambahan"),
    ("G16", "Bunyi beep tetap muncul walau RAM dan VGA sudah diuji dan dinyatakan normal", "Tambahan"),
    ("G17", "Layar biru atau error muncul setelah instal/update driver atau software", "Tambahan"),
    ("G18", "Kipas CPU tidak berputar atau berputar sangat lambat", "Tambahan"),
]

# kode, nama, pengujian, solusi, pencegahan
DIAGNOSIS = [
    ("K01", "Power Supply (PSU) rusak",
     "Cek kabel dan stop kontak, uji PSU lain",
     "Periksa kabel power, uji dengan PSU lain, ganti PSU.",
     "Gunakan PSU 80 Plus dan stabilizer/UPS."),
    ("K02", "RAM rusak atau tidak terpasang dengan benar",
     "MemTest86, uji RAM satu per satu",
     "Lepas-pasang ulang RAM, bersihkan kontak, uji satu per satu, ganti RAM.",
     "Pasang RAM sampai klip terkunci, jaga dari debu."),
    ("K03", "Harddisk/SSD rusak (bad sector atau kerusakan fisik)",
     "CrystalDiskInfo (S.M.A.R.T.)",
     "Backup data segera, cek S.M.A.R.T., ganti harddisk/SSD.",
     "Backup rutin, hindari guncangan, matikan PC dengan benar."),
    ("K04", "VGA/GPU rusak",
     "Uji VGA di PC lain, cek konektor PCIe",
     "Install ulang driver, bersihkan kipas dan heatsink VGA, ganti VGA.",
     "Bersihkan debu berkala, jaga airflow casing."),
    ("K05", "Motherboard rusak",
     "Reset CMOS, cek kapasitor menggembung",
     "Servis atau ganti motherboard.",
     "Gunakan PSU stabil, jangan pasang komponen saat listrik menyala."),
    ("K06", "Processor (CPU) overheat akibat pendingin tidak optimal",
     "HWMonitor, cek putaran kipas",
     "Bersihkan heatsink dan kipas CPU, ganti thermal paste, ganti kipas/cooler.",
     "Ganti thermal paste tiap 1 sampai 2 tahun, pantau suhu."),
    ("K07", "Baterai CMOS lemah atau habis",
     "Cek tegangan baterai",
     "Ganti baterai CR2032, atur ulang jam dan BIOS.",
     "Ganti baterai tiap 3 sampai 5 tahun."),
    ("K08", "Sistem operasi atau driver bermasalah",
     "Safe Mode, sfc /scannow",
     "Boot Safe Mode, System Restore, sfc /scannow, instal ulang Windows bila perlu.",
     "Gunakan driver resmi, buat restore point sebelum update."),
]

RULES = [
    ("R1", "K01", ["G01", "G05"]),
    ("R2", "K02", ["G02", "G03", "G04"]),
    ("R3", "K03", ["G06", "G07"]),
    ("R4", "K04", ["G08", "G09", "G10", "G15"]),
    ("R5", "K05", ["G02", "G05", "G16"]),
    ("R6", "K06", ["G09", "G14", "G05", "G04"]),
    ("R7", "K01", ["G01", "G12"]),
    ("R8", "K03", ["G13", "G07"]),
    ("R9", "K06", ["G14", "G18"]),
    ("R10", "K07", ["G11", "G03"]),
    ("R11", "K08", ["G04", "G17"]),
]

BOBOT = {
    "K01": {"G01": 0.6, "G05": 0.5, "G12": 0.9},
    "K02": {"G02": 0.6, "G03": 0.8, "G04": 0.7},
    "K03": {"G06": 0.8, "G07": 0.7, "G13": 0.9},
    "K04": {"G08": 0.8, "G09": 0.5, "G10": 0.5, "G15": 0.7},
    "K05": {"G02": 0.5, "G05": 0.5, "G16": 0.9},
    "K06": {"G09": 0.5, "G14": 0.8, "G05": 0.5, "G04": 0.4, "G18": 0.9},
    "K07": {"G11": 0.9, "G03": 0.4},
    "K08": {"G04": 0.5, "G17": 0.9},
}


# %% database
class Database:
    def __init__(self, path=DB_PATH):
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.executescript(SKEMA)
        self.con.execute("PRAGMA foreign_keys = ON")
        if self.q("SELECT COUNT(*) AS n FROM gejala")[0]["n"] == 0:
            self.isi_awal()

    def q(self, sql, args=()):
        return self.con.execute(sql, args).fetchall()

    def x(self, sql, args=()):
        with self.con:
            return self.con.execute(sql, args)

    def isi_awal(self):
        with self.con:
            for k, n, s in GEJALA:
                self.con.execute("INSERT INTO gejala VALUES(?,?,?,?)", (k, n, "Ya / Tidak", s))
            for d in DIAGNOSIS:
                self.con.execute("INSERT INTO diagnosis VALUES(?,?,?,?,?)", d)
            for r, d, gl in RULES:
                self.con.execute("INSERT INTO rule VALUES(?,?)", (r, d))
                for g in gl:
                    self.con.execute("INSERT INTO rule_gejala VALUES(?,?)", (r, g))
            for d, gd in BOBOT.items():
                for g, cf in gd.items():
                    self.con.execute("INSERT INTO bobot_cf VALUES(?,?,?)", (d, g, cf))


# %% inferensi
# ---------------------------------------------------------- MESIN INFERENSI
def gabung_cf(cf_lama, cf_baru):
    return cf_lama + cf_baru * (1 - cf_lama)


def inferensi(db, fakta):
    """fakta: {kode_gejala: cf_pengguna}. Mengembalikan (hasil_rule, hasil_diagnosis)."""
    fakta = {k: v for k, v in fakta.items() if v > 0}

    # langkah 3-4: pencocokan rule (penuh / sebagian)
    hasil_rule = []
    for r in sorted(db.q("SELECT kode, diagnosis_kode FROM rule"), key=lambda r: urut_alami(r["kode"])):
        gl = sorted((x["gejala_kode"] for x in db.q(
            "SELECT gejala_kode FROM rule_gejala WHERE rule_kode=?", (r["kode"],))), key=urut_alami)
        cocok = [g for g in gl if g in fakta]
        if not cocok:
            continue
        penuh = len(cocok) == len(gl)
        hasil_rule.append({
            "rule": r["kode"], "diagnosis": r["diagnosis_kode"], "gejala": gl,
            "cocok": len(cocok), "total": len(gl), "penuh": penuh,
            "persen": round(len(cocok) / len(gl) * 100),
        })

    # langkah 5-6: CF gabungan tiap diagnosis
    hasil = []
    for d in db.q("SELECT kode, nama, pengujian, solusi, pencegahan FROM diagnosis"):
        bobot = sorted(db.q("SELECT gejala_kode, cf FROM bobot_cf WHERE diagnosis_kode=?", (d["kode"],)),
                       key=lambda b: urut_alami(b["gejala_kode"]))
        langkah, cf = [], 0.0
        for b in bobot:
            g = b["gejala_kode"]
            if g not in fakta:
                continue
            cf_gejala = b["cf"] * fakta[g]
            sebelum = cf
            cf = gabung_cf(cf, cf_gejala) if langkah else cf_gejala
            langkah.append({"gejala": g, "cf_pakar": b["cf"], "cf_user": fakta[g],
                            "cf_gejala": cf_gejala, "sebelum": sebelum if len(langkah) else None,
                            "gabungan": cf})
        if not langkah:
            continue
        hasil.append({
            "kode": d["kode"], "nama": d["nama"], "pengujian": d["pengujian"],
            "solusi": d["solusi"], "pencegahan": d["pencegahan"],
            "cf": cf, "persen": cf * 100, "cocok": len(langkah), "langkah": langkah,
            "rule_penuh": any(r["penuh"] and r["diagnosis"] == d["kode"] for r in hasil_rule),
        })
    hasil.sort(key=lambda h: (round(h["cf"], 6), h["cocok"]), reverse=True)
    return hasil_rule, hasil


def buat_laporan(db, fakta, hasil_rule, hasil):
    nama_g = {g["kode"]: g["nama"] for g in db.q("SELECT kode, nama FROM gejala")}
    skala_balik = {v: k for k, v in SKALA_CF.items()}
    L = ["GEJALA YANG DIPILIH"]
    for k in sorted(fakta, key=urut_alami):
        if fakta[k] > 0:
            L.append(f"  {k} ({skala_balik.get(fakta[k], fakta[k])}) - {nama_g.get(k, '')}")

    L += ["", "PENCOCOKAN RULE"]
    if not hasil_rule:
        L.append("  Tidak ada rule yang cocok.")
    for r in hasil_rule:
        status = "Terpenuhi penuh" if r["penuh"] else f"Sebagian ({r['persen']}%)"
        L.append(f"  {r['rule']:<4} -> {r['diagnosis']} | {', '.join(r['gejala'])} | "
                 f"{r['cocok']} dari {r['total']} | {status}")

    L += ["", "PERHITUNGAN CF"]
    for h in hasil:
        L.append(f"  {h['kode']} - {h['nama']}")
        for s in h["langkah"]:
            L.append(f"    {s['gejala']}: {s['cf_pakar']:.2f} x {s['cf_user']:.2f} = {s['cf_gejala']:.3f}")
            if s["sebelum"] is not None:
                L.append(f"      gabungan: {s['sebelum']:.3f} + {s['cf_gejala']:.3f} x "
                         f"(1 - {s['sebelum']:.3f}) = {s['gabungan']:.3f}")
        L.append(f"    CF akhir = {h['cf']:.3f} ({h['persen']:.1f}%)")

    L.append("")
    if not hasil:
        L += ["HASIL DIAGNOSIS (K00)", "  Tidak ada kerusakan komponen yang terdeteksi dari gejala yang dipilih."]
        return "\n".join(L)

    u = hasil[0]
    L += ["DIAGNOSIS UTAMA",
          f"  {u['kode']} - {u['nama']}",
          f"  Keyakinan : {u['persen']:.1f}%"
          + ("  (rule terpenuhi penuh)" if u["rule_penuh"] else "  (rule terpenuhi sebagian)"),
          f"  Pengujian : {u['pengujian']}",
          f"  Solusi    : {u['solusi']}",
          f"  Pencegahan: {u['pencegahan']}"]
    if len(hasil) > 1:
        L += ["", "DIAGNOSIS ALTERNATIF"]
        for h in hasil[1:]:
            L.append(f"  {h['kode']} - {h['nama']} ({h['persen']:.1f}%)")
            L.append(f"    Solusi: {h['solusi']}")
    return "\n".join(L)


def simpan_riwayat(db, pengguna, fakta, hasil, laporan):
    utama = f"{hasil[0]['kode']} - {hasil[0]['nama']}" if hasil else "K00 - Tidak terdeteksi"
    cf = hasil[0]["cf"] if hasil else 0.0
    db.x("INSERT INTO riwayat(waktu, pengguna, input, diagnosis_utama, cf_utama, laporan) VALUES(?,?,?,?,?,?)",
         (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), pengguna,
          json.dumps({k: v for k, v in fakta.items() if v > 0}), utama, cf, laporan))


# %% panduan
PANDUAN = """CARA MEMAKAI SISTEM PAKAR KERUSAKAN PC

UNTUK APA?
Sistem ini membantu menebak komponen PC yang rusak (PSU, RAM, harddisk/SSD, VGA, motherboard, processor, baterai CMOS, atau sistem operasi/driver) berdasarkan gejala yang Anda alami.

LANGKAH MEMAKAI (PENGGUNA BIASA)
1. Pilih menu Diagnosa.
2. Jawab pertanyaan gejala satu per satu sesuai kondisi PC Anda saat ini. Pilihan jawaban:
   - Tidak (0)        : gejala itu tidak terjadi
   - Ragu-ragu (1)    : mungkin terjadi, Anda tidak yakin
   - Cukup yakin (2)  : sepertinya terjadi
   - Hampir pasti (3) : hampir pasti terjadi
   - Pasti (4)        : jelas terjadi dan Anda melihat/mendengarnya sendiri
3. Periksa ringkasan jawaban, lalu lanjutkan diagnosa.
4. Baca hasilnya: diagnosis utama, persentase keyakinan, pengujian, solusi, dan pencegahan.

CARA MEMBACA PERSENTASE KEYAKINAN
- 80% sampai 100% : sangat yakin
- 60% sampai 79%  : yakin
- 40% sampai 59%  : kemungkinan, perlu dicek lebih lanjut
- di bawah 40%    : lemah, jawab gejala lain atau periksa manual

TIPS
- Jawab Pasti hanya untuk gejala yang benar-benar Anda lihat atau dengar.
- Makin lengkap gejala yang dijawab, makin akurat hasilnya.
- Hasil adalah perkiraan. Lakukan pengujian pada kolom Pengujian sebelum mengganti komponen.
- Jika tercium bau terbakar, matikan PC dan cabut kabel listrik terlebih dahulu.

MENU LAIN
- Riwayat : melihat, menghapus, atau mengekspor hasil diagnosa sebelumnya.
- Kelola basis pengetahuan (pakar/admin): mengubah data gejala, diagnosis, rule, dan bobot CF. Perubahan di sini memengaruhi hasil diagnosa, jadi pemula sebaiknya tidak mengubahnya tanpa arahan pakar.

CATATAN
- Mode konsol: ketik batal pada isian apa pun untuk membatalkan.
- Data tersimpan otomatis di file pakar_pc.db.
"""


# %% konsol
# ------------------------------------------------------------ TAMPILAN KONSOL
WARNA = bool((sys.stdout.isatty() or "ipykernel" in sys.modules) and not os.environ.get("NO_COLOR"))
_GAYA = {"tebal": "1", "merah": "31", "hijau": "32", "kuning": "33", "cyan": "36", "abu": "90"}
LEVEL = {"0": 0.0, "1": 0.4, "2": 0.6, "3": 0.8, "4": 1.0}
NAMA_LEVEL = {v: k for k, v in SKALA_CF.items()}


class Batal(Exception):
    pass


def warna(teks, *gaya):
    if not WARNA or not gaya:
        return str(teks)
    return f"\033[{';'.join(_GAYA[g] for g in gaya)}m{teks}\033[0m"


def judul_kotak(teks, gaya=("tebal", "cyan")):
    dalam = LEBAR - 2
    print(warna("╔" + "═" * dalam + "╗", *gaya))
    for baris in textwrap.wrap(teks, dalam - 2) or [""]:
        print(warna("║", *gaya) + " " + warna(baris.ljust(dalam - 2), "tebal") + " " + warna("║", *gaya))
    print(warna("╚" + "═" * dalam + "╝", *gaya))


def bar(persen, panjang=20):
    isi = round(max(0, min(100, persen)) / 100 * panjang)
    return "█" * isi + "░" * (panjang - isi)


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


def tabel(baris, kolom, nomor=True, judul=None):
    """baris: list dict. kolom: list (kunci, judul kolom, rata 'l'/'r'/'c')."""
    if judul:
        print(warna(judul, "tebal"))
    if not baris:
        print(warna("  (belum ada data)", "abu"))
        return
    kolom = ([("_no", "No", "r")] if nomor else []) + list(kolom)
    data = []
    for i, b in enumerate(baris, 1):
        data.append([str(i) if k == "_no" else ("" if b.get(k) is None else str(b[k])) for k, _, _ in kolom])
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
        return kiri + tengah.join("─" * (x + 2) for x in lebar) + kanan

    def cetak(sel, tebal=False):
        for t in range(max(len(s) for s in sel)):
            bagian = []
            for j, s in enumerate(sel):
                teks = s[t] if t < len(s) else ""
                rata = kolom[j][2]
                teks = teks.rjust(lebar[j]) if rata == "r" else teks.center(lebar[j]) if rata == "c" else teks.ljust(lebar[j])
                bagian.append(warna(teks, "tebal", "cyan") if tebal else teks)
            print("│ " + " │ ".join(bagian) + " │")

    print(pagar("┌", "┬", "┐"))
    cetak([[k[1]] for k in kolom], tebal=True)
    print(pagar("├", "┼", "┤"))
    for i, r in enumerate(bungkus):
        cetak(r)
        if banyak_baris and i < len(bungkus) - 1:
            print(pagar("├", "┼", "┤"))
    print(pagar("└", "┴", "┘"))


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
    print(f"  {warna('[0]', 'tebal', 'cyan')} {kembali}")
    while True:
        p = input(warna("\nPilih nomor menu: ", "tebal")).strip()
        if p.isdigit() and 0 <= int(p) <= len(opsi):
            return int(p)
        print(warna(f"  Pilihan tidak valid. Ketik angka 0 sampai {len(opsi)}.", "merah"))


def tanya(teks, default=None, bantuan=None, wajib=True):
    if bantuan:
        for t in textwrap.wrap(bantuan, LEBAR - 4):
            print(warna("  " + t, "abu"))
    d = "" if default is None else str(default)
    if d:
        sufiks = f" [{d[:40] + '...' if len(d) > 40 else d}]"
    else:
        sufiks = "" if wajib else " (boleh dikosongkan)"
    while True:
        v = input(f"  {warna(teks, 'tebal')}{sufiks}: ").strip()
        if v.lower() == "batal":
            raise Batal()
        if v:
            return v
        if default is not None:
            return d
        if not wajib:
            return ""
        print(warna("  Isian ini wajib diisi (atau ketik 'batal').", "merah"))


def yakin(teks):
    return input(f"  {teks} (y/n): ").strip().lower() in ("y", "ya")


def normal_kode(teks, prefix, pad):
    t = teks.strip().upper()
    if t.isdigit():
        return f"{prefix}{int(t):0{pad}d}"
    m = re.fullmatch(prefix + r"0*(\d+)", t)
    return f"{prefix}{int(m.group(1)):0{pad}d}" if m else t


def kode_berikut(db, tabel_db, prefix, pad):
    nomor = [urut_alami(r["kode"])[1] for r in db.q(f"SELECT kode FROM {tabel_db}")]
    return normal_kode(str(max(nomor, default=0) + 1), prefix, pad)


def daftar_ref(db, tabel_db):
    return sorted((dict(r) for r in db.q(f"SELECT kode, nama FROM {tabel_db}")),
                  key=lambda r: urut_alami(r["kode"]))


def pilih_ref(db, tabel_db, label, prefix, pad, jamak=False, default=None):
    rows = daftar_ref(db, tabel_db)
    tabel(rows, [("kode", "Kode", "l"), ("nama", "Keterangan", "l")], nomor=False)
    ada = {r["kode"] for r in rows}
    bantuan = "Ketik kode atau angkanya saja" + (", pisahkan dengan koma. Contoh: 1,5,12" if jamak else ". Contoh: 2")
    while True:
        v = tanya(label, default=default, bantuan=bantuan)
        pecah = [x for x in v.split(",") if x.strip()] if jamak else [v]
        kode = sorted({normal_kode(x, prefix, pad) for x in pecah}, key=urut_alami)
        salah = [k for k in kode if k not in ada]
        if kode and not salah:
            return kode if jamak else kode[0]
        print(warna(f"  Kode tidak ditemukan: {', '.join(salah) or v}. Lihat daftar di atas.", "merah"))


def pilih_baris(rows):
    while True:
        v = tanya("Nomor baris yang dipilih", bantuan="Lihat kolom 'No' pada tabel di atas.")
        if v.isdigit() and 1 <= int(v) <= len(rows):
            return rows[int(v) - 1]
        print(warna(f"  Masukkan angka 1 sampai {len(rows)}.", "merah"))


# ------------------------------------------------------------ KELOLA DATA (CRUD)
ENTITAS = {
    "gejala": dict(
        judul="Data Gejala", tabel="gejala", pk=["kode"],
        tampil=[("kode", "Kode", "l"), ("nama", "Gejala", "l"), ("sumber", "Sumber", "l")],
        isian=[dict(nama="kode", label="Kode gejala", jenis="kode", prefix="G", pad=2,
                    bantuan="Tekan Enter untuk memakai kode otomatis."),
               dict(nama="nama", label="Isi gejala", jenis="teks", wajib=True,
                    bantuan="Tulis kondisi yang bisa dilihat/didengar pengguna. Contoh: Monitor menampilkan garis-garis."),
               dict(nama="sumber", label="Sumber (Asli/Tambahan)", jenis="pilih",
                    pilihan=["Asli", "Tambahan"], default="Tambahan")],
        tetap={"kategori": "Ya / Tidak"}, ubah=["nama", "sumber"],
        info="Agar gejala ini ikut diagnosa, hubungkan ke diagnosis lewat menu Bobot CF Pakar dan Basis Aturan.",
        peringatan="Rule dan bobot CF yang memakai gejala ini ikut terhapus."),
    "diagnosis": dict(
        judul="Data Diagnosis", tabel="diagnosis", pk=["kode"],
        tampil=[("kode", "Kode", "l"), ("nama", "Diagnosis", "l"), ("solusi", "Solusi", "l")],
        isian=[dict(nama="kode", label="Kode diagnosis", jenis="kode", prefix="K", pad=2,
                    bantuan="Tekan Enter untuk memakai kode otomatis."),
               dict(nama="nama", label="Nama kerusakan", jenis="teks", wajib=True,
                    bantuan="Contoh: Kipas casing rusak."),
               dict(nama="pengujian", label="Cara pengujian", jenis="teks"),
               dict(nama="solusi", label="Solusi perbaikan", jenis="teks", wajib=True),
               dict(nama="pencegahan", label="Cara pencegahan", jenis="teks")],
        ubah=["nama", "pengujian", "solusi", "pencegahan"],
        info="Agar diagnosis ini bisa muncul, tambahkan bobot CF dan rule untuknya.",
        peringatan="Rule dan bobot CF milik diagnosis ini ikut terhapus."),
    "bobot": dict(
        judul="Bobot CF Pakar", tabel="bobot_cf", pk=["diagnosis_kode", "gejala_kode"],
        sql=("SELECT b.diagnosis_kode, b.gejala_kode, b.cf, d.nama AS diagnosis, g.nama AS gejala "
             "FROM bobot_cf b JOIN diagnosis d ON d.kode=b.diagnosis_kode JOIN gejala g ON g.kode=b.gejala_kode"),
        tampil=[("diagnosis_kode", "Diag.", "l"), ("gejala_kode", "Gejala", "l"),
                ("gejala", "Isi gejala", "l"), ("cf", "CF", "r")],
        isian=[dict(nama="diagnosis_kode", label="Diagnosis", jenis="ref", ref="diagnosis", prefix="K", pad=2),
               dict(nama="gejala_kode", label="Gejala", jenis="ref", ref="gejala", prefix="G", pad=2),
               dict(nama="cf", label="Nilai CF pakar (0 sampai 1)", jenis="cf",
                    bantuan="Seberapa kuat gejala ini menunjukkan kerusakan: 0.1-0.4 lemah, 0.5-0.7 sedang, 0.8-1.0 kuat.")],
        ubah=["cf"], petunjuk="Bobot CF menentukan seberapa besar pengaruh sebuah gejala terhadap suatu diagnosis.",
        info="Bobot hanya berpengaruh bila gejala tersebut juga dipakai pada rule diagnosis yang sama.",
        peringatan=""),
}


def ambil_data(db, cfg):
    rows = [dict(r) for r in db.q(cfg.get("sql") or f"SELECT * FROM {cfg['tabel']}")]
    rows.sort(key=lambda r: tuple(urut_alami(r[c]) for c in cfg["pk"]))
    return rows


def tanya_isian(db, f, lama=None):
    j = f["jenis"]
    if j == "ref":
        pil = {"diagnosis": ("K", 2), "gejala": ("G", 2)}[f["ref"]]
        return pilih_ref(db, f["ref"], f["label"], *pil)
    if j == "kode":
        v = tanya(f["label"], default=kode_berikut(db, f.get("tabel_db", "gejala" if f["prefix"] == "G" else "diagnosis"),
                                                    f["prefix"], f["pad"]), bantuan=f.get("bantuan"))
        return normal_kode(v, f["prefix"], f["pad"])
    if j == "pilih":
        while True:
            v = tanya(f["label"], default=lama if lama is not None else f.get("default"),
                      bantuan="Pilihan: " + ", ".join(f["pilihan"]))
            cocok = [p for p in f["pilihan"] if p.lower() == v.lower()]
            if cocok:
                return cocok[0]
            print(warna("  Pilihan tidak valid.", "merah"))
    if j == "cf":
        while True:
            v = tanya(f["label"], default=lama, bantuan=f.get("bantuan"))
            try:
                x = float(v.replace(",", "."))
            except ValueError:
                x = -1
            if 0 <= x <= 1:
                return x
            print(warna("  CF harus berupa angka 0 sampai 1, contoh 0.8", "merah"))
    return tanya(f["label"], default=lama, bantuan=f.get("bantuan"), wajib=f.get("wajib", False))


def crud_cli(db, kunci):
    cfg = ENTITAS[kunci]
    where = " AND ".join(f"{c}=?" for c in cfg["pk"])
    while True:
        p = menu(cfg["judul"], [("Lihat data", "Tampilkan seluruh data dalam tabel."),
                                ("Tambah data", "Isi data baru, kode dibuat otomatis."),
                                ("Ubah data", "Pilih baris dari tabel, lalu ubah isinya."),
                                ("Hapus data", "Pilih baris dari tabel untuk dihapus.")],
                 petunjuk=cfg.get("petunjuk"))
        if p == 0:
            return
        try:
            rows = ambil_data(db, cfg)
            if p == 1:
                tabel(rows, cfg["tampil"], judul=cfg["judul"])
            elif p == 2:
                print(warna("Isi data baru. Ketik 'batal' kapan saja untuk membatalkan.", "abu"))
                d = {f["nama"]: tanya_isian(db, f) for f in cfg["isian"]}
                d.update(cfg.get("tetap", {}))
                cols = list(d)
                try:
                    db.x(f"INSERT INTO {cfg['tabel']}({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                         [d[c] for c in cols])
                    print(warna("  Data berhasil ditambahkan.", "hijau"))
                    print(warna("  Info: " + cfg["info"], "abu"))
                except sqlite3.IntegrityError:
                    print(warna("  Gagal: data dengan kunci yang sama sudah ada. Gunakan menu Ubah.", "merah"))
            elif p in (3, 4):
                if not rows:
                    print(warna("  Belum ada data.", "kuning"))
                    continue
                tabel(rows, cfg["tampil"])
                r = pilih_baris(rows)
                kunci_nilai = [r[c] for c in cfg["pk"]]
                if p == 3:
                    print(warna("Tekan Enter untuk mempertahankan nilai lama.", "abu"))
                    d = {f["nama"]: tanya_isian(db, f, lama=r[f["nama"]])
                         for f in cfg["isian"] if f["nama"] in cfg["ubah"]}
                    db.x(f"UPDATE {cfg['tabel']} SET {', '.join(c + '=?' for c in d)} WHERE {where}",
                         list(d.values()) + kunci_nilai)
                    print(warna("  Data berhasil diubah.", "hijau"))
                else:
                    if yakin(f"Hapus {' / '.join(map(str, kunci_nilai))}? {cfg['peringatan']}"):
                        db.x(f"DELETE FROM {cfg['tabel']} WHERE {where}", kunci_nilai)
                        print(warna("  Data berhasil dihapus.", "hijau"))
                    else:
                        print(warna("  Dibatalkan.", "kuning"))
        except Batal:
            print(warna("  Dibatalkan.", "kuning"))


def daftar_rule(db):
    nama_d = {r["kode"]: r["nama"] for r in db.q("SELECT kode, nama FROM diagnosis")}
    out = []
    for r in sorted(db.q("SELECT kode, diagnosis_kode FROM rule"), key=lambda r: urut_alami(r["kode"])):
        gl = sorted((x["gejala_kode"] for x in db.q(
            "SELECT gejala_kode FROM rule_gejala WHERE rule_kode=?", (r["kode"],))), key=urut_alami)
        out.append({"kode": r["kode"], "hasil": r["diagnosis_kode"], "gl": gl, "jika": " DAN ".join(gl),
                    "maka": f"{r['diagnosis_kode']} - {nama_d.get(r['diagnosis_kode'], '')}"})
    return out


KOLOM_RULE = [("kode", "Rule", "l"), ("jika", "JIKA (semua gejala ini terjadi)", "l"), ("maka", "MAKA", "l")]


def cek_bobot(db, diag, gl):
    kurang = [g for g in gl if not db.q(
        "SELECT 1 FROM bobot_cf WHERE diagnosis_kode=? AND gejala_kode=?", (diag, g))]
    if kurang:
        print(warna(f"  Peringatan: gejala {', '.join(kurang)} belum punya bobot CF untuk {diag}. "
                    "Tambahkan di menu Bobot CF Pakar agar ikut dihitung.", "kuning"))


def rule_cli(db):
    while True:
        p = menu("Basis Aturan (Rule)", [("Lihat rule", "Tampilkan semua aturan JIKA ... MAKA ..."),
                                         ("Tambah rule", "Buat aturan baru dari kumpulan gejala."),
                                         ("Ubah rule", "Ganti hasil diagnosis atau gejala sebuah rule."),
                                         ("Hapus rule", "Hapus rule yang dipilih.")],
                 petunjuk="Rule menyatakan: JIKA semua gejala tertentu terjadi, MAKA diagnosisnya adalah ...")
        if p == 0:
            return
        try:
            rows = daftar_rule(db)
            if p == 1:
                tabel(rows, KOLOM_RULE, judul="Basis Aturan")
            elif p == 2:
                kode = normal_kode(tanya("Kode rule", default=kode_berikut(db, "rule", "R", 0),
                                         bantuan="Tekan Enter untuk memakai kode otomatis."), "R", 0)
                diag = pilih_ref(db, "diagnosis", "Hasil rule (diagnosis)", "K", 2)
                gl = pilih_ref(db, "gejala", "Gejala penyusun rule", "G", 2, jamak=True)
                print(warna(f"\n  JIKA {' DAN '.join(gl)} MAKA {diag}", "tebal"))
                if not yakin("Simpan rule ini?"):
                    print(warna("  Dibatalkan.", "kuning"))
                    continue
                try:
                    with db.con:
                        db.con.execute("INSERT INTO rule VALUES(?,?)", (kode, diag))
                        for g in gl:
                            db.con.execute("INSERT INTO rule_gejala VALUES(?,?)", (kode, g))
                    print(warna("  Rule berhasil ditambahkan.", "hijau"))
                    cek_bobot(db, diag, gl)
                except sqlite3.IntegrityError:
                    print(warna(f"  Gagal: kode rule {kode} sudah dipakai.", "merah"))
            elif p in (3, 4):
                if not rows:
                    print(warna("  Belum ada rule.", "kuning"))
                    continue
                tabel(rows, KOLOM_RULE)
                r = pilih_baris(rows)
                if p == 3:
                    print(warna("Tekan Enter untuk mempertahankan nilai lama.", "abu"))
                    diag = pilih_ref(db, "diagnosis", "Hasil rule (diagnosis)", "K", 2, default=r["hasil"])
                    gl = pilih_ref(db, "gejala", "Gejala penyusun rule", "G", 2, jamak=True,
                                   default=",".join(r["gl"]))
                    with db.con:
                        db.con.execute("UPDATE rule SET diagnosis_kode=? WHERE kode=?", (diag, r["kode"]))
                        db.con.execute("DELETE FROM rule_gejala WHERE rule_kode=?", (r["kode"],))
                        for g in gl:
                            db.con.execute("INSERT INTO rule_gejala VALUES(?,?)", (r["kode"], g))
                    print(warna("  Rule berhasil diubah.", "hijau"))
                    cek_bobot(db, diag, gl)
                elif yakin(f"Hapus rule {r['kode']}?"):
                    db.x("DELETE FROM rule WHERE kode=?", (r["kode"],))
                    print(warna("  Rule berhasil dihapus.", "hijau"))
                else:
                    print(warna("  Dibatalkan.", "kuning"))
        except Batal:
            print(warna("  Dibatalkan.", "kuning"))


def ringkasan_data(db):
    isi = [("Gejala", "gejala"), ("Diagnosis", "diagnosis"), ("Rule", "rule"),
           ("Bobot CF", "bobot_cf"), ("Riwayat diagnosa", "riwayat")]
    tabel([{"a": n, "b": db.q(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"]} for n, t in isi],
          [("a", "Data", "l"), ("b", "Jumlah", "r")], nomor=False, judul="Ringkasan data")


def reset_pengetahuan(db):
    if not yakin("Semua gejala, diagnosis, rule, dan bobot CF akan dikembalikan ke data dokumen. Lanjut?"):
        print(warna("  Dibatalkan.", "kuning"))
        return
    with db.con:
        for t in ("rule_gejala", "rule", "bobot_cf", "diagnosis", "gejala"):
            db.con.execute(f"DELETE FROM {t}")
    db.isi_awal()
    print(warna("  Data pengetahuan dikembalikan ke bawaan.", "hijau"))


def kelola_cli(db):
    while True:
        p = menu("Kelola Basis Pengetahuan (Pakar/Admin)", [
            ("Data gejala", "Tambah, ubah, atau hapus daftar gejala."),
            ("Data diagnosis", "Kelola jenis kerusakan beserta solusi dan pencegahannya."),
            ("Basis aturan (rule)", "Kelola aturan JIKA gejala ... MAKA diagnosis ..."),
            ("Bobot CF pakar", "Atur pengaruh tiap gejala terhadap diagnosis."),
            ("Ringkasan data", "Lihat jumlah data yang tersimpan."),
            ("Kembalikan data bawaan", "Reset pengetahuan ke data pada dokumen (riwayat tidak dihapus).")],
            petunjuk="Perubahan di sini memengaruhi hasil diagnosa. Pemula sebaiknya tidak mengubah data tanpa arahan pakar.")
        if p == 0:
            return
        if p == 1:
            crud_cli(db, "gejala")
        elif p == 2:
            crud_cli(db, "diagnosis")
        elif p == 3:
            rule_cli(db)
        elif p == 4:
            crud_cli(db, "bobot")
        elif p == 5:
            ringkasan_data(db)
        elif p == 6:
            reset_pengetahuan(db)


# ------------------------------------------------------------ DIAGNOSA
def panduan_jawaban():
    print(warna("  Jawaban: ", "tebal") + "0 = Tidak   1 = Ragu-ragu   2 = Cukup yakin   3 = Hampir pasti   4 = Pasti")


def tanya_pemandu(gejala, fakta):
    n, i = len(gejala), 0
    print()
    print(warna("MODE PEMANDU", "tebal", "cyan") + " - jawab sesuai kondisi PC Anda saat ini.")
    panduan_jawaban()
    print(warna("  Enter = Tidak (atau pertahankan jawaban)  |  b = kembali  |  s = selesai  |  x = batal", "abu"))
    while i < n:
        g = gejala[i]
        sekarang = fakta.get(g["kode"], 0.0)
        print()
        print(warna(f"Pertanyaan {i + 1} dari {n}", "tebal", "cyan") + "  " + bar((i) / n * 100))
        for t in textwrap.wrap(f"{g['kode']}  {g['nama']}", LEBAR - 2):
            print(warna(t, "tebal"))
        v = input(f"  Apakah PC Anda mengalami ini? [{NAMA_LEVEL[sekarang]}]: ").strip().lower()
        if v in ("x", "batal"):
            raise Batal()
        if v == "s":
            break
        if v == "b":
            i = max(0, i - 1)
        elif v == "":
            i += 1
        elif v in LEVEL:
            fakta[g["kode"]] = LEVEL[v]
            i += 1
        else:
            print(warna("  Jawaban tidak valid. Ketik 0, 1, 2, 3, 4, b, s, atau x.", "merah"))
    return fakta


def tanya_cepat(gejala, fakta):
    print()
    print(warna("MODE CEPAT", "tebal", "cyan") + " - ketik kode gejala dan tingkat keyakinannya sekaligus.")
    tabel([{"kode": g["kode"], "nama": g["nama"]} for g in gejala],
          [("kode", "Kode", "l"), ("nama", "Gejala", "l")], nomor=False)
    panduan_jawaban()
    print(warna("  Format: kode=angka, pisahkan koma. Contoh: G02=4, G03=3, G04=2 (ketik 'batal' untuk keluar)", "abu"))
    valid = {g["kode"] for g in gejala}
    while True:
        teks = tanya("Gejala yang dialami")
        hasil, salah = {}, []
        for item in teks.split(","):
            if not item.strip():
                continue
            try:
                k, lv = (x.strip() for x in item.split("="))
                k = normal_kode(k, "G", 2)
                if k not in valid or lv not in LEVEL:
                    raise ValueError
                hasil[k] = LEVEL[lv]
            except ValueError:
                salah.append(item.strip())
        if salah:
            print(warna(f"  Isian tidak valid: {', '.join(salah)}. Pakai format G02=4 (kode dikenal, angka 0-4).", "merah"))
            continue
        return hasil


def tampil_hasil(hasil_rule, hasil):
    print()
    judul_kotak("HASIL DIAGNOSIS", ("tebal", "hijau"))
    if not hasil:
        print(warna("  Tidak ada kerusakan komponen yang terdeteksi dari gejala yang dipilih (K00).", "kuning"))
        return
    u = hasil[0]
    print(warna(f"{u['kode']} - {u['nama']}", "tebal", "hijau"))
    print(f"Keyakinan: {bar_warna(u['persen'])} {u['persen']:.1f}%  ({label_cf(u['persen'])})\n")
    rule_u = [r["rule"] for r in hasil_rule if r["diagnosis"] == u["kode"] and r["penuh"]]
    dasar = f"Rule {', '.join(rule_u)} terpenuhi penuh" if rule_u else "Rule terpenuhi sebagian (gejala belum lengkap)"
    tabel([{"a": "Dasar", "b": dasar}, {"a": "Pengujian", "b": u["pengujian"]},
           {"a": "Solusi", "b": u["solusi"]}, {"a": "Pencegahan", "b": u["pencegahan"]}],
          [("a", "Informasi", "l"), ("b", "Keterangan", "l")], nomor=False)
    if len(hasil) > 1:
        print()
        tabel([{"k": h["kode"], "n": h["nama"], "c": f"{h['persen']:.1f}%", "b": bar(h["persen"]),
                "g": h["cocok"]} for h in hasil],
              [("k", "Kode", "l"), ("n", "Kemungkinan komponen rusak", "l"), ("c", "CF", "r"),
               ("b", "Keyakinan", "l"), ("g", "Gejala cocok", "r")], judul="Semua kemungkinan (urut keyakinan)")
    print()
    tabel([{"r": r["rule"], "d": r["diagnosis"], "g": ", ".join(r["gejala"]), "c": f"{r['cocok']} dari {r['total']}",
            "s": "Terpenuhi penuh" if r["penuh"] else f"Sebagian ({r['persen']}%)"} for r in hasil_rule],
          [("r", "Rule", "l"), ("d", "Hasil", "l"), ("g", "Gejala rule", "l"), ("c", "Cocok", "c"),
           ("s", "Status", "l")], nomor=False, judul="Pencocokan rule (forward chaining)")
    print()
    if yakin("Tampilkan langkah perhitungan CF?"):
        for h in hasil:
            print()
            tabel([{"g": s["gejala"], "p": f"{s['cf_pakar']:.2f}", "u": f"{s['cf_user']:.2f}",
                    "x": f"{s['cf_gejala']:.3f}", "y": f"{s['gabungan']:.3f}"} for s in h["langkah"]],
                  [("g", "Gejala", "l"), ("p", "CF pakar", "r"), ("u", "CF pengguna", "r"),
                   ("x", "CF gejala", "r"), ("y", "CF gabungan", "r")], nomor=False,
                  judul=f"{h['kode']} - {h['nama']}  ->  {h['persen']:.1f}%")
    print(warna("\nCatatan: hasil adalah perkiraan sistem pakar. Lakukan pengujian sebelum mengganti komponen.", "abu"))


def diagnosa_cli(db):
    gejala = [dict(r) for r in sorted(db.q("SELECT kode, nama FROM gejala"), key=lambda r: urut_alami(r["kode"]))]
    if not gejala:
        print(warna("  Data gejala kosong. Isi dulu lewat menu Kelola basis pengetahuan.", "merah"))
        return
    p = menu("Diagnosa Kerusakan PC", [
        ("Mode pemandu (disarankan untuk pemula)",
         "Sistem menanyakan gejala satu per satu. Anda cukup menjawab angka 0 sampai 4."),
        ("Mode cepat",
         "Ketik kode gejala dan tingkat keyakinan sekaligus, contoh G02=4, G03=3. Cocok jika sudah tahu kode gejalanya.")],
        petunjuk="Siapkan kondisi PC Anda. Jawab sejujurnya, makin lengkap jawaban makin akurat hasilnya.")
    if p == 0:
        return
    fakta = {}
    try:
        while True:
            fakta = tanya_pemandu(gejala, fakta) if p == 1 else tanya_cepat(gejala, {})
            terpilih = {k: v for k, v in fakta.items() if v > 0}
            if not terpilih:
                print(warna("  Belum ada gejala yang dipilih. Minimal satu gejala harus dijawab 1 sampai 4.", "kuning"))
                if not yakin("Coba lagi?"):
                    return
                continue
            nama_g = {g["kode"]: g["nama"] for g in gejala}
            print()
            tabel([{"k": k, "n": nama_g.get(k, ""), "l": NAMA_LEVEL[v]} for k, v in sorted(terpilih.items(), key=lambda x: urut_alami(x[0]))],
                  [("k", "Kode", "l"), ("n", "Gejala yang dipilih", "l"), ("l", "Keyakinan", "l")], nomor=False,
                  judul="Ringkasan jawaban Anda")
            q = menu("Lanjutkan?", [("Diagnosa sekarang", "Proses jawaban dan tampilkan hasil."),
                                    ("Ubah jawaban", "Kembali menjawab pertanyaan.")], kembali="Batal")
            if q == 0:
                return
            if q == 1:
                break
        pengguna = tanya("Nama pengguna/PC (untuk catatan riwayat)", wajib=False)
    except Batal:
        print(warna("  Diagnosa dibatalkan.", "kuning"))
        return
    hasil_rule, hasil = inferensi(db, terpilih)
    simpan_riwayat(db, pengguna, terpilih, hasil, buat_laporan(db, terpilih, hasil_rule, hasil))
    tampil_hasil(hasil_rule, hasil)


# ------------------------------------------------------------ RIWAYAT
def riwayat_cli(db):
    while True:
        p = menu("Riwayat Diagnosa", [("Lihat daftar", "Daftar diagnosa yang pernah dilakukan."),
                                      ("Lihat detail", "Buka laporan lengkap satu diagnosa."),
                                      ("Hapus satu", "Hapus satu riwayat."),
                                      ("Hapus semua", "Kosongkan seluruh riwayat."),
                                      ("Ekspor CSV", "Simpan daftar riwayat ke file CSV (bisa dibuka di Excel).")])
        if p == 0:
            return
        try:
            rows = [dict(r) for r in db.q(
                "SELECT id, waktu, pengguna, diagnosis_utama, cf_utama FROM riwayat ORDER BY id DESC")]
            for r in rows:
                r["cf"] = f"{(r['cf_utama'] or 0) * 100:.1f}%"
            kolom = [("waktu", "Waktu", "l"), ("pengguna", "Pengguna", "l"),
                     ("diagnosis_utama", "Diagnosis utama", "l"), ("cf", "CF", "r")]
            if p == 1:
                tabel(rows, kolom, judul="Riwayat diagnosa")
            elif p in (2, 3):
                if not rows:
                    print(warna("  Belum ada riwayat.", "kuning"))
                    continue
                tabel(rows, kolom)
                r = pilih_baris(rows)
                if p == 2:
                    lap = db.q("SELECT laporan FROM riwayat WHERE id=?", (r["id"],))[0]["laporan"] or ""
                    print()
                    judul_kotak(f"Detail riwayat - {r['waktu']}")
                    print(lap)
                else:
                    db.x("DELETE FROM riwayat WHERE id=?", (r["id"],))
                    print(warna("  Riwayat dihapus.", "hijau"))
            elif p == 4:
                if yakin("Hapus seluruh riwayat?"):
                    db.x("DELETE FROM riwayat")
                    print(warna("  Seluruh riwayat dihapus.", "hijau"))
            elif p == 5:
                bawaan = os.path.join(os.path.dirname(DB_PATH), "riwayat_diagnosis.csv")
                path = tanya("Lokasi file CSV", default=bawaan)
                with open(path, "w", newline="", encoding="utf-8") as f:
                    wr = csv.writer(f)
                    wr.writerow(["id", "waktu", "pengguna", "diagnosis_utama", "cf_utama", "input"])
                    for r in db.q("SELECT id, waktu, pengguna, diagnosis_utama, cf_utama, input FROM riwayat ORDER BY id"):
                        wr.writerow(list(r))
                print(warna(f"  Berhasil diekspor ke {path}", "hijau"))
        except Batal:
            print(warna("  Dibatalkan.", "kuning"))


# ------------------------------------------------------------ MENU UTAMA
def jalankan_cli(db=None):
    db = db or Database()
    print()
    judul_kotak("SISTEM PAKAR IDENTIFIKASI KERUSAKAN KOMPONEN PC")
    print("Metode: Forward Chaining + Certainty Factor")
    print(warna("Baru pertama kali? Pilih [3] Panduan, atau langsung pilih [1] Diagnosa dan ikuti pertanyaannya.", "abu"))
    try:
        while True:
            p = menu("MENU UTAMA", [
                ("Diagnosa kerusakan PC", "Jawab pertanyaan gejala; sistem menentukan komponen yang kemungkinan rusak beserta solusinya."),
                ("Riwayat diagnosa", "Lihat, hapus, atau ekspor hasil diagnosa sebelumnya."),
                ("Panduan penggunaan", "Cara memakai, arti tingkat keyakinan, dan cara membaca hasil."),
                ("Kelola basis pengetahuan", "Khusus pakar/admin: ubah data gejala, diagnosis, rule, dan bobot CF.")],
                kembali="Keluar")
            if p == 0:
                print("\nTerima kasih. Data tersimpan di " + DB_PATH)
                return
            if p == 1:
                diagnosa_cli(db)
            elif p == 2:
                riwayat_cli(db)
            elif p == 3:
                print()
                judul_kotak("PANDUAN PENGGUNAAN")
                print(PANDUAN)
            elif p == 4:
                kelola_cli(db)
    except (KeyboardInterrupt, EOFError):
        print("\nProgram dihentikan.")


# %% gui
if tk is not None:
    # ---------------------------------------------------------------------- GUI
    def _angka_cf(teks):
        try:
            v = float(teks.replace(",", "."))
        except ValueError:
            return None
        return v if 0 <= v <= 1 else None


    class CrudTab(ttk.Frame):
        """Tab CRUD generik. kolom: list dict(nama, label, jenis, opsi, wajib, lebar)."""

        def __init__(self, master, db, tabel, kolom, pk):
            super().__init__(master)
            self.db, self.tabel, self.kolom, self.pk = db, tabel, kolom, pk
            self.pk_lama = None
            self.baris = {}

            nama_kolom = [k["nama"] for k in kolom]
            self.tree = ttk.Treeview(self, columns=nama_kolom, show="headings", height=10)
            for k in kolom:
                self.tree.heading(k["nama"], text=k["label"])
                self.tree.column(k["nama"], width=k.get("lebar", 120), anchor="w")
            sb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
            self.tree.configure(yscrollcommand=sb.set)
            self.tree.grid(row=0, column=0, sticky="nsew")
            sb.grid(row=0, column=1, sticky="ns")
            self.tree.bind("<<TreeviewSelect>>", self.pilih)

            form = ttk.Frame(self)
            form.grid(row=1, column=0, columnspan=2, sticky="ew", padx=6, pady=6)
            self.w = {}
            for i, k in enumerate(kolom):
                ttk.Label(form, text=k["label"]).grid(row=i, column=0, sticky="nw", padx=4, pady=2)
                if k["jenis"] == "teks":
                    w = tk.Text(form, height=3, width=70, wrap="word")
                elif k["jenis"] == "pilih":
                    w = ttk.Combobox(form, values=k["opsi"], state="readonly", width=67)
                elif k["jenis"] == "ref":
                    w = ttk.Combobox(form, state="readonly", width=67)
                else:
                    w = ttk.Entry(form, width=70)
                w.grid(row=i, column=1, sticky="w", pady=2)
                self.w[k["nama"]] = w

            bar = ttk.Frame(self)
            bar.grid(row=2, column=0, columnspan=2, sticky="w", padx=6, pady=(0, 6))
            for teks, cmd in (("Tambah", self.tambah), ("Ubah", self.ubah),
                              ("Hapus", self.hapus), ("Bersihkan", self.bersihkan)):
                ttk.Button(bar, text=teks, command=cmd).pack(side="left", padx=3)

            self.rowconfigure(0, weight=1)
            self.columnconfigure(0, weight=1)

        # -- util form
        def ambil(self, k):
            w = self.w[k["nama"]]
            if k["jenis"] == "teks":
                return w.get("1.0", "end").strip()
            if k["jenis"] == "ref":
                return w.get().split(" - ")[0].strip()
            return w.get().strip()

        def isi(self, k, nilai):
            w, nilai = self.w[k["nama"]], "" if nilai is None else str(nilai)
            if k["jenis"] == "teks":
                w.delete("1.0", "end")
                w.insert("1.0", nilai)
            elif k["jenis"] == "ref":
                w.set("")
                for v in w["values"]:
                    if v.startswith(nilai + " - "):
                        w.set(v)
                        break
            elif k["jenis"] == "pilih":
                w.set(nilai)
            else:
                w.delete(0, "end")
                w.insert(0, nilai)

        def nilai_form(self):
            data = {}
            for k in self.kolom:
                v = self.ambil(k)
                if k.get("wajib") and not v:
                    messagebox.showwarning("Validasi", f"{k['label']} wajib diisi.")
                    return None
                if k["jenis"] == "cf":
                    f = _angka_cf(v)
                    if f is None:
                        messagebox.showwarning("Validasi", f"{k['label']} harus angka 0 sampai 1.")
                        return None
                    v = f
                data[k["nama"]] = v
            return data

        # -- data
        def refresh(self):
            for k in self.kolom:
                if k["jenis"] == "ref":
                    self.w[k["nama"]]["values"] = [f"{a} - {b}" for a, b in k["opsi"](self.db)]
            cols = ", ".join(k["nama"] for k in self.kolom)
            rows = self.db.q(f"SELECT {cols} FROM {self.tabel}")
            rows.sort(key=lambda r: tuple(urut_alami(r[c]) for c in self.pk))
            self.tree.delete(*self.tree.get_children())
            self.baris = {}
            for i, r in enumerate(rows):
                self.baris[str(i)] = r
                self.tree.insert("", "end", iid=str(i), values=[r[k["nama"]] for k in self.kolom])
            self.pk_lama = None

        def pilih(self, _=None):
            sel = self.tree.selection()
            if not sel:
                return
            r = self.baris[sel[0]]
            for k in self.kolom:
                self.isi(k, r[k["nama"]])
            self.pk_lama = tuple(r[c] for c in self.pk)

        def bersihkan(self):
            for k in self.kolom:
                self.isi(k, "")
            self.pk_lama = None
            self.tree.selection_remove(self.tree.selection())

        def tambah(self):
            d = self.nilai_form()
            if d is None:
                return
            cols = list(d)
            try:
                self.db.x(f"INSERT INTO {self.tabel}({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                          [d[c] for c in cols])
            except sqlite3.IntegrityError as e:
                messagebox.showerror("Gagal", f"Data tidak dapat ditambahkan (kode ganda / relasi tidak valid).\n{e}")
                return
            self.refresh()
            self.bersihkan()

        def ubah(self):
            if self.pk_lama is None:
                messagebox.showinfo("Ubah", "Pilih data pada tabel terlebih dahulu.")
                return
            d = self.nilai_form()
            if d is None:
                return
            cols = list(d)
            where = " AND ".join(f"{c}=?" for c in self.pk)
            try:
                self.db.x(f"UPDATE {self.tabel} SET {', '.join(c + '=?' for c in cols)} WHERE {where}",
                          [d[c] for c in cols] + list(self.pk_lama))
            except sqlite3.IntegrityError as e:
                messagebox.showerror("Gagal", f"Data tidak dapat diubah.\n{e}")
                return
            self.refresh()
            self.bersihkan()

        def hapus(self):
            if self.pk_lama is None:
                messagebox.showinfo("Hapus", "Pilih data pada tabel terlebih dahulu.")
                return
            if not messagebox.askyesno("Hapus", f"Hapus data {', '.join(self.pk_lama)}?\n"
                                                "Data yang berelasi (rule/bobot) ikut terhapus."):
                return
            where = " AND ".join(f"{c}=?" for c in self.pk)
            self.db.x(f"DELETE FROM {self.tabel} WHERE {where}", list(self.pk_lama))
            self.refresh()
            self.bersihkan()


    def opsi_gejala(db):
        return [(r["kode"], r["nama"]) for r in sorted(db.q("SELECT kode, nama FROM gejala"),
                                                        key=lambda r: urut_alami(r["kode"]))]


    def opsi_diagnosis(db):
        return [(r["kode"], r["nama"]) for r in sorted(db.q("SELECT kode, nama FROM diagnosis"),
                                                        key=lambda r: urut_alami(r["kode"]))]


    class RuleTab(ttk.Frame):
        def __init__(self, master, db):
            super().__init__(master)
            self.db, self.rule_lama, self.baris, self.daftar_g = db, None, {}, []

            self.tree = ttk.Treeview(self, columns=("kode", "diagnosis", "gejala"), show="headings", height=9)
            for c, t, w in (("kode", "Rule", 60), ("diagnosis", "Hasil", 70), ("gejala", "Gejala (AND)", 500)):
                self.tree.heading(c, text=t)
                self.tree.column(c, width=w, anchor="w")
            sb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
            self.tree.configure(yscrollcommand=sb.set)
            self.tree.grid(row=0, column=0, sticky="nsew")
            sb.grid(row=0, column=1, sticky="ns")
            self.tree.bind("<<TreeviewSelect>>", self.pilih)

            form = ttk.Frame(self)
            form.grid(row=1, column=0, columnspan=2, sticky="ew", padx=6, pady=6)
            ttk.Label(form, text="Kode rule").grid(row=0, column=0, sticky="w", padx=4, pady=2)
            self.e_kode = ttk.Entry(form, width=20)
            self.e_kode.grid(row=0, column=1, sticky="w")
            ttk.Label(form, text="Hasil (diagnosis)").grid(row=1, column=0, sticky="w", padx=4, pady=2)
            self.c_diag = ttk.Combobox(form, state="readonly", width=67)
            self.c_diag.grid(row=1, column=1, sticky="w")
            ttk.Label(form, text="Gejala rule").grid(row=2, column=0, sticky="nw", padx=4, pady=2)
            fl = ttk.Frame(form)
            fl.grid(row=2, column=1, sticky="w")
            self.lb = tk.Listbox(fl, selectmode="multiple", exportselection=False, width=90, height=9)
            s2 = ttk.Scrollbar(fl, orient="vertical", command=self.lb.yview)
            self.lb.configure(yscrollcommand=s2.set)
            self.lb.pack(side="left")
            s2.pack(side="left", fill="y")

            bar = ttk.Frame(self)
            bar.grid(row=2, column=0, columnspan=2, sticky="w", padx=6, pady=(0, 6))
            for teks, cmd in (("Tambah", self.tambah), ("Ubah", self.ubah),
                              ("Hapus", self.hapus), ("Bersihkan", self.bersihkan)):
                ttk.Button(bar, text=teks, command=cmd).pack(side="left", padx=3)
            self.rowconfigure(0, weight=1)
            self.columnconfigure(0, weight=1)

        def refresh(self):
            self.c_diag["values"] = [f"{a} - {b}" for a, b in opsi_diagnosis(self.db)]
            self.daftar_g = opsi_gejala(self.db)
            self.lb.delete(0, "end")
            for k, n in self.daftar_g:
                self.lb.insert("end", f"{k} - {n}")
            self.tree.delete(*self.tree.get_children())
            self.baris = {}
            rows = sorted(self.db.q("SELECT kode, diagnosis_kode FROM rule"), key=lambda r: urut_alami(r["kode"]))
            for i, r in enumerate(rows):
                gl = sorted((x["gejala_kode"] for x in self.db.q(
                    "SELECT gejala_kode FROM rule_gejala WHERE rule_kode=?", (r["kode"],))), key=urut_alami)
                self.baris[str(i)] = (r["kode"], r["diagnosis_kode"], gl)
                self.tree.insert("", "end", iid=str(i), values=(r["kode"], r["diagnosis_kode"], " AND ".join(gl)))
            self.rule_lama = None

        def pilih(self, _=None):
            sel = self.tree.selection()
            if not sel:
                return
            kode, diag, gl = self.baris[sel[0]]
            self.rule_lama = kode
            self.e_kode.delete(0, "end")
            self.e_kode.insert(0, kode)
            self.c_diag.set("")
            for v in self.c_diag["values"]:
                if v.startswith(diag + " - "):
                    self.c_diag.set(v)
            self.lb.selection_clear(0, "end")
            for i, (k, _n) in enumerate(self.daftar_g):
                if k in gl:
                    self.lb.selection_set(i)

        def bersihkan(self):
            self.e_kode.delete(0, "end")
            self.c_diag.set("")
            self.lb.selection_clear(0, "end")
            self.rule_lama = None
            self.tree.selection_remove(self.tree.selection())

        def baca_form(self):
            kode = self.e_kode.get().strip()
            diag = self.c_diag.get().split(" - ")[0].strip()
            gl = [self.daftar_g[i][0] for i in self.lb.curselection()]
            if not kode or not diag:
                messagebox.showwarning("Validasi", "Kode rule dan hasil diagnosis wajib diisi.")
                return None
            if not gl:
                messagebox.showwarning("Validasi", "Pilih minimal satu gejala.")
                return None
            return kode, diag, gl

        def tambah(self):
            d = self.baca_form()
            if not d:
                return
            kode, diag, gl = d
            try:
                with self.db.con:
                    self.db.con.execute("INSERT INTO rule VALUES(?,?)", (kode, diag))
                    for g in gl:
                        self.db.con.execute("INSERT INTO rule_gejala VALUES(?,?)", (kode, g))
            except sqlite3.IntegrityError as e:
                messagebox.showerror("Gagal", f"Kode rule sudah ada atau relasi tidak valid.\n{e}")
                return
            self.refresh()
            self.bersihkan()

        def ubah(self):
            if self.rule_lama is None:
                messagebox.showinfo("Ubah", "Pilih rule pada tabel terlebih dahulu.")
                return
            d = self.baca_form()
            if not d:
                return
            kode, diag, gl = d
            try:
                with self.db.con:
                    self.db.con.execute("UPDATE rule SET kode=?, diagnosis_kode=? WHERE kode=?",
                                        (kode, diag, self.rule_lama))
                    self.db.con.execute("DELETE FROM rule_gejala WHERE rule_kode=?", (kode,))
                    for g in gl:
                        self.db.con.execute("INSERT INTO rule_gejala VALUES(?,?)", (kode, g))
            except sqlite3.IntegrityError as e:
                messagebox.showerror("Gagal", f"Rule tidak dapat diubah.\n{e}")
                return
            self.refresh()
            self.bersihkan()

        def hapus(self):
            if self.rule_lama is None:
                messagebox.showinfo("Hapus", "Pilih rule pada tabel terlebih dahulu.")
                return
            if messagebox.askyesno("Hapus", f"Hapus rule {self.rule_lama}?"):
                self.db.x("DELETE FROM rule WHERE kode=?", (self.rule_lama,))
                self.refresh()
                self.bersihkan()


    class PanduanTab(ttk.Frame):
        def __init__(self, master):
            super().__init__(master)
            txt = tk.Text(self, wrap="word", padx=12, pady=10)
            sb = ttk.Scrollbar(self, orient="vertical", command=txt.yview)
            txt.configure(yscrollcommand=sb.set)
            txt.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")
            txt.insert("1.0", PANDUAN)
            txt.configure(state="disabled")

        def refresh(self):
            pass


    class DiagnosaTab(ttk.Frame):
        def __init__(self, master, db):
            super().__init__(master)
            self.db, self.vars = db, {}

            ttk.Label(self, wraplength=1000, justify="left", text=(
                "Cara memakai: (1) pilih tingkat keyakinan untuk tiap gejala yang Anda alami, biarkan 'Tidak' "
                "bila tidak mengalami; (2) klik Diagnosa; (3) baca hasil di panel kanan. "
                "Lihat tab Panduan untuk penjelasan lengkap.")).pack(fill="x", padx=8, pady=(8, 0))
            atas = ttk.Frame(self)
            atas.pack(fill="x", padx=6, pady=6)
            ttk.Label(atas, text="Nama pengguna/PC").pack(side="left")
            self.e_nama = ttk.Entry(atas, width=30)
            self.e_nama.pack(side="left", padx=6)
            ttk.Button(atas, text="Diagnosa", command=self.diagnosa).pack(side="left", padx=3)
            ttk.Button(atas, text="Reset", command=self.reset).pack(side="left", padx=3)

            pw = ttk.PanedWindow(self, orient="horizontal")
            pw.pack(fill="both", expand=True, padx=6, pady=(0, 6))

            kiri = ttk.Frame(pw)
            self.canvas = tk.Canvas(kiri, width=560, highlightthickness=0)
            sb = ttk.Scrollbar(kiri, orient="vertical", command=self.canvas.yview)
            self.inner = ttk.Frame(self.canvas)
            self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
            self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
            self.canvas.configure(yscrollcommand=sb.set)
            self.canvas.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")
            self.canvas.bind("<Enter>", self._bind_wheel)
            self.canvas.bind("<Leave>", self._unbind_wheel)
            pw.add(kiri, weight=1)

            kanan = ttk.Frame(pw)
            self.txt = tk.Text(kanan, wrap="word", width=70, font=("Courier New", 9))
            s2 = ttk.Scrollbar(kanan, orient="vertical", command=self.txt.yview)
            self.txt.configure(yscrollcommand=s2.set)
            self.txt.pack(side="left", fill="both", expand=True)
            s2.pack(side="right", fill="y")
            pw.add(kanan, weight=2)

        def _bind_wheel(self, _):
            self.canvas.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 120), "units"))
            self.canvas.bind_all("<Button-4>", lambda e: self.canvas.yview_scroll(-1, "units"))
            self.canvas.bind_all("<Button-5>", lambda e: self.canvas.yview_scroll(1, "units"))

        def _unbind_wheel(self, _):
            for s in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                self.canvas.unbind_all(s)

        def refresh(self):
            lama = {k: v.get() for k, v in self.vars.items()}
            for w in self.inner.winfo_children():
                w.destroy()
            self.vars = {}
            for i, g in enumerate(sorted(self.db.q("SELECT kode, nama FROM gejala"),
                                         key=lambda r: urut_alami(r["kode"]))):
                ttk.Label(self.inner, text=f"{g['kode']}  {g['nama']}", wraplength=400,
                          justify="left").grid(row=i, column=0, sticky="w", padx=4, pady=3)
                v = tk.StringVar(value=lama.get(g["kode"], "Tidak"))
                ttk.Combobox(self.inner, textvariable=v, values=list(SKALA_CF), state="readonly",
                             width=13).grid(row=i, column=1, padx=4)
                self.vars[g["kode"]] = v

        def reset(self):
            for v in self.vars.values():
                v.set("Tidak")
            self.txt.delete("1.0", "end")

        def diagnosa(self):
            fakta = {k: SKALA_CF[v.get()] for k, v in self.vars.items()}
            if not any(f > 0 for f in fakta.values()):
                messagebox.showwarning("Diagnosa", "Pilih minimal satu gejala dengan tingkat keyakinan selain 'Tidak'.")
                return
            hasil_rule, hasil = inferensi(self.db, fakta)
            laporan = buat_laporan(self.db, fakta, hasil_rule, hasil)
            self.txt.delete("1.0", "end")
            self.txt.insert("1.0", laporan)
            simpan_riwayat(self.db, self.e_nama.get().strip(), fakta, hasil, laporan)


    class RiwayatTab(ttk.Frame):
        def __init__(self, master, db):
            super().__init__(master)
            self.db, self.id_terpilih = db, None
            kol = (("id", "ID", 50), ("waktu", "Waktu", 140), ("pengguna", "Pengguna", 130),
                   ("diagnosis_utama", "Diagnosis utama", 330), ("cf_utama", "CF", 70))
            self.tree = ttk.Treeview(self, columns=[k[0] for k in kol], show="headings", height=8)
            for c, t, w in kol:
                self.tree.heading(c, text=t)
                self.tree.column(c, width=w, anchor="w")
            self.tree.pack(fill="x", padx=6, pady=6)
            self.tree.bind("<<TreeviewSelect>>", self.pilih)
            bar = ttk.Frame(self)
            bar.pack(fill="x", padx=6)
            for teks, cmd in (("Hapus", self.hapus), ("Hapus semua", self.hapus_semua),
                              ("Ekspor CSV", self.ekspor)):
                ttk.Button(bar, text=teks, command=cmd).pack(side="left", padx=3)
            self.txt = tk.Text(self, wrap="word", font=("Courier New", 9))
            self.txt.pack(fill="both", expand=True, padx=6, pady=6)

        def refresh(self):
            self.tree.delete(*self.tree.get_children())
            for r in self.db.q("SELECT id, waktu, pengguna, diagnosis_utama, cf_utama FROM riwayat ORDER BY id DESC"):
                self.tree.insert("", "end", iid=str(r["id"]),
                                 values=(r["id"], r["waktu"], r["pengguna"], r["diagnosis_utama"],
                                         f"{(r['cf_utama'] or 0) * 100:.1f}%"))
            self.id_terpilih = None
            self.txt.delete("1.0", "end")

        def pilih(self, _=None):
            sel = self.tree.selection()
            if not sel:
                return
            self.id_terpilih = int(sel[0])
            r = self.db.q("SELECT laporan FROM riwayat WHERE id=?", (self.id_terpilih,))
            self.txt.delete("1.0", "end")
            if r:
                self.txt.insert("1.0", r[0]["laporan"] or "")

        def hapus(self):
            if self.id_terpilih is None:
                messagebox.showinfo("Hapus", "Pilih riwayat terlebih dahulu.")
                return
            self.db.x("DELETE FROM riwayat WHERE id=?", (self.id_terpilih,))
            self.refresh()

        def hapus_semua(self):
            if messagebox.askyesno("Hapus semua", "Hapus seluruh riwayat diagnosis?"):
                self.db.x("DELETE FROM riwayat")
                self.refresh()

        def ekspor(self):
            path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
            if not path:
                return
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["id", "waktu", "pengguna", "diagnosis_utama", "cf_utama", "input"])
                for r in self.db.q("SELECT id, waktu, pengguna, diagnosis_utama, cf_utama, input "
                                   "FROM riwayat ORDER BY id"):
                    w.writerow(list(r))
            messagebox.showinfo("Ekspor", "Riwayat berhasil diekspor.")


    class App(tk.Tk):
        def __init__(self):
            super().__init__()
            self.title("Sistem Pakar Identifikasi Kerusakan Komponen PC")
            self.geometry("1150x700")
            self.db = Database()

            self.nb = ttk.Notebook(self)
            self.nb.pack(fill="both", expand=True)
            self.tabs = []

            def tambah_tab(widget, judul):
                self.nb.add(widget, text=judul)
                self.tabs.append(widget)

            tambah_tab(PanduanTab(self.nb), "Panduan")
            tambah_tab(DiagnosaTab(self.nb, self.db), "Diagnosa")
            tambah_tab(CrudTab(self.nb, self.db, "gejala", [
                dict(nama="kode", label="Kode", jenis="entri", wajib=True, lebar=60),
                dict(nama="nama", label="Data gejala", jenis="entri", wajib=True, lebar=620),
                dict(nama="kategori", label="Kategori", jenis="pilih", opsi=["Ya / Tidak"], wajib=True, lebar=90),
                dict(nama="sumber", label="Sumber", jenis="pilih", opsi=["Asli", "Tambahan"], wajib=True, lebar=90),
            ], ["kode"]), "Data Gejala")
            tambah_tab(CrudTab(self.nb, self.db, "diagnosis", [
                dict(nama="kode", label="Kode", jenis="entri", wajib=True, lebar=60),
                dict(nama="nama", label="Diagnosis", jenis="entri", wajib=True, lebar=300),
                dict(nama="pengujian", label="Pengujian", jenis="teks", lebar=200),
                dict(nama="solusi", label="Solusi", jenis="teks", wajib=True, lebar=300),
                dict(nama="pencegahan", label="Pencegahan", jenis="teks", lebar=250),
            ], ["kode"]), "Data Diagnosis")
            tambah_tab(RuleTab(self.nb, self.db), "Basis Aturan")
            tambah_tab(CrudTab(self.nb, self.db, "bobot_cf", [
                dict(nama="diagnosis_kode", label="Diagnosis", jenis="ref", opsi=opsi_diagnosis, wajib=True, lebar=120),
                dict(nama="gejala_kode", label="Gejala", jenis="ref", opsi=opsi_gejala, wajib=True, lebar=120),
                dict(nama="cf", label="CF pakar (0-1)", jenis="cf", wajib=True, lebar=120),
            ], ["diagnosis_kode", "gejala_kode"]), "Bobot CF Pakar")
            tambah_tab(RiwayatTab(self.nb, self.db), "Riwayat")

            self.nb.bind("<<NotebookTabChanged>>", lambda e: self.tabs[self.nb.index("current")].refresh())
            self.tabs[0].refresh()


# %% main
def main():
    if tk is not None and "--cli" not in sys.argv:
        try:
            App().mainloop()
            return
        except tk.TclError as e:
            print(f"GUI tidak dapat dibuka ({e}). Beralih ke mode konsol.")
    jalankan_cli()


if __name__ == "__main__":
    main()
