# MBO College Westpoort (ROC van Amsterdam) — Interactieve Micro-Oefengames Technisch Tekenen

Contextrijke, interactieve micro-oefengames voor studenten **Technisch tekenen** op **MBO College Westpoort (ROC van Amsterdam)**, ontwikkeld op basis van het landelijke kwalificatiedossier en de actuele NEN-/ISO-/IEC-/BBL-vaknormen.

## 1. Opleidingskader (Kwalificatiedossier)

- **Kwalificatiedossier:** Technisch tekenen (`Crebonr. 23123`, geldig vanaf `01-08-2015`)
- **Opleidingsdomein:** Techniek en procesindustrie (`Crebonr. 79020`)
- **Basisdeel:** `B1-K1` (*Tekent een product of installatie*: `W1 t/m W4`)
- **Profielen (MBO niveau 3 & 4):**
  - **P1** — Tekenaar werktuigbouw (`Crebonr. 25315`, niveau 3)
  - **P2** — Tekenaar werktuigkundige installaties (`Crebonr. 25316`, niveau 3)
  - **P3** — Tekenaar constructeur (`Crebonr. 25312`, niveau 4)
  - **P4** — Tekenaar ontwerper elektrotechniek (`Crebonr. 25313`, niveau 4)
  - **P5** — Tekenaar ontwerper werktuigkundige installaties (`Crebonr. 25314`, niveau 4)

---

## 2. Overzicht van alle 7 GitHub Pages-bestanden

Alle gepubliceerde oefeningen staan in de map `docs/` en worden gehost via GitHub Pages op `https://meuwsene-rocva.github.io/KD-Technisch-Tekenen-2015/`:

| # | Onderdeel | Niveau | KD-koppeling | Live GitHub Pages-URL |
|---|---|---|---|---|
| 0 | **Totaalbestand (Keuzemenu alle 6 oefeningen)** | Basis t/m Examen | `B1-K1` + `P1–P5` | https://meuwsene-rocva.github.io/KD-Technisch-Tekenen-2015/index.html |
| 1 | **Oefening 1 — Tekenkamer: Europese Projectie, Lijnsoorten & Onderhoek** | Basis | `B1-K1-W1`, `B1-K1-W2` | https://meuwsene-rocva.github.io/KD-Technisch-Tekenen-2015/oefening-1-europese-projectie.html |
| 2 | **Oefening 2 — Maatvoering, Oppervlakteruwheid & ISO-Passingen** | Basis+ | `B1-K1-W2`, `P1-K1-W1`, `P3-K1-W2` | https://meuwsene-rocva.github.io/KD-Technisch-Tekenen-2015/oefening-2-maatvoering-passingen.html |
| 3 | **Oefening 3 — Elektrotechnische Installatietekening & Eendraadsschema** | Gevorderd | `B1-K1-W2`, `P4-K1-W1`, `P4-K1-W2`, `P4-K1-W3` | https://meuwsene-rocva.github.io/KD-Technisch-Tekenen-2015/oefening-3-elektrotechniek-eendraadsschema.html |
| 4 | **Oefening 4 — BIM-Coördinatie: W-Installatie, Afschot & Sparingstekening** | Gevorderd | `B1-K1-W1`, `P2-K1-W1/W2`, `P5-K1-W1/W2/W3` | https://meuwsene-rocva.github.io/KD-Technisch-Tekenen-2015/oefening-4-bim-coordinatie-w-installatie.html |
| 5 | **Oefening 5 — Samenstellingstekening, Positienummers & Stuklijst (BOM)** | Gevorderd+ | `B1-K1-W3`, `P1-K1-W2`, `P3-K1-W2` | https://meuwsene-rocva.github.io/KD-Technisch-Tekenen-2015/oefening-5-samenstelling-stuklijst.html |
| 6 | **Oefening 6 — Praktijkexamen: Eindcontrole, Revisiebeheer & Vrijgave** *(incl. Certificaat bij ≥ 80%)* | Praktijkexamen | `B1-K1-W4` + integratie `B1-K1-W1 t/m W3` | https://meuwsene-rocva.github.io/KD-Technisch-Tekenen-2015/oefening-6-praktijkexamen-vrijgave.html |

---

## 3. Insluiten in Canvas ELO (`<iframe>`-handleiding voor docenten)

- Elke losse oefening (`oefening-1-*.html` t/m `oefening-6-*.html`) is **vergrendeld** zonder navigatie naar andere oefeningen of het keuzemenu, zodat je elke opdracht afzonderlijk in een Canvas-module kunt opnemen.
- Voeg altijd **`?embed=true`** toe aan de URL. Daarnaast detecteert elke pagina automatisch of deze in een `<iframe>` draait en verbergt dan de footer en overbodige buitenranden.
- Plak de embedcode in Canvas via de knop **`</>` (HTML-editor)** van een pagina of opdracht.

Voorbeeld Canvas `<iframe>`-code (Oefening 1):

```html
<iframe src="https://meuwsene-rocva.github.io/KD-Technisch-Tekenen-2015/oefening-1-europese-projectie.html?embed=true" title="Oefening 1: Europese Projectie, Lijnsoorten & Onderhoek — MBO College Westpoort" width="100%" height="920" style="border: 0; border-radius: 8px;" loading="lazy" allowfullscreen></iframe>
```

**Aandachtspunten voor Canvas RCE:**
- Gebruik altijd een vaste pixelhoogte (`height="920"`, of `height="960"` voor `index.html` en Oefening 6) — nooit `height="100%"` of `height="auto"` (Canvas krimpt dat naar 150 px).
- Voeg **geen `sandbox`-attribuut** toe, zodat `Printen / Opslaan als PDF` (certificaat Oefening 6) en geluidsfeedback (Web Audio API) ongestoord blijven werken.
- Alle URL's gebruiken `https://`, zodat Canvas de ingesloten pagina's niet blokkeert vanwege mixed content.

---

## 4. Didactische & Technische kenmerken

- **100% zelfstandige HTML-bestanden** in `docs/`: Tailwind CSS v3 via CDN, realistische inline SVG-werktekeningen, inline vanilla JavaScript, subtiele Web Audio API-geluidsfeedback (met dempknop `Geluid aan/uit`) en het officiële ROCvA-logo inline als base64 data-URI. Geen build-stap of losse afbeeldingen nodig.
- **Actief leren met normgerichte vakfeedback:** directe uitleg bij fouten op basis van o.a. `NEN-ISO 5456-2`, `ISO 128-2` (v/h `ISO 128-24`), `NEN-EN-ISO 7200`, `ISO 5455`, `ISO 2768-mK`, `NEN-ISO 129-1`, `ISO 21920-1` (v/h `ISO 1302`), `NEN-EN-ISO 286-2`, `NEN 1010`, `NEN 1006`, `NEN 3215`, `BBL`, `ISO 6433`, `ISO 7573` en `NEN-EN-ISO 2553`.
- **Laptop- én iPad-/tablet-proof:** tik-om-te-selecteren en tik-om-te-plaatsen (geen drag-and-drop-blokkades op iPadOS), klik- en tikvlakken `≥ 44×44 px`, geen kerninformatie achter hover-only tooltips en Nederlandse decimaalinvoer met zowel komma (`,`) als punt (`.`).

---

## 5. Lokaal bekijken (Preview)

Open een HTML-bestand in `docs/` direct in de browser, of start een lokale webserver vanuit de repository-root:

```bash
python3 -m http.server 8000 --directory docs
```

Open daarna in de browser:
- `http://localhost:8000/oefening-1-europese-projectie.html`
- `http://localhost:8000/oefening-1-europese-projectie.html?embed=true` (Canvas-embedmodus)
- `http://localhost:8000/oefening-2-maatvoering-passingen.html`
- `http://localhost:8000/index.html` (Totaalbestand met keuzemenu)
