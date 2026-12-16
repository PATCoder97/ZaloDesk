#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zalo PC 26.12.x - tat ASAR integrity bang cach flip electron fuse trong Zalo.exe.

Chi can Python 3.8+ (stdlib). KHONG can node / npx / mang.

Vi sao phai lam buoc nay:
    Zalo.exe bat fuse EnableEmbeddedAsarIntegrityValidation. Exe nhuong mot khoi
    integrity (hash header + hash tung block 4MB cua app.asar) vao trong chinh no.
    Sua app.asar => block hash lech => Electron in "ASAR Integrity Violation"
    roi thoat. Tat fuse = Electron bo qua buoc so hash => asar da patch chay duoc.

Lenh:
    scan              chi doc, khong ghi 1 byte nao
    apply             flip fuse (mac dinh: integrity=off, node-cli-inspect=on)
    restore           copy lai Zalo.exe.orig
    state             in ngan gon trang thai fuse hien tai

Vi du:
    python ZaloFuse.py scan  -Dir "F:\\Zalo\\Zalo\\Zalo-26.12.10\\resources"
    python ZaloFuse.py apply -Dir "F:\\Zalo\\Zalo\\Zalo-26.12.10\\resources"
    python ZaloFuse.py restore -Dir "F:\\Zalo\\Zalo\\Zalo-26.12.10"
"""

import argparse
import hashlib
import os
import shutil
import sys

# Electron fuse wire: sentinel + 1 byte version + 1 byte count + count chars ('0'/'1'/'r')
SENTINEL = b"dL7pKGdnNz796PbbjQWNKmHXBZaB9tsX"

FUSE_NAMES = [
    "RunAsNode",
    "EnableCookieEncryption",
    "EnableNodeOptionsEnvironmentVariable",
    "EnableNodeCliInspectArguments",
    "EnableEmbeddedAsarIntegrityValidation",
    "OnlyLoadAppFromAsar",
    "LoadBrowserProcessSpecificV8Snapshot",
    "GrantFileProtocolExtraPrivileges",
]

IDX_NODE_INSPECT = 3
IDX_ASAR_INTEGRITY = 4
IDX_ONLY_ASAR = 5

EXE_GUESS = ["Zalo.exe", "Zalo", "app.exe"]

# dau vet patch asar (de bao cao trang thai, khong dung de ghi)
GUARD_PAT = b"if (!app.isPackaged) return false;"
GUARD_NEW = b"if (!0)return false;/*zzzzzzzzzz*/"
DEVTOOLS_PAT = b'function r(){return!1}n.r(t),n.d(t,"canOpenDevTools"'
DEVTOOLS_NEW = b'function r(){return!0}n.r(t),n.d(t,"canOpenDevTools"'


# ------------------------------------------------------------------ paths
def resolve(start):
    p = os.path.abspath(start)
    if not os.path.exists(p):
        raise SystemExit("Khong tim thay: %s" % p)

    exe = None
    asar = None
    resources = None

    if os.path.isfile(p):
        low = p.lower()
        if low.endswith(".asar"):
            asar = p
            resources = os.path.dirname(p)
        elif low.endswith(".exe"):
            exe = p
            install = os.path.dirname(p)
            resources = os.path.join(install, "resources")
    else:
        cands = []
        for root in (p, os.path.join(p, ".."), os.path.join(p, "..", "..")):
            root = os.path.abspath(root)
            if os.path.isfile(os.path.join(root, "resources", "app.asar")):
                cands.append(root)
            if os.path.basename(root).lower() == "resources" and \
               os.path.isfile(os.path.join(root, "app.asar")):
                cands.append(root)
            for g in EXE_GUESS:
                if os.path.isfile(os.path.join(root, g)):
                    cands.append(root)
        if not cands:
            raise SystemExit(
                "Khong tim thay Zalo (resources\\app.asar). Chay lai voi "
                '-Dir "<thu muc cai Zalo>"')
        install = cands[0]
        resources = os.path.join(install, "resources")

    if exe is None:
        for g in EXE_GUESS:
            c = os.path.join(os.path.dirname(resources) if os.path.basename(
                resources).lower() == "resources" else resources, g)
            if os.path.isfile(c):
                exe = c
                break
    if exe is None:
        for g in EXE_GUESS:
            c = os.path.join(os.path.dirname(resources), g)
            if os.path.isfile(c):
                exe = c
                break
    if asar is None:
        c = os.path.join(resources, "app.asar")
        if os.path.isfile(c):
            asar = c
    if exe is None:
        raise SystemExit("Khong tim thay Zalo.exe (dat -Dir la thu muc cai Zalo)")
    return os.path.dirname(exe), resources, asar, exe


# ------------------------------------------------------------------ fuses
def find_wires(data):
    """Tra ve moi vi tri sentinel hop le: (sentinel_off, wire_off, ver, cnt, wire bytes)."""
    out = []
    start = 0
    n = len(data)
    while True:
        i = data.find(SENTINEL, start)
        if i < 0:
            break
        start = i + 1
        base = i + len(SENTINEL)
        if base + 2 > n:
            continue
        ver = data[base]
        cnt = data[base + 1]
        if not (1 <= ver <= 3) or not (1 <= cnt <= 32):
            continue
        wire = data[base + 2:base + 2 + cnt]
        if len(wire) != cnt:
            continue
        if any(chr(c) not in "01r" for c in wire):
            continue
        out.append((i, base + 2, ver, cnt, wire))
    return out


def states(wire):
    res = []
    for k, c in enumerate(wire):
        ch = chr(c)
        name = FUSE_NAMES[k] if k < len(FUSE_NAMES) else ("Fuse#%d" % k)
        res.append((k, name, {"0": "off", "1": "on", "r": "removed"}.get(ch, ch)))
    return res


def read_exe(exe):
    with open(exe, "rb") as f:
        return bytearray(f.read())


def short_hash(data):
    return hashlib.sha256(bytes(data[:1 << 20])).hexdigest()[:16]


# ------------------------------------------------------------------ asar state
def asar_state(asar):
    if not asar or not os.path.isfile(asar):
        return "khong thay app.asar"
    with open(asar, "rb") as f:
        head = f.read(4 << 20)
        size = os.fstat(f.fileno()).st_size
    g = head.count(GUARD_PAT)
    d = head.count(DEVTOOLS_PAT)
    if g == 0 and d == 0:
        # co the patch nam sau 4MB dau, doc ca file neu nho
        if size <= (200 << 20):
            with open(asar, "rb") as f:
                whole = f.read()
            g = whole.count(GUARD_PAT)
            d = whole.count(DEVTOOLS_PAT)
    if g or d:
        return "CHUA patch (con %d guard, %d devtools)" % (g, d)
    return "da patch (guard=0, devtools=0)"


# ------------------------------------------------------------------ commands
def cmd_scan(args):
    install, resources, asar, exe = resolve(args.dir)
    print("== PATHS")
    print("  install     : %s" % install)
    print("  resources   : %s" % resources)
    if asar:
        print("  app.asar    : %s  (%.1f MB)" % (asar, os.path.getsize(asar) / 1048576.0))
    print("  exe         : %s  (%.1f MB)" % (exe, os.path.getsize(exe) / 1048576.0))
    bak = exe + ".orig"
    print("  backup exe  : %s" % ("co" if os.path.isfile(bak) else "chua co"))

    print("\n== ASAR PATCH STATE")
    print("  %s" % asar_state(asar))

    data = read_exe(exe)
    print("\n== FUSE WIRE")
    wires = find_wires(data)
    if not wires:
        print("  KHONG tim thay fuse wire trong exe.")
        print("  -> ban nay khong phai Electron co fuse, hoac exe bi pack lai.")
        print("  -> dung cach khac, xem README.")
        return 2
    print("  tim thay %d ung vien" % len(wires))
    best = wires[0]
    for (soff, woff, ver, cnt, wire) in wires:
        print("  @%d (cach cuoi file %d byte) ver=%d count=%d wire=%s"
              % (soff, len(data) - soff, ver, cnt, wire.decode("latin-1")))
    soff, woff, ver, cnt, wire = best
    print("\n== FUSE STATES (ung vien dau tien)")
    for k, name, st in states(wire):
        print("    %-40s %s" % (name, st))

    print("\n== EXE HEAD HASH (doi chieu sau khi flip)")
    print("  sha256(1MB dau) = %s" % short_hash(data))
    print("  size            = %d" % len(data))

    if len(wire) > IDX_ASAR_INTEGRITY:
        cur = chr(wire[IDX_ASAR_INTEGRITY])
        print("\n== KET LUAN")
        if cur == "1":
            print("  ASAR integrity dang BAT -> chay:  python ZaloFuse.py apply ...")
        else:
            print("  ASAR integrity dang TAT  -> khong can lam gi, mo Zalo lai.")
    return 0


def cmd_state(args):
    install, resources, asar, exe = resolve(args.dir)
    data = read_exe(exe)
    wires = find_wires(data)
    if not wires:
        print("khong tim thay fuse wire")
        return 2
    soff, woff, ver, cnt, wire = wires[0]
    print("exe   : %s" % exe)
    print("wire  : %s" % wire.decode("latin-1"))
    for k, name, st in states(wire):
        print("  %-40s %s" % (name, st))
    print("asar  : %s" % asar_state(asar))
    return 0


def cmd_apply(args):
    install, resources, asar, exe = resolve(args.dir)
    data = read_exe(exe)
    wires = find_wires(data)
    if not wires:
        raise SystemExit("Khong tim thay fuse wire -> dung lai, gui toi output cua scan.")

    soff, woff, ver, cnt, wire = wires[0]
    new = bytearray(wire)

    want = []
    if len(wire) > IDX_ASAR_INTEGRITY:
        want.append((IDX_ASAR_INTEGRITY, "0", "EnableEmbeddedAsarIntegrityValidation=off"))
    else:
        raise SystemExit("wire chi co %d fuse, khong co o integrity -> ban Electron qua cu."
                         % len(wire))
    if args.inspect and len(wire) > IDX_NODE_INSPECT:
        want.append((IDX_NODE_INSPECT, "1", "EnableNodeCliInspectArguments=on"))
    if args.app_dir and len(wire) > IDX_ONLY_ASAR:
        want.append((IDX_ONLY_ASAR, "0", "OnlyLoadAppFromAsar=off"))

    changed = []
    for idx, val, label in want:
        cur = chr(new[idx])
        if cur == val:
            print("  = %s (da dung)" % label)
            continue
        new[idx] = ord(val)
        changed.append((label, cur, val))

    if not changed:
        print("\nKhong co gi phai sua. Mo Zalo lai binh thuong.")
        return 0

    print("== SE DOI (cung do dai file, chi %d byte)" % len(changed))
    for label, cur, val in changed:
        print("  %s : %s -> %s" % (label, cur, val))

    if args.dry:
        print("\n--dry: khong ghi gi.")
        return 0

    bak = exe + ".orig"
    if not os.path.isfile(bak):
        print("\n== BACKUP")
        print("  dang copy exe -> %s (co the mat vai giay)" % os.path.basename(bak))
        shutil.copy2(exe, bak)
    else:
        print("\n== BACKUP")
        print("  da co san: %s (giu nguyen)" % os.path.basename(bak))

    try:
        with open(exe, "r+b") as f:
            f.seek(woff)
            f.write(bytes(new))
            f.flush()
            os.fsync(f.fileno())
    except PermissionError:
        raise SystemExit("Khong ghi duoc Zalo.exe -> Zalo dang chay. Tat han Zalo "
                         "(khay he thong -> Quit) roi chay lai.")
    except OSError as e:
        raise SystemExit("Ghi that bai: %s" % e)

    # doc lai de kiem chung
    data2 = read_exe(exe)
    wires2 = find_wires(data2)
    if not wires2:
        print("  !! doc lai khong thay fuse wire - chay restore ngay!")
        return 3
    _, _, _, _, wire2 = wires2[0]
    ok = wire2[IDX_ASAR_INTEGRITY:IDX_ASAR_INTEGRITY + 1] == b"0"
    print("\n== KIEM CHUNG")
    print("  wire truoc : %s" % wire.decode("latin-1"))
    print("  wire sau   : %s" % wire2.decode("latin-1"))
    print("  size exe   : %d (khong doi)" % len(data2))
    if not ok:
        print("  !! integrity van bat - chay 3-RESTORE-EXE.bat")
        return 3

    print("\n== XONG")
    print("  ASAR integrity: OFF. Gio mo Zalo kem cong debug:")
    print('  "%s" --remote-debugging-port=8315' % exe)
    print("  roi: curl.exe -s http://127.0.0.1:8315/json/version")
    print("\n  Luu y: chu ky Authenticode cua Zalo.exe da hong (khong the tranh).")
    print("  Muon ve nhu cu:  python ZaloFuse.py restore ...")
    return 0


def cmd_restore(args):
    install, resources, asar, exe = resolve(args.dir)
    n = 0
    for target in (exe, asar):
        if not target:
            continue
        b = target + ".orig"
        if os.path.isfile(b):
            shutil.copy2(b, target)
            print("  da khoi phuc: %s" % os.path.basename(target))
            n += 1
    if not n:
        print("  khong co file .orig nao de khoi phuc")
        return 1
    print("\n== XONG (%d file)" % n)
    return 0


def main():
    ap = argparse.ArgumentParser(description="Flip electron fuse cua Zalo PC (khong can node)")
    ap.add_argument("cmd", choices=["scan", "apply", "restore", "state"])
    ap.add_argument("-Dir", "--dir", default=".",
                    help="thu muc cai Zalo, hoac thu muc resources, hoac app.asar/Zalo.exe")
    ap.add_argument("--inspect", action="store_true", default=True,
                    help="bat EnableNodeCliInspectArguments (mac dinh: bat)")
    ap.add_argument("--no-inspect", dest="inspect", action="store_false")
    ap.add_argument("--app-dir", dest="app_dir", action="store_true",
                    help="tat OnlyLoadAppFromAsar (cho phep load tu resources\\app\\)")
    ap.add_argument("--dry", action="store_true", help="chi in, khong ghi")
    args = ap.parse_args()
    {"scan": cmd_scan, "apply": cmd_apply, "restore": cmd_restore,
     "state": cmd_state}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main() or 0)
