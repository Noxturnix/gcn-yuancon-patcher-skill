# /// script
# requires-python = ">=3.10"
# dependencies = ["pefile", "capstone>=5", "unicorn>=2.1"]
# ///
"""Run the game's own input and judgement code in an emulator, original against patched.

  gcn_verify.py <original.exe> <patched.exe> profile.json [--sequences 150] [--jobs 8] [--verbose]

Nothing is launched and no file is changed. Exit code 0: all checks passed; 1: the patch misbehaves;
3: the ORIGINAL did not behave as expected, so the test setup (not the patch) needs attention.
"""
import argparse, math, os, random, struct, sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
import pefile
from gcn_common import load_profile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE, UcError
from unicorn.x86_const import *

KEYS = dict(LHit=0, LUp=1, LLeft=2, LDown=3, LRight=4, RHit=5, RUp=6, RLeft=7, RDown=8, RRight=9)
BIT = dict(U=1, D=2, L=4, R=8)
NAME = dict(U="Up", D="Down", L="Left", R="Right")
NOTE = {1: "tap", 2: "flick", 3: "hold", 4: "scratch", 5: "beat", 6: "multi tap", 9: "dual tap", 10: "slide-hold", 15: "dual hold", 16: "dual slide"}
# structure offsets used only to set up test notes; override in the profile under "layout" if a version moves them
LAYOUT = dict(style=42448, win1=25384, win2=25388, win3=25392, mirror=25398, rotated=42391, notes=25096,
              note_time=8, note_angle=12, note_type=40, state_size=136, state_note=72, record_size=76, contacts=8)
SP, ARGS = UC_X86_REG_RSP, (UC_X86_REG_RCX, UC_X86_REG_RDX, UC_X86_REG_R8, UC_X86_REG_R9)
SAVED = (UC_X86_REG_RBX, UC_X86_REG_RSI, UC_X86_REG_RDI, UC_X86_REG_RBP, UC_X86_REG_R12, UC_X86_REG_R13, UC_X86_REG_R14, UC_X86_REG_R15)


class Game:
    """one executable image in an emulator, reused for many small scenarios"""
    HEAP, STACK, STOP, IMPORTS = 0x600000000, 0x7F0000000, 0x500000000, 0x510000000

    def __init__(s, path, prof):
        s.A, s.L = prof["addresses"], {**LAYOUT, **prof.get("layout", {})}
        pe = pefile.PE(path, fast_load=True); s.B = pe.OPTIONAL_HEADER.ImageBase
        s.img = bytes(pe.get_memory_mapped_image()); u = s.u = Uc(UC_ARCH_X86, UC_MODE_64)
        u.mem_map(s.B, (max(len(s.img), pe.OPTIONAL_HEADER.SizeOfImage) + 0xFFFF) & ~0xFFFF); u.mem_write(s.B, s.img)
        for a, n in ((s.HEAP, 0x400000), (s.STACK, 0x200000), (s.STOP, 0x1000), (s.IMPORTS, 0x10000)): u.mem_map(a, n)
        u.mem_write(s.IMPORTS, b"\xc3" * 0x10000)
        pe.parse_data_directories([1]); s.names = {}
        for e in pe.DIRECTORY_ENTRY_IMPORT:
            for im in e.imports:
                a = s.IMPORTS + len(s.names); s.names[a] = (im.name or b"ordinal").decode(); u.mem_write(im.address, struct.pack("<Q", a))
        w = [x for x in pe.sections if x.Characteristics & 0x80000000]
        s.data = [(s.B + x.VirtualAddress, bytes(u.mem_read(s.B + x.VirtualAddress, x.Misc_VirtualSize))) for x in w]
        u.hook_add(UC_HOOK_CODE, s._import, begin=s.IMPORTS, end=s.IMPORTS + 0xFFFF)
        u.hook_add(UC_HOOK_CODE, s._record, begin=s.B + s.A["record"], end=s.B + s.A["record"])
        s.reset()

    def reset(s):
        for a, d in s.data: s.u.mem_write(a, d)
        s.hp, s.log = s.HEAP, []

    # imported functions the judgement code uses
    def _import(s, u, addr, size, _):
        n = s.names.get(addr, "?"); r = u.reg_read
        def f(x): return struct.unpack("<f", struct.pack("<I", r(x) & 0xFFFFFFFF))[0]
        def d(x): return struct.unpack("<d", struct.pack("<Q", r(x) & 2**64 - 1))[0]
        def sf(v): u.reg_write(UC_X86_REG_XMM0, struct.unpack("<I", struct.pack("<f", v))[0])
        def ax(v): u.reg_write(UC_X86_REG_RAX, v & 2**64 - 1)
        rnd = lambda v: int(math.floor(abs(v) + .5) * (1 if v >= 0 else -1))
        X0, X1 = UC_X86_REG_XMM0, UC_X86_REG_XMM1; a, b, c = (r(x) for x in ARGS[:3])
        if n in ("cosf", "sinf", "floorf", "ceilf"): sf(float(getattr(math, n[:-1])(f(X0))))
        elif n == "atan2f": sf(math.atan2(f(X0), f(X1)))
        elif n == "fmodf": sf(math.fmod(f(X0), f(X1)))
        elif n == "roundf": sf(float(rnd(f(X0))))
        elif n == "fmod": u.reg_write(X0, struct.unpack("<Q", struct.pack("<d", math.fmod(d(X0), d(X1))))[0])
        elif n in ("lround", "llround"): ax(rnd(d(X0)))
        elif n in ("lroundf", "llroundf"): ax(rnd(f(X0)))
        elif n in ("memcpy", "memmove"): u.mem_write(a, bytes(u.mem_read(b, c))) if c else None; ax(a)
        elif n == "memset": u.mem_write(a, bytes([b & 255]) * c) if c else None; ax(a)
        elif n == "malloc": ax(s.alloc(a))
        elif n == "calloc": ax(s.alloc(a * b))
        elif n == "HeapAlloc": ax(s.alloc(c))
        elif n in ("free", "HeapFree"): ax(1)
        elif n == "GetProcessHeap": ax(1)
        else: s.why = f"import {n} is not modelled"; u.emu_stop()

    def _record(s, u, addr, size, _):        # record(ctx, state, time, grade, ...): note the result, skip scoring and effects
        st, t, g = u.reg_read(ARGS[1]), u.reg_read(ARGS[2]) & 0xFFFFFFFF, u.reg_read(ARGS[3]) & 0xFFFFFFFF
        s.log.append((st, "miss" if g & 15 == 1 else "hit")); s.w32(st, t); s.w32(st + 8, g)
        sp = u.reg_read(SP); u.reg_write(UC_X86_REG_RAX, 1); u.reg_write(UC_X86_REG_RIP, struct.unpack("<Q", u.mem_read(sp, 8))[0]); u.reg_write(SP, sp + 8)

    def alloc(s, n): p = s.hp; s.hp += (n + 31) & ~15; s.u.mem_write(p, b"\0" * max(n, 1)); return p
    def w32(s, a, v): s.u.mem_write(a, struct.pack("<I", v & 0xFFFFFFFF))
    def w64(s, a, v): s.u.mem_write(a, struct.pack("<Q", v))
    def wf(s, a, v): s.u.mem_write(a, struct.pack("<f", v))
    def r32(s, a): return struct.unpack("<i", s.u.mem_read(a, 4))[0]
    def rd(s, a, n): return bytes(s.u.mem_read(a, n))

    def call(s, rva, *args):
        u = s.u; sp = s.STACK + 0x180000 - 8; s.why = ""
        for i, k in enumerate(SAVED): u.reg_write(k, 0x1111111111111111 * (i + 1))
        for i, x in enumerate(args):
            if i < 4: u.reg_write(ARGS[i], x & 2**64 - 1)
            else: s.w64(sp + 8 + 8 * i, x)
        s.w64(sp, s.STOP); u.reg_write(SP, sp)
        try: u.emu_start(s.B + rva, s.STOP, count=3000000)
        except UcError as e: raise RuntimeError(f"{rva:#x}: {e} at {u.reg_read(UC_X86_REG_RIP) - s.B:#x}")
        if u.reg_read(UC_X86_REG_RIP) != s.STOP: raise RuntimeError(f"{rva:#x} did not finish: {s.why or 'too many instructions'}")
        if u.reg_read(SP) != sp + 8 or any(u.reg_read(k) != 0x1111111111111111 * (i + 1) for i, k in enumerate(SAVED)):
            raise RuntimeError(f"{rva:#x} broke the calling convention")
        return u.reg_read(UC_X86_REG_RAX)


class Play:
    """a keyboard object and a note at time 1000, driven update by update"""
    def __init__(s, game, kind, angle=90, angle2=90, mirror=0, rotated=0, other_device=False):
        game.reset(); e = s.e = game; L = e.L; s.type = kind
        s.kb = e.alloc(0x800); e.call(e.A["ctor"], s.kb)
        s.ctx = e.alloc(0xB000); e.w32(s.ctx + L["style"], 5)
        for k, v in (("win1", 33.0), ("win2", 66.0), ("win3", 100.0)): e.wf(s.ctx + L[k], v)
        s.note = s.mknote(kind, angle)
        if kind == 16: e.w64(s.note, s.mknote(16, angle2))
        s.state = s.mkstate(kind, s.note); s.flags = e.alloc(16); s.t = 500
        for _ in range(3): s.update()
        s.t = 984
        if mirror: e.u.mem_write(s.ctx + L["mirror"], b"\1")
        if rotated: e.u.mem_write(s.ctx + L["rotated"], b"\1")
        if other_device:                    # same code, but the object is not a keyboard
            v = e.alloc(0x200); e.u.mem_write(v, e.rd(e.B + e.A["kb_vtable"], 0x180)); e.w64(s.kb, v)
        s.view = e.alloc(0x100)

    def mknote(s, kind, angle):
        e, L = s.e, s.e.L; n = e.alloc(0x130); end = 2000 if kind in (3, 4, 5, 10, 15) else 1200
        e.w32(n + L["note_time"], 1000); e.wf(n + L["note_angle"], angle); e.w32(n + L["note_type"], kind)
        for o, v in ((164, 800), (168, 900), (172, end), (176, end), (184, end)): e.wf(n + o, v)
        return n

    def mkstate(s, kind, note):
        e = s.e; q = e.alloc(0x100); e.u.mem_write(q, b"\xff" * 8)
        for o in (12, 60, 68, 80, 84, 100, 104): e.w32(q + o, -1)
        if kind not in (9, 16): e.w32(q + 56, 0); e.w32(q + 64, 0)
        if kind == 9: e.w32(q + 60, 0)
        if kind == 6:
            a, b = e.alloc(16), e.alloc(16); e.w32(q + 36, 1); e.w32(a, -1); e.w64(q + 40, a); e.w64(q + 48, b)
        e.w64(q + e.L["state_note"], note); return q

    def key(s, k): s.e.call(s.e.A["key_event"], s.kb, KEYS[k[1:]], int(k[0] == "+"), 1)
    def update(s, *keys, step=16):
        for k in keys: s.key(k)
        s.t += step; s.e.call(s.e.A["update"], s.kb, s.t)
    def judge(s, state=None, t=None):
        s.e.call(s.e.A["view"], s.view, s.kb, 0, 0); s.e.call(s.e.A["judge"], s.ctx, state or s.state, s.flags, t or s.t, s.view)
    def frame(s, *keys, step=16): s.update(*keys, step=step); s.judge()

    def result(s):
        e, q = s.e, s.state
        if e.log: return "hit" if any(r == "hit" for _, r in e.log) else "miss"
        if s.type in (3, 4, 10, 15):
            h = [(e.r32(q + 80 + 20 * i), e.r32(q + 84 + 20 * i)) for i in (0, 1)]
            if any(b >= 0 for a, b in h if a >= 0): return "broken"
            return "holding" if any(a >= 0 for a, b in h) else "-"
        if s.type == 5: return "holding" if e.r32(q + 60) >= 0 or e.r32(q + 68) >= 0 else "-"
        return "half" if s.type == 9 and e.r32(q + 60) > 0 else "-"


def dn(ks, h="L"): return tuple("+" + h + NAME[k] for k in ks)
def up(ks, h="L"): return tuple("-" + h + NAME[k] for k in ks)
DIAG = {"UR": 45, "UL": 135, "DL": 225, "DR": 315}
CARD = {"R": 0, "U": 90, "L": 180, "D": 270}
ALLK = ("U", "D", "L", "R", "UR", "UL", "DL", "DR")


def cases():
    """(group, label, kind, frames, options, wanted on the original, wanted on the patched game)"""
    out = []; add = lambda g, l, k, f, a, b, **o: out.append((g, l, k, f, o, a, b))
    H, hold = "hit", "holding"
    for t, n in NOTE.items():
        two = t in (9, 15, 16); keeps = t in (2, 4, 10, 16); o = {"multi tap": H}.get(n, hold if t in (3, 4, 5, 10, 15) else H)
        add("A booster keys only", n, t, [("+LUp", "+RUp") if two else ("+LUp",), ()], o, o if keeps else "-")
        add("A hit keys only", n, t, [("+LHit", "+RHit") if two else ("+LHit",), ()], "-" if keeps else o, "-" if keeps else o)
    for k in KEYS:
        if "Hit" in k: continue
        add("A booster keys only", "tap, " + k, 1, [("+" + k,), ()], H, "-"); add("A booster keys only", "scratch, " + k, 4, [("+" + k,), ()], hold, hold)
    U, u = "+LUp", "-LUp"
    for l, t, f, a, b in (("tap: booster held, then hit key", 1, [(U,), ("+LHit",)], H, H), ("tap: booster and hit key together", 1, [(U, "+LHit")], H, H),
                          ("tap: hit key down and up in one update", 1, [("+LHit", "-LHit"), ()], H, H), ("flick: booster down and up in one update", 2, [(U, u), ()], H, H),
                          ("flick: hit key held, then booster", 2, [("+LHit",), (U,)], H, H), ("hold: booster tapped during it", 3, [("+LHit",), (U,), (u,), ()], hold, hold),
                          ("hold: hit key let go, booster still down", 3, [("+LHit",), (U,), ("-LHit",), ()], hold, "broken"),
                          ("slide-hold: hit key tapped during it", 10, [(U,), ("+LHit",), ("-LHit",), ()], hold, hold), ("slide-hold: booster let go", 10, [(U,), (), (u,), ()], "broken", "broken"),
                          ("scratch: Up, Left, Right", 4, [(U,), (u, "+LLeft"), ("-LLeft", "+LRight"), ()], hold, hold), ("dual tap: left hit key + right booster", 9, [("+LHit", "+RUp"), ()], H, "half")):
        add("A mixed", l, t, f, a, b)
    for h in "LR":
        for d, a in DIAG.items():
            for ks in ALLK: add("B diagonal flicks", f"{h} booster, note {d}, keys {'+'.join(ks)}", 2, [dn(ks, h), ()], H if set(ks) <= set(d) else "-", H if ks == d else "-", angle=a)
    for d, a in CARD.items():
        for ks in ALLK: w = H if d in ks else "-"; add("B straight flicks unchanged", f"note {d}, keys {'+'.join(ks)}", 2, [dn(ks), ()], w, w, angle=a)
    for l, f, a, b in (("Up, Right one update later", [dn("U"), dn("R")], H, H), ("Right, Up one update later", [dn("R"), dn("U")], H, H), ("Up, Right three updates later", [dn("U"), (), (), dn("R")], H, H),
                       ("Up let go, then Right", [dn("U"), up("U"), dn("R"), ()], H, "-"), ("both down and up in one update", [dn("UR") + up("UR"), ()], H, H),
                       ("Up on one booster, Right on the other", [dn("U") + dn("R", "R"), ()], H, "-"), ("Up+Left, then Right for Left", [dn("UL"), up("L") + dn("R")], H, H), ("hit key only", [("+LHit",), ()], "-", "-")):
        add("B order and timing", l, 2, f, a, b, angle=45)
    sw = str.maketrans("LR", "RL"); ro = str.maketrans("UDLR", "DURL"); canon = lambda x: next(d for d in DIAG if set(d) == set(x))
    for d, a in DIAG.items():
        for o, tr in (("mirror", sw), ("rotated", ro)):
            k = canon(d.translate(tr)); add("B mirrored and rotated", f"{o}: chart {d}, keys {k}", 2, [dn(k), ()], H, H, angle=a, **{o: 1})
            for x in k: add("B mirrored and rotated", f"{o}: chart {d}, only {x}", 2, [dn(x), ()], H, "-", angle=a, **{o: 1})
    for l, f, a, b in (("Up only", [dn("U"), ()], hold, "-"), ("Right only", [dn("R"), ()], hold, "-"), ("Up+Right", [dn("UR"), ()], hold, hold), ("Up, then Right", [dn("U"), dn("R"), ()], hold, hold),
                       ("Right slips off briefly while holding", [dn("UR"), up("R"), (), dn("R"), ()], hold, hold), ("both let go", [dn("UR"), (), up("UR"), ()], "broken", "broken")):
        add("B slide-hold up-right", l, 10, f, a, b, angle=45)
    for l, f, a, b in (("Up / Up", [dn("U") + dn("U", "R"), ()], H, "-"), ("both complete", [dn("UL") + dn("UR", "R"), ()], H, H), ("right booster only Up", [dn("UL") + dn("U", "R"), ()], H, "-"),
                       ("Up / Up, then Left / Right", [dn("U") + dn("U", "R"), dn("L") + dn("R", "R")], H, H)):
        add("B dual slide up-left + up-right", l, 16, f, a, b, angle=135, angle2=45)
    for ks in ("U", "R", "UR"): add("B other devices unchanged", f"flick up-right, keys {'+'.join(ks)}", 2, [dn(ks), ()], H, H, angle=45, other_device=True)
    add("B other devices unchanged", "slide-hold up-right, Up only", 10, [dn("U"), ()], hold, hold, angle=45, other_device=True)
    return out


def pair_cases():
    r = [("both complete", 135, 45, [dn("UL") + dn("UR", "R"), ()], "AB", "AB"), ("Up / Up", 135, 45, [dn("U") + dn("U", "R"), ()], "AB", ""), ("Up / Up, then Left / Right", 135, 45, [dn("U") + dn("U", "R"), dn("L") + dn("R", "R")], "AB", "AB"),
         ("Left / Right only", 135, 45, [dn("L") + dn("R", "R"), ()], "AB", ""), ("right booster only Up", 135, 45, [dn("UL") + dn("U", "R"), ()], "AB", "A"), ("up + up-right: Up / Up+Right", 90, 45, [dn("U") + dn("UR", "R"), ()], "AB", "AB"),
         ("up + up-right: Up / Right", 90, 45, [dn("U") + dn("R", "R"), ()], "AB", "A"), ("up + down", 90, 270, [dn("U") + dn("D", "R"), ()], "AB", "AB")]
    return r + [("other device, Up / Up", 135, 45, [dn("U") + dn("U", "R"), ()], "AB", "AB")]


def run_pair(g, a1, a2, frames, other):
    p = Play(g, 2, a1, other_device=other); n = g.L["state_size"]; arr = g.alloc(2 * n); st = g.rd(p.state, n)
    g.u.mem_write(arr, st); g.u.mem_write(arr + n, st); g.w64(arr + n + g.L["state_note"], p.mknote(2, a2)); g.w64(p.ctx + g.L["notes"], arr)
    for f in frames:
        p.update(*f)
        if any(g.r32(arr + n * j) < 0 for j in (0, 1)): g.call(g.A["pair_fn"], p.ctx, p.kb, p.t, 0, 1)
    return "".join("AB"[j] for j in (0, 1) if g.r32(arr + n * j) >= 0)


def work_cases(job):
    orig, patched, prof, part, parts = job; games = Game(orig, prof), Game(patched, prof); out = []
    for i, (g, l, k, f, o, wa, wb) in enumerate(cases()):
        if i % parts != part: continue
        r = []
        for e in games:
            p = Play(e, k, **o); [p.frame(*x) for x in f]; r.append(p.result())
        out.append((i, g, l, r[0], r[1], wa, wb))
    for i, (l, a1, a2, f, wa, wb) in enumerate(pair_cases()):
        if i % parts == part: out.append((1000 + i, "B two flicks at once", l, *(run_pair(e, a1, a2, f, l.startswith("other")) for e in games), wa, wb))
    if part == 0:                             # how far apart may the two keys land?
        far = 0
        for n in range(1, 13):
            p = Play(games[1], 2, 45); p.t = 984; p.frame(*dn("U"), step=4); [p.frame(step=4) for _ in range(n - 1)]; p.frame(*dn("R"), step=4)
            if p.result() != "hit": break
            far = n
        out.append((2000, "info", "gap", far, far, far, far))
    return out


def work_fuzz(job):
    """random booster play: patched must hit exactly when the original would and, on a diagonal, both keys were down together"""
    orig, patched, prof, seed, count = job; rnd = random.Random(seed); st = Counter(); bad = []; mir = seed % 4 == 3
    need = {45: 9, 135: 5, 225: 6, 315: 10} if not mir else {45: 5, 135: 9, 225: 10, 315: 6}
    ps = [Play(Game(x, prof), 2, 0, mirror=mir) for x in (orig, patched)]
    fresh = [p.e.rd(p.state, p.e.L["state_size"]) for p in ps]
    def probe(p, ang, clean):
        e = p.e; kb = e.rd(p.kb, 0x800); e.u.mem_write(p.state, clean); e.wf(p.note + e.L["note_angle"], ang); e.log.clear()
        p.judge(t=1000); r = bool(e.log); e.u.mem_write(p.kb, kb); return r
    for _ in range(count):
        h = rnd.choice("LR"); down = set(); hist = []
        for _ in range(14):
            ev, mom = [], [sum(BIT[k] for k in down)]
            for k in "UDLR":
                if rnd.random() < .3:
                    if k in down: down.discard(k); ev += up(k, h)
                    elif {"U": "D", "D": "U", "L": "R", "R": "L"}[k] not in down: down.add(k); ev += dn(k, h)
                    mom.append(sum(BIT[x] for x in down))
            hist.append(" ".join(ev) or ".")
            for p in ps: p.update(*ev)
            for ang in range(0, 360, 45):
                a, b = (probe(p, ang, c) for p, c in zip(ps, fresh)); want = a and (ang % 90 == 0 or any(m & need[ang] == need[ang] for m in mom))
                st["checks"] += 1; st["original hits"] += a; st["patched hits"] += b
                if b != want: st["wrong"] += 1; bad.append(f"note {ang}, mirror {mir}: original {a}, patched {b}, last keys {hist[-4:]}")
        for p in ps:
            for k in down: p.key(up(k, h)[0])
            for _ in range(5): p.update()
    return st, bad[:3]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("original"); ap.add_argument("patched"); ap.add_argument("profile")
    ap.add_argument("--sequences", type=int, default=150, help="random key sequences per job"); ap.add_argument("--jobs", type=int, default=min(8, max(1, (os.cpu_count() or 2) - 2)))
    ap.add_argument("--verbose", action="store_true"); a = ap.parse_args(); prof = load_profile(a.profile)
    j = a.jobs
    with ProcessPoolExecutor(j) as ex:
        c = [ex.submit(work_cases, (a.original, a.patched, prof, i, j)) for i in range(j)]
        f = [ex.submit(work_fuzz, (a.original, a.patched, prof, i, a.sequences)) for i in range(j)]
        try: rows = sorted(x for y in c for x in y.result())
        except RuntimeError as e: print("SETUP PROBLEM: the emulated code stopped:", e); sys.exit(3)
        fz = [x.result() for x in f]
    gap = next(r[3] for r in rows if r[0] == 2000); rows = [r for r in rows if r[0] != 2000]
    base = [r for r in rows if r[3] != r[5]]; wrong = [r for r in rows if r[4] != r[6]]
    for g in dict.fromkeys(r[1] for r in rows):
        x = [r for r in rows if r[1] == g]; print(f"{g:<34} {sum(r[4] == r[6] for r in x):>3} of {len(x):>3} as wanted, {sum(r[3] != r[4] for r in x):>3} differ from the original")
        if a.verbose: [print(f"    {r[2]:<44} original {r[3]:<8} patched {r[4]}") for r in x]
    tot = sum((s for s, _ in fz), Counter()); bad = [b for _, x in fz for b in x]
    print(f"random booster play: {tot['checks']} checks, original hits {tot['original hits']}, patched hits {tot['patched hits']}, wrong {tot['wrong']}")
    print(f"second key of a diagonal may land up to {gap} updates after the first (about {gap * 50 // 3} ms at 60 updates a second)")
    for r in base: print(f"ORIGINAL NOT AS EXPECTED  {r[1]}: {r[2]}: got {r[3]}, expected {r[5]}")
    for r in wrong: print(f"PATCH WRONG  {r[1]}: {r[2]}: got {r[4]}, wanted {r[6]}")
    for b in bad: print("PATCH WRONG  random:", b)
    if base or not tot["original hits"]: print("RESULT: test setup does not match this version; see references/how-it-works.md, 'Test setup'"); sys.exit(3)
    if wrong or tot["wrong"] or gap < 1: print("RESULT: FAILED, do not install"); sys.exit(1)
    print("RESULT: all checks passed")


if __name__ == "__main__":
    main()
