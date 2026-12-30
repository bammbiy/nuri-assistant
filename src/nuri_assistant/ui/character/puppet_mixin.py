"""The moving 2.5D character: draws a frame at a time and tells the actor what is going on.

Mixed into ``MascotApp``; relies on its canvas, art, settings, chat box and window state.
Without Pillow, in light mode, in the full-body view and with personal art the still frames
of ``art.py`` are used as before, and every method here does nothing.
"""

from __future__ import annotations

import sys
import time

from ...crashlog import log_exception
from ...presence import idle_seconds
from ...puppet.actor import Actor
from ...puppet.lipsync import MouthLine
from .timing import PUPPET_AWAY_S, PUPPET_CALM_MS, PUPPET_LIVELY_MS, PUPPET_REST_MS, PUPPET_SHARE, WIDTH


class PuppetMixin:
    """``self._actor`` is None whenever the still frames are shown."""

    def _init_puppet(self) -> None:
        self._actor: Actor | None = None
        self._rig = None
        self._rig_folder = None      # the folder the rig (or the failure to load it) belongs to
        self._puppet_photo = None
        self._puppet_cut = self._puppet_room = 0  # empty rows at the bottom and spare ones at the top of a frame
        self._puppet_item = 0
        self._puppet_time = time.monotonic()
        self._away = False
        self._away_checked = 0.0

    def _use_puppet(self) -> bool:
        """Switch between moving and still art to fit the settings; True when it moves."""

        wanted = self.settings.animated and not self.settings.light_mode and not self.full_mode
        folder = self.art.puppet_dir(self.persona.id) if wanted else None
        if folder is None:
            self._actor = self._rig = self._rig_folder = None
            return False
        if folder != self._rig_folder:
            self._rig_folder, self._rig, self._actor = folder, None, None
            self._puppet_item = 0  # the picture on the canvas is another character's
            try:
                from PIL import ImageTk  # Pillow is optional, and may come without its Tk part

                from ...puppet.rig import CUT, ROOM, SIZE, Rig

                from .cutout import add_paper_edge

                self._paper_edge = add_paper_edge
                self._rig = Rig(folder, self.art.marks_dir)
                self._puppet_photo = ImageTk.PhotoImage("RGBA", SIZE, master=self)
                self._puppet_cut, self._puppet_room = CUT, ROOM
                self._actor = Actor(self._rig.energy, self._rig.mirror, self._rig.lag)
                self._actor.feel(self.expression)
            except ImportError:
                pass
            except Exception:  # noqa: BLE001 - broken files: the still frames remain
                log_exception(*sys.exc_info())
        return self._actor is not None

    def _show_puppet(self) -> int:
        """Put the moving picture on the canvas if it is not there yet; returns the y of the head."""

        bottom = self._floor + self._puppet_cut  # the bust's cut line sits just above the chat box
        if not self._puppet_item or not self.canvas.type(self._puppet_item):
            self.canvas.delete("character")
            self._puppet_item = self.canvas.create_image(WIDTH // 2, bottom, anchor="s", image=self._puppet_photo, tags="character")
            self._draw_puppet(0.0)
        self.canvas.coords(self._puppet_item, WIDTH // 2, bottom)
        return bottom - self._puppet_photo.height() + self._puppet_room + 12

    def _draw_puppet(self, seconds: float) -> None:
        self._puppet_photo.paste(self._paper_edge(self._rig.draw(self._actor.advance(seconds))))

    def _puppet_loop(self) -> None:
        started, delay = time.monotonic(), PUPPET_REST_MS
        try:
            if self._actor is not None and self._puppet_item and self._puppet_seen(started):
                self._draw_puppet(started - self._puppet_time)
                spent = (time.monotonic() - started) * 1000
                goal = PUPPET_CALM_MS if self._actor.calm else PUPPET_LIVELY_MS
                # On a slow PC fewer frames, so that the drawing never takes over the app.
                delay = max(goal - spent, spent * (1 / PUPPET_SHARE - 1), 1)
        except Exception:  # noqa: BLE001 - go back to the still frames instead of failing every frame
            log_exception(*sys.exc_info())
            self._actor = self._rig = None
            self._render_character()
        finally:
            self._puppet_time = started
            self.after(round(delay), self._puppet_loop)

    def _puppet_seen(self, now: float) -> bool:
        """Nobody looks while the window is hidden, behind a full-screen app or the user is away."""

        if self._fullscreen or self.state() == "withdrawn":
            return False
        if now - self._away_checked > 2:
            self._away_checked = now
            self._away = (idle_seconds() or 0) > PUPPET_AWAY_S
        return not self._away or self._actor.speaking

    # ----- what the character reacts to ----------------------------------------------------

    def act(self, motion: str) -> None:
        """Play a motion of puppet/motion.py (a nod, a bow ...) on top of the current mood."""

        if self._actor is not None:
            self._actor.play(motion)

    def _act_mood(self, expression: str) -> None:
        if self._actor is not None:
            self._actor.feel(expression)

    def _mouth_text(self, text: str) -> None:
        """Without a voice the mouth follows the text of the bubble."""

        if self._actor is not None and not self._voice_on():
            self._actor.say(text)

    def _on_mouth(self, started: float, line: MouthLine) -> None:
        if self._actor is not None:
            self._actor.lips(line, late=time.monotonic() - started)
