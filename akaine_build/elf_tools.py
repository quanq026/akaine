"""Lean AArch64 ELF64 inspection, PHDR[1] VA-gap allocation, and spec/lock schemas."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import Path
import struct
from typing import Any

PAGE_SIZE_16K = 0x4000
VALID_STLS = ("none", "static")
VALID_PIN_MODES = ("post_patch", "stock_unpatched")
VALID_SMALI_PHASES = (
    "app_onCreate",
    "app_onDestroy",
    "renderer_pre_init",
    "renderer_post_init",
    "renderer_onSurfaceCreated",
    "renderer_pre_draw",
    "renderer_post_draw",
    "renderer_setAnimationInterval",
    "downloader_attach",
    "downloader_failure",
    "custom_anchor",
)


class PhaseAConflictError(ValueError):
    """Raised when Phase A operations overlap or violate RELRO/pin constraints."""


class AllocatorCapacityError(ValueError):
    """Raised when RX gates exceed the VA gap between PHDR[1] and the next PT_LOAD."""


def parse_int(value: int | str) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str):
        return int(value, 0)
    raise ValueError(f"Expected integer or hex string, got {value!r}")


def align_up(value: int, align: int) -> int:
    return (value + align - 1) & ~(align - 1)


def wipe_buffer(buf: bytearray) -> None:
    """Zero a mutable secret buffer in-place."""
    for idx in range(len(buf)):
        buf[idx] = 0


def encode_branch(src_va: int, dst_va: int, *, link: bool = False) -> bytes:
    """Encode an unconditional ARM64 B or BL instruction."""
    if (src_va & 3) != 0 or (dst_va & 3) != 0:
        raise ValueError(f"Branch alignment error: src={src_va:#x}, dst={dst_va:#x}")
    delta = dst_va - src_va
    if not (-(1 << 27) <= delta < (1 << 27)):
        raise ValueError(f"Branch out of +-128MiB range: {src_va:#x} -> {dst_va:#x}")
    opcode = 0x94000000 if link else 0x14000000
    imm26 = (delta // 4) & 0x3FFFFFF
    return struct.pack("<I", opcode | imm26)


def decode_branch_target(word: int, src_va: int) -> int | None:
    """Decode target VA for ARM64 B or BL instructions."""
    if (word & 0x7C000000) != 0x14000000:
        return None
    imm26 = word & 0x3FFFFFF
    if imm26 & 0x2000000:
        imm26 -= 0x4000000
    return src_va + imm26 * 4


@dataclass(frozen=True)
class Phdr:
    index: int
    p_type: int
    p_flags: int
    p_offset: int
    p_vaddr: int
    p_paddr: int
    p_filesz: int
    p_memsz: int
    p_align: int


@dataclass(frozen=True)
class Shdr:
    index: int
    name: str
    sh_type: int
    sh_flags: int
    sh_addr: int
    sh_offset: int
    sh_size: int
    sh_link: int
    sh_info: int
    sh_addralign: int
    sh_entsize: int


class Elf64Image:
    """Read-only view over an AArch64 little-endian ELF64 shared object."""

    PT_LOAD = 1
    PT_GNU_RELRO = 0x6474E552
    PF_X = 1
    PF_W = 2
    PF_R = 4
    SHT_NOBITS = 8

    def __init__(self, raw: bytes | bytearray) -> None:
        buf = raw if isinstance(raw, (bytes, bytearray, memoryview)) else bytes(raw)
        if len(buf) < 64 or buf[:6] != b"\x7fELF\x02\x01":
            raise ValueError("Little-endian ELF64 image required")
        if struct.unpack_from("<H", buf, 18)[0] != 183:
            raise ValueError("AArch64 (EM_AARCH64=183) ELF required")
        self.data = buf
        self.phoff, self.shoff = struct.unpack_from("<QQ", buf, 32)
        phsize, phcount, shsize, shcount, shstrndx = struct.unpack_from("<5H", buf, 54)
        if phsize != 56 or shsize != 64:
            raise ValueError("Unexpected ELF64 header entry sizes")
        if self.phoff + phcount * phsize > len(buf) or self.shoff + shcount * shsize > len(buf):
            raise ValueError("ELF64 program/section header table exceeds image bounds")
        if shstrndx >= shcount:
            raise ValueError("Invalid ELF64 section string table index")

        self._phdrs = [
            Phdr(i, *struct.unpack_from("<II6Q", buf, self.phoff + i * 56))
            for i in range(phcount)
        ]
        raw_shdrs = [
            struct.unpack_from("<II4QII2Q", buf, self.shoff + i * 64)
            for i in range(shcount)
        ]
        str_row = raw_shdrs[shstrndx]
        str_off, str_size = str_row[4], str_row[5]
        if str_off + str_size > len(buf):
            raise ValueError("ELF64 section string table exceeds image bounds")
        shstr = bytes(buf[str_off : str_off + str_size])

        self._shdrs: list[Shdr] = []
        self._by_name: dict[str, Shdr] = {}
        for i, row in enumerate(raw_shdrs):
            end = shstr.find(b"\0", row[0])
            name = shstr[row[0] : end if end >= 0 else len(shstr)].decode("ascii", errors="replace")
            sh = Shdr(i, name, *row[1:])
            self._shdrs.append(sh)
            if name not in self._by_name:
                self._by_name[name] = sh

    def phdrs(self) -> list[Phdr]:
        return list(self._phdrs)

    def shdrs(self) -> list[Shdr]:
        return list(self._shdrs)

    def section(self, name: str) -> Shdr | None:
        return self._by_name.get(name)

    def section_data(self, target: str | Shdr) -> bytes:
        sh = self._by_name[target] if isinstance(target, str) else target
        if sh.sh_type == self.SHT_NOBITS:
            return b""
        return bytes(self.data[sh.sh_offset : sh.sh_offset + sh.sh_size])

    def bss_section(self) -> Shdr:
        sh = self._by_name.get(".bss")
        if sh is None:
            raise ValueError("ELF missing .bss section")
        return sh

    def rx_segment(self) -> Phdr:
        matches = [
            p
            for p in self._phdrs
            if p.p_type == self.PT_LOAD and (p.p_flags & 7) == (self.PF_R | self.PF_X)
        ]
        if len(matches) != 1:
            raise ValueError(f"Expected 1 PT_LOAD RX segment, found {len(matches)}")
        return matches[0]

    def rw_segment(self) -> Phdr:
        matches = [
            p
            for p in self._phdrs
            if p.p_type == self.PT_LOAD and (p.p_flags & self.PF_W) != 0
        ]
        if not matches:
            raise ValueError("Expected at least 1 writable PT_LOAD segment")
        return matches[-1]

    def next_load_after_rx(self) -> Phdr:
        rx = self.rx_segment()
        later = [p for p in self._phdrs if p.p_type == self.PT_LOAD and p.p_vaddr > rx.p_vaddr]
        if not later:
            raise ValueError("No PT_LOAD segment follows RX segment")
        return min(later, key=lambda p: p.p_vaddr)

    def relro_bounds(self) -> tuple[int, int] | None:
        for p in self._phdrs:
            if p.p_type == self.PT_GNU_RELRO:
                return (p.p_vaddr, p.p_vaddr + p.p_memsz)
        return None

    def va_to_offset(self, va: int, size: int = 1) -> int:
        if va < 0 or size <= 0:
            raise ValueError(f"Invalid virtual span va={va:#x} size={size}")
        matches = [
            p.p_offset + (va - p.p_vaddr)
            for p in self._phdrs
            if p.p_type == self.PT_LOAD and p.p_vaddr <= va and va + size <= p.p_vaddr + p.p_filesz
        ]
        if len(matches) != 1 or matches[0] + size > len(self.data):
            raise ValueError(f"VA {va:#x}+{size} is not uniquely file-backed in PT_LOAD")
        return matches[0]

    def read_va(self, va: int, size: int) -> bytes:
        off = self.va_to_offset(va, size)
        return bytes(self.data[off : off + size])

    def read_cstring_va(self, va: int, max_len: int = 256) -> str | None:
        for p in self._phdrs:
            if p.p_type == self.PT_LOAD and p.p_vaddr <= va < p.p_vaddr + p.p_filesz:
                off = p.p_offset + (va - p.p_vaddr)
                limit = min(len(self.data), p.p_offset + p.p_filesz, off + max_len)
                end = self.data.find(b"\0", off, limit)
                if end < 0:
                    return None
                return bytes(self.data[off:end]).decode("utf-8", errors="replace")
        return None

    def gnu_build_id(self) -> tuple[int, bytes] | None:
        sh = self._by_name.get(".note.gnu.build-id")
        if sh is None:
            return None
        return (sh.sh_addr, self.section_data(sh))


@dataclass(frozen=True)
class SymbolSpec:
    id: str
    target_binary: str
    kind: str
    invariants: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> SymbolSpec:
        return cls(
            id=str(raw["id"]),
            target_binary=str(raw.get("target_binary", "libcocos2dcpp.so")),
            kind=str(raw["kind"]),
            invariants=dict(raw.get("invariants", {})),
        )


@dataclass(frozen=True)
class MailboxSpec:
    id: str
    target_binary: str
    size: int
    align: int = 8

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> MailboxSpec:
        size = int(raw["size"])
        align = int(raw.get("align", 8))
        if size <= 0 or align <= 0 or (align & (align - 1)) != 0:
            raise ValueError(f"Invalid mailbox alignment/size in {raw['id']}")
        return cls(
            id=str(raw["id"]),
            target_binary=str(raw.get("target_binary", "libcocos2dcpp.so")),
            size=size,
            align=align,
        )


@dataclass(frozen=True)
class PatchOpSpec:
    id: str
    target_binary: str
    kind: str
    site_symbol: str | None = None
    target_symbol: str | None = None
    trampoline_template: str | None = None
    section_name: str | None = None
    entry_symbol: str | None = None
    binds_mailbox: str | None = None
    link: bool = False
    before_hex: str | None = None
    after_hex: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> PatchOpSpec:
        return cls(
            id=str(raw["id"]),
            target_binary=str(raw.get("target_binary", "libcocos2dcpp.so")),
            kind=str(raw["kind"]),
            site_symbol=raw.get("site_symbol"),
            target_symbol=raw.get("target_symbol"),
            trampoline_template=raw.get("trampoline_template"),
            section_name=raw.get("section_name"),
            entry_symbol=raw.get("entry_symbol"),
            binds_mailbox=raw.get("binds_mailbox"),
            link=bool(raw.get("link", False)),
            before_hex=raw.get("before_hex"),
            after_hex=raw.get("after_hex"),
            extra=dict(raw.get("extra", {})),
        )


@dataclass(frozen=True)
class PinWindowSpec:
    id: str
    target_binary: str
    anchor_symbol: str | None
    rel_start: int
    length: int
    pin_mode: str = "post_patch"
    forbid_patch_inside: bool = False

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> PinWindowSpec:
        mode = str(raw.get("pin_mode", "post_patch"))
        if mode not in VALID_PIN_MODES:
            raise ValueError(f"Invalid pin_mode {mode!r}")
        return cls(
            id=str(raw["id"]),
            target_binary=str(raw.get("target_binary", "libcocos2dcpp.so")),
            anchor_symbol=raw.get("anchor_symbol"),
            rel_start=int(raw.get("rel_start", 0)),
            length=int(raw["length"]),
            pin_mode=mode,
            forbid_patch_inside=bool(raw.get("forbid_patch_inside", mode == "stock_unpatched")),
        )


@dataclass(frozen=True)
class SmaliHookSpec:
    phase: str
    priority: int
    upstream_class: str
    upstream_method: str
    invoke: str
    anchor_pattern: str | None = None
    mode: str = "insert_after_anchor"

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> SmaliHookSpec:
        phase = str(raw["phase"])
        if phase not in VALID_SMALI_PHASES:
            raise ValueError(f"Invalid smali phase {phase!r}")
        return cls(
            phase=phase,
            priority=int(raw.get("priority", 50)),
            upstream_class=str(raw["upstream_class"]),
            upstream_method=str(raw["upstream_method"]),
            invoke=str(raw["invoke"]),
            anchor_pattern=raw.get("anchor_pattern"),
            mode=str(raw.get("mode", "insert_after_anchor")),
        )


@dataclass(frozen=True)
class NativeModuleSpec:
    name: str
    stl: str
    sources: list[str]
    abi_header_out: str
    pins_header_out: str
    smali_template: str | None = None
    smali_dest_rel: str | None = None
    smali_hooks: list[SmaliHookSpec] = field(default_factory=list)
    defines: list[str] = field(default_factory=list)
    cflags: list[str] = field(default_factory=list)
    static_libs: list[str] = field(default_factory=list)
    include_dirs: list[str] = field(default_factory=list)
    expected_jni_exports: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> NativeModuleSpec:
        stl = str(raw["stl"])
        if stl not in VALID_STLS:
            raise ValueError(f"Invalid stl {stl!r}; only {VALID_STLS} allowed")
        return cls(
            name=str(raw["name"]),
            stl=stl,
            sources=[str(s) for s in raw.get("sources", [])],
            abi_header_out=str(raw["abi_header_out"]),
            pins_header_out=str(raw["pins_header_out"]),
            smali_template=raw.get("smali_template"),
            smali_dest_rel=raw.get("smali_dest_rel"),
            smali_hooks=[SmaliHookSpec.from_dict(h) for h in raw.get("smali_hooks", [])],
            defines=[str(d) for d in raw.get("defines", [])],
            cflags=[str(c) for c in raw.get("cflags", [])],
            static_libs=[str(s) for s in raw.get("static_libs", [])],
            include_dirs=[str(s) for s in raw.get("include_dirs", [])],
            expected_jni_exports=[str(s) for s in raw.get("expected_jni_exports", [])],
        )


@dataclass(frozen=True)
class FeatureSpec:
    id: str
    tier: str
    depends_on: list[str] = field(default_factory=list)
    symbols: list[SymbolSpec] = field(default_factory=list)
    mailboxes: list[MailboxSpec] = field(default_factory=list)
    patch_ops: list[PatchOpSpec] = field(default_factory=list)
    pin_windows: list[PinWindowSpec] = field(default_factory=list)
    native_module: NativeModuleSpec | None = None
    smali_ops: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def load_file(cls, path: Path) -> FeatureSpec:
        raw = json.loads(path.read_text(encoding="utf-8"))
        native = NativeModuleSpec.from_dict(raw["native_module"]) if raw.get("native_module") else None
        return cls(
            id=str(raw["id"]),
            tier=str(raw["tier"]),
            depends_on=[str(d) for d in raw.get("depends_on", [])],
            symbols=[SymbolSpec.from_dict(s) for s in raw.get("symbols", [])],
            mailboxes=[MailboxSpec.from_dict(m) for m in raw.get("mailboxes", [])],
            patch_ops=[PatchOpSpec.from_dict(p) for p in raw.get("patch_ops", [])],
            pin_windows=[PinWindowSpec.from_dict(w) for w in raw.get("pin_windows", [])],
            native_module=native,
            smali_ops=[dict(s) for s in raw.get("smali_ops", [])],
        )


@dataclass(frozen=True)
class SymbolLockEntry:
    target_binary: str
    va: str

    @property
    def va_int(self) -> int:
        return parse_int(self.va)


@dataclass(frozen=True)
class PortLock:
    version_label: str
    binaries: dict[str, dict[str, Any]]
    symbols: dict[str, SymbolLockEntry]

    @classmethod
    def load(cls, path: Path) -> PortLock:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            version_label=str(raw["version_label"]),
            binaries={str(k): dict(v) for k, v in raw.get("binaries", {}).items()},
            symbols={
                str(k): SymbolLockEntry(
                    target_binary=str(v.get("target_binary", "libcocos2dcpp.so")),
                    va=str(v["va"]),
                )
                for k, v in raw.get("symbols", {}).items()
            },
        )


@dataclass
class RevertManifest:
    target_binary: str
    stock_sha256: str
    patched_sha256: str = ""
    inserted_slices: list[dict[str, int]] = field(default_factory=list)
    pre_shift_header_edits: list[dict[str, Any]] = field(default_factory=list)
    byte_patches: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AllocatedSection:
    name: str
    va: int
    data: bytes


@dataclass(frozen=True)
class MailboxPlan:
    vas: dict[str, int]
    old_rw_memsz: int
    new_rw_memsz: int
    old_bss_size: int
    new_bss_size: int


def plan_mailboxes(elf: Elf64Image, specs: list[MailboxSpec]) -> MailboxPlan:
    """Assign contiguous aligned addresses at the end of PHDR[RW]/.bss."""
    rw = elf.rw_segment()
    bss = elf.bss_section()
    cursor = rw.p_vaddr + rw.p_memsz
    vas: dict[str, int] = {}
    seen: set[str] = set()
    for spec in specs:
        if spec.id in seen:
            raise PhaseAConflictError(f"Duplicate mailbox ID: {spec.id}")
        seen.add(spec.id)
        cursor = align_up(cursor, spec.align)
        vas[spec.id] = cursor
        cursor += spec.size
    return MailboxPlan(
        vas=vas,
        old_rw_memsz=rw.p_memsz,
        new_rw_memsz=cursor - rw.p_vaddr,
        old_bss_size=bss.sh_size,
        new_bss_size=cursor - bss.sh_addr,
    )


def inspect_relocatable_section(obj_bytes: bytes, section_name: str) -> tuple[int, int]:
    """Return (sh_size, sh_addralign) of a named section in an ELF64 .o file."""
    if len(obj_bytes) < 64 or obj_bytes[:6] != b"\x7fELF\x02\x01":
        raise ValueError("Invalid ELF64 object file")
    shoff = struct.unpack_from("<Q", obj_bytes, 40)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<3H", obj_bytes, 58)
    rows = [struct.unpack_from("<II4QII2Q", obj_bytes, shoff + i * shentsize) for i in range(shnum)]
    str_row = rows[shstrndx]
    pool = obj_bytes[str_row[4] : str_row[4] + str_row[5]]
    for row in rows:
        off = row[0]
        end = pool.find(b"\0", off)
        name = pool[off : end if end >= 0 else len(pool)].decode("ascii", errors="replace")
        if name == section_name:
            return int(row[5]), max(16, int(row[8]))
    raise ValueError(f"Section {section_name!r} missing from compiled object")


def extend_elf_phdr1(
    stock_bytes: bytes,
    compiled_sections: list[AllocatedSection],
    mailbox_plan: MailboxPlan | None,
) -> tuple[bytes, RevertManifest]:
    """Insert k*0x4000 bytes into PHDR[1] VA-gap (if needed) and extend PHDR[RW]/.bss mailboxes."""
    elf = Elf64Image(stock_bytes)
    rx = elf.rx_segment()
    rw = elf.rw_segment()
    bss = elf.bss_section()
    next_load = elf.next_load_after_rx()
    insert = rx.p_filesz
    if rx.p_vaddr != 0 or rx.p_filesz != rx.p_memsz or rx.p_offset != 0:
        raise ValueError(
            f"Unexpected PHDR[1] shape: off={rx.p_offset:#x} va={rx.p_vaddr:#x} "
            f"filesz={rx.p_filesz:#x} memsz={rx.p_memsz:#x}"
        )

    pre_shift_header_edits: list[dict[str, Any]] = []
    inserted_slices: list[dict[str, int]] = []

    if compiled_sections:
        max_end = max(s.va + len(s.data) for s in compiled_sections)
        span = max_end - insert
        space = align_up(max(1, span), PAGE_SIZE_16K)
        available = next_load.p_vaddr - insert
        if space > available:
            raise AllocatorCapacityError(
                f"PHDR[1] VA-gap exhausted: need {space:#x}, available {available:#x}"
            )
        insertion = bytearray(space)
        occupied: set[int] = set()
        for sec in compiled_sections:
            if not (insert <= sec.va and sec.va + len(sec.data) <= insert + space):
                raise AllocatorCapacityError(f"Section {sec.name} outside VA-gap slice")
            sec_range = set(range(sec.va, sec.va + len(sec.data)))
            if occupied & sec_range:
                raise PhaseAConflictError(f"Compiled RX section overlap involving {sec.name}")
            occupied |= sec_range
            insertion[sec.va - insert : sec.va - insert + len(sec.data)] = sec.data
        buf = bytearray(stock_bytes[:insert] + insertion + stock_bytes[insert:])
        inserted_slices.append({"offset": insert, "length": space})
    else:
        space = 0
        max_end = insert
        buf = bytearray(stock_bytes)

    def record_and_pack(stock_offset: int, patched_offset: int, fmt: str, *vals: int) -> None:
        size = struct.calcsize(fmt)
        pre_shift_header_edits.append(
            {
                "stock_offset": stock_offset,
                "original_hex": bytes(stock_bytes[stock_offset : stock_offset + size]).hex(),
            }
        )
        struct.pack_into(fmt, buf, patched_offset, *vals)

    if space > 0:
        for ph in elf.phdrs():
            at = elf.phoff + ph.index * 56
            if ph.p_offset >= insert and ph.p_filesz > 0:
                record_and_pack(at + 8, at + 8, "<Q", ph.p_offset + space)
            if ph.index == rx.index:
                record_and_pack(at + 32, at + 32, "<QQ", max_end, max_end)

        record_and_pack(40, 40, "<Q", elf.shoff + space)
        for sh in elf.shdrs():
            stock_at = elf.shoff + sh.index * 64
            patched_at = elf.shoff + space + sh.index * 64
            if sh.sh_offset >= insert:
                record_and_pack(stock_at + 24, patched_at + 24, "<Q", sh.sh_offset + space)

    if mailbox_plan and mailbox_plan.vas:
        rw_stock_at = elf.phoff + rw.index * 56
        record_and_pack(rw_stock_at + 40, rw_stock_at + 40, "<Q", mailbox_plan.new_rw_memsz)
        bss_stock_at = elf.shoff + bss.index * 64
        bss_patched_at = elf.shoff + space + bss.index * 64
        record_and_pack(bss_stock_at + 32, bss_patched_at + 32, "<Q", mailbox_plan.new_bss_size)

    check = Elf64Image(buf)
    for ph in check.phdrs():
        if ph.p_type == Elf64Image.PT_LOAD and ph.p_align:
            if (ph.p_offset % ph.p_align) != (ph.p_vaddr % ph.p_align):
                raise ValueError(f"Broken PT_LOAD congruence on phdr[{ph.index}]")
            if (ph.p_flags & (Elf64Image.PF_W | Elf64Image.PF_X)) == (Elf64Image.PF_W | Elf64Image.PF_X):
                raise ValueError(f"W^X violation on phdr[{ph.index}]")

    manifest = RevertManifest(
        target_binary="",
        stock_sha256=hashlib.sha256(stock_bytes).hexdigest(),
        inserted_slices=inserted_slices,
        pre_shift_header_edits=pre_shift_header_edits,
        byte_patches=[],
    )
    return bytes(buf), manifest


def apply_revert(patched_bytes: bytes, manifest: RevertManifest) -> bytes:
    """Invert Phase A slices, header shifts, and byte patches to recover exact stock bytes."""
    buf = bytearray(patched_bytes)
    for slc in sorted(manifest.inserted_slices, key=lambda x: int(x["offset"]), reverse=True):
        off = int(slc["offset"])
        length = int(slc["length"])
        del buf[off : off + length]
    for edit in reversed(manifest.pre_shift_header_edits):
        off = int(edit["stock_offset"])
        orig = bytes.fromhex(edit["original_hex"])
        buf[off : off + len(orig)] = orig
    for patch in reversed(manifest.byte_patches):
        off = int(patch["stock_offset"])
        orig = bytes.fromhex(patch["original_hex"])
        buf[off : off + len(orig)] = orig
    return bytes(buf)
