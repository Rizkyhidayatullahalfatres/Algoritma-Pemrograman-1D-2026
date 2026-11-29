import datetime, random, string, json, os, hashlib, socket

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data_tiket.json")
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
         "Agustus", "September", "Oktober", "November", "Desember"]
FORMAT_WAKTU = "%Y-%m-%d %H:%M"
WIB = datetime.timezone(datetime.timedelta(hours=7))
sesi = {"email": None}      # pelanggan yang sedang login
REFUND_INFO = ("Pesanan yang sudah dibayar lalu dibatalkan: dana dikembalikan manual oleh panitia. "
               "Hubungi panitia dengan menyebut kode booking.")
SAH = ("AKTIF", "TERPAKAI", "KEDALUWARSA")   
rp = lambda n: "Rp" + f"{n:,}".replace(",", ".")
hash_pw = lambda s: hashlib.sha256(s.encode()).hexdigest()


def konser(nama, waktu, lokasi, kat):
    return {"nama": nama, "waktu": waktu, "lokasi": lokasi, "kategori": kat}


# Data awal kosong, diisi admin lewat menu lalu disimpan di data_tiket.json.
DEFAULT = {
    "events": {},
    "paket_fnb": {},
    "promo": {},
    "metode_bayar": {},
    "orders": [],
    "users": {},
    "admin_per_tiket": 5000,
    "pajak_persen": 10,
    "maks_tiket": 4,
    "admin_user": "admin",
    "admin_pass": hash_pw("admin123"),
}


# ------------------------- PENYIMPANAN DATA -------------------------
def muat():
    if os.path.exists(FILE):
        try:
            with open(FILE, encoding="utf-8") as f:
                d = json.load(f)
            if not isinstance(d, dict):
                raise ValueError("isi file bukan objek JSON")
            for k, v in DEFAULT.items():
                d.setdefault(k, json.loads(json.dumps(v)))   # salinan, bukan objek DEFAULT
            return d
        except (ValueError, OSError):
            os.replace(FILE, FILE + ".rusak")
            print("File data rusak, dipakai data awal (file lama disimpan sebagai .rusak).")
    return json.loads(json.dumps(DEFAULT))


def simpan():
    sementara = FILE + ".tmp"
    with open(sementara, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=2, ensure_ascii=False)
    os.replace(sementara, FILE)                    

db = muat()


# ------------------------- INPUT & UTILITAS -------------------------
def baca_int(pesan):
    while True:
        try:
            return int(input(pesan))
        except ValueError:
            print("Harus angka!")


def baca_positif(pesan, batas=None):
    while True:
        n = baca_int(pesan)
        if n > 0 and (batas is None or n <= batas):
            return n
        print(f"Jumlah harus 1 - {batas}." if batas else "Jumlah harus > 0.")


def baca_min(pesan, minimal=0):
    while True:
        n = baca_int(pesan)
        if n >= minimal:
            return n
        print(f"Nilai minimal {minimal}.")


def baca_opsional(pesan, lama, minimal):
    """Enter = pertahankan nilai lama."""
    while True:
        s = input(pesan).strip()
        if not s:
            return lama
        try:
            n = int(s)
        except ValueError:
            print("Harus angka!")
            continue
        if n >= minimal:
            return n
        print(f"Nilai minimal {minimal}.")


def baca_teks(pesan):
    while True:
        s = input(pesan).strip()
        if s:
            return s
        print("Tidak boleh kosong.")


def sekarang():
    """Waktu real Indonesia bagian barat (WIB, UTC+7)."""
    return datetime.datetime.now(WIB).replace(tzinfo=None)


def waktu_dt(w):
    return datetime.datetime.strptime(w, FORMAT_WAKTU)


def fmt_waktu(w):
    d = waktu_dt(w)
    return f"{d.day} {BULAN[d.month - 1]} {d.year} | {d:%H.%M} WIB"


def cek_waktu(w):
    """True jika format benar dan tanggalnya hari ini atau setelahnya."""
    try:
        d = waktu_dt(w)
    except ValueError:
        print("Format salah. Contoh: 2026-12-31 20:00")
        return False
    if d.date() < sekarang().date():
        print("Tanggal tidak boleh sudah lewat.")
        return False
    return True


def baca_waktu():
    """Enter = otomatis memakai waktu real WIB saat ini."""
    print(f"Waktu sekarang: {fmt_waktu(sekarang().strftime(FORMAT_WAKTU))}")
    while True:
        w = input("Waktu mulai (Enter = waktu sekarang, atau YYYY-MM-DD HH:MM): ").strip()
        if not w:
            w = sekarang().strftime(FORMAT_WAKTU)
            print(f"Waktu mulai otomatis: {fmt_waktu(w)}")
            return w
        if cek_waktu(w):
            return w


def sudah_lewat(ev):
    return waktu_dt(ev["waktu"]).date() < sekarang().date()


def status_efektif(o):
    """Pesanan AKTIF dianggap KEDALUWARSA jika konser sudah lewat. MENUNGGU tetap diproses admin."""
    ev = db["events"].get(o["id"])
    if o["status"] == "AKTIF" and ev and sudah_lewat(ev):
        return "KEDALUWARSA"
    return o["status"]


def cek_tanggal(t):
    try:
        d = datetime.datetime.strptime(t, "%Y-%m-%d").date()
    except ValueError:
        print("Format salah. Contoh: 2026-12-05")
        return False
    if d < sekarang().date():
        print("Tanggal tidak boleh sudah lewat.")
        return False
    return True


def jatah_tiket(email, id_konser):
    """Sisa tiket yang boleh dibeli email ini untuk satu konser."""
    dibeli = sum(o["tiket"] for o in db["orders"]
                 if o["email"] == email and o["id"] == id_konser
                 and o["status"] in ("MENUNGGU", "AKTIF", "TERPAKAI"))
    return db["maks_tiket"] - dibeli


def id_baru(kumpulan):
    return str(max((int(i) for i in kumpulan), default=0) + 1)


def buat_kode():
    tgl = sekarang().strftime("%Y%m%d")
    terpakai = {o["kode"] for o in db["orders"]}
    while True:
        kode = f"INV-{tgl}-" + "".join(
            random.choices(string.ascii_uppercase + string.digits, k=5))
        if kode not in terpakai:
            return kode


def cari_order(kode):
    return next((o for o in db["orders"] if o["kode"] == kode), None)


def hash_garam(pw, garam):
    return hashlib.sha256((garam + pw).encode()).hexdigest()


def buat_garam():
    return "".join(random.choices(string.ascii_letters + string.digits, k=8))


def daftar_akun():
    """Mengembalikan email akun baru, atau None jika dibatalkan."""
    print("\n--- DAFTAR AKUN ---")
    nama = baca_teks("Nama lengkap: ")
    while True:
        email = input("Email (Enter = batal): ").strip().lower()
        if not email:
            return None
        if not email_valid(email):
            print("Format email tidak valid. Contoh: nama@gmail.com")
        elif email in db["users"]:
            print("Email sudah terdaftar, silakan login.")
        else:
            break
    while True:
        pw = input("Password (min 6 karakter): ").strip()
        if len(pw) < 6:
            print("Password terlalu pendek.")
            continue
        if input("Ulangi password: ").strip() != pw:
            print("Password tidak sama.")
            continue
        break
    garam = buat_garam()
    db["users"][email] = {"nama": nama, "garam": garam, "pass": hash_garam(pw, garam),
                          "dibuat": sekarang().strftime(FORMAT_WAKTU)}
    simpan()
    print("Akun berhasil dibuat.")
    return email


def login_pelanggan():
    for i in range(1, 4):
        email = input("Email: ").strip().lower()
        pw = input("Password: ").strip()
        u = db["users"].get(email)
        if u and hash_garam(pw, u["garam"]) == u["pass"]:
            sesi["email"] = email
            print(f"Login berhasil. Halo, {u['nama']}!")
            return email
        print(f"Email atau password salah ({i}/3).")
    print("Terlalu banyak percobaan.")
    return None


def menu_akun():
    """Login / daftar / logout. Mengembalikan email jika sedang login."""
    if sesi["email"]:
        if input("1 = Logout, Enter = kembali: ").strip() == "1":
            sesi["email"] = None
            print("Logout berhasil.")
        return sesi["email"]
    print("\n--- AKUN ---\n1. Login  2. Daftar akun baru  0. Kembali")
    p = input("Pilih: ").strip()
    if p == "1":
        return login_pelanggan()
    if p == "2":
        sesi["email"] = daftar_akun()
    return sesi["email"]


def butuh_login():
    if sesi["email"]:
        return sesi["email"]
    print("Kamu harus login dulu untuk melanjutkan.")
    return menu_akun()


def baca_rentang(pesan, kecil, besar):
    while True:
        n = baca_int(pesan)
        if kecil <= n <= besar:
            return n
        print(f"Harus antara {kecil} - {besar}.")


def baca_pilihan(pesan, valid, huruf_besar=False):
    """Ulangi sampai input ada di 'valid'. Enter = batal (mengembalikan None)."""
    while True:
        s = input(f"{pesan} (Enter = batal): ").strip()
        if huruf_besar:
            s = s.upper()
        if not s:
            return None
        if s in valid:
            return s
        print("Pilihan tidak valid, coba lagi.")


def email_valid(e):
    if " " in e or e.count("@") != 1:
        return False
    user, domain = e.split("@")
    return bool(user) and "." in domain[1:-1]


def aktif(ev):
    """Konser bisa dipesan sampai hari konser berakhir."""
    return not sudah_lewat(ev) and not ev.get("dibatalkan", False)


def ket_alasan(o):
    return f" | Alasan: {o['alasan']}" if o.get("alasan") else ""


def pemakaian_promo(kode, email=None):
    """Berapa kali kode promo dipakai (pesanan yang masih berlaku), opsional per email."""
    return sum(1 for o in db["orders"]
               if o.get("promo") == kode
               and o["status"] in ("MENUNGGU", "AKTIF", "TERPAKAI", "KEDALUWARSA")
               and (email is None or o["email"] == email))


def cek_promo(kode, email):
    """Mengembalikan (True, "") jika promo boleh dipakai, atau (False, alasan)."""
    pr = db["promo"].get(kode)
    if pr is None:
        return False, "Promo tidak ditemukan."
    sampai = pr.get("berlaku_sampai", "")
    if sampai and sekarang().date() > datetime.datetime.strptime(sampai, "%Y-%m-%d").date():
        return False, f"Promo sudah berakhir ({sampai})."
    maks = pr.get("maks_pakai", 0)
    if maks and pemakaian_promo(kode) >= maks:
        return False, "Kuota pemakaian promo sudah habis."
    if pemakaian_promo(kode, email) > 0:
        return False, "Promo ini sudah pernah kamu pakai (1x per email)."
    return True, ""


# ------------------------- TAMPILAN -------------------------
def cetak_konser(no, ev):
    if ev.get("dibatalkan", False):
        tag = " [DIBATALKAN]"
    else:
        tag = " [SELESAI]" if sudah_lewat(ev) else ""
    print(f"[{no}] {ev['nama']}{tag} | {fmt_waktu(ev['waktu'])} | {ev['lokasi']}")
    for k, kat in ev["kategori"].items():
        sisa = f"sisa {kat['kuota']}" if kat["kuota"] > 0 else "HABIS"
        print(f"   {k} ({kat['nama']}): {rp(kat['harga'])} | {sisa}")


def tampilkan_acara(semua=False):
    print("\n" + "=" * 60 + "\nDAFTAR KONSER\n" + "=" * 60)
    ada = False
    for no, ev in db["events"].items():
        if (sudah_lewat(ev) or ev.get("dibatalkan", False)) and not semua:
            continue
        ada = True
        cetak_konser(no, ev)
    if not ada:
        print("Belum ada konser yang tersedia.")
    return ada


def teks_etiket(o):
    ev = db["events"][o["id"]]
    baris = ["*" * 45, "E-TICKET & VOUCHER RESMI", "*" * 45,
             f"Kode   : {o['kode']}", f"Nama   : {o['nama']}", f"Acara  : {ev['nama']}",
             f"Jadwal : {fmt_waktu(ev['waktu'])}", f"Lokasi : {ev['lokasi']}",
             f"Tiket  : {o['tiket']}x {o['kat']} | F&B: {o['fnb']}",
             f"Bayar  : {o.get('metode', '-')}", f"Lunas  : {rp(o['total'])}",
             f"[ QR: {o['kode']}-VALID ]", "*" * 45]
    return "\n".join(baris)


# ------------------------- MENU PELANGGAN -------------------------
def pilih_pembayaran():
    """Mengembalikan (nama metode, kode referensi), atau None jika dibatalkan (Enter)."""
    print("\nMETODE PEMBAYARAN:")
    for no, m in db["metode_bayar"].items():
        print(f"[{no}] {m['nama']}")
    no = baca_pilihan("Pilih metode", db["metode_bayar"])
    if no is None:
        return None
    m = db["metode_bayar"][no]
    print(f"\n{m['info']}")
    ref = ""
    if m["perlu_ref"]:
        while True:
            ref = input("Kode referensi / nomor bukti bayar (min 4 karakter, Enter = batal): ").strip()
            if not ref:
                return None
            if len(ref) >= 4:
                break
            print("Kode referensi terlalu pendek.")
    return m["nama"], ref


def pesan():
    email = butuh_login()
    if not email:
        return
    nama = db["users"][email]["nama"]
    if not tampilkan_acara():
        return
    if not db["metode_bayar"]:
        print("Pemesanan belum bisa dilakukan, admin belum menambahkan metode pembayaran.")
        return
    while True:
        e = baca_pilihan("\nNomor konser", db["events"])
        if e is None:
            print("Pemesanan dibatalkan.")
            return
        ev = db["events"][e]
        if not aktif(ev):
            print("Konser sudah selesai atau dibatalkan.")
        elif all(k["kuota"] <= 0 for k in ev["kategori"].values()):
            print("Tiket semua kategori sudah habis.")
        else:
            break

    jatah = jatah_tiket(email, e)
    if jatah <= 0:
        print(f"Batas pembelian tercapai: maksimal {db['maks_tiket']} tiket per akun untuk satu konser.")
        return
    print(f"Jatah pembelianmu untuk konser ini: maksimal {jatah} tiket.")

    tersedia = [k for k, v in ev["kategori"].items() if v["kuota"] > 0]
    k = baca_pilihan("Kategori [" + "/".join(tersedia) + "]", tersedia, huruf_besar=True)
    if k is None:
        print("Pemesanan dibatalkan.")
        return
    kat = ev["kategori"][k]
    jml = baca_positif("Jumlah tiket: ", min(kat["kuota"], jatah))
    f, n_fnb, total_fnb = "0", 0, 0
    if db["paket_fnb"]:
        print("\nPAKET F&B:")
        for no, p in db["paket_fnb"].items():
            print(f"[{no}] {p['nama']} - {rp(p['harga'])}")
        print("[0] Tanpa F&B")
        while True:
            f = input("Pilih F&B (Enter = tanpa F&B): ").strip() or "0"
            if f == "0" or f in db["paket_fnb"]:
                break
            print("Pilihan F&B tidak valid, coba lagi.")
        if f != "0":
            n_fnb = baca_positif(f"Jumlah paket (maks {jml}, sama dengan jumlah tiket): ", jml)
            total_fnb = db["paket_fnb"][f]["harga"] * n_fnb

    harga = kat["harga"]
    subtotal = harga * jml
    pajak = subtotal * db["pajak_persen"] // 100
    biaya = db["admin_per_tiket"] * jml
    sblm = subtotal + pajak + total_fnb + biaya

    kode_promo, diskon = "", 0
    while True:
        kode = input("Kode promo (Enter = lewati): ").strip().upper()
        if not kode:
            break
        ok, alasan = cek_promo(kode, email)
        if not ok:
            print(alasan + " Coba kode lain atau Enter untuk lewati.")
            continue
        pr = db["promo"][kode]
        diskon = sblm * pr["nilai"] // 100 if pr["tipe"] == "persen" else pr["nilai"]
        diskon = min(diskon, sblm)
        kode_promo = kode
        print(f"Promo {kode}: hemat {rp(diskon)}")
        break

    bayar = sblm - diskon
    print(f"\nHarga tiket {rp(harga)} x {jml}")
    print(f"Subtotal {rp(subtotal)} + Pajak {db['pajak_persen']}% {rp(pajak)} "
          f"+ F&B {rp(total_fnb)} + Admin {rp(biaya)}")
    print(f"TOTAL BAYAR: {rp(bayar)}")
    if input("Lanjut ke pembayaran? (y/n): ").strip().lower() != "y":
        print("Pemesanan dibatalkan.")
        return
    info = pilih_pembayaran() if bayar > 0 else ("Gratis (promo)", "")
    if info is None:
        print("Pemesanan dibatalkan.")
        return
    metode, ref = info

    kat["kuota"] -= jml
    o = {"kode": buat_kode(), "id": e, "kat": k, "status": "MENUNGGU",
         "nama": nama, "email": email, "acara": ev["nama"], "tiket": jml,
         "n_fnb": n_fnb,
         "fnb": f"{db['paket_fnb'][f]['nama']} ({n_fnb}x)" if n_fnb else "-",
         "harga_satuan": harga, "metode": metode, "ref": ref,
         "promo": kode_promo, "diskon": diskon, "pajak": pajak,
         "total": bayar,
         "waktu_pesan": sekarang().strftime(FORMAT_WAKTU)}
    db["orders"].append(o)
    simpan()
    print(f"\nPesanan diterima! Kode booking: {o['kode']}")
    print(f"Pembayaran: {metode}" + (f" (ref: {ref})" if ref else ""))
    print("Status: MENUNGGU verifikasi admin. Kuota tiket sudah ditahan untukmu.")
    print("E-ticket bisa dilihat di menu Riwayat setelah pesanan disetujui.")


def riwayat():
    email = butuh_login()
    if not email:
        return
    daftar = [o for o in db["orders"] if o["email"] == email]
    print("\n--- RIWAYAT ---")
    if not daftar:
        print("Belum ada pesanan di akunmu.")
        return
    for o in daftar:
        print(f"- {o['kode']} | {o['acara']} | {o['tiket']}x {o['kat']} | "
              f"{rp(o['total'])} | {status_efektif(o)}{ket_alasan(o)}")
    kode = input("\nKode untuk lihat e-ticket (Enter = lewat): ").strip().upper()
    if kode:
        o = next((x for x in daftar if x["kode"] == kode), None)
        if o is None:
            print("Kode tidak ditemukan.")
        elif status_efektif(o) in ("AKTIF", "TERPAKAI"):
            print("\n" + teks_etiket(o))
        else:
            print(f"E-ticket belum tersedia, status pesanan: {status_efektif(o)}.{ket_alasan(o)}")


def batalkan():
    email = butuh_login()
    if not email:
        return
    kode = input("Kode booking: ").strip().upper()
    o = cari_order(kode)
    if o is None or o["email"] != email:
        print("Kode booking tidak ditemukan di akunmu.")
        return
    st = status_efektif(o)
    if st not in ("MENUNGGU", "AKTIF"):
        print(f"Pesanan berstatus {st}, tidak bisa dibatalkan.")
        return
    if st == "AKTIF" and sekarang() >= waktu_dt(db["events"][o["id"]]["waktu"]):
        print("Konser sudah dimulai, tiket tidak bisa dibatalkan.")
        return
    dibayar = o["total"] > 0 and (st == "AKTIF" or bool(o.get("ref")))
    if dibayar:
        print("\nKebijakan pembatalan: " + REFUND_INFO)
    if input(f"Batalkan {kode} ({o['tiket']} tiket)? (y/n): ").strip().lower() != "y":
        return
    db["events"][o["id"]]["kategori"][o["kat"]]["kuota"] += o["tiket"]
    o["status"] = "DIBATALKAN"
    o["alasan"] = "Dibatalkan oleh pelanggan"
    simpan()
    print("Berhasil, kuota dikembalikan.")
    if dibayar:
        print(f"Dana {rp(o['total'])} akan dikembalikan oleh panitia. Simpan kode booking: {kode}")


# ------------------------- MENU ADMIN: KONSER -------------------------
def input_kategori(daftar):
    """Tambah kategori tiket sebanyak yang diinginkan admin (minimal 1 kategori)."""
    print("Tambah kategori tiket. Enter pada kode = selesai.")
    while True:
        kode = input("Kode kategori baru (mis. REG, VIP, VVIP): ").strip().upper().replace(" ", "")
        if not kode:
            if daftar:
                return daftar
            print("Minimal harus ada 1 kategori.")
            continue
        if kode in daftar:
            print("Kode kategori sudah ada.")
            continue
        nama = baca_teks("Nama kategori: ")
        harga = baca_positif("Harga: ")
        kuota = baca_min("Kuota: ", 0)
        daftar[kode] = {"nama": nama, "harga": harga, "kuota": kuota}


def tambah_konser():
    print("\n--- TAMBAH KONSER ---")
    nama = baca_teks("Nama konser: ")
    waktu = baca_waktu()
    lokasi = baca_teks("Lokasi: ")
    kat = input_kategori({})
    no = id_baru(db["events"])
    db["events"][no] = konser(nama, waktu, lokasi, kat)
    simpan()
    print(f"Konser [{no}] {nama} berhasil ditambahkan.")


def ubah_konser():
    tampilkan_acara(semua=True)
    ev = db["events"].get(input("\nNomor konser yang diubah: ").strip())
    if ev is None:
        print("Konser tidak ditemukan.")
        return
    if not aktif(ev):
        print("Konser sudah selesai atau dibatalkan, tidak bisa diubah.")
        return
    print("(Kosongkan / Enter = tidak diubah)")
    n = input(f"Nama [{ev['nama']}]: ").strip()
    if n:
        ev["nama"] = n
    while True:
        w = input(f"Waktu [{ev['waktu']}] (YYYY-MM-DD HH:MM): ").strip()
        if not w:
            break
        if cek_waktu(w):
            ev["waktu"] = w
            break
    l = input(f"Lokasi [{ev['lokasi']}]: ").strip()
    if l:
        ev["lokasi"] = l
    for kat in ev["kategori"].values():
        n = input(f"Nama kategori [{kat['nama']}]: ").strip()
        if n:
            kat["nama"] = n
        kat["harga"] = baca_opsional(f"Harga {kat['nama']} [{kat['harga']}]: ", kat["harga"], 1)
        kat["kuota"] = baca_opsional(f"Sisa kuota {kat['nama']} [{kat['kuota']}]: ", kat["kuota"], 0)
    if input("Tambah kategori baru? (y/n): ").strip().lower() == "y":
        input_kategori(ev["kategori"])
    simpan()
    print("Data konser diperbarui.")


def batalkan_konser():
    """Admin membatalkan satu konser sekaligus semua pesanan MENUNGGU/AKTIF miliknya."""
    tampilkan_acara(semua=True)
    no = input("\nNomor konser yang dibatalkan (Enter = kembali): ").strip()
    if not no:
        return
    ev = db["events"].get(no)
    if ev is None:
        print("Konser tidak ditemukan.")
        return
    if ev.get("dibatalkan"):
        print("Konser ini sudah dibatalkan.")
        return
    if sudah_lewat(ev):
        print("Konser sudah selesai, tidak bisa dibatalkan.")
        return
    terdampak = [o for o in db["orders"] if o["id"] == no and o["status"] in ("MENUNGGU", "AKTIF")]
    refund = sum(o["total"] for o in terdampak if o["status"] == "AKTIF" or o.get("ref"))
    print(f"'{ev['nama']}' punya {len(terdampak)} pesanan MENUNGGU/AKTIF.")
    print(f"Dana yang perlu dikembalikan ke pelanggan (sudah disetujui / ada bukti bayar): {rp(refund)}")
    if input("Batalkan konser dan semua pesanan terkait? (y/n): ").strip().lower() != "y":
        return
    ev["dibatalkan"] = True
    for o in terdampak:
        o["status"] = "DIBATALKAN"
        o["alasan"] = "Konser dibatalkan oleh panitia"
    simpan()
    print(f"Konser dibatalkan, {len(terdampak)} pesanan ikut dibatalkan. Segera proses pengembalian dana.")


# ------------------------- MENU ADMIN: PELANGGAN & PESANAN -------------------------
def data_pelanggan():
    cari = input("Cari nama/email (Enter = semua): ").strip().lower()
    pel = {e: {"nama": u["nama"], "trx": 0, "tiket": 0, "belanja": 0}
           for e, u in db["users"].items()}              # email -> ringkasan pelanggan
    for o in db["orders"]:
        p = pel.setdefault(o["email"], {"nama": o["nama"], "trx": 0, "tiket": 0, "belanja": 0})
        if o["status"] in SAH:
            p["trx"] += 1
            p["tiket"] += o["tiket"]
            p["belanja"] += o["total"]
    print("\n--- DATA PELANGGAN ---")
    ada = False
    for email, p in pel.items():
        if cari and cari not in email and cari not in p["nama"].lower():
            continue
        ada = True
        akun = "akun terdaftar" if email in db["users"] else "tanpa akun (data lama)"
        print(f"- {p['nama']} <{email}> ({akun}) | Transaksi: {p['trx']} | "
              f"Tiket: {p['tiket']} | Total belanja: {rp(p['belanja'])}")
    if not ada:
        print("Data pelanggan tidak ditemukan.")


def laporan():
    if not db["orders"]:
        print("Belum ada penjualan.")
        return
    gtr = gtiket = gfn = ghasil = gpajak = 0
    print("\n--- LAPORAN PENJUALAN (hanya pesanan yang sudah disetujui) ---")
    for no, ev in db["events"].items():
        tr = tiket = fn = hasil = pajak = 0
        for o in db["orders"]:
            if o["id"] != no or o["status"] not in SAH:
                continue
            tr += 1
            tiket += o["tiket"]
            fn += o.get("n_fnb", 0)
            hasil += o["total"]
            pajak += o.get("pajak", 0)
        tag = " [DIBATALKAN]" if ev.get("dibatalkan") else ""
        print(f"[{no}] {ev['nama']}{tag}\n     Transaksi: {tr} | Tiket: {tiket} "
              f"| F&B: {fn} | Pajak: {rp(pajak)} | Pendapatan: {rp(hasil)}")
        gtr, gtiket, gfn, ghasil, gpajak = gtr + tr, gtiket + tiket, gfn + fn, ghasil + hasil, gpajak + pajak
    print("-" * 55)
    print(f"TOTAL  Transaksi: {gtr} | Tiket: {gtiket} | F&B: {gfn} | Pajak: {rp(gpajak)} | Pendapatan: {rp(ghasil)}")


# ------------------------- MENU ADMIN: VERIFIKASI PESANAN -------------------------
def verifikasi_pesanan():
    while True:
        antre = [o for o in db["orders"] if status_efektif(o) == "MENUNGGU"]
        print("\n--- PESANAN MENUNGGU VERIFIKASI ---")
        if not antre:
            print("Tidak ada pesanan yang menunggu.")
            return
        for o in antre:
            print(f"- {o['kode']} | {o['nama']} <{o['email']}> | {o['acara']} | "
                  f"{o['tiket']}x {o['kat']} | F&B: {o['fnb']} | {rp(o['total'])} | "
                  f"dipesan {o['waktu_pesan']}\n    Pembayaran: {o.get('metode', '-')} | Ref: {o.get('ref') or '-'}")
        kode = input("\nKode yang diverifikasi (Enter = kembali): ").strip().upper()
        if not kode:
            return
        o = next((x for x in antre if x["kode"] == kode), None)
        if o is None:
            print("Kode tidak ada di daftar menunggu.")
            continue
        p = input("1 = Setujui, 2 = Tolak, Enter = batal: ").strip()
        if p == "1" and sudah_lewat(db["events"][o["id"]]):
            print("Konser sudah lewat, pesanan hanya bisa ditolak.")
        elif p == "1":
            o["status"] = "AKTIF"
            o["waktu_verifikasi"] = sekarang().strftime(FORMAT_WAKTU)
            simpan()
            print("Pesanan DISETUJUI. E-ticket sekarang tersedia untuk pelanggan.")
        elif p == "2":
            alasan = baca_teks("Alasan penolakan (akan terlihat oleh pelanggan): ")
            db["events"][o["id"]]["kategori"][o["kat"]]["kuota"] += o["tiket"]
            o["status"] = "DITOLAK"
            o["alasan"] = alasan + (" (jika sudah membayar, hubungi panitia untuk refund)" if o["total"] else "")
            simpan()
            print("Pesanan DITOLAK, kuota dikembalikan.")


# ------------------------- MENU ADMIN: VALIDASI TIKET -------------------------
def validasi_tiket():
    kode = input("Kode tiket: ").strip().upper()
    o = cari_order(kode)
    if o is None:
        print("DITOLAK: kode tiket tidak ditemukan.")
        return
    ev = db["events"][o["id"]]
    tgl = waktu_dt(ev["waktu"]).date()
    print(f"\n{o['nama']} | {o['acara']} | {o['tiket']}x {o['kat']}")
    print(f"Jadwal: {fmt_waktu(ev['waktu'])}")
    st = status_efektif(o)
    if st == "DIBATALKAN":
        print("DITOLAK: tiket sudah dibatalkan." + (f" ({o['alasan']})" if o.get("alasan") else ""))
    elif st == "MENUNGGU":
        print("DITOLAK: pesanan belum diverifikasi admin.")
    elif st == "DITOLAK":
        print("DITOLAK: pesanan ini sudah ditolak admin.")
    elif st == "TERPAKAI":
        print(f"DITOLAK: tiket sudah dipakai ({o.get('waktu_validasi', '-')}).")
    elif st == "KEDALUWARSA":
        if o["status"] == "AKTIF":
            o["status"] = "KEDALUWARSA"
            simpan()
        print("DITOLAK: tiket KEDALUWARSA, konser sudah lewat.")
    elif tgl > sekarang().date():
        print(f"DITOLAK: belum waktunya, tiket hanya berlaku pada {fmt_waktu(ev['waktu'])}.")
    elif input(f"Identitas sesuai nama '{o['nama']}'? (y/n): ").strip().lower() == "y":
        o["status"] = "TERPAKAI"
        o["waktu_validasi"] = sekarang().strftime(FORMAT_WAKTU)
        simpan()
        print(f"TIKET VALID. {o['tiket']} orang dipersilakan masuk.")
    else:
        print("DITOLAK: identitas tidak sesuai.")


# ------------------------- MENU ADMIN: F&B, PROMO, PENGATURAN -------------------------
def kelola_fnb():
    while True:
        print("\n--- KELOLA F&B ---")
        for no, p in db["paket_fnb"].items():
            print(f"[{no}] {p['nama']} - {rp(p['harga'])}")
        if not db["paket_fnb"]:
            print("(belum ada paket)")
        print("1. Tambah  2. Ubah  3. Hapus  0. Kembali")
        p = input("Pilih: ").strip()
        if p == "1":
            nama = baca_teks("Nama paket: ")
            db["paket_fnb"][id_baru(db["paket_fnb"])] = {"nama": nama, "harga": baca_positif("Harga: ")}
            simpan()
        elif p == "2":
            no = input("Nomor paket: ").strip()
            if no in db["paket_fnb"]:
                pk = db["paket_fnb"][no]
                pk["nama"] = input(f"Nama [{pk['nama']}] (Enter = tetap): ").strip() or pk["nama"]
                pk["harga"] = baca_opsional(f"Harga [{pk['harga']}] (Enter = tetap): ", pk["harga"], 1)
                simpan()
            else:
                print("Paket tidak ditemukan.")
        elif p == "3":
            no = input("Nomor paket: ").strip()
            if no in db["paket_fnb"]:
                del db["paket_fnb"][no]
                simpan()
                print("Paket dihapus.")
            else:
                print("Paket tidak ditemukan.")
        elif p == "0":
            return
        else:
            print("Pilihan tidak valid.")


def kelola_promo():
    while True:
        print("\n--- KELOLA PROMO ---")
        for kode, pr in db["promo"].items():
            sampai = pr.get("berlaku_sampai", "") or "tanpa batas"
            maks = pr.get("maks_pakai", 0)
            pakai = pemakaian_promo(kode)
            pemakaian = f"{pakai}/{maks}" if maks else f"{pakai} (tak terbatas)"
            print(f"- {kode}: {pr['ket']} | berlaku s/d {sampai} | dipakai {pemakaian} | 1x per email")
        if not db["promo"]:
            print("(belum ada promo)")
        print("1. Tambah  2. Hapus  0. Kembali")
        p = input("Pilih: ").strip()
        if p == "1":
            kode = baca_teks("Kode promo: ").upper().replace(" ", "")
            if kode in db["promo"]:
                print("Kode sudah ada.")
                continue
            tipe = input("Tipe (1 = persen, 2 = nominal): ").strip()
            if tipe == "1":
                nilai = baca_positif("Persen diskon (1-100): ", 100)
                ket = f"Diskon {nilai}%"
            elif tipe == "2":
                nilai = baca_positif("Nominal potongan: ")
                ket = f"Potongan {rp(nilai)}"
            else:
                print("Tipe tidak valid.")
                continue
            sampai = input("Berlaku sampai (YYYY-MM-DD, Enter = tanpa batas): ").strip()
            while sampai and not cek_tanggal(sampai):
                sampai = input("Berlaku sampai (YYYY-MM-DD, Enter = tanpa batas): ").strip()
            maks = baca_min("Batas total pemakaian (0 = tanpa batas): ", 0)
            db["promo"][kode] = {"tipe": "persen" if tipe == "1" else "nominal",
                                 "nilai": nilai, "ket": ket,
                                 "berlaku_sampai": sampai, "maks_pakai": maks}
            simpan()
        elif p == "2":
            kode = input("Kode promo: ").strip().upper()
            if kode in db["promo"]:
                del db["promo"][kode]
                simpan()
                print("Promo dihapus.")
            else:
                print("Promo tidak ditemukan.")
        elif p == "0":
            return
        else:
            print("Pilihan tidak valid.")


def kelola_metode():
    while True:
        print("\n--- KELOLA METODE PEMBAYARAN ---")
        for no, m in db["metode_bayar"].items():
            ref = "wajib kode referensi" if m["perlu_ref"] else "tanpa kode referensi"
            print(f"[{no}] {m['nama']} | {m['info']} | {ref}")
        if not db["metode_bayar"]:
            print("(belum ada metode)")
        print("1. Tambah  2. Hapus  0. Kembali")
        p = input("Pilih: ").strip()
        if p == "1":
            nama = baca_teks("Nama metode: ")
            info = baca_teks("Petunjuk pembayaran: ")
            perlu = input("Pelanggan wajib mengisi kode referensi? (y/n): ").strip().lower() == "y"
            db["metode_bayar"][id_baru(db["metode_bayar"])] = {"nama": nama, "info": info, "perlu_ref": perlu}
            simpan()
        elif p == "2":
            no = input("Nomor metode: ").strip()
            if no in db["metode_bayar"]:
                del db["metode_bayar"][no]
                simpan()
                print("Metode dihapus.")
            else:
                print("Metode tidak ditemukan.")
        elif p == "0":
            return
        else:
            print("Pilihan tidak valid.")


def pengaturan():
    print("\n--- PENGATURAN ---")
    print(f"1. Biaya admin per tiket (sekarang {rp(db['admin_per_tiket'])})")
    print(f"2. Batas tiket per pembeli untuk satu konser (sekarang {db['maks_tiket']})")
    print("3. Ganti password admin")
    print(f"4. Pajak hiburan atas harga tiket (sekarang {db['pajak_persen']}%)")
    print("0. Kembali")
    p = input("Pilih: ").strip()
    if p == "1":
        db["admin_per_tiket"] = baca_min("Biaya admin baru: ", 0)
        simpan()
        print("Tersimpan.")
    elif p == "2":
        db["maks_tiket"] = baca_positif("Batas tiket baru: ")
        simpan()
        print("Tersimpan.")
    elif p == "3":
        if hash_pw(input("Password lama: ").strip()) != db["admin_pass"]:
            print("Password lama salah.")
            return
        baru = baca_teks("Password baru (min 4 karakter): ")
        if len(baru) < 4:
            print("Terlalu pendek.")
            return
        db["admin_pass"] = hash_pw(baru)
        simpan()
        print("Password diganti.")
    elif p == "4":
        db["pajak_persen"] = baca_rentang("Pajak baru dalam persen (0-100): ", 0, 100)
        simpan()
        print("Tersimpan. Berlaku untuk pesanan berikutnya.")


# ------------------------- LOGIN & MENU UTAMA -------------------------
def login_admin():
    for i in range(1, 4):
        u = input("Username: ").strip()
        pw = input("Password: ").strip()
        if u == db["admin_user"] and hash_pw(pw) == db["admin_pass"]:
            print("Login berhasil.")
            return True
        print(f"Login gagal ({i}/3).")
    print("Terlalu banyak percobaan.")
    return False


ADMIN_MENU = dict(enumerate([
    ("Verifikasi pesanan", verifikasi_pesanan),
    ("Lihat semua konser", lambda: tampilkan_acara(semua=True)),
    ("Tambah konser", tambah_konser),
    ("Ubah konser", ubah_konser),
    ("Batalkan konser", batalkan_konser),
    ("Data pelanggan", data_pelanggan),
    ("Laporan penjualan", laporan),
    ("Validasi tiket (pintu masuk)", validasi_tiket),
    ("Kelola F&B", kelola_fnb),
    ("Kelola promo", kelola_promo),
    ("Kelola metode pembayaran", kelola_metode),
    ("Pengaturan", pengaturan)], 1))
ADMIN_MENU = {str(no): m for no, m in ADMIN_MENU.items()}


def menu_admin():
    if not login_admin():
        return
    while True:
        print("\n=== MENU ADMIN ===")
        antre = sum(o["status"] == "MENUNGGU" for o in db["orders"])
        if antre:
            print(f"(!) {antre} pesanan menunggu verifikasi")
        for no, (label, _) in ADMIN_MENU.items():
            print(f"{no}. {label}")
        print("0. Logout")
        p = input("Pilih: ").strip()
        if p == "0":
            print("Logout.")
            return
        if p in ADMIN_MENU:
            ADMIN_MENU[p][1]()
        else:
            print("Pilihan tidak valid.")


def menu_pengunjung():
    while True:
        email = sesi["email"]
        menu = {"1": ("Lihat Daftar Konser", tampilkan_acara),
                "2": ("Pesan Tiket", pesan),
                "3": ("Riwayat Pesanan", riwayat),
                "4": ("Batalkan Pesanan", batalkan),
                "5": ("Akun (login / daftar / logout)", menu_akun)}
        print("\n=== MENU PENGUNJUNG ===")
        if email:
            print(f"Login sebagai: {db['users'][email]['nama']}")
        else:
            print("Belum login (login diperlukan untuk memesan)")
        for no, (label, _) in menu.items():
            print(f"{no}. {label}")
        print("0. Kembali (ganti peran, otomatis logout)")
        p = input("Pilih: ").strip()
        if p == "0":
            sesi["email"] = None
            return
        if p in menu:
            menu[p][1]()
        else:
            print("Pilihan tidak valid.")


def main():
    while True:
        print("\n=== SISTEM TIKET KONSER MUSIK ===")
        print("Masuk sebagai:\n1. Pengunjung\n2. Admin\n0. Keluar")
        p = input("Pilih: ").strip()
        if p == "1":
            menu_pengunjung()
        elif p == "2":
            menu_admin()
        elif p == "0":
            print("Terima kasih!")
            break
        else:
            print("Pilihan tidak valid.")


if __name__ == "__main__":
    kunci = socket.socket()          
    try:
        kunci.bind(("127.0.0.1", 50573))
    except OSError:
        print("Program tidak bisa dibuka. Kemungkinan sudah berjalan di jendela lain.")
    else:
        db = muat()                  
        try:
            main()
        except (KeyboardInterrupt, EOFError):
            print("\nProgram dihentikan.")