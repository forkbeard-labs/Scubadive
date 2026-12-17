"""Qt application. Only the GUI thread owns tasks, approvals and screen capture."""

import sys
import time
from threading import Thread

from PySide6.QtCore import QRect, QSettings, QTimer, Signal
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from . import desktop
from .actions import MAX_STEPS, POINTER, SENDABLE, Problem, Stale, local
from .provider import Provider, ollama_models
from .ui import (
    Marker,
    Panel,
    Reef,
    Review,
    button,
    exclude_from_capture,
    label,
    logo,
    row,
    style,
)

EXAMPLE = "Save a note: Two manta rays at 18 m"
# How much runs without a click on Approve. Sensitive steps always wait.
LEVELS = {
    "review": "Review each step",
    "clicks": "Auto clicks",
    "all": "Run automatically",
}
# Cursor glide and the pause on the target before an automatic step, in milliseconds.
SPEEDS = {
    "slow": ("Slow cursor", 600, 300),
    "normal": ("Normal cursor", 300, 150),
    "fast": ("Fast cursor", 120, 60),
}
SESSION_MEMORY = 6
ESC_WINDOW = 1.5
RETRIES = 2
TAKEOVER = "Move the mouse or press Esc to take over. Esc twice ends the dive."


class Assistant(Panel):
    result = Signal(int, object, object)
    takeover = Signal(object, str)
    guided = Signal(int)

    def __init__(self, provider, settings=None):
        super().__init__()
        self.provider = provider
        self.settings = (
            settings if settings is not None else QSettings("Forkbeard Labs", "Scubadive")
        )
        self.generation = 0
        self.guard = self.watch = self.pending = self.recorder = self.voice = None
        self.task = None
        self.history, self.corrections, self.session = [], [], []
        self.paused = self.push = self.spoken = False
        self.heard = ""
        self.escaped = 0.0
        self.last_send = None
        self.retries = 0
        self.seen = None
        self.unsettled = False
        self.review = Review(self.review_stop, self.review_go)
        self.review.geometry_changed.connect(self.set_panel)
        self.marker = Marker()
        self.result.connect(self.receive)
        self.takeover.connect(self.interrupt)
        self.guided.connect(self.advance)
        self.setFixedWidth(508)
        self.build()
        # Where Windows supports it, our own windows never appear in screenshots, so the
        # review panel and cursor can stay on screen while Scubadive looks and acts.
        self.excluded = all([exclude_from_capture(w) for w in (self, self.review, self.marker)])
        desktop.warm()
        self.select("practice")
        QShortcut(QKeySequence("Escape"), self, self.escape)

    # Layout

    def build(self):
        top = row(self.body)
        icon = label()
        icon.setPixmap(logo())
        top.addWidget(icon)
        top.addWidget(label("Scubadive", "brand", False))
        top.addStretch()
        self.shortcut = label("", "quiet", False)
        top.addWidget(self.shortcut)
        top.addWidget(button("–", self.showMinimized, "subtle"))
        top.addWidget(button("×", self.close, "subtle"))
        bar = QWidget()
        bar.setObjectName("bar")
        tabs = QHBoxLayout(bar)
        tabs.setContentsMargins(4, 4, 4, 4)
        self.tabs = {}
        for mode in ("practice", "guide", "control"):
            tab = button(mode.title(), lambda _, m=mode: self.select(m), "tab")
            tab.setCheckable(True)
            tabs.addWidget(tab)
            self.tabs[mode] = tab
        self.body.addWidget(bar)
        self.card = QWidget()
        self.card.setObjectName("card")
        box = QVBoxLayout(self.card)
        box.setContentsMargins(12, 12, 12, 12)
        box.addWidget(Reef())
        note = row(box)
        self.note = label("Your dive note", "note")
        note.addWidget(self.note, 1)
        self.save = button("Save", self.save_note)
        note.addWidget(self.save)
        self.body.addWidget(self.card)
        self.title = label("", "title")
        self.description = label("", "quiet")
        self.body.addWidget(self.title)
        self.body.addWidget(self.description)
        chips = row(self.body)
        self.chips = []
        for _ in range(2):
            chip = button("", None, "chip")
            chip.clicked.connect(lambda _, b=chip: self.edit.setText(b.text()))
            self.chips.append(chip)
            chips.addWidget(chip)
        chips.addStretch()
        self.edit = QLineEdit()
        self.edit.setMaxLength(500)
        self.edit.setClearButtonEnabled(True)
        self.edit.returnPressed.connect(self.submit)
        self.edit.textChanged.connect(self.edited)
        self.body.addWidget(self.edit)

        self.options = QWidget()
        options = QHBoxLayout(self.options)
        options.setContentsMargins(0, 0, 0, 0)
        options.setSpacing(8)
        self.run = QComboBox()
        for key, text in LEVELS.items():
            self.run.addItem(text, key)
        level = self.settings.value("control/autonomy", "")
        if level not in LEVELS:
            # Version 0.2 stored a single checkbox for automatic clicks.
            legacy = self.settings.value("control/autoClick", False, type=bool)
            level = "clicks" if legacy else "review"
        self.run.setCurrentIndex(list(LEVELS).index(level))
        self.run.currentIndexChanged.connect(self.set_level)
        options.addWidget(self.run, 1)
        self.speed = QComboBox()
        for key, (text, _, _) in SPEEDS.items():
            self.speed.addItem(text, key)
        speed = self.settings.value("control/cursorSpeed", "normal")
        self.speed.setCurrentIndex(list(SPEEDS).index(speed if speed in SPEEDS else "normal"))
        self.speed.currentIndexChanged.connect(
            lambda _: self.remember("control/cursorSpeed", self.speed.currentData())
        )
        options.addWidget(self.speed)
        self.body.addWidget(self.options)

        self.voice_options = QWidget()
        voice = QHBoxLayout(self.voice_options)
        voice.setContentsMargins(0, 0, 0, 0)
        self.run_voice = QCheckBox("Run voice requests at once")
        self.run_voice.setChecked(self.settings.value("voice/runAtOnce", False, type=bool))
        self.run_voice.toggled.connect(lambda on: self.remember("voice/runAtOnce", on))
        voice.addWidget(self.run_voice)
        self.read_aloud = QCheckBox("Read answers aloud")
        self.read_aloud.setChecked(self.settings.value("voice/speak", True, type=bool))
        self.read_aloud.toggled.connect(lambda on: self.remember("voice/speak", on))
        self.read_aloud.setVisible(sys.platform == "win32")
        voice.addWidget(self.read_aloud)
        voice.addStretch()
        self.body.addWidget(self.voice_options)

        self.notice = label("", "tag")
        self.body.addWidget(self.notice)
        commands = row(self.body)
        self.mic = button("Mic", self.microphone)
        commands.addWidget(self.mic)
        self.stop = button("Stop", self.stop_clicked)
        commands.addWidget(self.stop)
        self.go = button("", self.submit, "primary")
        commands.addWidget(self.go, 1)
        self.privacy = label("", "quiet")
        self.body.addWidget(self.privacy)

    def select(self, mode):
        self.end_session()
        self.mode = mode
        for m, tab in self.tabs.items():
            tab.setChecked(m == mode)
        self.card.setVisible(mode == "practice")
        self.options.setVisible(mode != "practice")
        self.run.setVisible(mode == "control")
        ai = self.provider.model and mode != "practice"
        if mode == "practice":
            examples = (EXAMPLE, "Clear note")
            self.note.setText("Your dive note")
            self.save.setText("Save")
        elif mode == "guide":
            examples = (
                ("Show me how to change the zoom", "Where is Save?")
                if ai
                else ("Show File", "Show Save as")
            )
        else:
            examples = (
                ("Save this note as Reef", "Find the settings menu")
                if ai
                else ("Click File", "Open Notepad")
            )
        for chip, text in zip(self.chips, examples):
            chip.setText(text)
        self.edit.setText(EXAMPLE if mode == "practice" else "")
        has_mic = bool(self.provider.voice) or sys.platform == "win32"
        self.mic.setVisible(has_mic)
        self.voice_options.setVisible(has_mic and mode != "practice")
        screen = (
            "Sample only"
            if mode == "practice"
            else f"Screen + task → {self.provider.host}"
            if ai
            else "Screen stays on device"
        )
        voice = (
            "Mic → " + self.provider.host
            if self.provider.voice
            else "Windows speech"
            if sys.platform == "win32"
            else "Text input"
        )
        self.privacy.setText(f"{screen}   ·   {voice}")
        self.idle()
        self.edit.setFocus()

    def headline(self):
        if self.mode == "practice":
            return "Try a practice task", "Approve steps in the log. Your desktop stays untouched."
        if self.paused:
            return "Paused. You have control.", (
                "Type or say what should change, or just resume. Scubadive looks again first."
            )
        if self.session:
            return "Anything else?", "Scubadive remembers this dive until you end it."
        if self.mode == "guide":
            return "What should I point to?", (
                "Follow the marker and click it. Scubadive then shows the next step."
                if self.provider.model
                else "Find a unique text label on your main display. You do the clicking."
            )
        return "What should I do?", self.control_description()

    def control_description(self):
        level = self.level()
        if level == "all":
            return (
                "Steps run on their own. Scubadive stops when you take over and asks before "
                "sending, deleting or closing."
            )
        if level == "clicks":
            return "Clicks run without approval. Typing, key presses and scrolling still ask."
        if self.provider.model:
            return "Review each step before it runs. Press Esc to take over."
        return "Use one command at a time. Click by label, type, press keys or open an app."

    def remember(self, key, value):
        self.settings.setValue(key, value)
        self.settings.sync()

    def level(self):
        return self.run.currentData()

    def set_level(self, _index=None):
        self.remember("control/autonomy", self.level())
        self.settings.remove("control/autoClick")
        if self.mode == "control" and not self.task:
            self.idle()

    def update_start_label(self):
        if self.paused:
            self.go.setText("Resume")
        elif self.mode == "control":
            self.go.setText(
                {"review": "Review action", "clicks": "Start task", "all": "Run task"}[self.level()]
            )
        else:
            self.go.setText("Try task" if self.mode == "practice" else "Start guide")

    def idle(self):
        title, description = self.headline()
        self.title.setText(title)
        self.description.setText(description)
        self.stop.setVisible(bool(self.session) or self.paused)
        self.stop.setText("End" if self.paused else "End dive")
        self.notice.hide()
        self.update_start_label()
        self.edit.setPlaceholderText(
            "Optional: what should change?" if self.paused else "Speak or type your request"
        )
        self.edit.setEnabled(True)
        self.go.setEnabled(True)
        self.mic.setEnabled(True)
        self.mic.setText("Mic")
        style(self.mic, "")
        self.fit()

    def say(self, text, error=False):
        self.notice.setText(text)
        style(self.notice, "error" if error else "tag")
        self.notice.show()
        self.fit()

    def show_panel(self, text="", error=False):
        self.idle()
        if text:
            self.say(text, error)
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.edit.setFocus()

    def edited(self):
        if (self.pending or self.recorder) and not self.paused:
            self.reset()
            self.idle()
        self.notice.hide()

    # Lifecycle: halt stops work in flight, reset ends the task, end_session forgets the dive.

    def halt(self):
        self.generation += 1
        self.pending = None
        self.close_guard()
        self.close_watch()
        if self.recorder:
            self.recorder.source.stop()
            self.recorder = None
        self.marker.hide()
        self.review.hide()
        self.review.preview.clear()
        self.review.action.clear()
        self.review.message.clear()
        style(self.note, "note")
        style(self.save, "")

    def reset(self):
        self.halt()
        self.task = None
        self.paused = False
        self.retries = 0
        self.seen = None
        self.unsettled = False
        self.history, self.corrections = [], []

    def end_session(self):
        self.reset()
        self.session = []

    def close_guard(self):
        if self.guard:
            self.guard.close()
            self.guard = None

    def close_watch(self):
        if self.watch:
            self.watch.close()
            self.watch = None

    def finish(self, text, error=False):
        """End the task but keep the dive, so a follow-up can build on it."""
        self.reset()
        self.show_panel(text, error)

    def complete(self, message):
        if self.task and self.provider.model and self.mode != "practice":
            self.session = [*self.session, {"task": self.task, "result": message}]
            self.session = self.session[-SESSION_MEMORY:]
        spoken = self.spoken
        self.reset()
        self.edit.clear()
        self.show_panel(message)
        if spoken:
            self.speak(message)

    def cancel(self):
        self.finish("Stopped. Edit your request to start again.")

    def end(self, text="Dive ended. Scubadive forgot this session."):
        self.end_session()
        self.show_panel(text)

    def stop_clicked(self):
        if self.recorder or self.pending or (self.task and not self.paused):
            self.cancel()
        else:
            self.end()

    def escape(self):
        if self.recorder or self.pending or self.task:
            self.cancel()
        elif self.session:
            self.end()

    def review_stop(self):
        if self.paused:
            self.end()
        else:
            self.cancel()

    def review_go(self):
        if self.paused:
            self.resume()
        else:
            self.approve()

    def closeEvent(self, event):
        self.end_session()
        self.quiet()
        super().closeEvent(event)

    # Takeover

    def interrupt(self, guard, reason):
        if guard is not self.guard:
            return
        now = time.monotonic()
        if reason == "esc" and now - self.escaped < ESC_WINDOW:
            self.end()
            return
        if reason == "esc":
            self.escaped = now
        self.pause()

    def pause(self):
        """Stop before the next step and hand control back without ending the task."""
        if self.paused or not self.task or self.mode == "practice":
            return
        guard, self.guard = self.guard, None
        self.halt()
        self.paused = True
        if guard:
            # Listen a moment longer so a second Esc can end the dive.
            self.guard = guard
            self.later(int(ESC_WINDOW * 1000), self.close_guard)
        self.review.present(
            "PAUSED   /   YOU HAVE CONTROL",
            "Nothing else runs until you resume. Scubadive looks at the screen again first.",
            hint="Press Ctrl+Alt+Space to add a correction. Esc twice ends the dive.",
            approve="Resume",
            stop="End",
        )
        self.set_panel()

    def resume(self):
        if not self.paused:
            return
        self.close_guard()
        self.paused = False
        self.halt()
        self.hide()
        self.countdown(1)

    def summon(self):
        if self.recorder and not self.push:
            self.cancel()
            return
        if self.task and not self.paused and self.mode != "practice":
            self.pause()
        if self.paused:
            self.edit.clear()
            self.show_panel()
            return
        if self.pending and self.mode == "practice":
            self.cancel()
            return
        self.show_panel()

    # Timers and background work

    def later(self, ms, fn):
        token = self.generation
        QTimer.singleShot(ms, lambda: self.safely(fn) if token == self.generation else None)

    def safely(self, fn):
        try:
            fn()
        except Problem as e:
            self.finish(str(e), True)
        except Exception as e:
            self.finish(f"Step stopped ({type(e).__name__}). Check permissions and settings.", True)

    def background(self, work, callback):
        token = self.generation

        def run():
            try:
                value = work()
            except Exception as exc:
                value = exc
            self.result.emit(token, callback, value)

        Thread(target=run, daemon=True).start()

    def receive(self, token, callback, value):
        if token != self.generation:
            return
        if isinstance(value, Exception):
            reason = (
                str(value)
                if isinstance(value, Problem)
                else f"Failed ({type(value).__name__}). Check settings."
            )
            if self.paused:
                self.show_panel(reason, True)
            else:
                self.finish(reason, True)
        else:
            self.safely(lambda: callback(value))

    # Voice

    def microphone(self):
        self.safely(lambda: self.stop_listening() if self.recorder else self.listen(False))

    def listen(self, push):
        from .audio import Recorder

        self.quiet()
        if self.paused:
            self.close_guard()
        else:
            self.reset()
        self.recorder = Recorder()
        self.push = push
        if push:
            self.review.present(
                "LISTENING",
                "Speak now. Release Ctrl+Alt+Space when you finish.",
                hint="Up to 15 seconds.",
            )
        else:
            self.idle()
            self.go.setEnabled(False)
            self.mic.setText("Finish recording")
            style(self.mic, "record")
            self.stop.setText("Stop")
            self.stop.show()
            self.say("Listening for up to 15 seconds. Choose Finish recording when done.")
        self.later(15000, self.stop_listening)

    def stop_listening(self):
        if not self.recorder:
            return
        recorder, self.recorder = self.recorder, None
        try:
            wav = recorder.stop()
        except Problem as e:
            if self.paused:
                self.show_panel(str(e), True)
                return
            raise
        self.generation += 1
        if self.push:
            self.review.present("TRANSCRIBING", "Turning your speech into text…")
        else:
            self.edit.setEnabled(False)
            self.mic.setEnabled(False)
            self.say("Transcribing…")
        if self.provider.voice:
            transcribe = self.provider.transcribe
        else:
            from .windows import transcribe
        self.background(lambda: transcribe(wav), self.transcript)

    def hold(self):
        """Push-to-talk: holding the shortcut starts recording, even mid-task."""
        if self.recorder or self.mode == "practice":
            return
        if self.task and not self.paused:
            self.pause()
        try:
            self.listen(True)
        except Problem as e:
            # A missing microphone should not end a paused task.
            if self.paused:
                self.show_panel(str(e), True)
            else:
                self.finish(str(e), True)

    def release(self):
        if self.recorder and self.push:
            self.safely(self.stop_listening)

    def transcript(self, text):
        self.review.hide()
        self.heard = text
        self.edit.setText(text)
        if self.paused:
            if self.run_voice.isChecked():
                self.submit()
            else:
                self.show_panel("Check the correction, then choose Resume.")
            return
        if self.run_voice.isChecked() and self.mode != "practice":
            self.submit()
        else:
            self.finish("Check your transcript, then start the task.")

    def speak(self, text):
        if sys.platform != "win32" or not self.read_aloud.isChecked():
            return
        from .windows import speak

        self.quiet()
        try:
            self.voice = speak(text)
        except Problem:
            self.voice = None

    def quiet(self):
        if self.voice:
            if self.voice.poll() is None:
                self.voice.kill()
            self.voice = None

    # Practice

    def save_note(self):
        self.save.setText("Saved")
        if self.pending == "save":
            self.finish("Note saved in the practice log.")

    def practice(self, task):
        if self.pending == "save":
            self.save_note()
        elif self.pending == "write":
            self.note.setText(task.split(":", 1)[1].strip())
            self.save.setText("Save")
            style(self.note, "note")
            style(self.save, "target")
            self.pending = "save"
            self.say("2 / 2    Click Save")
            self.go.setText("Approve click")
        elif self.pending == "clear":
            self.note.setText("Your dive note")
            self.save.setText("Save")
            self.finish("Practice note cleared.")
        elif task.lower() == "clear note":
            self.pending = "clear"
            style(self.note, "target")
            self.stop.setText("Stop")
            self.stop.show()
            self.go.setText("Approve clear")
            self.say("1 / 1    Clear the practice note")
        elif (
            task.lower().startswith("save a note:") and 0 < len(task.split(":", 1)[1].strip()) <= 80
        ):
            self.pending = "write"
            style(self.note, "target")
            self.stop.setText("Stop")
            self.stop.show()
            self.go.setText("Approve text")
            self.say("1 / 2    Type “" + task.split(":", 1)[1].strip() + "”")
        else:
            self.say("Try “Save a note: <up to 80 characters>” or “Clear note”.", True)

    # Tasks

    def submit(self):
        text = self.edit.text().strip()
        self.spoken = bool(self.heard) and text == self.heard
        self.heard = ""
        if self.paused:
            if text and text != self.task:
                self.corrections = [*self.corrections, text][-4:]
            self.edit.clear()
            self.resume()
            return
        if not text or not self.go.isEnabled():
            self.say("Enter a request first.", True)
            return
        if self.mode == "practice":
            self.practice(text)
            return
        self.quiet()
        self.reset()
        self.task = text
        self.hide()
        # Built-in commands act on the focused window, so leave time to choose it.
        self.countdown(1 if self.provider.model else 3)

    def countdown(self, seconds):
        if seconds:
            lead = "" if self.provider.model else "Focus your target on the main display. "
            self.review.present(
                self.status_heading(),
                f"{lead}Starting in {seconds}…",
                hint=TAKEOVER if self.mode == "control" else "",
            )
            self.later(1000, lambda: self.countdown(seconds - 1))
        else:
            if not self.excluded:
                self.review.hide()
            self.later(0 if self.excluded else 220, self.observe)

    def status_heading(self):
        if self.mode == "control":
            return f"CONTROL   /   {LEVELS[self.level()].upper()}"
        return f"SCUBADIVE   /   {self.mode.upper()}"

    def context(self):
        context = {}
        if self.corrections:
            context["corrections"] = list(self.corrections)
        if self.session:
            context["earlier"] = list(self.session)
        if self.unsettled:
            context["screen"] = "changing"
        return context

    def observe(self):
        task, mode = self.task, self.mode
        if mode == "control" and not self.guard:
            self.guard = desktop.Guard(self.takeover.emit)
        frame = desktop.capture(mode == "control", ocr=not self.provider.model)
        image = frame.image
        history, context = list(self.history), self.context()
        # The screen the last step was planned from, so the model can see what changed.
        before = self.seen if history and self.provider.model else None
        self.seen = frame
        status = "Looking at the screen…"
        if self.provider.is_ollama and self.provider.model:
            status = f"Waiting for {self.provider.model}. The first request can take a few minutes."
        self.review.present(
            self.status_heading(), status, hint=TAKEOVER if mode == "control" else ""
        )
        self.set_panel()

        def plan():
            if self.provider.model:
                found = desktop.elements(frame)
                if found:
                    context["elements"] = [e for e in found if e["role"] != "text"][:80]
                return self.provider.plan(
                    task,
                    mode,
                    frame.jpeg(),
                    image.width(),
                    image.height(),
                    history,
                    context,
                    before.thumbnail_jpeg() if before else None,
                )
            return local(
                task,
                mode,
                image,
                image.width(),
                image.height(),
                frame.text,
                lambda: desktop.elements(frame),
            )

        self.background(plan, lambda actions: self.propose(frame, actions))

    def set_panel(self):
        if self.guard:
            rect = self.review.frameGeometry()
            scale = self.review.devicePixelRatioF()
            self.guard.panel = (
                QRect(
                    round(rect.x() * scale),
                    round(rect.y() * scale),
                    round(rect.width() * scale),
                    round(rect.height() * scale),
                )
                if self.review.isVisible()
                else QRect()
            )

    def automatic(self, actions):
        if self.mode != "control" or any(a.sensitive for a in actions):
            return False
        level = self.level()
        if level == "clicks":
            return all(a.kind in POINTER or a.kind == "wait" for a in actions)
        return level == "all"

    def cursor_timing(self):
        _, glide, dwell = SPEEDS[self.speed.currentData()]
        return glide, dwell

    def propose(self, frame, actions):
        first = actions[0]
        if first.kind == "done":
            self.complete(first.message)
            return
        if first.kind == "wait" and len(actions) == 1:
            self.history.append(first.history())
            if len(self.history) >= MAX_STEPS:
                self.finish("Step limit reached. Check the result.")
                return
            self.review.present(self.status_heading(), first.message, hint=TAKEOVER)
            self.later(800, lambda: self.settle(self.observe))
            return
        self.pending = frame, actions
        n = len(self.history) + 1
        automatic = self.automatic(actions)
        sensitive = self.mode == "control" and any(a.sensitive for a in actions)
        message = "Running automatically." if automatic else first.message
        self.review.present(
            f"{self.mode.upper()}    /    STEP {n}",
            message,
            frame,
            actions,
            bool(self.provider.model),
            automatic=automatic,
            warning=(
                "Check this step. It may send, delete or close something." if sensitive else ""
            ),
            hint=TAKEOVER if self.mode == "control" else "",
        )
        self.set_panel()
        glide, dwell = self.cursor_timing()
        if first.points:
            x, y = frame.target(first)
            ratio = QApplication.primaryScreen().devicePixelRatio()
            self.marker.glide(x / ratio, y / ratio, glide)
            if self.mode == "guide":
                self.watch_guide(frame.target(first), ratio)
        else:
            self.marker.hide()
        if automatic:
            # The same one-shot approval and desktop checks as a manual step.
            step = self.pending
            wait = glide + dwell if first.points else dwell
            self.later(wait, lambda: self.approve() if self.pending is step else None)

    def watch_guide(self, point, ratio):
        """Advance when the person clicks the marked control themselves."""
        token = self.generation
        self.close_watch()
        try:
            self.watch = desktop.Watch(point, 40 * ratio, lambda: self.guided.emit(token))
        except Exception:
            self.watch = None

    def advance(self, token):
        if token == self.generation and self.pending and self.mode == "guide":
            self.approve()

    def approve(self):
        if not self.pending or self.paused:
            return
        frame, actions = self.pending
        self.pending = None
        self.close_watch()
        if self.excluded:
            self.review.present(
                self.status_heading(),
                "Working…",
                hint=TAKEOVER if self.mode == "control" else "",
            )
        else:
            self.review.hide()
            self.marker.hide()
            if self.guard:
                self.guard.panel = QRect()
        self.later(0 if self.excluded else 220, lambda: self.dispatch(frame, actions))

    def dispatch(self, frame, actions, index=0):
        action = actions[index]
        if self.mode == "control" and action.kind in SENDABLE:
            try:
                self.guard.send(frame, action, first=index == 0)
            except Stale:
                # Nothing was sent. The screen moved on while the step was planned.
                if index or self.retries >= RETRIES:
                    raise
                self.retries += 1
                if self.excluded:
                    self.review.present(
                        self.status_heading(),
                        "The screen changed before the step ran. Looking again…",
                        hint=TAKEOVER,
                    )
                self.settle(self.observe)
                return
            self.retries = 0
            stamp = self.last_send = object()
            self.later(150, lambda: self.rearm(stamp))
        self.history.append(action.history())
        if index + 1 < len(actions):
            gap = 700 if action.kind == "wait" else 120
            self.later(gap, lambda: self.dispatch(frame, actions, index + 1))
        elif not self.provider.model:
            self.later(
                300,
                lambda: self.complete(
                    "Guide finished." if self.mode == "guide" else "Input sent. Check the result."
                ),
            )
        elif len(self.history) >= MAX_STEPS:
            self.later(300, lambda: self.finish("Step limit reached. Check the result."))
        else:
            self.settle(self.observe)

    def rearm(self, stamp):
        if self.guard and self.last_send is stamp:
            self.guard.sending = False

    def settle(self, then, polls=25):
        """Look again once two samples 100 ms apart match, instead of a fixed delay.

        Slow pages get up to 2.5 seconds. Without screen access, wait about 650 ms.
        """
        previous = []

        def poll(remaining):
            try:
                current = desktop.sample()
            except Problem:
                current = None
            stable = (
                current is not None
                and previous
                and not desktop.differs(previous[-1], current, 0.002)
            )
            if stable or remaining <= 0 or (current is None and remaining <= polls - 6):
                self.unsettled = current is not None and not stable
                then()
                return
            previous[:] = [current] if current is not None else []
            self.later(100, lambda: poll(remaining - 1))

        self.later(150, lambda: poll(polls))


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Scubadive")
    app.setFont(QFont("Segoe UI" if sys.platform == "win32" else "DejaVu Sans"))
    try:
        if "--ollama" in sys.argv:
            names = ollama_models()
            model = names[0]
            if len(names) > 1:
                model, ok = QInputDialog.getItem(
                    None, "Scubadive", "Choose a local vision model", names, 0, False
                )
                if not ok:
                    return 0
            provider = Provider.for_ollama(model)
        else:
            provider = Provider.from_env()
        window = Assistant(provider)
    except Problem as e:
        QMessageBox.critical(None, "Scubadive", str(e))
        return 1
    if sys.platform == "win32":
        from .windows import Hotkey

        hotkey = Hotkey(app, window.summon, window.hold, window.release)
        window.shortcut.setText("Ctrl + Alt + Space" if hotkey.registered else "Shortcut busy")
    window.show()
    return app.exec()
