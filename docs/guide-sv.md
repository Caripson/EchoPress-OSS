# Kom igång med EchoPress

**Johan Caripson har byggt EchoPress.** EchoPress samlar in poddar och bygger webbplatser. [Podrin](https://caripson.github.io/EchoPress-OSS/demo/) är ett exempel på hur katalogen kan se ut. Du kan behålla datan, sökningen och spelaren när du gör ett eget tema.

## Prova lokalt

Installera Git, Make, Python 3.11 eller senare och Hugo Extended 0.148.2. Kör sedan följande i en terminal på macOS eller Linux.

```sh
git clone https://github.com/Caripson/EchoPress-OSS.git
cd EchoPress-OSS
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-demo.txt
make multisite-preview
```

Öppna [den svenska sajten](http://127.0.0.1:1320/) och sök efter Radio Atlas. Tryck på spela för att höra ett kort testljud. Växla land i menyn. Radio Atlas finns kvar, medan den andra podden på listan byts ut. Exemplet körs lokalt med påhittade poddar. Det behöver varken nätanslutning efter installationen, API-nycklar eller molntjänster.

Stoppa servern med Ctrl+C. Välj sedan det kommando som passar.

| Jag vill… | Kör |
| --- | --- |
| Testa det andra temat med samma poddar | `make multisite-preview THEME=paper` |
| Bara bygga provsajterna och undersöka filerna | `make multisite-example` |
| Se projektsidan med veckans riktiga svenska poddar | `make demo-preview` och öppna [demon](http://127.0.0.1:1314/demo/) |

## Teman

Börja med en kopia av [Paper](../site/themes/paper/). Använd ett ledigt mappnamn.

```sh
cp -R site/themes/paper site/themes/studio
make multisite-preview THEME=studio
```

- Ändra färger och typsnitt i `site/themes/studio/assets/theme.css`.
- Ändra sidans innehåll och ordning i `site/themes/studio/layouts/partials/theme/home.html`. Utelämna filen om du bara vill ändra utseendet på Podrins startsida.
- Låt `{{ i18n "top_podcasts" }}` hämta rubriken på det aktuella språket. Välj rätt topplista med `{{ index .Site.Data.charts .Site.Language.Params.country }}`.
- Kör `make build THEME=studio` för att använda temat på din egen katalog. `make build` använder Podrin igen.

[![Exempeltemat Paper med Radio Atlas och Nyheter](../pages/static/images/paper-se.webp)](../pages/static/images/paper-se.webp)

[Temaguiden](themes.md) visar en komplett startsida, en CSS-fil och var du byter logotyp.

## Fem språk

| Land | Förhandsvisning | Språkkod | Fil för en podd | Färdig sajt |
| --- | --- | --- | --- | --- |
| Sverige | [Svenska](http://127.0.0.1:1320/) | `sv-SE` | `_index.se.md` | `site/public/se/` |
| USA | [English](http://127.0.0.1:1321/) | `en-US` | `_index.us.md` | `site/public/us/` |
| Danmark | [Dansk](http://127.0.0.1:1322/) | `da-DK` | `_index.dk.md` | `site/public/dk/` |
| Norge | [Norsk](http://127.0.0.1:1323/) | `nb-NO` | `_index.no.md` | `site/public/no/` |
| Finland | [Suomi](http://127.0.0.1:1324/) | `fi-FI` | `_index.fi.md` | `site/public/fi/` |

I provbygget ligger allt under `build/multisite-example/`. För en egen katalog väljer du länder i [data/sites/](../data/sites/), anger domäner i [site/hugo.toml](../site/hugo.toml) och ändrar översättningarna i [site/i18n/](../site/i18n/). Översätt egna informationssidor separat. Utgivarnas avsnitt och beskrivningar behåller originalspråket.

När du vill hämta riktiga topplistor och RSS-flöden kan du bygga alla fem sajterna i samma körning.

```sh
python -m pip install -r requirements.txt
make content-all COUNTRIES="se us dk no fi" CHART_LIMIT=10 GENRE_LIMIT=2 PER_PODCAST=3
make build
```

Gränserna gäller per lista och per kategori. De skiljer sig från den publika demon som visar högst 20 svenska poddar och tre avsnitt per podd. [Flerspråksguiden](multisite.md) beskriver hur varje land får sin egen domän och sitt eget sökindex.

## Den lokala databasen

EchoPress använder ett filarkiv som du kan läsa i en texteditor. Kör `make multisite-example` och öppna filerna nedan i `build/multisite-example/`. Vid en vanlig körning ligger motsvarande mappar direkt i projektet.

1. Öppna `data/indexes/sites/se/podcast_membership.json`. Leta upp Radio Atlas och kopiera värdet för `podcast_uid`.
2. Slå upp samma id i `data/indexes/global/podcast_sites.json`. Där ser du vilka fem sajter som använder podden. Kopplingen bygger på RSS-adressen.
3. Öppna `data/archive/canonical/episodes/<de två första tecknen>/<id>/`. I `latest.json` finns den senaste avsnittslistan. `episode_index.json` håller reda på avsnittens id och ändringar. `episodes.jsonl` får en ny rad för varje nytt avsnitt.
4. Jämför `site/static/api/se/podcasts/radio-atlas-101/episodes.json` med `site/public/se/pod/101/radio-atlas/index.html`. Där ser du vad lyssnaren får tillgång till.
5. Se kommande hämtningar i `data/state/due/global/`. Den aktuella tidpunkten per flöde finns under `data/state/feeds/global/`.

**Säkerhetskopiera `data/archive/`, `data/indexes/` och `data/state/` tillsammans.** Publicera bara de färdiga webbplatserna. Provbygget ersätts när du kör exemplet igen.

Den äldre [SQLite-modulen](../echopress/db.py) går att använda i egna Python-skript. Den måste aktiveras uttryckligen och synkroniseras inte automatiskt med filarkivet. [Testa SQLite i en tillfällig fil](local-archive.md#sqlite-for-python-scripts) eller [läs arkivet från Python](local-archive.md#follow-one-show-from-rss-to-html).

## Knep för större kataloger

Kör kommandona i projektmappen efter att du har byggt en egen katalog med riktiga flöden.

| Uppgift | Kommando eller fil |
| --- | --- |
| Lägg in saknade flöden i kön | `make feeds-bootstrap-due-if-needed SITE=se` |
| Se hur många flöden som ska läsas | `make feeds-due-stats` |
| Läs upp till 25 flöden som står på tur | `make feeds-ingest SITE=se BATCH_LIMIT=25 PER_PODCAST=3` |
| Förhandsgranska städning av gamla köposter | `make feeds-due-compact DRY_RUN=1` |
| Kontrollera vilka ljudlänkar som står på tur utan att anropa utgivarna | `make media-health-dry-run SITE=se LIMIT=5` |
| Rätta RSS-adress, uteslut en podd eller markera en podd som uppdateras ofta | [Inställningarna för Sverige](../site/config/) |

Kön är gemensam för alla länder. EchoPress använder ETag och Last-Modified när utgivaren stöder det. En server som svarar 304 sparar en ny nedladdning. Nya eller särskilt aktiva flöden kan kontrolleras efter en timme. För vilande poddar kan det dröja 30 dagar.

För att uppdatera en kategori, kör följande steg.

```sh
make archive-update-partial SITE=se GENRES=nyheter GENRE_LIMIT=5 PER_PODCAST=3
make current-export-from-chart-update SITE=se
make pages-from-chart-update SITE=se
make build
```

För nya avsnitt mellan sidbyggen kan du publicera uppdaterade JSON-filer. Börja med `make api-export-seed SITE=se` och publicera grundversionen. Efter nästa ändring skapar `make api-export-dirty-stage SITE=se` en lista över berörda filer. Kör `make api-export-commit SITE=se` först när uppladdningen har lyckats. Om du behöver avbryta finns `make api-export-abort SITE=se`. [Fler exempel och detaljer om lagringen](local-archive.md#recipes).
