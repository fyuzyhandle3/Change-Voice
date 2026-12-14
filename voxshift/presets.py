"""Параметры эффектов и готовые пресеты."""

DEFAULT_PARAMS = {
    "pitch": 0.0,          # полутоны, -12..+12
    "robot": 0.0, "robot_freq": 60.0,
    "vibrato": 0.0, "vibrato_rate": 5.0,
    "chorus": 0.0,
    "distortion": 0.0,
    "bitcrush": 0.0,
    "radio": 0.0,
    "bass": 0.0, "treble": 0.0,  # дБ
    "echo": 0.0, "echo_time": 280.0, "echo_fb": 0.35,
    "reverb": 0.0, "reverb_size": 0.5,
}

# Эти параметры не входят в пресеты — они в настройках
GLOBAL_PARAMS = {"gate_db": -80.0}

PRESETS = [
    ("Обычный", "🙂", "Без эффектов", {}),
    ("Бурундук", "🐿️", "Писклявый мультяшный", {"pitch": 9, "treble": 3}),
    ("Девушка", "👧", "Выше и мягче", {"pitch": 5, "chorus": 0.15, "bass": -4, "treble": 2}),
    ("Ребёнок", "👶", "Тонкий детский голос", {"pitch": 7, "bass": -6}),
    ("Гигант", "🗿", "Очень низкий и мощный", {"pitch": -7, "bass": 5, "reverb": 0.25, "reverb_size": 0.7}),
    ("Демон", "😈", "Низкий, злой, с хрипом", {"pitch": -10, "distortion": 0.25, "bass": 6, "reverb": 0.35,
                                                "reverb_size": 0.8, "chorus": 0.3}),
    ("Мужчина", "🧔", "Ниже и плотнее", {"pitch": -4, "bass": 3}),
    ("Робот", "🤖", "Металлический голос", {"robot": 0.85, "robot_freq": 55, "chorus": 0.2, "radio": 0.15}),
    ("Пришелец", "👽", "Плавающий инопланетный", {"pitch": 3, "vibrato": 0.6, "vibrato_rate": 7, "robot": 0.35,
                                                   "robot_freq": 220, "reverb": 0.2}),
    ("Рация", "📻", "Военная радиосвязь", {"radio": 1.0, "distortion": 0.15}),
    ("Телефон", "☎️", "Старая телефонная линия", {"radio": 0.85, "bitcrush": 0.25}),
    ("8-бит", "👾", "Ретро-игра", {"bitcrush": 0.75, "pitch": 2}),
    ("Пещера", "🕳️", "Огромное эхо", {"echo": 0.45, "echo_time": 380, "echo_fb": 0.45, "reverb": 0.6,
                                        "reverb_size": 0.95}),
    ("Призрак", "👻", "Холодный потусторонний", {"pitch": -2, "chorus": 0.7, "reverb": 0.7, "reverb_size": 0.9,
                                                  "vibrato": 0.25, "vibrato_rate": 2}),
    ("Пьяный", "🥴", "Голос плывёт", {"vibrato": 0.9, "vibrato_rate": 1.5, "pitch": -1}),
    ("Стадион", "🏟️", "Как диктор на арене", {"echo": 0.3, "echo_time": 450, "echo_fb": 0.3, "reverb": 0.4,
                                               "reverb_size": 0.85, "bass": 2}),
    ("Эльф", "🧝", "Звонкий сказочный", {"pitch": 6, "chorus": 0.35, "reverb": 0.2, "reverb_size": 0.6}),
    ("Злодей", "🦹", "Мультяшный злодей", {"pitch": -3, "distortion": 0.15, "bass": 3, "reverb": 0.3,
                                            "reverb_size": 0.7}),
    ("Мегафон", "📢", "Кричит в рупор", {"radio": 0.8, "distortion": 0.45, "treble": 3}),
    ("Под водой", "🌊", "Глухо и булькает", {"treble": -12, "bass": 4, "vibrato": 0.45, "vibrato_rate": 3,
                                             "chorus": 0.5}),
    ("Космонавт", "👨‍🚀", "Связь с орбиты", {"radio": 0.6, "bitcrush": 0.12, "reverb": 0.2, "reverb_size": 0.4}),
]


def preset_params(values):
    return {**DEFAULT_PARAMS, **values}
