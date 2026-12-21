---
title: EchoPress – Bygg en flerspråkig poddkatalog med öppen källkod
description: Bygg en poddkatalog med Python och Hugo. Prova Podrin, skapa ett eget tema och publicera på fem språk från en lokal databas. Av Johan Caripson.
layout: project
params:
  lang: sv
  label: Öppen källkod · Python + Hugo
  headline: Bygg din egen
  subject: poddkatalog.
  lead: EchoPress samlar topplistor och RSS-flöden i en lokal databas. Välj ett tema och bygg sökbara poddsajter på fem språk från samma katalog.
  try: Prova Podrin
  start: Kom igång
  demoTitle: Populärt i Sverige
  featured: I demon just nu
  view: Visa alla poddar
  process: En lokal databas för alla sajter
  steps:
    - title: Ett flöde, en podd
      text: En podd kan ligga på både den svenska och den amerikanska topplistan. EchoPress känner igen RSS-adressen och sparar podden en gång. Varje land har sin egen placering och historik.
    - title: Öppna arkivet i en texteditor
      text: I data/archive/ ligger poddar och avsnitt som JSON och JSONL. Du kan läsa det senaste innehållet, följa nya avsnitt och se vad som ändrades vid varje körning.
    - title: Publicera utan databasserver
      text: Hugo bygger sidor, sökindex och sidkartor. Nya avsnitt kan hämtas från små JSON-filer. Om en fil saknas kan besökaren fortfarande läsa den statiska sidan.
  install: Kör lokalt
  prerequisites: Installera Python 3.11 eller senare, Hugo Extended 0.148.2, Git och Make. Välj mellan den svenska demon med riktiga flöden och ett lokalt exempel med fem språk. Båda fungerar utan API-nycklar.
  docs: Läs installationsguiden
  note: Öppna den lokala demon
  contribute: Bidra
---
