"""Windows x64 launch primitives for local D-15 workers and confinement checks."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager, ExitStack
import msvcrt
import os
from pathlib import Path
import re
import subprocess
import uuid


def api(library, name, result, *arguments):
    fn = getattr(library, name)
    fn.restype = result
    fn.argtypes = arguments
    return fn


kernel = c.WinDLL("kernel32", use_last_error=True)
userenv = c.WinDLL("userenv", use_last_error=True)
advapi = c.WinDLL("advapi32", use_last_error=True)
ptr, size, dword, handle = c.c_void_p, c.c_size_t, w.DWORD, w.HANDLE
create_profile = api(userenv, "CreateAppContainerProfile", c.c_long,
                     w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, ptr, dword, c.POINTER(ptr))
delete_profile = api(userenv, "DeleteAppContainerProfile", c.c_long, w.LPCWSTR)
sid_string = api(advapi, "ConvertSidToStringSidW", w.BOOL, ptr, c.POINTER(w.LPWSTR))
free_sid = api(advapi, "FreeSid", ptr, ptr)
local_free = api(kernel, "LocalFree", ptr, ptr)
init_attrs = api(kernel, "InitializeProcThreadAttributeList", w.BOOL, ptr, dword, dword, c.POINTER(size))
set_attr = api(kernel, "UpdateProcThreadAttribute", w.BOOL, ptr, dword, size, ptr, size, ptr, ptr)
free_attrs = api(kernel, "DeleteProcThreadAttributeList", None, ptr)
create_job = api(kernel, "CreateJobObjectW", handle, ptr, w.LPCWSTR)
set_limits = api(kernel, "SetInformationJobObject", w.BOOL, handle, c.c_int, ptr, dword)
close = api(kernel, "CloseHandle", w.BOOL, handle)
wait = api(kernel, "WaitForSingleObject", dword, handle, dword)
terminate = api(kernel, "TerminateJobObject", w.BOOL, handle, w.UINT)
exit_code = api(kernel, "GetExitCodeProcess", w.BOOL, handle, c.POINTER(dword))
peek_pipe = api(kernel, "PeekNamedPipe", w.BOOL, handle, ptr, dword, ptr, c.POINTER(dword), ptr)
times = api(kernel, "GetProcessTimes", w.BOOL, handle, *([c.POINTER(w.FILETIME)] * 4))
resume = api(kernel, "ResumeThread", dword, handle)
open_token = api(advapi, "OpenProcessToken", w.BOOL, handle, dword, c.POINTER(handle))
token_info = api(advapi, "GetTokenInformation", w.BOOL, handle, c.c_int, ptr, dword, c.POINTER(dword))
equal_sid = api(advapi, "EqualSid", w.BOOL, ptr, ptr)
heap = api(kernel, "GetProcessHeap", handle)
heap_free = api(kernel, "HeapFree", w.BOOL, handle, dword, ptr)


class SidAttributes(c.Structure):
    _fields_ = [("sid", ptr), ("attributes", dword)]


loopback_config = api(c.WinDLL("firewallapi"), "NetworkIsolationGetAppContainerConfig", dword,
                      c.POINTER(dword), c.POINTER(c.POINTER(SidAttributes)))


def verify_loopback_policy(package_sid):
    count = dword()
    entries = c.POINTER(SidAttributes)()
    error = loopback_config(c.byref(count), c.byref(entries))
    if error:
        raise OSError(error, "NetworkIsolationGetAppContainerConfig")
    try:
        if any(equal_sid(entries[i].sid, package_sid) for i in range(count.value)):
            raise RuntimeError("Probe profile has a loopback exemption")
    finally:
        for i in range(count.value):
            heap_free(heap(), 0, entries[i].sid)
        if entries:
            heap_free(heap(), 0, entries)


def checked(ok, operation):
    if not ok:
        raise OSError(c.get_last_error(), operation)


@contextmanager
def profile():
    name = "legasee.probe." + uuid.uuid4().hex
    sid = ptr()
    result = create_profile(name, name, "Synthetic validation probe", None, 0, c.byref(sid))
    if result != 0:
        raise OSError(result, "CreateAppContainerProfile")
    try:
        string = w.LPWSTR()
        checked(sid_string(sid, c.byref(string)), "ConvertSidToStringSid")
        try:
            yield name, sid, string.value
        finally:
            local_free(string)
    finally:
        free_sid(sid)
        result = delete_profile(name)
        if result != 0:
            raise OSError(result, "DeleteAppContainerProfile")


class BasicLimits(c.Structure):
    _fields_ = [("process_cpu", c.c_longlong), ("job_cpu", c.c_longlong), ("flags", dword),
                ("min_ws", size), ("max_ws", size), ("process_count", dword), ("affinity", size),
                ("priority", dword), ("scheduling", dword)]


class ExtendedLimits(c.Structure):
    _fields_ = [("basic", BasicLimits), ("io_counters", c.c_uint64 * 6),
                ("process_memory", size), ("job_memory", size), ("peak_process", size), ("peak_job", size)]


class Capabilities(c.Structure):
    _fields_ = [("sid", ptr), ("capabilities", ptr), ("count", dword), ("reserved", dword)]


class StartupInfoEx(c.Structure):
    _fields_ = [("cb", dword), ("reserved", ptr), ("desktop", ptr), ("title", ptr),
                ("position_size", dword * 7), ("flags", dword), ("show", w.WORD), ("reserved_size", w.WORD),
                ("reserved_bytes", ptr), ("stdin", handle), ("stdout", handle), ("stderr", handle),
                ("attributes", ptr)]


class ProcessInfo(c.Structure):
    _fields_ = [("process", handle), ("thread", handle), ("pid", dword), ("tid", dword)]


create_process = api(kernel, "CreateProcessW", w.BOOL, w.LPCWSTR, w.LPWSTR, ptr, ptr, w.BOOL,
                     dword, ptr, w.LPCWSTR, c.POINTER(StartupInfoEx), c.POINTER(ProcessInfo))


def verify_token(process, package_sid):
    token = handle()
    checked(open_token(process, 8, c.byref(token)), "OpenProcessToken")
    try:
        used = dword()
        is_container = dword()
        checked(token_info(token, 29, c.byref(is_container), 4, c.byref(used)), "TokenIsAppContainer")
        if is_container.value != 1:
            raise RuntimeError("Missing container token")
        buf = c.create_string_buffer(1024)
        checked(token_info(token, 31, buf, len(buf), c.byref(used)), "TokenAppContainerSid")
        if not equal_sid(ptr.from_buffer(buf), package_sid):
            raise RuntimeError("Wrong container identity")
        groups = c.create_string_buffer(1024)
        checked(token_info(token, 30, groups, len(groups), c.byref(used)), "TokenCapabilities")
        count = dword.from_buffer(groups).value
        if count:
            raise RuntimeError(f"Unexpected token capabilities (count {count}, size {used.value})")
        label = c.create_string_buffer(256)
        checked(token_info(token, 25, label, len(label), c.byref(used)), "TokenIntegrityLevel")
        label_text = w.LPWSTR()
        checked(sid_string(ptr.from_buffer(label), c.byref(label_text)), "Integrity SID")
        try:
            if label_text.value not in ("S-1-16-0", "S-1-16-4096"):
                raise RuntimeError("Worker integrity level exceeds Low")
        finally:
            local_free(label_text)
    finally:
        close(token)


def seal_profile(profile_dir):
    packages = (Path(os.environ["LOCALAPPDATA"])/"Packages").resolve(strict=True)
    if (profile_dir.resolve(strict=True) != profile_dir or profile_dir.parent != packages
            or not re.fullmatch(r"legasee\.probe\.[0-9a-f]{32}", profile_dir.name)):
        raise RuntimeError("Unexpected job profile")
    def inspection_failed(error):
        raise error
    for parent, directories, files in os.walk(profile_dir, onerror=inspection_failed):
        for child in directories+files:
            if (Path(parent)/child).lstat().st_file_attributes & 0x400:
                raise RuntimeError("Unexpected reparse point in job profile")
    # Windows initializes AC storage during CreateProcess. Apply no-write-up
    # after that initialization, before the Low-integrity worker can run.
    acl = Path(os.environ["SystemRoot"])/"System32/icacls.exe"
    subprocess.run([acl, profile_dir, "/setintegritylevel", "(OI)(CI)M", "/T", "/L"],
                   check=True, capture_output=True, timeout=20)


def run_probe(executable, arguments, sid, profile_dir, timeout_ms, *, std_handles=None, memory_mib=96, cpu_seconds=2, cwd=None):
    """Run a trusted executable in the supplied AppContainer with an allowlisted environment.

    Return its exit code, None for a wall timeout, or 'cpu_limit' for a measured quota kill.
    """
    if c.sizeof(ptr) != 8 or c.sizeof(StartupInfoEx) != 112 or c.sizeof(ExtendedLimits) != 144:
        raise RuntimeError("Unsupported Windows ABI")
    with ExitStack() as cleanup:
        job = create_job(None, None)
        checked(job, "CreateJobObject")
        cleanup.callback(close, job)
        limits = ExtendedLimits()
        # Job-wide user time, active process count, job commit, kill on last handle close.
        limits.basic.flags = 0x4 | 0x8 | 0x200 | 0x2000
        limits.basic.job_cpu = cpu_seconds * 10_000_000
        limits.basic.process_count = 1
        limits.job_memory = memory_mib * 1024 * 1024
        checked(set_limits(job, 9, c.byref(limits), c.sizeof(limits)), "SetInformationJobObject")

        needed = size()
        attribute_count = 4 if std_handles is not None else 3
        init_attrs(None, attribute_count, 0, c.byref(needed))
        if c.get_last_error() != 122 or not needed.value:
            raise RuntimeError("Cannot size process attributes")
        attrs = c.create_string_buffer(needed.value)
        checked(init_attrs(attrs, attribute_count, 0, c.byref(needed)), "InitializeProcThreadAttributeList")
        cleanup.callback(free_attrs, attrs)
        caps, opt_out, job_handle = Capabilities(sid, None, 0, 0), dword(1), handle(job)
        for attribute, value in ((0x20009, caps), (0x2000F, opt_out), (0x2000D, job_handle)):
            checked(set_attr(attrs, 0, attribute, c.byref(value), c.sizeof(value), None, None),
                    "UpdateProcThreadAttribute")

        startup = StartupInfoEx(cb=c.sizeof(StartupInfoEx), attributes=c.cast(attrs, ptr))
        if std_handles is not None:
            inherited = (handle * 3)(*std_handles)
            checked(set_attr(attrs, 0, 0x20002, c.byref(inherited), c.sizeof(inherited), None, None),
                    "UpdateProcThreadAttribute(handle list)")
            startup.flags = 0x100  # STARTF_USESTDHANDLES
            startup.stdin, startup.stdout, startup.stderr = std_handles
        child = ProcessInfo()
        cmd = c.create_unicode_buffer(subprocess.list2cmdline([str(executable), *arguments]))
        system_root = Path(os.environ["SystemRoot"])
        ac = profile_dir / "AC"
        paths = {"APPDATA": ac, "LOCALAPPDATA": ac, "SystemRoot": system_root,
                 "TEMP": ac/"Temp", "TMP": ac/"Temp", "USERPROFILE": profile_dir}
        env = c.create_unicode_buffer("".join(f"{key}={value}\0" for key, value in paths.items()))
        # LPAC, zero capabilities and job limits apply at creation.
        flags = 0x00080000 | 0x00000400 | 0x08000000 | 0x00000004
        checked(create_process(str(executable), cmd, None, None, std_handles is not None, flags, env,
                               str(cwd or executable.parent), c.byref(startup), c.byref(child)), "CreateProcess")
        cleanup.callback(close, child.process)
        cleanup.callback(close, child.thread)
        verify_token(child.process, sid)
        verify_loopback_policy(sid)
        seal_profile(profile_dir)
        if resume(child.thread) != 1:
            raise RuntimeError("Could not resume verified process")
        outcome = wait(child.process, timeout_ms)
        if outcome == 258:
            checked(terminate(job, 124), "TerminateJobObject")
            if wait(child.process, 5000) != 0:
                raise RuntimeError("Timed-out job did not stop")
            return None
        if outcome != 0:
            raise RuntimeError("Worker wait failed")
        result = dword()
        checked(exit_code(child.process, c.byref(result)), "GetExitCodeProcess")
        # Distinguish quota termination after the measured CPU budget from a
        # startup failure, memory denial or wall timeout.
        if result.value in (1816, 0xC0000044):
            stamps = [w.FILETIME() for _ in range(4)]
            checked(times(child.process, *(c.byref(value) for value in stamps)), "GetProcessTimes")
            user_ticks = (stamps[3].dwHighDateTime << 32) | stamps[3].dwLowDateTime
            if user_ticks < limits.basic.job_cpu:
                raise RuntimeError(f"Quota exit before CPU budget ({user_ticks} ticks)")
            return "cpu_limit"
        return result.value


def run_captured(executable, arguments, sid, profile_dir, timeout_ms, *, maximum, combined=False, **limits):
    """Wait for exit before reading a bounded record from the finite pipe."""
    with ExitStack() as cleanup:
        reader, writer = os.pipe()
        cleanup.callback(os.close, reader)
        cleanup.callback(os.close, writer)
        stdin = cleanup.enter_context(open(os.devnull, "rb", buffering=0))
        stderr = cleanup.enter_context(os.fdopen(os.dup(writer), "wb", buffering=0) if combined else open(os.devnull, "wb", buffering=0))
        std_handles = tuple(msvcrt.get_osfhandle(fd) for fd in (stdin.fileno(), writer, stderr.fileno()))
        for value in std_handles:
            os.set_handle_inheritable(value, True)
        result = run_probe(executable, arguments, sid, profile_dir, timeout_ms, std_handles=std_handles, **limits)
        if result not in (0, 1):
            return result, None
        # Wait for the process before reading. Excess output either exceeds the
        # exact record size or fills the finite kernel pipe and hits the deadline.
        available = dword()
        checked(peek_pipe(msvcrt.get_osfhandle(reader), None, 0, None, c.byref(available), None), "PeekNamedPipe")
        if not 0 < available.value <= maximum:
            return result, None
        return result, os.read(reader, available.value)


def run_digest(executable, arguments, sid, profile_dir, timeout_ms):
    status, line = run_captured(executable, arguments, sid, profile_dir, timeout_ms, maximum=73)
    return status, line if status == 0 and line and len(line) in (72, 73) else None
