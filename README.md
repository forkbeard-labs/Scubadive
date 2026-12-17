![Scubadive — Voice and screen control for Windows. Review clicks or let them run.](docs/brand/social-preview.png)

**[Download for Windows x64](https://github.com/forkbeard-labs/Scubadive/releases/latest/download/Scubadive-Setup-x64.exe)** · [Release notes and checksum](https://github.com/forkbeard-labs/Scubadive/releases/latest) · [Use Ollama](#use-ollama) · [Run from source](docs/windows.md#run-from-source)

# Scubadive

Scubadive is an open-source Windows desktop assistant. Say or type `Show File` to highlight a menu, or `Click File` to open it. You can review clicks or [let them run automatically](#automatic-clicks). Built-in commands use local English text recognition. **No account, API key or AI model required.**

![With Click automatically turned on, Scubadive finds Bookmark, marks the target and clicks it. The dive log confirms the save.](docs/demo.gif)

*Control mode with a sample dive log, recorded on an isolated X11 desktop using the local text recognizer. The Windows version also includes speech input and a global shortcut.*

## Get started on Windows

1. **Install.** Run [Scubadive-Setup-x64.exe](https://github.com/forkbeard-labs/Scubadive/releases/latest/download/Scubadive-Setup-x64.exe) on Windows 10 22H2 or Windows 11 x64. The per-user installer bundles Python, Qt and English OCR. The executable is unsigned, so Windows may show a publisher warning. [Check the download](docs/windows.md#verify-the-installer) before running it.
2. **Practice.** Open **Scubadive** from Start. Choose **Try task**, **Approve text**, then **Approve click**. Only the [built-in practice log](docs/practice.png) changes.
3. **Try a real task.** Open a blank Notepad document on your **primary monitor**. In **Control**, enter `Type Hello`, choose **Review action**, then click inside Notepad during the three-second countdown. Check the preview and choose **Approve once**. Look for `Hello` in Notepad.

## Automatic clicks

In **Control**, check **Click automatically** once. Enter a command such as `Click File`, select **Start task** and focus the target window during the countdown. Scubadive briefly marks each target and clicks it without asking. Typing, key presses and scrolling still require **Approve once**.

Automatic clicks start off. Scubadive remembers the setting for your user account across restarts, including when you switch between built-in commands and a vision model such as Ollama. Clear the checkbox to review every click again. Practice and Guide stay manual.

**Stay nearby.** A mistaken click can submit a form or delete data. Press **Ctrl+Alt+Space** to stop a live task or bring back the panel. After the countdown, **Esc**, any other key, scrolling or a click outside the Control panel also stops the task. The other application still receives that input. **Stop** discards pending steps. It cannot undo a completed action.

## What can I say or type?

| Mode | Example | Result |
| --- | --- | --- |
| Practice | `Save a note: Turtle at 12 m` or `Clear note` | Rehearse approvals without capturing the screen or sending desktop input. |
| Guide | `Show File` or `Find Save as` | Highlight one visible label. You can click through the ring. |
| Control | `Click File` | Left-click a label after approval or automatically if enabled. |
| Control | `Type Hello` or `Press Tab` | Send printable text or one key to the focused app. |
| Control | `Scroll down` or `Scroll up` | Scroll three ticks at the center of the primary display. |

Select **Mic** to speak. Choose **Finish recording** or wait up to 15 seconds, then edit the transcript before submitting. See [Windows troubleshooting](docs/windows.md#troubleshooting) for microphone, shortcut and launch issues.

Without a model, give one literal command at a time. Supported keys include Enter, Tab, Space, Backspace, the arrows and Esc. Tesseract looks for whole words on one line and rejects duplicate matches. Try a longer unique label for repeated text. Small or stylized labels can be hard to read because the longest screen edge is sampled at up to 1440 pixels.

## Use Ollama

For natural-language tasks, install [Ollama](https://ollama.com/download/windows) and download a local **vision** model separately. Check the installed names with `ollama list`.

1. Start Ollama and open **Scubadive with Ollama** from the Windows Start menu. From source, double-click **Start with Ollama.cmd**.
2. Choose a model if prompted. Scubadive queries `127.0.0.1:11434`, checks for vision support and uses Windows speech. This shortcut ignores provider environment variables.
3. In **Guide**, ask “Where is the Start button?” with the taskbar visible. Follow the marker, then choose **Next step** to send an updated screen.

In **Control**, the planner receives a fresh screen after each input. With automatic clicks enabled, it can click several targets in sequence without pausing for approval. A task ends on a final answer, rejection, error, interruption or after eight steps. Models can make mistakes. Watch the task and verify the result.

A large model can take minutes to load. Scubadive allows five minutes between reads from local models and asks Qwen3 on Ollama for JSON with thinking off. If a request times out, check `ollama ps` and available memory.

<details>
<summary>Configure an OpenAI-compatible vision or speech server manually</summary>

The vision endpoint must support Chat Completions with base64 JPEG image URLs and one JSON object per step. With a local server running, set the installed model name and run these commands from a source checkout in PowerShell.

```powershell
$env:SCUBADIVE_BASE_URL = "http://127.0.0.1:11434/v1"
$env:SCUBADIVE_MODEL = "qwen2.5vl:7b"
uv run --locked --python 3.12 python -m scubadive
```

For OpenAI, leave `SCUBADIVE_BASE_URL` unset, provide `OPENAI_API_KEY` through your environment and set `SCUBADIVE_MODEL` to a vision model available to your account, such as `gpt-4.1-mini`. API fees may apply. Set `SCUBADIVE_VOICE_MODEL` (for example `whisper-1`) for hosted speech.

Custom endpoints use only `SCUBADIVE_API_KEY` when supplied and require HTTPS except on loopback. Both models share one base URL. Scubadive does not load a `.env` file.

</details>

## Privacy and limits

- **Local by default.** Scubadive processes speech and screenshots locally by default and does not save task logs, recordings or screenshots to disk.
- **Check where your screen goes.** With a vision model enabled, starting Guide or Control sends the **entire primary screen**, task and step history to the configured server **before the first action**. Close private windows and notifications first. A configured speech model receives the recorded audio even in Practice. Providers may retain data. Stopping cannot recall requests.
- **Use a regular desktop account.** Avoid elevated windows, terminals, passwords, purchases and sensitive tasks. Scubadive sends real desktop input. Screen content can mislead a model.
- **Keep the target in focus.** During Control, Scubadive watches for manual input without logging keystrokes. It checks focus and visual changes before acting. Animations may cause a stop, and small changes can go undetected.

## Contribute

[![Windows and Ubuntu checks](https://github.com/forkbeard-labs/Scubadive/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/forkbeard-labs/Scubadive/actions/workflows/check.yml)
[![Windows installer](https://github.com/forkbeard-labs/Scubadive/actions/workflows/installer.yml/badge.svg?branch=main)](https://github.com/forkbeard-labs/Scubadive/actions/workflows/installer.yml)

See the [Windows build and verification guide](docs/windows.md) for source setup, installer builds and interactive checks. The [test workflow](.github/workflows/check.yml) runs on Windows and Ubuntu, including a live desktop test on Windows.

```sh
uv sync --locked --python 3.12
uv run --locked pytest -q -rs
uv run --locked ruff check src tests tools packaging/windows
uv run --locked ruff format --check src tests tools packaging/windows
uv build
```

The experimental Linux adapter requires X11 libraries, a C compiler and Linux input headers. Linux speech requires a configured transcription server. Wayland and macOS desktop control are unsupported.

[Report a bug](https://github.com/forkbeard-labs/Scubadive/issues) with synthetic screens and transcripts. Include a regression test with changes to validation, approval, cancellation or coordinate mapping.

Scubadive is an independent project inspired by OpenAI Skydive. Read the [research and design notes](docs/research.md) for sources and differences. Scubadive uses the [MIT license](LICENSE). [Third-party components](packaging/windows/Third-party.txt) retain their own licenses.
