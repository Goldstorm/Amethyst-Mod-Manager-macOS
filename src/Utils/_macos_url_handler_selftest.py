"""Focused checks for :mod:`Utils.macos_url_handler`.

Run as a module from the repository's ``src/`` directory::

    cd src && ../.venv/bin/python3 -m Utils._macos_url_handler_selftest

The lifecycle checks use a synthetic bundle and mock LaunchServices. The
platform applet/signature check is run on macOS but never registers a handler.
"""

from __future__ import annotations

import os
import plistlib
import sys
import tempfile
from pathlib import Path
from unittest import mock

_SRC_ROOT = Path(__file__).resolve().parents[1]
if str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))

from Utils import macos_url_handler as handler  # noqa: E402


def _write_bundle(bundle: Path, schemes: set[str], launcher: str) -> None:
    resources = bundle / "Contents" / "Resources"
    resources.mkdir(parents=True, exist_ok=True)
    with (bundle / "Contents" / "Info.plist").open("wb") as stream:
        plistlib.dump({
            "CFBundleIdentifier": handler._BUNDLE_ID,
            "LSUIElement": True,
            "CFBundleURLTypes": [{
                "CFBundleURLName": "Amethyst Mod Manager URL handler",
                "CFBundleURLSchemes": sorted(schemes),
            }],
        }, stream)
    (resources / "open-link.sh").write_text(launcher, encoding="utf-8")


def _test_launcher_quoting() -> None:
    with (mock.patch.object(handler.sys, "executable", "/venv path/py'thon"),
          mock.patch.object(handler.sys, "argv", ["/repo path/ru'n_qt.py"]),
          mock.patch.dict(os.environ, {"PATH": "/brew path/bin:/quote' path/bin"})):
        script = handler._launcher_script()
    assert "'/brew path/bin:/quote'\"'\"' path/bin'${PATH:+:\"$PATH\"}" in script
    assert ("'/venv path/py'\"'\"'thon' '/repo path/ru'\"'\"'n_qt.py' \"$@\""
            in script)
    print("✓ launcher script quotes paths with spaces and apostrophes")


def _test_scheme_lifecycle_and_rebuilds() -> None:
    with tempfile.TemporaryDirectory(prefix="amethyst-url-handler-test-") as temp:
        bundle = Path(temp) / handler._BUNDLE_NAME
        logs: list[str] = []
        launcher_value = ["launcher v1\n"]
        build_calls: list[tuple[set[str], str]] = []

        def build(path: Path, schemes: set[str], launcher: str) -> None:
            build_calls.append((set(schemes), launcher))
            _write_bundle(path, schemes, launcher)

        with (mock.patch.object(handler.sys, "platform", "darwin"),
              mock.patch.object(handler, "_bundle_path", return_value=bundle),
              mock.patch.object(handler, "_launcher_script",
                                side_effect=lambda: launcher_value[0]),
              mock.patch.object(handler, "_build_bundle", side_effect=build),
              mock.patch.object(handler, "_register_bundle") as register_bundle,
              mock.patch.object(handler, "_unregister_bundle") as unregister_bundle,
              mock.patch.object(handler, "_default_application_path",
                                side_effect=lambda _scheme: str(bundle)),
              mock.patch.object(handler, "_set_default_handler") as set_default):
            assert handler.register("nxm", logs.append), logs
            assert handler.register("gale", logs.append)
            assert handler.is_registered("nxm")
            assert handler.is_registered("gale")
            assert handler.registration_is_current("gale")
            assert build_calls == [
                ({"nxm"}, "launcher v1\n"),
                ({"nxm", "gale"}, "launcher v1\n"),
            ]

            # Re-registering the same scheme is a no-op unless the launcher
            # or its current scheme set changed.
            assert handler.register("gale", logs.append)
            assert len(build_calls) == 2
            launcher_value[0] = "launcher v2\n"
            assert handler.register("gale", logs.append)
            assert build_calls[-1] == ({"nxm", "gale"}, "launcher v2\n")

            handler.unregister("nxm", logs.append)
            assert not handler.is_registered("nxm")
            assert handler.is_registered("gale")
            assert build_calls[-1] == ({"gale"}, "launcher v2\n")
            handler.unregister("gale", logs.append)
            assert not bundle.exists()
            unregister_bundle.assert_called_once_with(bundle)
            assert register_bundle.call_count == 5
            set_default.assert_not_called()

        assert any("Registered macOS nxm://" in line for line in logs)
        print("✓ scheme membership persists, rebuilds are conditional, and last removal deletes bundle")


def _test_protocol_handlers_bypass_xdg_on_macos() -> None:
    from Nexus.nxm_handler import NxmHandler
    from Thunderstore.gale_handler import GaleHandler
    from Thunderstore.ror2mm_handler import Ror2mmHandler
    from Utils.downloads.modl import ModlHandler
    from Utils.wabbajack.protocol import WabbajackHandler
    from amethyst_plugins import protocols

    with mock.patch.object(handler.sys, "platform", "darwin"), \
            mock.patch.object(handler, "register", return_value=True) as register, \
            mock.patch.object(handler, "unregister") as unregister, \
            mock.patch.object(handler, "is_registered", return_value=True) as is_registered, \
            mock.patch.object(handler, "registration_is_current", return_value=True) as current:
        assert NxmHandler.register()
        NxmHandler.unregister()
        assert NxmHandler.is_registered()
        assert NxmHandler.registration_is_current()
        NxmHandler.repair_portal_handler()

        for cls, scheme in ((Ror2mmHandler, "ror2mm"), (GaleHandler, "gale"),
                            (ModlHandler, "modl"), (WabbajackHandler, "wabbajack")):
            assert cls.register()
            assert cls.registration_is_current()

        plugin = protocols.handler("amethyst-test")
        assert plugin.register()
        plugin.unregister()

    assert register.call_args_list == [
        mock.call("nxm", mock.ANY), mock.call("ror2mm", mock.ANY),
        mock.call("gale", mock.ANY), mock.call("modl", mock.ANY),
        mock.call("wabbajack", mock.ANY), mock.call("amethyst-test", mock.ANY),
    ]
    assert unregister.call_args_list == [
        mock.call("nxm", mock.ANY), mock.call("amethyst-test", mock.ANY),
    ]
    assert is_registered.call_args_list == [mock.call("nxm")]
    assert current.call_args_list == [
        mock.call("nxm"), mock.call("ror2mm"), mock.call("gale"),
        mock.call("modl"), mock.call("wabbajack"),
    ]
    print("✓ built-in and plugin protocol handlers use LaunchServices, not XDG, on macOS")


def _test_real_applet_and_signature() -> None:
    if (sys.platform != "darwin" or not Path(handler._OSACOMPILE).is_file()
            or not Path(handler._CODESIGN).is_file()):
        print("- real applet/signature check skipped (macOS tools unavailable)")
        return

    with tempfile.TemporaryDirectory(prefix="Amethyst URL 'handler ") as temp:
        bundle = Path(temp) / handler._BUNDLE_NAME
        launcher = handler._launcher_script()
        handler._build_bundle(bundle, {"amethyst-test"}, launcher)
        assert handler._bundle_matches(bundle, {"amethyst-test"}, launcher)
        handler._run_checked([handler._CODESIGN, "--verify", str(bundle)])
    print("✓ osacompile builds a signed URL applet in a path containing spaces and quotes")


def _run_all() -> None:
    _test_launcher_quoting()
    _test_scheme_lifecycle_and_rebuilds()
    _test_protocol_handlers_bypass_xdg_on_macos()
    _test_real_applet_and_signature()


if __name__ == "__main__":
    _run_all()
    print("\nAll macos_url_handler selftests passed ✓")