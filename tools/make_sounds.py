#!/usr/bin/env python3
"""
Synthesizes the Coin Flip sound effects. Nothing is read from disk and the random parts use fixed seeds, so two runs
give identical files.

    src/sounds/coin_flip.snd     the thumb's flick and the coin ringing as it spins up
    src/sounds/coin_land.snd     the coin clinks down, wobbles and settles
    src/sounds/dice_roll.snd     the dice rattling across the table
    src/sounds/dice_land.snd     the last tumble: clack, clack, still
    src/sounds/number_roll.snd   the draw ticking over, fast then slowing
    src/sounds/number_ding.snd   a bell for the number drawn
    tools/sounds/*.wav           the same sounds as WAV files, to listen to on a computer (not committed)

A .snd file is what the BUSY Bar plays: raw 16-bit little-endian mono PCM at 44.1 kHz, no header (the firmware's
scripts/audio.py makes the same from an mp3). The level matches the bar's own sounds: peaks near full scale.

    ../../.tools/venv/bin/python tools/make_sounds.py    (from the app folder; any Python 3 will do: no packages needed)
"""

import math
import random
import struct
import wave
from pathlib import Path

RATE = 44100
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "sounds"
PREVIEW = ROOT / "tools" / "sounds"


def silence(seconds):
    return [0.0] * int(seconds * RATE)


def add(buf, at, part, gain=1.0):
    """Mixes part into buf from `at` seconds on, growing buf if needed."""
    start = int(at * RATE)
    if len(buf) < start + len(part):
        buf.extend([0.0] * (start + len(part) - len(buf)))
    for i, v in enumerate(part):
        buf[start + i] += v * gain
    return buf


def ring(partials, seconds, tremolo=None):
    """Decaying sine partials: (frequency Hz, amplitude, decay time constant s). tremolo: (start Hz, end Hz, depth)."""
    n = int(seconds * RATE)
    out = []
    phase_t = 0.0
    for i in range(n):
        t = i / RATE
        v = sum(a * math.exp(-t / tau) * math.sin(2 * math.pi * f * t) for f, a, tau in partials)
        if tremolo:
            f0, f1, depth = tremolo
            phase_t += 2 * math.pi * (f0 + (f1 - f0) * t / seconds) / RATE
            v *= 1 - depth * (0.5 + 0.5 * math.sin(phase_t))
        # A 2 ms fade-in keeps the start from clicking.
        out.append(v * min(1.0, t / 0.002))
    return out


def click(rng, seconds=0.004, tone=None, tau=0.0015):
    """A short noise burst, optionally tinted by a resonance (Hz)."""
    n = int(seconds * RATE)
    out = []
    for i in range(n):
        t = i / RATE
        v = rng.uniform(-1, 1)
        if tone:
            v = 0.5 * v + math.sin(2 * math.pi * tone * t)
        out.append(v * math.exp(-t / tau))
    return out


def lowpass(buf, amount):
    """One-pole low-pass: amount 0..1, higher keeps more highs."""
    out, y = [], 0.0
    for v in buf:
        y += amount * (v - y)
        out.append(y)
    return out


def finish(buf, peak=0.92, tail=0.01):
    """Normalizes to `peak` of full scale and fades the last `tail` seconds."""
    top = max(abs(v) for v in buf) or 1.0
    n = len(buf)
    fade = int(tail * RATE)
    return [v / top * peak * (min(1.0, (n - 1 - i) / fade) if fade else 1.0) for i, v in enumerate(buf)]


# ------------------------------------------------------------------------------------------------- the sounds

def coin_flip():
    rng = random.Random(11)
    buf = silence(0.42)
    add(buf, 0.0, click(rng, 0.006, tone=3200, tau=0.002), 0.9)
    # A small coin rings high and inharmonic; the spin shows as a fast flutter.
    add(buf, 0.004, ring([(2240, 0.55, 0.16), (3610, 0.35, 0.11), (5470, 0.22, 0.07), (7900, 0.1, 0.04)], 0.41, tremolo=(26, 14, 0.75)))
    return finish(buf)


def coin_land():
    rng = random.Random(12)
    buf = silence(0.5)
    partials = lambda g: [(2630 * g, 0.6, 0.05), (4170 * g, 0.4, 0.035), (6720 * g, 0.25, 0.02)]
    # Lands, bounces once, then wobbles faster and faster as it settles flat.
    for at, gain, g in [(0.0, 1.0, 1.0), (0.11, 0.6, 1.01), (0.2, 0.32, 0.99), (0.255, 0.22, 1.0), (0.295, 0.15, 1.0), (0.322, 0.1, 1.0), (0.34, 0.06, 1.0)]:
        add(buf, at, click(rng, 0.003, tone=2900, tau=0.001), gain * 0.7)
        add(buf, at, ring(partials(g), 0.15), gain)
    return finish(buf)


def clack(rng, pitch):
    """One hit of a plastic die: a woody resonance and a little noise."""
    body = ring([(pitch, 0.7, 0.009), (pitch * 2.3, 0.35, 0.005), (pitch * 3.9, 0.15, 0.003)], 0.04)
    return add(body, 0.0, click(rng, 0.004, tau=0.0012), 0.6)


def dice_roll():
    rng = random.Random(21)
    buf = silence(1.1)
    t = 0.0
    gain = 1.0
    # Shaken, thrown, rattling across the table: hits close together, slowly spacing out and getting softer.
    while t < 1.02:
        add(buf, t, clack(rng, rng.uniform(1300, 2400)), gain * rng.uniform(0.6, 1.0))
        t += rng.uniform(0.035, 0.07) + t * 0.06
        gain *= 0.95
    return finish(lowpass(buf, 0.7))


def dice_land():
    rng = random.Random(22)
    buf = silence(0.32)
    for at, gain in [(0.0, 1.0), (0.085, 0.55), (0.14, 0.25)]:
        add(buf, at, clack(rng, rng.uniform(1500, 2100)), gain)
    # The table's thud under the last tumble.
    add(buf, 0.0, ring([(150, 0.8, 0.03), (240, 0.3, 0.02)], 0.15), 0.9)
    return finish(lowpass(buf, 0.75))


def tick(pitch):
    return ring([(pitch, 0.8, 0.006), (pitch * 2.01, 0.3, 0.003)], 0.025)


def number_roll():
    buf = silence(0.95)
    t = 0.0
    i = 0
    # A wheel of numbers ticking over, fast and then slowing down.
    while t < 0.9:
        add(buf, t, tick(1900 if i % 2 else 2100), 0.9 - t * 0.4)
        t += 0.045 + 0.11 * (t / 0.9) ** 2
        i += 1
    return finish(buf)


def number_ding():
    buf = silence(0.75)
    # A small bell, C6 with a fifth above: bright, short, cheerful.
    add(buf, 0.0, ring([(1047, 0.7, 0.28), (2093, 0.3, 0.15), (3140, 0.12, 0.08), (1568, 0.25, 0.2)], 0.75))
    return finish(buf, peak=0.6, tail=0.05)


SOUNDS = {
    "coin_flip": coin_flip,
    "coin_land": coin_land,
    "dice_roll": dice_roll,
    "dice_land": dice_land,
    "number_roll": number_roll,
    "number_ding": number_ding,
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    PREVIEW.mkdir(parents=True, exist_ok=True)
    total = 0
    for name, make in SOUNDS.items():
        samples = make()
        pcm = b"".join(struct.pack("<h", max(-32767, min(32767, int(v * 32767)))) for v in samples)
        (OUT / f"{name}.snd").write_bytes(pcm)
        with wave.open(str(PREVIEW / f"{name}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm)
        total += len(pcm)
        print(f"{name}.snd  {len(samples) / RATE:.2f} s  {len(pcm) // 1024} KiB")
    print(f"total {total // 1024} KiB")


if __name__ == "__main__":
    main()
