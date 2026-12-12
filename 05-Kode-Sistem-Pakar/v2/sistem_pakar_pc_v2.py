"""
Sistem Pakar Identifikasi Kerusakan Komponen PC (v2)
Metode    : Forward Chaining + Certainty Factor
Database  : SQLite (pakar_pc.db, dibuat otomatis di folder file ini)
Antarmuka : GUI Tkinter bila tersedia; jika tidak, otomatis mode konsol.
Jalankan  : python sistem_pakar_pc_v2.py        (tambah --cli untuk paksa mode konsol)
"""
# %% impor
import csv
import json
import os
import re
import sqlite3
import sys
from datetime import datetime

try:
    import tkinter as tk
    from tkinter import ttk, messagebox, filedialog
except ImportError:
    tk = None

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pakar_pc.db")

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


# %% konsol
# ------------------------------------------------------------ ANTARMUKA KONSOL
LEVEL = {"0": 0.0, "1": 0.4, "2": 0.6, "3": 0.8, "4": 1.0}


def cetak_baris(baris, kolom, maks=60):
    if not baris:
        print("  (kosong)")
        return
    lebar = [max(len(k), *(min(len(str(b[k])), maks) for b in baris)) for k in kolom]
    print("  " + " | ".join(k.ljust(w) for k, w in zip(kolom, lebar)))
    print("  " + "-+-".join("-" * w for w in lebar))
    for b in baris:
        print("  " + " | ".join(str(b[k])[:maks].ljust(w) for k, w in zip(kolom, lebar)))


def menu(judul, opsi):
    print(f"\n=== {judul} ===")
    for i, o in enumerate(opsi, 1):
        print(f"  {i}. {o}")
    print("  0. Kembali")
    return input("Pilih: ").strip()


def baca_isian(kolom, lama=None):
    data = {}
    for nama, label, wajib, jenis in kolom:
        petunjuk = f" [{lama[nama]}]" if lama is not None else ""
        v = input(f"{label}{petunjuk}: ").strip()
        if not v and lama is not None:
            v = lama[nama]
        if wajib and v in ("", None):
            print(f"  {label} wajib diisi. Dibatalkan.")
            return None
        if jenis == "cf":
            try:
                v = float(str(v).replace(",", "."))
            except ValueError:
                v = -1
            if not 0 <= v <= 1:
                print("  CF harus angka 0 sampai 1. Dibatalkan.")
                return None
        data[nama] = v
    return data


def crud_cli(db, judul, tabel, kolom, pk):
    nama = [k[0] for k in kolom]
    cols = ", ".join(nama)
    where = " AND ".join(f"{c}=?" for c in pk)
    while True:
        p = menu(judul, ["Lihat", "Tambah", "Ubah", "Hapus"])
        if p == "0":
            return
        rows = sorted(db.q(f"SELECT {cols} FROM {tabel}"),
                      key=lambda r: tuple(urut_alami(r[c]) for c in pk))
        if p == "1":
            cetak_baris(rows, nama)
        elif p == "2":
            d = baca_isian(kolom)
            if d is None:
                continue
            try:
                db.x(f"INSERT INTO {tabel}({cols}) VALUES({','.join('?' * len(nama))})", [d[c] for c in nama])
                print("  Data ditambahkan.")
            except sqlite3.IntegrityError as e:
                print(f"  Gagal (kode ganda / relasi tidak valid): {e}")
        elif p in ("3", "4"):
            cetak_baris(rows, nama)
            kunci = [input(f"{c} yang dipilih: ").strip().upper() if c.endswith("kode") or c == "kode"
                     else input(f"{c} yang dipilih: ").strip() for c in pk]
            ada = db.q(f"SELECT {cols} FROM {tabel} WHERE {where}", kunci)
            if not ada:
                print("  Data tidak ditemukan.")
                continue
            if p == "3":
                print("  Kosongkan isian untuk mempertahankan nilai lama.")
                d = baca_isian(kolom, lama=ada[0])
                if d is None:
                    continue
                try:
                    db.x(f"UPDATE {tabel} SET {', '.join(c + '=?' for c in nama)} WHERE {where}",
                         [d[c] for c in nama] + kunci)
                    print("  Data diubah.")
                except sqlite3.IntegrityError as e:
                    print(f"  Gagal: {e}")
            else:
                if input("  Data berelasi (rule/bobot) ikut terhapus. Lanjut? (y/n): ").strip().lower() == "y":
                    db.x(f"DELETE FROM {tabel} WHERE {where}", kunci)
                    print("  Data dihapus.")
        else:
            print("  Pilihan tidak valid.")


def daftar_rule(db):
    out = []
    for r in sorted(db.q("SELECT kode, diagnosis_kode FROM rule"), key=lambda r: urut_alami(r["kode"])):
        gl = sorted((x["gejala_kode"] for x in db.q(
            "SELECT gejala_kode FROM rule_gejala WHERE rule_kode=?", (r["kode"],))), key=urut_alami)
        out.append({"kode": r["kode"], "hasil": r["diagnosis_kode"], "gejala": " AND ".join(gl)})
    return out


def _baca_gejala(teks):
    return sorted({g.strip().upper() for g in teks.split(",") if g.strip()}, key=urut_alami)


def rule_cli(db):
    while True:
        p = menu("Basis Aturan", ["Lihat", "Tambah", "Ubah", "Hapus"])
        if p == "0":
            return
        if p == "1":
            cetak_baris(daftar_rule(db), ["kode", "hasil", "gejala"], maks=90)
        elif p == "2":
            kode = input("Kode rule: ").strip().upper()
            diag = input("Hasil (kode diagnosis): ").strip().upper()
            gl = _baca_gejala(input("Gejala (pisahkan koma, contoh G01,G05): "))
            if not kode or not diag or not gl:
                print("  Semua isian wajib diisi. Dibatalkan.")
                continue
            try:
                with db.con:
                    db.con.execute("INSERT INTO rule VALUES(?,?)", (kode, diag))
                    for g in gl:
                        db.con.execute("INSERT INTO rule_gejala VALUES(?,?)", (kode, g))
                print("  Rule ditambahkan.")
            except sqlite3.IntegrityError as e:
                print(f"  Gagal (kode ganda / diagnosis atau gejala tidak ada): {e}")
        elif p in ("3", "4"):
            cetak_baris(daftar_rule(db), ["kode", "hasil", "gejala"], maks=90)
            kode = input("Kode rule yang dipilih: ").strip().upper()
            ada = db.q("SELECT kode, diagnosis_kode FROM rule WHERE kode=?", (kode,))
            if not ada:
                print("  Rule tidak ditemukan.")
                continue
            if p == "3":
                print("  Kosongkan isian untuk mempertahankan nilai lama.")
                kode_baru = input(f"Kode rule [{kode}]: ").strip().upper() or kode
                diag = input(f"Hasil [{ada[0]['diagnosis_kode']}]: ").strip().upper() or ada[0]["diagnosis_kode"]
                teks = input("Gejala baru (kosong = tetap): ")
                try:
                    with db.con:
                        db.con.execute("UPDATE rule SET kode=?, diagnosis_kode=? WHERE kode=?",
                                       (kode_baru, diag, kode))
                        if teks.strip():
                            db.con.execute("DELETE FROM rule_gejala WHERE rule_kode=?", (kode_baru,))
                            for g in _baca_gejala(teks):
                                db.con.execute("INSERT INTO rule_gejala VALUES(?,?)", (kode_baru, g))
                    print("  Rule diubah.")
                except sqlite3.IntegrityError as e:
                    print(f"  Gagal: {e}")
            elif input(f"  Hapus rule {kode}? (y/n): ").strip().lower() == "y":
                db.x("DELETE FROM rule WHERE kode=?", (kode,))
                print("  Rule dihapus.")
        else:
            print("  Pilihan tidak valid.")


def diagnosa_cli(db):
    gejala = sorted(db.q("SELECT kode, nama FROM gejala"), key=lambda r: urut_alami(r["kode"]))
    print("\n=== Diagnosa ===")
    for g in gejala:
        print(f"  {g['kode']}  {g['nama']}")
    print("\nTingkat keyakinan: 1=Ragu-ragu  2=Cukup yakin  3=Hampir pasti  4=Pasti")
    print("Format: kode=tingkat, pisahkan koma. Contoh: G02=4, G03=3, G04=2")
    teks = input("Gejala: ").strip()
    valid = {g["kode"] for g in gejala}
    fakta = {}
    for item in teks.split(","):
        if not item.strip():
            continue
        try:
            kode, lv = (x.strip() for x in item.split("="))
            kode = kode.upper()
            assert kode in valid and lv in LEVEL
        except (ValueError, AssertionError):
            print(f"  Isian tidak valid: '{item.strip()}'. Dibatalkan.")
            return
        fakta[kode] = LEVEL[lv]
    if not any(v > 0 for v in fakta.values()):
        print("  Pilih minimal satu gejala dengan tingkat 1 sampai 4.")
        return
    pengguna = input("Nama pengguna/PC (opsional): ").strip()
    hasil_rule, hasil = inferensi(db, fakta)
    laporan = buat_laporan(db, fakta, hasil_rule, hasil)
    print("\n" + laporan)
    simpan_riwayat(db, pengguna, fakta, hasil, laporan)


def riwayat_cli(db):
    while True:
        p = menu("Riwayat", ["Lihat daftar", "Lihat detail", "Hapus satu", "Hapus semua", "Ekspor CSV"])
        if p == "0":
            return
        rows = db.q("SELECT id, waktu, pengguna, diagnosis_utama, cf_utama FROM riwayat ORDER BY id DESC")
        if p == "1":
            cetak_baris([{"id": r["id"], "waktu": r["waktu"], "pengguna": r["pengguna"],
                          "diagnosis": r["diagnosis_utama"], "cf": f"{(r['cf_utama'] or 0) * 100:.1f}%"}
                         for r in rows], ["id", "waktu", "pengguna", "diagnosis", "cf"])
        elif p in ("2", "3"):
            i = input("ID riwayat: ").strip()
            r = db.q("SELECT laporan FROM riwayat WHERE id=?", (i,))
            if not r:
                print("  ID tidak ditemukan.")
            elif p == "2":
                print("\n" + (r[0]["laporan"] or ""))
            else:
                db.x("DELETE FROM riwayat WHERE id=?", (i,))
                print("  Riwayat dihapus.")
        elif p == "4":
            if input("  Hapus seluruh riwayat? (y/n): ").strip().lower() == "y":
                db.x("DELETE FROM riwayat")
                print("  Seluruh riwayat dihapus.")
        elif p == "5":
            path = input("Path file CSV [Enter = default]: ").strip() or os.path.join(
                os.path.dirname(DB_PATH), "riwayat_diagnosis.csv")
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["id", "waktu", "pengguna", "diagnosis_utama", "cf_utama", "input"])
                for r in db.q("SELECT id, waktu, pengguna, diagnosis_utama, cf_utama, input "
                              "FROM riwayat ORDER BY id"):
                    w.writerow(list(r))
            print(f"  Diekspor ke {path}")
        else:
            print("  Pilihan tidak valid.")


def jalankan_cli(db=None):
    db = db or Database()
    while True:
        p = menu("SISTEM PAKAR KERUSAKAN KOMPONEN PC", [
            "Diagnosa", "Data Gejala", "Data Diagnosis", "Basis Aturan", "Bobot CF Pakar", "Riwayat"])
        if p == "0":
            print("Selesai.")
            return
        if p == "1":
            diagnosa_cli(db)
        elif p == "2":
            crud_cli(db, "Data Gejala", "gejala", [
                ("kode", "Kode", True, "teks"), ("nama", "Data gejala", True, "teks"),
                ("kategori", "Kategori", True, "teks"), ("sumber", "Sumber (Asli/Tambahan)", True, "teks")],
                ["kode"])
        elif p == "3":
            crud_cli(db, "Data Diagnosis", "diagnosis", [
                ("kode", "Kode", True, "teks"), ("nama", "Diagnosis", True, "teks"),
                ("pengujian", "Pengujian", False, "teks"), ("solusi", "Solusi", True, "teks"),
                ("pencegahan", "Pencegahan", False, "teks")], ["kode"])
        elif p == "4":
            rule_cli(db)
        elif p == "5":
            crud_cli(db, "Bobot CF Pakar", "bobot_cf", [
                ("diagnosis_kode", "Kode diagnosis", True, "teks"), ("gejala_kode", "Kode gejala", True, "teks"),
                ("cf", "CF pakar (0-1)", True, "cf")], ["diagnosis_kode", "gejala_kode"])
        elif p == "6":
            riwayat_cli(db)
        else:
            print("  Pilihan tidak valid.")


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


    class DiagnosaTab(ttk.Frame):
        def __init__(self, master, db):
            super().__init__(master)
            self.db, self.vars = db, {}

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
