#!/usr/bin/env python3
"""Zelfstandige vacaturescan voor Stagetracker (alleen Python-standaardbibliotheek).

Per bron: robots.txt lezen -> sitemap lezen -> nieuwe vacaturepagina's openen ->
regels toepassen -> data/gevonden.json bijwerken. Er komt geen AI aan te pas.
"""
import argparse
import concurrent.futures
import datetime as dt
import functools
import gzip
import hashlib
import html
import json
import math
import pathlib
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
AGENT = "Stagetracker-scan"
MAX_BYTES = 12_000_000
MAX_SITEMAPS = 40
MIN_WACHT, MAX_WACHT = 2, 30  # seconden tussen verzoeken aan dezelfde site
HERKANS_NA = 30


# ---------- regels: wat past bij hbo-BML ----------
LAB = re.compile(r"laborator|laborant|\blabs?\b|analist|technician|forensi|microbiolog|moleculair|molecular|biochem|"
                 r"histolog|cytolog|patholog|hematolog|toxicolog|celkweek|cell culture|\bDNA\b|\bPCR\b|klinische chemie|"
                 r"biomedi|life science|\bHPLC\b|\bLC-?MS\b|immunolog|virolog|genetica|sequencing", re.I)
TITEL = re.compile(r"laborator|laborant|\blab\b|analist|analyst|technician|forensi|microbiolog|moleculai?r|biochem|"
                   r"histolog|cytolog|patholog|toxicolog|\bDNA\b|\bHLO\b|\bBML\b|biomedi|life science|virolog|"
                   r"sectie-assistent|weefsel|validation specialist", re.I)
# Zo'n titel is op zichzelf al duidelijk een labfunctie, ook bij een korte tekst.
STERK = re.compile(r"\bHLO\b|\bBML\b|laboratori|(chemisch|microbiologisch|moleculair|biologisch|medisch|cytologisch|histologisch) analist|"
                   r"microbiolog|histolog|cytolog|toxicolog|moleculaire (bio|diagn|patho)", re.I)
STAGE = re.compile(r"\bstages?\b|\w*stage\b|stagiair|\bintern(ship)?s?\b", re.I)
AFSTUDEER = re.compile(r"afstudeer|graduation|\bthesis\b", re.I)
BIJBAAN = re.compile(r"bijbaan|studentenbaan|student-assistent|werkstudent|zaterdaghulp", re.I)
HBO = re.compile(r"\bhbo\b|\bhlo\b|\bbml\b|hbo-|hlo-|bachelor|\bbsc\b|\bhoger laboratorium", re.I)
MBO = re.compile(r"\bmbo\b|\bmlo\b|mbo-|mlo-", re.I)
NIET = re.compile(r"\bph\.?d\b|promovend|post-?doc|hoogleraar|professor|\barts\b|arts-|docent|manager|teamleider|"
                  r"teamlead|\bhoofd\b|klinisch chemicus|klinisch moleculair|verpleeg|vrijwillig|patiëntenraad|"
                  r"data.?anal|business|financ|functioneel|informatie.?anal|security|cyber|marketing|\bsales\b|"
                  r"\btax\b|\bquant\b|investment|startup|psychiat|psycholo|therapeut|behandelaar|\bKYC\b|supply chain|maintenance|electronics|verkeer|radiodiag|radiolog|"
                  r"hartfunctie|hartkathet|\bMRI\b|\ban?ios\b|\bmbo\b|accountmanager|\bIT\b|consultant|engineer|inkoop|recruit|controller|credit|risk|\bSOC\b|software|developer", re.I)
TECHNIEK = ["PCR", "qPCR", "DNA", "RNA", "NGS", "sequencing", "HPLC", "LC-MS", "GC-MS", "celkweek", "ELISA",
            "flowcytometrie", "immunohistochemie", "microscopie", "histologie", "cytologie", "toxicologie",
            "forensisch", "GMP", "ISO 15189", "ISO 17025"]
SECTOR = [
    ("Forensisch", r"forensi|\bNFI\b|verilabs"),
    ("Ziekenhuislab", r"ziekenhuis|\bumc|umc\b|\bMC\b|medisch centrum|gasthuis|pathan|symbiant|microvida|pamm|"
                      r"diagnosti|unilabs|sanquin|radboudumc|\bLUMC\b|kliniek|antoni van leeuwenhoek"),
    ("Universiteit", r"universi|hogeschool"),
    ("Overheid", r"\bRIVM\b|\bNVWA\b|politie|ministerie|gemeente|waterschap|rijks"),
    ("Onderzoeksinstituut", r"institu|\bKNAW\b|\bTNO\b|hubrecht|hartwig|onderzoekcentrum|naturalis"),
    ("Industrie / farma", r"pharma|farma|biotech|\bB\.?V\b|\bN\.?V\b|\bMSD\b|organon|janssen|eurofins|dsm|healthcare|bioscience"),
]
# plaats: (lat, lon). Reistijd is een schatting uit de hemelsbrede afstand tot Tilburg.
PLAATS = {
    "tilburg": (51.56, 5.09), "breda": (51.59, 4.78), "eindhoven": (51.44, 5.48), "'s-hertogenbosch": (51.69, 5.30),
    "den bosch": (51.69, 5.30), "oss": (51.77, 5.52), "boxmeer": (51.65, 5.95), "helmond": (51.48, 5.66),
    "veldhoven": (51.42, 5.40), "roosendaal": (51.53, 4.46), "bergen op zoom": (51.49, 4.29), "waalwijk": (51.68, 5.07),
    "rotterdam": (51.92, 4.48), "schiedam": (51.92, 4.40), "vlaardingen": (51.91, 4.34), "dordrecht": (51.81, 4.67),
    "den haag": (52.08, 4.31), "'s-gravenhage": (52.08, 4.31), "the hague": (52.08, 4.31), "rijswijk": (52.04, 4.33),
    "delft": (52.01, 4.36), "gouda": (52.02, 4.71), "leiden": (52.16, 4.49), "leiderdorp": (52.16, 4.53),
    "zoetermeer": (52.06, 4.49), "utrecht": (52.09, 5.12), "nieuwegein": (52.03, 5.08), "bunnik": (52.07, 5.20), "schiphol": (52.31, 4.76), "woerden": (52.09, 4.88),
    "houten": (52.03, 5.17), "barneveld": (52.14, 5.58), "doetinchem": (51.97, 6.29), "uden": (51.66, 5.62),
    "tiel": (51.89, 5.43), "gorinchem": (51.83, 4.97), "purmerend": (52.50, 4.96), "zaandam": (52.44, 4.83), "bilthoven": (52.13, 5.20),
    "zeist": (52.09, 5.23), "amersfoort": (52.16, 5.39), "hilversum": (52.22, 5.18), "amsterdam": (52.37, 4.90),
    "amstelveen": (52.30, 4.86), "hoofddorp": (52.31, 4.69), "haarlem": (52.38, 4.64), "beverwijk": (52.48, 4.66),
    "alkmaar": (52.63, 4.75), "hoorn": (52.64, 5.06), "almere": (52.37, 5.22), "lelystad": (52.52, 5.47),
    "nijmegen": (51.84, 5.86), "arnhem": (51.98, 5.91), "ede": (52.04, 5.67), "wageningen": (51.97, 5.67),
    "apeldoorn": (52.21, 5.97), "zutphen": (52.14, 6.20), "deventer": (52.26, 6.16), "zwolle": (52.52, 6.09),
    "enschede": (52.22, 6.89), "hengelo": (52.27, 6.79), "almelo": (52.36, 6.66), "assen": (52.99, 6.56),
    "emmen": (52.79, 6.90), "groningen": (53.22, 6.57), "leeuwarden": (53.20, 5.80), "heerenveen": (52.96, 5.92),
    "venlo": (51.37, 6.17), "roermond": (51.19, 5.99), "sittard": (51.00, 5.87), "geleen": (50.97, 5.83),
    "heerlen": (50.89, 5.98), "maastricht": (50.85, 5.69), "middelburg": (51.50, 3.61), "goes": (51.50, 3.89),
    "vlissingen": (51.44, 3.57), "terneuzen": (51.33, 3.83), "yerseke": (51.49, 4.05), "naaldwijk": (51.99, 4.21),
}
MAAND = {m: i + 1 for i, m in enumerate("jan feb maa apr mei jun jul aug sep okt nov dec".split())}
MAAND.update({"mrt": 3, "mar": 3, "may": 5, "oct": 10})


def tekst(h):
    h = re.sub(r"(?is)<(script|style|noscript|nav|footer|header)\b.*?</\1>", " ", h or "")
    h = re.sub(r"(?s)<[^>]+>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(h)).strip()


def kort(v, n=160):
    return tekst(html.unescape(str(v or "")))[:n].strip()


def datum(v):
    """ISO of Nederlandse datum -> YYYY-MM-DD, anders leeg."""
    v = str(v or "").strip()
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", v)
    delen = tuple(map(int, m.groups())) if m else None
    if not delen:
        m = re.search(r"\b(\d{1,2})\s+([a-z]{3})[a-z]*\.?\s+(\d{4})", v, re.I)
        if m and m[2].lower() in MAAND:
            delen = (int(m[3]), MAAND[m[2].lower()], int(m[1]))
    if not delen:
        m = re.search(r"\b(\d{1,2})[-/](\d{1,2})[-/](\d{4})\b", v)
        delen = (int(m[3]), int(m[2]), int(m[1])) if m else None
    try:
        return dt.date(*delen).isoformat() if delen else ""
    except ValueError:
        return ""


@functools.cache
def kaartplaatsen():
    """Alle plaatsen van de kaart. Alleen voor een plaatsveld: namen als Best en Echt zijn in lopende tekst gewone woorden."""
    return json.loads((pathlib.Path(__file__).parent.parent / "data" / "kaart.json").read_text("utf-8"))["plaatsen"]


def reistijd(plaats, geo=None):
    p = (plaats or "").lower()
    punt = geo
    if not punt:
        treffers = [k for k in PLAATS if re.search(r"(?<![\w-])" + re.escape(k) + r"(?!\w)", p)]
        punt = PLAATS[max(treffers, key=len)] if treffers else kaartplaatsen().get(re.split(r"[(,/]", p)[0].strip())
    if not punt:
        return ""
    dy = (punt[0] - 51.56) * 111.2
    dx = (punt[1] - 5.09) * 111.2 * math.cos(math.radians(51.8))
    km = math.hypot(dx, dy)
    return max(15, int(round((20 + min(km, 100) + max(0, km - 100) * 0.7) / 5) * 5)) if km < 350 else ""


def jobposting(pagina):
    """Eerste schema.org JobPosting uit de JSON-LD van een pagina."""
    def zoek(x):
        if isinstance(x, list):
            return next((r for r in map(zoek, x) if r), None)
        if isinstance(x, dict):
            t = x.get("@type")
            if t == "JobPosting" or isinstance(t, list) and "JobPosting" in t:
                return x
            return next((r for r in map(zoek, x.values()) if r), None)
        return None
    for blok in re.findall(r"(?is)<script[^>]*application/ld\+json[^>]*>(.*?)</script>", pagina):
        try:
            r = zoek(json.loads(blok.strip(), strict=False))
        except ValueError:
            continue
        if r:
            return r
    return None


def eerste(x):
    return (x[0] if x else {}) if isinstance(x, list) else x


def lees_vacature(pagina, bron):
    """Ruwe velden uit een vacaturepagina; None als er geen titel is."""
    jp, body = jobposting(pagina), tekst(pagina)
    if jp:
        org = eerste(jp.get("hiringOrganization") or {})
        loc = eerste(jp.get("jobLocation") or {})
        loc = loc if isinstance(loc, dict) else {"address": loc}
        adres = eerste(loc.get("address") or {})
        plaats = adres.get("addressLocality") if isinstance(adres, dict) else adres
        geo = eerste(loc.get("geo") or {})
        try:
            geo = (float(geo["latitude"]), float(geo["longitude"]))
            geo = geo if 50 < geo[0] < 54 and 3 < geo[1] < 8 else None
        except (KeyError, TypeError, ValueError):
            geo = None
        omschrijving = tekst(html.unescape(" ".join(str(jp.get(k) or "") for k in
                             ("description", "educationRequirements", "qualifications", "experienceRequirements"))))
        return {"titel": kort(jp.get("title")), "organisatie": kort(org.get("name") if isinstance(org, dict) else org, 90),
                "plaats": kort(plaats, 60), "geo": geo, "deadline": datum(jp.get("validThrough")),
                "geplaatst": datum(jp.get("datePosted")), "tekst": omschrijving if len(omschrijving) > 200 else body}
    m = re.search(r"(?is)<h1[^>]*>(.*?)</h1>", pagina)
    titel = kort(m[1]) if m else ""
    if not titel:
        return None
    m = re.search(r"(?i)(?:sluitingsdatum|deadline|reageer (?:voor|uiterlijk)|solliciteer (?:voor|uiterlijk)|sluit op)"
                  r"\W{0,5}(?:\w+\W+){0,3}?(\d{1,2}[ /-]\w+\.?[ /-]\d{4})", body)
    return {"titel": titel, "organisatie": "", "plaats": "", "geo": None, "deadline": datum(m[1]) if m else "",
            "geplaatst": "", "tekst": body}


def beoordeel(v):
    """(past, reden, soort)."""
    titel, body = v["titel"], v["tekst"]
    if NIET.search(titel):
        return False, "functie uitgesloten", ""
    stage = bool(STAGE.search(titel))
    if not (TITEL.search(titel) or stage or BIJBAAN.search(titel)):
        return False, "geen labfunctie", ""
    if not STERK.search(titel) and len({t.lower() for t in LAB.findall(titel + " " + body)}) < (3 if stage else 2):
        return False, "te weinig labtermen", ""
    if not HBO.search(titel + " " + body) and (stage or MBO.search(titel + " " + body)):
        return False, "geen hbo-niveau genoemd", ""
    if stage or AFSTUDEER.search(titel):
        return True, "", "Afstudeerstage" if AFSTUDEER.search(titel + " " + body) else "Stage jaar 3"
    return True, "", "Bijbaan" if BIJBAAN.search(titel) else "Vacature (na afstuderen)"


def notitie(v):
    delen = []
    m = re.search(r"\b(\d{1,2})(?:\s*(?:-|–|tot|/|en)\s*(\d{1,2}))?\s*(?:uur|uren)\b(?:\s*per week)?", v["titel"] + " " + v["tekst"], re.I)
    if m and 4 <= int(m[1]) <= 40:
        delen.append(f"{m[1]}–{m[2]} uur" if m[2] else f"{m[1]} uur")
    tech = [t for t in TECHNIEK if re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", v["tekst"], re.I)][:5]
    if tech:
        delen.append("genoemd: " + ", ".join(tech))
    if not HBO.search(v["titel"] + " " + v["tekst"]):
        delen.append("opleidingsniveau niet genoemd")
    if v["geplaatst"]:
        delen.append("geplaatst " + v["geplaatst"])
    return "Automatisch gevonden" + (" · " + " · ".join(delen) if delen else "") + ". Controleer de eisen op de pagina."


def maak_vondst(v, soort, link, bron, vandaag):
    org = v["organisatie"] or bron.get("organisatie") or bron["naam"]
    plaats = v["plaats"] or bron.get("plaats", "")
    if not plaats:  # plaatsnaam uit de titel of link, bijv. .../analist-histologie-rotterdam/
        bekend = f"{v['titel']} {urllib.parse.urlsplit(link).path.replace('-', ' ')}".lower()
        plaats = next((p.title() for p in PLAATS if re.search(rf"(?<!\w){re.escape(p)}(?!\w)", bekend)), "")
    sector = next((s for s, r in SECTOR if re.search(r, org, re.I)), None) or \
        ("Forensisch" if re.search("forensi", v["titel"], re.I) else "Overig")
    return {"organisatie": org, "functie": v["titel"], "soort": soort, "sector": sector, "locatie": plaats,
            "reistijd": reistijd(plaats, v["geo"]), "deadline": v["deadline"], "link": link, "notities": notitie(v),
            "gevondenOp": vandaag, "bron": bron["naam"]}


# ---------- netwerk ----------
class Robots:
    """robots.txt volgens RFC 9309: langste regel wint, met * en $."""
    def __init__(self, inhoud):
        self.sitemaps, groepen, agents, vorige_agent = [], {}, [], False
        for regel in inhoud.splitlines():
            sleutel, _, waarde = regel.split("#")[0].partition(":")
            sleutel, waarde = sleutel.strip().lower(), waarde.strip()
            if sleutel == "sitemap":
                self.sitemaps.append(waarde)
            elif sleutel == "user-agent":
                agents = agents if vorige_agent else []
                agents.append(waarde.lower())
                groepen.setdefault(waarde.lower(), [])
                vorige_agent = True
            elif sleutel in ("allow", "disallow", "crawl-delay"):
                vorige_agent = False
                for a in agents:
                    groepen[a].append((sleutel, waarde))
        regels = groepen.get(AGENT.lower(), groepen.get("*", []))
        self.regels = [r for r in regels if r[0] != "crawl-delay" and r[1]]
        try:
            self.wacht = max([float(w) for s, w in regels if s == "crawl-delay"] or [0])
        except ValueError:
            self.wacht = MAX_WACHT

    def mag(self, url):
        d = urllib.parse.urlsplit(url)
        pad, beste = (d.path or "/") + (f"?{d.query}" if d.query else ""), (-1, True)
        for soort, patroon in self.regels:
            r = re.escape(patroon).replace(r"\*", ".*")
            r = r[:-2] + "$" if r.endswith(r"\$") else r
            if re.match(r, pad):
                beste = max(beste, (len(patroon), soort == "allow"))
        return beste[1]


_alle_adressen = socket.getaddrinfo


def _ipv4(host, poort, familie=0, *rest, **kw):
    """GitHub-runners hebben geen IPv6; anders verbergt 'Network is unreachable' de echte fout."""
    return _alle_adressen(host, poort, socket.AF_INET, *rest, **kw)


class Verboden(Exception):
    pass


class Site:
    def __init__(self, start):
        self.start, self.host, self.laatst, self.robots = start, urllib.parse.urlsplit(start).hostname, 0, None
        try:
            self.robots = Robots(self._robots().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code not in (404, 410):  # onbereikbaar of geweigerd: niet scannen
                raise Verboden(f"robots.txt niet leesbaar (HTTP {e.code})") from e
            self.robots = Robots("")
        if self.robots.wacht > MAX_WACHT:
            raise Verboden(f"site vraagt {self.robots.wacht:.0f} s tussen verzoeken")

    def _robots(self):
        url = urllib.parse.urljoin(self.start, "/robots.txt")
        try:
            return self._haal(url)
        except urllib.error.HTTPError:
            raise
        except OSError:  # geen verbinding: na een halve minuut één keer opnieuw
            time.sleep(HERKANS_NA)
            return self._haal(url)

    def eigen(self, url):
        d = urllib.parse.urlsplit(url)
        kaal = lambda h: (h or "").removeprefix("www.")
        return d.scheme == "https" and kaal(d.hostname) == kaal(self.host)

    def _haal(self, url):
        pauze = max(MIN_WACHT, self.robots.wacht if self.robots else 0) - (time.monotonic() - self.laatst)
        if self.laatst and pauze > 0:
            time.sleep(pauze)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT + "/1.0", "Accept-Language": "nl,en;q=0.5"})
            with urllib.request.urlopen(req, timeout=30) as r:
                if not self.eigen(r.geturl()):
                    raise Verboden("doorverwezen naar een andere site")
                data = r.read(MAX_BYTES)
        finally:
            self.laatst = time.monotonic()
        return gzip.decompress(data)[:MAX_BYTES * 5] if data[:2] == b"\x1f\x8b" else data

    def haal(self, url):
        if not self.eigen(url) or not self.robots.mag(url):
            raise Verboden("niet toegestaan door robots.txt")
        return self._haal(url)

    def sitemap_urls(self):
        """{url: lastmod} uit alle sitemaps van de site."""
        rij, gezien, uit, fouten = list(self.robots.sitemaps) or [urllib.parse.urljoin(self.start, "/sitemap.xml")], set(), {}, []
        while rij and len(gezien) < MAX_SITEMAPS:
            s = rij.pop(0)
            if s in gezien:
                continue
            gezien.add(s)
            try:
                boom = ET.fromstring(self.haal(s).strip())
            except (OSError, ET.ParseError, Verboden) as e:
                fouten.append(f"{s}: {e}")
                continue
            for knoop in boom:
                kind = {k.tag.rsplit("}", 1)[-1]: (k.text or "").strip() for k in knoop}
                if not kind.get("loc"):
                    continue
                if boom.tag.endswith("sitemapindex"):
                    rij.append(kind["loc"])
                else:
                    uit[kind["loc"]] = kind.get("lastmod", "")
        if not uit:
            raise Verboden("geen bruikbare sitemap; " + "; ".join(fouten)[:300])
        return uit, not fouten and not rij


# ---------- scan ----------
def sleutel(x):
    """Zelfde plek op twee sites herkennen: organisatie, functie zonder toevoegingen, stad."""
    functie = re.sub(r"\(.*?\)", " ", x.get("functie", "")).split("|")[0]
    stad = re.split(r"[(,/]", x.get("locatie", ""))[0]
    return "|".join(re.sub(r"\W+", "", d.lower()) for d in (x.get("organisatie", ""), functie, stad))


def scan_bron(bron, vondsten, gezien, vandaag, log):
    site = Site(bron["start"])
    alle, compleet = site.sitemap_urls()
    pad = re.compile(bron["pad"])
    urls = {u: m for u, m in alle.items() if site.eigen(u) and pad.search(urllib.parse.urlsplit(u).path)}
    log(f"  {len(alle)} links in de sitemap, {len(urls)} vacatures")
    if not urls:
        log("  voorbeelden: " + " ".join(list(alle)[:8]))
        raise Verboden("geen vacatures in de sitemap herkend")
    bekend = {x["link"].rstrip("/") for x in vondsten}
    sleutels = {sleutel(x) for x in vondsten}
    kandidaten = [u for u in urls if u.rstrip("/") not in bekend and u not in gezien]
    if bron.get("slug_filter"):
        def slug_ok(u):
            s = urllib.parse.unquote(u.rstrip("/").rsplit("/", 1)[-1]).replace("-", " ")
            return TITEL.search(s) and not NIET.search(s)
        kandidaten = [u for u in kandidaten if slug_ok(u)]
    # Stages eerst, daarna de nieuwste.
    kandidaten.sort(key=lambda u: (bool(STAGE.search(u.replace('-', ' '))), urls[u]), reverse=True)
    nieuw, bekeken, fouten = [], 0, 0
    for u in kandidaten[:bron.get("max_paginas", 40)]:
        try:
            v = lees_vacature(site.haal(u).decode("utf-8", "replace"), bron)
        except (OSError, Verboden, EOFError) as e:
            fouten += 1
            log(f"  ! {u}: {e}")
            if fouten >= 5 and not bekeken:
                raise Verboden(f"pagina's niet leesbaar ({e})") from e
            continue
        bekeken += 1
        past, reden, soort = beoordeel(v) if v and v["titel"] else (False, "geen titel", "")
        if past and v["deadline"] and v["deadline"] < vandaag:
            past, reden = False, "deadline verlopen"
        if past:
            x = maak_vondst(v, soort, u, bron, vandaag)
            if sleutel(x) in sleutels:
                past, reden = False, "staat al in de lijst"
        if past:
            sleutels.add(sleutel(x))
            nieuw.append(x)
            log(f"  + {x['organisatie']} | {x['functie']} | {soort} | {x['locatie']} | {x['deadline'] or '-'}")
        else:
            gezien[u] = vandaag
            log(f"  - {v['titel'] if v else u} ({reden})")
    # Bekende vondsten die uit de sitemap zijn: pas gesloten bij 404/410.
    if compleet:
        actueel = {u.rstrip("/") for u in urls}
        for x in vondsten:
            if x.get("gesloten") or not site.eigen(x["link"]) or x["link"].rstrip("/") in actueel:
                continue
            try:
                site.haal(x["link"])
            except urllib.error.HTTPError as e:
                if e.code in (404, 410):
                    x["gesloten"] = vandaag
                    log(f"  x gesloten: {x['functie']}")
            except (OSError, Verboden, EOFError):
                pass
    return nieuw, bekeken, max(0, len(kandidaten) - bron.get("max_paginas", 40))


def al_gelezen(scan, vandaag):
    """Statusregels van bronnen die vandaag al gelukt zijn."""
    return {b["naam"]: b for b in scan.get("bronnen", []) if b.get("ok") and b.get("datum") == vandaag}


def opruimen(vondsten, vandaag):
    grens = (dt.date.fromisoformat(vandaag) - dt.timedelta(days=30)).isoformat()
    return [x for x in vondsten if (x.get("deadline") or "9999") >= grens and (x.get("gesloten") or "9999") >= grens]


def lees_json(pad, standaard):
    return json.loads(pad.read_text("utf-8")) if pad.exists() else standaard


def schrijf_json(pad, data):
    pad.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--droog", action="store_true", help="niets opslaan")
    ap.add_argument("--rest", action="store_true", help="alleen bronnen die vandaag nog niet gelukt zijn")
    ap.add_argument("--max", type=int, default=0, help="hooguit zoveel pagina's per bron")
    ap.add_argument("--data", type=pathlib.Path, default=ROOT / "data")
    a = ap.parse_args()
    log = lambda s: print(s, flush=True)
    socket.getaddrinfo = _ipv4
    vandaag = dt.date.today().isoformat()
    data = lees_json(a.data / "gevonden.json", {"vondsten": []})
    vondsten = data["vondsten"]
    regels = hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()[:12]
    oud = lees_json(a.data / "scan-gezien.json", {})
    # Andere regels? Dan mogen eerder afgewezen pagina's opnieuw beoordeeld worden.
    gezien = oud.get("links", {}) if oud.get("regels") == regels else {}
    status, sleutels = [], {sleutel(x) for x in vondsten}

    def een(bron):
        regels_log = [f"== {bron['naam']}"]
        try:
            return bron, scan_bron(bron, vondsten, gezien, vandaag, regels_log.append), None, regels_log
        except Exception as e:  # één kapotte bron mag de rest niet stoppen
            return bron, None, e, regels_log

    # Sites tegelijk, maar per site nooit meer dan één verzoek tegelijk.
    bronnen = lees_json(ROOT / "scan" / "bronnen.json", {})["bronnen"]
    klaar = al_gelezen(data.get("scan", {}), vandaag) if a.rest else {}
    volgorde = [b["naam"] for b in bronnen]
    bronnen = [b for b in bronnen if b["naam"] not in klaar]
    if not bronnen:
        log("Alle bronnen zijn vandaag al gelezen")
        return 0
    for bron in bronnen if a.max else []:
        bron["max_paginas"] = min(a.max, bron.get("max_paginas", 40))
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for bron, uit, fout, regels_log in list(pool.map(een, bronnen)):
            if fout:
                status.append({"naam": bron["naam"], "ok": False, "fout": f"{fout}"[:200]})
            else:
                nieuw = [x for x in uit[0] if sleutel(x) not in sleutels]
                sleutels |= {sleutel(x) for x in nieuw}
                vondsten.extend(nieuw)
                status.append({"naam": bron["naam"], "ok": True, "bekeken": uit[1], "nieuw": len(nieuw), "wachtrij": uit[2]})
            log("\n".join(regels_log) + f"\n  => {json.dumps(status[-1], ensure_ascii=False)}")
    for s in status:
        s["datum"] = vandaag
    gelukt = any(s["ok"] for s in status)
    status = sorted(status + list(klaar.values()), key=lambda s: volgorde.index(s["naam"]) if s["naam"] in volgorde else 99)
    if not a.droog:
        if gelukt:
            data["bijgewerkt"] = vandaag
        data["scan"] = {"laatst": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "bronnen": status}
        data["vondsten"] = opruimen(vondsten, vandaag)
        schrijf_json(a.data / "gevonden.json", data)
        grens = (dt.date.today() - dt.timedelta(days=180)).isoformat()
        schrijf_json(a.data / "scan-gezien.json", {"regels": regels, "links": {u: d for u, d in gezien.items() if d >= grens}})
    return 0 if gelukt else 1


if __name__ == "__main__":
    sys.exit(main())
