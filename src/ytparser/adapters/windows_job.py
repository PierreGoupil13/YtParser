"""Garder les descendants audio dans un Job Object Windows privé."""

from ctypes import (
    Structure,
    WinDLL,
    WinError,
    byref,
    c_size_t,
    c_ulonglong,
    get_last_error,
    sizeof,
)
from ctypes.wintypes import BOOL, DWORD, HANDLE
from types import TracebackType

_kernel = WinDLL("kernel32", use_last_error=True)

_kernel.CreateJobObjectW.argtypes = (HANDLE, HANDLE)
_kernel.CreateJobObjectW.restype = HANDLE
_kernel.OpenProcess.argtypes = (DWORD, BOOL, DWORD)
_kernel.OpenProcess.restype = HANDLE
_kernel.AssignProcessToJobObject.argtypes = (HANDLE, HANDLE)
_kernel.AssignProcessToJobObject.restype = BOOL
_kernel.TerminateJobObject.argtypes = (HANDLE, DWORD)
_kernel.TerminateJobObject.restype = BOOL
_kernel.SetInformationJobObject.argtypes = (HANDLE, DWORD, HANDLE, DWORD)
_kernel.SetInformationJobObject.restype = BOOL
_kernel.CloseHandle.argtypes = (HANDLE,)
_kernel.CloseHandle.restype = BOOL

_PROCESS_SET_QUOTA = 0x0100
_PROCESS_TERMINATE = 0x0001
_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000


class _BasicLimit(Structure):
    _fields_ = [
        ("per_process_time", c_ulonglong),
        ("per_job_time", c_ulonglong),
        ("limit_flags", DWORD),
        ("minimum_working_set", c_size_t),
        ("maximum_working_set", c_size_t),
        ("active_process_limit", DWORD),
        ("affinity", c_size_t),
        ("priority_class", DWORD),
        ("scheduling_class", DWORD),
    ]


class _ExtendedLimit(Structure):
    _fields_ = [
        ("basic", _BasicLimit),
        ("io_counters", c_ulonglong * 6),
        ("memory_limits", c_size_t * 4),
    ]


class WindowsJob:
    def __init__(self, pid: int) -> None:
        job = _kernel.CreateJobObjectW(None, None)
        if not job:
            raise WinError(get_last_error())
        try:
            limits = _ExtendedLimit()
            limits.basic.limit_flags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not _kernel.SetInformationJobObject(
                job, _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, byref(limits), sizeof(limits)
            ):
                raise WinError(get_last_error())
            process = _kernel.OpenProcess(_PROCESS_SET_QUOTA | _PROCESS_TERMINATE, False, pid)
            if not process:
                raise WinError(get_last_error())
            try:
                if not _kernel.AssignProcessToJobObject(job, process):
                    raise WinError(get_last_error())
            finally:
                _kernel.CloseHandle(process)
        except OSError:
            _kernel.CloseHandle(job)
            raise
        self._job = job

    def terminate(self) -> None:
        if not _kernel.TerminateJobObject(self._job, 1):
            raise WinError(get_last_error())

    def __enter__(self) -> "WindowsJob":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        _kernel.CloseHandle(self._job)
