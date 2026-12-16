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
def _try_resolve(p):
    """Thu phan giai 1 duong dan. Tra ve tuple hoac None neu khong khop."""
    if not os.path.exists(p):
        return None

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
            resources = os.path.join(os.path.dirname(p), "resources")
        else:
            return None
    else:
        roots = []
        cur = p
        for _ in range(4):
            if cur and cur not in roots:
                roots.append(cur)
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent

        # (1) thu muc cai: <root>\resources\app.asar
        for r in roots:
            if os.path.isfile(os.path.join(r, "resources", "app.asar")):
                resources = os.path.join(r, "resources")
                break
        # (2) chinh la thu muc resources: <root>\app.asar
        if resources is None:
            for r in roots:
                if os.path.isfile(os.path.join(r, "app.asar")):
                    resources = r
                    break
        # (3) khong co app.asar nhung co Zalo.exe
        if resources is None:
            for r in roots:
                if any(os.path.isfile(os.path.join(r, g)) for g in EXE_GUESS):
                    if os.path.isdir(os.path.join(r, "resources")):
                        resources = os.path.join(r, "resources")
                        break
        if resources is None:
            return None

    if os.path.basename(resources).lower() == "resources":
        install = os.path.dirname(resources)
    else:
        install = resources

    if exe is None:
        for g in EXE_GUESS:
            c = os.path.join(install, g)
            if os.path.isfile(c):
                exe = c
                break
    if exe is None:
        for g in EXE_GUESS:
            c = os.path.join(resources, g)
            if os.path.isfile(c):
                exe = c
                break
    if exe is None:
        return None
    if asar is None:
        c = os.path.join(resources, "app.asar")
        if os.path.isfile(c):
            asar = c
    return install, resources, asar, exe


def autodetect():
    """Do cac vi tri Zalo hay nam."""
    cands = []
    la = os.environ.get("LOCALAPPDATA")
    pf = os.environ.get("ProgramFiles")
    pf86 = os.environ.get("ProgramFiles(x86)")
    for base in (la, pf, pf86):
        if not base:
            continue
        cands.append(os.path.join(base, "Programs", "Zalo"))
        cands.append(os.path.join(base, "Zalo"))
        cands.append(os.path.join(base, "Zalo", "Zalo"))
    try:
        import winreg
        keys = [
            (winreg.HKEY_CURRENT_USER,
             r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Zalo.exe"),
            (winreg.HKEY_LOCAL_MACHINE,
             r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Zalo.exe"),
            (winreg.HKEY_LOCAL_MACHINE,
             r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\Zalo.exe"),
        ]
        for hive, sub in keys:
            try:
                with winreg.OpenKey(hive, sub) as k:
                    v = winreg.QueryValue(k, None)
                    if v:
                        cands.append(os.path.dirname(v))
            except OSError:
                pass
        for hive, sub in ((winreg.HKEY_CURRENT_USER,
                           r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
                          (winreg.HKEY_LOCAL_MACHINE,
                           r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
                          (winreg.HKEY_LOCAL_MACHINE,
                           r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall")):
            try:
                with winreg.OpenKey(hive, sub) as root:
                    n = winreg.QueryInfoKey(root)[0]
                    for i in range(n):
                        try:
                            name = winreg.EnumKey(root, i)
                            with winreg.OpenKey(root, name) as sk:
                                try:
                                    dn = winreg.QueryValueEx(sk, "DisplayName")[0]
                                except OSError:
                                    continue
                                if "zalo" not in str(dn).lower():
                                    continue
                                try:
                                    loc = winreg.QueryValueEx(sk, "InstallLocation")[0]
                                except OSError:
                                    continue
                                if loc:
                                    cands.append(str(loc).strip('"'))
                        except OSError:
                            continue
            except OSError:
                pass
    except Exception:
        pass
    return cands


def resolve(start):
    """Nhan thu muc cai / thu muc resources / app.asar / Zalo.exe / 'auto'."""
    p = os.path.abspath(start)
    r = _try_resolve(p)
    if r:
        return r

    for c in autodetect():
        r = _try_resolve(os.path.abspath(c))
        if r:
            print("  (tu dong tim thay Zalo tai: %s)" % r[0])
            return r

    raise SystemExit(
        "Khong tim thay Zalo.exe / app.asar.\n"
        "  - Duong dan da thu: %s\n"
        "  - Dat -Dir la thu muc cai Zalo (thu muc co resources\\app.asar ben trong)\n"
        "    hoac tro thang vao app.asar / Zalo.exe\n"
        "  - Lay duong dan that: mo Zalo -> Task Manager -> Details -> Zalo.exe ->\n"
        "    Open file location" % p)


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
        whole = f.read()
    g = whole.count(GUARD_PAT)
    d = whole.count(DEVTOOLS_PAT)
    if g or d:
        return "CHUA patch (con %d guard, %d devtools)" % (g, d)
    if GUARD_NEW in whole and DEVTOOLS_NEW in whole:
        return "da patch (tim thay ca guard va devtools da sua)"
    return "KHONG XAC DINH: khong khop mau patch cua phien ban nay"


def cmd_devtools(args):
    _, _, asar, exe = resolve(args.dir)
    if not asar:
        raise SystemExit("Khong thay app.asar")
    wires = find_wires(read_exe(exe))
    if len(wires) != 1 or wires[0][2] != 1 or wires[0][4][4:5] != b"0":
        raise SystemExit("Can mot fuse wire v1 co integrity=off. Chay apply truoc.")
    with open(asar, "rb") as f:
        original = f.read()
    patched = original
    for old, new in ((GUARD_PAT, GUARD_NEW), (DEVTOOLS_PAT, DEVTOOLS_NEW)):
        if len(old) != len(new):
            raise SystemExit("Mau patch khong cung do dai")
        count = original.count(old)
        if not count and new not in original:
            raise SystemExit("ASAR khong khop mau: dung lai, chua ghi file.")
        print("  %r: %d vi tri can sua" % (old, count))
        patched = patched.replace(old, new)
    if patched == original:
        print("DevTools da duoc patch.")
        return 0
    if args.dry:
        print("--dry: khong ghi gi.")
        return 0
    backup = asar + ".devtools.orig"
    if os.path.exists(backup):
        with open(backup, "rb") as f:
            if f.read() != original:
                raise SystemExit("Backup DevTools thuoc noi dung khac; dung de tranh mat ban goc.")
    else:
        shutil.copy2(asar, backup)
    try:
        with open(asar, "r+b") as f:
            if f.read() != original:
                raise SystemExit("ASAR vua thay doi; dung lai.")
            f.seek(0)
            f.write(patched)
            f.flush()
            os.fsync(f.fileno())
        with open(asar, "rb") as f:
            if f.read() != patched:
                raise OSError("Noi dung doc lai khong khop")
    except OSError as e:
        raise SystemExit("Patch that bai: %s. Backup: %s" % (e, backup))
    print("Da patch DevTools va kiem chung toan bo ASAR. Backup: %s" % backup)
    return 0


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
            print("  ASAR integrity khong BAT. Muon mo DevTools can patch ASAR: patch-devtools.")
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

    if args.pick is not None:
        if not 0 <= args.pick < len(wires):
            raise SystemExit("--pick ngoai danh sach fuse wire")
        wires = [wires[args.pick]]
    elif len(wires) > 1:
        # nhieu ung vien: uu tien cai co so fuse khop voi ban Electron dang dung
        pref = [w for w in wires if w[3] >= 8]
        if len(pref) == 1:
            wires = pref
        else:
            print("!! Tim thay %d vi tri fuse wire trong exe:" % len(wires))
            for k, w in enumerate(wires):
                print("   [%d] offset=%d ver=%d count=%d wire=%s"
                      % (k, w[0], w[2], w[3], w[4].decode("latin-1")))
            if args.pick is None:
                raise SystemExit(
                    "Nhieu vi tri -> chay lai voi --pick <so> (thuong la cai co "
                    "count=9). Khong tu ghi de khi chua chac.")
            wires = [wires[args.pick]]

    soff, woff, ver, cnt, wire = wires[0]
    new = bytearray(wire)
    if ver != 1:
        raise SystemExit("Chi ho tro ghi fuse wire version 1")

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
        if cur == "r":
            raise SystemExit("Khong the bat/tat fuse da bi removed: %s" % label)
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
    wire2 = data2[woff:woff + cnt]
    ok = wire2 == new and len(data2) == len(data)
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
        if target == asar and os.path.isfile(target + ".devtools.orig"):
            b = target + ".devtools.orig"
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
    ap.add_argument("cmd", choices=["scan", "apply", "patch-devtools", "restore", "state"])
    ap.add_argument("-Dir", "--dir", default=".",
                    help="thu muc cai Zalo, hoac thu muc resources, hoac app.asar/Zalo.exe")
    ap.add_argument("--inspect", action="store_true", default=True,
                    help="bat EnableNodeCliInspectArguments (mac dinh: bat)")
    ap.add_argument("--no-inspect", dest="inspect", action="store_false")
    ap.add_argument("--app-dir", dest="app_dir", action="store_true",
                    help="tat OnlyLoadAppFromAsar (cho phep load tu resources\\app\\)")
    ap.add_argument("--pick", type=int, default=None,
                    help="chon vi tri fuse wire khi exe co nhieu ung vien")
    ap.add_argument("--dry", action="store_true", help="chi in, khong ghi")
    args = ap.parse_args()
    return {"scan": cmd_scan, "apply": cmd_apply, "patch-devtools": cmd_devtools, "restore": cmd_restore,
     "state": cmd_state}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main() or 0)
