"""Limits for the browser worker on Windows, where there are no process groups and rlimits: a job object.

Everything the worker starts belongs to the job. When this program ends in any way, or closes the job, Windows ends all of it.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

KILL_ON_CLOSE, JOB_MEMORY, NO_CORE_DIALOG = 0x2000, 0x200, 0x400
EXTENDED_LIMITS = 9
ACCESS = 0x0100 | 0x0001  # set quota, terminate


class _Basic(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER), ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER), ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]


class _Io(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ulonglong) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount", "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class _Extended(ctypes.Structure):
    _fields_ = [("Basic", _Basic), ("Io", _Io), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


class _Memory(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD), *[(n, ctypes.c_ulonglong) for n in ("total", "free", "page", "page_free", "virtual", "virtual_free", "extended")]]


def _kernel():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = k.OpenProcess.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
    k.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    return k


class Job:
    def __init__(self, pid: int, memory_mb: int = 0):
        self.k = _kernel()
        self.handle = self.k.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        info = _Extended()
        info.Basic.LimitFlags = KILL_ON_CLOSE | NO_CORE_DIALOG | (JOB_MEMORY if memory_mb > 0 else 0)
        info.JobMemoryLimit = memory_mb * 1024 * 1024
        process = self.k.OpenProcess(ACCESS, False, pid)
        ok = process and self.k.SetInformationJobObject(self.handle, EXTENDED_LIMITS, ctypes.byref(info), ctypes.sizeof(info)) \
            and self.k.AssignProcessToJobObject(self.handle, process)
        error = ctypes.get_last_error()
        if process:
            self.k.CloseHandle(process)
        if not ok:
            self.close()
            raise ctypes.WinError(error)

    def peak_mb(self) -> int:
        info = _Extended()
        self.k.QueryInformationJobObject(self.handle, EXTENDED_LIMITS, ctypes.byref(info), ctypes.sizeof(info), None)
        return info.PeakJobMemoryUsed // (1024 * 1024)

    def close(self) -> None:
        if self.handle:
            self.k.CloseHandle(self.handle)
            self.handle = None


def memory() -> tuple[int, int]:
    """(total, available) in MB."""
    m = _Memory()
    m.length = ctypes.sizeof(m)
    ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(m))
    return m.total // 1024 ** 2, m.free // 1024 ** 2
