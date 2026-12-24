"""Mouth shapes of a line: from the timing VOICEVOX speaks it with, or guessed from Korean text.

A mouth line is [(start, end, vowel), ...] in seconds, with the vowels of motion.VOWELS.
"""
from __future__ import annotations

from typing import Any

MouthLine = list[tuple[float, float, str]]

# Vowels of Hangul syllables in Unicode order (ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ).
HANGUL_VOWELS = "aeaeoeoeoaeeouoeiuuii"
LIPS_CLOSE = {10, 11, 14, 16, 17, 18, 26}  # final ㄻ ㄼ ㄿ ㅁ ㅂ ㅄ ㅍ
SYLLABLE, CLOSING, PAUSE = 0.15, 0.06, 0.28


def from_voicevox(query: dict[str, Any]) -> MouthLine:
    """The mouth line of an /audio_query answer, with the speed it will be spoken at."""

    speed = float(query.get("speedScale") or 1.0)
    now, line = float(query.get("prePhonemeLength") or 0.0), []
    for phrase in query.get("accent_phrases") or ():
        for mora in [*(phrase.get("moras") or ()), phrase.get("pause_mora")]:
            if not mora:
                continue
            now += float(mora.get("consonant_length") or 0.0)
            end = now + float(mora.get("vowel_length") or 0.0)
            # Capital A I U E O are whispered; N is the nasal, cl and pau have the mouth shut.
            vowel = {"N": "n", "cl": ".", "pau": "."}.get(mora.get("vowel"), str(mora.get("vowel")).lower())
            line.append((now / speed, end / speed, vowel if vowel in "aiueon" else "."))
            now = end
    return line


def from_korean(text: str, start: float = 0.0) -> MouthLine:
    """A plausible mouth line for text shown without a voice. Only Hangul and pauses count."""

    line: MouthLine = []
    for letter in text:
        index = ord(letter) - 0xAC00
        if 0 <= index < 11172:
            shapes = [(SYLLABLE, HANGUL_VOWELS[index // 28 % 21])]
            if index % 28 in LIPS_CLOSE:
                shapes.append((CLOSING, "n"))
        elif letter in ".!?,…~\n" and line and line[-1][2] != ".":
            shapes = [(PAUSE, ".")]
        else:
            continue
        for length, vowel in shapes:
            line.append((start, start + length, vowel))
            start += length
    return line
