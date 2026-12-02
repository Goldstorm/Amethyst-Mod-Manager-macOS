# MERGE.md — Merging upstream into the macOS fork

Read this before merging an upstream release (`origin`) into this branch, or
before resolving any merge conflict in this repository.

## The golden rule (owner's policy)

> **This is a fork of origin. The fork must adapt to the changes that are
> pushed to origin.**

Default conflict resolution: **take the upstream (`origin`) side.**
Fork-side changes only survive a conflict when they are the fork's own
platform work that upstream has no equivalent for (the macOS port, §"Keep").
When in doubt, upstream wins; re-deriving fork behavior on top of upstream's
new structure is always possible, but silently dropping an upstream feature
from the fork is not.

Practical consequence for a hunk:

| Hunk shape | Resolution |
|---|---|
| Ours empty, upstream added code | Take upstream |
| Ours is the old text, upstream changed the same line | Take upstream (unless the line is a macOS guard, §"Keep") |
| Ours added fork-only code, upstream untouched | Keep ours |
| Both changed the same logic (upstream evolved it further) | Take upstream; if ours contained fork-only additions, re-apply those additions on top of upstream's version |
| Binary/derived file | Regenerate from source (`.qm` from `.ts`, §"Gotchas") |

## Repository layout

- `origin` — upstream: `https://github.com/ChrisDKN/Amethyst-Mod-Manager.git` (Linux-first, Proton)
- `fork` — this project's remote: `git@github.com:Goldstorm/Amethyst-Mod-Manager-macOS.git`
- The long-lived branch is `feature/macOS` (tracks `fork/feature/macOS`).
- Each upstream merge is done on its own branch cut from it, named
  `feature/macOS-<upstream version>` (e.g. `feature/macOS-2.6.4`).
  `feature/macOS` is left untouched as the known-good fallback until the
  owner has tested the merged branch.

## No CI/CD (owner's policy)

This fork has **no GitHub Actions and no git automation**. Every file under
`.github/workflows/` is deleted on purpose and stays deleted:

- upstream changed a workflow the fork deleted (modify/delete conflict) →
  `git rm` it;
- upstream added a new workflow (it merges in silently, no conflict) →
  `git rm` it before committing the merge;
- after every merge `git ls-files .github/workflows` must print nothing.

Only `.github/ISSUE_TEMPLATE/` and this file live under `.github/`.

## Keep — fork-only work that must survive every merge

These are macOS-only. Upstream will never add them; losing them in a merge
breaks the macOS build. (All paths relative to `src/`.)

| Location | What to keep |
|---|---|
| `Utils/executables/launch.py` | `prepare_tool_prefix()` darwin branch → `_resolve_tool_prefix_macos()`; `_macos_wine_for_runner()`; `_tool_prefix_root()` and its ~7 call sites (macOS prefixes have `drive_c/` at the root, no `pfx/`); `MACOS_WINE_ENV` handling in `run_tool_logged()` (`wine start.exe /wait /unix` instead of a Proton verb); `CX_ROOT`/`CX_HOME`/`WINEDLLPATH`/`WINESERVER` env passing to the winetricks-style runner; bottle/runner font seeding; darwin candidates (`open <url>`) in `launch_via_steam()`; NotProton fallbacks in `launch_exe_via_proton()` and `get_game_prefix_env()`; `shutdown_prefix_wineserver()` resolving the wineserver into `ws` (CrossOver layout, NotProton flavor-matched `wineserver-arm64`/`-x86`) — the command must be built from `ws`, never from `bin_dir / "wineserver"` |
| `Utils/notproton_finder.py` | Entire file — read-only NotProton discovery (tools, runner copies, `notproton-build` records) |
| `Utils/crossover_finder.py` | Entire file — CrossOver app/bottle discovery, raw-wine (`lib/wine/x86_64-unix/wine`) vs wrapper wine, `app_for_bottle()` build matching |
| `Utils/wine_runner.py`, `Utils/wine_prefix_finder.py`, `Utils/proton_compat.py` | macOS runner/prefix support (NotProton → CrossOver → system Wine) |
| `Utils/_crossover_finder_selftest.py`, `_wine_runner_selftest.py`, `_wine_prefix_finder_selftest.py`, `_notproton_finder_selftest.py` | Entire files — the fork's own selftests |
| `Utils/macos_url_handler.py`, `_macos_url_handler_selftest.py` | LaunchServices URL-scheme applet and its macOS selftest; source and installed-runner paths are embedded in the helper launcher |
| `Utils/meson.build` | The fork's extra source entries |
| `Utils/config_paths.py` | `import sys` + `_is_macos()` / `_macos_config_base()` (`~/Library/Application Support/AmethystModManager/`) |
| `Utils/environment/xdg.py` | `open` instead of `xdg-open`, macOS downloads dir |
| `Utils/launchers/steam.py` | macOS Steam path (`~/Library/Application Support/Steam/`); `_TOOL_SCRIPT_NAMES` (`run` on darwin); `find_notproton_for_prefix()`; the NotProton early return in `proton_run_command()` (the `run` script is invoked directly); NotProton labels in `find_any_installed_proton()`. Real delta vs upstream: 78 insertions / 9 deletions with `git diff -w` |
| `Utils/processes/game.py`, `Utils/processes/_selftest.py` | `_darwin_matching_pids()` (`ps -E` scan, macOS has no `/proc`) and the selftest's darwin-safe tagged process |
| `Utils/atomic_write.py` | darwin branch of `rename_new()` (`renamex_np` + `RENAME_EXCL`; upstream's `renameat2` is Linux-only) |
| `Utils/environment/sandbox.py` | `import sys` + darwin early-returns (`if sys.platform == "darwin": return None`) in `_flatpak_required_grant()` — no Flatpak on macOS; the macOS docstring note in `flatpak_blocked_path_hint()` |
| `Utils/flatpak/*` | No-op macOS guards |
| `Utils/ui/portal.py` | Skip portal/zenity on macOS, use Qt dialogs |
| `LOOT/rebuild_libloot.sh` | Platform-aware wheel pattern (`*macosx*.whl` vs `*linux*.whl`) |
| `Utils/bethesda/registry.py` | `wine reg add` path for macOS (SSE key = `Bethesda Softworks\Skyrim Special Edition`, both 64-bit and Wow6432Node views) |
| `Utils/bethesda/tool_run.py` | darwin `runner_name = proton_name` (the resolved "script" is a raw wine binary); `log_fn` passed to `preview_prefix()` |
| `Utils/bethesda/xedit_run.py` | darwin branch of `preview_prefix()` → `_resolve_tool_prefix_macos()` and its `log_fn` parameter |
| `amethyst_backend/tool_install.py` | `_token()` without `st_ctime_ns` (macOS bumps ctime on metadata-only events) and `_stale_diff()` |
| `amethyst_backend/lod_run.py`, `xedit_run.py`, `wrye_bash_run.py` | `_stale_diff()` details in the `stale_*_run` `JobError`s |
| `wizards_qt/proton_step.py` | "Choose Wine Runner" step: NotProton tools first, then bottles / system Wine |
| `wizards_qt/bethini_view.py` | darwin "could not find the CrossOver bottle or system Wine" message |
| `gui_qt/games/onboarding.py` | macOS hint + `_MACOS_GUIDE_URL` (points at the fork's `README_macOS.md`) |

Outside `src/`:

| Location | What to keep |
|---|---|
| `native/amethyst_filegraph/build.sh`, `build_extension.py`, `.cargo/config.toml` | macOS build of the filegraph extension (`.dylib` output, `-undefined dynamic_lookup`) |
| `.github/workflows/*` | **Deleted** — see §"No CI/CD" |
| `.github/MERGE.md`, `CLAUDE.md`, `README_macOS.md`, the banner at the top of `README.md` | Fork docs |
| `.gitignore` | `*.DS_Store`, `PLAN.md`, `.idea/` |

**Inventory invariant.** `git diff --name-only <upstream tag> HEAD` is the
complete list of files the fork owns or has touched (52 files after the
v2.6.4 merge and macOS URL-handler addition). Capture it before a merge (`git diff --name-only <old tag>
HEAD`) and compare after: a file may only leave the list when it was
deliberately returned to upstream content, and only join it when new upstream
code needed a macOS adaptation. Anything else is a lost or accidental change.

Architecture notes for these live in `CLAUDE.md` (section "macOS Port").

## Overwrite — take upstream freely

- `src/version.py` (track upstream's version; the fork branch name may carry
  the fork version, but the file follows upstream)
- `Changelog.txt` (upstream's new version blocks go in, in upstream's order;
  each merge adds one `- vX.Y.Z-macOS` entry on top - "Merged upstream
  vX.Y.Z into the macOS branch" - and earlier `-macOS` entries stay where
  they are; the fork adds no entries for its own port work)
- `src/translations/amethyst_en.ts` / `.qm` (upstream strings win; fork-only
  strings that upstream removed or renamed — e.g. the old "LSFG-VK ..."
  branding replaced by "LSFG / MAKO" — are deleted, then the `.qm` is rebuilt,
  see Gotchas)
- All shared game logic, GUI features, wizards, Nexus/downloads plumbing,
  meson/flatpak packaging, docs.

## How to merge (proven procedure, used for the v2.5.3 – v2.6.4 merges)

1. **Never rebase.** The branch contains merge commits and is pushed to the
   fork; rebase would rewrite pushed history.
   ⚠️ `pull.rebase=true` is set in this repo's git config — a plain
   `git pull` will try to rebase and choke. Always fetch + merge.
2. **Merge the release tag, not `origin/main`.** Upstream pushes to `main`
   between releases (often on Sundays); a tag is immutable.
   `git fetch origin tag <tag>`, then check `git rev-parse '<tag>^{commit}'`.
3. **Branch first:** `git switch -c feature/macOS-<version>` from
   `feature/macOS`. That leaves `feature/macOS` as the backup; no separate
   backup branch is needed. Never `git clean` (it deletes the ignored
   `.venv/` and the built `src/*.so`) and never `git add -A`.
4. **Capture the baseline before merging** (outside the repo): the fork
   inventory (§"Keep"), the result of every selftest in §"Verification
   checklist", and the runner discovery output
   (`notproton_finder.list_notproton_tools()`,
   `Utils.launchers.steam.list_installed_proton()`,
   `wine_runner.get_default_runner_type()`).
5. **Preview conflicts read-only:**
   `git merge-tree --write-tree --name-only HEAD <tag>` lists exactly
   which files will conflict before anything is touched.
6. **Start:**
   `git merge --no-ff --no-commit -X ignore-cr-at-eol <tag>`
   and resolve per the table in §"The golden rule". `-X ignore-cr-at-eol`
   keeps line-ending-only differences from turning into conflicts (see
   Gotchas, `steam.py`).
7. For each conflicted file, diff **both sides against the merge base**
   (`git diff <merge-base>..HEAD -- <file>` and
   `git diff <merge-base>..<tag> -- <file>`) to see what each side
   actually changed — a hunk where "ours" is empty means upstream alone
   touched that area and upstream wins without discussion.
8. When a fork-only helper and an upstream helper for the same job both exist
   (e.g. `_tool_prefix_root` vs upstream's
   `Utils/wine.prefix.normalize_prefix_path`), keep the fork's helper inside
   fork-owned code paths and let upstream's helper serve upstream's call
   sites — do not rewrite fork call sites to upstream's helper unless it is
   a strict superset of the fork one's behavior.
9. **Check the files both sides touched** even when they merged without a
   conflict: for each one, the `+`/`-` lines of
   `git diff -w <old tag> <pre-merge HEAD> -- <file>` and of
   `git diff --cached -w <tag> -- <file>` must be the same set, apart from
   your own resolutions. That proves no darwin branch was silently dropped.
10. **Verify** (see below), then commit the merge with a message summarizing
    what was preserved vs integrated.
11. **Adapt, in separate commits:** re-install requirements, rebuild the
    filegraph extension (Gotchas), look for new Linux-only calls in the code
    upstream added (`renameat2`, `/proc`, `syncfs`, `xdg-open`, bubblewrap).
    Refinements never ride inside the merge commit.
12. Update §"Merge history" of this file.

## Verification checklist

Run from `src/` with the venv interpreter
(`.venv/bin/python3`), **always as modules** (`-m Utils...._selftest`):

```
python3 -m compileall -q .            # whole tree must compile
python3 -m Utils._crossover_finder_selftest     # 23 tests, macOS
python3 -m Utils._wine_runner_selftest          # 29 tests, macOS
python3 -m Utils._wine_prefix_finder_selftest   # 26 tests, macOS
python3 -m Utils._notproton_finder_selftest     # NotProton discovery, macOS
python3 -m Utils._macos_url_handler_selftest    # LaunchServices URL applet, macOS
python3 -m Utils.bsa._selftest
python3 -m Utils.npc._selftest
python3 -m Utils.ba2._selftest
python3 -m Utils.profiles._selftest
python3 -m Utils.mods._selftest
python3 -m Utils.nms._selftest
python3 -m Utils.wizards._selftest
python3 -m Utils.deployment._selftest
python3 -m Utils.wabbajack._selftest
python3 -m Utils.processes._selftest
python3 -m Utils.environment._sandbox_selftest
python3 -m Games.BepInEx._bepinex_namespacing_selftest
python3 -m Utils.vfs._selftest                 # Linux-only (bubblewrap)
```

Also:

```
git ls-files .github/workflows                  # must print nothing
git diff --name-only <tag> HEAD                 # inventory invariant, §"Keep"
git diff -w --stat <tag> HEAD -- src/Utils/launchers/steam.py   # 78+ / 9-
python3 version.py                              # upstream's version
```

and compare the runner discovery output with the baseline (must be
identical on the same machine).

Plus an import smoke test of every conflicted module and of `gui_qt.app` /
`cli` (`QT_QPA_PLATFORM=offscreen python3 -c "import <module>"`), and a grep
for stale references to
functions upstream renamed (in the v2.5.3 merge: `run_pack` was kept by
upstream while the fork's parallel refactor had split it into
`_stage_archives`/`_write_pack`/`_commit_pack` — the merge converged both).

A selftest is a merge regression only if it **passed in the baseline** and
fails after the merge. Compare the failure messages too, not just the exit
codes.

**Known pre-existing failures on macOS** (failing before and after the
v2.6.4 merge — Linux-environment assumptions or upstream's own stale test
fixtures, NOT merge regressions; don't "fix" them by touching shared code
without owner approval):

- `Utils.mods._selftest` — upstream's `_Prepared` test stub lags the code
  (`has_interactive_installer` at v2.6.0, `fomod_parse_failed` at v2.6.4);
  the files involved are identical to upstream
- `Utils.deployment._selftest` — 5 errors from upstream's `_PipelineGame`
  test stub (`game_id` missing at v2.6.0, `set_active_profile_dir(None)` at
  v2.6.4); identical to upstream
- `Utils.wizards._selftest` — "Cannot extract payload.zip" (homebrew `7zz` /
  `bsdtar` reject the test's placeholder archive)
- `Utils.environment._sandbox_selftest` — "genuinely ungranted path should
  still warn: /opt/SteamLibrary/game -> None" (the darwin guard in
  `sandbox.py` correctly suppresses Flatpak hints on macOS; the test expects
  Linux behavior)
- `Utils.wabbajack._selftest` — 1 failure + 2 errors (`Ba2ExtractError`,
  `FileExistsError` in temp dir)
- `Games.BepInEx._bepinex_namespacing_selftest` — "No pinned filegraph
  deployment plan is active" (needs a live deployment)
- `Utils.vfs._selftest` — requires bubblewrap (Linux); skip on macOS

`Utils.processes._selftest` passes on macOS since the `ps -E` scan was added.

## Gotchas

- **Selftests must be run as modules** from `src/`
  (`python3 -m Utils._<name>_selftest`). Running the `.py` file directly
  shadows the stdlib `collections` module with `Utils/collections`.
- **Translations:** `amethyst_en.ts` is text (mergeable), `amethyst_en.qm`
  is binary (not mergeable). Resolve the `.ts`, then rebuild:
  `lrelease src/translations/amethyst_en.ts -qm src/translations/amethyst_en.qm`
  (homebrew `lrelease` is fine). lrelease currently warns about a duplicate
  `MangoHud: {0}` message in the `LauncherSettingsOverlay` context — that is
  an upstream duplicate, harmless.
- **Upstream and the fork have converged on some features.** Download
  pause/resume (`Utils/downloads/control.py`, `Utils/downloads/resources.py`)
  and the pack/unpack split were developed on both sides; the files were
  byte-identical or converged cleanly. If a conflict looks like "same
  feature, two implementations", compare against the merge base before
  choosing — upstream's later version is usually the evolved one.
- **`launch.py` is the highest-risk file** (tool-launch routing). After any
  merge, re-read the `prepare_tool_prefix` darwin branch and confirm
  `run_tool_logged` still builds `wine start.exe /wait /unix` for
  `MACOS_WINE_ENV`.
- **Wizard run-loop:** upstream v2.5.3 refactored wizard workers from Qt
  signals (`safe_emit`/`*_sig`) to an event queue
  (`queue.SimpleQueue` + `_run_events` + `_drain_run_events` + `_run_timer`).
  The queue architecture is upstream's to own; fork wizard changes should be
  written against it.
- **`src/Utils/launchers/steam.py` has mixed line endings upstream** (about
  1600 CRLF lines and 450 LF lines). Do **not** let an editor or formatter
  normalise the file: when the fork once converted it to all-CRLF, ~400
  untouched lines differed from upstream by line ending only and produced
  conflict hunks in the v2.6.4 merge. Keep every shared line's ending equal
  to upstream's. Check with `git diff --stat <tag> HEAD -- <file>` vs the same
  command with `--ignore-cr-at-eol`: the two must report the same numbers.
- **`src/amethyst_filegraph.abi3.so` is git-ignored and therefore shared by
  every branch.** It must be rebuilt (`native/amethyst_filegraph/build.sh`)
  after each merge and after switching between branches based on different
  upstream versions. A stale binary loads without any error as long as
  `API_VERSION` is unchanged (v2.6.0 → v2.6.4 changed the Rust rules,
  `RULES_REVISION` 14 → 19, with `API_VERSION` still 13) and then computes
  deployment ownership with the old rules. The v2.6.0 build is kept at
  `native/amethyst_filegraph/target/amethyst_filegraph.abi3.so.v2.6.0`.
- **Re-install requirements after each merge** — upstream adds dependencies
  (`rarfile` between v2.6.0 and v2.6.4). A uv-managed venv has no `pip`:
  `uv pip install --python .venv/bin/python3 -r src/requirements.txt`
  (with a plain venv: `.venv/bin/pip install -r src/requirements.txt`).
- **New Linux-only syscalls arrive with upstream code.** v2.6.4 added
  `Utils/atomic_write.rename_new()` on `renameat2`, which does not exist on
  macOS (`AttributeError` at call time, not at import). Import smoke tests do
  not catch this kind of problem; read the upstream diff for `ctypes`,
  `/proc`, `os.sync`-style calls.
- **Custom URL schemes on macOS use LaunchServices, not XDG.** The fork-owned
  `Utils/macos_url_handler.py` builds `~/Library/Application Support/AmethystModManager/Amethyst Mod Manager.app`
  and claims the active NXM, Gale, ror2mm, Wabbajack, MODL and plugin schemes.
  It forwards Apple Events to the current source checkout's `run_qt.py`; keep
  the darwin guards in all protocol registration methods and the NXM portal
  repair path. Its launcher captures the current Python executable and PATH,
  so restart Amethyst after switching checkouts or environments to refresh it.
- **First run after a merge may migrate config.** Back up
  `~/Library/Application Support/AmethystModManager/` before launching a
  newly merged build against real data.
- macOS CrossOver specifics (raw wine vs wrapper, `CX_ROOT`, bottles as
  symlinks, `crossover` Windows user not `steamuser`, 26.x bundle layout)
  are documented in `CLAUDE.md` — keep it updated when port work changes.

## Merge history

| Date | Upstream range | Conflicts | Outcome |
|---|---|---|---|
| 2026-11-29 | `c25cffff2` (v2.6.0) → `6c5d068b9` (tag v2.6.4), 88 commits, 280 files | 3 files (`Changelog.txt`, `Utils/bethesda/lod_run.py`, `Utils/executables/launch.py`); `steam.py` would have been a 4th without `-X ignore-cr-at-eol` | Commit `86495b6aa` on `feature/macOS-2.6.4`. Kept: all §"Keep" items; fork delta identical in the 13 files both sides touched, except the resolutions. Took upstream: version 2.6.4 + changelog; V Rising, Graveyard Keeper 2, Hexium, Fallout: New California wizard, instance duplication, Nexus v3 update groups, optional Proton/UMU launch logs, Mako v5, filegraph case-sensitivity fix; LOD output generated directly into a staging mod (`lod_run.new_output_path()` and the fork's darwin branch of it are gone). `shutdown_prefix_wineserver()`: upstream's `wrap_nixos_command` list, built from the fork's `ws` (also fixes the `-w` call for NotProton FEX runners). Follow-ups: `rename_new()` darwin branch (`4b7b29461`); duplicated methods from earlier merges removed (`66f5f7e45`); `steam.py` line endings realigned (`a55782159`); guide link + `.idea/` (`bb55b3fdc`). `rarfile` installed, filegraph `.so` rebuilt. No workflows came back. |
| 2026-10-29 | `7c04b7ca4` (v2.5.0-era) → `c25cffff2` (v2.6.0), 634 commits | Not recorded | Commit `291782066` on `feature/macOS`. Adopted upstream's `gui_qt` subpackage restructure and the 2.5.0–2.6.0 feature set (headless JSON-RPC service, plugins, Steam overlay, Bottles, MAKO 4.6.0, new wizards, filegraph dual-registry revision). Re-applied the macOS port on top (NotProton/CrossOver/system-Wine launch in `launch.py`, NotProton `steam.py` integration, config base, flatpak no-ops, portal guards, registry, libloot wheel matching, onboarding hint). Dropped the GitHub Actions workflows. Left behind duplicated methods in `gui_qt/game_state.py` and `gui_qt/modlist/groups.py` (cleaned up after the v2.6.4 merge). |
| 2026-10-03 | `7c04b7ca4` (v2.5.2-era) → `91520a18a` (v2.5.3), 158 commits | 27 files, all content | Commit `a9e532b2c`. Kept: all §"Keep" items. Took upstream: version 2.5.3 + changelog; mako `wrap_command` + LSFG/MAKO env forwarding (`launch.py`); version_change/rollback (`mods/install.py`, `nexus_meta.py`); batch BSA pack/unpack + packing-state tracking (`bsa/pack.py`, `gui_qt/app.py`, `bsa_pack_overlay.py`); resume-aware downloads + mirror retry (`nexus_download.py`, downloads UI, `notification_center.py` `StatusProgressStack`); wizard event-queue refactor (`pgpatcher_view.py`, `script_extender_view.py` + `strip_top_dir`); multi-select missing-reqs/Nexus; rule-matching semantics fix (`deployment/custom_rules.py`, `shared.py` docstring, `routing_rules_overlay.py`); upstream `filegraph/adapter.py` timestamp sanitisation on top of the fork's `ctime_ns`/archive-scan fields. `.qm` rebuilt (5862 messages). |
