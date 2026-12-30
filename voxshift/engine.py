"""Звуковой движок: микрофон -> эффекты -> виртуальный кабель (в звонок) + прослушка."""
import threading
import time
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd

from .dsp import SR, VoiceChain, db2lin
from .presets import DEFAULT_PARAMS, GLOBAL_PARAMS

BLOCK = 512  # ~10.7 мс
CABLE_HINTS = ("cable input", "voicemeeter input", "voicemeeter vaio")


class Ring:
    """Буфер между устройствами. Их часы идут с разной скоростью, поэтому чтение чуть ускоряется или
    замедляется, чтобы держать запас TARGET. Если лишнее просто отрезать, долгая нота идёт рывками."""

    TARGET = BLOCK * 5 // 2

    def __init__(self, max_fill):
        self.max_fill = max_fill
        self.lock = threading.Lock()
        self.clear()

    def clear(self):
        with self.lock:
            self.buf = np.zeros(0, np.float32)
            self.frac = 0.0
            self.primed = False  # сначала копим запас, потом играем
            self.avg = float(self.TARGET)

    def write(self, x):
        with self.lock:
            self.buf = np.concatenate((self.buf, x))[-self.max_fill:]

    def read(self, n):
        with self.lock:
            b = self.buf
            if len(b) >= self.TARGET:
                self.primed = True
            self.avg += (len(b) - self.avg) * 0.02  # среднее за ~0.5 с: скорость меняется плавно
            ratio = 1 + np.clip((self.avg - self.TARGET) / (SR * 1.5), -0.02, 0.02)
            pos = 1 + self.frac + ratio * np.arange(n + 1)
            i = pos.astype(np.int64)
            if not self.primed or i[-1] + 2 >= len(b):
                self.primed = False
                return np.zeros(n, np.float32)
            self.buf = b[i[-1] - 1:]
            self.frac = float(pos[-1] - i[-1])
        f = (pos - i)[:-1].astype(np.float32)
        i = i[:-1]
        a, y0, y1, c = b[i - 1], b[i], b[i + 1], b[i + 2]  # кубическая интерполяция
        return y0 + 0.5 * f * (y1 - a + f * (2 * a - 5 * y0 + 4 * y1 - c + f * (3 * (y0 - y1) + c - a)))


def _hostapi():
    """WASAPI на Windows (полные имена устройств, низкая задержка), иначе — то, что по умолчанию."""
    for i, a in enumerate(sd.query_hostapis()):
        if "WASAPI" in a["name"]:
            return i
    return sd.default.hostapi


def list_devices():
    api = _hostapi()
    ins, outs = [], []
    for i, d in enumerate(sd.query_devices()):
        if d["hostapi"] != api:
            continue
        if d["max_input_channels"] > 0:
            ins.append(d["name"])
        if d["max_output_channels"] > 0:
            outs.append(d["name"])
    info = sd.query_hostapis(api)
    names = sd.query_devices()
    def_in = names[info["default_input_device"]]["name"] if info["default_input_device"] >= 0 else None
    def_out = names[info["default_output_device"]]["name"] if info["default_output_device"] >= 0 else None
    return ins, outs, def_in, def_out


def find_cable(outs):
    for name in outs:
        if any(h in name.lower() for h in CABLE_HINTS):
            return name
    return None


def _index(name, kind):
    api = _hostapi()
    for i, d in enumerate(sd.query_devices()):
        if d["hostapi"] == api and d["name"] == name and d[f"max_{kind}_channels"] > 0:
            return i, d
    raise RuntimeError(f"Устройство не найдено: {name}")


def _extra(api_index):
    if "WASAPI" in sd.query_hostapis(api_index)["name"]:
        return sd.WasapiSettings(auto_convert=True)
    return None


def load_sound(path):
    import soundfile as sf
    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    data = data.mean(axis=1)
    if sr != SR:
        t_new = np.arange(int(len(data) * SR / sr)) / SR
        data = np.interp(t_new, np.arange(len(data)) / sr, data).astype(np.float32)
    peak = np.abs(data).max() or 1.0
    return data / peak * 0.8


class AudioEngine:
    def __init__(self):
        self.params = {**DEFAULT_PARAMS, **GLOBAL_PARAMS}
        self.enabled = True
        self.muted = False
        self.censor = False  # пока держат «Пип», голос не слышно
        self.monitor = False
        self.in_gain = 1.0
        self.out_gain = 1.0
        self.sound_volume = 0.8
        self.chain = VoiceChain()
        self.streams = []
        self.cable_ring = Ring(BLOCK * 8)
        self.mon_ring = Ring(BLOCK * 8)
        self.playing = []  # [массив, позиция]
        self.play_lock = threading.Lock()
        self.level_in = -90.0
        self.level_out = -90.0
        self.scope = np.zeros(1024, np.float32)
        self.recording = None
        self.running = False
        self.error = None

    # ---------- параметры ----------
    def set_param(self, key, value):
        self.params = {**self.params, key: float(value)}  # подмена ссылки — безопасно для звукового потока

    def set_params(self, values):
        self.params = {**self.params, **{k: float(v) for k, v in values.items()}}

    # ---------- потоки ----------
    def start(self, in_name, out_name, mon_name):
        self.stop()
        self.error = None
        try:
            in_i, in_d = _index(in_name, "input")
            self.streams.append(sd.InputStream(
                device=in_i, channels=min(2, in_d["max_input_channels"]), samplerate=SR, blocksize=BLOCK,
                dtype="float32", latency="low", callback=self._in_cb, extra_settings=_extra(in_d["hostapi"])))
            if out_name:
                out_i, out_d = _index(out_name, "output")
                self.streams.append(self._out_stream(out_i, out_d, self.cable_ring))
            if mon_name:
                mon_i, mon_d = _index(mon_name, "output")
                self.streams.append(self._out_stream(mon_i, mon_d, self.mon_ring))
            for s in self.streams:
                s.start()
            self.running = True
        except Exception as e:  # noqa: BLE001 — показываем пользователю
            self.stop()
            self.error = str(e)
            raise

    def alive(self):
        """False, если устройство отключили (например, сели беспроводные наушники)."""
        return self.running and all(s.active for s in self.streams)

    def rescan(self):
        """PortAudio запоминает список устройств при запуске — новые видны только после перезапуска."""
        self.stop()
        sd._terminate()
        sd._initialize()

    def _out_stream(self, idx, dev, ring):
        ch = min(2, dev["max_output_channels"])

        def cb(outdata, frames, t, status):
            outdata[:] = ring.read(frames)[:, None]

        return sd.OutputStream(device=idx, channels=ch, samplerate=SR, blocksize=BLOCK, dtype="float32",
                               latency="low", callback=cb, extra_settings=_extra(dev["hostapi"]))

    def stop(self):
        for s in self.streams:
            try:
                s.stop()
                s.close()
            except Exception:  # noqa: BLE001
                pass
        self.streams = []
        self.running = False
        self.cable_ring.clear()
        self.mon_ring.clear()

    # ---------- обработка ----------
    def _in_cb(self, indata, frames, t, status):
        x = indata.mean(axis=1).astype(np.float32) * self.in_gain
        self.level_in = 20 * np.log10(np.abs(x).max() + 1e-6)
        p = self.params
        try:
            if self.muted or self.censor:
                y = np.zeros_like(x)
            elif self.enabled:
                y = self.chain.process(x, p)
            else:
                y = self.chain.gate.process(x, p["gate_db"])
        except Exception:  # noqa: BLE001 — лучше чистый голос, чем тишина
            y = x
        y = y * self.out_gain
        y = y + self._mix_sounds(frames)
        y = np.tanh(y).astype(np.float32)  # мягкий лимитер

        self.level_out = 20 * np.log10(np.abs(y).max() + 1e-6)
        self.scope = np.concatenate((self.scope, y))[-1024:]
        self.cable_ring.write(y)
        if self.monitor:
            self.mon_ring.write(y)
        if self.recording is not None:
            self.recording.append(y.copy())

    def _mix_sounds(self, n):
        mix = np.zeros(n, np.float32)
        if not self.playing:
            return mix
        with self.play_lock:
            alive = []
            for item in self.playing:
                data, pos, loop = item
                idx = pos + np.arange(n)
                if loop:  # саундборд: крутится по кругу, пока кнопку держат
                    mix += data[idx % len(data)]
                    item[1] = (pos + n) % len(data)
                    alive.append(item)
                else:  # soundpad: играет один раз до конца
                    idx = idx[idx < len(data)]
                    mix[:len(idx)] += data[idx]
                    item[1] = pos + n
                    if item[1] < len(data):
                        alive.append(item)
            self.playing = alive
        return mix * self.sound_volume

    # ---------- саундборд ----------
    def play(self, data, loop=True):
        item = [data, 0, loop]
        with self.play_lock:
            self.playing.append(item)
        return item

    def stop_sound(self, item):
        with self.play_lock:
            self.playing = [p for p in self.playing if p is not item]

    def is_playing(self, item):
        return any(p is item for p in self.playing)

    def resume(self, item):
        with self.play_lock:
            if not any(p is item for p in self.playing):
                self.playing.append(item)

    def seek(self, item, pos):
        with self.play_lock:  # под замком, иначе звуковой поток может перезаписать позицию
            item[1] = max(0, min(int(pos), len(item[0]) - 1))

    def stop_sounds(self):
        with self.play_lock:
            self.playing = []

    # ---------- запись ----------
    def start_recording(self):
        self.recording = []

    def stop_recording(self, folder):
        chunks, self.recording = self.recording, None
        if not chunks:
            return None
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / time.strftime("запись_%Y-%m-%d_%H-%M-%S.wav")
        pcm = (np.clip(np.concatenate(chunks), -1, 1) * 32767).astype(np.int16)
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())
        return path


def gain_from_db(db):
    return db2lin(db)
