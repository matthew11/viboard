"""Onboard Droid style: fixed dark blue palette, no parameters."""

from .base import StyleSpec
from .colors import modifier_tokens, rgba


def normalize_params(raw):
    return dict(raw) if isinstance(raw, dict) else {}


def resolve_tokens(params, opacity=0.90):
    opacity = max(0.0, min(1.0, float(opacity)))
    lock_key_border = f"1px solid {rgba((12, 20, 32), opacity, 1.0)}"
    lock_key_background = rgba((48, 58, 76), opacity, 1.0)
    lock_key_image = (
        "linear-gradient(to bottom, "
        f"{rgba((75, 86, 109), opacity, 1.0)}, "
        f"{rgba((42, 51, 69), opacity, 1.0)})"
    )
    lock_key_color = rgba((244, 247, 251), opacity, 1.0)
    header_separator_subtle = rgba((239, 243, 250), opacity, 0.32)
    header_separator_strong = rgba((239, 243, 250), opacity, 0.68)
    header_separator_accent = "#00CACB"
    header_text = rgba((239, 243, 250), opacity, 1.0)
    menu_background = rgba((31, 39, 53), opacity, 1.0)
    menu_text = header_text
    menu_border = rgba((13, 21, 33), opacity, 1.0)
    menu_hover_background = rgba((49, 59, 79), opacity, 1.0)
    menu_hover_border = "#00CACB"
    menu_hover_text = header_text
    menu_separator = rgba((255, 255, 255), opacity, 0.12)

    tokens = {
        "c_0_0_0_a18": rgba((0, 0, 0), opacity, 0.18),
        "c_0_0_0_a25": rgba((0, 0, 0), opacity, 0.25),
        "c_0_0_0_a45": rgba((0, 0, 0), opacity, 0.45),
        "c_110_126_151": rgba((110, 126, 151), opacity, 1.0),
        "c_115_130_154": rgba((115, 130, 154), opacity, 1.0),
        "c_12_20_32": rgba((12, 20, 32), opacity, 1.0),
        "c_138_163_200": rgba((138, 163, 200), opacity, 1.0),
        "c_13_21_33": rgba((13, 21, 33), opacity, 1.0),
        "c_141_164_196": rgba((141, 164, 196), opacity, 1.0),
        "c_17_25_37": rgba((17, 25, 37), opacity, 1.0),
        "c_18_24_33": rgba((18, 24, 33), opacity, 1.0),
        "c_216_223_234": rgba((216, 223, 234), opacity, 1.0),
        "c_239_243_250": rgba((239, 243, 250), opacity, 1.0),
        "c_239_243_250_a28": rgba((239, 243, 250), opacity, 0.28),
        "c_239_243_250_a35": rgba((239, 243, 250), opacity, 0.35),
        "c_239_243_250_a65": rgba((239, 243, 250), opacity, 0.65),
        "c_239_243_250_a72": rgba((239, 243, 250), opacity, 0.72),
        "c_244_247_251": rgba((244, 247, 251), opacity, 1.0),
        "c_255_255_255_a06": rgba((255, 255, 255), opacity, 0.06),
        "c_255_255_255_a08": rgba((255, 255, 255), opacity, 0.08),
        "c_255_255_255_a09": rgba((255, 255, 255), opacity, 0.09),
        "c_28_35_46": rgba((28, 35, 46), opacity, 1.0),
        "c_31_39_53_a96": rgba((31, 39, 53), opacity, 0.96),
        "c_32_41_56": rgba((32, 41, 56), opacity, 1.0),
        "c_37_49_68": rgba((37, 49, 68), opacity, 1.0),
        "c_38_49_66": rgba((38, 49, 66), opacity, 1.0),
        "c_38_49_68": rgba((38, 49, 68), opacity, 1.0),
        "c_39_48_63": rgba((39, 48, 63), opacity, 1.0),
        "c_40_50_68": rgba((40, 50, 68), opacity, 1.0),
        "c_41_51_68": rgba((41, 51, 68), opacity, 1.0),
        "c_42_51_69": rgba((42, 51, 69), opacity, 1.0),
        "c_48_58_76": rgba((48, 58, 76), opacity, 1.0),
        "c_49_59_79": rgba((49, 59, 79), opacity, 1.0),
        "c_50_60_81": rgba((50, 60, 81), opacity, 1.0),
        "c_51_64_85": rgba((51, 64, 85), opacity, 1.0),
        "c_52_61_78_a96": rgba((52, 61, 78), opacity, 0.96),
        "c_59_73_96": rgba((59, 73, 96), opacity, 1.0),
        "c_69_80_101": rgba((69, 80, 101), opacity, 1.0),
        "c_70_81_106": rgba((70, 81, 106), opacity, 1.0),
        "c_75_86_109": rgba((75, 86, 109), opacity, 1.0),
        "c_75_87_112": rgba((75, 87, 112), opacity, 1.0),
        "c_7_11_18_a95": rgba((7, 11, 18), opacity, 0.95),
        "c_81_94_118": rgba((81, 94, 118), opacity, 1.0),
        "c_86_98_123": rgba((86, 98, 123), opacity, 1.0),
        "c_8_12_19_a9": rgba((8, 12, 19), opacity, 0.9),
        # Shared style tokens.
        "header_separator_subtle": header_separator_subtle,
        "header_separator_strong": header_separator_strong,
        "header_separator_accent": header_separator_accent,
        "header_text": header_text,
        "menu_background": menu_background,
        "menu_text": menu_text,
        "menu_border": menu_border,
        "menu_hover_background": menu_hover_background,
        "menu_hover_border": menu_hover_border,
        "menu_hover_text": menu_hover_text,
        "menu_separator": menu_separator,
        "lock_key_border": lock_key_border,
        "lock_key_background": lock_key_background,
        "lock_key_image": lock_key_image,
        "lock_key_color": lock_key_color,
        "lock_base_background": "transparent",
        "lock_base_border": "1px solid transparent",
        "popup_background": "rgb(20, 24, 32)",
        "popup_border": "1px solid rgba(255, 255, 255, 0.18)",
        "popup_cell_background": "rgb(48, 58, 76)",
        "popup_cell_border": "1px solid transparent",
        "popup_cell_text": "rgba(244, 247, 251, 1.0)",
        "popup_hover_background": "rgb(64, 76, 98)",
        "popup_current_border": "1px solid #00CACB",
        "popup_selected_background": "rgb(0, 202, 203)",
        "popup_selected_text": "rgb(20, 24, 32)",
    }
    tokens.update(modifier_tokens((48, 58, 76), (0, 202, 203)))
    return tokens


STYLE = StyleSpec(
    id="onboard",
    name="Onboard",
    description="Fixed dark blue Onboard Droid palette.",
    params_schema=(),
    normalize_params=normalize_params,
    resolve_tokens=resolve_tokens,
)
