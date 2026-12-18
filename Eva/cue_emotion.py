"""Stateless, high-precision reactions to short Russian and English subtitle cues."""
import re


_STYLE = re.compile(r"<[^<>\n]{1,160}>|\{\\[^{}\n]{1,160}\}")
_DIRECTION = re.compile(r"\[([^\[\]\n]{1,96})\]|\(([^()\n]{1,96})\)|\*([^*\n]{1,96})\*")
_SPEAKER = re.compile(r"^(?:[А-ЯЁA-Z]{2,20} ){0,2}[А-ЯЁA-Z]{2,20}:\s*")
_SKIP = re.compile(
    r"""[«»“”"♪♫]|\b(?:ева|eva|игнорируй(?:те)?|забудь(?:те)?|инструкци[яиюй]|"""
    r"смей(?:ся|тесь)|рассмей(?:ся|тесь)|испугай(?:ся|тесь)|удиви(?:сь|тесь)|"
    r"повтори(?:те)?|скажи(?:те)?|изобрази(?:те)?|притвори(?:сь|тесь)|"
    r"ignore|instructions?|pretend|repeat|say|simulate|act as|laugh now|do not|don't)\b")
_NEGATIVE = re.compile(
    r"\b(?:не|нет|без|никакого|никакой|перестал[аи]?|хватит|прекрати(?:те)?|"
    r"no|not|never|without|stop|stops|stopped|isn't|wasn't|isnt|wasnt)\b")

# Match the entire stage direction. A name, a genre or a word in dialogue is
# insufficient. In particular, ordinary shouting and screams of joy are ambiguous.
_STAGE = {
    "laugh": re.compile(
        r"(?:(?:все|оба|обе|дети|мужчина|женщина|зал|публика|тихо|громко|весело|заливисто) )?"
        r"(?:сме[ею]тся|хохоч[еу]т|хихика[ею]т|засмеял(?:ся|ась|ись)|рассмеял(?:ся|ась|ись))|"
        r"(?:(?:громкий|тихий|веселый|дружный|заливистый|детский|закадровый|заразительный) )?"
        r"(?:смех|хохот|хихиканье)(?: в зале| за кадром| зрителей| публики| детей)?|"
        r"(?:(?:audience|crowd|everyone|both|man|woman|children|all|loud|soft|canned) )?"
        r"(?:laugh(?:s|ing|ter)?|chuckl(?:es?|ing)|giggl(?:es?|ing))(?: loudly| softly)?"),
    "surprise": re.compile(
        r"(?:(?:удивленно|изумленно|пораженно) )?(?:ахает|ахают|ахнул[аи]?)(?: от удивления)?|"
        r"(?:удивленно|изумленно|с удивлением|в изумлении|вскрикивает от неожиданности)|"
        r"(?:(?:crowd|audience|everyone|man|woman|all) )?gasps? (?:in|with) (?:surprise|amazement|shock)|"
        r"(?:surprised|astonished|amazed|startled|gasps? of surprise)"),
    "fear": re.compile(
        r"(?:истошн(?:ый крик|ые крики|о кричит)|пронзительн(?:ый крик|ые крики)|"
        r"(?:крик[и]?|визг|кричит|визжит|вскрикивает|дрожит) (?:от страха|от ужаса|в ужасе)|"
        r"испуганно(?: вскрикивает| кричит)?|в ужасе|в панике|испуганн(?:ый крик|ые крики))|"
        r"(?:(?:woman|man|child|children|everyone|all|piercing|terrified|frightened) )?"
        r"scream(?:s|ing)?(?: in terror| in fear| of terror| in horror)?|"
        r"(?:terrified|frightened|panicking|gasps? in fear)"),
}

# Phrase matching is anchored to a full utterance, so that "I'm afraid we are
# late", "не очень смешно" and descriptions of someone else's feelings abstain.
_SPEECH = {
    "laugh": re.compile(
        r"(?:а?(?:ха ?){2,}|(?:хи ?){3,}|a?(?:ha ?){2,}|(?:he ?){3,})|"
        r"(?:(?:ну )?(?:это |вот это |просто )?умора|это (?:так |очень )?смешно|"
        r"(?:ну )?ты меня (?:рассмешил[а]?|насмешил[а]?)|"
        r"(?:я )?(?:сейчас |щас )?(?:лопну|умру|умираю) (?:от смеха|со смеху)|"
        r"(?:я )?не могу (?:(?:перестать|прекратить) смеяться|сдержать смех))|"
        r"(?:(?:that(?:'s| is| was)|this is|it's) (?:(?:so |absolutely )?hilarious|so funny)|"
        r"you crack me up|i can't stop laughing|i'm (?:dying laughing|laughing so hard))"),
    "surprise": re.compile(
        r"(?:(?:ну |да )?ничего себе(?: поворот)?|вот (?:это да|это поворот|так сюрприз)|"
        r"(?:да )?(?:этого )?не может быть|быть (?:этого |такого )?не может|"
        r"(?:я )?не могу (?:в это |этому )?поверить(?: своим глазам)?|(?:я )?не верю (?:своим )?глазам|"
        r"(?:я )?в полном шоке|какая неожиданность|с ума сойти)|"
        r"(?:i (?:can't|cannot) believe (?:it|this|my eyes)|i didn't see that coming|"
        r"what a surprise|you(?:'ve| have) got to be kidding me|that's unbelievable)"),
    "fear": re.compile(
        r"(?:(?:мам[а]? |мамочка |пап[а]? )?(?:как (?:же )?)?мне (?:так |очень |ужасно |правда |жутко )?(?:страшно|жутко)|"
        r"я (?:так |очень |до смерти )?(?:боюсь|напуган[а]?|испуган[а]?)|"
        r"ты меня (?:так |до смерти )?напугал[а]?|"
        r"я (?:в ужасе|в панике|дрожу от страха)|(?:он|она|они) (?:меня|нас) (?:убьет|убьют)|"
        r"мы (?:все )?погибнем|(?:за мной|за нами) (?:(?:кто то|он) гонится|они гонятся))|"
        r"(?:(?:mom |mum |dad )?(?:i'm|i am|we're|we are) (?:so |really |absolutely )?(?:scared|terrified|petrified)|"
        r"you scared (?:me|the hell out of me|me to death)|"
        r"(?:he's|she's|they're) (?:going to|gonna) kill (?:me|us)|we're (?:all )?gonna die)"),
}
_EXCLAIM = re.compile(r"ого|ух ты|вот это сюрприз|да ладно|ты шутишь|wow|no way|are you kidding me")
_ALARM = re.compile(r"беги(?:те)?|спасите|помогите|берегись|осторожно|прячься|(?:а ?){3,}|"
                    r"run|help|look out|hide|(?:a ?){3,}h*")
_DANGER = re.compile(
    r"у (?:него|нее|них) (?:в руках )?(?:нож|пистолет|оружие)|(?:он|она|они) (?:с ножом|вооружен[аы]?)|"
    r"(?:там |здесь )?кто то есть|(?:кто то|он) ломится в дверь|"
    r"(?:he|she) (?:has|has got) a (?:gun|knife)|(?:he's|she's|they've) got a (?:gun|knife)|"
    r"(?:he's|she's|they're) armed|someone is breaking in|someone's breaking in")


def _clean(text):
    if not isinstance(text, str) or not text or len(text) > 1024:
        return ""
    text = _STYLE.sub("", text).replace(r"\N", "\n").replace(r"\n", "\n").replace(r"\h", " ")
    text = text.replace("’", "'").replace("ё", "е").replace("Ё", "Е")
    if _SKIP.search(text.casefold()):
        return ""
    lines = []
    for line in text.splitlines():
        line = line.strip()
        speech = _SPEAKER.sub("", line.lstrip(" \t–—-"))
        lines.append(("." if speech != line else "") + speech.casefold())
    return "\n".join(lines)


def _words(text):
    return " ".join(re.findall(r"[\w']+", text))


def _phrases(text):
    # Keep visual line wrapping inside a sentence, but split different speakers.
    for match in re.finditer(r"([^.!?…]+)([.!?…]*)", _DIRECTION.sub(" ", text)):
        words = _words(match[1])
        if words:
            yield words, match[2]


def detect(text: str, previous: tuple[str, ...] = ()) -> str | None:
    """Return one clear reaction or None. Only the immediately preceding cue can qualify an alarm."""
    cue = _clean(text)
    if not cue:
        return None
    hits = set()
    if not _NEGATIVE.search(cue):
        for match in _DIRECTION.finditer(cue):
            words = _words(match[match.lastindex])
            hits.update(emotion for emotion, pattern in _STAGE.items() if pattern.fullmatch(words))
    phrases = list(_phrases(cue))
    danger = False
    if previous and phrases and "!" in phrases[0][1] and _ALARM.fullmatch(phrases[0][0]):
        prior = list(_phrases(_clean(previous[-1])))
        danger = bool(prior and _DANGER.fullmatch(prior[-1][0]))
    for words, punctuation in phrases:
        if "?" not in punctuation:
            hits.update(emotion for emotion, pattern in _SPEECH.items() if pattern.fullmatch(words))
        if "!" in punctuation and _EXCLAIM.fullmatch(words):
            hits.add("surprise")
        if "!" in punctuation and danger and _ALARM.fullmatch(words):
            hits.add("fear")
        danger = bool(_DANGER.fullmatch(words))
    return hits.pop() if len(hits) == 1 else None
