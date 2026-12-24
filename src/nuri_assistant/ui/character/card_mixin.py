"""Confirm cards: nothing the model or a suggestion proposes happens before the user agrees.

Mixed into ``MascotApp``; relies on its ``card``, ``toolbox``, ``companion`` and ``talk``.
"""

from __future__ import annotations

from ...classic.tools import RenameAction
from ...companion import ConfirmableAction
from ...pricewatch import WatchAction
from ...todo import TodoAction
from ..windows.rename_preview import RenamePreviewWindow


class CardMixin:
    """``pending_actions`` are shown one card at a time."""

    def _show_tool_cards(self) -> None:
        """Show confirm cards for actions a tool queued outside a chat turn (Downloads, clipboard)."""

        actions = self.toolbox.take_pending()
        if actions:
            self.pending_actions = list(actions)
            self._show_next_card()

    def _show_next_card(self) -> None:
        if not self.pending_actions:
            self.card.hide()
            return
        action = self.pending_actions[0]
        details = (lambda: self.open_rename_preview(action)) if isinstance(action, RenameAction) and action.previews else None
        self.card.show(action, lambda: self._resolve_card(True), lambda: self._resolve_card(False), details)

    def open_rename_preview(self, action: RenameAction) -> None:
        """Full old -> new list for the rename on the card; its buttons answer the same card."""

        self._close_rename_preview()
        self._preview_window = RenamePreviewWindow(self, action, lambda: self._resolve_card(True), lambda: self._resolve_card(False))

    def _close_rename_preview(self) -> None:
        if self._preview_window is not None and self._preview_window.winfo_exists():
            self._preview_window.destroy()
        self._preview_window = None

    def _resolve_card(self, approved: bool) -> None:
        if not self.pending_actions:
            self.card.hide()
            return
        action = self.pending_actions.pop(0)
        self._close_rename_preview()  # answered from the card or by typing: the list is stale now
        if approved:
            self._carry_out(action)
        else:
            what = "파일 이름은" if isinstance(action, RenameAction) else f"'{action.title}'은(는)"
            message = f"알겠어요, {what} 그대로 둘게요."
            self.companion.note(message, "neutral")
            self.say(message, "neutral")
            self.act("nod")
        self._show_next_card()

    def _carry_out(self, action: ConfirmableAction) -> None:
        message = self.toolbox.confirm(action)
        self.companion.note(message)
        self.talk(message, "happy")
        finished_todo = isinstance(action, TodoAction) and action.kind == "done"
        self.act("bounce" if finished_todo else "nod")
        self.gain("todo_done" if finished_todo else "approved")
        if isinstance(action, WatchAction) and action.kind == "add":
            self.check_prices_now()
