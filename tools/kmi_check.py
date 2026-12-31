#!/usr/bin/env python3
"""kmi_check.py <vmlinux or Image> <Module.symvers> [--strict]: is this kernel Google's android17-6.18 KMI
for a module built against it?

Compares with kmi/ (Google's kernel of the same KMI generation, from the DDK image the root managers build
their modules with; kmi/README):
- the layout of every struct, union and enum both kernels have (their BTF): size, and each member's name,
  offset and type
- the exported symbols

Most published modules carry no symbol CRCs, so nothing stops one built for another layout from loading: a
difference here is a crash or worse there. Differences known to be harmless, or accepted, are in
kmi/allow.txt with the reason. --strict: exit 1 on any other."""
import collections
import fnmatch
import lzma
import os
import struct
import sys

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kmi")


def btf_blob(d):
    """the .BTF section of an ELF, or the BTF inside a raw Image"""
    if d[:4] == b"\x7fELF":
        o, = struct.unpack_from("<Q", d, 0x28)
        n, x = struct.unpack_from("<HH", d, 0x3C)
        s = [struct.unpack_from("<IIQQQQIIQQ", d, o + 64 * i) for i in range(n)]
        for h in s:
            if d[s[x][4] + h[0]:].split(b"\0", 1)[0] == b".BTF":
                return d[h[4]:h[4] + h[5]]
        sys.exit("kmi_check: no .BTF section")
    if d[:2] == b"\x9f\xeb":
        return d
    best, i = b"", d.find(b"\x9f\xeb\x01\x00\x18\x00\x00\x00")
    while i >= 0:
        to, tl, so, sl = struct.unpack_from("<IIII", d, i + 8)
        if to == 0 and so == tl and i + 24 + so + sl <= len(d) and so + sl > len(best):
            best = d[i:i + 24 + so + sl]
        i = d.find(b"\x9f\xeb\x01\x00\x18\x00\x00\x00", i + 8)
    if len(best) < 1 << 20:
        sys.exit("kmi_check: no BTF in the image")
    return best


def load(b):
    _, _, _, hl, to, tl, so, sl = struct.unpack_from("<HBBIIIII", b, 0)
    t, st = b[hl + to:hl + to + tl], b[hl + so:hl + so + sl]

    def s(o):
        return st[o:st.index(b"\0", o)].decode()
    types, i = [None], 0
    while i < len(t):
        n, info, sz = struct.unpack_from("<III", t, i)
        i += 12
        k, vl, kf, ex = (info >> 24) & 31, info & 0xFFFF, info >> 31, None
        if k == 1 or k == 14 or k == 17:
            i += 4
        elif k == 3:
            ex = struct.unpack_from("<III", t, i)
            i += 12
        elif k in (4, 5):
            ex = []
            for _ in range(vl):
                a, ty, c = struct.unpack_from("<III", t, i)
                i += 12
                ex.append((s(a), ty, (c & 0xFFFFFF, c >> 24) if kf else (c, 0)))
        elif k == 6:
            ex = [(s(a), v) for a, v in struct.iter_unpack("<Ii", t[i:i + 8 * vl])]
            i += 8 * vl
        elif k == 13:
            ex = [ty for _, ty in struct.iter_unpack("<II", t[i:i + 8 * vl])]
            i += 8 * vl
        elif k in (15, 19):
            if k == 19:
                ex = [(s(a), lo | hi << 32) for a, lo, hi in struct.iter_unpack("<III", t[i:i + 12 * vl])]
            i += 12 * vl
        types.append((k, s(n), sz, ex))
    return types


def name(T, i):
    """a type as text; named structs by their name only (they are compared themselves)"""
    if i == 0:
        return "void"
    k, n, sz, ex = T[i]
    if k in (2, 9, 10, 11):
        return {2: "*", 9: "volatile ", 10: "const ", 11: "restrict "}[k] + name(T, sz)
    if k == 18:
        return name(T, sz)
    if k == 3:
        return f"[{ex[2]}]" + name(T, ex[0])
    if k in (4, 5):
        if n:
            return ("struct " if k == 4 else "union ") + n
        return ("s" if k == 4 else "u") + f"{{{sz};" + ";".join(f"{a}@{o[0]}:{o[1]} {name(T, ty)}" for a, ty, o in ex) + "}"
    if k in (6, 19):
        return "enum " + n if n else "enum{" + ",".join(f"{a}={v}" for a, v in ex) + "}"
    if k == 13:
        return "fn(" + ",".join(name(T, ty) for ty in ex) + ")" + name(T, sz)
    return n


def table(T):
    r = collections.defaultdict(set)
    for x in T[1:]:
        k, n, sz, ex = x
        if k in (4, 5) and n:
            r[("struct " if k == 4 else "union ") + n].add((sz, tuple((a, o, name(T, ty)) for a, ty, o in ex)))
        elif k in (6, 19) and n:
            r["enum " + n].add((sz, tuple(ex)))
    return r


def exports(lines):
    return {f[1] for f in (l.rstrip("\n").split("\t") for l in lines) if len(f) > 2 and f[2] == "vmlinux"}


def describe(k, a, b):
    if k.startswith("enum"):
        x, y = set(a[1]), set(b[1])
        return "gone/changed " + ", ".join(f"{n}={v}" for n, v in sorted(x - y)[:4]) + " | new " + ", ".join(f"{n}={v}" for n, v in sorted(y - x)[:4])
    na, nb = {m[0]: m for m in a[1]}, {m[0]: m for m in b[1]}
    out = [f"size {a[0]} -> {b[0]}"] if a[0] != b[0] else []
    out += ["-" + n for n in na if n not in nb][:6] + ["+" + n for n in nb if n not in na][:6]
    mv = [n for n in na if n in nb and na[n][1] != nb[n][1]]
    if mv:
        out.append(f"moved {len(mv)} (first {mv[0]})")
    out += [f"{n}: other type" for n in na if n in nb and na[n][2] != nb[n][2]][:4]
    return " ".join(out)


def main():
    args = [a for a in sys.argv[1:] if a != "--strict"]
    img, sv = args
    A = table(load(lzma.open(os.path.join(HERE, "btf.xz")).read()))
    B = table(load(btf_blob(open(img, "rb").read())))
    allow = [l.split("#")[0].strip() for l in open(os.path.join(HERE, "allow.txt"))]
    allow = [a for a in allow if a]

    def ok(k):
        return any(fnmatch.fnmatchcase(k, a) for a in allow)
    diff = [k for k in sorted(A) if k in B and not A[k] & B[k]]
    ea, eb = exports(lzma.open(os.path.join(HERE, "symvers.xz"), "rt")), exports(open(sv))
    # (Rust's mangled names carry the compiler's own hashes)
    miss = sorted("symbol " + s for s in ea - eb if not s.startswith("_R"))
    bad = [k for k in diff + miss if not ok(k)]
    pick = lambda s: min(s, key=repr)
    for k in diff:
        print(("allowed  " if ok(k) else "DIFFERS  ") + f"{k}: {describe(k, pick(A[k]), pick(B[k]))}")
    for k in miss:
        print(("allowed  " if ok(k) else "MISSING  ") + k[7:])
    print(f"kmi_check: {len(A)} types and {len(ea)} exports of Google's: {len(diff)} types differ, {len(miss)} exports missing; "
          f"{len(bad)} not in kmi/allow.txt")
    sys.exit(1 if bad and "--strict" in sys.argv else 0)


main()
