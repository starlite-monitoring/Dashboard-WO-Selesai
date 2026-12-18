#!/usr/bin/env python3
"""
Cek status ONU pelanggan WO Visit lewat API Eksternal OLT Inventory,
lalu tulis hasilnya ke sheet STATUS_ONU (dibaca oleh Dashboard WO Visit).

Jalankan di komputer/server yang IP-nya sudah didaftarkan admin API.
Hanya memakai pustaka bawaan Python 3.8+ (tidak perlu pip install).

Pengaturan (kunci API, URL Apps Script, dll.) dibaca dari file
cek_onu_config.json di folder yang sama, atau dari variabel lingkungan.
Lihat README.md.
"""
import csv
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

WIB = timezone(timedelta(hours=7))
HERE = os.path.dirname(os.path.abspath(__file__))

DEFAULT = {
    "api_base": "https://inv-sys.ije-weave.com/api/ext/v1",
    "api_key": "",                      # WAJIB. Jangan dibagikan / diupload ke GitHub.
    "apps_script_url": "",              # WAJIB. URL Web App dari status_onu.gs
    "apps_script_secret": "",           # WAJIB. Sama dengan ONU_SECRET di Apps Script
    "spreadsheet_id": "1Ki9oR-ODT7unF35LXDKR5fRFKxWSe87ckTVZLyzMz9M",
    "wo_sheet_gid": "585283091",        # sheet WO VISIT (sama dengan sumber dashboard)
    "sn_sheet_name": "SN_PELANGGAN",    # sheet pemetaan ID Pelanggan -> SN ONU
    "hari_terakhir": 7,                 # selain WO OPEN, cek juga WO yang dibuat N hari terakhir
    "cek_semua_wo": False,              # True = cek semua pelanggan di sheet WO VISIT
    "jeda_detik": 2.1,                  # batas API 30 permintaan/menit
    "ukuran_batch": 50,                 # maksimal 50 SN per permintaan
}

ENV = {
    "api_key": "ONU_API_KEY",
    "apps_script_url": "ONU_APPS_SCRIPT_URL",
    "apps_script_secret": "ONU_APPS_SCRIPT_SECRET",
    "api_base": "ONU_API_BASE",
}

HEADER_OUT = ["ID Pelanggan", "SN ONU", "Status ONU", "Status PON", "Status OLT", "OLT",
              "Lokasi PON", "Data Per", "Data Lama", "Dicek Pada", "Keterangan"]

ALIAS_CUST = ["customerid", "idpelanggan", "custid", "idcustomer", "nolayanan", "nomorlayanan", "serviceid"]
ALIAS_SN = ["snonu", "snont", "serialnumber", "serialnumberonu", "onusn", "ontsn", "sn"]
ALIAS_STATUS = ["statuscategory", "status"]
ALIAS_CREATED = ["workordercreatedat", "createdat", "tanggalcreate", "tglcreate", "tanggaldibuat", "createddate"]


def log(msg):
    print(datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def load_config():
    cfg = dict(DEFAULT)
    path = os.path.join(HERE, "cek_onu_config.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            cfg.update(json.load(f))
    for k, env in ENV.items():
        if os.environ.get(env):
            cfg[k] = os.environ[env]
    missing = [k for k in ("api_key", "apps_script_url", "apps_script_secret") if not cfg.get(k)]
    if missing:
        sys.exit("Pengaturan belum lengkap: " + ", ".join(missing) + ". Isi cek_onu_config.json (lihat README.md).")
    return cfg


def norm(s):
    return "".join(ch for ch in str(s).lower() if ch.isalnum())


def norm_sn(s):
    return "".join(ch for ch in str(s).upper() if ch.isalnum())


def find_col(header, aliases):
    h = [norm(x) for x in header]
    for a in aliases:
        if a in h:
            return h.index(a)
    for a in aliases:
        if len(a) > 3:
            for i, x in enumerate(h):
                if a in x:
                    return i
    return -1


def http(url, data=None, headers=None, timeout=60):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


def read_sheet_csv(cfg, gid=None, sheet=None):
    base = f"https://docs.google.com/spreadsheets/d/{cfg['spreadsheet_id']}/gviz/tq?tqx=out:csv&headers=1"
    url = base + (f"&gid={gid}" if gid else "&sheet=" + urllib.parse.quote(sheet))
    rows = list(csv.reader(io.StringIO(http(url))))
    return rows[0] if rows else [], rows[1:]


def parse_dt(s):
    s = str(s).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y",
                "%m/%d/%Y %H:%M:%S", "%m/%d/%Y"):
        try:
            return datetime.strptime(s[:19], fmt)
        except ValueError:
            pass
    return None


def pilih_pelanggan(cfg):
    """Daftar ID pelanggan dari sheet WO VISIT (+ SN bila sheet itu sudah punya kolom SN)."""
    header, rows = read_sheet_csv(cfg, gid=cfg["wo_sheet_gid"])
    ic, isn = find_col(header, ALIAS_CUST), find_col(header, ALIAS_SN)
    ist, icr = find_col(header, ALIAS_STATUS), find_col(header, ALIAS_CREATED)
    if ic < 0:
        sys.exit("Kolom ID Pelanggan tidak ditemukan di sheet WO VISIT.")
    batas = datetime.now() - timedelta(days=int(cfg["hari_terakhir"]))
    pilih, sn_wo = {}, {}
    for r in rows:
        if ic >= len(r) or not r[ic].strip():
            continue
        cust = r[ic].strip()
        st = r[ist].strip().lower() if 0 <= ist < len(r) else ""
        is_open = st not in ("wo sudah selesai", "wo di batalkan")
        baru = False
        if 0 <= icr < len(r):
            d = parse_dt(r[icr])
            baru = bool(d and d >= batas)
        if cfg["cek_semua_wo"] or is_open or baru:
            pilih[cust] = True
            if 0 <= isn < len(r) and r[isn].strip():
                sn_wo[norm_sn(cust)] = r[isn].strip()
    log(f"Sheet WO VISIT: {len(rows)} baris, {len(pilih)} pelanggan dipilih untuk dicek.")
    return list(pilih), sn_wo


def peta_sn(cfg):
    """Sheet SN_PELANGGAN: kolom ID Pelanggan dan SN ONU (boleh lebih dari satu SN, pisahkan dengan koma)."""
    try:
        header, rows = read_sheet_csv(cfg, sheet=cfg["sn_sheet_name"])
    except urllib.error.HTTPError as e:
        log(f"Sheet {cfg['sn_sheet_name']} tidak bisa dibaca ({e.code}).")
        return {}
    ic, isn = find_col(header, ALIAS_CUST), find_col(header, ALIAS_SN)
    if ic < 0 or isn < 0:
        log(f"Sheet {cfg['sn_sheet_name']} harus punya kolom 'ID Pelanggan' dan 'SN ONU'.")
        return {}
    out = {}
    for r in rows:
        if max(ic, isn) < len(r) and r[ic].strip() and r[isn].strip():
            out[norm_sn(r[ic])] = r[isn].strip()
    log(f"Sheet {cfg['sn_sheet_name']}: {len(out)} pelanggan punya SN.")
    return out


def api_lookup(cfg, sns):
    """POST /onu/lookup untuk maks 50 SN. Mengembalikan {SN_normal: hasil}."""
    url = cfg["api_base"].rstrip("/") + "/onu/lookup"
    body = json.dumps({"sns": sns}).encode()
    headers = {"Authorization": "Bearer " + cfg["api_key"], "Content-Type": "application/json", "Accept": "application/json"}
    for percobaan in range(4):
        try:
            data = json.loads(http(url, body, headers))
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and percobaan < 3:
                tunggu = int(e.headers.get("Retry-After") or 30)
                log(f"API {e.code}, menunggu {tunggu} detik lalu coba lagi.")
                time.sleep(tunggu)
                continue
            if e.code in (401, 403):
                sys.exit(f"API menolak ({e.code}). Periksa kunci API dan pastikan IP komputer ini sudah didaftarkan admin.")
            raise
    items = data.get("results") or data.get("items") or data.get("data") if isinstance(data, dict) else data
    if isinstance(data, dict) and items is None and "sn" in data:
        items = [data]
    out = {}
    for it in items or []:
        if isinstance(it, dict) and it.get("sn"):
            out[norm_sn(it["sn"])] = it
    if sns and not out:
        kunci = list(data.keys()) if isinstance(data, dict) else type(data).__name__
        log(f"Peringatan: format jawaban API tidak dikenali (kunci: {kunci}). Kirim pesan ini ke pembuat skrip.")
    return out


def wib(iso):
    if not iso:
        return ""
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return d.astimezone(WIB).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return str(iso)


def baris_hasil(cust, sn_text, hasil_per_sn, dicek):
    """Satu baris STATUS_ONU per pelanggan. Bila ada beberapa SN, pakai yang online bila ada."""
    sns = [s.strip() for s in sn_text.replace(";", ",").split(",") if s.strip()]
    kandidat = []
    for sn in sns:
        h = hasil_per_sn.get(norm_sn(sn))
        if not h or not h.get("found"):
            continue
        matches = h.get("matches") or []
        for m in matches:
            kandidat.append((sn, h, m))
    if not kandidat:
        return [cust, sn_text, "", "", "", "", "", "", "", dicek, "SN tidak ditemukan"]
    urut = {"online": 0, "offline": 1}
    sn, h, m = sorted(kandidat, key=lambda x: urut.get(((x[2].get("onu") or {}).get("status")), 2))[0]
    onu, pon = m.get("onu") or {}, m.get("ponStatus") or {}
    olt, lok = m.get("olt") or {}, m.get("lokasi") or {}
    stale = bool(onu.get("stale")) or bool(pon.get("stale"))
    ket = []
    if h.get("duplicate"):
        ket.append("SN tercatat di lebih dari satu OLT")
    if pon.get("status") == "loss_suspected":
        ket.append("Kemungkinan PON loss, perlu verifikasi")
    lokasi = f"{lok.get('ponLabel', '')} ONU {lok.get('onuId', '')}".strip() if lok else ""
    return [cust, sn, onu.get("status", "unknown"), pon.get("status", ""), m.get("oltStatus", ""),
            olt.get("hostname", ""), lokasi, wib(onu.get("dataAsOf")), "Ya" if stale else "Tidak", dicek, "; ".join(ket)]


def kirim_ke_sheet(cfg, rows):
    body = json.dumps({"secret": cfg["apps_script_secret"], "header": HEADER_OUT, "rows": rows}).encode()
    res = http(cfg["apps_script_url"], body, {"Content-Type": "application/json"}, timeout=120)
    try:
        j = json.loads(res)
    except ValueError:
        sys.exit("Apps Script tidak mengembalikan JSON. Periksa URL Web App dan izin aksesnya.")
    if not j.get("ok"):
        sys.exit("Apps Script menolak: " + str(j.get("error")))
    log(f"Sheet STATUS_ONU diperbarui: {j.get('n')} baris.")


def main():
    cfg = load_config()
    pelanggan, sn_wo = pilih_pelanggan(cfg)
    peta = peta_sn(cfg)
    peta.update(sn_wo)  # SN dari sheet WO VISIT (bila ada) diutamakan
    dicek = datetime.now(WIB).strftime("%Y-%m-%d %H:%M")

    punya_sn = [c for c in pelanggan if peta.get(norm_sn(c))]
    tanpa_sn = len(pelanggan) - len(punya_sn)
    semua_sn = []
    for c in punya_sn:
        for s in peta[norm_sn(c)].replace(";", ",").split(","):
            n = norm_sn(s)
            if len(n) >= 6 and n not in semua_sn:
                semua_sn.append(n)
    log(f"{len(punya_sn)} pelanggan punya SN ({len(semua_sn)} SN), {tanpa_sn} pelanggan belum punya SN.")

    hasil, b = {}, int(cfg["ukuran_batch"])
    for i in range(0, len(semua_sn), b):
        hasil.update(api_lookup(cfg, semua_sn[i:i + b]))
        log(f"Dicek {min(i + b, len(semua_sn))}/{len(semua_sn)} SN")
        if i + b < len(semua_sn):
            time.sleep(float(cfg["jeda_detik"]))

    rows = [baris_hasil(c, peta[norm_sn(c)], hasil, dicek) for c in punya_sn]
    rows += [[c, "", "", "", "", "", "", "", "", dicek, "SN belum tercatat"] for c in pelanggan if not peta.get(norm_sn(c))]
    kirim_ke_sheet(cfg, rows)
    on = sum(1 for r in rows if r[2] == "online")
    off = sum(1 for r in rows if r[2] == "offline")
    log(f"Selesai. Aktif {on}, tidak aktif {off}, lainnya {len(rows) - on - off}.")


if __name__ == "__main__":
    main()
