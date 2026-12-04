# Semantic CLI: first-run and QA flow

English | [Tiếng Việt](vi/06a-semantic-cli.md)

To use `python -m akaine_cli`, build your QA APK with `--with-cli --debuggable` ([Chapter 6](06-build-android-client.md)). `adb shell run-as` requires `android:debuggable="true"` on non-root phones and emulators. If you built the APK with a custom `--package` instead of the default `akai.arc.lmao`, pass `--package <your.package.id>` right after `--serial $serial`.

The 7.3.1 bridge exposes native UI actions as short-lived context tokens rather than brittle screen coordinates. Always inspect state first—a token is valid only for that exact scene, UI object, and registered callback.

```powershell
& $python -m akaine_cli --serial $serial ui list
& $python -m akaine_cli --serial $serial ui activate <token-from-ui-list>
```

## First-run setup and tutorial guides

| Native state | CLI action | What confirms it |
|---|---|---|
| Welcome | Offered `onboarding_setup` token | Offset Setup dialog appears |
| Offset Setup | Offered `onboarding_cancel` token | Incomplete-setup warning appears |
| Incomplete-setup warning | Offered `onboarding_skip` token | Calibration dialogs close; Settings stays open |
| Settings | `settings close` | Settings closes through its native Done callback |
| Main Menu Music guide | Offered `main_hint_continue` token | One native guide step finishes |
| Notification guide | Offered `notification_hint_continue` token | Guide closes and Android asks for notification permission |
| Pack/category guide | Offered `pack_hint_continue` token | One Pack Select guide step finishes |
| Partner guide | Offered `partner_hint_continue` token | One partner-selection guide step finishes |

Refresh `ui list` after every step. The notification guide only triggers Android's OS permission dialog; granting or denying the OS prompt is a separate step. Unrecognized guides stay blocked on purpose.

Canceling Offset Setup requires an incomplete calibration with no captured samples, leaving your existing timing offset untouched. Note that the game marks some first-run flags when a dialog is constructed, so force-stopping mid-onboarding can consume a fixture before you test its callback.

## Inspect or step one guide at a time

```powershell
& $python -m akaine_cli --serial $serial guide status
& $python -m akaine_cli --serial $serial guide next
```

`guide status` returns `action`, `wait`, `blocked`, or `none` along with the single eligible native action. `guide next` re-checks context and executes at most one known callback, then reports the updated guide state and `performed` action—it never auto-loops through multiple steps.

In 7.3.1, `ui.overlays` tracks four coverage kinds (`progression_guide`, `note_speed_setup`, `category_tutorial`, `partner_tutorial`), including step/pending counts, readiness, ownership, and swallowing-listener checks. Invisible swallowing listeners still block underlying scene actions.

When the Advanced Tutorial prompt is active, `advanced_guide` reports the selected chart, Skip eligibility, and priority. `may_continue_play` tells you whether skipping or confirming Note Speed will continue an already-triggered Play action. `guide next` never starts a fresh Play, accepts a song download, accepts legal terms, or clicks Android OS permission dialogs (`effect="requests_android_notification_permission"` only asks the OS to show the dialog).

If a Pack Select hint overlaps with Advanced Tutorial, the bridge reports `pack_hint_priority_unproven` and stays conservatively blocked rather than guessing layer priority. Unknown or competing modals remain blocked.

## First Play, downloads, and Note Speed

Select the song and difficulty, then invoke Play:

```powershell
& $python -m akaine_cli --serial $serial song select <song-id>
& $python -m akaine_cli --serial $serial song difficulty ftr
& $python -m akaine_cli --serial $serial song play <song-id>
```

On a brand-new install, Play hits the first-play Note Speed popup (`NOTE_SPEED_SETUP_REQUIRED`, with `note_speed_setup` in `ui.overlays`). Verify the selected song and confirm the displayed speed:

```powershell
& $python -m akaine_cli --serial $serial ui list
& $python -m akaine_cli --serial $serial song confirm-speed <song-id>
```

`song confirm-speed` calls the native Set callback (`play_set_speed`) without overwriting the speed value, marks first-play setup done, and resumes the pending Play continuation (which may enter gameplay, a download prompt, or a tutorial prompt). Always check the returned state next.

For a native song download prompt, run `song confirm-download <song-id>`. For an Advanced Tutorial prompt, run `song skip-advanced-guide <song-id>`. Gameplay controls (`pause`, `resume`, `retry`, `quit`) never simulate notes or scores. On 7.3.1 you can also inspect and switch titles, BGM, and scenery via `customize status`, `customize list --all`, `customize tab <tab>`, and `customize select <id>`.

## Handling timeouts safely

A timeout leaves the outcome unknown—never auto-retry `play` or `confirm-speed`. Pull a fresh `status` / `ui list` and inspect a screenshot (`screenshot --output ...`) first. Multiple competing popups stay blocked, and any stale token requires a fresh `ui list`.

## Native login error reporting

`account status` only exposes a fixed public allowlist of `error_code` and `error_text` values; unknown labels come back as `unrecognized` without scraping arbitrary text, and credential fields are never read back.

`ACCOUNT_LOGIN_FAILED` only triggers when the login form disables its submit button after dispatch and then re-enables it with a recognized error—an old stale banner cannot falsely fail a new submission. When that happens, the response explicitly sets `outcome_unknown=false` and `automatic_retry=false`.
