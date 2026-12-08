"""Обработка звука: все эффекты голоса. Чистый numpy/scipy, работает блоками."""
import numpy as np
from scipy.signal import lfilter

SR = 48000
CHUNK = 256  # все задержки с обратной связью длиннее этого, поэтому их можно считать векторно


def db2lin(db):
    return float(10 ** (db / 20))


def biquad_coeffs(kind, f0, sr=SR, q=0.707, gain_db=0.0):
    """Коэффициенты фильтров из RBJ Audio EQ Cookbook."""
    A = 10 ** (gain_db / 40)
    w0 = 2 * np.pi * f0 / sr
    cw, sw = np.cos(w0), np.sin(w0)
    alpha = sw / (2 * q)
    sa = 2 * np.sqrt(A) * alpha
    if kind == "lp":
        b = [(1 - cw) / 2, 1 - cw, (1 - cw) / 2]
        a = [1 + alpha, -2 * cw, 1 - alpha]
    elif kind == "hp":
        b = [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2]
        a = [1 + alpha, -2 * cw, 1 - alpha]
    elif kind == "lowshelf":
        b = [A * ((A + 1) - (A - 1) * cw + sa), 2 * A * ((A - 1) - (A + 1) * cw), A * ((A + 1) - (A - 1) * cw - sa)]
        a = [(A + 1) + (A - 1) * cw + sa, -2 * ((A - 1) + (A + 1) * cw), (A + 1) + (A - 1) * cw - sa]
    elif kind == "highshelf":
        b = [A * ((A + 1) + (A - 1) * cw + sa), -2 * A * ((A - 1) + (A + 1) * cw), A * ((A + 1) + (A - 1) * cw - sa)]
        a = [(A + 1) - (A - 1) * cw + sa, 2 * ((A - 1) - (A + 1) * cw), (A + 1) - (A - 1) * cw - sa]
    else:
        raise ValueError(kind)
    a = np.asarray(a, dtype=np.float64)
    return np.asarray(b) / a[0], a / a[0]


class Biquad:
    def __init__(self, kind, f0, q=0.707, gain_db=0.0):
        self.kind = kind
        self.key = None
        self.zi = np.zeros(2)
        self.set(f0, q, gain_db)

    def set(self, f0, q=0.707, gain_db=0.0):
        key = (f0, q, gain_db)
        if key != self.key:
            self.key = key
            self.b, self.a = biquad_coeffs(self.kind, f0, q=q, gain_db=gain_db)

    def process(self, x):
        y, self.zi = lfilter(self.b, self.a, x, zi=self.zi)
        return y.astype(np.float32)


class DelayLine:
    """Кольцевой буфер. read(delay) валиден, когда delay >= длины блока."""

    def __init__(self, size):
        self.size = int(size)
        self.buf = np.zeros(self.size, np.float32)
        self.w = 0

    def read(self, delay, n):
        return self.buf[(self.w - int(delay) + np.arange(n)) % self.size]

    def write(self, x):
        self.buf[(self.w + np.arange(len(x))) % self.size] = x
        self.w = (self.w + len(x)) % self.size


class ModDelay:
    """Задержка с плавающим временем (для питча, вибрато, хоруса). Без обратной связи."""

    def __init__(self, max_delay):
        self.H = int(max_delay) + 4
        self.hist = np.zeros(self.H, np.float32)

    def process(self, x, *delays):
        n = len(x)
        buf = np.concatenate((self.hist, x))
        base = self.H + np.arange(n)
        outs = []
        for d in delays:
            pos = base - np.maximum(d, 1.0)
            i0 = np.floor(pos).astype(np.int64)
            f = (pos - i0).astype(np.float32)
            outs.append(buf[i0] * (1 - f) + buf[i0 + 1] * f)
        self.hist = buf[-self.H:]
        return outs


class PitchShifter:
    """Сдвиг высоты двумя «читающими головками» с плавным перекрёстным затуханием. Задержка ~25 мс."""

    def __init__(self, sr=SR, window_ms=50):
        self.W = sr * window_ms / 1000
        self.md = ModDelay(self.W + 2)
        self.phase = 0.0

    def process(self, x, semitones):
        n = len(x)
        ratio = 2 ** (semitones / 12)
        d1 = (self.phase + (1 - ratio) * np.arange(1, n + 1)) % self.W
        self.phase = float(d1[-1])
        d2 = (d1 + self.W / 2) % self.W
        y1, y2 = self.md.process(x, d1, d2)
        g1 = np.sin(np.pi * d1 / self.W) ** 2
        return (y1 * g1 + y2 * (1 - g1)).astype(np.float32)


class Oscillator:
    def __init__(self, sr=SR):
        self.sr = sr
        self.phase = 0.0

    def phases(self, freq, n):
        ph = self.phase + 2 * np.pi * freq / self.sr * np.arange(1, n + 1)
        self.phase = float(ph[-1] % (2 * np.pi))
        return ph


class Gate:
    """Шумодав: глушит микрофон, когда вы молчите."""

    def __init__(self, sr=SR):
        self.sr = sr
        self.g = 1.0
        self.hold = 0

    def process(self, x, thr_db):
        if thr_db <= -79:
            self.g = 1.0
            return x
        n = len(x)
        level = 20 * np.log10(np.sqrt(np.mean(x * x)) + 1e-9)
        if level > thr_db:
            self.hold = int(0.25 * self.sr)
        else:
            self.hold -= n
        target = 1.0 if self.hold > 0 else 0.0
        step = 1.0 if target > self.g else n / (0.08 * self.sr)
        new = min(1.0, self.g + step) if target > self.g else max(0.0, self.g - step)
        ramp = np.linspace(self.g, new, n, dtype=np.float32)
        self.g = new
        return x * ramp


class Reverb:
    """Упрощённый Freeverb: 8 гребенчатых + 3 всепропускающих фильтра."""

    COMBS = [1557, 1617, 1491, 1422, 1277, 1356, 1188, 1116]
    ALLPASS = [556, 441, 341]

    def __init__(self, sr=SR):
        k = sr / 44100
        self.combs = [(DelayLine(int(c * k) + 512), int(c * k)) for c in self.COMBS]
        self.allp = [(DelayLine(int(c * k) + 512), int(c * k)) for c in self.ALLPASS]
        self.pre = Biquad("lp", 5000)
        self.post = Biquad("lp", 7000)

    def process(self, x, size):
        n = len(x)
        fb = 0.70 + 0.27 * size
        inp = self.pre.process(x)
        acc = np.zeros(n, np.float32)
        for dl, d in self.combs:
            y = inp + fb * dl.read(d, n)
            dl.write(y)
            acc += y
        y = acc * ((1 - fb) * 0.9)
        for dl, d in self.allp:
            vd = dl.read(d, n)
            v = y + 0.5 * vd
            dl.write(v)
            y = -0.5 * v + vd
        return self.post.process(y)


class VoiceChain:
    """Вся цепочка эффектов. p — словарь параметров (см. presets.DEFAULT_PARAMS)."""

    def __init__(self, sr=SR):
        self.sr = sr
        self.gate = Gate(sr)
        self.pitch = PitchShifter(sr)
        self.vib_osc = Oscillator(sr)
        self.vib = ModDelay(sr * 0.02)
        self.chorus_osc = Oscillator(sr)
        self.chorus = ModDelay(sr * 0.04)
        self.ring = Oscillator(sr)
        self.radio_hp = Biquad("hp", 500, q=0.9)
        self.radio_lp = Biquad("lp", 3000, q=0.9)
        self.bass = Biquad("lowshelf", 220)
        self.treble = Biquad("highshelf", 3500)
        self.echo = DelayLine(sr * 2)
        self.reverb = Reverb(sr)
        self.crush_count = 0
        self.crush_last = 0.0

    def process(self, x, p):
        out = np.empty_like(x)
        for s in range(0, len(x), CHUNK):
            out[s:s + CHUNK] = self._process(x[s:s + CHUNK], p)
        return out

    def _process(self, x, p):
        n = len(x)
        x = self.gate.process(x, p["gate_db"])

        if abs(p["pitch"]) > 0.01:
            x = self.pitch.process(x, p["pitch"])

        a = p["vibrato"]
        if a > 0:
            ph = self.vib_osc.phases(p["vibrato_rate"], n)
            d = self.sr * (0.006 + 0.005 * a * np.sin(ph))
            (x,) = self.vib.process(x, d)

        a = p["robot"]
        if a > 0:
            car = np.sin(self.ring.phases(p["robot_freq"], n)).astype(np.float32)
            x = x * (1 - a) + x * car * (1.4 * a)

        a = p["distortion"]
        if a > 0:
            drive = 1 + a * 30
            x = x * (1 - a) + np.tanh(x * drive) * (0.45 * a)

        a = p["bitcrush"]
        if a > 0:
            bits = 16 - a * 12
            step = 2.0 / (2 ** bits)
            k = 1 + int(a * 12)
            idx = np.arange(n)
            marks = np.where((self.crush_count + idx) % k == 0, idx, -1)
            marks = np.maximum.accumulate(marks)
            held = np.where(marks >= 0, x[np.maximum(marks, 0)], self.crush_last).astype(np.float32)
            self.crush_count = (self.crush_count + n) % k
            self.crush_last = float(held[-1])
            x = np.round(held / step) * step

        a = p["radio"]
        bp = self.radio_lp.process(self.radio_hp.process(x))  # всегда, чтобы фильтр не щёлкал при включении
        if a > 0:
            x = x * (1 - a) + np.tanh(bp * 3) * (0.7 * a)

        if p["bass"] or p["treble"]:
            self.bass.set(220, gain_db=p["bass"])
            self.treble.set(3500, gain_db=p["treble"])
            x = self.treble.process(self.bass.process(x))

        a = p["chorus"]
        if a > 0:
            ph = self.chorus_osc.phases(0.8, n)
            base = self.sr * 0.02
            dep = self.sr * 0.003
            taps = self.chorus.process(x, base + dep * np.sin(ph), base + dep * np.sin(ph * 1.37 + 2.1),
                                       base + dep * np.sin(ph * 0.71 + 4.2))
            wet = (taps[0] + taps[1] + taps[2]) / 3
            x = (x + wet * a) / (1 + 0.5 * a)

        a = p["echo"]
        d = max(CHUNK, int(p["echo_time"] / 1000 * self.sr))
        delayed = self.echo.read(d, n)
        self.echo.write(x + p["echo_fb"] * delayed if a > 0 else x)
        if a > 0:
            x = x + delayed * a

        a = p["reverb"]
        if a > 0:
            x = x * (1 - 0.4 * a) + self.reverb.process(x, p["reverb_size"]) * (2.5 * a)

        return x.astype(np.float32)
