# Scubadive

A Windows desktop assistant you can talk to or type into. Find a control on screen, follow a visual guide, or approve a mouse or keyboard action. Scubadive starts locally and works without a model or an API key.

![Scubadive reviewing a step in the built-in practice log](docs/practice.png)

This is an independent, MIT-licensed prototype inspired by OpenAI Skydive. See [research and design](docs/research.md) for sources, design decisions and differences.

## Start on Windows

Target platform is Windows 10 22H2 or Windows 11, x64. Use a regular desktop account. Keep the target app on your **primary monitor** and avoid elevated windows.

1. Extract the whole project to a writable folder. Double-click **Start Scubadive.cmd**.
2. If needed, the launcher offers to install [uv](https://docs.astral.sh/uv/getting-started/installation/) with Windows Package Manager. It uses uv to get Python 3.12 and the locked packages in a project-local environment. First launch needs internet.
3. In **Practice**, press **Try task**, **Approve text**, then **Approve click**. This changes only the in-memory sample dive log.
4. Open a blank Notepad document. In **Control**, enter `Type Hello`, choose **Review action**, and click inside Notepad during the three-second countdown. Check the preview, then choose **Approve once**. The text should appear in Notepad.

If you prefer PowerShell or need console diagnostics, run these commands from the project folder. Skip the first line if uv is installed. Reopen PowerShell after installing it.

```powershell
winget install --exact --id astral-sh.uv
uv run --locked --python 3.12 python -m scubadive
```

**Ctrl+Alt+Space** brings back the panel on Windows or stops a live task. A busy shortcut is reported in the title bar. **Stop** discards pending steps. During Control review, any key (including Esc), a scroll or a click outside the panel also cancels. Input still reaches the other application. Stopping cannot undo an action already sent.

## Using it locally

| Mode | Try | What happens |
| --- | --- | --- |
| Practice | `Save a note: Turtle at 12 m`, `Clear note` | Rehearse approval using a sample log without screen capture or desktop input. |
| Guide | `Show File`, `Find Save as` | Find a unique visible text label and show a click-through ring. You perform the action. |
| Control | `Click File` | Review the detected position before one left click. |
| Control | `Type Hello`, `Press Tab` | Send printable text or one key to the focused application. |
| Control | `Scroll down`, `Scroll up` | Scroll three ticks over the center of the main display. |

Keys are Enter, Tab, Space, Backspace, arrows and Esc. Local commands are literal and run one at a time. The bundled English Tesseract engine matches whole words on one line and rejects ambiguous labels. For an absent or duplicate match, try a longer unique label. The primary screen is sampled at up to 1440 pixels on the long edge. Small or stylized text may be missed.

**Mic** starts a recording. Press **Finish recording** or wait up to 15 seconds. Edit the transcript before starting. Windows uses the installed System.Speech dictation engine via Windows PowerShell 5.1. For recognition issues check microphone access for desktop apps, speech language features under Windows Settings, and the default input device. Typed commands work without speech. Install the [Microsoft Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) if Qt reports missing runtime DLLs.

## Optional natural-language tasks

**Ollama on Windows** — Open Ollama, then double-click **Start with Ollama.cmd**. Scubadive queries `127.0.0.1:11434`, selects the only local model or offers a choice, and checks for vision support before starting. This launcher uses local Windows speech and ignores provider environment variables. Try Guide with “Where is the Start button?” while your taskbar is visible.

A large model can take several minutes to load. Scubadive waits up to five minutes between reads on local model requests and requests JSON with thinking off for Qwen3 on Ollama. If the connection fails, check `ollama list` in PowerShell. If inference times out, check `ollama ps` and available memory. The regular launcher still works without a model.

### Manual configuration

Set a vision model to replace the literal planner in Guide and Control. The endpoint must accept OpenAI-compatible Chat Completions with image URLs containing base64 JPEG data and produce one JSON object per step. For example, with a compatible local vision server already running and its model installed, use PowerShell in the project folder.

```powershell
$env:SCUBADIVE_BASE_URL = "http://127.0.0.1:11434/v1"
$env:SCUBADIVE_MODEL = "qwen2.5vl:7b"
uv run --locked --python 3.12 python -m scubadive
```

For OpenAI, leave `SCUBADIVE_BASE_URL` unset, provide `OPENAI_API_KEY` through your environment, and set `SCUBADIVE_MODEL` to a vision model available to your account, such as `gpt-4.1-mini`. API fees may apply. To use hosted speech instead of Windows speech, set `SCUBADIVE_VOICE_MODEL` (for example `whisper-1`). A custom endpoint uses only `SCUBADIVE_API_KEY` when supplied, and must use HTTPS unless on loopback. Both models share one base URL. No .env file is loaded.

Try “Show me how to change the zoom” in Guide. Follow each marker, then press **Next step** to share the updated screen. In Control, each approval sends one input, then the planner gets a fresh screen to check the result. A task stops on a final answer, rejection, error, interruption or eight steps. Model output can be wrong. Verify the outcome yourself.

### Data and safety

- By default, screenshots and speech are processed locally. The app does not save a task log, recordings or screenshots to disk.
- With a vision model, starting Guide or Control sends the **entire primary screen**, task and step history to the configured server. The first submission is before any action approval. Close sensitive windows and notifications first. A voice model sends the recorded WAV to that server even in Practice. The provider may retain data. Stopping ignores late results but cannot recall requests.
- The model can propose only a small set of actions. Review the actual text, key or highlighted target. Screen content can mislead the model. Avoid terminals, passwords, purchases and sensitive workflows. Input goes to your real desktop. This is not a sandbox.
- Scubadive monitors input for takeover during Control and does not log keystrokes. It rechecks focus and visual changes before acting. These checks can reject animations or miss small changes. Do not switch windows mid-step.

## Development

```sh
uv sync --locked --python 3.12
uv run --locked pytest -q -rs
uv run --locked ruff check src tests
uv run --locked ruff format --check src tests
uv build
```

The test suite uses Qt offscreen and a loopback model fixture. A separate Windows CI check opens a disposable app and verifies a real click and text entry. See [Windows verification](docs/windows.md) for interactive checks. The [CI workflow](.github/workflows/check.yml) targets Windows and Ubuntu. The Linux X11 adapter is experimental and needs X11 libraries, a C compiler and Linux input headers. On Linux the mic requires a configured speech server. Wayland and macOS desktop control are unsupported.

Contributions are welcome. Include a regression test for changes to input validation, approval, cancellation or coordinate mapping. Use synthetic screens and transcripts in bug reports.

[MIT license](LICENSE) for Scubadive. Dependencies retain their own licenses, including [Qt for Python](https://doc.qt.io/qtforpython-6/licenses.html).
