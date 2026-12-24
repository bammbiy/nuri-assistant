"""Popular PC games by program name. Users add others in the game record window."""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Iterable, Mapping


@dataclass(frozen=True)
class Game:
    name: str
    # Minutes without the game before the session counts as over. Longer for games whose
    # program closes after every match.
    gap_minutes: int = 1


_PROGRAMS: dict[Game, tuple[str, ...]] = {
    # Only the match itself: the League client often sits in the tray all day.
    Game("리그 오브 레전드", gap_minutes=8): ("League of Legends.exe",),
    Game("발로란트"): ("VALORANT-Win64-Shipping.exe",),
    Game("배틀그라운드"): ("TslGame.exe",),
    Game("메이플스토리"): ("MapleStory.exe",),
    Game("오버워치"): ("Overwatch.exe",),
    Game("FC 온라인"): ("fczf.exe", "fifa4zf.exe"),
    Game("서든어택"): ("suddenattack.exe",),
    Game("로스트아크"): ("LOSTARK.exe",),
    Game("던전앤파이터"): ("DNF.exe",),
    Game("이터널 리턴"): ("EternalReturn.exe",),
    Game("스타크래프트"): ("StarCraft.exe",),
    Game("스타크래프트 2"): ("SC2_x64.exe",),
    Game("디아블로 4"): ("Diablo IV.exe",),
    Game("월드 오브 워크래프트"): ("Wow.exe", "WowClassic.exe"),
    Game("패스 오브 엑자일"): ("PathOfExile.exe", "PathOfExileSteam.exe"),
    Game("검은사막"): ("BlackDesert64.exe",),
    Game("카운터 스트라이크 2"): ("cs2.exe",),
    Game("도타 2"): ("dota2.exe",),
    Game("에이펙스 레전드"): ("r5apex.exe", "r5apex_dx12.exe"),
    Game("포트나이트"): ("FortniteClient-Win64-Shipping.exe",),
    Game("마인크래프트"): ("Minecraft.Windows.exe",),  # the Java edition runs as plain javaw.exe
    Game("로블록스"): ("RobloxPlayerBeta.exe",),
    Game("원신"): ("GenshinImpact.exe",),
    Game("붕괴: 스타레일"): ("StarRail.exe",),
    Game("젠레스 존 제로"): ("ZenlessZoneZero.exe",),
    Game("엘든 링"): ("eldenring.exe",),
    Game("스타듀 밸리"): ("Stardew Valley.exe",),
}
CATALOG = {program.lower(): game for game, programs in _PROGRAMS.items() for program in programs}


def clean_exe(text: str) -> str:
    """"C:\\Games\\Foo.exe" or "foo" as typed by the user -> "Foo.exe" / "foo.exe"; "" when empty."""

    name = text.strip().strip('"').replace("\\", "/").rsplit("/", 1)[-1].strip()
    if name and not name.lower().endswith(".exe"):
        name += ".exe"
    return name


def find_games(programs: Mapping[int, str], custom: Iterable[tuple[str, str]] = ()) -> dict[int, Game]:
    """pid -> game among the running programs. ``custom`` is (name, program) and wins over the catalog."""

    known = CATALOG | {program.lower(): Game(name) for name, program in custom}
    return {pid: known[name.lower()] for pid, name in programs.items() if name.lower() in known}
