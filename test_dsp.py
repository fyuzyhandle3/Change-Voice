"""Самопроверка эффектов: python test_dsp.py"""
import numpy as np

from voxshift.dsp import SR, PitchShifter, VoiceChain
from voxshift.presets import GLOBAL_PARAMS, PRESETS, preset_params

t = np.arange(SR * 2) / SR
x = sum(np.sin(2 * np.pi * 150 * k * t) / k for k in range(1, 15)).astype(np.float32)
x *= 0.3 / np.abs(x).max()


def f0(y):
    y = y[SR // 2:]
    spec = np.abs(np.fft.rfft(y * np.hanning(len(y))))
    fr = np.fft.rfftfreq(len(y), 1 / SR)
    m = (fr > 50) & (fr < 1000)
    return fr[m][np.argmax(spec[m])]


for name, _, _, vals in PRESETS:
    p = {**preset_params(vals), **GLOBAL_PARAMS}
    ch = VoiceChain()
    y = np.concatenate([ch.process(x[s:s + 512], p) for s in range(0, len(x), 512)])
    assert np.isfinite(y).all(), name
    assert 0.02 < np.sqrt((y[SR:] ** 2).mean()) < 0.5, name
    if p["pitch"] and not (p["radio"] or p["robot"] or p["echo"]):  # эти эффекты сбивают оценку частоты
        want = 150 * 2 ** (p["pitch"] / 12)
        assert abs(f0(y) - want) / want < 0.1, (name, f0(y), want)
# ровная нота после сдвига высоты остаётся ровной, не «ходит волной»
note = sum(np.sin(2 * np.pi * 220 * k * t) / k for k in range(1, 12)).astype(np.float32) * 0.2
for st in (-10, -7, -4, 3, 5, 7, 9, 12):
    ps = PitchShifter()
    y = np.concatenate([ps.process(note[s:s + 256], st) for s in range(0, len(note), 256)])[SR:]
    loud = np.sqrt((y[:len(y) // 960 * 960].reshape(-1, 960) ** 2).mean(axis=1))
    lo, hi = np.percentile(loud, [5, 95])
    assert 20 * np.log10(hi / lo) < 2, (st, "громкость ходит волной")

# резкие движения ползунка высоты не ломают обработку
rng = np.random.default_rng(0)
ps = PitchShifter()
for s in range(0, len(note) - 256, 256):
    assert np.isfinite(ps.process(note[s:s + 256], rng.uniform(-12, 12))).all()

# саундборд: звук крутится по кругу, пока его держат, и замолкает после отпускания
from voxshift.engine import BLOCK, AudioEngine, Ring  # noqa: E402

# часы устройств расходятся на 0.7% в обе стороны: нота в кабеле без рывков и дыр
for drift in (0.993, 1.007):
    ring, out, due = Ring(BLOCK * 8), [], 0.0
    tone = np.sin(2 * np.pi * 220 * np.arange(SR * 20) / SR).astype(np.float32)
    for s in range(0, len(tone) - BLOCK, BLOCK):
        ring.write(tone[s:s + BLOCK])
        due += drift
        while due >= 1:
            out.append(ring.read(BLOCK))
            due -= 1
    y = np.concatenate(out)[SR:]
    assert np.abs(np.diff(y)).max() < 0.031, (drift, "рывок в звуке")  # у чистой ноты шаг не больше 0.029
    assert np.sqrt((y[:len(y) // 960 * 960].reshape(-1, 960) ** 2).mean(axis=1)).min() > 0.6, (drift, "дыра")

e = AudioEngine()
item = e.play(np.ones(1000, np.float32))
for _ in range(5):
    m = e._mix_sounds(512)
assert np.allclose(m, e.sound_volume), "звук не повторяется"
e.stop_sound(item)
assert not e._mix_sounds(512).any(), "звук не остановился"
# soundpad: один раз до конца и сам исчезает
e.play(np.ones(1000, np.float32), loop=False)
assert e._mix_sounds(512).all() and e._mix_sounds(512)[:488].all()
assert not e._mix_sounds(512).any() and not e.playing, "разовый звук не закончился"
# плеер soundpad: пауза, продолжение, перемотка
track = e.play(np.arange(1, 5001, dtype=np.float32), loop=False)
e.stop_sound(track)
assert not e.is_playing(track) and not e._mix_sounds(512).any(), "пауза не работает"
e.seek(track, 4000)
e.resume(track)
e.resume(track)  # повторное нажатие не запускает трек дважды
assert np.isclose(e._mix_sounds(512)[0], 4001 * e.sound_volume), "перемотка не работает"

# цензура: пока держат «Пип», голос с микрофона не проходит
e.stop_sounds()
for e.censor in (False, True):
    e.cable_ring.clear()
    e._in_cb(np.full((512, 1), 0.5, np.float32), 512, None, None)
    assert e.cable_ring.buf.any() != e.censor, "голос слышно во время пипа"
print("OK")
