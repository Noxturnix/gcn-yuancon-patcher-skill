# /// script
# requires-python = ">=3.10"
# dependencies = ["pefile", "capstone>=5"]
# ///
"""Find the judgement code in a GCN executable, build the patched copy, install it.

  gcn_patch.py inspect <game folder or file>
  gcn_patch.py locate  <original.exe> -o profile.json
  gcn_patch.py build   <original.exe> profile.json -o patched.exe [--layout auto|padding|section]
  gcn_patch.py install <installed.exe> --original <original.exe> --patched <patched.exe>
  gcn_patch.py learn   <original.exe> profile.json        (add this version's shapes to fingerprints.json)

locate, build and inspect never touch the input file. See references/ for what each address means.
"""
import argparse, hashlib, json, os, re, shutil, struct, subprocess, sys
from collections import Counter
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
from gcn_common import Exe, REGNUM, R64, fail, load_profile, save_profile, similarity

HERE = Path(__file__).parent
PRINTS = HERE / "fingerprints.json"
TABLE = struct.pack("<8I", 8, 0, 1, 0, 4, 0, 2, 0)      # direction bit per 45-degree sector, 0 for diagonals
APPLY_CODE = bytes.fromhex("56575355 4883ec38 4889ce 4889d7 4489c3 31ed")   # start of the function this tool adds
POLL_SLOT = 0x88                                          # keyboard vtable slot of the poll function
RECORD_HELD = 0x38                                        # "keys held" byte inside a contact record


# ------------------------------------------------------------------------------------------- locate
def load_prints(names=None):
    db = json.loads(PRINTS.read_text())
    return {v: {n: f if n == "_size" else Counter({int(k): c for k, c in f.items()}) for n, f in fs.items()} for v, fs in db.items() if not names or v in names}


def best(exe, prints, name, cands):
    """most similar function by shape, with the runner-up's score"""
    r = []
    refs = [p[name] for p in prints.values() if name in p]
    for a in cands:
        r.append((max(similarity(f, exe.features(a)) for f in refs), a))
    r.sort(reverse=True)
    return (r[0][1], r[0][0], r[1][0] if len(r) > 1 else 0.0) if r else (None, 0.0, 0.0)


def mem(o):
    """'[rsp + 0x10]' -> ('rsp', 16)"""
    m = re.search(r"\[(\w+)(?: ([+-]) (0x[0-9a-f]+|\d+))?\]", o)
    if not m or m[1] not in R64: return None
    return m[1], (int(m[3], 0) * (-1 if m[2] == "-" else 1) if m[3] else 0)


SUB = {**{r: {r, "e" + r[1:], r[1:], r[1:] + "l", r[1] + "l"} for r in ("rax", "rbx", "rcx", "rdx", "rsi", "rdi", "rbp")},
       **{f"r{i}": {f"r{i}", f"r{i}d", f"r{i}w", f"r{i}b"} for i in range(8, 16)}}


def operand_sources(exe, fn, site):
    """where a judge function keeps the input object and the contact record at a match call"""
    ins = exe.disasm(fn)
    k = next(i for i, x in enumerate(ins) if x[0] == site)
    acc = next((i for i in range(k, -1, -1) if ins[i][2] == "call" and ins[i][3] == "qword ptr [rax + 0x38]"), None)
    if acc is None: return None
    rec = obj = None
    for a, n, m, o in reversed(ins[max(0, acc - 10):acc]):
        d, _, s = o.partition(", ")
        if m == "lea" and d == "rcx" and rec is None and (x := mem(s)) and x[0] == "rsp": rec = x[1]
        if m == "mov" and d == "rcx" and rec is None and s in R64:    # address kept in a register across the loop
            src = [x for _, _, m2, o2 in ins if m2 == "lea" and o2.startswith(s + ", ") and (x := mem(o2))]
            if len(src) == 1 and src[0][0] == "rsp": rec = src[0][1]
        if m == "mov" and d == "rdx" and obj is None and s.startswith("qword") and mem(s): obj = mem(s)
    if rec is None or obj is None: return None
    for a, n, m, o in ins[acc + 1:k]:                      # both must still be intact at the call
        d = o.partition(", ")[0]
        if m in ("cmp", "test", "ucomiss", "push") or m[0] == "j": continue
        if (w := mem(d)) and w[0] == "rsp" and rec + RECORD_HELD - 15 <= w[1] <= rec + RECORD_HELD: return None
        if (w := mem(d)) and obj[0] == "rsp" and w[0] == "rsp" and obj[1] - 15 <= w[1] < obj[1] + 8: return None
        if obj[0] != "rsp" and d in SUB[obj[0]]: return None
    return {"object": list(obj), "held": ["rsp", rec + RECORD_HELD]}


def slidehold_info(exe, fn):
    """arguments of the slide-hold check: record (3rd), view (4th), 'starting' flag (5th)"""
    ins, fr = exe.disasm(fn), exe.frame(fn)
    rec = next((o.partition(", ")[0] for a, n, m, o in ins[:40] if m == "mov" and o.endswith(", r8") and o.partition(", ")[0] in R64), None)
    flag = any(m in ("cmp", "movzx", "mov") and mem(o) == ("rsp", fr + 0x28) for a, n, m, o in ins)
    home_used = any((x := mem(o)) and x[0] == "rsp" and fr + 8 <= x[1] < fr + 0x28 for a, n, m, o in ins)
    if rec is None or not flag or home_used or rec in ("rax", "rcx", "rdx", "r8", "r9", "r10", "r11"): return None
    writes = [a for a, n, m, o in ins if o.partition(", ")[0] == rec and m not in ("cmp", "test", "push", "pop")]
    return {"record": rec, "frame": fr} if len(writes) == 1 else None


def locate(exe, prints):
    notes, F, score = [], {}, {}
    def need(ok, what):
        if not ok: notes.append(what)
        return ok
    if APPLY_CODE in exe.img: fail("this file is already patched; use the original (.orig backup or a fresh install)")
    if exe.pe.OPTIONAL_HEADER.DATA_DIRECTORY[4].Size: notes.append("file is code-signed; patching breaks the signature")

    allf = [f[0] for f in exe.funcs]
    def pick(name, cands, sure=0.45, gap=0.12):
        a, s, second = best(exe, prints, name, cands)
        F[name], score[name] = a, round(s, 2)
        need(a is not None and s >= sure and s - second >= gap, f"{name}: weak match {hex(a) if a else None} (score {s:.2f}, next best {second:.2f})")
        return a
    def sized(name, lo=.5, hi=2.0):
        z = [p["_size"][name] for p in prints.values() if name in p.get("_size", {})]
        return [f[0] for f in exe.funcs if min(z) * lo <= f[1] - f[0] <= max(z) * hi]

    # keyboard object: poll function -> vtable -> constructor
    poll = pick("poll", sized("poll"))
    vts = [p - POLL_SLOT for p in exe.pointers(poll)] if poll else []
    vts = [v for v in vts if exe.refs(v)]
    if need(len(vts) == 1, f"keyboard vtable: expected one, found {[hex(v) for v in vts]}"):
        F["kb_vtable"] = vts[0]
        pick("ctor", sorted({exe.func(r)[0] for r in exe.refs(vts[0]) if exe.func(r)}), gap=0)
    tg = [t for _, t in exe.callees(poll)] if poll else []
    app = [t for t in set(tg) if tg.count(t) == 2]
    if need(len(app) == 1, "poll no longer calls one 'apply snapshot' function twice"):
        F["apply"] = app[0]; F["poll_sites"] = [s for s, t in exe.callees(poll) if t == app[0]]
        # apply -> inner -> direction contact (once per hand)
        inner = [t for _, t in exe.callees(app[0])] + [int(o, 16) for _, _, m, o in exe.disasm(app[0]) if m == "jmp" and o.startswith("0x")]
        cand = {t for f in [app[0]] + [i for i in inner if exe.is_start(i)] for t in {x for _, x in exe.callees(f)} if [x for _, x in exe.callees(f)].count(t) == 2}
        pick("dir_contact", sorted(c for c in cand if exe.is_start(c)), gap=0)
        # hit contact: called per hand by the other function that uses the direction contact
        near = {exe.func(c)[0] for c in exe.callers(F["dir_contact"])} if F.get("dir_contact") else set()
        cand = {t for f in near for _, t in exe.callees(f) if t != F["dir_contact"] and exe.is_start(t)}
        pick("hit_contact", sorted(cand))
    # snapshot layout: hit, directions for each hand, written as bytes by the poll function
    w = {mem(o.partition(", ")[0])[1] for _, _, m, o in exe.disasm(poll) if m == "mov" and o.startswith("byte ptr [rsp")} if poll else set()
    need(any({b, b + 0x0D, b + 0x10, b + 0x1D} <= w for b in w), "snapshot layout (+0, +0D, +10, +1D bytes) not recognised in poll")

    # direction match: the only user of the sector table
    tabs = [m.start() for m in re.finditer(re.escape(TABLE), exe.img)]
    users = sorted({exe.func(r)[0] for t in tabs for r in exe.refs(t) if exe.func(r)})
    if need(len(users) == 1, f"direction match: expected one user of the sector table, found {[hex(u) for u in users]}"):
        F["match"] = users[0]
        F["match_sites"], F["left_alone"] = [], []
        for site in exe.callers(users[0]):
            fn = exe.func(site)[0]; ins = exe.disasm(fn)
            calls = [o for _, _, m, o in ins if m == "call"]
            if not exe.callers(fn) and not exe.callers(fn, 0xE9) and not exe.pointers(fn):
                F["left_alone"].append({"site": site, "why": "unreferenced function"})
            elif "qword ptr [rax + 0x38]" in calls:
                src = operand_sources(exe, fn, site)
                n = sum(1 for s in exe.callers(users[0]) if exe.func(s)[0] == fn)
                kind = "dual" if n == 2 else "flick" if exe.func(fn)[1] - fn < 0x800 else "pair"
                need(src is not None, f"match site {site:#x}: could not derive where the input object and record are kept")
                F["match_sites"].append({"site": site, "function": fn, "kind": kind, **(src or {})})
            elif "qword ptr [rax + 0x50]" in calls:
                inf = slidehold_info(exe, fn)
                need(inf is not None, f"slide-hold check {fn:#x}: argument layout not recognised")
                need(not exe.callers(fn, 0xE9), f"slide-hold check {fn:#x} is also reached by a jump")
                F["match_sites"].append({"site": site, "function": fn, "kind": "slidehold", **(inf or {})})
                F["slidehold"] = fn; F["slidehold_callers"] = exe.callers(fn)
            else:
                F["left_alone"].append({"site": site, "why": "chooses which nearby note a key is meant for"})
        for site in exe.callers(users[0], 0xE9):
            fn = exe.func(site)[0]; dead = not exe.callers(fn) and not exe.callers(fn, 0xE9) and not exe.pointers(fn)
            F["left_alone"].append({"site": site, "why": "unreferenced function" if dead else "reached by a jump"})
            need(dead, f"match is reached by a jump at {site:#x} in a live function; it needs its own redirect")
        kinds = sorted(m["kind"] for m in F["match_sites"])
        need(kinds == ["dual", "dual", "flick", "pair", "slidehold"], f"match call sites changed: found {kinds}, expected 2 dual, 1 flick, 1 pair, 1 slidehold")
        need(len(F["left_alone"]) <= 2, "more unpatched match call sites than expected; check each one")
        fl = [m["function"] for m in F["match_sites"] if m["kind"] in ("flick", "dual")]
        up = [{exe.func(c)[0] for c in exe.callers(f)} for f in set(fl)]
        cand = sorted(set.intersection(*up)) if up else []
        pick("judge", cand, gap=0)

    # only needed by the tests
    pick("key_event", sized("key_event")); pick("update", sized("update"))
    pick("view", sized("view")); pick("record", sized("record"))
    F["pair_fn"] = next((m["function"] for m in F.get("match_sites", []) if m["kind"] == "pair"), None)
    return {"version": exe.version, "sha256": exe.sha, "problems": notes, "scores": score, "addresses": F}


def show(p):
    a = p["addresses"]
    print(f"version {p['version']}  sha256 {p['sha256']}")
    for k, v in a.items():
        if isinstance(v, int): print(f"  {k:<13} {v:#x}" + (f"   shape match {p['scores'][k]}" if k in p["scores"] else ""))
        elif k in ("poll_sites", "slidehold_callers"): print(f"  {k:<13} {', '.join(hex(x) for x in v)}")
    for m in a.get("match_sites", []): print("  patch call at", hex(m["site"]), m["kind"], {k: v for k, v in m.items() if k not in ("site", "kind", "function")})
    for m in a.get("left_alone", []): print("  leave call at", hex(m["site"]), "-", m["why"])
    if p["problems"]:
        print("PROBLEMS:"); [print("  -", n) for n in p["problems"]]
    else: print("everything located, no problems")


# -------------------------------------------------------------------------------------------- build
def checksum(d, off):
    d = bytes(d) + b"\0" * (-len(d) % 4)
    s = sum(struct.unpack(f"<{len(d) // 4}I", d)) - struct.unpack_from("<I", d, off)[0]
    while s >> 16: s = (s & 0xFFFF) + (s >> 16)
    return s


class Asm:
    def __init__(s, rva): s.rva, s.c, s.lab, s.fix = rva, bytearray(), {}, []
    def b(s, h): s.c += bytes.fromhex(h)
    def L(s, n): s.lab[n] = len(s.c)
    def rel32(s, op, target): s.b(op); s.c += struct.pack("<i", target - (s.rva + len(s.c) + 4))
    def j8(s, op, n): s.b(op); s.fix.append((len(s.c), n)); s.c += b"\0"
    def done(s):
        for at, n in s.fix:
            d = s.lab[n] - (at + 1); assert -128 <= d < 128, n; s.c[at] = d & 0xFF
        return bytes(s.c)


def rm(reg, base, disp):
    b = REGNUM[base] & 7
    mod = 0 if disp == 0 and b != 5 else 1 if -128 <= disp < 128 else 2
    return bytes([mod << 6 | (reg & 7) << 3 | b]) + (b"\x24" if b == 4 else b"") + (b"" if mod == 0 else struct.pack("<b" if mod == 1 else "<i", disp))


def load_obj(base, disp): return bytes([0x48 | REGNUM[base] >> 3, 0x8B]) + rm(0, base, disp)          # mov rax, [base+disp]
def load_held(base, disp): return bytes([0x44 | REGNUM[base] >> 3, 0x8A]) + rm(11, base, disp)       # mov r11b, [base+disp]


def main_code(rva, A, const):
    """(code, labels, end of the framed function)"""
    a = Asm(rva); sh = next(m for m in A["match_sites"] if m["kind"] == "slidehold")
    # apply(input rcx, snapshot rdx, time r8d): directions as a contact without a press, the hit key as its own contact
    a.c += APPLY_CODE
    a.L("hand")
    a.b("440fb6470d 4584c0 410f95c1 895c2420 c644242800 4889f1 89ea"); a.rel32("e8", A["dir_contact"])
    a.b("440fb607 4189d9 4889f1 89ea"); a.rel32("e8", A["hit_contact"])
    a.b("4883c710 ffc5 83fd02"); a.j8("75", "hand")
    a.b("4883c438 5d 5b 5f 5e c3")
    end = len(a.c)
    # match(note deg xmm0, input deg xmm1, new keys r8d, mirror r9b); rax = input object, r11b = keys held
    a.L("slidehold")
    a.c += b"\x80" + rm(7, "rsp", sh["frame"] + 0x30) + b"\0"; a.j8("74", "orig")     # not starting: the game's own rule
    a.c += load_obj("rsp", sh["frame"] + 0x28) + load_held(sh["record"], RECORD_HELD)
    a.L("rule")
    a.rel32("4c8d15", A["kb_vtable"]); a.b("4c3910"); a.j8("75", "orig")               # not the keyboard
    a.rel32("f30f1015", const)                                                          # 1/45
    a.b("0f28da f30f59d0 f30f59d9 f30f2dc2 f30f2dcb a801"); a.j8("74", "orig")         # note sector even: not a diagonal
    a.b("29c1 f6c107"); a.j8("74", "orig")                                              # input lies exactly on the diagonal
    a.b("c1e002 91 b8905060a0 d3e8 4584c9"); a.j8("74", "nomirror"); a.b("340c"); a.L("nomirror")   # keys this diagonal needs
    a.b("41f6d3 4184c3"); a.j8("74", "orig")                                            # both are down
    a.b("31c0 c3")
    a.L("orig"); a.rel32("e9", A["match"])
    return a.done(), a.lab, end


def small_stubs(A):
    """name -> (instructions, label or address to continue at)"""
    # home: keep the input object in the 4th argument's stack slot for the slide-hold stub, then continue
    out = {"home": ([bytes.fromhex("498b01"), bytes.fromhex("4889442420")], A["slidehold"])}
    for i, m in enumerate(A["match_sites"]):
        if m["kind"] != "slidehold":     # rsp is 8 lower inside the stub
            adj = lambda b, d: (b, d + 8 if b == "rsp" else d)
            out[f"site{i}"] = ([load_obj(*adj(*m["object"])), load_held(*adj(*m["held"]))], "rule")
    return out


def gaps(exe, want):
    """unused 0xCC alignment padding between functions that nothing refers to"""
    lo = exe.func(want)[0]; got = []
    order = sorted(range(len(exe.funcs) - 1), key=lambda i: abs(exe.funcs[i][0] - lo))
    targets = exe.calls()
    for i in order:
        a, b = exe.funcs[i][1], exe.funcs[i + 1][0]
        if 13 <= b - a <= 15 and set(exe.img[a:b]) == {0xCC} and not any(t in targets or exe.pointers(t) for t in range(a, b)):
            got.append((a, b - a))
            if len(got) == 12: break
    return got


def build(exe, prof, layout="auto"):
    if exe.sha != prof["sha256"]: fail("the profile was made from a different file")
    if prof["problems"]: fail("the profile still lists problems; resolve them first (references/finding-code-by-hand.md)")
    A = prof["addresses"]; d = bytearray(exe.data)
    pe = struct.unpack_from("<I", d, 0x3C)[0]; opt = pe + 24; cks = opt + 64
    nsec, optsz = struct.unpack_from("<H", d, pe + 6)[0], struct.unpack_from("<H", d, pe + 20)[0]
    old = struct.unpack_from("<I", d, cks)[0]
    had_checksum = old != 0
    if had_checksum and checksum(d, cks) + len(d) & 0xFFFFFFFF != old: fail("the original's own checksum is wrong; is the download complete?")
    hdr = {s.Name.rstrip(b"\0").decode(): opt + optsz + 40 * i for i, s in enumerate(exe.pe.sections)}
    def off(rva): return exe.pe.get_offset_from_rva(rva)
    def slack(name):
        s = exe.sec[name]; a = s.VirtualAddress + s.Misc_VirtualSize; return a, s.VirtualAddress + s.SizeOfRawData
    def place(name, rva, data):
        s = exe.sec[name]; o = off(s.VirtualAddress) + rva - s.VirtualAddress
        if set(d[o:o + len(data)]) - {0} and set(d[o:o + len(data)]) != {0xCC}: fail(f"padding at {rva:#x} is in use")
        d[o:o + len(data)] = data; struct.pack_into("<I", d, hdr[name] + 8, rva + len(data) - s.VirtualAddress)

    probe, _, _ = main_code(exe.t1, A, exe.t1)
    unwind = bytes.fromhex("01080500 0862 0450 0330 0270 0160 0000")
    exd = opt + 112 + 24; ex, exsz = struct.unpack_from("<II", d, exd)
    t, te = slack(".text"); t = (t + 7) & ~7
    r, re_ = slack(".rdata"); r = (r + 15) & ~15
    p, pe_ = slack(".pdata")
    fits = t + len(probe) <= te and r + 20 <= re_ and p == ex + exsz and p + 12 <= pe_
    if layout == "auto": layout = "padding" if fits else "section"
    if layout == "padding" and not fits: fail("not enough padding in this version; use --layout section")
    where = {}

    if layout == "padding":
        cave, const = t, r + 16
        code, lab, end = main_code(cave, A, const); free = cave + len(code)
        pool = None
        for n, (ins, to) in small_stubs(A).items():
            tgt = cave + lab[to] if isinstance(to, str) else to
            size = sum(map(len, ins)) + 5
            if free + size <= te:                          # still room after the main code
                s = Asm(free); [s.b(i.hex()) for i in ins]; s.rel32("e9", tgt); where[n] = free; free += size; code += s.done()
                continue
            pool = pool if pool is not None else gaps(exe, A["match_sites"][0]["function"])
            chunks, cur = [], []
            for i in ins:                                   # split over several gaps when needed
                if sum(map(len, cur)) + len(i) + 5 > 13: chunks.append(cur); cur = []
                cur.append(i)
            chunks.append(cur)
            if len(pool) < len(chunks): fail("not enough alignment padding; use --layout section")
            spots = [pool.pop(0)[0] for _ in chunks]; where[n] = spots[0]
            for j, c in enumerate(chunks):
                s = Asm(spots[j]); [s.b(i.hex()) for i in c]; s.rel32("e9", spots[j + 1] if j + 1 < len(chunks) else tgt)
                o = off(spots[j]); assert set(d[o:o + len(s.c)]) == {0xCC}; d[o:o + len(s.c)] = s.done()
        place(".text", cave, code); uw = r; place(".rdata", r, unwind + struct.pack("<f", 1 / 45))
        place(".pdata", p, struct.pack("<III", cave, cave + end, uw)); struct.pack_into("<I", d, exd + 4, exsz + 12)
    else:
        sa, fa = exe.pe.OPTIONAL_HEADER.SectionAlignment, exe.pe.OPTIONAL_HEADER.FileAlignment
        h = opt + optsz + 40 * nsec
        if h + 40 > min(s.PointerToRawData for s in exe.pe.sections if s.PointerToRawData) or any(d[h:h + 40]): fail("no room for another section header")
        endraw = max(s.PointerToRawData + s.SizeOfRawData for s in exe.pe.sections)
        if endraw != len(d): fail("extra data after the last section; cannot add a section safely")
        cave = exe.pe.OPTIONAL_HEADER.SizeOfImage
        blob = bytearray(main_code(cave, A, cave)[0]); base = (len(blob) + 15) & ~15
        code, lab, end = main_code(cave, A, cave + base + 16)
        blob = bytearray(code.ljust(base, b"\xCC") + unwind + struct.pack("<f", 1 / 45)).ljust(base + 32, b"\0"); uw = cave + base
        for n, (ins, to) in small_stubs(A).items():
            s = Asm(cave + len(blob)); [s.b(i.hex()) for i in ins]; s.rel32("e9", cave + lab[to] if isinstance(to, str) else to)
            where[n] = cave + len(blob); blob += s.done().ljust((len(s.c) + 15) & ~15, b"\xCC")
        entry = struct.pack("<III", cave, cave + end, uw)
        if p == ex + exsz and p + 12 <= pe_:
            place(".pdata", p, entry)
        else:                                               # move the unwind table into the new section
            blob = blob.ljust((len(blob) + 15) & ~15, b"\0"); struct.pack_into("<I", d, exd, cave + len(blob)); blob += exe.img[ex:ex + exsz] + entry
        struct.pack_into("<I", d, exd + 4, exsz + 12)
        raw = (len(blob) + fa - 1) // fa * fa
        d[h:h + 40] = struct.pack("<8sIIIIIIHHI", b".kbpatch", len(blob), cave, raw, len(d), 0, 0, 0, 0, 0x60000020)
        struct.pack_into("<H", d, pe + 6, nsec + 1)
        struct.pack_into("<I", d, opt + 56, (cave + len(blob) + sa - 1) // sa * sa)
        struct.pack_into("<I", d, opt + 4, struct.unpack_from("<I", d, opt + 4)[0] + raw)
        d += blob.ljust(raw, b"\0")

    def redirect(site, was, to):
        o = off(site)
        if d[o:o + 5] != b"\xe8" + struct.pack("<i", was - site - 5): fail(f"no call to {was:#x} at {site:#x}")
        d[o:o + 5] = b"\xe8" + struct.pack("<i", to - site - 5)
    for s in A["poll_sites"]: redirect(s, A["apply"], cave)
    for i, m in enumerate(A["match_sites"]): redirect(m["site"], A["match"], where.get(f"site{i}", cave + lab["slidehold"]))
    for s in A["slidehold_callers"]: redirect(s, A["slidehold"], where["home"])
    if had_checksum: struct.pack_into("<I", d, cks, checksum(d, cks) + len(d) & 0xFFFFFFFF)
    return bytes(d), layout, cave


# ------------------------------------------------------------------------------------------ install
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def install(target, original, patched):
    target = Path(target); want, new = sha(original), sha(patched)
    if sha(target) == new: print("already installed"); return
    if sha(target) != want: fail("the installed file is not the original this patch was built from; nothing changed")
    r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {target.name}", "/FO", "CSV", "/NH"], capture_output=True, text=True)
    if target.name.lower() in r.stdout.lower(): fail("the game is running; ask the user to close it, then try again")
    bak = target.with_name(f"{target.name}.v{Exe(original).version}.orig")
    same = [p for p in target.parent.glob(target.name + ".*orig") if sha(p) == want]
    if same: bak = same[0]                                  # this original is already backed up
    if bak.exists() and sha(bak) != want: fail(f"{bak} exists and is something else; nothing changed")
    if not bak.exists(): shutil.copy2(target, bak)
    if sha(bak) != want: fail("the backup did not verify; nothing changed")
    tmp = target.with_name(target.name + ".new"); shutil.copyfile(patched, tmp)
    if sha(tmp) != new: tmp.unlink(); fail("the copy did not verify; nothing changed")
    os.replace(tmp, target)
    print("installed", sha(target) == new, "\nsha256 ", sha(target), "\nbackup ", bak)


def inspect(path):
    """report every GCN executable or backup at path; recognised by content, not by name"""
    found = 0
    for p in sorted(path.iterdir()) if path.is_dir() else [path]:
        if not p.is_file() or p.stat().st_size < 1 << 20: continue
        with open(p, "rb") as f:
            if f.read(2) != b"MZ": continue
        if TABLE not in p.read_bytes(): continue
        e = Exe(p); found += 1
        print(f"{p}\n  version {e.version}   sha256 {e.sha}\n  {'PATCHED by this tool' if APPLY_CODE in e.img else 'not patched by this tool'}")
    if not found: print("no GCN executable recognised here (the direction table is missing)")
    print("shapes on file for:", ", ".join(json.loads(PRINTS.read_text())))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("inspect"); p.add_argument("exe")
    p = sub.add_parser("locate"); p.add_argument("exe"); p.add_argument("-o", "--out", required=True); p.add_argument("--reference", action="append", help="only use shapes from this version")
    p = sub.add_parser("build"); p.add_argument("exe"); p.add_argument("profile"); p.add_argument("-o", "--out", required=True); p.add_argument("--layout", default="auto", choices=["auto", "padding", "section"])
    p = sub.add_parser("install"); p.add_argument("exe"); p.add_argument("--original", required=True); p.add_argument("--patched", required=True)
    p = sub.add_parser("learn"); p.add_argument("exe"); p.add_argument("profile")
    a = ap.parse_args()
    if a.cmd == "install": return install(a.exe, a.original, a.patched)
    if a.cmd == "inspect": return inspect(Path(a.exe))
    exe = Exe(a.exe)
    if a.cmd == "locate":
        prof = locate(exe, load_prints(a.reference)); save_profile(a.out, prof); show(prof)
        sys.exit(2 if prof["problems"] else 0)
    elif a.cmd == "build":
        out, layout, cave = build(exe, load_profile(a.profile), a.layout)
        if Path(a.out).exists(): fail(f"{a.out} already exists")
        Path(a.out).write_bytes(out)
        import pefile
        q = pefile.PE(data=out)
        print(f"layout {layout}, new code at {cave:#x}, {sum(x != y for x, y in zip(exe.data, out))} bytes changed, size {len(exe.data)} -> {len(out)}")
        print("checksum:", "valid" if q.verify_checksum() else "not used by this file" if not q.OPTIONAL_HEADER.CheckSum else "WRONG", " parser warnings:", q.get_warnings() or "none")
        print("sha256", hashlib.sha256(out).hexdigest())
    elif a.cmd == "learn":
        prof = load_profile(a.profile); A = prof["addresses"]
        if exe.sha != prof["sha256"] or prof["problems"]: fail("needs a problem-free profile of this file")
        db = json.loads(PRINTS.read_text()) if PRINTS.exists() else {}
        names = ["poll", "ctor", "dir_contact", "hit_contact", "judge", "key_event", "update", "view", "record"]
        db[prof["version"]] = {**{n: {str(k): c for k, c in exe.features(A[n]).items()} for n in names}, "_size": {n: exe.func(A[n])[1] - A[n] for n in names}}
        PRINTS.write_text(json.dumps(db, separators=(",", ":"))); print("fingerprints.json now covers", ", ".join(db))


if __name__ == "__main__":
    main()
