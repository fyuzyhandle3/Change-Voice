"""Самопроверка эффектов: python test_dsp.py"""
import numpy as np

from voxshift.dsp import SR, VoiceChain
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
# саундборд: звук крутится по кругу, пока его держат, и замолкает после отпускания
from voxshift.engine import AudioEngine  # noqa: E402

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
e.censor = True
e._in_cb(np.full((512, 1), 0.5, np.float32), 512, None, None)
assert not e.cable_ring.read(512).any(), "голос слышно во время пипа"
print("OK")
