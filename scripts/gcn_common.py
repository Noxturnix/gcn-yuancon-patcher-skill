"""Shared helpers: load the executable, walk its functions, compare function shapes."""
import bisect, hashlib, json, re, struct, zlib
from collections import Counter
import capstone, pefile

HEX = re.compile(r"0x[0-9a-f]+|\b\d+\b")
R64 = {"rax", "rbx", "rcx", "rdx", "rsi", "rdi", "rbp", "rsp"} | {f"r{i}" for i in range(8, 16)}
REGNUM = {n: i for i, n in enumerate("rax rcx rdx rbx rsp rbp rsi rdi r8 r9 r10 r11 r12 r13 r14 r15".split())}


class Exe:
    def __init__(self, path):
        self.path = str(path)
        self.data = open(path, "rb").read()
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.pe = pefile.PE(data=self.data, fast_load=True)
        if self.pe.FILE_HEADER.Machine != 0x8664:
            raise SystemExit("not a 64-bit x86 executable")
        self.base = self.pe.OPTIONAL_HEADER.ImageBase
        self.img = bytes(self.pe.get_memory_mapped_image())
        self.sec = {s.Name.rstrip(b"\0").decode(): s for s in self.pe.sections}
        t = self.sec[".text"]
        self.t0, self.t1 = t.VirtualAddress, t.VirtualAddress + t.Misc_VirtualSize
        d = self.pe.OPTIONAL_HEADER.DATA_DIRECTORY[3]
        self.funcs = [struct.unpack_from("<III", self.img, d.VirtualAddress + i) for i in range(0, d.Size, 12)]
        self.starts = [f[0] for f in self.funcs]
        self.md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
        self._calls = None
        self._feat = {}

    @property
    def version(self):
        try:
            self.pe.parse_data_directories([2])
            f = self.pe.VS_FIXEDFILEINFO[0]
            return ".".join(str(x) for x in (f.FileVersionMS >> 16, f.FileVersionMS & 0xFFFF, f.FileVersionLS >> 16, f.FileVersionLS & 0xFFFF))
        except Exception:
            return "unknown"

    # -- functions ------------------------------------------------------------------------------
    def func(self, rva):
        """(start, end, unwind) of the function that contains rva, or None"""
        i = bisect.bisect_right(self.starts, rva) - 1
        return self.funcs[i] if i >= 0 and self.funcs[i][0] <= rva < self.funcs[i][1] else None

    def is_start(self, rva):
        i = bisect.bisect_left(self.starts, rva)
        return i < len(self.starts) and self.starts[i] == rva

    def disasm(self, start, end=None):
        """[(rva, size, mnemonic, operands)]; whole function when end is omitted"""
        if end is None:
            end = self.func(start)[1]
        out, a = [], start
        while a < end:
            n = 0
            for x in self.md.disasm_lite(self.img[a:end], a):
                out.append(x); n += x[1]
            a += n
            if a < end:      # undecodable byte (jump table, padding): step over it
                a += 1
        return out

    def frame(self, start):
        """bytes between the stack pointer after the prologue and the return address slot"""
        uw = self.func(start)[2]
        ver, prolog, count, freg = self.img[uw:uw + 4]
        if ver >> 3 & 4 or freg & 15:
            raise ValueError("unusual stack frame")
        size, i = 0, 0
        while i < count:
            op = self.img[uw + 4 + 2 * i + 1]; code, info = op & 15, op >> 4
            if code == 0: size += 8; i += 1
            elif code == 1:
                if info == 0: size += struct.unpack_from("<H", self.img, uw + 6 + 2 * i)[0] * 8; i += 2
                else: size += struct.unpack_from("<I", self.img, uw + 6 + 2 * i)[0]; i += 3
            elif code == 2: size += info * 8 + 8; i += 1
            elif code in (4, 8): i += 2
            elif code in (5, 9): i += 3
            else: raise ValueError("unusual unwind code")
        return size

    # -- references -----------------------------------------------------------------------------
    def calls(self):
        """target -> [call or jump sites], direct rel32 only"""
        if self._calls is None:
            self._calls = {}
            t = self.img
            for m in re.finditer(rb"[\xe8\xe9]", t[self.t0:self.t1 - 4]):
                a = self.t0 + m.start()
                d = a + 5 + struct.unpack_from("<i", t, a + 1)[0]
                if self.t0 <= d < self.t1:
                    self._calls.setdefault(d, []).append(a)
        return self._calls

    def callers(self, target, op=0xE8):
        """real call sites of target: the byte must decode as an instruction of its function"""
        out = []
        for a in self.calls().get(target, []):
            f = self.func(a)
            if self.img[a] == op and f and any(x[0] == a for x in self.disasm(f[0], f[1])):
                out.append(a)
        return out

    def callees(self, start):
        """[(site, target)] of the direct calls in a function, in order"""
        return [(a, int(o, 16)) for a, n, m, o in self.disasm(start) if m == "call" and o.startswith("0x")]

    def refs(self, rva):
        """code that addresses rva, as rip-relative or image-base-relative operand"""
        out = []
        t = self.img
        key = struct.pack("<I", rva)
        i = self.t0 - 1
        while (i := t.find(key, i + 1, self.t1)) >= 0:
            out.append(i)
        for m in re.finditer(rb"[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]", t[self.t0:self.t1 - 5]):
            a = self.t0 + m.end()
            if a + 4 + struct.unpack_from("<i", t, a)[0] == rva:
                out.append(a)
        return sorted(out)

    def pointers(self, rva):
        """places outside .text that hold the absolute address of rva"""
        key, out, i = struct.pack("<Q", self.base + rva), [], -1
        while (i := self.img.find(key, i + 1)) >= 0:
            if not self.t0 <= i < self.t1:
                out.append(i)
        return out

    # -- shapes ---------------------------------------------------------------------------------
    def features(self, start):
        """hashed instruction pairs and structure offsets: survives moved addresses and changed registers"""
        if start not in self._feat:
            c, prev = Counter(), ""
            for a, n, m, o in self.disasm(start):
                if m in ("nop", "int3"): continue
                shape = []
                for p in o.split(", ") if o else []:
                    if "[" in p:
                        shape.append("m")
                        if "rsp" not in p and "rip" not in p:
                            for h in re.findall(r"0x[0-9a-f]+", p):
                                if int(h, 16) >= 0x40: c[zlib.crc32(("off" + h).encode())] += 2
                    elif p.startswith("0x") or p.lstrip("-").isdigit():
                        shape.append("i" if m[0] == "j" or m == "call" else p)
                    elif p.startswith("xmm"): shape.append("x")
                    else: shape.append("q" if p in R64 else "d")
                tok = m + ",".join(shape)
                c[zlib.crc32((prev + "|" + tok).encode())] += 1
                prev = tok
            self._feat[start] = c
        return self._feat[start]


def similarity(a, b):
    keys = a.keys() | b.keys()
    return sum(min(a[k], b[k]) for k in keys) / max(1, sum(max(a[k], b[k]) for k in keys))


def load_profile(path):
    """profile.json with its "0x..." strings turned into numbers"""
    def conv(v):
        if isinstance(v, dict): return {k: x if k == "sha256" else conv(x) for k, x in v.items()}
        if isinstance(v, list): return [conv(x) for x in v]
        return int(v, 16) if isinstance(v, str) and re.fullmatch(r"0x[0-9a-fA-F]+", v) else v
    return conv(json.load(open(path, encoding="utf-8")))


def save_profile(path, prof):
    def conv(v):
        if isinstance(v, dict): return {k: conv(x) for k, x in v.items()}
        if isinstance(v, list): return [conv(x) for x in v]
        return hex(v) if type(v) is int and v >= 0x1000 else v
    json.dump(conv(prof), open(path, "w", encoding="utf-8"), indent=1)


def fail(msg):
    raise SystemExit("STOP: " + msg)
