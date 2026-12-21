from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class LocaleConfig:
    country: str
    hugo_language: str
    content_suffix: str
    description_heading: str
    genre_root_title: str
    default_genres: tuple[str, ...]
    genre_name_map: Dict[str, str]
    headings: Dict[str, str]
    hreflang: str
    apple_genre_slugs: Dict[str, str]

    def heading(self, key: str) -> str:
        return self.headings.get(key, key)


def _with_ampersand_variants(mapping: Dict[str, str]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for key, value in mapping.items():
        out[key] = value
        if " & " in key:
            out[key.replace(" & ", " and ")] = value
        if " and " in key:
            out[key.replace(" and ", " & ")] = value
    return out


_SWEDISH_GENRES: tuple[str, ...] = (
    "Komedi",
    "Samhälle och kultur",
    "Näringsliv",
    "Konst",
    "Barn och familj",
    "Verkliga brott",
    "Religion och spiritualitet",
    "Utbildning",
    "TV och film",
    "Musik",
    "Myndighet & organisation",
    "Teknologi",
    "Historia",
    "Fritid",
    "Skönlitteratur",
    "Vetenskap",
    "Sport",
    "Nyheter",
    "Hälsa och motion",
)

_SWEDISH_GENRE_MAP = _with_ampersand_variants(
    {
        "Comedy": "Komedi",
        "Humor": "Komedi",
        "Society & Culture": "Samhälle och kultur",
        "Business": "Näringsliv",
        "Arts": "Konst",
        "Kids & Family": "Barn och familj",
        "True Crime": "Verkliga brott",
        "Crime": "Verkliga brott",
        "Religion & Spirituality": "Religion och spiritualitet",
        "Education": "Utbildning",
        "TV & Film": "TV och film",
        "Music": "Musik",
        "Government": "Myndighet & organisation",
        "Non-Profit": "Myndighet & organisation",
        "Technology": "Teknologi",
        "History": "Historia",
        "Leisure": "Fritid",
        "Fiction": "Skönlitteratur",
        "Science": "Vetenskap",
        "Sports": "Sport",
        "News": "Nyheter",
        "Health & Fitness": "Hälsa och motion",
        "Society and Culture": "Samhälle och kultur",
        "Health and Fitness": "Hälsa och motion",
        "Business & Finance": "Näringsliv",
    }
)

_ENGLISH_GENRES: tuple[str, ...] = (
    "Comedy",
    "Society & Culture",
    "Business",
    "Arts",
    "Kids & Family",
    "True Crime",
    "Religion & Spirituality",
    "Education",
    "TV & Film",
    "Music",
    "Government",
    "Technology",
    "History",
    "Leisure",
    "Fiction",
    "Science",
    "Sports",
    "News",
    "Health & Fitness",
)

_ENGLISH_GENRE_MAP = _with_ampersand_variants(
    {
        "Comedy": "Comedy",
        "Humor": "Comedy",
        "Society & Culture": "Society & Culture",
        "Business": "Business",
        "Arts": "Arts",
        "Kids & Family": "Kids & Family",
        "True Crime": "True Crime",
        "Crime": "True Crime",
        "Religion & Spirituality": "Religion & Spirituality",
        "Education": "Education",
        "TV & Film": "TV & Film",
        "Music": "Music",
        "Government": "Government",
        "Non-Profit": "Government",
        "Technology": "Technology",
        "History": "History",
        "Leisure": "Leisure",
        "Fiction": "Fiction",
        "Science": "Science",
        "Sports": "Sports",
        "News": "News",
        "Health & Fitness": "Health & Fitness",
        "Society and Culture": "Society & Culture",
        "Health and Fitness": "Health & Fitness",
        "Business & Finance": "Business",
    }
)


_DANISH_GENRES: tuple[str, ...] = (
    "Komedie",
    "Samfund og kultur",
    "Erhverv",
    "Kunst",
    "Børn og familie",
    "True crime",
    "Religion og spiritualitet",
    "Uddannelse",
    "TV og film",
    "Musik",
    "Myndigheder og organisationer",
    "Teknologi",
    "Historie",
    "Fritid",
    "Skønlitteratur",
    "Videnskab",
    "Sport",
    "Nyheder",
    "Sundhed og fitness",
)

_DANISH_GENRE_MAP = _with_ampersand_variants(
    {
        "Comedy": "Komedie",
        "Humor": "Komedie",
        "Society & Culture": "Samfund og kultur",
        "Business": "Erhverv",
        "Arts": "Kunst",
        "Kids & Family": "Børn og familie",
        "True Crime": "True crime",
        "Crime": "True crime",
        "Religion & Spirituality": "Religion og spiritualitet",
        "Education": "Uddannelse",
        "TV & Film": "TV og film",
        "Music": "Musik",
        "Government": "Myndigheder og organisationer",
        "Non-Profit": "Myndigheder og organisationer",
        "Technology": "Teknologi",
        "History": "Historie",
        "Leisure": "Fritid",
        "Fiction": "Skønlitteratur",
        "Science": "Videnskab",
        "Sports": "Sport",
        "News": "Nyheder",
        "Health & Fitness": "Sundhed og fitness",
        "Society and Culture": "Samfund og kultur",
        "Health and Fitness": "Sundhed og fitness",
        "Business & Finance": "Erhverv",
    }
)

_NORWEGIAN_GENRES: tuple[str, ...] = (
    "Komedie",
    "Samfunn og kultur",
    "Næringsliv",
    "Kunst",
    "Barn og familie",
    "True crime",
    "Religion og spiritualitet",
    "Utdanning",
    "TV og film",
    "Musikk",
    "Myndigheter og organisasjoner",
    "Teknologi",
    "Historie",
    "Fritid",
    "Skjønnlitteratur",
    "Vitenskap",
    "Sport",
    "Nyheter",
    "Helse og trening",
)

_NORWEGIAN_GENRE_MAP = _with_ampersand_variants(
    {
        "Comedy": "Komedie",
        "Humor": "Komedie",
        "Society & Culture": "Samfunn og kultur",
        "Business": "Næringsliv",
        "Arts": "Kunst",
        "Kids & Family": "Barn og familie",
        "True Crime": "True crime",
        "Crime": "True crime",
        "Religion & Spirituality": "Religion og spiritualitet",
        "Education": "Utdanning",
        "TV & Film": "TV og film",
        "Music": "Musikk",
        "Government": "Myndigheter og organisasjoner",
        "Non-Profit": "Myndigheter og organisasjoner",
        "Technology": "Teknologi",
        "History": "Historie",
        "Leisure": "Fritid",
        "Fiction": "Skjønnlitteratur",
        "Science": "Vitenskap",
        "Sports": "Sport",
        "News": "Nyheter",
        "Health & Fitness": "Helse og trening",
        "Society and Culture": "Samfunn og kultur",
        "Health and Fitness": "Helse og trening",
        "Business & Finance": "Næringsliv",
    }
)

_FINNISH_GENRES: tuple[str, ...] = (
    "Komedia",
    "Yhteiskunta ja kulttuuri",
    "Liiketoiminta",
    "Taide",
    "Lapset ja perhe",
    "True crime",
    "Uskonto ja henkisyys",
    "Koulutus",
    "TV ja elokuva",
    "Musiikki",
    "Julkishallinto ja järjestöt",
    "Teknologia",
    "Historia",
    "Vapaa-aika",
    "Kaunokirjallisuus",
    "Tiede",
    "Urheilu",
    "Uutiset",
    "Terveys ja hyvinvointi",
)

_FINNISH_GENRE_MAP = _with_ampersand_variants(
    {
        "Comedy": "Komedia",
        "Humor": "Komedia",
        "Society & Culture": "Yhteiskunta ja kulttuuri",
        "Business": "Liiketoiminta",
        "Arts": "Taide",
        "Kids & Family": "Lapset ja perhe",
        "True Crime": "True crime",
        "Crime": "True crime",
        "Religion & Spirituality": "Uskonto ja henkisyys",
        "Education": "Koulutus",
        "TV & Film": "TV ja elokuva",
        "Music": "Musiikki",
        "Government": "Julkishallinto ja järjestöt",
        "Non-Profit": "Julkishallinto ja järjestöt",
        "Technology": "Teknologia",
        "History": "Historia",
        "Leisure": "Vapaa-aika",
        "Fiction": "Kaunokirjallisuus",
        "Science": "Tiede",
        "Sports": "Urheilu",
        "News": "Uutiset",
        "Health & Fitness": "Terveys ja hyvinvointi",
        "Society and Culture": "Yhteiskunta ja kulttuuri",
        "Health and Fitness": "Terveys ja hyvinvointi",
        "Business & Finance": "Liiketoiminta",
    }
)

for sv, da in zip(_SWEDISH_GENRES, _DANISH_GENRES):
    _DANISH_GENRE_MAP.setdefault(sv, da)

for sv, no in zip(_SWEDISH_GENRES, _NORWEGIAN_GENRES):
    _NORWEGIAN_GENRE_MAP.setdefault(sv, no)

for sv, fi in zip(_SWEDISH_GENRES, _FINNISH_GENRES):
    _FINNISH_GENRE_MAP.setdefault(sv, fi)

_COMMON_APPLE_SLUGS: Dict[str, str] = {
    "Comedy": "comedy",
    "Komedie": "comedy",
    "Komedi": "comedy",
    "Komedia": "comedy",
    "True crime": "true-crime",
    "Verkliga brott": "true-crime",
    "True Crime": "true-crime",
    "Nyheter": "news",
    "News": "news",
    "Nyheder": "news",
    "Uutiset": "news",
    "Society & Culture": "society-and-culture",
    "Samhälle och kultur": "society-and-culture",
    "Samfund & kultur": "society-and-culture",
    "Samfund og kultur": "society-and-culture",
    "Samfunn & kultur": "society-and-culture",
    "Samfunn og kultur": "society-and-culture",
    "Yhteiskunta & kulttuuri": "society-and-culture",
    "Yhteiskunta ja kulttuuri": "society-and-culture",
    "Arts": "arts",
    "Konst": "arts",
    "Kunst": "arts",
    "Taide": "arts",
    "Business": "business",
    "Näringsliv": "business",
    "Erhverv": "business",
    "Næringsliv": "business",
    "Liiketoiminta": "business",
    "Kids & Family": "kids-and-family",
    "Barn och familj": "kids-and-family",
    "Barn & familj": "kids-and-family",
    "Børn & familie": "kids-and-family",
    "Børn og familie": "kids-and-family",
    "Barn og familie": "kids-and-family",
    "Lapset & perhe": "kids-and-family",
    "Lapset ja perhe": "kids-and-family",
    "Religion och spiritualitet": "religion-and-spirituality",
    "Religion & spiritualitet": "religion-and-spirituality",
    "Religion & Spirituality": "religion-and-spirituality",
    "Religion og spiritualitet": "religion-and-spirituality",
    "Uskonto & henkisyys": "religion-and-spirituality",
    "Uskonto ja henkisyys": "religion-and-spirituality",
    "Education": "education",
    "Utbildning": "education",
    "Uddannelse": "education",
    "Utdanning": "education",
    "Koulutus": "education",
    "TV & film": "tv-and-film",
    "TV & Film": "tv-and-film",
    "TV och film": "tv-and-film",
    "TV & elokuva": "tv-and-film",
    "TV og film": "tv-and-film",
    "TV ja elokuva": "tv-and-film",
    "Music": "music",
    "Musik": "music",
    "Musikk": "music",
    "Government": "government",
    "Myndighet & organisation": "government",
    "Myndigheder & organisationer": "government",
    "Myndigheter & organisasjoner": "government",
    "Myndigheder og organisationer": "government",
    "Myndigheter og organisasjoner": "government",
    "Julkishallinto & järjestöt": "government",
    "Julkishallinto ja järjestöt": "government",
    "Technology": "technology",
    "Teknologi": "technology",
    "History": "history",
    "Historia": "history",
    "Leisure": "leisure",
    "Fritid": "leisure",
    "Fiction": "fiction",
    "Skönlitteratur": "fiction",
    "Skønlitteratur": "fiction",
    "Kaunokirjallisuus": "fiction",
    "Science": "science",
    "Vetenskap": "science",
    "Videnskab": "science",
    "Vitenskap": "science",
    "Tiede": "science",
    "Sports": "sports",
    "Sport": "sports",
    "Health & Fitness": "health-and-fitness",
    "Hälsa och motion": "health-and-fitness",
    "Sundhed & fitness": "health-and-fitness",
    "Sundhed og fitness": "health-and-fitness",
    "Helse & trening": "health-and-fitness",
    "Helse og trening": "health-and-fitness",
    "Terveys & hyvinvointi": "health-and-fitness",
    "Terveys ja hyvinvointi": "health-and-fitness",
}

_LOCALES: Dict[str, LocaleConfig] = {}


def _register_locale(config: LocaleConfig) -> None:
    _LOCALES[config.country] = config


_register_locale(
    LocaleConfig(
        country="se",
        hugo_language="se",
        content_suffix=".se.md",
        description_heading="Beskrivning",
        genre_root_title="Kategorier",
        default_genres=_SWEDISH_GENRES,
        genre_name_map=_SWEDISH_GENRE_MAP,
        headings={
            "review": "Recension",
            "ai_review": "AI-recension",
            "key_takeaways": "Viktigaste punkter",
            "quotes": "Citat",
            "transcript_excerpt": "Utdrag ur transkription",
        },
        hreflang="sv-SE",
        apple_genre_slugs=_COMMON_APPLE_SLUGS,
    )
)

_register_locale(
    LocaleConfig(
        country="us",
        hugo_language="us",
        content_suffix=".us.md",
        description_heading="Description",
        genre_root_title="Categories",
        default_genres=_ENGLISH_GENRES,
        genre_name_map=_ENGLISH_GENRE_MAP,
        headings={
            "review": "Review",
            "ai_review": "AI Review",
            "key_takeaways": "Key Takeaways",
            "quotes": "Quotes",
            "transcript_excerpt": "Transcript Excerpt",
        },
        hreflang="en-US",
        apple_genre_slugs=_COMMON_APPLE_SLUGS,
    )
)

_register_locale(
    LocaleConfig(
        country="dk",
        hugo_language="dk",
        content_suffix=".dk.md",
        description_heading="Beskrivelse",
        genre_root_title="Kategorier",
        default_genres=_DANISH_GENRES,
        genre_name_map=_DANISH_GENRE_MAP,
        headings={
            "review": "Anmeldelse",
            "ai_review": "AI-anmeldelse",
            "key_takeaways": "Vigtigste pointer",
            "quotes": "Citater",
            "transcript_excerpt": "Uddrag fra transskription",
        },
        hreflang="da-DK",
        apple_genre_slugs=_COMMON_APPLE_SLUGS,
    )
)

_register_locale(
    LocaleConfig(
        country="no",
        hugo_language="no",
        content_suffix=".no.md",
        description_heading="Beskrivelse",
        genre_root_title="Kategorier",
        default_genres=_NORWEGIAN_GENRES,
        genre_name_map=_NORWEGIAN_GENRE_MAP,
        headings={
            "review": "Anmeldelse",
            "ai_review": "AI-anmeldelse",
            "key_takeaways": "Viktige punkter",
            "quotes": "Sitater",
            "transcript_excerpt": "Utdrag fra transkripsjon",
        },
        hreflang="nb-NO",
        apple_genre_slugs=_COMMON_APPLE_SLUGS,
    )
)

_register_locale(
    LocaleConfig(
        country="fi",
        hugo_language="fi",
        content_suffix=".fi.md",
        description_heading="Kuvaus",
        genre_root_title="Kategoriat",
        default_genres=_FINNISH_GENRES,
        genre_name_map=_FINNISH_GENRE_MAP,
        headings={
            "review": "Arvio",
            "ai_review": "AI-arvio",
            "key_takeaways": "Tärkeimmät huomiot",
            "quotes": "Sitaatit",
            "transcript_excerpt": "Ote transkriptiosta",
        },
        hreflang="fi-FI",
        apple_genre_slugs=_COMMON_APPLE_SLUGS,
    )
)


def get_locale(country: str) -> LocaleConfig:
    key = str(country).lower()
    if key in _LOCALES:
        return _LOCALES[key]
    return _LOCALES["us"]


SUPPORTED_COUNTRIES = tuple(_LOCALES.keys())
