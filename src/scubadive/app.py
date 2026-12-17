"""Qt application. Only the GUI thread owns tasks, approvals and screen capture."""

import sys
from threading import Thread

from PySide6.QtCore import QRect, QSettings, QTimer, Signal
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from . import desktop
from .actions import MAX_STEPS, Problem, local
from .provider import Provider, ollama_models
from .ui import Marker, Panel, Reef, Review, button, label, logo, row, style

EXAMPLE = "Save a note: Two manta rays at 18 m"


class Assistant(Panel):
    result = Signal(int, object, object)
    takeover = Signal(int)

    def __init__(self, provider, settings=None):
        super().__init__()
        self.provider = provider
        self.settings = (
            settings if settings is not None else QSettings("Forkbeard Labs", "Scubadive")
        )
        self.generation = 0
        self.guard = self.pending = self.recorder = None
        self.history = []
        self.review = Review(self.cancel, self.approve)
        self.review.geometry_changed.connect(self.set_panel)
        self.marker = Marker()
        self.result.connect(self.receive)
        self.takeover.connect(self.interrupt)
        self.setFixedWidth(508)
        self.build()
        self.select("practice")
        QShortcut(QKeySequence("Escape"), self, self.cancel)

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
        self.auto_click = QCheckBox("Click automatically")
        self.auto_click.setChecked(self.settings.value("control/autoClick", False, type=bool))
        self.auto_click.toggled.connect(self.set_auto_click)
        self.body.addWidget(self.auto_click)
        self.notice = label("", "tag")
        self.body.addWidget(self.notice)
        commands = row(self.body)
        self.mic = button("Mic", self.microphone)
        commands.addWidget(self.mic)
        self.stop = button("Stop", self.cancel)
        commands.addWidget(self.stop)
        self.go = button("", self.submit, "primary")
        commands.addWidget(self.go, 1)
        self.privacy = label("", "quiet")
        self.body.addWidget(self.privacy)

    def select(self, mode):
        self.reset()
        self.mode = mode
        for m, tab in self.tabs.items():
            tab.setChecked(m == mode)
        self.card.setVisible(mode == "practice")
        self.auto_click.setVisible(mode == "control")
        ai = self.provider.model and mode != "practice"
        if mode == "practice":
            title = "Try a practice task"
            description = "Approve steps in the log. Your desktop stays untouched."
            examples = (EXAMPLE, "Clear note")
            self.note.setText("Your dive note")
            self.save.setText("Save")
        elif mode == "guide":
            title = "What should I point to?"
            description = (
                "Follow the marker, then ask for the next step."
                if ai
                else "Find a unique text label on your main display. You do the clicking."
            )
            examples = (
                ("Show me how to change the zoom", "Where is Save?")
                if ai
                else ("Show File", "Show Save as")
            )
        else:
            title = "What should I do?"
            description = self.control_description()
            examples = (
                ("Save this note as Reef", "Find the settings menu")
                if ai
                else ("Click File", "Type Hello")
            )
        self.title.setText(title)
        self.description.setText(description)
        for chip, text in zip(self.chips, examples):
            chip.setText(text)
        self.edit.setText(EXAMPLE if mode == "practice" else "")
        self.edit.setPlaceholderText("Speak or type your request")
        self.mic.setVisible(bool(self.provider.voice) or sys.platform == "win32")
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

    def control_description(self):
        if self.auto_click.isChecked():
            return "Clicks run without approval. Typing, key presses and scrolling still ask."
        if self.provider.model:
            return "Review each step before it runs. Press Esc to take over."
        return "Use one command at a time. Click by label, type text, press a key or scroll."

    def set_auto_click(self, enabled):
        self.settings.setValue("control/autoClick", enabled)
        self.settings.sync()
        if self.mode == "control":
            self.description.setText(self.control_description())
            self.update_start_label()
            self.fit()

    def update_start_label(self):
        if self.mode == "control":
            self.go.setText("Start task" if self.auto_click.isChecked() else "Review action")
        else:
            self.go.setText("Try task" if self.mode == "practice" else "Start guide")

    def idle(self):
        self.stop.hide()
        self.notice.hide()
        self.update_start_label()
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

    def edited(self):
        if self.pending or self.recorder:
            self.reset()
            self.idle()
        self.notice.hide()

    def reset(self):
        self.generation += 1
        self.pending = None
        self.history = []
        if self.guard:
            self.guard.close()
            self.guard = None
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

    def finish(self, text, error=False):
        self.reset()
        self.idle()
        self.say(text, error)
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.edit.setFocus()

    def cancel(self):
        self.finish("Stopped. Edit your request to start again.")

    def interrupt(self, generation):
        if generation == self.generation:
            self.finish("You took over. No further steps will run.")

    def summon(self):
        if self.review.isVisible() or self.isHidden() or self.recorder or self.pending:
            self.cancel()
        else:
            self.showNormal()
            self.raise_()
            self.activateWindow()
            self.edit.setFocus()

    def closeEvent(self, event):
        self.reset()
        super().closeEvent(event)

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
            self.finish(reason, True)
        else:
            self.safely(lambda: callback(value))

    def microphone(self):
        self.safely(self.record)

    def record(self):
        if not self.recorder:
            from .audio import Recorder

            self.reset()
            self.idle()
            self.recorder = Recorder()
            self.go.setEnabled(False)
            self.mic.setText("Finish recording")
            style(self.mic, "record")
            self.stop.show()
            self.say("Listening for up to 15 seconds. Check the transcript before starting.")
            self.later(15000, self.record)
        else:
            wav = self.recorder.stop()
            self.recorder = None
            self.generation += 1
            self.edit.setEnabled(False)
            self.mic.setEnabled(False)
            self.say("Transcribing…")
            if self.provider.voice:
                transcribe = self.provider.transcribe
            else:
                from .windows import transcribe
            self.background(lambda: transcribe(wav), self.transcript)

    def transcript(self, text):
        self.edit.setText(text)
        self.finish("Check your transcript, then start the task.")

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
            self.stop.show()
            self.go.setText("Approve clear")
            self.say("1 / 1    Clear the practice note")
        elif (
            task.lower().startswith("save a note:") and 0 < len(task.split(":", 1)[1].strip()) <= 80
        ):
            self.pending = "write"
            style(self.note, "target")
            self.stop.show()
            self.go.setText("Approve text")
            self.say("1 / 2    Type “" + task.split(":", 1)[1].strip() + "”")
        else:
            self.say("Try “Save a note: <up to 80 characters>” or “Clear note”.", True)

    def submit(self):
        task = self.edit.text().strip()
        if not task or not self.go.isEnabled():
            self.say("Enter a request first.", True)
            return
        if self.mode == "practice":
            self.practice(task)
            return
        self.reset()
        self.task = task
        self.hide()
        self.countdown(3)

    def countdown(self, seconds):
        if seconds:
            self.review.present(
                self.status_heading(),
                f"Focus your target on the main display. Capturing in {seconds}…",
            )
            self.later(1000, lambda: self.countdown(seconds - 1))
        else:
            self.review.hide()
            self.later(220, self.observe)

    def status_heading(self):
        if self.mode == "control" and self.auto_click.isChecked():
            return "CONTROL   /   AUTOMATIC CLICKS"
        return f"SCUBADIVE   /   {self.mode.upper()}"

    def observe(self):
        token, task, mode = self.generation, self.task, self.mode
        if mode == "control" and not self.guard:
            self.guard = desktop.Guard(lambda: self.takeover.emit(token))
        frame = desktop.capture(mode == "control", ocr=not self.provider.model)
        image = frame.image
        history = list(self.history)
        status = "Reading the screen…"
        if self.provider.is_ollama and self.provider.model:
            status = f"Waiting for {self.provider.model}. The first request can take a few minutes."
        self.review.present(self.status_heading(), status)
        self.set_panel()

        def plan():
            if self.provider.model:
                return self.provider.plan(
                    task, mode, frame.jpeg(), image.width(), image.height(), history
                )
            return local(task, mode, image, image.width(), image.height(), frame.text)

        self.background(plan, lambda action: self.propose(frame, action))

    def set_panel(self):
        if self.guard:
            rect = self.review.frameGeometry()
            scale = self.review.devicePixelRatioF()
            self.guard.panel = QRect(
                round(rect.x() * scale),
                round(rect.y() * scale),
                round(rect.width() * scale),
                round(rect.height() * scale),
            )

    def propose(self, frame, action):
        if action.kind == "done":
            self.finish(action.message)
            return
        self.pending = frame, action
        n = len(self.history) + 1
        automatic = (
            self.mode == "control" and action.kind == "click" and self.auto_click.isChecked()
        )
        heading = f"{self.mode.upper()}    /    STEP {n}"
        message = "Clicking automatically. Press Esc to stop." if automatic else action.message
        self.review.present(
            heading, message, frame, action, bool(self.provider.model), automatic=automatic
        )
        self.set_panel()
        if action.x is not None:
            x, y = frame.target(action)
            ratio = QApplication.primaryScreen().devicePixelRatio()
            self.marker.move(round(x / ratio) - 24, round(y / ratio) - 24)
            self.marker.show()
        if automatic:
            # Use the same one-shot dispatch and desktop checks as a manual click.
            step = self.pending
            self.later(700, lambda: self.approve() if self.pending is step else None)

    def approve(self):
        if not self.pending:
            return
        frame, action = self.pending
        self.pending = None
        self.review.hide()
        self.marker.hide()
        if self.guard:
            self.guard.panel = QRect()
        self.later(220, lambda: self.dispatch(frame, action))

    def dispatch(self, frame, action):
        if self.mode == "control":
            self.guard.send(frame, action)
            self.later(150, self.rearm)
        self.history.append(action.history())
        if not self.provider.model:
            self.later(
                300,
                lambda: self.finish(
                    "Guide finished." if self.mode == "guide" else "Input sent. Check the result."
                ),
            )
        elif len(self.history) >= MAX_STEPS:
            self.later(300, lambda: self.finish("Step limit reached. Check the result."))
        else:
            self.settle(self.observe)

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
                then()
                return
            previous[:] = [current] if current is not None else []
            self.later(100, lambda: poll(remaining - 1))

        self.later(150, lambda: poll(polls))

    def rearm(self):
        self.guard.sending = False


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

        hotkey = Hotkey(app, window.summon)
        window.shortcut.setText("Ctrl + Alt + Space" if hotkey.registered else "Shortcut busy")
    window.show()
    return app.exec()
