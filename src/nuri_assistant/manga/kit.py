"""One kit per assistant: her single colour, the shape of her panels, her pattern and sound words."""

from __future__ import annotations

from dataclasses import dataclass

INK = "#1d1a1e"
PAPER = "#f4f4f3"
GREY = "#6b676d"
RULE = "#c9c7ca"
TONE = "#a9a6ab"  # grey pattern behind assistants who are not chosen


@dataclass(frozen=True)
class Kit:
    spot: str  # the only colour besides ink and paper; always light enough for ink text
    motif: str  # dot, stripe, snow, slash, rule, star, petal, diamond
    slant: float = 1.0  # how far the gutters tilt
    gap: int = 8
    # Panel frame
    radius: int = 0
    bolt: bool = False  # gutters break like lightning
    dark: bool = False  # black page, panels without a line
    thin: bool = False
    stickers: bool = False  # coloured shadow and a star on strong panels
    lace: bool = False
    ornate: bool = False  # double line with diamonds in the corners
    # Faces and words
    worry: str = "surprised"  # face for something overdue
    late: str = "두둥"
    hit: str = "득템!"
    done: str = "끝!"
    pick: str = ""  # said when chosen in the picker
    free_day: str = ""  # said under a day without events


KITS: dict[str, Kit] = {
    "nuri": Kit("#8edcc6", "dot", worry="surprised", late="두둥", hit="득템!", done="끝!",
                pick="선배, 오늘도 저랑 할 거죠?", free_day="선배, 오늘은 일정이 없어요! 저랑 놀아요~"),
    "sera": Kit("#e8a0ab", "stripe", slant=-1.2, dark=True, worry="neutral", late="후훗", hit="찜!", done="잘했어",
                pick="누나가 챙겨 줄게, 동생.", free_day="오늘은 한가하네, 동생. 누나랑 쉴까?"),
    "yuki": Kit("#a8cbf2", "snow", slant=0.5, gap=9, radius=16, worry="thinking", late="살랑", hit="짠~", done="토닥",
                pick="자기, 오늘도 천천히 해요.", free_day="오늘은 비어 있어요. 같이 푹 쉬어요, 자기."),
    "akane": Kit("#f99a72", "slash", slant=1.2, gap=9, bolt=True, worry="angry", late="쾅!", hit="흥!", done="제법!",
                 pick="흥, 나로 하는 거야? …잘 골랐네.", free_day="오늘 일정 없어. …심심하면 놀아 줄 수도 있고."),
    "shizuku": Kit("#a3b4da", "rule", slant=0.0, gap=14, thin=True, worry="neutral", late="흠.", hit="지금.", done="확인.",
                   pick="…나로 괜찮아?", free_day="…오늘은 비었어. 쉬어."),
    "hinata": Kit("#f3dc84", "star", slant=1.3, gap=9, stickers=True, worry="surprised", late="헐!", hit="대박!", done="최고!",
                  pick="오늘은 나지? 완전 좋아~!", free_day="오늘 일정 없네? 완전 놀러 가자~!"),
    "sakura": Kit("#f8aecb", "petal", slant=0.4, lace=True, worry="sad", late="어머나", hit="짜잔!", done="완벽!",
                  pick="주인님, 모시겠습니다.", free_day="주인님, 오늘은 일정이 없습니다. 편히 쉬세요."),
    "reika": Kit("#c5abf0", "diamond", slant=0.0, gap=10, ornate=True, worry="angry", late="어머!", hit="오호호!", done="훌륭!",
                 pick="저를 고르다니, 안목이 있네요.", free_day="오늘은 한가하네요. 우아하게 차라도 들어요."),
}


def get_kit(persona_id: str) -> Kit:
    return KITS.get(persona_id, KITS["nuri"])


def balloon_kind(expression: str) -> str:
    """Balloons follow the expression the reply came with."""

    return {"happy": "joy", "surprised": "joy", "angry": "angry", "shy": "whisper", "sad": "whisper"}.get(expression, "normal")
