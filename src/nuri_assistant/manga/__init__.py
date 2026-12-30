"""The manga look: what differs per assistant (kit) and the geometry of panels and balloons (shapes).

Pure data and maths, no Tk and no Pillow; ``ui/studio.py`` does the drawing.
"""

from .kit import INK, KITS, PAPER, Kit, get_kit

__all__ = ["INK", "KITS", "PAPER", "Kit", "get_kit"]
