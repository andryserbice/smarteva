"""Use Eva's pinned outfit or choose clothes from the local clock and cached weather."""
from datetime import datetime
from difflib import SequenceMatcher
import json
import math
import os
from pathlib import Path
import re
import tempfile
import threading


NAMES = {
    "uniform": "капитанский мундир",
    "flannel": "сливовая фланелевая пижама с месяцами и звёздами",
    "summer": "голубая летняя пижама с лимонами и шортами",
    "knit": "бирюзовый вязаный свитер с луной и тёмные брюки",
    "linen": "светлая льняная сорочка и бежевая плиссированная мини-юбка",
}
DEFAULT = {"warm": 20, "night": "22:00", "day": "07:00", "outfit": "auto"}
_LEGACY_KEYS = DEFAULT.keys() - {"outfit"}
_TIME = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
_READ = object()


# Match complete utterances from the user. A partial match must never pin an outfit.
_DRESS = r"(?:пере)?(?:оденься|одевайся)"
_ASK = r"(?:ты )?можешь (?:ты )?"
_DRESS_REQUEST = rf"(?:{_DRESS}(?: ка)?|{_ASK}(?:пере)?одеться)"
_PICK = r"(?:выбирай|выбери|подбирай|подбери)(?: себе)?"
_ITEM = r"(?:одежду|наряд|наряды|образ|образы|что (?:на|о)деть|во что одеться)"
_SELF = (r"(?:сама|как (?:сама )?хочешь|как тебе (?:нравится|хочется|удобно|угодно)|"
         r"как считаешь нужным|по (?:своему вкусу|погоде(?: и времени суток)?)|"
         r"на свой вкус|на свое усмотрение)")
_AUTO = re.compile(
    rf"{_DRESS_REQUEST} {_SELF}|"
    rf"(?:сама {_PICK} {_ITEM}|{_PICK} сама {_ITEM}|{_PICK} {_ITEM} {_SELF})|"
    r"(?:верни|включи) (?:автоматический (?:выбор|подбор) (?:одежды|наряда|нарядов)|"
    r"автоматическую смену (?:одежды|наряда|нарядов)|автоматическое переодевание)|"
    r"вернись к автоматическому (?:выбору|подбору) (?:одежды|наряда|нарядов)")
_CHANGE = re.compile(
    rf"(?:{_DRESS_REQUEST}(?: во?)?|"
    rf"(?:(?:надень|одень|надевай|одевай)(?: ка)?|{_ASK}(?:надеть|одеть))(?: на себя)?|"
    r"(?:смени|поменяй) (?:одежду|наряд|образ) на) "
    r"(?:(?:свой|свою) )?(.+)")
_PAJAMAS = r"пижамк?у"
_SHIRT = r"(?:(?:льняную|белую|светлую) )?(?:сорочку|рубашку)"
_SKIRT = r"(?:(?:бежевую|плиссированную) )?(?:мини ?)?юбку"
_LOOKS = {
    "uniform": (r"(?:(?:капитанский|светлый|белый) )?(?:мундир|китель)|"
                r"(?:капитанскую )?форму|(?:мундир|китель|форму) капитана"),
    "knit": (r"(?:(?:теплый|бирюзовый) )?(?:вязанн?ый )?свитер(?:ок)?(?: с луной)?"
             r"(?: с (?:темными )?брюками| и (?:темные )?брюки)?|брюки со свитером"),
    "linen": (rf"{_SHIRT}(?: с (?:(?:бежевой|плиссированной) )?(?:мини ?)?юбкой| и {_SKIRT})?|"
              rf"{_SKIRT}(?: с (?:рубашкой|сорочкой)| и {_SHIRT})?"),
    "flannel": (rf"(?:теплую|зимнюю|фланелевую|сливовую) {_PAJAMAS}|"
                rf"{_PAJAMAS} (?:теплую|зимнюю|фланелевую|потеплее|со звездами|с луной)"),
    "summer": (rf"(?:летнюю|легкую|голубую) {_PAJAMAS}|"
               rf"{_PAJAMAS} (?:летнюю|легкую|полегче|с лимонами|с шортами)"),
    "pajamas": _PAJAMAS,
}


def intent(text):
    """Return a single explicit wardrobe request, or None for ordinary conversation."""
    if not isinstance(text, str) or not 1 <= len(text) <= 256:
        return None
    phrase = text.lower().replace("ё", "е").replace("\u0301", "").strip()
    # Keep quotes, negations, other words and internal sentence boundaries intact.
    phrase = re.sub(r"^(?:(?:привет|эй|внимание)[, ]+)?(?:ева|евочка)[,.!?:…—–\s]+", "", phrase)
    phrase = re.sub(r"(?<=\w)[‐‑-](?=\w)", " ", phrase.rstrip(".!?…"))
    phrase = re.sub(r"\b(?:пожалуйста|ева|евочка)\b", " ", phrase)
    phrase = " ".join(phrase.replace(",", " ").split())
    phrase = re.sub(r"^(?:а |ну )?(?:давай )?", "", phrase)
    if _AUTO.fullmatch(phrase):
        return "auto"
    match = _CHANGE.fullmatch(phrase)
    if match:
        for code, pattern in _LOOKS.items():
            if re.fullmatch(pattern, match[1]):
                return code
    return None


def spoken(text):
    """Repair known Russian ASR splits only when the entire result is a wardrobe command."""
    if not isinstance(text, str) or len(text) > 256 or intent(text):
        return text
    phrase = " ".join(text.lower().split())
    # Never strip negations, quoted text or unrelated surrounding words.
    if re.search(r"\b(?:не|нет|ни|никогда|отмена)\b", phrase):
        return text
    phrase = re.sub(r"^ява\b", "ева", phrase)
    phrase = re.sub(r"\b(?:пере|при)оденцев *(?=летнюю|теплую|тёплую|капитанский|свитер|сорочку)", "переоденься в ", phrase)
    phrase = re.sub(r"\b(?:пере|при) ?оден ?с[яа]\b", "переоденься", phrase)
    phrase = re.sub(r"\b[ао] ?д[еи]вайся\b", "одевайся", phrase)
    phrase = re.sub(r"\bпереодеться (?=в )", "переоденься ", phrase)
    phrase = re.sub(r"\b(?:одинцы|один це) (?=как )", "оденься ", phrase)
    phrase = re.sub(r"\bвыбирая (?=одежду сама\b)", "выбирай ", phrase)
    phrase = re.sub(r"\bна ден(?=сорочку\b)", "надень ", phrase)
    phrase = re.sub(r"\b(?:на ?ден|на день|на оден)\b", "надень", phrase)
    phrase = re.sub(r"\bменее юбку\b", "мини-юбку", phrase)
    phrase = re.sub(r"\b(?:мунде|мундер)\b", "мундир", phrase)
    return phrase.capitalize() if intent(phrase) else text


# An optional second reading can resolve a garbled verb, never choose a different look.
# Keep negations and conversational words in Vosk's grammar so they are not discarded.
GRAMMAR = (
    "ева привет пожалуйста давай можешь ты как надень надеть одень одеть надевай одевай "
    "переоденься переодеться оденься одевайся переодевайся в свой свою",
    "одевайся как тебе нравится хочется хочешь сама выбирай одежду на свой вкус по погоде",
    "капитанский мундир капитанскую форму китель капитана",
    "свитер тёплый и брюки юбку мини сорочку рубашку с",
    "пижаму летнюю тёплую лёгкую",
    "не ни нет отмена не надо не переодевайся не надевай не одевайся не хочу я он мне "
    "почему ему нравится сказать как если когда может или",
    "[unk]",
)


def speech_hint(text):
    """Allow a second reading only for a complete phrase with a garbled imperative."""
    if not isinstance(text, str) or not 1 <= len(text) <= 120 or "?" in text:
        return None
    phrase = " ".join(re.sub(r"[,‐‑-]", " ", text.lower().replace("ё", "е")).split())
    if re.search(r"\b(?:не|нет|ни|никогда|отмена)\b", phrase):
        return None
    # Whisper sometimes splits the name and the verb into syllables.
    phrase = re.sub(r"^я в[ао]м? (?=на ?д[ие]н)", "ева ", phrase)
    # Ambiguous forms such as «на один» are never sufficient without acoustic confirmation.
    phrase = re.sub(r"^(?:ева|ява) надену ", "надень ", phrase)
    phrase = re.sub(r"^(?:ева|ява) ", "", phrase)
    phrase = re.sub(r"^на ?(?:один|[дт][еи]н[ьъ]?|оден) *", "надень ", phrase)
    phrase = re.sub(r"^п[еир]\w{1,5}ден\w{1,4} в ", "переоденься в ", phrase)
    phrase = re.sub(r"^о[дт]\w{2,5}ся как ", "одевайся как ", phrase)
    phrase = re.sub(r"\bсви[дт][еи]тер\b", "свитер", phrase)
    phrase = re.sub(r"\bимени юбку\b", "и мини-юбку", phrase)
    phrase = re.sub(r"\bмини ?й[оу]{1,2}бку\b", "мини-юбку", phrase)
    # A missing ending or word break must not confuse summer and winter variants.
    phrase = re.sub(r"\bлет ?н[еуюи]{1,3} *(?=п[ие]жам)", "летнюю ", phrase)
    phrase = re.sub(r"\bп[ие]жам[уа]?\b", "пижаму", phrase)
    return intent(phrase)


def confirm_speech(text, hint, alternate):
    """Require the same target, a complete request and close wording in both readings."""
    if not hint or not alternate:
        return text
    alternate = re.sub(r"\b(сорочку|рубашку) (?=(?:мини )?юбку\b)", r"\1 и ", alternate)
    phrase = spoken(alternate)
    if intent(phrase) != hint:
        return text

    def letters(s):
        return re.sub("[^а-я]", "", s.lower().replace("ё", "е").replace("ь", ""))

    if SequenceMatcher(None, letters(text), letters(phrase)).ratio() < .78:
        return text
    return phrase.capitalize()


def _validate(settings):
    if not isinstance(settings, dict) or settings.keys() != DEFAULT.keys():
        raise ValueError("Нужны температура, обе границы расписания и режим выбора наряда.")
    outfit = settings["outfit"]
    if not isinstance(outfit, str) or (outfit != "auto" and outfit not in NAMES):
        raise ValueError("Выбери один из нарядов или автоматический режим.")
    if type(settings["warm"]) is not int or not -20 <= settings["warm"] <= 45:
        raise ValueError("Температура должна быть целым числом от −20 до +45.")
    if (any(not isinstance(settings[k], str) or not _TIME.fullmatch(settings[k])
            for k in ("night", "day")) or settings["night"] == settings["day"]):
        raise ValueError("Укажи два разных времени в формате ЧЧ:ММ.")
    return settings.copy()


def _legacy(settings):
    return isinstance(settings, dict) and settings.keys() == _LEGACY_KEYS


class Store:
    """Shared by the deck and player. Only publish a change after the file is replaced."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.cached = None

    def _load(self):
        try:
            with self.path.open("rb") as stream:
                raw = stream.read(1025)
            if len(raw) <= 1024:
                settings = json.loads(raw)
                if _legacy(settings):
                    settings["outfit"] = "auto"
                return _validate(settings)
        except (OSError, ValueError, RecursionError):
            pass
        return DEFAULT.copy()

    def _save(self, settings):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                          prefix=".wardrobe-", suffix=".tmp", delete=False)
        try:
            with tmp:
                json.dump(settings, tmp)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp.name, self.path)
        except BaseException:
            Path(tmp.name).unlink(missing_ok=True)
            raise

    def snapshot(self, settings=_READ):
        with self.lock:
            if settings is not _READ:
                # An older tab editing just the schedule must not clear a newer pin.
                if _legacy(settings):
                    current = self.cached if self.cached is not None else self._load()
                    settings = dict(settings, outfit=current["outfit"])
                candidate = _validate(settings)
                self._save(candidate)
                self.cached = candidate
            elif self.cached is None:
                self.cached = self._load()
            return self.cached.copy()


_store = Store(Path.home() / ".local/share/eva/wardrobe.json")


def casual(sources, now=None):
    return _choose(sources, _store.snapshot(), now)


def override():
    return _store.snapshot()["outfit"]


def control(sources, settings=_READ):
    # The returned outfit must match this request even if another writer races it.
    current = _store.snapshot(settings)
    return {"settings": current, "casual": _choose(sources, current), "override": current["outfit"]}


def _warm(sources, settings):
    """Sources.poll already checks the age of the cached weather without fetching it."""
    weather = sources.poll().get("weather") if sources is not None else None
    temperature = None
    if isinstance(weather, dict) and weather.get("stale") is False and not weather.get("pending"):
        temperature = weather.get("temperature_c")
    return (type(temperature) in (int, float) and math.isfinite(temperature)
            and temperature >= settings["warm"])


def pajamas(sources, settings):
    """Choose sleepwear even when an outfit is pinned or the clock says daytime."""
    return "summer" if _warm(sources, settings) else "flannel"


def _choose(sources, settings, now=None):
    if settings["outfit"] != "auto":
        return settings["outfit"]
    clock = (now or datetime.now()).strftime("%H:%M")
    night, day = settings["night"], settings["day"]
    asleep = night <= clock < day if night < day else clock >= night or clock < day
    if asleep:
        return pajamas(sources, settings)
    return "linen" if _warm(sources, settings) else "knit"
