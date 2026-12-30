from __future__ import annotations

import tkinter as tk
import webbrowser
from datetime import datetime
from collections.abc import Callable

from ...announcements import price_text
from ...companion import get_persona
from ...manga.kit import balloon_kind
from ...manga.shapes import LINE_MOTIFS, balloon_size
from ...pricewatch import Watch, WatchStore, parse_price, won
from ..theme import DANGER, FONT, GREY, HEAD, INK, PAPER, fit
from .cards import SIDE, CardListWindow

WIDTH = 480
PANEL_H = 124
HIT_H = 256
# Checks run on a worker thread; redraw after a guess at how long a round of lookups takes.
REFRESH_AFTER_CHECK_MS = 4000


class PriceWindow(CardListWindow):
    """Price watches as panels. The first one at its target gets the big coloured panel with the assistant in it."""

    FACE = False

    def __init__(self, master: tk.Misc, store: WatchStore, check_now: Callable[[], None], has_source: Callable[[], bool]) -> None:
        super().__init__(master, store, "최저가 알림", (WIDTH, 660), min_height=420)
        self.check_now = check_now
        self.has_source = has_source
        self._notice = self._source_notice()
        self.query, self.target = self._add_page(("상품 이름 또는 링크", 17), ("목표가 (선택)", 9), heading="최저가",
                                                 side=("지금 확인", self._check_clicked))

    # ----- form -----------------------------------------------------------------------

    def _add(self) -> None:
        text = self._value(self.query)
        if not text:
            return
        is_url = text.startswith(("http://", "https://"))
        if not is_url and not self.has_source():
            self._say("상품 이름으로 감시하려면 메뉴의 '가격 알림 설정'에서 네이버 쇼핑 API 키를 먼저 넣어 주세요.")
            return
        target = parse_price(self._value(self.target))
        self.store.add("" if is_url else text, text if is_url else "", target)
        self._clear_form(self.query, self.target)
        self.check_now()
        self.refresh()

    def _source_notice(self) -> tuple[str, str]:
        if not self.has_source():
            return "API 키가 없어서 상품 링크 감시만 돼요. 메뉴의 '가격 알림 설정'에서 네이버 쇼핑 키를 넣어 주세요.", DANGER
        return "이름으로 등록하면 네이버 쇼핑에서 최저가를 찾아요. 링크로 등록하면 그 페이지 가격을 봐요.", GREY

    def _check_clicked(self) -> None:
        self.check_now()
        self._say("가격을 확인하는 중이에요. 잠시 뒤 새로 고쳐져요.", GREY)
        self.after(REFRESH_AFTER_CHECK_MS, lambda: self.winfo_exists() and self._say(*self._source_notice()))

    # ----- drawing ----------------------------------------------------------------------

    def refresh(self) -> None:
        if not self.winfo_exists():
            return
        width = self._clear_canvas()
        watches = self.store.all()
        self._set_top(f"{len(watches)}개 보는 중" if watches else "")
        if not watches:
            self._draw_empty(width, "등록된 최저가 알림이 없어요",
                             "위에 상품을 추가하거나 비서에게\n\"에어팟 30만원 아래로 떨어지면 알려줘\"라고 말해 보세요.")
            return
        y: float = self._top_height
        hits = [watch for watch in watches if _hit(watch)]
        if hits:
            y = self._hit_panel(hits[0], y, width)
        for watch in hits[1:] + [watch for watch in watches if not _hit(watch)]:
            y = self._watch_panel(watch, y, width)
        self._finish(width, y)

    def _hit_panel(self, watch: Watch, y: float, width: int) -> float:
        canvas, kit, spot = self.canvas, self.kit, self.studio.spot
        fx, fy = width - 118, y + 134
        back = ("pattern", SIDE, y, width - 2 * SIDE, HIT_H, PAPER) if kit.motif in (*LINE_MOTIFS, "star", "snow", "petal") \
            else ("focus", fx, fy, 128, 122, PAPER)
        card = [(24, y + 100), (width - 238, y + 100), (width - 246, y + 236), (24, y + 236)]
        edge = [(21, y + 97), (width - 234.8, y + 97), (width - 243.2, y + 239), (21, y + 239)]
        tag, end = self._panel(y, HIT_H, width, fill=spot, weight=4, decor=(
            back, ("face", "happy", fx, fy, 1.02), ("fill", edge, INK, True), ("fill", card, PAPER, True)))
        room = width - 238 - 48
        self._text(tag, 36, y + 118, fit(watch.label, (FONT, 10, "bold"), room), 10, bold=True)
        price = won(watch.last_price)
        size = next(size for size in (28, 24, 20, 16) if size == 16 or fit(price, (HEAD, size), room) == price)
        self._text(tag, 36, y + 149, price, size, head=True)
        saved = watch.target_price - watch.last_price
        detail = f"목표보다 {won(saved)} 싸요" if saved else "딱 목표가예요"
        self._text(tag, 36, y + 178, fit(detail, (FONT, 9, "bold"), room), 9, bold=True)
        self._text(tag, 36, y + 194, fit(", ".join(filter(None, (watch.last_mall, watch.last_checked and _ago(watch.last_checked)))), (FONT, 9), room), 9, color=GREY)
        if watch.last_link:
            self._action(tag, f"open_{watch.id}", 34, y + 205, "열기", lambda: webbrowser.open(watch.last_link), spot)
        self._delete_button(watch.id, width - 254, y + 118, tag)

        kind = balloon_kind("angry" if kit.bolt else "happy" if kit.motif in ("dot", "star", "petal") else "neutral")
        line = price_text(get_persona(self.studio.persona_id), fit(watch.label, (FONT, 9, "bold"), 110), watch.last_price, watch.last_mall)
        text = self._text(tag, 0, 0, line, 9, bold=True, anchor="center", justify="center", width=width - 270)
        x1, y1, x2, y2 = canvas.bbox(text)
        w, h, power = balloon_size(x2 - x1, y2 - y1, kind)
        cx, cy = max(20 + w / 2, (width - 230) / 2), max(y + 10 + h / 2, y + 52)
        canvas.coords(text, cx, cy)
        self.studio.balloon(canvas, (cx - w / 2, cy - h / 2, w, h), kind, power, tip=(max(cx + w / 2 + 14, width - 200), cy + 26), halo=True, tags=tag)
        canvas.tag_raise(text)

        size = 48 if len(kit.hit) < 4 else 36
        self.studio.word(canvas, width - 92, y + HIT_H - 38, kit.hit, size, PAPER, INK, 9, tags=tag)
        return end

    def _watch_panel(self, watch: Watch, y: float, width: int) -> float:
        tag, end = self._panel(y, PANEL_H, width, fill=self.studio.spot if _hit(watch) else PAPER)
        soft = INK if _hit(watch) else GREY
        self._text(tag, 28, y + 28, fit(watch.label, (FONT, 11, "bold"), width - 170), 11, bold=True)
        if watch.last_price is None:
            self._text(tag, 28, y + 56, "확인 전", 16, head=True, color=soft)
        else:
            price = self._text(tag, 28, y + 56, won(watch.last_price), 20, head=True)
            x = self.canvas.bbox(price)[2] + 8
            self._text(tag, x, y + 60, fit(watch.last_mall, (FONT, 9), int(width - 160 - x)), 9, color=soft)
        detail_font = (FONT, 9)
        if watch.last_error:
            self._text(tag, 28, y + 82, fit(watch.last_error, detail_font, width - 60), 9, color=DANGER)
        else:
            self._text(tag, 28, y + 82, fit(_detail(watch), detail_font, width - 60), 9, color=soft)
            if watch.target_price and watch.last_price:  # full bar = the target is reached
                share = min(watch.target_price / watch.last_price, 1)
                self.canvas.create_rectangle(28, y + 95, 228, y + 102, fill=PAPER, outline=INK, width=1, tags=tag)
                self.canvas.create_rectangle(28, y + 95, 28 + 200 * share, y + 102, fill=INK, outline="", tags=tag)
        self._sparkline(watch, width - 140, y + 46, width - 34, y + 70, tag)
        if watch.last_link:
            self._action(tag, f"open_{watch.id}", width - 120, y + 16, "열기", lambda: webbrowser.open(watch.last_link), PAPER)
        self._delete_button(watch.id, width - 34, y + 28, tag, back=self.studio.spot if _hit(watch) else None)
        return end

    def _sparkline(self, watch: Watch, x1: float, y1: float, x2: float, y2: float, tag: str) -> None:
        points = [price for _when, price, _mall in reversed(self.store.history(watch.id, limit=30))]
        if len(points) < 2:
            return
        low, high = min(points), max(points)
        span = max(high - low, 1)
        step = (x2 - x1) / (len(points) - 1)
        coords = [(x1 + i * step, y2 - (price - low) / span * (y2 - y1) if high > low else (y1 + y2) / 2)
                  for i, price in enumerate(points)]
        self.canvas.create_line(*[value for point in coords for value in point], fill=INK, width=2, joinstyle="round", tags=tag)
        ex, ey = coords[-1]
        self.canvas.create_oval(ex - 4, ey - 4, ex + 4, ey + 4, fill=self.studio.spot, outline=INK, width=2, tags=tag)


def _hit(watch: Watch) -> bool:
    return watch.target_price is not None and watch.last_price is not None and watch.last_price <= watch.target_price


def _detail(watch: Watch) -> str:
    details = []
    if watch.target_price:
        details.append(f"목표 {won(watch.target_price)}")
    if watch.lowest_seen:
        details.append(f"최저 {won(watch.lowest_seen)}")
    if watch.last_checked:
        details.append(_ago(watch.last_checked))
    return ", ".join(details)


def _ago(moment: datetime) -> str:
    minutes = int((datetime.now() - moment).total_seconds() // 60)
    if minutes < 1:
        return "방금 확인"
    if minutes < 60:
        return f"{minutes}분 전 확인"
    if minutes < 60 * 24:
        return f"{minutes // 60}시간 전 확인"
    return f"{moment:%m/%d} 확인"
