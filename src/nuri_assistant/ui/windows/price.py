from __future__ import annotations

import tkinter as tk
import webbrowser
from datetime import datetime
from collections.abc import Callable

from ...pricewatch import Watch, WatchStore, parse_price, won
from ..theme import ACCENT, CARD, CARD_LINE, DANGER, FONT, SOFT, SUBTLE, TEXT, TODAY, button, draw_pill, fit
from .cards import PAD, CardListWindow, draw_card


WIDTH = 460
CARD_H = 92
# Checks run on a worker thread; redraw after a guess at how long a round of lookups takes.
REFRESH_AFTER_CHECK_MS = 4000


class PriceWindow(CardListWindow):
    """Price watches as cards: current lowest price, target, history low, open/delete."""

    def __init__(self, master: tk.Misc, store: WatchStore, check_now: Callable[[], None], has_source: Callable[[], bool]) -> None:
        super().__init__(master, store, "최저가 알림", (WIDTH, 620), min_height=400)
        self.check_now = check_now
        self.has_source = has_source

        button(self._add_header("최저가 알림"), "지금 확인", self._check_clicked, primary=False).pack(side="right")
        self.query, self.target = self._add_form(("상품 이름 또는 링크", 24), ("목표가 (선택)", 10), bottom=6)
        self.notice = self._add_notice(SUBTLE, justify="left", wraplength=WIDTH - 2 * PAD)
        self._add_card_list()
        self._update_notice()

    # ----- form -----------------------------------------------------------------------

    def _add(self) -> None:
        text = self._value(self.query)
        if not text:
            return
        is_url = text.startswith(("http://", "https://"))
        if not is_url and not self.has_source():
            self.notice.configure(text="상품 이름으로 감시하려면 메뉴의 '가격 알림 설정'에서 네이버 쇼핑 API 키를 먼저 넣어 주세요.", fg=DANGER)
            return
        target = parse_price(self._value(self.target))
        self.store.add("" if is_url else text, text if is_url else "", target)
        self._clear_form(self.query, self.target)
        self.check_now()
        self.refresh()

    def _update_notice(self) -> None:
        if not self.has_source():
            self.notice.configure(text="API 키가 없어서 상품 링크 감시만 돼요. 메뉴의 '가격 알림 설정'에서 네이버 쇼핑 키를 넣어 주세요.", fg=DANGER)
        else:
            self.notice.configure(text="이름으로 등록하면 네이버 쇼핑에서 최저가를 찾아요. 링크로 등록하면 그 페이지 가격을 봐요.", fg=SUBTLE)

    def _check_clicked(self) -> None:
        self.check_now()
        self.notice.configure(text="가격을 확인하는 중이에요. 잠시 뒤 새로 고쳐져요.", fg=SUBTLE)
        self.after(REFRESH_AFTER_CHECK_MS, self.refresh)
        self.after(REFRESH_AFTER_CHECK_MS, self._update_notice)

    # ----- drawing ----------------------------------------------------------------------

    def refresh(self) -> None:
        if not self.winfo_exists():
            return
        width = self._clear_canvas()
        watches = self.store.all()
        if not watches:
            self._draw_empty(width, "등록된 최저가 알림이 없어요",
                             "위에 상품을 추가하거나 비서에게\n\"에어팟 30만원 아래로 떨어지면 알려줘\"라고 말해 보세요.",
                             lambda cx, cy: self.canvas.create_text(cx, cy - 36, text="₩", font=(FONT, 24, "bold"), fill=ACCENT))
            return
        y = 6
        for watch in watches:
            y = self._card(watch, y, width)
        self.canvas.configure(scrollregion=(0, 0, width, y + PAD))

    def _card(self, watch: Watch, y: int, width: int) -> int:
        canvas = self.canvas
        x1, x2, y2 = PAD, width - PAD, y + CARD_H
        hit = watch.target_price is not None and watch.last_price is not None and watch.last_price <= watch.target_price
        draw_card(canvas, x1, y, x2, y2, outline=TODAY if hit else CARD_LINE, width=2 if hit else 1)
        canvas.create_rectangle(x1 + 1, y + 12, x1 + 4, y2 - 12, fill=TODAY if hit else ACCENT, outline="")

        title_font = (FONT, 11, "bold")
        canvas.create_text(x1 + 18, y + 20, text=fit(watch.label, title_font, x2 - x1 - 150), anchor="w", font=title_font, fill=TEXT)
        if watch.last_price is not None:
            price = canvas.create_text(x1 + 18, y + 46, text=won(watch.last_price), anchor="w", font=(FONT, 15, "bold"), fill=TODAY if hit else TEXT)
            canvas.create_text(canvas.bbox(price)[2] + 8, y + 48, text=watch.last_mall, anchor="w", font=(FONT, 9), fill=SUBTLE)
        else:
            canvas.create_text(x1 + 18, y + 46, text="확인 전", anchor="w", font=(FONT, 13, "bold"), fill=SUBTLE)

        self._sparkline(watch, x2 - 150, y + 38, x2 - 20, y + 62)

        details = []
        if watch.target_price:
            details.append(f"목표 {won(watch.target_price)}")
        if watch.lowest_seen:
            details.append(f"최저 {won(watch.lowest_seen)}")
        if watch.last_checked:
            details.append(_ago(watch.last_checked))
        detail = "  ·  ".join(details)
        color = SUBTLE
        if watch.last_error:
            detail, color = watch.last_error, DANGER
        detail_font = (FONT, 9)
        canvas.create_text(x1 + 18, y + 72, text=fit(detail, detail_font, x2 - x1 - 90), anchor="w", font=detail_font, fill=color)

        if watch.last_link:
            tag = f"open_{watch.id}"
            draw_pill(canvas, x2 - 84, y + 10, x2 - 40, y + 32, fill=SOFT, tags=(tag, f"{tag}_bg"))
            canvas.create_text(x2 - 62, y + 21, text="열기", font=(FONT, 9, "bold"), fill=ACCENT, tags=(tag,))
            canvas.tag_bind(tag, "<Button-1>", lambda _e, link=watch.last_link: webbrowser.open(link))
        self._delete_button(watch.id, x2 - 22, y + 21)
        return y2 + 10

    def _sparkline(self, watch: Watch, x1: int, y1: int, x2: int, y2: int) -> None:
        points = [price for _when, price, _mall in reversed(self.store.history(watch.id, limit=30))]
        if len(points) < 2:
            return
        low, high = min(points), max(points)
        span = max(high - low, 1)
        step = (x2 - x1) / (len(points) - 1)
        coords = [(x1 + i * step, y2 - (price - low) / span * (y2 - y1) if high > low else (y1 + y2) / 2)
                  for i, price in enumerate(points)]
        flat = [value for point in coords for value in point]
        self.canvas.create_line(*flat, fill=ACCENT, width=2, capstyle="round", joinstyle="round")
        lowest = len(points) - 1 - points[::-1].index(low)  # latest occurrence of the minimum
        lx, ly = coords[lowest]
        self.canvas.create_oval(lx - 3, ly - 3, lx + 3, ly + 3, fill=TODAY, outline="")
        ex, ey = coords[-1]
        if lowest != len(points) - 1:
            self.canvas.create_oval(ex - 3, ey - 3, ex + 3, ey + 3, fill=ACCENT, outline=CARD, width=1)


def _ago(moment: datetime) -> str:
    minutes = int((datetime.now() - moment).total_seconds() // 60)
    if minutes < 1:
        return "방금 확인"
    if minutes < 60:
        return f"{minutes}분 전 확인"
    if minutes < 60 * 24:
        return f"{minutes // 60}시간 전 확인"
    return f"{moment:%m/%d} 확인"
