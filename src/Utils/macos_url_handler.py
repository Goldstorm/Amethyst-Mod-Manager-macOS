"""Register Amethyst as a macOS handler for custom URL schemes."""

from __future__ import annotations

import ctypes
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from pathlib import Path

_BUNDLE_NAME = "Amethyst Mod Manager.app"
_BUNDLE_ID = "io.github.Amethyst.ModManager.URLHandler"
_LSREGISTER = (
    "/System/Library/Frameworks/CoreServices.framework/Frameworks/"
    "LaunchServices.framework/Support/lsregister"
)
_OSACOMPILE = "/usr/bin/osacompile"
_CODESIGN = "/usr/bin/codesign"
_SCHEME_RE = re.compile(r"[a-z][a-z0-9+.-]{0,31}\Z")
_LOCK = threading.RLock()


def _bundle_path() -> Path:
    from Utils.config_paths import get_config_dir

    return get_config_dir() / _BUNDLE_NAME


def _launcher_script() -> str:
    entrypoint = Path(sys.argv[0]).resolve()
    path = os.environ.get("PATH", "/usr/bin:/bin:/usr/sbin:/sbin")
    return (
        "#!/bin/sh\n"
        f"PATH={shlex.quote(path)}${{PATH:+:\"$PATH\"}}\n"
        "export PATH\n"
        f"exec {shlex.quote(sys.executable)} {shlex.quote(str(entrypoint))} \"$@\"\n"
    )


def _applescript() -> str:
    return (
        "on open location theURL\n"
        "\tset launcher to POSIX path of (path to resource \"open-link.sh\")\n"
        "\tdo shell script quoted form of launcher & \" \" & quoted form of theURL & "
        "\" > /dev/null 2>&1 &\"\n"
        "end open location\n"
    )


def _read_schemes(bundle: Path) -> set[str]:
    try:
        with (bundle / "Contents" / "Info.plist").open("rb") as stream:
            info = plistlib.load(stream)
    except (OSError, plistlib.InvalidFileException, ValueError):
        return set()

    schemes: set[str] = set()
    for url_type in info.get("CFBundleURLTypes", []):
        values = url_type.get("CFBundleURLSchemes", [])
        schemes.update(value for value in values if isinstance(value, str))
    return schemes


def _bundle_matches(bundle: Path, schemes: set[str], launcher: str) -> bool:
    if not bundle.is_dir() or _read_schemes(bundle) != schemes:
        return False
    try:
        with (bundle / "Contents" / "Info.plist").open("rb") as stream:
            info = plistlib.load(stream)
        actual = (bundle / "Contents" / "Resources" / "open-link.sh").read_text(
            encoding="utf-8")
    except (OSError, plistlib.InvalidFileException, ValueError):
        return False
    return (info.get("CFBundleIdentifier") == _BUNDLE_ID
            and info.get("LSUIElement") is True
            and actual == launcher)


def _run_checked(command: list[str]) -> None:
    subprocess.run(command, check=True, stdout=subprocess.PIPE,
                   stderr=subprocess.PIPE, text=True)


def _build_bundle(bundle: Path, schemes: set[str], launcher: str) -> None:
    bundle.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".amethyst-url-handler-",
                                    dir=bundle.parent))
    staged_bundle = staging / _BUNDLE_NAME
    backup = bundle.parent / f".{_BUNDLE_NAME}.{uuid.uuid4().hex}.old"
    try:
        applescript = staging / "handler.applescript"
        applescript.write_text(_applescript(), encoding="utf-8")
        _run_checked([_OSACOMPILE, "-o", str(staged_bundle), str(applescript)])

        resources = staged_bundle / "Contents" / "Resources"
        launcher_path = resources / "open-link.sh"
        launcher_path.write_text(launcher, encoding="utf-8")
        launcher_path.chmod(0o755)

        info_path = staged_bundle / "Contents" / "Info.plist"
        with info_path.open("rb") as stream:
            info = plistlib.load(stream)
        info["CFBundleIdentifier"] = _BUNDLE_ID
        info["LSUIElement"] = True
        info["CFBundleURLTypes"] = [{
            "CFBundleURLName": "Amethyst Mod Manager URL handler",
            "CFBundleURLSchemes": sorted(schemes),
        }]
        with info_path.open("wb") as stream:
            plistlib.dump(info, stream, sort_keys=True)

        # Editing the applet's Info.plist invalidates the osacompile signature.
        _run_checked([_CODESIGN, "--force", "--sign", "-", str(staged_bundle)])
        _run_checked([_CODESIGN, "--verify", str(staged_bundle)])

        if bundle.exists():
            os.replace(bundle, backup)
        try:
            os.replace(staged_bundle, bundle)
        except OSError:
            if backup.exists():
                os.replace(backup, bundle)
            raise
        if backup.exists():
            shutil.rmtree(backup, ignore_errors=True)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _register_bundle(bundle: Path) -> None:
    _run_checked([_LSREGISTER, "-f", str(bundle)])


def _unregister_bundle(bundle: Path) -> None:
    _run_checked([_LSREGISTER, "-u", str(bundle)])


def _default_application_path(scheme: str) -> str | None:
    core = ctypes.CDLL(
        "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    services = ctypes.CDLL(
        "/System/Library/Frameworks/CoreServices.framework/CoreServices")
    utf8 = 0x08000100

    core.CFStringCreateWithCString.restype = ctypes.c_void_p
    core.CFStringCreateWithCString.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    core.CFURLCreateWithString.restype = ctypes.c_void_p
    core.CFURLCreateWithString.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    core.CFURLGetFileSystemRepresentation.restype = ctypes.c_bool
    core.CFURLGetFileSystemRepresentation.argtypes = [
        ctypes.c_void_p, ctypes.c_bool, ctypes.c_char_p, ctypes.c_long]
    core.CFRelease.argtypes = [ctypes.c_void_p]
    services.LSCopyDefaultApplicationURLForURL.restype = ctypes.c_void_p
    services.LSCopyDefaultApplicationURLForURL.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]

    text = core.CFStringCreateWithCString(None, f"{scheme}://amethyst".encode(), utf8)
    if not text:
        return None
    url = core.CFURLCreateWithString(None, text, None)
    if not url:
        core.CFRelease(text)
        return None
    app_url = services.LSCopyDefaultApplicationURLForURL(url, 0xFFFFFFFF, None)
    result = None
    if app_url:
        buffer = ctypes.create_string_buffer(4096)
        if core.CFURLGetFileSystemRepresentation(
                app_url, True, buffer, len(buffer)):
            result = buffer.value.decode("utf-8", errors="replace")
        core.CFRelease(app_url)
    core.CFRelease(url)
    core.CFRelease(text)
    return result


def _set_default_handler(scheme: str) -> None:
    core = ctypes.CDLL(
        "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    services = ctypes.CDLL(
        "/System/Library/Frameworks/CoreServices.framework/CoreServices")
    core.CFStringCreateWithCString.restype = ctypes.c_void_p
    core.CFStringCreateWithCString.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    core.CFRelease.argtypes = [ctypes.c_void_p]
    services.LSSetDefaultHandlerForURLScheme.restype = ctypes.c_int32
    services.LSSetDefaultHandlerForURLScheme.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p]
    scheme_ref = core.CFStringCreateWithCString(None, scheme.encode(), 0x08000100)
    bundle_ref = core.CFStringCreateWithCString(None, _BUNDLE_ID.encode(), 0x08000100)
    if not scheme_ref or not bundle_ref:
        if scheme_ref:
            core.CFRelease(scheme_ref)
        if bundle_ref:
            core.CFRelease(bundle_ref)
        raise RuntimeError("Could not create LaunchServices strings")
    try:
        status = services.LSSetDefaultHandlerForURLScheme(scheme_ref, bundle_ref)
    finally:
        core.CFRelease(scheme_ref)
        core.CFRelease(bundle_ref)
    if status != 0:
        raise OSError(status, f"LSSetDefaultHandlerForURLScheme failed: {status}")


def _same_bundle(first: str | None, second: Path) -> bool:
    if not first:
        return False
    return Path(first).resolve() == second.resolve()


def _valid_scheme(scheme: str) -> bool:
    return isinstance(scheme, str) and _SCHEME_RE.fullmatch(scheme) is not None


def register(scheme: str, log) -> bool:
    """Add *scheme* to the shared handler bundle and make it the default."""
    if sys.platform != "darwin" or not _valid_scheme(scheme):
        return False
    try:
        with _LOCK:
            bundle = _bundle_path()
            schemes = _read_schemes(bundle)
            schemes.add(scheme)
            launcher = _launcher_script()
            if not _bundle_matches(bundle, schemes, launcher):
                _build_bundle(bundle, schemes, launcher)
            _register_bundle(bundle)
            if not _same_bundle(_default_application_path(scheme), bundle):
                _set_default_handler(scheme)
            if not _same_bundle(_default_application_path(scheme), bundle):
                log(f"LaunchServices did not select Amethyst for {scheme}://")
                return False
        log(f"Registered macOS {scheme}:// URL handler")
        return True
    except Exception as exc:
        log(f"macOS {scheme}:// URL registration failed: {exc}")
        return False


def unregister(scheme: str, log) -> None:
    """Remove *scheme* from the shared bundle, deleting it when empty."""
    if sys.platform != "darwin" or not _valid_scheme(scheme):
        return
    try:
        with _LOCK:
            bundle = _bundle_path()
            schemes = _read_schemes(bundle)
            if scheme not in schemes:
                return
            schemes.remove(scheme)
            if not schemes:
                _unregister_bundle(bundle)
                shutil.rmtree(bundle, ignore_errors=True)
            else:
                _build_bundle(bundle, schemes, _launcher_script())
                _register_bundle(bundle)
        log(f"Unregistered macOS {scheme}:// URL handler")
    except Exception as exc:
        log(f"macOS {scheme}:// URL unregistration failed: {exc}")


def is_registered(scheme: str) -> bool:
    """Return whether the shared app bundle currently claims *scheme*."""
    return (sys.platform == "darwin" and _valid_scheme(scheme)
            and scheme in _read_schemes(_bundle_path()))


def registration_is_current(scheme: str) -> bool:
    """Return whether *scheme* resolves to this exact source installation."""
    if sys.platform != "darwin" or not _valid_scheme(scheme):
        return False
    try:
        bundle = _bundle_path()
        if not _bundle_matches(bundle, _read_schemes(bundle), _launcher_script()):
            return False
        if scheme not in _read_schemes(bundle):
            return False
        return _same_bundle(_default_application_path(scheme), bundle)
    except Exception:
        return False