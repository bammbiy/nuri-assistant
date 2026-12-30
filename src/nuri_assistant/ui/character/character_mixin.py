"""Drawing the character: still frames, blinking, talking mouth, moods and the speech bubble.

Mixed into ``MascotApp``; relies on its canvas, art, chat box and settings. The moving 2.5D
picture is in ``puppet_mixin.py``.
"""

from __future__ import annotations

import random
import webbrowser
from datetime import datetime

from ...companion import EXPRESSIONS
from .placeholder import draw_emote, draw_placeholder
from .timing import (
    BLINK_GAP_MS, BLINK_MS, CARD_LIFT, CHAR_BOTTOM, CHAR_BOX, CHAR_TOP, CHAT_GAP, LIGHT_SLOWDOWN, MOUTH_FLAP_MS, RELAX_BASE_MS,
    RELAX_MAX_EXTRA_MS, RELAX_PER_CHAR_MS, RELAX_RETRY_MS, WIDTH,
)


class CharacterMixin:
    """How the character looks and what the bubble over her head says."""

    @property
    def char_bottom(self) -> int:
        return CHAR_BOTTOM + self.extra

    @property
    def _floor(self) -> int:
        """Where she stands: on the chat box, or a step up while a confirm card would hide her face."""

        lift = CARD_LIFT if self.card.visible and not self.full_mode else 0
        return self.chat.top - CHAT_GAP - lift

    def _render_character(self) -> None:
        if self._use_puppet():  # draws itself in _puppet_loop
            self._character_drawn(self._show_puppet())
            return
        mouth = self.talking and self.mouth_open
        box = (CHAR_BOX[0], CHAR_BOX[1] + self.extra)
        image, has_expression = self.art.frame(self.persona.id, self.expression, mouth, self.blinking, self.full_mode, box)
        if image is None:
            head_top = CHAR_TOP + self.extra
            draw_placeholder(self.canvas, WIDTH // 2, head_top, self.persona.look, self.expression, mouth, self.blinking)
        else:
            # Seat the visible bottom (bust cut line / feet) just above the chat box.
            bottom = self._floor + image.height() - self.art.content_bottom(image)
            top = bottom - image.height()
            head_top = top + 12
            self.canvas.delete("character")
            self.canvas.create_image(WIDTH // 2, bottom, anchor="s", image=image, tags="character")
            if not has_expression:
                draw_emote(self.canvas, WIDTH // 2 + int(image.width() * 0.3), top + int(image.height() * 0.2), self.expression)
        self._character_drawn(head_top)

    def _character_drawn(self, head_top: int) -> None:
        if head_top != self.head_top:
            # Art of a different height: keep the bubble tail touching the head.
            self.head_top = head_top
            self._show_bubble(self.bubble.text)
        # Freshly drawn character items would otherwise cover the overlays.
        for overlay in ("timer", "bubble", "confirm", "chat"):
            self.canvas.tag_raise(overlay)

    def set_expression(self, expression: str) -> None:
        if expression in EXPRESSIONS and expression != self.expression:
            self.expression = expression
            self._act_mood(expression)
            self._render_character()

    def _blink(self) -> None:
        # Eyes close briefly, then stay open for a random few seconds.
        self.blinking = not self.blinking
        try:
            self._render_character()
        finally:
            gap = random.randint(*BLINK_GAP_MS) * (LIGHT_SLOWDOWN if self.settings.light_mode else 1)
            self.after(BLINK_MS if self.blinking else gap, self._blink)

    def _start_talking(self) -> None:
        if not self.talking:
            self.talking = True
            self._flap()

    def _flap(self) -> None:
        if not self.talking:
            self.mouth_open = False
            self._render_character()
            return
        self.mouth_open = not self.mouth_open
        try:
            self._render_character()
        finally:
            self.after(MOUTH_FLAP_MS, self._flap)

    # ----- speech bubble ----------------------------------------------------------

    def say(self, text: str, expression: str | None = None, latest: bool = False) -> None:
        """``latest``: a text too long for the bubble shows its end (chat replies), not its start."""

        self.chatter.reset(datetime.now())  # idle talk never comes right after another line
        if expression:
            self.set_expression(expression)
            self._relax_later(RELAX_BASE_MS + min(len(text) * RELAX_PER_CHAR_MS, RELAX_MAX_EXTRA_MS))
        self._mouth_text(text)
        self.bubble.latest = latest
        self._show_bubble(text, pop=True)

    def _relax_later(self, delay_ms: int) -> None:
        """Return to the neutral face a while after speaking, so moods do not stick."""

        self._relax_token += 1
        token = self._relax_token

        def relax() -> None:
            if token != self._relax_token:
                return
            if self.busy:
                self._relax_later(RELAX_RETRY_MS)
            else:
                self.set_expression("neutral")

        self.after(delay_ms, relax)

    def _bubble_clicked(self) -> None:
        link = self.bubble.take_link()
        if link:
            webbrowser.open(link)
        self._show_bubble("")

    def _show_bubble(self, text: str, pop: bool = False) -> None:
        self.bubble.show(text, self.head_top, self.expression, pop)
