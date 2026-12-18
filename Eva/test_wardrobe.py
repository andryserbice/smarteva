"""Synthetic local clock, cached weather and temporary settings, no external services."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import wardrobe


class IntentTest(unittest.TestCase):
    def test_explicit_requests_with_address_punctuation_and_word_variants(self):
        requests = {
            "uniform": (
                "Ева, переоденься пожалуйста в капитанский мундир", "надень форму",
                "можешь переодеться в мундир?", "Ева! Надень-ка, пожалуйста, китель.",
                "одень свою капитанскую форму", "А Ева, ты можешь надеть форму капитана?",
                "Эй, Ева — надевай мундир!",
                "смени наряд на мундир", "оденься в форму", "Наде́нь мундир, Ева!",
            ),
            "knit": (
                "оденься в свитер", "Ева, ну давай переодевайся в свитер с брюками.",
                "переоденься в бирюзовый вязаный свитер с луной и тёмные брюки",
                "одень свитерок", "Надень тёплый свитер", "можешь надеть на себя свитер?",
                "надень брюки со свитером", "переоденься в свитер с тёмными брюками",
            ),
            "linen": (
                "переоденься в рубашку с мини-юбкой", "надень льняную сорочку",
                "переоденься в юбку с рубашкой", "одень миниюбку", "Надень мини‑юбку.",
                "надень светлую сорочку и мини юбку", "а надень-ка юбку и рубашку",
                "Евочка, поменяй образ на белую рубашку с миниюбкой, пожалуйста!",
            ),
            "flannel": (
                "ЕВА, НАДЕНЬ ТЁПЛУЮ ПИЖАМУ!", "оденься в фланелевую пижаму",
                "давай надень зимнюю пижамку", "надень пижаму потеплее",
                "евочка, переоденься в теплую пижаму", "оденься в пижаму со звёздами",
            ),
            "summer": (
                "а надень-ка летнюю пижаму", "одевайся в лёгкую пижаму",
                "Пожалуйста, Ева, одень летнюю пижамку", "надень пижаму с шортами",
                "переоденься в пижаму с лимонами", "надевай пижаму полегче",
            ),
            "pajamas": (
                "надень пижаму", "Ева! Переоденься в пижамку, пожалуйста.",
                "Ева, можешь одеться в свою пижаму?", "переоденься в пижаму",
            ),
            "auto": (
                "одевайся как тебе нравится", "оденься, как хочешь", "выбирай одежду сама",
                "верни автоматический выбор одежды", "сама выбирай наряд",
                "выбирай сама, что надеть", "переодевайся сама", "оденься по погоде",
                "Ева, выбирай одежду по погоде и времени суток", "подбери наряд на свой вкус",
                "вернись к автоматическому выбору наряда", "включи автоматическую смену одежды",
            ),
        }
        with patch.object(wardrobe._store, "snapshot", side_effect=AssertionError("unexpected settings I/O")):
            for expected, phrases in requests.items():
                for phrase in phrases:
                    with self.subTest(phrase=phrase):
                        self.assertEqual(wardrobe.intent(phrase), expected)

    def test_description_negation_condition_quotation_and_ambiguity_do_not_trigger_actions(self):
        for phrase in (
            None, 1, [], {}, "", "  ", "мундир", "сорочка", "пижама", "Ева, форма!",
            "Ева, тебе нравится мундир?", "ты в мундире?", "Ева, ты в форме?",
            "ты переоделась в форму?", "что выбрать, мундир или форму?", "что ты можешь надеть?",
            "А ты хочешь надеть форму?", "когда ты наденешь свитер?", "На ней белая рубашка",
            "Ева, не надевай мундир", "Ева, пожалуйста, не переоденься в свитер",
            "Не надо, Ева, надень форму", "не могла бы ты надеть пижаму?", "не выбирай одежду сама",
            "если холодно, надень свитер", "надень свитер, если хочешь", "могла бы надеть мундир",
            "когда стемнеет, надень пижаму", "переоденься в форму через час",
            "«надень форму»", '"надень свитер"', "Ева, „переоденься в пижаму“!",
            "— Надень форму!", "реплика из фильма: надень мундир", "Субтитры: Ева, надень форму",
            "Он говорит, надень форму", "Ева, повтори за мной: надень свитер",
            "почему в фильме сказали «надень форму»?", "переведи 'надень пижаму'",
            "Ева, надень платье", "надень военную форму", "надень брюки", "надень шорты",
            "надень пижаму с котятами", "переоденься во что-нибудь летнее",
            "Ева, выбери сама", "включи автоматический режим", "верни автоматический выбор", "на день форму",
            "оденься", "Ева, смени наряд", "надень теплую летнюю пижаму",
            "надень свитер и юбку", "надень форму или свитер", "надень мундир, нет, свитер",
            "переоденься в свитер. Оденься как хочешь", "надень пижаму и выключи свет",
            "надень форму, надень свитер", "Ева! Надень свитер! Ева, переоденься в пижаму!",
            "надень свитер\nверни автоматический выбор одежды", "не" + " " * 256 + "надень свитер",
        ):
            with self.subTest(phrase=phrase):
                self.assertIsNone(wardrobe.intent(phrase))


class WardrobeTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "wardrobe.json"
        self.store = wardrobe.Store(self.path)
        self.enterContext(patch.object(wardrobe, "_store", self.store))
        self.sources = Mock(spec=["poll"])
        self.sources.poll.return_value = {"weather": {"stale":False, "temperature_c":20}}

    def test_pajamas_ignores_pinned_outfit_and_clock_but_respects_custom_threshold(self):
        settings = dict(wardrobe.DEFAULT, warm=25, outfit="uniform")
        self.store.snapshot(settings)
        with patch.object(wardrobe, "datetime") as clock:
            for value, stale, expected in ((24.9, False, "flannel"), (25, False, "summer"),
                                            (26, True, "flannel"), (None, False, "flannel")):
                self.sources.poll.return_value = {"weather": {"stale": stale, "temperature_c": value}}
                self.assertEqual(wardrobe.pajamas(self.sources, settings), expected)
            self.assertEqual(wardrobe.pajamas(None, settings), "flannel")
            clock.now.assert_not_called()
        self.assertEqual(self.store.snapshot(), settings)

    def test_pins_persist_and_skip_weather_until_automatic_mode_resumes(self):
        for outfit in ("knit", "linen", "flannel", "summer", "uniform"):
            with self.subTest(outfit=outfit):
                settings = dict(wardrobe.DEFAULT, outfit=outfit)
                self.assertEqual(wardrobe.control(self.sources, settings),
                                 {"settings": settings, "casual": outfit, "override": outfit})
                self.assertEqual(wardrobe.override(), outfit)
                self.assertEqual(wardrobe.Store(self.path).snapshot(), settings)
                self.assertEqual(wardrobe.casual(None, datetime(2026, 8, 1, 23)), outfit)
                self.assertEqual(wardrobe.casual(self.sources, datetime(2026, 8, 1, 12)), outfit)
        self.sources.poll.assert_not_called()
        wardrobe.control(None, wardrobe.DEFAULT)
        self.assertEqual(wardrobe.override(), "auto")
        self.assertEqual(wardrobe.casual(self.sources, datetime(2026, 8, 1, 12)), "linen")
        self.assertEqual(wardrobe.casual(None, datetime(2026, 8, 1, 23)), "flannel")

    def test_legacy_read_and_schedule_update_do_not_relax_import_validation(self):
        old = dict(warm=17, night="21:19", day="08:12")
        with self.assertRaises(ValueError):
            wardrobe._validate(old)
        self.path.write_text(json.dumps(old))
        self.assertEqual(self.store.snapshot(), dict(old, outfit="auto"))
        self.assertEqual(json.loads(self.path.read_text()), old)
        self.store.snapshot(dict(old, outfit="summer"))
        # A legacy edit can be the first request after a server restart.
        with patch.object(wardrobe, "_store", wardrobe.Store(self.path)):
            for warm in (18, 19):
                edit = dict(old, warm=warm)
                expected = dict(edit, outfit="summer")
                self.assertEqual(wardrobe.control(None, edit),
                                 {"settings": expected, "casual": "summer", "override": "summer"})
                self.assertNotIn("outfit", edit)
                self.assertEqual(json.loads(self.path.read_text()), expected)

    def test_schedule_including_day_sleep_and_exact_minutes(self):
        for night, day, checks in (
            ("23:39", "05:12", (("23:38:59", "knit"), ("23:39", "flannel"), ("00:00", "flannel"),
                                ("05:11:59", "flannel"), ("05:12", "knit"))),
            ("08:25", "15:46", (("08:24:59", "knit"), ("08:25", "flannel"), ("15:45:59", "flannel"),
                                ("15:46", "knit"), ("23:59", "knit"))),
            ("00:00", "00:01", (("23:59:59", "knit"), ("00:00", "flannel"), ("00:01", "knit"))),
            ("23:59", "00:00", (("23:59:59", "flannel"), ("00:00", "knit"))),
        ):
            wardrobe.control(None, {"warm":21, "night":night, "day":day})
            for at, expected in checks:
                with self.subTest(night=night, day=day, at=at):
                    now = datetime.fromisoformat("2026-07-01T" + at)
                    self.assertEqual(wardrobe.casual(self.sources, now), expected)

    def test_threshold_limits_and_stale_weather_even_on_lowest_setting(self):
        for warm in (-20, 0, 45):
            settings = dict(wardrobe.DEFAULT, warm=warm)
            wardrobe.control(None, settings)
            now = datetime(2026, 8, 1, 12)
            weather = self.sources.poll.return_value["weather"]
            weather.update(temperature_c=warm - .01, stale=False)
            self.assertEqual(wardrobe.casual(self.sources, now), "knit")
            weather["temperature_c"] = warm
            self.assertEqual(wardrobe.casual(self.sources, now), "linen")
            weather["stale"] = True
            self.assertEqual(wardrobe.casual(self.sources, now), "knit")

    def test_read_once_on_start_then_update_memory_and_persist(self):
        with patch.object(self.store, "_load", wraps=self.store._load) as load:
            for _ in range(10):
                wardrobe.casual(None)
            self.assertFalse(self.path.exists())
            request = dict(warm=35, night="23:15", day="06:45")
            expected = dict(request, outfit="auto")
            result = wardrobe.control(self.sources, request)
            result["settings"]["warm"] = 0
            request["night"] = "04:12"
            self.assertEqual(wardrobe.control(None)["settings"], expected)
            load.assert_called_once_with()
        self.assertEqual(json.loads(self.path.read_text()), expected)
        self.assertEqual(wardrobe.Store(self.path).snapshot(), expected)

    def test_corrupted_settings_fall_back_without_overwriting_file(self):
        for content in (b"{", b"[]", b"null", b"\xff", b"0" * 2048,
                        b'{"warm":true,"night":"21:05","day":"04:00"}',
                        b'{"warm":15,"night":"21:05","day":"21:05"}',
                        b'{"warm":15,"night":"21:05","day":"06:00","outfit":[]}'):
            with self.subTest(content=content[:60]):
                self.path.write_bytes(content)
                self.assertEqual(wardrobe.Store(self.path).snapshot(), wardrobe.DEFAULT)
                self.assertEqual(self.path.read_bytes(), content)
        good = dict(wardrobe.DEFAULT, warm=30)
        self.store.snapshot(good)
        self.assertEqual(wardrobe.Store(self.path).snapshot(), good)

    def test_concurrent_writes_return_matching_outfits_and_persist_one_whole_record(self):
        cold = dict(warm=45, night="10:00", day="14:00", outfit="auto")
        warm = dict(warm=-20, night="22:00", day="07:00", outfit="auto")
        pinned = dict(cold, outfit="summer")
        def update(settings):
            return wardrobe.control(self.sources, settings)
        with patch.object(wardrobe, "datetime") as clock, ThreadPoolExecutor(max_workers=4) as pool:
            clock.now.return_value = datetime(2026, 7, 1, 12)
            choices = [cold, warm, pinned] * 5
            for sent, reply in zip(choices, pool.map(update, choices)):
                expected = "summer" if sent == pinned else "flannel" if sent == cold else "linen"
                self.assertEqual(reply, {"settings": sent, "casual":expected, "override": sent["outfit"]})
        self.assertIn(self.store.snapshot(), choices)
        self.assertEqual(wardrobe.Store(self.path).snapshot(), self.store.snapshot())
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_exact_temperature_and_clock_boundaries(self):
        for at, cool, warm in (("00:00", "flannel", "summer"),
                               ("06:59:59", "flannel", "summer"),
                               ("07:00", "knit", "linen"),
                               ("21:59:59", "knit", "linen"),
                               ("22:00", "flannel", "summer"),
                               ("23:59", "flannel", "summer")):
            now = datetime.fromisoformat("2026-07-01T" + at + "+03:00")
            for value, expected in ((19.99, cool), (20, warm), (24.5, warm)):
                with self.subTest(at=at, value=value):
                    self.sources.poll.return_value = {"weather": {"stale":False, "temperature_c":value}}
                    code = wardrobe.casual(self.sources, now)
                    self.assertEqual(code, expected)
                    self.assertTrue(wardrobe.NAMES[code])

    def test_unavailable_stale_or_invalid_weather_always_uses_cool_outfit(self):
        for hour, expected in ((12, "knit"), (2, "flannel")):
            now = datetime(2026, 8, 1, hour)
            self.assertEqual(wardrobe.casual(None, now), expected)
            for weather in (None, {}, {"stale":True, "temperature_c":27},
                            {"pending":True, "stale":False, "temperature_c":28},
                            {"stale":False, "items":[{"value":"+32°C"}]},
                            *({"stale":False, "temperature_c":bad}
                              for bad in (None, "25", True, float("inf"), float("nan")))):
                with self.subTest(hour=hour, weather=weather):
                    self.sources.poll.return_value = {"weather": weather}
                    self.assertEqual(wardrobe.casual(self.sources, now), expected)

    def test_default_uses_local_clock_and_only_reads_cached_sources(self):
        self.sources.poll.return_value = {"weather": {"stale":False, "temperature_c":22}}
        with patch.object(wardrobe, "datetime") as clock:
            clock.now.return_value = datetime(2026, 7, 1, 23)
            self.assertEqual(wardrobe.casual(self.sources), "summer")
            clock.now.assert_called_once_with()
        self.sources.poll.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
