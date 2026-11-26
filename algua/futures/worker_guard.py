"""Linux container entrypoint. Install an inherited syscall filter before loading worker code."""

import ctypes
import errno
import os
import sys


def main() -> None:
    lib = ctypes.CDLL("libseccomp.so.2")
    pointer = ctypes.c_void_p
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = pointer
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_rule_add.argtypes = [pointer, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_load.argtypes = [pointer]
    lib.seccomp_release.argtypes = [pointer]
    context = lib.seccomp_init(0x7FFF0000)  # SCMP_ACT_ALLOW; Docker's base filter still applies.
    if not context:
        raise RuntimeError("cannot initialize worker filter")
    try:
        for name in (b"socket", b"socketpair", b"io_uring_setup"):
            number = lib.seccomp_syscall_resolve_name(name)
            if number < 0 or lib.seccomp_rule_add(context, 0x00050000 | errno.EPERM, number, 0):
                raise RuntimeError("cannot configure worker filter")
        if lib.seccomp_load(context):
            raise RuntimeError("cannot install worker filter")
    finally:
        lib.seccomp_release(context)
    os.execv(sys.executable, [sys.executable, "-IB", "/worker.py"])


if __name__ == "__main__":
    main()
