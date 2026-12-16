"""Record bounded PCM in memory. The transcript always goes back to the editor."""

import io
import wave

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices

from .actions import Problem


class Recorder:
    def __init__(self):
        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            raise Problem("No microphone detected. Check Windows microphone permissions.")
        fmt = QAudioFormat()
        fmt.setSampleFormat(QAudioFormat.Int16)
        for rate, channels in ((16000, 1), (48000, 1), (44100, 1), (48000, 2), (44100, 2)):
            fmt.setSampleRate(rate)
            fmt.setChannelCount(channels)
            if device.isFormatSupported(fmt):
                break
        else:
            raise Problem("This microphone has no supported PCM format.")
        self.source = QAudioSource(device, fmt)
        self.buffer = QBuffer()
        self.buffer.open(QIODevice.WriteOnly)
        self.source.start(self.buffer)

    def stop(self):
        self.source.stop()
        self.buffer.close()
        fmt = self.source.format()
        if self.buffer.size() < fmt.bytesForDuration(200000):
            raise Problem("No audio captured. Check access and record at least one second.")
        data = io.BytesIO()
        with wave.open(data, "wb") as wav:
            wav.setparams((fmt.channelCount(), 2, fmt.sampleRate(), 0, "NONE", "NONE"))
            wav.writeframes(bytes(self.buffer.data()))
        return data.getvalue()
