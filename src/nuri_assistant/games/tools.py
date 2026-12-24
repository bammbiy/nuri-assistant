from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..companion.toolbox import clean_args, unknown_tool
from .tips import find_game, is_current, search_tips

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_game_tips",
            "description": "사용자가 게임 공략, 팁, 잘하는 방법을 물을 때 호출한다. 저장된 팁에서만 찾는다. "
                           "결과에 있는 내용만 전하고, 없으면 모른다고 말한다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "game": {"type": "string", "description": "게임 이름. 말하지 않았으면 비운다(지금 하는 게임으로 찾음)"},
                    "topic": {"type": "string", "description": "궁금한 것을 사용자가 말한 낱말로. 예: 와드, 반동. 없으면 비운다"},
                },
            },
        },
    },
]


class GameTools:
    """Looks up the hand-written tips; changes nothing."""

    specs = TOOL_SPECS

    def __init__(self, current: Callable[[], str]) -> None:
        self.current = current  # the game being played or played last, "" when none

    def owns(self, action: object) -> bool:
        return False

    def take_pending(self) -> list:
        return []

    def confirm(self, action: object) -> str:
        raise ValueError("Game tool actions need no confirmation")

    def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name != "search_game_tips":
            return unknown_tool(name)
        arguments = clean_args(arguments)
        asked, topic = str(arguments.get("game", "")), str(arguments.get("topic", ""))
        if is_current(asked):
            asked = next((word for word in topic.split() if find_game(word)), "") or self.current()
            if not asked:
                return {"ok": False, "error": "어떤 게임인지 사용자에게 물어보세요."}
        game = find_game(asked)
        if game is None:
            return {"ok": False, "error": f"'{asked}' 자료가 없습니다. 이 게임은 잘 모른다고 말하고 공략을 지어내지 마세요."}
        tips, missing = search_tips(game, topic)
        if not tips:
            return {"ok": False, "game": game,
                    "error": f"{game} 자료에 '{topic}' 내용이 없습니다. 그건 모른다고 말하고 지어내지 마세요."}
        result: dict[str, Any] = {"ok": True, "game": game, "tips": tips,
                                  "note": "이 팁만 캐릭터 말투로 전하고 다른 공략을 덧붙이지 마세요."}
        if missing:
            result["unknown"] = f"자료에 없는 말: {', '.join(missing)}. 사용자가 이것을 물었다면 그 부분은 모른다고 말하세요."
        return result
