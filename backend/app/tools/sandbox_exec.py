"""Run a shell command confined by Landlock and seccomp (Linux, unprivileged).

Usage: python -I sandbox_exec.py <workspace> <tmpdir> <allow_network 0|1> <command>

Standalone on purpose (stdlib only): it restricts itself, then execs bash.
- Filesystem: read/execute system directories, read/write the workspace and a
  private temporary directory. Nothing else (no home directory).
- Network: no socket can be created, unless allow_network=1. Unix sockets
  (Docker, D-Bus...) are always refused.

Any failure to set up the confinement aborts: the command is never run bare.
"""

import ctypes
import os
import platform
import struct
import sys

SYSTEM_DIRS = ("/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/etc", "/proc")
DEVICES = ("/dev/null", "/dev/zero", "/dev/random", "/dev/urandom")

# Landlock (same syscall numbers on every architecture)
SYS_CREATE_RULESET, SYS_ADD_RULE, SYS_RESTRICT_SELF = 444, 445, 446
EXECUTE, WRITE_FILE, READ_FILE, READ_DIR = 1 << 0, 1 << 1, 1 << 2, 1 << 3
TRUNCATE, IOCTL_DEV = 1 << 14, 1 << 15
READ_ONLY = EXECUTE | READ_FILE | READ_DIR

# seccomp: (AUDIT_ARCH, socket syscall number)
ARCHITECTURES = {"x86_64": (0xC000003E, 41), "aarch64": (0xC00000B7, 198)}
SYS_IO_URING_SETUP = 425  # io_uring could create sockets behind the filter
AF_UNIX = 1

libc = ctypes.CDLL(None, use_errno=True)


def check(result: int, what: str) -> int:
    if result < 0:
        errno = ctypes.get_errno()
        raise OSError(errno, f"{what}: {os.strerror(errno)}")
    return result


def restrict_filesystem(workspace: str, tmpdir: str) -> None:
    abi = check(libc.syscall(SYS_CREATE_RULESET, None, 0, 1), "landlock unavailable")
    # Access rights known by this kernel
    handled = (1 << 13) - 1  # ABI 1
    if abi >= 2:
        handled |= 1 << 13  # REFER
    if abi >= 3:
        handled |= TRUNCATE
    if abi >= 5:
        handled |= IOCTL_DEV
    # ruleset attr: fs, net, scoped (abstract unix sockets and signals)
    attr = struct.pack("QQQ", handled, 0, 3 if abi >= 6 else 0)
    size = 24 if abi >= 6 else 8
    ruleset = check(libc.syscall(SYS_CREATE_RULESET, attr, size, 0), "create ruleset")

    def allow(path: str, access: int) -> None:
        try:
            fd = os.open(path, os.O_PATH)
        except FileNotFoundError:
            return
        rule = struct.pack("=Qi", access & handled, fd)
        check(libc.syscall(SYS_ADD_RULE, ruleset, 1, rule, 0), f"allow {path}")
        os.close(fd)

    for path in SYSTEM_DIRS:
        allow(path, READ_ONLY)
    for path in DEVICES:
        allow(path, READ_FILE | WRITE_FILE)
    allow(workspace, handled)
    allow(tmpdir, handled)

    check(libc.syscall(SYS_RESTRICT_SELF, ruleset, 0), "restrict self")
    os.close(ruleset)


def restrict_sockets(allow_network: bool) -> None:
    machine = platform.machine()
    if machine not in ARCHITECTURES:
        raise OSError(f"unsupported architecture: {machine}")
    arch, sys_socket = ARCHITECTURES[machine]

    def insn(code: int, k: int, jt: int = 0, jf: int = 0) -> bytes:
        return struct.pack("HBBI", code, jt, jf, k)

    load, jeq, jge, ret = 0x20, 0x15, 0x35, 0x06
    allow, deny = 0x7FFF0000, 0x00050000 | 13  # EACCES
    program = [
        insn(load, 4),  # arch
        insn(jeq, arch, jt=1),
        insn(ret, deny),
        insn(load, 0),  # syscall number
        insn(jge, 0x40000000, jf=1),  # x32 ABI
        insn(ret, deny),
        insn(jeq, SYS_IO_URING_SETUP, jf=1),
        insn(ret, deny),
    ]
    if allow_network:
        program += [
            insn(jeq, sys_socket, jf=3),
            insn(load, 16),  # first argument: domain
            insn(jeq, AF_UNIX, jf=1),
            insn(ret, deny),
        ]
    else:
        program += [insn(jeq, sys_socket, jf=1), insn(ret, deny)]
    program.append(insn(ret, allow))

    buffer = ctypes.create_string_buffer(b"".join(program))

    class Program(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]

    fprog = Program(len(program), ctypes.cast(buffer, ctypes.c_void_p))
    PR_SET_SECCOMP, SECCOMP_MODE_FILTER = 22, 2
    check(libc.prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, ctypes.byref(fprog), 0, 0), "seccomp")


def main() -> None:
    workspace, tmpdir, allow_network, command = sys.argv[1:5]
    try:
        PR_SET_NO_NEW_PRIVS = 38
        check(libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0), "no_new_privs")
        restrict_filesystem(workspace, tmpdir)
        restrict_sockets(allow_network == "1")
    except OSError as e:
        print(f"Sandbox unavailable, command not run: {e}", file=sys.stderr)
        sys.exit(126)
    os.chdir(workspace)
    os.execv("/bin/bash", ["bash", "-c", command])


if __name__ == "__main__":
    main()
