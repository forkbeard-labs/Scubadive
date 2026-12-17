"""Microphone and speaker streams for a live session: PCM16 mono at 24 kHz."""

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QAudioSource, QMediaDevices

from .actions import Problem
from .realtime import RATE


def mono(rate):
    fmt = QAudioFormat()
    fmt.setSampleFormat(QAudioFormat.Int16)
    fmt.setSampleRate(rate)
    fmt.setChannelCount(1)
    return fmt


def halve(pcm):
    """48 kHz to 24 kHz by averaging pairs of samples."""
    samples = memoryview(pcm).cast("h")
    out = bytearray(len(samples) // 2 * 2)
    view = memoryview(out).cast("h")
    for i in range(len(view)):
        view[i] = (samples[2 * i] + samples[2 * i + 1]) // 2
    return bytes(out)


class Mic(QObject):
    """Stream the default microphone in small chunks while the session is live."""

    chunk = Signal(bytes)

    def __init__(self):
        super().__init__()
        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            raise Problem("No microphone detected. Check Windows microphone permissions.")
        for rate in (RATE, RATE * 2):
            if device.isFormatSupported(mono(rate)):
                break
        else:
            raise Problem("The microphone does not support 24 or 48 kHz mono recording.")
        self.halve = rate != RATE
        self.source = QAudioSource(device, mono(rate))
        self.source.setBufferSize(mono(rate).bytesForDuration(200000))
        self.stream = self.source.start()
        self.stream.readyRead.connect(self.read)

    def read(self):
        data = bytes(self.stream.readAll())
        if len(data) % 4:
            data = data[: len(data) - len(data) % 4]
        if data:
            self.chunk.emit(halve(data) if self.halve else data)

    def stop(self):
        self.source.stop()


class Speaker(QObject):
    """Play the model's speech as the device can take it. Clearing lets the user interrupt."""

    def __init__(self):
        super().__init__()
        device = QMediaDevices.defaultAudioOutput()
        if device.isNull():
            raise Problem("No speaker detected.")
        self.sink = QAudioSink(device, mono(RATE))
        self.stream = self.sink.start()
        self.pending = bytearray()
        self.timer = QTimer(self)
        self.timer.setInterval(20)
        self.timer.timeout.connect(self.feed)
        self.timer.start()

    def play(self, pcm):
        self.pending += pcm
        self.feed()

    def feed(self):
        room = min(self.sink.bytesFree(), len(self.pending))
        room -= room % 2
        if room > 0:
            written = self.stream.write(bytes(self.pending[:room]))
            del self.pending[: max(0, written)]

    def clear(self):
        self.pending.clear()
        self.sink.stop()
        self.stream = self.sink.start()

    def stop(self):
        self.timer.stop()
        self.pending.clear()
        self.sink.stop()
