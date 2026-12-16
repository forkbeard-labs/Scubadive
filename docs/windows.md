# Windows verification

Use an ordinary Windows 10 or 11 x64 account with a blank Notepad document on the primary screen. Close private apps and keep the model environment variables unset for these checks.

- **Launch** — Run Start Scubadive.cmd from a folder containing spaces. Check that the panel opens. Minimize it and press Ctrl+Alt+Space. If another program owns the shortcut, the header should say “Shortcut busy”.
- **Practice** — Approve the sample text, then stop before Save. No desktop input should occur. A new request must require a new approval.
- **Guide** — Try “Show File” with a unique English File menu visible. The marker should align with the menu. Click through the marker yourself. Repeat at 100%, 125% and 150% Windows display scaling.
- **Control** — Try “Type Reef” and focus Notepad during the countdown. Confirm the field stays unchanged until approval. Only one copy of Reef should appear. Repeat with “Press Tab” and “Click File”.
- **Takeover** — While reviewing a type request, press Esc or click outside the panel. No proposed text should arrive. Changing foreground apps or the target before dispatch must invalidate approval.
- **Voice** — Say “Type Hello”, finish recording, and check the editable transcript. It must not start a task by itself.
- **Failure paths** — With microphone access denied, check that typed requests remain available. Try an absent label and an ambiguous label. Neither should produce a click.

The launcher uses pythonw. To see diagnostic errors run `uv run --locked --python 3.12 python -m scubadive` from PowerShell. Never attach private screenshots, recordings, provider credentials or command history to a bug report.
