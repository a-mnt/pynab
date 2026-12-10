"""
Clear the "executable stack" flag of a shared library (like
"patchelf --clear-execstack" or "execstack -c").

libvosk.so (Vosk wheels) asks for an executable stack, which glibc 2.41+
(Raspberry Pi OS Trixie) refuses when loading it: "cannot enable executable
stack as shared object requires: Invalid argument". Vosk does not need it.

usage: python3 clear-execstack.py LIBRARY...
"""

import struct
import sys

PT_GNU_STACK = 0x6474E551
PF_X = 0x1


def clear_execstack(path):
    with open(path, "r+b") as f:
        ident = f.read(16)
        if ident[:4] != b"\x7fELF":
            raise ValueError(f"{path}: not an ELF file")
        is64 = ident[4] == 2
        endian = "<" if ident[5] == 1 else ">"
        if is64:
            f.seek(0x20)
            (phoff,) = struct.unpack(endian + "Q", f.read(8))
            f.seek(0x36)
        else:
            f.seek(0x1C)
            (phoff,) = struct.unpack(endian + "I", f.read(4))
            f.seek(0x2A)
        phentsize, phnum = struct.unpack(endian + "HH", f.read(4))
        # p_flags: offset 4 (64-bit), offset 24 (32-bit)
        flags_offset = 4 if is64 else 24
        for i in range(phnum):
            entry = phoff + i * phentsize
            f.seek(entry)
            (p_type,) = struct.unpack(endian + "I", f.read(4))
            if p_type != PT_GNU_STACK:
                continue
            f.seek(entry + flags_offset)
            (p_flags,) = struct.unpack(endian + "I", f.read(4))
            if p_flags & PF_X:
                f.seek(entry + flags_offset)
                f.write(struct.pack(endian + "I", p_flags & ~PF_X))
                return True
            return False
    return False


if __name__ == "__main__":
    for library in sys.argv[1:]:
        if clear_execstack(library):
            print(f"Executable stack cleared: {library}")
