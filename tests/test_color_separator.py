import numpy as np
from PIL import Image, ImageDraw

from water_meter_ocr.color_separator import ColorUnitSeparator
from water_meter_ocr.schemas import DigitDetection


def _make_synthetic_meter(
    num_black: int,
    num_red: int,
    vertical: bool = False,
    red_first: bool = False,
    warm_cast: bool = False,
    grayscale: bool = False,
) -> tuple[Image.Image, list[DigitDetection]]:
    """Build a synthetic multi-dial water meter image with black (m^3) and red (liter) dials."""
    total = num_black + num_red
    slot = 40
    pad = 10
    if vertical:
        w, h = 80, total * slot + 2 * pad
    else:
        w, h = total * slot + 2 * pad, 80

    # Neutral off-white casing
    bg_color = (235, 222, 200) if warm_cast else (235, 235, 235)
    img = Image.new("RGB", (w, h), bg_color)
    draw = ImageDraw.Draw(img)

    colors = (["red"] * num_red + ["black"] * num_black) if red_first else (["black"] * num_black + ["red"] * num_red)
    dets: list[DigitDetection] = []

    for i, col in enumerate(colors):
        if vertical:
            x1, y1, x2, y2 = 20, pad + i * slot + 4, 60, pad + (i + 1) * slot - 4
        else:
            x1, y1, x2, y2 = pad + i * slot + 4, 20, pad + (i + 1) * slot - 4, 60

        if grayscale:
            fill = (120, 120, 120) if col == "red" else (35, 35, 35)
        elif col == "red":
            fill = (205, 45, 35) if warm_cast else (195, 25, 25)
        else:
            fill = (48, 38, 28) if warm_cast else (25, 25, 25)

        draw.rectangle([x1, y1, x2, y2], fill=fill)
        # White digit glyph inside the colored dial wheel
        draw.rectangle([x1 + 10, y1 + 8, x2 - 10, y2 - 8], outline=(245, 245, 245), width=3)

        dets.append(
            DigitDetection(
                digit=str((i + 1) % 10),
                confidence=0.90,
                bbox=[x1, y1, x2, y2],
                is_decimal=False,
                is_half_digit=False,
            )
        )

    return img, dets


def test_color_separation_5_black_3_red():
    img, dets = _make_synthetic_meter(num_black=5, num_red=3)
    sep = ColorUnitSeparator()
    res = sep.classify_and_orient(img, dets)

    assert len(res) == 8
    assert [d.dial_color for d in res] == ["black"] * 5 + ["red"] * 3
    assert [d.is_decimal for d in res] == [False] * 5 + [True] * 3
    assert all(d.redness_score > 0.3 for d in res[5:])
    assert all(d.redness_score < 0.2 for d in res[:5])


def test_color_separation_warm_cast_resilience():
    img, dets = _make_synthetic_meter(num_black=5, num_red=3, warm_cast=True)
    sep = ColorUnitSeparator()
    res = sep.classify_and_orient(img, dets)

    assert [d.dial_color for d in res] == ["black"] * 5 + ["red"] * 3
    assert [d.is_decimal for d in res] == [False] * 5 + [True] * 3


def test_color_separation_black_only_5_digits_no_decimal_split():
    img, dets = _make_synthetic_meter(num_black=5, num_red=0)
    sep = ColorUnitSeparator()
    res = sep.classify_and_orient(img, dets)

    assert [d.dial_color for d in res] == ["black"] * 5
    assert [d.is_decimal for d in res] == [False] * 5


def test_color_separation_partial_2_red_digits():
    img, dets = _make_synthetic_meter(num_black=5, num_red=2)
    sep = ColorUnitSeparator()
    res = sep.classify_and_orient(img, dets)

    assert [d.dial_color for d in res] == ["black"] * 5 + ["red"] * 2
    assert [d.is_decimal for d in res] == [False] * 5 + [True] * 2


def test_color_separation_reverses_upside_down_vertical_meter():
    # Red liter dials appear at the TOP (y=0..120), black m^3 dials at the BOTTOM
    img, dets = _make_synthetic_meter(num_black=5, num_red=3, vertical=True, red_first=True)
    sep = ColorUnitSeparator()
    res = sep.classify_and_orient(img, dets)

    # Should reverse order so black (m^3) comes first and red (liters) comes last
    assert [d.digit for d in res] == ["8", "7", "6", "5", "4", "3", "2", "1"]
    assert [d.dial_color for d in res] == ["black"] * 5 + ["red"] * 3
    assert [d.is_decimal for d in res] == [False] * 5 + [True] * 3


def test_color_separation_grayscale_8_digit_fallback():
    img, dets = _make_synthetic_meter(num_black=5, num_red=3, grayscale=True)
    sep = ColorUnitSeparator()
    res = sep.classify_and_orient(img, dets)

    assert [d.is_decimal for d in res] == [False] * 5 + [True] * 3
