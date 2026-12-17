# From Skydive to Scubadive

## Evidence

The research goal was to identify what a user can do and design an independent implementation. OpenAI announced Skydive on December 14, 2026. The network used for this research could not open [OpenAI's announcement](https://openai.com/index/meet-skydive/) or the press articles directly. The launch details below come from search summaries of the announcement, the [OpenAI Developer Community post](https://community.openai.com/t/meet-skydive-use-your-computer-at-the-speed-of-thought/1431315) and launch coverage, so treat them as secondary.

| Public source consulted | Observation and relevance |
| --- | --- |
| [Meet Skydive](https://openai.com/index/meet-skydive/) and the [community post](https://community.openai.com/t/meet-skydive-use-your-computer-at-the-speed-of-thought/1431315), via search summaries | Skydive in the ChatGPT app for Mac sees the screen as live video and acts with its own cursor and keyboard. Users type or talk and can switch between them in one session. User input takes priority: moving the mouse takes over and pressing Esc twice ends the session. Cursor speed is adjustable. |
| [VentureBeat](https://venturebeat.com/orchestration/openai-unveils-skydive-a-persistent-audio-visual-agent-that-controls-your-entire-computer-by-voice-in-near-realtime), [DataCamp](https://www.datacamp.com/blog/openai-skydive) and [TechStartups](https://techstartups.com/2026/12/14/openai-launches-skydive-letting-users-control-their-computers-with-voice-commands-via-chatgpt/), via search summaries | Coverage describes a persistent audio-visual agent, a default Control+Space shortcut, macOS Screen Recording and Accessibility permissions, pauses for review before sending messages or permanently deleting files, and no stored screen video or microphone audio. Speed claims of more than 10 times earlier computer use come from OpenAI and were not independently verified. Windows support was described as in progress. |
| [OpenAI Codex issue 68164](https://github.com/openai/codex/issues/68164) | A user describes a floating instruction field and a keyboard focus problem while screen sharing. Keep the composer separate from a non-activating review window. |
| [Issue 68457](https://github.com/openai/codex/issues/68457) and [issue 68254](https://github.com/openai/codex/issues/68254) | Users describe a launcher shortcut, microphone control and voice failure states. Offer both speech and editable text. |
| [Issue 68138](https://github.com/openai/codex/issues/68138) | A user reports that physical input interrupts control. Treat manual input as a signal to pause. |
| [Issue 68349](https://github.com/openai/codex/issues/68349) | A user discusses the Mac launch and requests Linux support. Scubadive prioritizes Windows based on the project request. |
| [Valen Team implementation notes](https://github.com/Valen-Team/open-skydive/blob/main/docs/observations.md) | Secondary account of guidance overlays, redirection, ongoing observation and input handoff. Their implementation details are not evidence of OpenAI's internal protocol. |
| [Freefall overview](https://github.com/walidboulanouar/freefall) | Independent example of a visual planner that emits a restricted action vocabulary and supports different providers. |

No OpenAI application binaries, private interfaces, proprietary prompts, models, artwork or third-party implementation code are included. The specific model, training process, streaming protocol and safety mechanisms behind Skydive are unknown here.

## How Scubadive compares

| Reported Skydive behavior | Scubadive on Windows |
| --- | --- |
| Live video of the screen | In Live mode, a new screenshot whenever the screen changes, at most once a second, streamed into a realtime session. Otherwise a fresh screenshot of every display per step, taken once the screen stops changing, a smaller image of the screen before the last step, and the names and positions of visible controls from Windows UI Automation. |
| Own cursor and keyboard, adjustable speed | A cursor that glides to each target at a slow, normal or fast speed, then real input through SendInput. Its panels and cursor are excluded from screenshots. |
| Runs actions on its own, pauses before sending or permanent deletion | Three run levels. In **Run automatically**, steps the model marks as sending, deleting, buying or changing settings, and a fixed list of closing, sending and deleting shortcuts, still wait for approval. |
| Moving the mouse takes over, Esc twice ends | Physical keys, clicks, scrolling or pointer travel pause the task. **Resume** looks again. Esc twice ends the dive. |
| Voice and text in one session, talk while it works | In Live mode, microphone audio streams to a realtime model that answers out loud and can be interrupted. Otherwise, Hands-free mode keeps the offline Windows recognizer listening during a dive: spoken corrections steer the task without pausing, and stop, continue, go ahead and end the dive control it. Scubadive speaks when it needs approval, pauses or finishes. Ctrl+Alt+Space push-to-talk and typing work too. |
| Persistent agent | A dive keeps up to six finished tasks as context for follow-ups until it ends. |
| Fast, multi-step actions | Models may return up to three inputs per request, such as click, type and Enter. Connections are reused and screenshots are compressed. |

| Sees the whole desktop | Every display is captured into one image, with mixed display scaling mapped per display. |

Not implemented: true video input, which public realtime APIs accept only as still images, and parallel or background cursors. Live mode's events are checked against the official OpenAI Python SDK's Realtime models and whole sessions run against a local stand-in server, but it has not been run against the live service. Without it, hands-free recognition uses the older offline Windows dictation engine. The speed of a local model will not match OpenAI's reported figures.

## Design

1. **Request.** The floating Qt composer accepts text, a held shortcut or the Mic button. Local Windows speech or an optional transcription endpoint returns editable text, which can also run at once. Practice uses a deterministic in-app note task.
2. **Observation.** After a short countdown, Qt captures every display into one image of the physical desktop. Its size and origin stay attached to the resized image for conversion back to desktop coordinates, including displays at negative coordinates. Built-in commands read text from a copy at logical resolution. On Windows, UI Automation lists enabled, uncovered controls of the foreground window and the taskbar within 2.5 seconds.
3. **Planning.** Built-in commands match an exact accessible name first, then English OCR. The optional vision planner receives the task, completed steps, corrections, earlier tasks in the dive, visible controls and one current image. Both routes share a strict action validator in [actions.py](../src/scubadive/actions.py). Guide allows only a point or a final answer. Sequences allow up to three Control actions, and only the first may target the screen.
4. **Review.** The panel previews each step and the cursor glides to the target. The run level decides whether a step waits for approval. Sensitive steps always wait. The controller consumes a pending proposal once. Each timer and background result carries a task generation, so paused or cancelled work cannot authorize a later input.
5. **Execution.** Control checks focus, display dimensions, approximate frame similarity and crops around each target before the first input of a step. Later inputs in a sequence check focus and that no takeover happened. On Windows it uses SetCursorPos and SendInput, with Unicode text encoded as UTF-16 units. After input, Scubadive waits for the screen to settle before the next observation. There is no shell tool or clipboard tool, and the Run dialog, Task Manager and lock screen shortcuts are blocked.

Recognition, visual targeting, accessibility data and the focus of an individual field inside a window are fallible. The Windows foreground check identifies a window and process, not a specific text box.
