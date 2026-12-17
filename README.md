![Scubadive — Voice and screen control for Windows. Review clicks or let them run.](docs/brand/social-preview.png)

**[Download for Windows x64](https://github.com/forkbeard-labs/Scubadive/releases/latest/download/Scubadive-Setup-x64.exe)** · [Release notes and checksum](https://github.com/forkbeard-labs/Scubadive/releases/latest) · [Use Ollama](#use-ollama) · [Live mode](#live-mode-experimental) · [Run from source](docs/windows.md#run-from-source)

# Scubadive

Scubadive is an open-source Windows desktop assistant. Say or type what you want and it points the way or does it for you, with its own cursor, while you watch. Move the mouse to take over at any time. Built-in commands such as `Click File`, `Press Ctrl+S` or `Open Notepad` work offline with Windows accessibility data and local English text recognition. **No account, API key or AI model required.** Add a local or hosted vision model for natural-language tasks.

![With Auto clicks chosen, Scubadive finds Bookmark, glides its cursor to the target and clicks it. The dive log confirms the save.](docs/demo.gif)

*Control mode with a sample dive log, recorded on an isolated X11 desktop using the local text recognizer. The Windows version also includes accessibility lookup, speech input and a global shortcut.*

## Get started on Windows

1. **Install.** Run [Scubadive-Setup-x64.exe](https://github.com/forkbeard-labs/Scubadive/releases/latest/download/Scubadive-Setup-x64.exe) on Windows 10 22H2 or Windows 11 x64. The per-user installer bundles Python, Qt and English OCR. The executable is unsigned, so Windows may show a publisher warning. [Check the download](docs/windows.md#verify-the-installer) before running it.
2. **Practice.** Open **Scubadive** from Start. Choose **Try task**, **Approve text**, then **Approve click**. Only the [built-in practice log](docs/practice.png) changes.
3. **Try a real task.** Open a blank Notepad document. In **Control**, enter `Type Hello`, choose **Review action**, then click inside Notepad during the three-second countdown. Check the preview and choose **Approve once**. Look for `Hello` in Notepad.

## Choose how much runs on its own

In **Control**, pick a run level. Scubadive remembers it for your user account.

| Run level | What happens |
| --- | --- |
| **Review each step** (default) | Every input waits for **Approve once**. |
| **Auto clicks** | Clicks, double clicks and right clicks run after the cursor reaches the target. Typing, keys, shortcuts and scrolling still ask. |
| **Run automatically** | Every step runs on its own, like a live session. |

At every level, Scubadive stops and asks before a step that the model marks as sending, posting, deleting, buying or changing account settings, and before `Alt+F4`, `Ctrl+W`, `Ctrl+Q`, `Ctrl+Enter` and `Shift+Delete`. Shortcuts that open the Run dialog, Task Manager or the lock screen are never sent. Guide never sends input.

Scubadive's cursor glides to each target so you can follow along. Choose **Slow**, **Normal**, **Fast** or **Instant cursor** to set how long it takes. Scubadive borrows your pointer only while a task runs and puts it back where you left it when the task ends, unless you took over. On Windows, Scubadive's own panels and cursor are kept out of screenshots, so they stay visible while it looks and acts.

## Take over, correct and end

- **Take over.** Move the mouse, click, scroll or press a key and Scubadive pauses before the next step. The application still receives your input. Choose **Resume** and Scubadive looks at the screen again before it continues.
- **Correct it.** While paused, press **Ctrl+Alt+Space**, type or say what should change, then choose **Resume**. With a vision model, the correction goes into the next request.
- **End the dive.** Press **Esc** twice, or choose **End**. **Stop** ends the current task. Neither can undo a completed action.

**Stay nearby.** A mistaken click can submit a form or delete data. Watch the task and verify the result.

## Dives and follow-ups

With a vision model, finished tasks stay in the current dive. Ask a follow-up such as “Now save it as Reef” and the model receives up to six earlier tasks and their answers. Choose **End dive**, switch tabs or close Scubadive to forget them.

## What can I say or type?

| Mode | Example | Result |
| --- | --- | --- |
| Practice | `Save a note: Turtle at 12 m` or `Clear note` | Rehearse approvals without capturing the screen or sending desktop input. |
| Guide | `Show File` or `Find Save as` | Highlight one visible label. Click it yourself. |
| Control | `Click File`, `Double click Report` or `Right click Recycle Bin` | Click a control by its name. |
| Control | `Type Hello`, `Press Tab` or `Press Ctrl+S` | Send text, one key or one shortcut to the focused app. |
| Control | `Scroll down` or `Scroll up` | Scroll three ticks at the center of the main display. |
| Control | `Open Notepad` | Open Start, search and launch the top result. One approval covers all four inputs. |

Without a model, give one literal command at a time. Scubadive looks up the name through Windows accessibility first, then reads the screen with Tesseract. Supported keys include Enter, Tab, Space, Backspace, Delete, the arrows, Home, End, Page Up, Page Down, Esc, Win and F1 to F12. Shortcuts combine Ctrl, Alt, Shift or Win with one key. Labels must be unique. Try a longer label for repeated text.

## Talk to Scubadive

- **Hold Ctrl+Alt+Space** and speak, then release. This works mid-task too, and pauses the task first. Click the shortcut in the panel's header to switch to **Ctrl+Space**, as in Skydive.
- Or select **Mic**, then **Finish recording**. Recording stops after 15 seconds.

Transcripts appear in the request field for you to check. Turn on **Run voice requests at once** to start them right away instead. When a request came by voice, **Read answers aloud** speaks the final answer with the offline Windows voice.

**Hands-free.** Turn on **Hands-free: keep listening** to talk to Scubadive without touching anything. While Guide or Control is open, Windows speech recognition keeps listening on your computer:

| Say | During a task |
| --- | --- |
| “Stop” or “Pause” | Pause before the next step. |
| “Continue” or “Keep going” | Resume after a fresh look. |
| “Go ahead” or “Do it” | Approve the step on screen. |
| “End the dive” | End the dive. |
| Anything else | A correction. Scubadive drops the step it planned and looks again. |

Between tasks, start with the wake word: “Scuba, open Notepad”. Scubadive says when it needs approval, when it pauses and the final answer, and ignores what it hears while it speaks. Recognition is offline and less accurate than a hosted service. See [Windows troubleshooting](docs/windows.md#troubleshooting) for microphone, shortcut and launch issues.

## Use Ollama

For natural-language tasks, install [Ollama](https://ollama.com/download/windows) and download a local **vision** model separately. Check the installed names with `ollama list`.

1. Start Ollama and open **Scubadive with Ollama** from the Windows Start menu. From source, double-click **Start with Ollama.cmd**.
2. Choose a model if prompted. Scubadive queries `127.0.0.1:11434`, checks for vision support and uses Windows speech. This shortcut ignores provider environment variables.
3. In **Guide**, ask “Where is the Start button?” with the taskbar visible. Click the marked control and Scubadive shows the next step on its own. **Next step** works too.

In **Control**, the model receives the task, its earlier steps, any corrections, a fresh screenshot, a smaller image of the screen before its last step and up to 80 visible controls with their names and positions. It can answer with one step or a short sequence of up to three, such as clicking a field, typing and pressing Enter. Only the first step in a sequence may target the screen. Scubadive waits for the screen to settle before it looks again. A task ends on a final answer, rejection, error, **End**, or after 20 inputs. Models can make mistakes. Watch the task and verify the result.

A large model can take minutes to load. Scubadive allows five minutes between reads from local models and asks Qwen3 on Ollama for JSON with thinking off. If a request times out, check `ollama ps` and available memory.

## Live mode (experimental)

Live mode is the closest match to Skydive. A realtime model keeps one session open for the whole dive. It sees the screen as it changes, hears you while **Hands-free** is on, answers out loud and acts through the same run levels, review, takeover and desktop checks.

```powershell
$env:SCUBADIVE_REALTIME_MODEL = "gpt-realtime"
uv run --locked --python 3.12 python -m scubadive
```

Provide `OPENAI_API_KEY` through your environment. Scubadive connects to the Realtime WebSocket at the same base URL and sends a new screenshot of every display at most once a second while the model is working and the screen is changing. With Hands-free on, your microphone streams to the provider for the whole dive. Use headphones so the model does not hear itself. API fees apply.

To check an endpoint without touching your desktop, run `uv run --locked python tools/provider_check.py` with the same variables. It asks the vision model and the live session to click a Save button on a drawn screen and reports whether they hit it and whether the live model answered out loud.

Live mode follows the OpenAI Realtime protocol. Tests check every event it sends or reads against the official OpenAI Python SDK's models and run whole sessions against a local stand-in server, including on a Windows desktop in CI. It has not yet been run against the live service.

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

- **Local by default.** Scubadive processes speech, screenshots and accessibility data locally by default and does not save task logs, recordings or screenshots to disk.
- **Check where your screen goes.** With a vision model enabled, starting Guide or Control sends **every display**, the names of visible controls, the task, its steps, corrections and earlier tasks in the dive to the configured server **before the first action**. Close private windows and notifications first. A configured speech model receives the recorded audio even in Practice. Providers may retain data. Stopping cannot recall requests.
- **Use a regular desktop account.** Avoid elevated windows, terminals, passwords, purchases and sensitive tasks. Scubadive sends real desktop input. Screen content can mislead a model.
- **What Scubadive watches.** During Control, it watches for manual input to pause the task, without logging keystrokes. In Guide, it watches only for a click near the marker. It checks focus and visual changes before acting. Animations may cause a stop, and small changes can go undetected.
- **All displays.** Scubadive sees and acts on every connected display. Its panel appears on the display it is working on.
- **Hands-free listening.** With Hands-free on, the microphone stays open while Guide or Control is selected. Windows recognizes speech on your computer, and Scubadive keeps no recordings. In Live mode, the microphone audio streams to the provider instead.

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
