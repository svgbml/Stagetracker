# Stage- & vacaturetracker

**[Open de app → svgbml.github.io/Stagetracker](https://svgbml.github.io/Stagetracker/)**

Persoonlijke tracker voor stageplekken (jaar 3 + afstudeerstage), bijbanen en vacatures in forensische en biomedische labs. Statische web-app: één `index.html`, geen server of build nodig. Een dagelijkse scan op GitHub vult de lijst aan.

## Functies
Indeling als een mailprogramma: mappen links, lijst in het midden, leesvenster rechts.

- **Mappen per status**: Nieuw (vondsten van de automatische scan, vet = ongelezen; de app haalt nieuwe vondsten zelf op bij openen en elke 10 minuten), Interesse, Verstuurd, Gesprek, Resultaat, Genegeerd, Alles. Sleep een plek op een map om de status te wijzigen.
- **Labels** per soort: Stage jaar 3, Afstudeerstage, Bijbaan, Vacature, Open sollicitatie.
- **Zoeken op het web** (`Z`): kies soort, richting, plaats en trefwoorden en open direct gerichte zoekopdrachten op Google Jobs, Indeed, LinkedIn, Werken voor Nederland, NFI, Magnet.me, Nationale Vacaturebank, AcademicTransfer en ziekenhuizen in de regio. Gevonden plek? Plak de link en voeg hem toe aan *Nieuw*. Eigen bronnen (Instellingen) verschijnen hier ook; `{q}` in de URL wordt de zoekopdracht.
- **Lijst of pijplijn**: compacte lijst (triage) of kolommen Interesse → Verstuurd → Gesprek → Resultaat (slepen).
- **Kaart** (`V`): dezelfde map en filters als de lijst, met een stip per plaats. Grootte = aantal plekken, kleur = reistijd vanaf Tilburg. Klik op een plaats voor de plekken daar en een link naar de OV-route in Google Maps.
- **Leesvenster**: alle gegevens direct bewerkbaar, contactpersoon, cv-/briefversie, notities en tijdlijn.
- **Sollicitatiemail** (`M`): maakt een concept uit je eigen sjabloon en de gegevens van de vacature. Je opent het in Gmail of je mailprogramma, of kopieert de tekst. De app verstuurt zelf niets.
- **Gesprek voorbereiden** (`G`): één blad per bedrijf met afspraak, notities, eigen voorbeelden per techniek, vragen met ruimte voor je antwoord en wat je meeneemt. Afdrukken en kopiëren kan; de afspraak gaat mee in de agenda-export. De vragenlijst is van Stagetracker zelf.
- **Volgende actie** per plek met datum, *Gedaan* en *+3 dagen*. Smart-mappen *Te laat* en *Deze week*. 
- **Opvolgen**: na *Verstuurd* komt er een herinnering voor een opvolgmail, standaard na 10 dagen en nooit in het weekend, hooguit twee keer (instelbaar). Is hij aan de beurt, dan staat er een balk boven de lijst en een aantal bij *Opvolgen*. Het concept komt uit een eigen sjabloon; ook deze mail verstuur je zelf. De app geeft geen melding als hij dicht is: zet de herinnering daarvoor met één klik in Google Agenda of exporteer de `.ics`.
- **Filterbalk** (`F`): soort, sector, plaats, reistijd, deadline, toegevoegd en bron, met aantallen per keuze. Combineren kan, ook in de pijplijn. Verlopen en offline vacatures zijn standaard verborgen.
- **Opgeslagen zoekopdrachten**: bewaar een combinatie van zoektekst en filters; ze staan links in het menu.
- **Zoekbalk**: `PCR -senior "den haag"`. Een woord met `-` ervoor wordt uitgesloten. Filters typen kan ook: `label:afstuderen status:gesprek plaats:breda sector:forensisch bron:laboratorium.nl deadline:<30d reistijd:<60`.
- **Bulkacties**: selecteer meerdere plekken → gelezen, status, label of negeren.
- **Sneltoetsen**: `J`/`K` navigeren, `X` selecteren, `E` negeren, `1`–`5` status, `U` ongelezen, `M` mail, `G` gesprek, `N` nieuw, `V` lijst/pijplijn/kaart, `F` filters, `/` zoeken, `?` overzicht.
- **Agenda**: export van deadlines en volgende acties als `.ics` (meldingen 3 en 1 dag vooraf) voor Google Agenda.
- **Data** in de browser (localStorage). Export/import JSON en export CSV via Instellingen. Data uit v1 wordt automatisch omgezet.

## Gebruiken
1. Zet de bestanden in een GitHub-repo.
2. *Settings → Pages → Deploy from branch* → `main` / root.
3. Open https://svgbml.github.io/Stagetracker/.

Lokaal openen (`index.html` dubbelklikken) werkt ook, alleen laadt de inbox dan niet automatisch — gebruik *Scanbestand handmatig laden…*.

> Let op: als de repo publiek is, is `data/gevonden.json` ook publiek. Je eigen sollicitaties staan alleen in je browser, niet in de repo.

## Dagelijkse scan
`.github/workflows/scan.yml` draait elke dag `scan/scan.py` op GitHub Actions: om 06:23, en later op de dag nog twee keer voor bronnen die nog niet gelukt zijn (wintertijd: 11:41 en 17:52). Er komt geen AI, API-sleutel of eigen computer aan te pas.

1. Per site in `scan/bronnen.json` leest het script eerst `robots.txt` en daarna de sitemap. Weigert een site automatische bezoekers, dan slaat de scan die site over.
2. Nieuwe vacaturepagina's worden geopend, met minstens 2 seconden ertussen (of langer als de site dat vraagt).
3. Vaste regels bovenin `scan/scan.py` bepalen of een functie past: een labfunctie, niet alleen mbo/mlo, en geen uitgesloten functie (bijv. PhD, arts, data-analist).
4. Het resultaat komt in `data/gevonden.json`. Vondsten verdwijnen 30 dagen na hun deadline of nadat de pagina offline ging.

De status per bron staat in de app onder *Nieuw → Laatste scan*. Direct starten: *Actions → Vacaturescan → Run workflow*. Een site toevoegen: zet naam, startadres en het pad van de vacaturepagina's (regex) in `scan/bronnen.json`.

De reistijd is een schatting uit de hemelsbrede afstand tot Tilburg. De regels lezen geen context; controleer de eisen altijd op de vacaturepagina.

Testen: `python3 -m unittest discover -s scan` en `python3 scan/scan.py --droog` (slaat niets op).

## Reistijd en kaart
De reistijd is een schatting uit de hemelsbrede afstand tot Tilburg, geen echte dienstregeling. Een reistijd die je zelf invult, gaat voor.

`data/kaart.json` bevat de provinciegrenzen en de coördinaten van ruim 1100 plaatsen. Bronnen: provinciegrenzen 2025 van het CBS, via [cartomap/nl](https://github.com/cartomap/nl); plaatsen van [GeoNames](https://www.geonames.org/) (CC BY 4.0), via [all-the-cities](https://www.npmjs.com/package/all-the-cities) (MIT). De kaart laadt geen kaartdienst van buiten.

## Formaat `data/gevonden.json`
```json
{
  "bijgewerkt": "2026-11-21",
  "vondsten": [
    {
      "organisatie": "Voorbeeldlab",
      "functie": "Stagiair DNA-analyse",
      "soort": "Stage jaar 3",
      "sector": "Forensisch",
      "locatie": "Den Haag",
      "reistijd": 85,
      "deadline": "2026-12-15",
      "link": "https://...",
      "notities": "Korte samenvatting",
      "gevondenOp": "2026-11-21"
    }
  ]
}
```
`soort`: `Stage jaar 3`, `Afstudeerstage`, `Bijbaan`, `Vacature (na afstuderen)`, `Open sollicitatie`.
`sector`: `Forensisch`, `Ziekenhuislab`, `Onderzoeksinstituut`, `Universiteit`, `Industrie / farma`, `Overheid`, `Overig`.
