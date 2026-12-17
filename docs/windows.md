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
- **Shortcut busy** — Another program has registered Ctrl+Alt+Space. Close the conflicting program and restart Scubadive, or use the panel directly.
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

Use an ordinary Windows 10 or 11 x64 account with a blank Notepad document on the primary screen. Close private apps and keep the model environment variables unset for these checks.

- **Launch** — Run Start Scubadive.cmd from a folder containing spaces. Check that the panel opens. Minimize it and press Ctrl+Alt+Space. If another program owns the shortcut, the header should say “Shortcut busy”.
- **Practice** — Approve the sample text, then stop before Save. No desktop input should occur. A new request must require a new approval.
- **Guide** — Try “Show File” with a unique English File menu visible. The marker should align with the menu. Click through the marker yourself. Repeat at 100%, 125% and 150% Windows display scaling.
- **Control** — With **Click automatically** cleared, try “Type Reef” and focus Notepad during the countdown. Confirm the field stays unchanged until approval. Only one copy of Reef should appear. Repeat with “Press Tab” and “Click File”.
- **Automatic clicks** — Check **Click automatically**, restart Scubadive and confirm the setting stays on in Control. Try “Click File” with a unique File label visible. The menu should open once without approval. “Type Reef” should still pause for approval. Try another click and press Esc when the target ring appears. Confirm no click arrives. Clear the checkbox and verify that clicks pause again.
- **Takeover** — While reviewing a type request, press Esc or click outside the panel. No proposed text should arrive. Changing foreground apps or the target before dispatch must invalidate approval.
- **Voice** — Say “Type Hello”, finish recording, and check the editable transcript. It must not start a task by itself.
- **Failure paths** — With microphone access denied, check that typed requests remain available. Try an absent label and an ambiguous label. Neither should produce a click.

The source launcher uses pythonw. Run from PowerShell for console diagnostics. Never attach private screenshots, recordings, provider credentials or command history to a bug report.
