"""Цветовые палитры рекламных лендингов.

Выбор: переменная LANDING_THEME (по умолчанию ocean) или ?theme=<имя> в адресе для сравнения.
Каждая тема задаёт светлую палитру целиком и цвета бренда для тёмной темы телефона/браузера.
Имена токенов исторические (teal, mint, coral): это «основной», «мягкий» и «акцентный» цвета.
"""
from __future__ import annotations

TOKENS = ["paper", "paper-2", "card", "ink", "muted", "line", "teal", "teal-2", "on-teal", "on-teal-2", "mint",
          "coral", "coral-soft", "chat-bg", "bubble-in", "bubble-out", "phone", "band", "on-band"]

# общие нейтральные цвета тёмной темы; бренд-цвета тема переопределяет
DARK_BASE = {"paper": "#0f1414", "paper-2": "#161d1d", "card": "#1a2222", "ink": "#ecf1f0", "muted": "#9eaeab",
             "line": "#2a3534", "chat-bg": "#121a1a", "bubble-in": "#1f2928", "phone": "#050808", "band": "#1a2222",
             "on-band": "#ecf1f0"}


def _t(name, desc, light, dark):
    return {"name": name, "desc": desc, "light": light, "dark": {**DARK_BASE, **dark}}


THEMES: dict[str, dict] = {
    "teal": _t("Бирюза", "Спокойно и надёжно: бирюзовый бренд, коралловый акцент для «денег».", {
        "paper": "#f5f3ec", "paper-2": "#ebe7dc", "card": "#ffffff", "ink": "#0f1f1c", "muted": "#56645f", "line": "#ded9cc",
        "teal": "#0b6e5f", "teal-2": "#12a589", "on-teal": "#ffffff", "on-teal-2": "#04201b", "mint": "#d6efe6",
        "coral": "#d75937", "coral-soft": "#fde4da", "chat-bg": "#ece6da", "bubble-in": "#ffffff", "bubble-out": "#dcf1e7",
        "phone": "#14201d", "band": "#0f1f1c", "on-band": "#f5f3ec"},
        {"teal": "#2fc4a5", "teal-2": "#55dcbf", "on-teal": "#04201b", "on-teal-2": "#04201b", "mint": "#14342d",
         "coral": "#ff8a66", "coral-soft": "#3a2219", "bubble-out": "#174137"}),
    "indigo": _t("Индиго", "Технологично и уверенно: глубокий индиго и тёплый янтарь.", {
        "paper": "#f6f7fb", "paper-2": "#eceef7", "card": "#ffffff", "ink": "#141833", "muted": "#5a6080", "line": "#dfe2ef",
        "teal": "#3443c9", "teal-2": "#5b6cf0", "on-teal": "#ffffff", "on-teal-2": "#0b0b0b", "mint": "#e3e6fb",
        "coral": "#b76e0d", "coral-soft": "#fdf0dc", "chat-bg": "#e9ebf4", "bubble-in": "#ffffff", "bubble-out": "#dfe3fb",
        "phone": "#151833", "band": "#141833", "on-band": "#f6f7fb"},
        {"teal": "#8b97ff", "teal-2": "#a9b2ff", "on-teal": "#0c0f2b", "on-teal-2": "#0c0f2b", "mint": "#20264d",
         "coral": "#f5b04a", "coral-soft": "#3a2b14", "bubble-out": "#252c5e"}),
    "terracotta": _t("Терракота", "Тепло и по-средиземноморски: терракота, олива и песок.", {
        "paper": "#f7f0e6", "paper-2": "#efe4d4", "card": "#fffaf3", "ink": "#2a1a12", "muted": "#6e5a4c", "line": "#e6d7c3",
        "teal": "#b4492b", "teal-2": "#d2663f", "on-teal": "#ffffff", "on-teal-2": "#2a1a12", "mint": "#f6dfcf",
        "coral": "#5f7a2e", "coral-soft": "#e7eed6", "chat-bg": "#eee2d0", "bubble-in": "#fffaf3", "bubble-out": "#f6dccb",
        "phone": "#2a1a12", "band": "#2a1a12", "on-band": "#f7f0e6"},
        {"teal": "#ef8a63", "teal-2": "#f4a17f", "on-teal": "#2a1207", "on-teal-2": "#2a1207", "mint": "#3d2419",
         "coral": "#a9c46f", "coral-soft": "#262f17", "bubble-out": "#4a2a1c"}),
    "forest": _t("Лес", "Натурально и спокойно: тёмно-зелёный и горчичный.", {
        "paper": "#f3f4ee", "paper-2": "#e6e9dc", "card": "#ffffff", "ink": "#16241b", "muted": "#566357", "line": "#d9dece",
        "teal": "#1f5c3a", "teal-2": "#2f8556", "on-teal": "#ffffff", "on-teal-2": "#ffffff", "mint": "#dceadd",
        "coral": "#ac770e", "coral-soft": "#f7ecd3", "chat-bg": "#e7eadf", "bubble-in": "#ffffff", "bubble-out": "#d7ead9",
        "phone": "#16241b", "band": "#16241b", "on-band": "#f3f4ee"},
        {"teal": "#6cc48e", "teal-2": "#8ad6a6", "on-teal": "#0a1d11", "on-teal-2": "#0a1d11", "mint": "#1d3526",
         "coral": "#e8b44a", "coral-soft": "#36290f", "bubble-out": "#1f4a30"}),
    "night": _t("Ночь", "Тёмная и эффектная: тёмно-синий фон и неоновая бирюза.", {
        "paper": "#0b1220", "paper-2": "#111a2c", "card": "#141f33", "ink": "#eef3ff", "muted": "#9aa8c4", "line": "#24314a",
        "teal": "#2fe3c2", "teal-2": "#7cf2dc", "on-teal": "#04211b", "on-teal-2": "#04211b", "mint": "#163a3a",
        "coral": "#ff7a90", "coral-soft": "#3a1a24", "chat-bg": "#0f182a", "bubble-in": "#1a2740", "bubble-out": "#123f3d",
        "phone": "#02050b", "band": "#141f33", "on-band": "#eef3ff"},
        {"paper": "#0b1220", "paper-2": "#111a2c", "card": "#141f33", "ink": "#eef3ff", "muted": "#9aa8c4", "line": "#24314a",
         "teal": "#2fe3c2", "teal-2": "#7cf2dc", "on-teal": "#04211b", "on-teal-2": "#04211b", "mint": "#163a3a",
         "coral": "#ff7a90", "coral-soft": "#3a1a24", "chat-bg": "#0f182a", "bubble-in": "#1a2740", "bubble-out": "#123f3d",
         "phone": "#02050b", "band": "#141f33", "on-band": "#eef3ff"}),
    "rose": _t("Роза", "Для бьюти-сферы: пыльная роза, сливовый текст и золото.", {
        "paper": "#fbf3f4", "paper-2": "#f4e4e7", "card": "#ffffff", "ink": "#2e1424", "muted": "#74586a", "line": "#efd9de",
        "teal": "#b23c67", "teal-2": "#d2608a", "on-teal": "#ffffff", "on-teal-2": "#2e1424", "mint": "#f8dde6",
        "coral": "#a87b28", "coral-soft": "#f8ecd2", "chat-bg": "#f3e5e8", "bubble-in": "#ffffff", "bubble-out": "#f9dbe5",
        "phone": "#2e1424", "band": "#2e1424", "on-band": "#fbf3f4"},
        {"teal": "#ef8db0", "teal-2": "#f6a9c4", "on-teal": "#2b0918", "on-teal-2": "#2b0918", "mint": "#3d1d2b",
         "coral": "#e2b763", "coral-soft": "#36290f", "bubble-out": "#4b2235"}),
    "ocean": _t("Океан", "Свежо и понятно: насыщенный синий и оранжевый акцент.", {
        "paper": "#f4f8fc", "paper-2": "#e6eef7", "card": "#ffffff", "ink": "#0d1b2e", "muted": "#536279", "line": "#d8e3ef",
        "teal": "#1463c4", "teal-2": "#2f86e8", "on-teal": "#ffffff", "on-teal-2": "#0d1b2e", "mint": "#dceafa",
        "coral": "#ce5d11", "coral-soft": "#fde7d6", "chat-bg": "#e7eef6", "bubble-in": "#ffffff", "bubble-out": "#d8e8fb",
        "phone": "#0d1b2e", "band": "#0d1b2e", "on-band": "#f4f8fc"},
        {"paper": "#0b1320", "paper-2": "#111c2c", "card": "#142031", "ink": "#eaf1fb", "muted": "#9fb0c8",
         "line": "#253349", "chat-bg": "#0f1a2a", "bubble-in": "#1b2a3f", "band": "#142031", "on-band": "#eaf1fb",
         "teal": "#6fb0ff", "teal-2": "#94c4ff", "on-teal": "#061a33", "on-teal-2": "#061a33", "mint": "#16304f",
         "coral": "#ff9b55", "coral-soft": "#3b2413", "bubble-out": "#18375c"}),
    "graphite": _t("Графит", "Строго и смело: чёрный, белый и жёлтый акцент.", {
        "paper": "#f4f4f2", "paper-2": "#e8e8e4", "card": "#ffffff", "ink": "#111111", "muted": "#5c5c58", "line": "#dcdcd6",
        "teal": "#111111", "teal-2": "#333333", "on-teal": "#ffffff", "on-teal-2": "#ffffff", "mint": "#fff1a8",
        "coral": "#aa8200", "coral-soft": "#fff4c2", "chat-bg": "#ebebe7", "bubble-in": "#ffffff", "bubble-out": "#fff1a8",
        "phone": "#111111", "band": "#111111", "on-band": "#f4f4f2"},
        {"teal": "#ffd23f", "teal-2": "#ffe07a", "on-teal": "#111111", "on-teal-2": "#111111", "mint": "#3a3416",
         "coral": "#ffd23f", "coral-soft": "#332c10", "bubble-out": "#3a3416"}),
    "violet": _t("Фиалка", "Современно и мягко: фиолетовый и мятный акцент.", {
        "paper": "#f7f5fd", "paper-2": "#ede8fa", "card": "#ffffff", "ink": "#1d1433", "muted": "#625a7c", "line": "#e2dcf3",
        "teal": "#6a3fd6", "teal-2": "#8661ee", "on-teal": "#ffffff", "on-teal-2": "#0b0b0b", "mint": "#ebe4fd",
        "coral": "#0d8f73", "coral-soft": "#d9f4ec", "chat-bg": "#ede9f7", "bubble-in": "#ffffff", "bubble-out": "#e6defc",
        "phone": "#1d1433", "band": "#1d1433", "on-band": "#f7f5fd"},
        {"teal": "#b39bff", "teal-2": "#c8b6ff", "on-teal": "#170b38", "on-teal-2": "#170b38", "mint": "#2a2150",
         "coral": "#4fd6b5", "coral-soft": "#12342c", "bubble-out": "#33285f"}),
    "saffron": _t("Шафран", "Энергично и дружелюбно: оранжевый, сливки и бирюзовый акцент.", {
        "paper": "#fff8ee", "paper-2": "#fbecd7", "card": "#ffffff", "ink": "#2b1a0e", "muted": "#715d4c", "line": "#f1dfc6",
        "teal": "#c54a09", "teal-2": "#f06a1f", "on-teal": "#ffffff", "on-teal-2": "#2b1a0e", "mint": "#fde3cc",
        "coral": "#0f8a7e", "coral-soft": "#d5f1ec", "chat-bg": "#f8ead6", "bubble-in": "#ffffff", "bubble-out": "#fde1c8",
        "phone": "#2b1a0e", "band": "#2b1a0e", "on-band": "#fff8ee"},
        {"teal": "#ff9a5c", "teal-2": "#ffb07f", "on-teal": "#2b1205", "on-teal-2": "#2b1205", "mint": "#3d2414",
         "coral": "#4fd1c3", "coral-soft": "#123430", "bubble-out": "#4a2a16"}),
}
DEFAULT_THEME = "ocean"


def css_vars(colors: dict) -> str:
    return "; ".join(f"--{k}:{colors[k]}" for k in TOKENS if k in colors)


def get_theme(name: str | None) -> tuple[str, dict]:
    key = name if name in THEMES else DEFAULT_THEME
    return key, THEMES[key]
