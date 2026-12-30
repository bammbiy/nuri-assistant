"""Paper edge around the character, as if she were cut out of a page (needs Pillow)."""

from __future__ import annotations

from PIL import Image, ImageFilter

from ...manga import PAPER

EDGE = 3  # px
_NEAR = [0] * 12 + [255] * 244
_PAPER = Image.new("RGBA", (1, 1), PAPER)


def add_paper_edge(picture: Image.Image) -> Image.Image:
    """The picture on a paper shape 3px larger than itself. Alpha stays 0 or 255 for a hard-edged picture."""

    # A blurred outline cut low is a round, cheap way to grow a shape (this runs on every frame).
    grown = picture.getchannel("A").filter(ImageFilter.BoxBlur(EDGE)).point(_NEAR)
    out = Image.new("RGBA", picture.size, (0, 0, 0, 0))
    out.paste(_PAPER.resize(picture.size), (0, 0), grown)
    out.alpha_composite(picture)
    return out
