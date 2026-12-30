"""Talking with the model: sending a message, showing the streamed reply, start-up model check.

Mixed into ``MascotApp``; relies on its companion, chat box, ``events`` queue, ``voice`` and
``say``. The model runs on a worker thread; the ``_on_...`` methods handle its events.
"""

from __future__ import annotations

import threading

from ...companion import Companion, OllamaClient, has_model, parse_confirmation
from ...voice import VoiceStream
from .chatbox import subject_particle


class ConversationMixin:
    """The chat box, the reply and problems on the way."""

    def send(self) -> None:
        text = self.chat.text().strip()
        if not text or self.busy:
            return
        self.chat.clear()
        if self.card.visible:
            answer = parse_confirmation(text)
            if answer is not None:
                self._resolve_card(answer)
                return
        self._set_busy(True)
        self.say("…", "thinking")
        companion = self.companion
        # Japanese sentences start playing while the reply still streams (VoiceStream is thread-safe).
        stream = self.voice.stream(self._voice_id()) if self._voice_on() and companion.voice else None
        threading.Thread(target=self._ask, args=(companion, text, stream), daemon=True).start()

    def _ask(self, companion: Companion, text: str, stream: VoiceStream | None = None) -> None:
        try:
            reply = companion.reply(text, on_update=lambda visible, expression: self.events.put(("update", visible, expression)),
                                    on_voice=stream.add if stream else None)
        except Exception as exc:  # noqa: BLE001 - every failure must reach the bubble and re-enable input
            self.events.put(("error", str(exc)))
            return
        finally:
            if stream:
                stream.close()  # no more parts; its threads end once the queued ones are played
        self.events.put(("done", reply.text, reply.expression, reply.actions, reply.voice, reply.voiced))

    def _on_update(self, visible: str, expression: str | None) -> None:
        if visible:
            self._start_talking()
            self.say(visible, expression, latest=True)

    def _on_done(self, text: str, expression: str | None, actions: list, spoken: str, voiced: bool = False) -> None:
        self.talking = self._voice_playing  # the streamed voice may still be speaking
        self.gain("chat")
        self.say(text, expression, latest=True)
        if not voiced:  # nothing streamed for the final answer: speak <ja> or a translation afterwards, as before
            self.speak(text, japanese=spoken)
        self._set_busy(False)
        if actions:
            self.pending_actions = list(actions)
            self.act("tilt")  # "shall I?"
            self._show_next_card()

    def _on_error(self, message: str) -> None:
        self.talking = False
        self.say(f"앗, 문제가 생겼어요.\n{message}", "sad")
        self._set_busy(False)

    def _on_voice(self, playing: bool) -> None:
        self._voice_playing = playing
        if playing:
            self._start_talking()
        else:
            self.talking = False
            if self._actor is not None:
                self._actor.hush()

    def _on_voice_error(self, message: str) -> None:
        if not self._voice_error_shown:
            self._voice_error_shown = True
            self.say(f"목소리가 안 나와요.\n{message}", "sad")

    def _on_notice(self, message: str, expression: str) -> None:
        if self.state() == "withdrawn":
            # The picker is still open; the greeting after picking would overwrite it.
            self._held_notices.append((message, expression))
        else:
            self.say(message, expression)

    def _on_setup_needed(self) -> None:
        # One window at a time on the first run: the picker, the privacy notice, then this one.
        if self.state() == "withdrawn" or not self.settings.privacy_shown:
            self._setup_held = True
        else:
            self._setup_held = False
            self.open_setup_check()

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        if busy:
            self.chat.set_enabled(False, f"{subject_particle(self.persona.name)} 대답하는 중…")
        else:
            self.chat.set_enabled(True, self._idle_hint())
            if self.chat.visible:
                self.chat.focus()

    def _check_model(self, offer_setup: bool = False) -> None:
        client, model = OllamaClient(self.settings.ollama_url), self.settings.model
        try:
            installed = client.list_models()
        except Exception as exc:  # noqa: BLE001 - shown to the user, app keeps running
            self.events.put(("notice", f"{exc}\n설치: https://ollama.com", "sad"))
            if offer_setup:
                self.events.put(("setup_needed",))
            return
        if not has_model(installed, model):
            self.events.put(("notice", f"'{model}' 모델이 아직 없어요.\n터미널에서 ollama pull {model} 을 실행해 주세요.", "surprised"))
            if offer_setup:
                self.events.put(("setup_needed",))
