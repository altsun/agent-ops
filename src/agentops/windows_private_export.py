"""Local NTFS-only JSONL publisher. No configuration, network or ACL repair.

The Win32 backend is deliberately conservative; an unfamiliar ACE/path fails closed.
"""
from __future__ import annotations

import ctypes as c
import ntpath
import os
import re
import sys
from ctypes import wintypes as w
from pathlib import PureWindowsPath
from typing import Any
from uuid import uuid4

SYSTEM = "S-1-5-18"
ADMIN = "S-1-5-32-544"
INSTALLER = "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"
FULL = 0x1F01FF
# DELETE, WRITE_DAC, WRITE_OWNER, DELETE_CHILD, WRITE_EA, WRITE_ATTRIBUTES,
# GENERIC_WRITE, GENERIC_ALL, MAXIMUM_ALLOWED. Ancestors may be traversable.
DANGEROUS = 0x520D0150
REPARSE = 0x400
DIRECTORY = 0x10
PROTECTED = 0x1000
INHERIT_ONLY = 0x08
INHERITED = 0x10


def require_file_form(value: str) -> None:
    raw = value.replace("\\", "/")
    if not raw or raw == "." or raw.endswith(("/", "/.")):
        raise ValueError("windows_export_ambiguous_path")


def check_path(value: str) -> PureWindowsPath:
    """Accept only ordinary drive-absolute paths, not devices, ADS or UNC."""
    require_file_form(value)
    p = PureWindowsPath(value)
    if not re.fullmatch(r"[A-Za-z]:", p.drive) or p.root != "\\" or len(p.parts) < 2:
        raise ValueError("windows_export_requires_local_drive_path")
    for part in p.parts[1:]:
        if (part in (".", "..") or part[-1] in " ." or
                any(ord(ch) < 32 or ch in '<>:"/\\|?*' for ch in part) or
                re.fullmatch(r"(?i:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[0-9¹²³]|LPT[0-9¹²³])",
                             part.split(".")[0].rstrip(" "))):
            raise ValueError("windows_export_ambiguous_path")
    return p


def directory_policy(owner: str, aces: list[tuple[int, int, int, str]],
                     user: str, leaf: bool) -> bool:
    trusted = {user, SYSTEM, ADMIN, INSTALLER}
    if owner not in trusted:
        return False
    for kind, flags, mask, sid in aces:
        if kind not in (0, 1):  # deny/allow object, callback, and unknown ACEs are unsupported
            return False
        if flags & INHERIT_ONLY:
            continue
        if kind == 0 and sid not in trusted and (mask if leaf else mask & DANGEROUS):
            return False
    return True


def file_policy(owner: str, control: int, aces: list[tuple[int, int, int, str]],
                user: str) -> bool:
    return (owner == user and bool(control & PROTECTED) and
            aces == [(0, 0, FULL, user)])


class SecurityAttributes(c.Structure):
    _fields_ = [("length", w.DWORD), ("descriptor", c.c_void_p), ("inherit", w.BOOL)]


class FileInfo(c.Structure):
    _fields_ = [("attributes", w.DWORD), ("created", w.FILETIME), ("accessed", w.FILETIME),
                ("written", w.FILETIME), ("volume", w.DWORD), ("size_hi", w.DWORD),
                ("size_lo", w.DWORD), ("links", w.DWORD), ("index_hi", w.DWORD),
                ("index_lo", w.DWORD)]


class Acl(c.Structure):
    _fields_ = [("revision", c.c_ubyte), ("reserved", c.c_ubyte), ("size", w.WORD),
                ("count", w.WORD), ("reserved2", w.WORD)]


class Ace(c.Structure):
    _fields_ = [("kind", c.c_ubyte), ("flags", c.c_ubyte), ("size", w.WORD),
                ("mask", w.DWORD)]


class Rename(c.Structure):
    _fields_ = [("flags", w.DWORD), ("root", w.HANDLE), ("length", w.DWORD),
                ("name", c.c_uint16 * 1)]


class Win32:
    def __init__(self) -> None:
        if os.name != "nt":
            raise OSError("windows_export_requires_windows")
        k = getattr(c, "WinDLL")("kernel32", use_last_error=True)  # noqa: B009
        a = getattr(c, "WinDLL")("advapi32", use_last_error=True)  # noqa: B009
        p = c.c_void_p
        pp = c.POINTER(p)
        d = w.DWORD
        pd = c.POINTER(d)
        b = w.BOOL
        s = w.LPCWSTR
        h = w.HANDLE
        self.close = self.bind(k, "CloseHandle", b, h)
        self.free = self.bind(k, "LocalFree", p, p)
        self.process = self.bind(k, "GetCurrentProcess", h)
        self.open_token = self.bind(a, "OpenProcessToken", b, h, d, pp)
        self.token_info = self.bind(a, "GetTokenInformation", b, h, d, p, d, pd)
        self.sid_string = self.bind(a, "ConvertSidToStringSidW", b, p, pp)
        self.sid_length = self.bind(a, "GetLengthSid", d, p)
        self.sid_valid = self.bind(a, "IsValidSid", b, p)
        self.security = self.bind(a, "GetSecurityInfo", d, h, d, d, pp, p, pp, p, pp)
        self.control = self.bind(a, "GetSecurityDescriptorControl", b, p,
                                 c.POINTER(w.WORD), pd)
        self.ace = self.bind(a, "GetAce", b, p, d, pp)
        self.sddl = self.bind(a, "ConvertStringSecurityDescriptorToSecurityDescriptorW",
                              b, s, d, pp, pd)
        self.create = self.bind(k, "CreateFileW", h, s, d, d, p, d, d, h)
        self.info = self.bind(k, "GetFileInformationByHandle", b, h, c.POINTER(FileInfo))
        self.set_info = self.bind(k, "SetFileInformationByHandle", b, h, c.c_int, p, d)
        self.write = self.bind(k, "WriteFile", b, h, p, d, pd, p)
        self.flush = self.bind(k, "FlushFileBuffers", b, h)
        self.dos_device = self.bind(k, "QueryDosDeviceW", d, s, w.LPWSTR, d)
        self.drive_type = self.bind(k, "GetDriveTypeW", d, s)
        self.volume = self.bind(k, "GetVolumeInformationW", b, s, w.LPWSTR, d, pd,
                                pd, pd, w.LPWSTR, d)

    @staticmethod
    def bind(lib: Any, name: str, result: Any, *args: Any) -> Any:
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = result, args
        return fn

    @staticmethod
    def require(ok: object) -> None:
        if not ok:
            raise getattr(c, "WinError")(getattr(c, "get_last_error")())  # noqa: B009

    def sid(self, ptr: Any) -> str:
        self.require(ptr and self.sid_valid(ptr))
        value = c.c_void_p()
        self.require(self.sid_string(ptr, c.byref(value)))
        try:
            if value.value is None:
                raise OSError("windows_export_missing_sid")
            return c.wstring_at(value.value)
        finally:
            self.free(value)

    def user(self) -> str:
        token = c.c_void_p()
        self.require(self.open_token(self.process(), 8, c.byref(token)))
        try:
            size = w.DWORD()
            self.token_info(token, 1, None, 0, c.byref(size))
            if not size.value or size.value > 65536:
                raise OSError("windows_export_token_size")
            buf = c.create_string_buffer(size.value)
            self.require(self.token_info(token, 1, buf, size, c.byref(size)))
            return self.sid(c.c_void_p.from_buffer(buf).value)
        finally:
            self.close(token)

    def acl(self, handle: int) -> tuple[str, int, list[tuple[int, int, int, str]]]:
        owner, dacl, sd = c.c_void_p(), c.c_void_p(), c.c_void_p()
        error = self.security(handle, 1, 5, c.byref(owner), None,
                              c.byref(dacl), None, c.byref(sd))
        if error:
            raise getattr(c, "WinError")(error)  # noqa: B009
        try:
            if not owner.value or not dacl.value:
                raise OSError("windows_export_missing_owner_or_dacl")
            control, revision = w.WORD(), w.DWORD()
            self.require(self.control(sd, c.byref(control), c.byref(revision)))
            acl = Acl.from_address(dacl.value)
            aces: list[tuple[int, int, int, str]] = []
            for i in range(acl.count):
                ptr = c.c_void_p()
                self.require(self.ace(dacl, i, c.byref(ptr)))
                if ptr.value is None:
                    raise OSError("windows_export_missing_ace")
                header = Ace.from_address(ptr.value)
                if header.kind not in (0, 1) or header.size < 16:
                    raise OSError("windows_export_unsupported_ace")
                sid = ptr.value + c.sizeof(Ace)
                if not self.sid_valid(sid) or self.sid_length(sid) > header.size - c.sizeof(Ace):
                    raise OSError("windows_export_invalid_sid")
                aces.append((header.kind, header.flags, header.mask, self.sid(sid)))
            return self.sid(owner), control.value, aces
        finally:
            self.free(sd)

    def local_ntfs(self, path: PureWindowsPath) -> None:
        device = c.create_unicode_buffer(32768)
        self.require(self.dos_device(path.drive, device, len(device)))
        if not re.fullmatch(r"\\Device\\HarddiskVolume[0-9]+", device.value, re.I):
            raise OSError("windows_export_not_direct_local_volume")
        fs = c.create_unicode_buffer(32)
        if self.drive_type(path.anchor) != 3:
            raise OSError("windows_export_not_fixed_drive")
        self.require(self.volume(path.anchor, None, 0, None, None, None, fs, len(fs)))
        if fs.value.upper() != "NTFS":
            raise OSError("windows_export_requires_ntfs")

    def open(self, path: PureWindowsPath, access: int, share: int, security: Any,
             disposition: int, flags: int) -> int:
        handle = self.create(str(path), access, share, security, disposition, flags, None)
        if handle is None or handle == c.c_void_p(-1).value:
            raise getattr(c, "WinError")(getattr(c, "get_last_error")())  # noqa: B009
        return int(handle)

    def information(self, handle: int) -> FileInfo:
        info = FileInfo()
        self.require(self.info(handle, c.byref(info)))
        return info


def stage_path(output: PureWindowsPath) -> PureWindowsPath:
    token = uuid4().hex
    candidate = output.with_name(f".agentops-{token}.tmp")
    if candidate == output:
        return output.with_name(f".agentops-alternate-{token}.tmp")
    return candidate


def require_absent(output: PureWindowsPath) -> None:
    try:
        os.lstat(output)
    except FileNotFoundError:
        return
    raise FileExistsError("export_output_exists")


class WindowsPrivateExport:
    """Own the staging handle from CREATE_NEW through exclusive rename/cleanup."""
    def __init__(self, output: os.PathLike[str] | str) -> None:
        raw = os.fspath(output)
        require_file_form(raw)
        original = PureWindowsPath(raw)
        if ".." in original.parts or (original.drive and not original.is_absolute()):
            raise ValueError("windows_export_ambiguous_path")
        if original.is_absolute():
            check_path(str(original))
        elif original.root:
            raise ValueError("windows_export_ambiguous_path")
        else:
            check_path(str(PureWindowsPath("C:/") / original))
        self.path = check_path(ntpath.abspath(os.fspath(output)))
        self.win = Win32()
        self.user = self.win.user()
        self.dirs: list[int] = []
        self.handle: int | None = None
        self.published = False

    def __enter__(self) -> WindowsPrivateExport:
        try:
            self.win.local_ntfs(self.path)
            # Pin every directory without FILE_SHARE_DELETE; inspect the handle,
            # not a subsequent name lookup. Reject untrusted directory writers.
            parents = list(reversed(self.path.parents))
            for i, parent in enumerate(parents):
                handle = self.win.open(parent, 0x200A0, 3, None, 3, 0x02200000)
                self.dirs.append(handle)
                info = self.win.information(handle)
                owner, _, aces = self.win.acl(handle)
                if (info.attributes & REPARSE or not info.attributes & DIRECTORY or
                        not directory_policy(owner, aces, self.user, i == len(parents) - 1)):
                    raise OSError("windows_export_unsafe_directory")
            # Fast rejection only: publish still uses the non-replacing rename.
            require_absent(self.path)
            descriptor = c.c_void_p()
            self.win.require(self.win.sddl(f"O:{self.user}D:P(A;;FA;;;{self.user})", 1,
                                          c.byref(descriptor), None))
            try:
                sa = SecurityAttributes(c.sizeof(SecurityAttributes), descriptor, False)
                name = stage_path(self.path)
                self.handle = self.win.open(name, 0x40030080, 0, c.byref(sa), 1, 0x00200080)
            finally:
                self.win.free(descriptor)
            self.check_file()
            return self
        except BaseException:
            self.close()
            raise

    def check_file(self) -> None:
        if self.handle is None:
            raise OSError("windows_export_no_handle")
        info = self.win.information(self.handle)
        owner, control, aces = self.win.acl(self.handle)
        if (info.attributes & (REPARSE | DIRECTORY) or info.links != 1 or
                not file_policy(owner, control, aces, self.user)):
            raise OSError("windows_export_unsafe_staging_file")

    def write(self, data: bytes) -> int:
        if self.handle is None or self.published:
            raise OSError("windows_export_not_writable")
        total = 0
        while total < len(data):
            chunk = data[total:total + 1024 * 1024]
            written = w.DWORD()
            self.win.require(self.win.write(self.handle, c.c_char_p(chunk), len(chunk),
                                           c.byref(written), None))
            if not 0 < written.value <= len(chunk):
                raise OSError("windows_export_short_write")
            total += written.value
        return total

    def publish(self) -> None:
        if self.handle is None or self.published:
            raise OSError("windows_export_not_publishable")
        self.check_file()
        self.win.require(self.win.flush(self.handle))
        # FileRenameInfo: replace=false, same directory, no pathname unlink/link.
        name = self.path.name.encode("utf-16-le")
        size = max(c.sizeof(Rename), Rename.name.offset + len(name) + 2)
        buffer = c.create_string_buffer(size)
        rename = Rename.from_buffer(buffer)
        rename.flags, rename.root, rename.length = 0, self.dirs[-1], len(name)
        c.memmove(c.addressof(buffer) + Rename.name.offset, name, len(name))
        self.win.require(self.win.set_info(self.handle, 3, buffer, size))
        self.published = True

    def close(self) -> None:
        try:
            if self.handle is not None:
                try:
                    if not self.published:
                        delete = c.c_ubyte(1)
                        self.win.require(self.win.set_info(self.handle, 4, c.byref(delete), 1))
                finally:
                    self.win.close(self.handle)
                    self.handle = None
        finally:
            for handle in reversed(self.dirs):
                self.win.close(handle)
            self.dirs.clear()

    def __exit__(self, *_exc: object) -> None:
        self.close()


def main() -> int:
    """Pipe protocol: D+JSONL record, C newline + EOF explicitly commits."""
    if len(sys.argv) != 2 or os.name != "nt":
        return 1
    try:
        with WindowsPrivateExport(sys.argv[1]) as stage:
            print("READY", flush=True)
            committed = False
            for packet in sys.stdin.buffer:
                if committed:
                    raise ValueError("windows_export_trailing_packet")
                if packet == b"C\n":
                    committed = True
                elif packet.startswith(b"D") and packet.endswith(b"\n"):
                    stage.write(packet[1:])
                else:
                    raise ValueError("windows_export_invalid_packet")
            if not committed:
                raise ValueError("windows_export_aborted")
            stage.publish()
        print("OK", flush=True)
        return 0
    except Exception:
        # No paths, SQL, event bodies, credentials, or user SID in diagnostics.
        print("Windows private export refused or failed", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
