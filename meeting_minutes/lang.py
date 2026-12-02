"""Arabic / English helpers: language detection, normalisation, tokenisation."""
from __future__ import annotations

import re

_ARABIC_CHAR = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿ]")
_LATIN_CHAR = re.compile(r"[A-Za-z]")
_HARAKAT = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭ]")
_TATWEEL = "ـ"
_ALEF = re.compile(r"[آأإٱ]")  # آ أ إ ٱ -> ا
_ARABIC_INDIC = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_TOKEN = re.compile(r"[\w؀-ۿ]+", re.UNICODE)


def arabic_ratio(text: str) -> float:
    """Share of letters in ``text`` that are Arabic (0..1)."""
    ar = len(_ARABIC_CHAR.findall(text))
    la = len(_LATIN_CHAR.findall(text))
    return ar / (ar + la) if ar + la else 0.0


def detect_language(text: str) -> str:
    """Return ``"ar"``, ``"en"`` or ``"mixed"``.

    Lebanese and Gulf meetings code-switch constantly, so a transcript that is mostly
    Arabic with English technical terms is still ``"ar"``.
    """
    r = arabic_ratio(text)
    if r >= 0.6:
        return "ar"
    if r <= 0.2:
        return "en"
    return "mixed"


def normalize(text: str) -> str:
    """Normalise text for matching (never for display).

    Strips harakat and tatweel, unifies alef variants, ى -> ي, ة -> ه, Arabic-Indic
    digits -> ASCII, and lower-cases Latin text.
    """
    t = _HARAKAT.sub("", text).replace(_TATWEEL, "")
    t = _ALEF.sub("ا", t)
    t = t.replace("ى", "ي").replace("ة", "ه")
    t = t.translate(_ARABIC_INDIC)
    return t.lower()


STOPWORDS = {
    # English
    "the", "a", "an", "and", "or", "but", "is", "are", "was", "were", "be", "to", "of", "in", "on",
    "for", "with", "at", "by", "it", "that", "this", "we", "i", "you", "he", "she", "they", "our",
    "us", "me", "my", "your", "so", "okay", "ok", "yes", "no", "not", "do", "does", "will", "can",
    "could", "would", "should", "let", "lets", "s", "ll", "there", "about", "from", "as", "if",
    "then", "than", "also", "still", "more", "good", "thanks", "everyone", "today", "next", "week",
    "who", "what", "on", "up", "into", "out", "all", "just", "have", "has", "had", "its", "too",
    # Arabic (normalised forms) incl. common Levantine words
    "في", "من", "على", "الى", "عن", "مع", "هذا", "هذه", "هيدا", "هيدي", "انا", "نحن", "احنا",
    "انت", "هو", "هي", "رح", "بس", "كمان", "يعني", "تمام", "اكيد", "شو", "مين", "لان", "لانه",
    "ما", "لا", "و", "او", "ان", "كان", "صار", "صارت", "في", "عم", "اليوم", "الكل", "شكرا",
    "فيك", "فيكي", "يوم", "بالمواقع", "على", "قبل", "بعد", "مش", "لسا", "نحكي",
}


STOPWORDS = {normalize(w) for w in STOPWORDS}


def tokens(text: str) -> list[str]:
    """Normalised word tokens with stop-words and very short tokens removed."""
    out = []
    for tok in _TOKEN.findall(normalize(text)):
        if tok.isdigit() or len(tok) < 3 or tok in STOPWORDS:
            continue
        # light Arabic prefix stripping: ال / وال / بال / لل
        for pre in ("وال", "بال", "لل", "ال"):
            if tok.startswith(pre) and len(tok) - len(pre) >= 3:
                tok = tok[len(pre):]
                break
        if tok not in STOPWORDS:
            out.append(tok)
    return out
