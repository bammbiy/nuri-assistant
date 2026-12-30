"""UI smoke test: start the character app and open every window once.

The unit tests never import ``ui/``, so a broken import or a renamed argument in a window
only showed up when a person opened it. This test needs tkinter and a display, and is skipped
without them (Linux CI runs it under xvfb, Windows runners have a desktop).
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

try:
    import tkinter as tk
except ImportError:  # the plain unit tests still run on a Python without tkinter
    tk = None


def _display_available() -> bool:
    if tk is None:
        return False
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        return False
    try:
        root = tk.Tk()
    except tk.TclError:
        return False
    root.destroy()
    return True


# Menu entries that open a window (or change the view) without asking a question.
# Left out on purpose: "내 이름 설정", "이 캐릭터의 기억 지우기" and "처음 상태로 되돌리기…" (modal dialogs), "종료".
MENU_WINDOWS = [
    "AI 설정…", "준비 확인…", "일정 보기", "캘린더 연결…", "할 일", "집중 타이머…", "최저가 알림", "가격 알림 설정…", "음성 설정…",
    "생활 알림 설정…", "대화 기록 보기", "기억 수첩", "게임 기록", "개인정보 안내", "파일 정리 도구", "파일 정리 설정…",
    "파일/구매 비서", "비서 선택…",
]
MENU_ACTIONS = ["오늘 일정 브리핑", "오늘 하루 정리", "우리 사이", "오늘의 운세", "전신으로 보기", "전신으로 보기",
                "선명하게 보기 (고배율 화면)", "선명하게 보기 (고배율 화면)", "움직이는 그림", "움직이는 그림"]


@unittest.skipUnless(_display_available(), "tkinter와 화면(DISPLAY)이 있어야 하는 테스트")
class UiSmokeTest(unittest.TestCase):
    def setUp(self) -> None:
        from src.nuri_assistant.ui.character.mascot import MascotApp

        self.tmp = tempfile.TemporaryDirectory()
        app_dir = Path(self.tmp.name)
        # Nothing may leave the machine: closed local ports, voice off, no start-up picker.
        (app_dir / "companion.json").write_text(json.dumps({
            "ollama_url": "http://127.0.0.1:9", "voice_url": "http://127.0.0.1:9", "voice_enabled": False,
            "pick_on_start": False, "privacy_shown": True, "weather_city": "",
        }), encoding="utf-8")
        self.errors: list[str] = []
        self.app = MascotApp(app_dir)
        self.app.report_callback_exception = lambda exc, value, tb: self.errors.append(f"{exc.__name__}: {value}")
        self.app.update()
        # The closed Ollama port makes the start-up check open the setup window at some point; wait for
        # that (events are polled by after()) and close it, so the tests below always start from a clean slate.
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not self._toplevels():
            self.app.update()
            time.sleep(0.05)
        for window in self._toplevels():
            window.destroy()
        self.app.update()

    def tearDown(self) -> None:
        try:
            self.app.destroy()
        except tk.TclError:
            pass
        self.tmp.cleanup()

    def _invoke(self, label: str) -> None:
        menu = self.app.menu
        for index in range(menu.index("end") + 1):
            if menu.type(index) in ("command", "checkbutton") and menu.entrycget(index, "label") == label:
                menu.invoke(index)
                self.app.update()
                return
        self.fail(f"메뉴에 '{label}' 항목이 없음")

    def _toplevels(self) -> list:
        return [w for w in self.app.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_exists()]

    def test_every_menu_window_opens(self) -> None:
        for label in MENU_WINDOWS:
            with self.subTest(label):
                before = set(self._toplevels())
                self._invoke(label)
                opened = [w for w in self._toplevels() if w not in before]
                self.assertTrue(opened, f"'{label}'을 눌러도 창이 열리지 않음")
                for window in opened:
                    window.destroy()
                self.app.update()
        self.assertEqual(self.errors, [])

    def test_menu_actions_run(self) -> None:
        for label in MENU_ACTIONS:
            self._invoke(label)
        self.assertEqual(self.errors, [])

    def _wait(self, done) -> None:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not done():
            self.app.update()
            time.sleep(0.01)
        self.assertTrue(done())

    def test_chat_reply_opens_a_card_and_approval_saves_it(self) -> None:
        class Client:
            rounds = 0

            def chat_stream(self, _model, _messages, options=None, tools=None):
                self.rounds += 1
                if self.rounds == 1:
                    yield ToolCall("add_event", {"title": "치과", "when": "내일 오후 3시"})
                else:
                    yield "[happy] 등록할까요?"

        from src.nuri_assistant.companion.llm import ToolCall

        app = self.app
        app.companion.client = Client()
        app.chat.text = lambda: "내일 3시에 치과"
        app.send()
        self.assertTrue(app.busy)
        self._wait(lambda: not app.busy)
        self.assertEqual(app.bubble.text, "등록할까요?")
        self.assertTrue(app.card.visible)
        self.assertEqual(app.schedule.between(datetime.now(), datetime.now() + timedelta(days=3)), [])
        app._resolve_card(True)
        self.assertFalse(app.card.visible)
        self.assertEqual([event.title for event in app.schedule.between(datetime.now(), datetime.now() + timedelta(days=3))], ["치과"])
        self.assertEqual(self.errors, [])

    def test_game_lines_wait_behind_full_screen(self) -> None:
        from src.nuri_assistant.games import Game

        app, game, now = self.app, Game("도타 2"), datetime.now()
        app.settings = replace(app.settings, game_nag_minutes=30)
        said = []
        app.say = lambda text, _expression=None: said.append(text)

        def play(minutes: int) -> None:
            nonlocal now
            for _ in range(minutes * 6):
                now += timedelta(seconds=10)
                app._follow_games({1: game}, 1, now)

        app.talk = lambda *_args: self.fail("talk() loads the local model during a game")
        play(1)
        self.assertEqual(len(said), 1)  # hello and a tip
        self.assertIn("\n", said[0])
        self.assertEqual(app.toolbox.execute("search_game_tips", {"topic": "와드"})["game"], "도타 2")
        app._fullscreen = True
        play(31)
        self.assertEqual(len(said), 1)
        app._fullscreen = False
        play(1)
        self.assertIn("32분", said[-1])
        app._fullscreen, app.settings = True, replace(app.settings, game_over_fullscreen=True)
        play(29)
        self.assertIn("1시간", said[-1])
        self.assertNotIn("\n", said[-1])
        app._fullscreen, app.talk = False, app.say
        for _ in range(7):
            now += timedelta(seconds=10)
            app._follow_games({}, None, now)
        self.assertEqual(len(said), 4)
        self.assertEqual(app.games.records(now.date())[0].name, "도타 2")
        self.assertEqual(self.errors, [])

    def test_loop_goes_on_after_an_error(self) -> None:
        rounds = []

        def step() -> None:
            rounds.append(1)
            raise ValueError("broken step")

        self.app._every(5, step)
        self._wait(lambda: len(rounds) >= 3)
        self.assertIn("ValueError: broken step", self.errors)

    def test_dialog_background_work(self) -> None:
        from src.nuri_assistant.ui.windows.dialog import Dialog

        def fail() -> None:
            raise OSError("no network")

        got, dialog = [], Dialog(self.app, "시험")
        dialog.run_in_background(lambda: dialog.call_soon(got.append, "half") or "done", got.append, got.append)
        self._wait(lambda: got == ["half", "done"])
        dialog.run_in_background(fail, got.append, lambda exc: got.append(str(exc)))
        self._wait(lambda: got[2:] == ["no network"])

        release = threading.Event()
        dialog.run_in_background(release.wait, got.append, got.append)
        dialog.destroy()  # closed while still working: the answer is dropped
        release.set()
        end = time.monotonic() + 0.3
        while time.monotonic() < end:
            self.app.update()
            time.sleep(0.01)
        self.assertEqual(len(got), 3)
        self.assertEqual(self.errors, [])

    def _fill(self) -> None:
        now = datetime.now()
        for title, days in (("지난 일", -2), ("오늘 일", 0), ("다음 일", 3)):
            self.app.todos.add(title, now + timedelta(days=days), True)
        self.app.schedule.add("회의", now + timedelta(minutes=30), False, None)
        self.app.schedule.add("치과", now + timedelta(days=1), True, None)
        for query, target in (("이어폰", 45000), ("모니터", 100000), ("원두", None)):
            self.app.watches.add(query, "", target)
        with self.app.watches._connect() as conn:
            conn.execute("UPDATE price_watches SET last_price = 41900, last_mall = '네이버', last_link = 'http://127.0.0.1/' WHERE target_price IS NOT NULL")
        for role, content in (("user", "안녕"), ("assistant", "[happy] 안녕하세요!"), ("assistant", "[angry] 또요?"), ("assistant", "그냥 말")):
            self.app.store.add(self.app.persona.id, role, content)

    def _open_and_draw(self, label: str) -> tk.Toplevel:
        before = set(self._toplevels())
        self._invoke(label)
        window = next(w for w in self._toplevels() if w not in before)
        end = time.monotonic() + 0.25
        while time.monotonic() < end:
            self.app.update()
            time.sleep(0.01)
        return window

    def test_pages_with_content_in_every_look(self) -> None:
        from src.nuri_assistant.companion import PERSONAS

        self._fill()
        for persona_id in PERSONAS:
            self.app._update_settings(persona_id=persona_id)
            for label in ("할 일", "일정 보기", "최저가 알림", "대화 기록 보기"):
                with self.subTest(persona=persona_id, window=label):
                    window = self._open_and_draw(label)
                    window.canvas.yview_scroll(3, "units")
                    window.refresh()
                    window.destroy()
        self.assertEqual(self.errors, [])

    def test_pages_without_pillow(self) -> None:
        from unittest import mock

        from src.nuri_assistant.ui import ink

        self._fill()
        with mock.patch.object(ink, "Image", None):
            self.app._update_settings(persona_id="akane")
            self.app.say("그림 라이브러리가 없어도 말해요.", "happy")
            for label in ("할 일", "일정 보기", "최저가 알림", "대화 기록 보기", "비서 선택…", "AI 설정…"):
                with self.subTest(label):
                    self._open_and_draw(label).destroy()
        self.assertEqual(self.errors, [])

    def test_ticking_a_to_do_finishes_it(self) -> None:
        self._fill()
        window = self._open_and_draw("할 일")
        todo = next(todo for todo in self.app.todos.open() if todo.title == "오늘 일")
        window._toggle(todo, 24, 200)
        self._wait(lambda: not window._cheer)
        self.assertNotIn(todo.id, [open_.id for open_ in self.app.todos.open()])
        self.assertTrue(window.canvas.find_withtag(f"check_{todo.id}"))
        self.assertEqual(self.errors, [])

    def test_picker_starts_with_the_chosen_assistant(self) -> None:
        window = self._open_and_draw("비서 선택…")
        window.choose("akane")
        window.choose("reika")
        end = time.monotonic() + 1
        while time.monotonic() < end:
            self.app.update()
            time.sleep(0.01)
        self.assertEqual(self.app.persona.id, "nuri")
        window._pick(window.chosen)
        self.assertEqual(self.app.persona.id, "reika")
        self.assertEqual(self.app.studio.persona_id, "reika")
        self.assertEqual(self.errors, [])

    def test_confirm_card_stays_below_her_face(self) -> None:
        from types import SimpleNamespace

        app = self.app
        floor = app._floor
        app.card.show(SimpleNamespace(kind="add", heading="일정 추가", when="내일 오후 3시", title="치과"), lambda: None, lambda: None)
        self.assertLess(app._floor, floor)
        app.card.hide()
        self.assertEqual(app._floor, floor)
        self.assertEqual(self.errors, [])

    def test_first_start_is_empty_and_opens_one_window_at_a_time(self) -> None:
        # Nothing of ours in a new user's lists, and the notice and the setup window do not pile up.
        app = self.app
        ever = (datetime.now() - timedelta(days=4000), datetime.now() + timedelta(days=4000))
        for found in (app.schedule.between(*ever), app.todos.open(), app.todos.recently_done(5), app.watches.all(), app.memos.all(),
                      app.store.recent(app.persona.id, 5)):
            self.assertEqual(list(found), [])
        app._update_settings(privacy_shown=False)
        app._first_privacy_notice()
        app._on_setup_needed()
        self.assertEqual([window.title() for window in self._toplevels()], ["처음 오신 걸 환영해요"])
        self._toplevels()[0]._close()
        app.update()
        self.assertEqual([window.title() for window in self._toplevels()], ["준비 확인"])
        self.assertEqual(self.errors, [])

    def test_starting_over_asks_first_and_keeps_the_conversation(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from src.nuri_assistant.ui.character import menu_mixin

        app = self.app
        self._fill()
        window = self._open_and_draw("할 일")
        app.pending_actions = [SimpleNamespace(kind="add", heading="일정 추가", when="내일", title="치과")]
        app._show_next_card()
        with mock.patch.object(menu_mixin.messagebox, "askyesno", return_value=False):
            self._invoke("처음 상태로 되돌리기…")
        self.assertEqual(len(app.todos.open()), 3)
        self.assertTrue(app.card.visible)
        with mock.patch.object(menu_mixin.messagebox, "askyesno", return_value=True):
            self._invoke("처음 상태로 되돌리기…")
        self.assertEqual((app.todos.open(), app.watches.all()), ([], []))
        self.assertFalse(app.card.visible)
        self.assertFalse(window.canvas.find_withtag("check_1"))
        said = [line["content"] for line in app.store.recent(app.persona.id, 20)]
        self.assertIn("안녕", said)
        self.assertIn("그대로 기억", said[-1])
        self.assertEqual(self.errors, [])

    def test_file_assistant_starts_without_a_command(self) -> None:
        self.assertEqual(self._open_and_draw("파일/구매 비서").command_var.get(), "")

    def test_windows_fit_a_low_screen(self) -> None:
        from unittest import mock

        from src.nuri_assistant.screen import Rect
        from src.nuri_assistant.ui import theme

        with mock.patch.object(theme, "work_area", lambda *_size: Rect(0, 0, 1280, 680)):  # 1080p at 150%
            for label in MENU_WINDOWS:
                if label == "비서 선택…":  # borderless
                    continue
                with self.subTest(label):
                    window = self._open_and_draw(label)
                    self.assertLessEqual(window.winfo_height(), 680 - 30)
                    window.destroy()
        self.assertEqual(self.errors, [])

    def test_long_lines_keep_their_start_and_replies_their_end(self) -> None:
        app = self.app
        text = "처음 일정. " + "가운데 이야기. " * 60 + "마지막 문장"

        def shown() -> str:
            return "".join(app.canvas.itemcget(item, "text") for item in app.canvas.find_withtag("bubble") if app.canvas.type(item) == "text")

        app._update_settings(animated=False)
        app.say(text)
        self.assertTrue(shown().startswith("처음 일정") and shown().endswith("…"))
        app.say(text, latest=True)
        self.assertTrue(shown().startswith("…") and shown().endswith("마지막 문장"))

    def test_menu_list_is_complete(self) -> None:
        # A new menu entry must be added to one of the lists above (or to the skipped ones).
        skipped = {"내 이름 설정", "이 캐릭터의 기억 지우기", "처음 상태로 되돌리기…", "종료", "윈도우 시작할 때 켜기"}
        menu = self.app.menu
        labels = {menu.entrycget(i, "label") for i in range(menu.index("end") + 1) if menu.type(i) != "separator"}
        self.assertEqual(labels - set(MENU_WINDOWS) - set(MENU_ACTIONS) - skipped, set())


if __name__ == "__main__":
    unittest.main()
