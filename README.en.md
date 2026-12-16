# Mobile QA

[한국어](README.md) · [Install](#install) · [First check](#first-check) · [Read the report](#read-the-report) · [Device cases](#device-cases) · [Tools and limits](#tools-and-limits) · [Operations guide](docs/operations.en.md)

**Mobile QA** is a macOS plugin for testing iOS, Android, and Flutter apps with Codex or Claude Code.
Describe the behavior you expect. The agent operates the app and records what happened in a Markdown report with screenshots and GIFs.

## Three questions about one button

Suppose you just changed the **New task** button in a task list.
The button looks right in the new build, but a single tap might create two tasks, or the new task might disappear when you reopen the list.

- **Does the design match?** Compare the button’s position and color in a reference image and a screenshot of the same size.
- **Did the app add exactly one task?** Create a task with a unique name, leave the list, then return and count the matches.
- **Did the server save it?** The app may be displaying a local copy. Read the same item back from the server to confirm persistence.

Choose the questions that matter for your change.
If you also request a fix, the agent edits the agreed code and repeats the check on a new build.

### A screenshot comparison

The two **390 × 844 px PNGs** below depict a fictional task list.
A is the reference and B is the candidate. Each row shows the same area around the button.

![The New task button starts at y=684 in A and y=696 in B. The bottom row shows the displaced edges, the shifted label, and the changed fill.](docs/figures/mqa-04-button.svg)

- **The button moved down 12 pixels.** The dashed line marks its top edge in A.
  Measured from the top of the full image, the button starts at 684 px in A and 696 px in B.
- **7.32% of the full screen changed.** The bottom row, `Diff`, highlights pixels with different values.
  The changes in position and shade of blue affected 24,106 of the 329,160 pixels.

[Reference PNG](examples/design-review/reference.png) · [Candidate PNG](examples/design-review/candidate-before.png) · [Full diff](examples/design-review/before/diff.png) · [Metrics](examples/design-review/before/comparison.json)

The [sample report](examples/design-review/report.md) includes a third image made to match the reference.
Zero differing pixels show that the tool recognized this match.
[First check](#first-check) shows how to find out whether a real app creates exactly one task.

## Install

### 1. Add the plugin

Run the commands for your coding agent in a Mac terminal.
If you have already completed setup, skip to [First check](#first-check).

**Codex**

```bash
codex plugin marketplace add \
  https://github.com/Jimmy-Jung/mobile-qa.git
codex plugin add \
  mobile-qa@mobile-qa-marketplace
```

**Claude Code**

```bash
claude plugin marketplace add \
  Jimmy-Jung/mobile-qa
claude plugin install \
  mobile-qa@mobile-qa-marketplace \
  --scope user
```

### 2. Choose where to save results

A review produces screenshots, recordings, and comparison images.
Choose an **existing folder** allowed by your project’s storage policy.

- In **Codex**, invoke the installed Mobile QA `setup` skill.
- In **Claude Code**, run `/mobile-qa:setup`.

On later runs, the plugin checks that the same volume is mounted and the folder is writable before reusing it.

### 3. Verify the installation

Run the following commands from the **plugin root**.
This is the installed Mobile QA folder containing both `plugin.json` and `requirements.txt`.
If you need help finding it, ask the agent to locate the plugin root from the installed Mobile QA setup skill.

Use Python 3.11–3.13 to install the [dependencies](requirements.txt) and compare the installed files with the release inventory.

```bash
python3 -m pip install \
  -r requirements.txt
python3 -B scripts/doctor.py \
  --release-only
```

`"release": "verified"` means the installed files match the inventory.

### 4. Prepare your target

**Comparing two PNGs?** Run the [sample comparison](examples/design-review/report.md#직접-비교-실행) to reproduce the numbers above.
You can do this without connecting a device.

**Testing the app?** Choose the target you plan to use and run its readiness check.

**Physical iPhone, iPad, or Android device**

Install Node.js 22.12+ and the `agent-device` command-line tool separately.

- **iOS** — Pair the device, enable Developer Mode, and prepare a signed test runner.
- **Android** — Authorize the ADB debugging connection on the device.

```bash
python3 -B scripts/doctor.py
```

**[iOS Simulator](skills/mobile-device-qa/references/simulator.md)**

Capture the screen with Xcode’s `simctl`.
Use existing UI tests, xcui, AXe, or computer use to control the interface.

```bash
python3 -B scripts/doctor.py \
  --simulator
```

**Android Emulator**

Use [Android CLI](https://developer.android.com/tools/agents/android-cli) and ADB.
Without the CLI, run the checks supported by ADB and your existing tests.

```bash
python3 -B scripts/doctor.py \
  --emulator
```

**Reading the result**

- `ready` — The tools and storage checked for your mode are available.
- `needs_setup` — Check the volume and the folder’s write permissions.
- `needs_dependencies` — Install the missing tools for this mode.

Review `warnings` for versions that differ from those tested.
Even with `ready`, check the device connection, installed app build, and login state before you start.

<details>
<summary>Using existing commands with agent-device 0.22</summary>

- Remove `--foreground` from `open`.
- Native `.ad` replay and `test` require `@agent-device/replay`.
- Maestro YAML requires `@agent-device/maestro`.

See [CLI compatibility](skills/mobile-device-qa/references/agent-device.md#cli-호환성) for version differences.

</details>

## First check

### Add one task and check it again

To try the earlier example in a real app, open a project with a task list.
Use a test account that allows you to add and remove items.
Adapt the device and button name in this request to your app.

> Use `mobile-device-qa` on the connected Android test device.<br>
> Keep the current session and leave the code unchanged.
>
> 1. Tap New task and create one item with a unique test name.
> 2. Leave the list, return, and check that exactly one item has that name.
> 3. Delete only the item you just created. Reopen the list and confirm it is gone.
>
> Include screenshots taken after creation and after returning to the list, plus a GIF of the interaction.

The unique name distinguishes this item from existing data.
Reopening the list catches tasks that appear only briefly after creation.

**If the connection drops, check the list before retrying.**
The app may have completed the action before the tool lost the response.
[Case 4](#case-4-should-you-retry-a-failed-add) shows how a retry could create a duplicate.

### Test accounts

Reuse a valid session when possible.
Review the [storage policy](SECURITY.md) before saving credentials.

[test-accounts](skills/test-accounts/SKILL.md) stores credentials in **plaintext JSON** on the Mac.
The agent reads them and passes them to ordinary input tools. Values may remain in the agent’s tool history.

<details>
<summary>More requests for filters, Simulator QA, and design fixes</summary>

**Filter persistence**

> Keep the current Android session.<br>
> Select Incomplete from a list containing both completed and incomplete items.<br>
> Open a detail screen and return.<br>
> Check the selected filter and which items are visible.

**Simulator review**

> Use existing UI tests or screen controls and simctl on the specified iOS Simulator.<br>
> Compare the search screen with the attached Figma frame.<br>
> Include overlays, a diff, and a GIF in the report.<br>
> Ask me only for login steps that need manual input.

**Fix and verify on iPhone**

> Compare the new build with the attached Figma frame at matching size, scale, theme, fonts, and content.<br>
> Fix only the button layout.<br>
> Rebuild and reinstall, then capture the same screen and show the original and final results side by side.

Functional checks can run without Figma. If UI automation is unavailable, manually navigate to the needed screen and continue with capture and comparison.

</details>

## Read the report

### What counts as a pass?

Start by checking **which device ran which build**.
A build is the copy of the app installed for the test.
If the device still runs an older build, the test cannot tell you whether your code change worked.

For the task example, the decisive observation is **how many items have the test name after you reopen the list**.

| Verdict | Observation |
|---|---|
| Pass | Exactly one item has the test name. |
| Fail | Two items have the test name. |
| Unverified | The tool accepted the tap, but the list could not be checked again. |
| Preparation required | The target build or an account that allows adding tasks is missing. |

Use screenshots to read the names and count the items. Use the GIF to verify the sequence of leaving and returning.
Confirm removal separately after deleting the test item.

> Keep `report.md` and its `assets/` folder together when sharing.
> Image links are relative to the report, so moving the Markdown file alone breaks them.

### How do you interpret a screen difference?

1. **Match the capture conditions.** Size, scale, theme, fonts, and list data can all affect the result.
   Recapture if they differ.
2. **Locate the change.** Overlay the candidate on the reference at 25%, 50%, and 75% opacity.
   A shifted button like the one above has a double outline at 50%.
3. **Count changed pixels.** Exit code 0 from the [comparison tool](skills/mobile-device-qa/scripts/compare_screenshots.py) means the calculation completed.
   Read `changed_pixels` in the result to see how many pixels differ.

### Recheck the next build

A **regression test** checks whether a change broke something that previously worked.
After fixing duplicate tasks, start the next build with the same account and screen, add one task, and count the matches after returning.

<details>
<summary>Use previous records to plan checks and validate a report in 0.5.0</summary>

The [planning and report tools](skills/mobile-device-qa/references/evidence.md) read saved records.
Run the device interactions separately.

**Before testing**, set `PROJECT_DIR` to the app project directory and run this from the plugin root.

```bash
QA=skills/mobile-device-qa/scripts/qa_evidence.py
python3 -B "$QA" plan \
  --project "$PROJECT_DIR"
```

`plan` locates past failures and verified procedures.
Check that the starting state and screen structure still match your current build before reusing a procedure.

**After testing**, set `REPORT` to the final Markdown file path in the same shell.

```bash
python3 -B "$QA" check \
  "$REPORT"
```

`check` inspects local links and attachments.
`builds: not_checked` means the check skipped build verification.

**If you recorded the run**, set `RUN_JSON` to the [local run record](skills/mobile-device-qa/references/evidence.md).

```bash
python3 -B "$QA" check \
  "$REPORT" --run "$RUN_JSON"
python3 -B "$QA" matrix \
  "$RUN_JSON"
```

The first command compares file hashes and build labels. The second prints a verdict table by device and orientation.
Even with `matched`, review the images and check that private information is masked.

</details>

## Device cases

The task list above illustrates how to compare outcomes.
These four cases come from previous device tests. Each shows which additional observation helped narrow down the cause.

1. [Why video disappeared with Control Center open](#case-1-a-black-screen-that-resisted-reproduction-for-a-year)
2. [How to tell whether a new build introduced a defect](#case-2-telling-whether-your-own-change-broke-it)
3. [What logs reveal when an installed app cannot be found](#case-3-finding-a-cause-that-is-not-on-screen)
4. [How to avoid a duplicate after a failed command](#case-4-should-you-retry-a-failed-add)

### Case 1. A black screen that resisted reproduction for a year

An iPad learning app received 8 reports of a black screen with audio and 26 reports of playback stopping after a second. **Only the black screen could be reproduced and compared across builds.**

**The key was to resume playback before closing Control Center.**

1. Enable background playback in the app and start a lesson.
2. Open Control Center and pause from Now Playing.
3. Resume with Control Center still open and check whether the video stays visible.

With Control Center open, the app remained visible but no longer received input directly (`UIApplicationState.inactive`).
The player treated this state as a move to the background and detached the layer that displayed the video.
Audio continued while the screen went black.

Five commits over eighteen months had widened the conditions for detaching the layer.

Compare the two builds from the moment playback resumed. On the same iPad Pro, the original build showed a black screen for about eight seconds until Control Center closed. The fixed build kept showing video.

![Diagram redrawn from device recordings and logs. On resume the original build loses video but keeps playing audio. The fixed build retains video.](docs/figures/mqa-05-resume.en.svg)

The team reverted the four edits in the same working tree for the baseline, used identical diagnostic logging in both builds, then restored the changes and checked the diff.

The [full timeline in Korean](docs/figures/mqa-03-case.svg) summarizes a private report. The original recordings and source code are private.

| Condition | Result |
|---|---|
| Original build, 8th-generation iPad | Unattended automation reproduced the video layer detaching on resume. |
| Fixed build, iPad Pro 11 (M5) | Video stayed visible in all three recorded runs. No detach events appeared in the logs. |
| Fixed build, app switch | Picture in Picture (PiP) started about 0.15 seconds after the app became inactive. The video stayed attached. |
| Background without PiP | Unverified. This path was not run. |
| Playback stopping after one second | Unverified. The symptom could not be reproduced on the original build. |

### Case 2. Telling whether your own change broke it

After a package restructure and a change to playback input order, 10 of 12 checks passed.
**Did this change introduce both failures?**

The team built the previous commit separately and repeated the actions.

- **Build identity** — Compare executable hashes to distinguish the installations.
- **Starting state** — Sign in to the same account after each install on the same device and reopen the same lesson.
- **Gesture** — Match the coordinates and duration of each gesture.

The controls disappeared after about three seconds.
An earlier tap could toggle their visibility, so the tester waited four seconds before each attempt.

| Initial failure | Comparison |
|---|---|
| A network error on one of two long seeks | Five attempts at each of two coordinates produced zero errors on either build. The cause remains unknown. |
| The End button for section repeat ignored taps | All five tap methods failed on both builds. The defect predated the change. |

The two findings called for different follow-up.
The network error needed further evidence if it recurred. The End button could be classified as an existing defect.

### Case 3. Finding a cause that is not on screen

The share screen asked the user to install two messaging apps already on the device.
Sharing by SMS showed “unsupported URL.”

The app uses the **URL scheme**, the first part of an address, to decide which app should handle a link.
For example, a text message link starts with `sms:`.
Repeating each action with the device console attached showed what happened during lookup and launch.

| Path | What the logs explained |
|---|---|
| Messenger A | `not allowed to query for scheme`. The scheme was 55th of 58, beyond the limit of 50 that applied to this build. |
| Messenger B | The same limit applied. The store navigation about five seconds later was a web SDK fallback. |
| SMS | The app missed `sms` in its external scheme check. The WebView tried to open it and returned `-1002`. |

The first fix still showed an installation prompt when the user cancelled the system dialog. After a second fix, all three paths passed on the same device. Neither error appeared in the logs and the accessibility tree contained no mistaken prompts.

**One issue remained.** The web SDK could still navigate to the store while the dialog was open.

### Case 4. Should you retry a failed add?

A tool reported a connection error while adding a favorite. The item was already visible. Checking the list before retrying prevented a duplicate.

The app also stayed busy and rejected further requests. Its code waited after every write for a callback the SDK sent when it **reread the list**. An accepted write could leave the app waiting indefinitely.

After the fix, the tester grouped six actions into three checks.

1. Add one item, then immediately add a second.
2. Return to the list, remove one item, then remove the other.
3. Reopen the list and confirm that both test items are gone.

These checks confirmed **request acceptance and list updates**.

- SDK completion and server persistence still need separate evidence.
- Capture latency prevented checking the brief notification and exact timing.
- The text input connection failed before the label could be edited.

## Tools and limits

In the task example, tapping the button and seeing one new item are separate observations.
Each tool contributes a different part of the check.

- **Codex or Claude Code** interprets the request and follows the project's editing and build procedures within the authorized scope.
- **Mobile QA** uses the [QA procedure](skills/mobile-device-qa/SKILL.md) to identify the build, set expectations, and decide what to observe after each action.
- **[`agent-device`](skills/mobile-device-qa/references/agent-device.md)** taps controls and reads screen state on supported devices.

<details>
<summary>agent-device commands by task</summary>

- **Choose a target**<br>
  Use `devices`, `session`, and `capabilities` and verify the installed build.

- **Check behavior**<br>
  Use `snapshot`, `press`, and `fill`, then check the resulting state with `wait` and `is`.

- **Leave and return**<br>
  Use `open`, `home`, `orientation`, and `alert` for supported deep links, rotations, and permission dialogs.

- **Compare screens**<br>
  Capture with `screenshot` and `record`. Export a Figma reference when needed and [compare the PNGs](skills/mobile-device-qa/references/design-review.md).

- **Investigate causes**<br>
  Correlate `logs` and `network` with the action. Use measured performance data from `perf` or `trace`.

- **Check regressions**<br>
  Run `batch`, `replay`, and `test` under the same conditions. Keep [reusable flows](skills/mobile-device-qa/references/reusable-flows.md) with their preconditions.

</details>

### Choosing tools for Flutter

Start with the target platform's tools and existing project tests.

- Consider [Maestro](https://docs.maestro.dev/get-started/supported-platform/flutter) for shared flows.
- Consider [Patrol](https://patrol.leancode.co/documentation/native/overview) when crossing between Flutter and system UI.

See [tool roles](skills/mobile-device-qa/SKILL.md#역할별-도구-선택), [selection criteria](skills/mobile-device-qa/references/tool-selection.md), and [the six workflows](docs/operations.en.md#agent-device-capabilities-and-plugin-responsibilities).

### Where more evidence is needed

- **Server persistence** requires reading the same record back. `network` sees HTTP(S) information in app logs. Capturing missing traffic or altering responses requires additional tooling.
- **Physical sound, vibrations, and cable connections** require a person or external equipment. `audio probe` covers virtual-device audio routed through the browser or host.
- **Protected content and system UI** can limit observation. DRM may black out a capture. XCTest may grant paste access automatically, preventing the prompt from appearing.
- **Performance and other targets** need their own measurements. Recording FPS cannot establish app rendering speed. Simulator results apply only to that environment.

See [platform and Maestro limits](docs/operations.en.md#limits-and-checks-that-need-other-evidence) and [ten workflow candidates](docs/workflow-extensions.en.md), including AirDrop imports, push notifications, QR scans, and audio. Treat a candidate as verified only within the scope demonstrated in the target app.

<details>
<summary>Background · Why check AI-generated screens again?</summary>

A list can open normally even when its filter runs backward or a button is several pixels out of place. Compare the point at which each process below requests a fix and checks the next capture.

![One review relies on memory. The other captures under matching conditions, compares with a reference, and recaptures after an authorized fix.](docs/figures/mqa-01-loops.svg)

![Scenarios test behavior, overlays reveal layout differences, and pixel metrics quantify small discrepancies.](docs/figures/mqa-02-evidence.svg)

These studies provide context for reviewing AI output. None measured Mobile QA's time savings or defect detection rate.

![In the 2025 Stack Overflow survey, 66% cited almost-correct results, 45.2% reported longer debugging, and 33% trusted AI accuracy.](docs/figures/mqa-chart-01-ai-slop.png)

- [Stack Overflow 2025](https://survey.stackoverflow.co/2025/ai) had more than 49,000 respondents overall. The percentages refer to individual survey questions. [Chart data](docs/figures/data/ai-slop-survey.csv)
- In [METR's randomized trial](https://metr.org/blog/2025-07-10-early-2025-ai-experienced-os-dev-study/), 16 experienced developers worked on 246 issues. Tasks took 19% longer when AI tools were allowed. Participants estimated a 20% speedup.
- [GitClear 2025](https://www.gitclear.com/ai_assistant_code_quality_2025_research) analyzed 211 million changed lines over 2020–2024. Its public summary reported an eightfold increase in duplicate blocks of five or more lines during 2024 and a 39.9% drop in moved lines.
- [DORA 2025](https://research.google/pubs/dora-2025-state-of-ai-assisted-software-development-report/) surveyed about 5,000 technology professionals. AI adoption was associated with higher throughput as well as more change failures, rework, and recovery time.

The original review on 2026-10-23 used public primary sources for Stack Overflow and METR and public summaries and coverage for GitClear and DORA.

</details>

[Operations guide](docs/operations.en.md) · [Commands](https://oss.callstack.com/agent-device/docs/commands) · [Profiling](https://oss.callstack.com/agent-device/docs/debugging-profiling) · [Known limitations](https://oss.callstack.com/agent-device/docs/known-limitations) · [Maestro support](https://oss.callstack.com/agent-device/docs/run-maestro-flows)

JunyoungJung · 2026-12-16 · v0.5.0 · [MIT](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
