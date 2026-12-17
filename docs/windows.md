# Scubadive for Windows

## Verify the installer

Download `Scubadive-Setup-x64.exe` from the [official GitHub releases](https://github.com/forkbeard-labs/Scubadive/releases). In PowerShell, open the download folder and run this command.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\Scubadive-Setup-x64.exe
```

Compare the full hash to **Installer SHA-256** on the same release. Uppercase and lowercase letters are equivalent. If the hashes differ, discard the file. The checksum checks file integrity. The installer is unsigned.

The installer adds **Scubadive** and **Scubadive with Ollama** to the current user's Start menu. It installs under `%LOCALAPPDATA%\Programs\Scubadive` by default. Remove it through **Settings → Apps**. Ollama and any downloaded models are managed separately.

## Run from source

Extract the whole project to a writable folder. Double-click **Start Scubadive.cmd** or **Start with Ollama.cmd**. On first use the launcher offers to install [uv](https://docs.astral.sh/uv/getting-started/installation/) with Windows Package Manager. It downloads Python 3.12 and the locked dependencies into a local environment. This step requires internet access.

To run from PowerShell, install uv if needed with `winget install --exact --id astral-sh.uv`. Reopen PowerShell in the project folder and run `uv run --locked --python 3.12 python -m scubadive`. Add `--ollama` to select a local vision model.

## Troubleshooting

- **Microphone** — Windows uses System.Speech through Windows PowerShell 5.1. Check microphone access for desktop apps, the default input device and the installed speech language under Windows Settings. Typed input is always available.
- **Shortcut busy** — Another program has registered Ctrl+Alt+Space. Click the shortcut in the panel's header to try Ctrl+Space, close the conflicting program and restart Scubadive, or use the panel directly. Push-to-talk and corrections then work only from the panel.
- **Accessibility** — Built-in commands fall back to text recognition when an application exposes no accessible names or does not answer within 2.5 seconds. Elevated windows do not expose their controls to a normal process.
- **Spoken answers** — Read aloud uses the default Windows voice and audio output. Check Settings → Time & language → Speech.
- **Missing runtime DLLs** — If Qt reports a missing Visual C++ runtime, install the [Microsoft Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist).
- **Ollama connection** — Open Ollama, then run `(Invoke-RestMethod 'http://127.0.0.1:11434/api/tags').models.name` in PowerShell. Check vision support with `ollama show` followed by the installed model name.

## Build the installer

Use Windows x64, uv and [Inno Setup 6](https://jrsoftware.org/isinfo.php). Run the following from the repository root in PowerShell.

```powershell
uv sync --locked --no-dev --group packaging --python 3.12
.\.venv\Scripts\python.exe packaging/windows/build.py
$version = .\.venv\Scripts\python.exe -c "import importlib.metadata as m; print(m.version('scubadive'))"
& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" "/DVersion=$version" packaging/windows/installer.iss
```

PyInstaller creates the application directory in `dist\Scubadive`. Inno Setup produces `dist\Scubadive-Setup-x64.exe`. The [installer workflow](../.github/workflows/installer.yml) checks the actual per-user installation, shortcuts, OCR, window launch and uninstall on a disposable Windows runner.

For maintainers, a `vMAJOR.MINOR.PATCH` tag triggers publication. Update the version in `pyproject.toml`, refresh `uv.lock`, add `docs/releases/vMAJOR.MINOR.PATCH.md` and check CI on the release commit before pushing the matching tag. The release job downloads the tested installer, checks its SHA-256 and uploads the executable and checksum to GitHub Releases.

## Interactive verification

Use an ordinary Windows 10 or 11 x64 account with a blank Notepad document. Close private apps and keep the model environment variables unset for these checks.

- **Launch** — Run Start Scubadive.cmd from a folder containing spaces. Check that the panel opens. Minimize it and tap Ctrl+Alt+Space. If another program owns the shortcut, the header should say “Shortcut busy”.
- **Practice** — Approve the sample text, then stop before Save. No desktop input should occur. A new request must require a new approval.
- **Guide** — Try “Show File” with a unique English File menu visible. The marker should glide to the menu. Click it yourself. Repeat at 100%, 125% and 150% Windows display scaling.
- **Review each step** — Try “Type Reef” and focus Notepad during the countdown. Confirm the field stays unchanged until approval. Only one copy of Reef should appear. Repeat with “Press Tab”, “Press Ctrl+A” and “Click File”.
- **Run levels** — Choose **Auto clicks**, restart Scubadive and confirm the setting stays. Try “Click File”. The menu should open once without approval. “Type Reef” should still pause. Choose **Run automatically** and try “Type Reef” again. It should run without approval. Try “Press Alt+F4” and confirm it still asks.
- **Capture** — Start a task and watch the review panel while Scubadive reads the screen. With Windows 10 2004 or later, the panel and cursor stay visible and the task still succeeds.
- **Takeover** — Choose **Review each step**, start “Click File” and move the mouse while the step is shown. The panel should say Paused and nothing should be clicked. Choose **Resume** and confirm Scubadive looks again. Press Esc twice during another task and confirm the dive ends.
- **Corrections** — With a vision model, pause a task, press Ctrl+Alt+Space, type a correction and choose **Resume**. The next step should follow it.
- **Voice** — Hold Ctrl+Alt+Space, say “Type Hello” and release. Check the editable transcript. It must not start a task by itself unless **Run voice requests at once** is on. With a model, ask a question by voice and confirm the answer is read aloud.
- **Open an app** — Try “Open Notepad” and approve the four inputs together. Notepad should open.
- **Hands-free** — Turn on **Hands-free: keep listening**. Say “Scuba, type Hello” with Notepad focused, then say “Go ahead”. During another task, say “Stop”, then “Continue”, then “End the dive”. Confirm that background speech without the wake word does not change the request.
- **Model endpoint** — With the model variables set, run `uv run --locked python tools/provider_check.py`. It must print PASS. It sends one drawn screen to the provider and no input to the desktop.
- **Live mode** — With `SCUBADIVE_REALTIME_MODEL` and an API key set, and headphones on, turn on Hands-free and say “Open Notepad and type Hello”. The model should answer out loud, the steps should follow your run level, and moving the mouse should still pause it.
- **Several displays** — With a second display at 100% and the main display at 150%, try “Click File” on each display. The cursor and panel should appear on the display that holds the target. Repeat with the second display to the left of the main one.
- **Failure paths** — With microphone access denied, check that typed requests remain available. Try an absent label and an ambiguous label. Neither should produce a click.

The source launcher uses pythonw. Run from PowerShell for console diagnostics. Never attach private screenshots, recordings, provider credentials or command history to a bug report.
