# From Skydive to Scubadive

## Evidence

The research goal was to identify what a user can do and design an independent implementation. The network here denied direct access to [OpenAI's announcement](https://openai.com/index/meet-skydive/). The [interaction guide](https://learn.chatgpt.com/codex/features/skydive) is also linked by a secondary source. Neither page was used as direct evidence. These reports describe a Mac experience and do not establish the original service architecture or its current platform availability.

| Public source consulted | Observation and relevance |
| --- | --- |
| [OpenAI Codex issue 68164](https://github.com/openai/codex/issues/68164) | A user describes a floating instruction field and a keyboard focus problem while screen sharing. Keep the composer separate from a non-activating review window. |
| [Issue 68457](https://github.com/openai/codex/issues/68457) and [issue 68254](https://github.com/openai/codex/issues/68254) | Users describe a launcher shortcut, microphone control and voice failure states. Offer both speech and editable text. |
| [Issue 68138](https://github.com/openai/codex/issues/68138) | A user reports that physical input interrupts control. Treat manual input during review as a signal to stop. |
| [Issue 68349](https://github.com/openai/codex/issues/68349) | A user discusses the Mac launch and requests Linux support. Scubadive prioritizes Windows based on the project request. |
| [Valen Team implementation notes](https://github.com/Valen-Team/open-skydive/blob/main/docs/observations.md) | Secondary account of guidance overlays, redirection, ongoing observation and input handoff. Their implementation details are not evidence of OpenAI's internal protocol. |
| [Freefall overview](https://github.com/walidboulanouar/freefall) | Independent example of a visual planner that emits a restricted action vocabulary and supports different providers. |

No OpenAI application binaries, private interfaces, proprietary prompts, models, artwork or third-party implementation code are included. The specific model, training process, streaming protocol and safety mechanisms behind Skydive are unknown here.

## Design

1. **Request.** The floating Qt composer accepts text or records a short WAV. Local Windows speech or an optional transcription endpoint returns editable text. Practice uses a deterministic in-app note task.
2. **Observation.** After a countdown, the composer and review panel hide. Qt captures the primary display. The physical dimensions stay attached to the resized image for conversion back to desktop coordinates.
3. **Planning.** Local label matching uses Tesseract with bundled English data on Windows and X11. The optional vision planner receives the task, completed steps and one current image. Both routes share a strict action validator in [actions.py](../src/scubadive/actions.py). Guide allows only a point or a final answer.
4. **Review.** The panel previews each step and marks pointer targets with a ring. By default the user approves each input. The optional Control setting schedules clicks after a short preview. A saved user preference controls this behavior independently of the planner. The controller consumes a pending proposal once. Each timer and background result carries a task generation so cancelled work cannot authorize a later input.
5. **Execution.** Control checks focus, display dimensions, approximate frame similarity and a crop around the target. On Windows it uses SetCursorPos and SendInput, with Unicode text encoded as UTF-16 units. A new model step gets a new observation. There is no shell tool, clipboard tool or unattended mode.

The interaction is turn-based. It omits full-duplex speech, continuous video, independent cursors, complex gestures, background execution and unattended autonomy. Recognition, visual targeting and the focus of an individual field inside a window are fallible. The Windows foreground check identifies a window and process, not a specific text box.
