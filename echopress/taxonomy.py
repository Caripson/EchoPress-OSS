from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import load_settings
from .locale import get_locale
from .utils import ascii_slug, dump_json, now_iso

APPLE_PODCAST_GENRES_URL = "https://itunes.apple.com/WebObjects/MZStoreServices.woa/ws/genres?id=26"
SUPPORTED_TAXONOMY_SITES = ("us", "se", "dk", "no", "fi")


_TRANSLATIONS: dict[str, dict[str, str]] = {
    "us": {},
    "se": {
        "Arts": "Konst",
        "Books": "Böcker",
        "Design": "Design",
        "Fashion & Beauty": "Mode och skönhet",
        "Food": "Mat",
        "Performing Arts": "Scenkonst",
        "Visual Arts": "Bildkonst",
        "Business": "Näringsliv",
        "Careers": "Karriär",
        "Entrepreneurship": "Entreprenörskap",
        "Investing": "Investeringar",
        "Management": "Ledarskap",
        "Marketing": "Marknadsföring",
        "Non-Profit": "Ideell sektor",
        "Comedy": "Komedi",
        "Comedy Interviews": "Komediintervjuer",
        "Improv": "Improvisation",
        "Stand-Up": "Standup",
        "Education": "Utbildning",
        "Courses": "Kurser",
        "How To": "Guider",
        "Language Learning": "Språkinlärning",
        "Self-Improvement": "Självutveckling",
        "Fiction": "Skönlitteratur",
        "Comedy Fiction": "Komedifiktion",
        "Drama": "Drama",
        "Science Fiction": "Science fiction",
        "Government": "Myndighet & organisation",
        "Health & Fitness": "Hälsa och motion",
        "Alternative Health": "Alternativ hälsa",
        "Fitness": "Träning",
        "Medicine": "Medicin",
        "Mental Health": "Psykisk hälsa",
        "Nutrition": "Näring",
        "Sexuality": "Sexualitet",
        "History": "Historia",
        "Kids & Family": "Barn och familj",
        "Education for Kids": "Utbildning för barn",
        "Parenting": "Föräldraskap",
        "Pets & Animals": "Husdjur och djur",
        "Stories for Kids": "Barnberättelser",
        "Leisure": "Fritid",
        "Animation & Manga": "Animation och manga",
        "Automotive": "Motor",
        "Aviation": "Flyg",
        "Crafts": "Hantverk",
        "Games": "Spel",
        "Hobbies": "Hobbyer",
        "Home & Garden": "Hem och trädgård",
        "Video Games": "TV-spel",
        "Music": "Musik",
        "Music Commentary": "Musikkommentarer",
        "Music History": "Musikhistoria",
        "Music Interviews": "Musikintervjuer",
        "News": "Nyheter",
        "Business News": "Ekonominyheter",
        "Daily News": "Dagliga nyheter",
        "Entertainment News": "Nöjesnyheter",
        "News Commentary": "Nyhetskommentarer",
        "Politics": "Politik",
        "Sports News": "Sportnyheter",
        "Tech News": "Tekniknyheter",
        "Religion & Spirituality": "Religion och spiritualitet",
        "Buddhism": "Buddhism",
        "Christianity": "Kristendom",
        "Hinduism": "Hinduism",
        "Islam": "Islam",
        "Judaism": "Judendom",
        "Religion": "Religion",
        "Spirituality": "Andlighet",
        "Science": "Vetenskap",
        "Astronomy": "Astronomi",
        "Chemistry": "Kemi",
        "Earth Sciences": "Geovetenskap",
        "Life Sciences": "Livsvetenskap",
        "Mathematics": "Matematik",
        "Natural Sciences": "Naturvetenskap",
        "Nature": "Natur",
        "Physics": "Fysik",
        "Social Sciences": "Samhällsvetenskap",
        "Society & Culture": "Samhälle och kultur",
        "Documentary": "Dokumentär",
        "Personal Journals": "Personliga berättelser",
        "Philosophy": "Filosofi",
        "Places & Travel": "Platser och resor",
        "Relationships": "Relationer",
        "Sports": "Sport",
        "Baseball": "Baseboll",
        "Basketball": "Basket",
        "Cricket": "Cricket",
        "Fantasy Sports": "Fantasy sport",
        "Football": "Amerikansk fotboll",
        "Golf": "Golf",
        "Hockey": "Hockey",
        "Rugby": "Rugby",
        "Running": "Löpning",
        "Soccer": "Fotboll",
        "Swimming": "Simning",
        "Tennis": "Tennis",
        "Volleyball": "Volleyboll",
        "Wilderness": "Friluftsliv",
        "Wrestling": "Brottning",
        "TV & Film": "TV och film",
        "After Shows": "Eftersnack",
        "Film History": "Filmhistoria",
        "Film Interviews": "Filmintervjuer",
        "Film Reviews": "Filmrecensioner",
        "TV Reviews": "TV-recensioner",
        "Technology": "Teknologi",
        "True Crime": "Verkliga brott",
    },
    "dk": {
        "Arts": "Kunst",
        "Books": "Bøger",
        "Design": "Design",
        "Fashion & Beauty": "Mode og skønhed",
        "Food": "Mad",
        "Performing Arts": "Scenekunst",
        "Visual Arts": "Billedkunst",
        "Business": "Erhverv",
        "Careers": "Karriere",
        "Entrepreneurship": "Iværksætteri",
        "Investing": "Investering",
        "Management": "Ledelse",
        "Marketing": "Marketing",
        "Non-Profit": "Nonprofit",
        "Comedy": "Komedie",
        "Comedy Interviews": "Komedieinterviews",
        "Improv": "Improvisation",
        "Stand-Up": "Standup",
        "Education": "Uddannelse",
        "Courses": "Kurser",
        "How To": "Guides",
        "Language Learning": "Sprogindlæring",
        "Self-Improvement": "Selvudvikling",
        "Fiction": "Skønlitteratur",
        "Comedy Fiction": "Komediefiktion",
        "Drama": "Drama",
        "Science Fiction": "Science fiction",
        "Government": "Myndigheder og organisationer",
        "Health & Fitness": "Sundhed og fitness",
        "Alternative Health": "Alternativ sundhed",
        "Fitness": "Træning",
        "Medicine": "Medicin",
        "Mental Health": "Mental sundhed",
        "Nutrition": "Ernæring",
        "Sexuality": "Seksualitet",
        "History": "Historie",
        "Kids & Family": "Børn og familie",
        "Education for Kids": "Uddannelse for børn",
        "Parenting": "Forældreskab",
        "Pets & Animals": "Kæledyr og dyr",
        "Stories for Kids": "Børnefortællinger",
        "Leisure": "Fritid",
        "Animation & Manga": "Animation og manga",
        "Automotive": "Motor",
        "Aviation": "Luftfart",
        "Crafts": "Håndarbejde",
        "Games": "Spil",
        "Hobbies": "Hobbyer",
        "Home & Garden": "Hjem og have",
        "Video Games": "Computerspil",
        "Music": "Musik",
        "Music Commentary": "Musikkommentarer",
        "Music History": "Musikhistorie",
        "Music Interviews": "Musikinterviews",
        "News": "Nyheder",
        "Business News": "Erhvervsnyheder",
        "Daily News": "Daglige nyheder",
        "Entertainment News": "Underholdningsnyheder",
        "News Commentary": "Nyhedskommentarer",
        "Politics": "Politik",
        "Sports News": "Sportsnyheder",
        "Tech News": "Teknologinyheder",
        "Religion & Spirituality": "Religion og spiritualitet",
        "Buddhism": "Buddhisme",
        "Christianity": "Kristendom",
        "Hinduism": "Hinduisme",
        "Islam": "Islam",
        "Judaism": "Jødedom",
        "Religion": "Religion",
        "Spirituality": "Spiritualitet",
        "Science": "Videnskab",
        "Astronomy": "Astronomi",
        "Chemistry": "Kemi",
        "Earth Sciences": "Geovidenskab",
        "Life Sciences": "Biovidenskab",
        "Mathematics": "Matematik",
        "Natural Sciences": "Naturvidenskab",
        "Nature": "Natur",
        "Physics": "Fysik",
        "Social Sciences": "Samfundsvidenskab",
        "Society & Culture": "Samfund og kultur",
        "Documentary": "Dokumentar",
        "Personal Journals": "Personlige fortællinger",
        "Philosophy": "Filosofi",
        "Places & Travel": "Steder og rejser",
        "Relationships": "Relationer",
        "Sports": "Sport",
        "Baseball": "Baseball",
        "Basketball": "Basketball",
        "Cricket": "Cricket",
        "Fantasy Sports": "Fantasy sport",
        "Football": "Amerikansk fodbold",
        "Golf": "Golf",
        "Hockey": "Hockey",
        "Rugby": "Rugby",
        "Running": "Løb",
        "Soccer": "Fodbold",
        "Swimming": "Svømning",
        "Tennis": "Tennis",
        "Volleyball": "Volleyball",
        "Wilderness": "Friluftsliv",
        "Wrestling": "Wrestling",
        "TV & Film": "TV og film",
        "After Shows": "Eftersnak",
        "Film History": "Filmhistorie",
        "Film Interviews": "Filminterviews",
        "Film Reviews": "Filmanmeldelser",
        "TV Reviews": "TV-anmeldelser",
        "Technology": "Teknologi",
        "True Crime": "True crime",
    },
    "no": {
        "Arts": "Kunst",
        "Books": "Bøker",
        "Design": "Design",
        "Fashion & Beauty": "Mote og skjønnhet",
        "Food": "Mat",
        "Performing Arts": "Scenekunst",
        "Visual Arts": "Billedkunst",
        "Business": "Næringsliv",
        "Careers": "Karriere",
        "Entrepreneurship": "Entreprenørskap",
        "Investing": "Investering",
        "Management": "Ledelse",
        "Marketing": "Markedsføring",
        "Non-Profit": "Ideell sektor",
        "Comedy": "Komedie",
        "Comedy Interviews": "Komedieintervjuer",
        "Improv": "Improvisasjon",
        "Stand-Up": "Standup",
        "Education": "Utdanning",
        "Courses": "Kurs",
        "How To": "Guider",
        "Language Learning": "Språklæring",
        "Self-Improvement": "Selvutvikling",
        "Fiction": "Skjønnlitteratur",
        "Comedy Fiction": "Komediefiksjon",
        "Drama": "Drama",
        "Science Fiction": "Science fiction",
        "Government": "Myndigheter og organisasjoner",
        "Health & Fitness": "Helse og trening",
        "Alternative Health": "Alternativ helse",
        "Fitness": "Trening",
        "Medicine": "Medisin",
        "Mental Health": "Psykisk helse",
        "Nutrition": "Ernæring",
        "Sexuality": "Seksualitet",
        "History": "Historie",
        "Kids & Family": "Barn og familie",
        "Education for Kids": "Utdanning for barn",
        "Parenting": "Foreldreskap",
        "Pets & Animals": "Kjæledyr og dyr",
        "Stories for Kids": "Barnefortellinger",
        "Leisure": "Fritid",
        "Animation & Manga": "Animasjon og manga",
        "Automotive": "Motor",
        "Aviation": "Luftfart",
        "Crafts": "Håndverk",
        "Games": "Spill",
        "Hobbies": "Hobbyer",
        "Home & Garden": "Hjem og hage",
        "Video Games": "Videospill",
        "Music": "Musikk",
        "Music Commentary": "Musikkommentarer",
        "Music History": "Musikkhistorie",
        "Music Interviews": "Musikkintervjuer",
        "News": "Nyheter",
        "Business News": "Næringslivsnyheter",
        "Daily News": "Daglige nyheter",
        "Entertainment News": "Underholdningsnyheter",
        "News Commentary": "Nyhetskommentarer",
        "Politics": "Politikk",
        "Sports News": "Sportsnyheter",
        "Tech News": "Teknologinyheter",
        "Religion & Spirituality": "Religion og spiritualitet",
        "Buddhism": "Buddhisme",
        "Christianity": "Kristendom",
        "Hinduism": "Hinduisme",
        "Islam": "Islam",
        "Judaism": "Jødedom",
        "Religion": "Religion",
        "Spirituality": "Spiritualitet",
        "Science": "Vitenskap",
        "Astronomy": "Astronomi",
        "Chemistry": "Kjemi",
        "Earth Sciences": "Geovitenskap",
        "Life Sciences": "Biovitenskap",
        "Mathematics": "Matematikk",
        "Natural Sciences": "Naturvitenskap",
        "Nature": "Natur",
        "Physics": "Fysikk",
        "Social Sciences": "Samfunnsvitenskap",
        "Society & Culture": "Samfunn og kultur",
        "Documentary": "Dokumentar",
        "Personal Journals": "Personlige fortellinger",
        "Philosophy": "Filosofi",
        "Places & Travel": "Steder og reiser",
        "Relationships": "Relasjoner",
        "Sports": "Sport",
        "Baseball": "Baseball",
        "Basketball": "Basketball",
        "Cricket": "Cricket",
        "Fantasy Sports": "Fantasy sport",
        "Football": "Amerikansk fotball",
        "Golf": "Golf",
        "Hockey": "Hockey",
        "Rugby": "Rugby",
        "Running": "Løping",
        "Soccer": "Fotball",
        "Swimming": "Svømming",
        "Tennis": "Tennis",
        "Volleyball": "Volleyball",
        "Wilderness": "Friluftsliv",
        "Wrestling": "Bryting",
        "TV & Film": "TV og film",
        "After Shows": "Ettersnakk",
        "Film History": "Filmhistorie",
        "Film Interviews": "Filmintervjuer",
        "Film Reviews": "Filmanmeldelser",
        "TV Reviews": "TV-anmeldelser",
        "Technology": "Teknologi",
        "True Crime": "True crime",
    },
    "fi": {
        "Arts": "Taide",
        "Books": "Kirjat",
        "Design": "Design",
        "Fashion & Beauty": "Muoti ja kauneus",
        "Food": "Ruoka",
        "Performing Arts": "Esittävät taiteet",
        "Visual Arts": "Kuvataide",
        "Business": "Liiketoiminta",
        "Careers": "Ura",
        "Entrepreneurship": "Yrittäjyys",
        "Investing": "Sijoittaminen",
        "Management": "Johtaminen",
        "Marketing": "Markkinointi",
        "Non-Profit": "Järjestöt",
        "Comedy": "Komedia",
        "Comedy Interviews": "Komediahaastattelut",
        "Improv": "Improvisaatio",
        "Stand-Up": "Stand up",
        "Education": "Koulutus",
        "Courses": "Kurssit",
        "How To": "Oppaat",
        "Language Learning": "Kielten oppiminen",
        "Self-Improvement": "Itsensä kehittäminen",
        "Fiction": "Kaunokirjallisuus",
        "Comedy Fiction": "Komediafiktio",
        "Drama": "Draama",
        "Science Fiction": "Science fiction",
        "Government": "Julkishallinto ja järjestöt",
        "Health & Fitness": "Terveys ja hyvinvointi",
        "Alternative Health": "Vaihtoehtoinen terveys",
        "Fitness": "Kuntoilu",
        "Medicine": "Lääketiede",
        "Mental Health": "Mielenterveys",
        "Nutrition": "Ravitsemus",
        "Sexuality": "Seksuaalisuus",
        "History": "Historia",
        "Kids & Family": "Lapset ja perhe",
        "Education for Kids": "Lasten koulutus",
        "Parenting": "Vanhemmuus",
        "Pets & Animals": "Lemmikit ja eläimet",
        "Stories for Kids": "Lastentarinat",
        "Leisure": "Vapaa-aika",
        "Animation & Manga": "Animaatio ja manga",
        "Automotive": "Autot",
        "Aviation": "Ilmailu",
        "Crafts": "Käsityöt",
        "Games": "Pelit",
        "Hobbies": "Harrastukset",
        "Home & Garden": "Koti ja puutarha",
        "Video Games": "Videopelit",
        "Music": "Musiikki",
        "Music Commentary": "Musiikkikommentit",
        "Music History": "Musiikkihistoria",
        "Music Interviews": "Musiikkihaastattelut",
        "News": "Uutiset",
        "Business News": "Talousuutiset",
        "Daily News": "Päivittäiset uutiset",
        "Entertainment News": "Viihdeuutiset",
        "News Commentary": "Uutiskommentit",
        "Politics": "Politiikka",
        "Sports News": "Urheilu-uutiset",
        "Tech News": "Teknologiauutiset",
        "Religion & Spirituality": "Uskonto ja henkisyys",
        "Buddhism": "Buddhalaisuus",
        "Christianity": "Kristinusko",
        "Hinduism": "Hindulaisuus",
        "Islam": "Islam",
        "Judaism": "Juutalaisuus",
        "Religion": "Uskonto",
        "Spirituality": "Henkisyys",
        "Science": "Tiede",
        "Astronomy": "Astronomia",
        "Chemistry": "Kemia",
        "Earth Sciences": "Geotieteet",
        "Life Sciences": "Biotieteet",
        "Mathematics": "Matematiikka",
        "Natural Sciences": "Luonnontieteet",
        "Nature": "Luonto",
        "Physics": "Fysiikka",
        "Social Sciences": "Yhteiskuntatieteet",
        "Society & Culture": "Yhteiskunta ja kulttuuri",
        "Documentary": "Dokumentti",
        "Personal Journals": "Henkilökohtaiset tarinat",
        "Philosophy": "Filosofia",
        "Places & Travel": "Paikat ja matkailu",
        "Relationships": "Ihmissuhteet",
        "Sports": "Urheilu",
        "Baseball": "Baseball",
        "Basketball": "Koripallo",
        "Cricket": "Kriketti",
        "Fantasy Sports": "Fantasialajit",
        "Football": "Amerikkalainen jalkapallo",
        "Golf": "Golf",
        "Hockey": "Jääkiekko",
        "Rugby": "Rugby",
        "Running": "Juoksu",
        "Soccer": "Jalkapallo",
        "Swimming": "Uinti",
        "Tennis": "Tennis",
        "Volleyball": "Lentopallo",
        "Wilderness": "Retkeily",
        "Wrestling": "Paini",
        "TV & Film": "TV ja elokuva",
        "After Shows": "Jälkipuinnit",
        "Film History": "Elokuvahistoria",
        "Film Interviews": "Elokuvahaastattelut",
        "Film Reviews": "Elokuva-arvostelut",
        "TV Reviews": "TV-arvostelut",
        "Technology": "Teknologia",
        "True Crime": "True crime",
    },
}


@dataclass(frozen=True)
class TaxonomyCategory:
    id: str
    apple_name: str
    name: str
    slug: str
    path: str
    level: int
    parent_id: str | None = None
    parent_apple_name: str | None = None
    parent_name: str | None = None
    parent_slug: str | None = None

    @property
    def is_subgenre(self) -> bool:
        return self.level > 1


def taxonomy_dir() -> Path:
    return load_settings().site_dir / "data" / "taxonomy"


def apple_taxonomy_path() -> Path:
    return taxonomy_dir() / "apple_podcast_genres.json"


def taxonomy_labels_path() -> Path:
    return taxonomy_dir() / "labels.json"


def fetch_apple_podcast_genres(url: str = APPLE_PODCAST_GENRES_URL) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "EchoPress/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _root(raw: dict[str, Any]) -> dict[str, Any]:
    root = raw.get("26") if isinstance(raw.get("26"), dict) else raw
    if not isinstance(root, dict) or not isinstance(root.get("subgenres"), dict):
        raise ValueError("Apple taxonomy payload does not contain Podcasts genre id=26")
    return root


def _translated(site_key: str, apple_name: str) -> str:
    if site_key == "us":
        return apple_name
    return _TRANSLATIONS.get(site_key, {}).get(apple_name, apple_name)


def flatten_apple_taxonomy(raw: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    root = _root(raw)
    for top in sorted(root.get("subgenres", {}).values(), key=lambda item: str(item.get("name"))):
        top_id = str(top.get("id") or "")
        top_name = str(top.get("name") or "")
        if not top_id or not top_name:
            continue
        rows.append(
            {
                "id": top_id,
                "apple_name": top_name,
                "apple_slug": ascii_slug(top_name),
                "level": 1,
                "parent_id": None,
                "parent_apple_name": None,
            }
        )
        for sub in sorted(
            (top.get("subgenres") or {}).values(), key=lambda item: str(item.get("name"))
        ):
            sub_id = str(sub.get("id") or "")
            sub_name = str(sub.get("name") or "")
            if not sub_id or not sub_name:
                continue
            rows.append(
                {
                    "id": sub_id,
                    "apple_name": sub_name,
                    "apple_slug": ascii_slug(sub_name),
                    "level": 2,
                    "parent_id": top_id,
                    "parent_apple_name": top_name,
                }
            )
    return rows


def build_taxonomy_documents(raw: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    items = flatten_apple_taxonomy(raw)
    labels: dict[str, Any] = {"version": 1, "sites": {}}
    by_id = {item["id"]: item for item in items}
    for site_key in SUPPORTED_TAXONOMY_SITES:
        site_labels: dict[str, Any] = {}
        for item in items:
            name = _translated(site_key, item["apple_name"])
            slug = ascii_slug(name) or item["apple_slug"]
            parent_id = item.get("parent_id")
            parent_label = None
            parent_slug = None
            if parent_id and parent_id in by_id:
                parent_apple_name = str(by_id[parent_id]["apple_name"])
                parent_label = _translated(site_key, parent_apple_name)
                parent_slug = ascii_slug(parent_label)
            path = f"{parent_slug}/{slug}" if parent_slug else slug
            site_labels[item["id"]] = {
                "name": name,
                "slug": slug,
                "path": path,
                "parent_name": parent_label,
                "parent_slug": parent_slug,
            }
        labels["sites"][site_key] = site_labels
    return (
        {
            "version": 1,
            "source": APPLE_PODCAST_GENRES_URL,
            "root_id": "26",
            "items": items,
        },
        labels,
    )


def write_taxonomy_documents(raw: dict[str, Any] | None = None) -> tuple[Path, Path]:
    raw = raw or fetch_apple_podcast_genres()
    taxonomy, labels = build_taxonomy_documents(raw)
    taxonomy_path = apple_taxonomy_path()
    labels_path = taxonomy_labels_path()
    dump_json(taxonomy_path, taxonomy)
    dump_json(labels_path, labels)
    return taxonomy_path, labels_path


def _read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _fallback_categories(site_key: str) -> list[TaxonomyCategory]:
    locale = get_locale(site_key)
    genre_ids = _read_json(load_settings().site_dir / "data" / "genre_ids" / f"{site_key}.json")
    categories: list[TaxonomyCategory] = []
    for name in locale.default_genres:
        slug = ascii_slug(name)
        categories.append(
            TaxonomyCategory(
                id=str(genre_ids.get(name) or ""),
                apple_name=name,
                name=name,
                slug=slug,
                path=slug,
                level=1,
            )
        )
    return categories


def load_taxonomy_categories(
    site_key: str, *, include_subgenres: bool = False
) -> list[TaxonomyCategory]:
    taxonomy = _read_json(apple_taxonomy_path())
    labels = _read_json(taxonomy_labels_path())
    items = taxonomy.get("items")
    site_labels = ((labels.get("sites") or {}).get(site_key) or {}) if labels else {}
    if not isinstance(items, list) or not isinstance(site_labels, dict):
        return _fallback_categories(site_key)
    by_id = {str(item.get("id")): item for item in items if isinstance(item, dict)}
    categories: list[TaxonomyCategory] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        level = int(item.get("level") or 1)
        if level > 1 and not include_subgenres:
            continue
        item_id = str(item.get("id") or "")
        label = site_labels.get(item_id) or {}
        parent_id = str(item.get("parent_id") or "") or None
        parent_label = site_labels.get(parent_id or "") if parent_id else {}
        categories.append(
            TaxonomyCategory(
                id=item_id,
                apple_name=str(item.get("apple_name") or ""),
                name=str(label.get("name") or item.get("apple_name") or ""),
                slug=str(label.get("slug") or item.get("apple_slug") or ""),
                path=str(label.get("path") or label.get("slug") or item.get("apple_slug") or ""),
                level=level,
                parent_id=parent_id,
                parent_apple_name=(
                    str((by_id.get(parent_id or "") or {}).get("apple_name") or "")
                    if parent_id
                    else None
                ),
                parent_name=str(parent_label.get("name") or "") if parent_id else None,
                parent_slug=str(parent_label.get("slug") or "") if parent_id else None,
            )
        )
    return categories


def category_lookup(
    site_key: str, *, include_subgenres: bool = True
) -> dict[str, TaxonomyCategory]:
    lookup: dict[str, TaxonomyCategory] = {}
    for category in load_taxonomy_categories(site_key, include_subgenres=include_subgenres):
        keys = {
            category.id,
            category.name.casefold(),
            category.apple_name.casefold(),
            category.slug,
            category.path,
        }
        if category.parent_slug:
            keys.add(f"{category.parent_slug}/{category.slug}")
        for key in keys:
            if key:
                lookup.setdefault(key, category)
    return lookup


def resolve_taxonomy_filters(
    site_key: str,
    values: list[str] | None,
    *,
    include_subgenres: bool = True,
    level: int | None = None,
) -> list[TaxonomyCategory]:
    if not values:
        return []
    lookup = category_lookup(site_key, include_subgenres=include_subgenres)
    selected: list[TaxonomyCategory] = []
    seen: set[str] = set()
    for raw in values:
        value = str(raw).strip()
        if not value:
            continue
        key = value.strip("/").casefold()
        category = lookup.get(key) or lookup.get(ascii_slug(value))
        if not category:
            continue
        if level is not None and category.level != level:
            continue
        if category.path not in seen:
            seen.add(category.path)
            selected.append(category)
    return selected


def category_chart_path(site_key: str, category: TaxonomyCategory) -> Path:
    settings = load_settings()
    if category.is_subgenre:
        return (
            settings.site_dir
            / "data"
            / "charts"
            / "subgenres"
            / site_key
            / str(category.parent_slug or "genre")
            / f"{category.slug}.json"
        )
    return settings.site_dir / "data" / "charts" / "genres" / site_key / f"{category.slug}.json"


def category_payload(
    site_key: str, category: TaxonomyCategory, podcasts: list[dict[str, Any]]
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "country": site_key,
        "taxonomy_id": category.id,
        "category_type": "subgenre" if category.is_subgenre else "genre",
        "category_path": category.path,
        "genre": category.parent_name if category.is_subgenre else category.name,
        "genre_slug": category.parent_slug if category.is_subgenre else category.slug,
        "updated_at": now_iso(),
        "podcasts": podcasts,
    }
    if category.is_subgenre:
        payload.update(
            {
                "subgenre": category.name,
                "subgenre_slug": category.slug,
                "parent_taxonomy_id": category.parent_id,
            }
        )
    return payload
