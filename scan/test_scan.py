import copy
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import scan as s

LAP = "Wij zoeken een analist op hbo-niveau voor ons laboratorium, met ervaring in PCR en celkweek. " * 4
LD = """<html><h1>x</h1><script type="application/ld+json">{"@graph":[{"@type":"WebPage"},{"@type":"JobPosting",
"title":"%s","hiringOrganization":{"name":"Voorbeeld Ziekenhuis"},"validThrough":"%s",
"jobLocation":[{"address":{"addressLocality":"Rotterdam"}}],"description":"&lt;p&gt;%s&lt;/p&gt;"}]}</script></html>"""
BRON = {"naam": "Bron", "start": "https://voorbeeld.nl/", "pad": "^/vacature/"}


def v(titel, tekst=LAP):
    return {"titel": titel, "tekst": tekst, "organisatie": "", "plaats": "", "geo": None, "deadline": "", "geplaatst": ""}


class Regels(unittest.TestCase):
    def test_soort(self):
        for titel, soort in [("Analist Histologie (MLO/HLO)", "Vacature (na afstuderen)"), ("HLO-stage microbiologie", "Stage jaar 3"),
                             ("Afstudeerstage moleculaire biologie", "Afstudeerstage"), ("(Bijbaan) Medewerker laboratorium", "Bijbaan"),
                             ("Meewerkstage laboratorium", "Stage jaar 3")]:
            self.assertEqual(s.beoordeel(v(titel)), (True, "", soort), titel)

    def test_korte_tekst(self):
        for t in ["Hbo Stage Chemisch Analist Metalen", "HLO Stagiair(e) Chemie"]:
            self.assertEqual(s.beoordeel(v(t, "Kom bij ons stage lopen.")), (True, "", "Stage jaar 3"), t)
        self.assertFalse(s.beoordeel(v("MLO Stage Chemisch Fysisch Analist", "Kom bij ons stage lopen."))[0])

    def test_afgewezen(self):
        for x in [v("PhD candidate forensic DNA"), v("Data-analist laboratorium"), v("Receptionist"), v("IT consultant laboratoria"), v("Arts-microbioloog"), v("Forensisch psychiater"), v("MBO 4 stage chemisch analist"),
                  v("Analist", "mbo analist laboratorium PCR"), v("Stagiair communicatie", "hbo stage bij ons laboratorium")]:
            self.assertFalse(s.beoordeel(x)[0], x["titel"])

    def test_bestaande_vondsten_passen(self):
        """De functies die de oude scan van vacaturesites haalde, moeten de titelregels halen."""
        for f in ["Medisch microbiologisch analist (HLO)", "Sectie-assistent pathologie", "Onderzoeksmedewerker DNA-profilering (HLO)",
                  "Research Technician Pluripotent Cell Culture", "Validation Specialist", "Medewerker diagnostiek en weefselverwerking"]:
            self.assertTrue(s.beoordeel(v(f))[0], f)

    def test_niveau_niet_genoemd(self):
        x = v("Chemisch Analist (PFAS)", "analist in ons laboratorium, HPLC")
        self.assertTrue(s.beoordeel(x)[0])
        self.assertIn("opleidingsniveau niet genoemd", s.notitie(x))

    def test_dubbel(self):
        a = {"organisatie": "Unilabs Nederland", "functie": "Analist medische microbiologie (24-36 uur, HLO)", "locatie": "Amsterdam"}
        self.assertEqual(s.sleutel(a), s.sleutel({**a, "functie": "Analist medische microbiologie | 24-36 uur"}))
        self.assertNotEqual(s.sleutel(a), s.sleutel({**a, "locatie": "Utrecht"}))

    def test_datum(self):
        for i, u in [("2027-01-05T23:59", "2027-01-05"), ("5 januari 2027", "2027-01-05"), ("5-1-2027", "2027-01-05"), ("31-2-2027", ""), ("snel", "")]:
            self.assertEqual(s.datum(i), u)

    def test_reistijd(self):
        self.assertTrue(60 <= s.reistijd("Utrecht") <= 90)
        self.assertGreater(s.reistijd("Groningen"), 150)
        self.assertEqual(s.reistijd("Onbekend"), "")
        self.assertTrue(60 <= s.reistijd("Spijkenisse (Haven)") <= 90)
        self.assertEqual(s.reistijd("Vlissingen Oss-plein"), s.reistijd("Vlissingen"))


class Pagina(unittest.TestCase):
    def test_jsonld(self):
        x = s.lees_vacature(LD % ("Analist Histologie", "2027-01-05", LAP), BRON)
        r = s.maak_vondst(x, "Bijbaan", "https://voorbeeld.nl/vacature/a", BRON, "2026-12-27")
        self.assertEqual((r["organisatie"], r["locatie"], r["deadline"], r["sector"]), ("Voorbeeld Ziekenhuis", "Rotterdam", "2027-01-05", "Ziekenhuislab"))
        self.assertIn("PCR", r["notities"])

    def test_zonder_jsonld(self):
        x = s.lees_vacature(f"<h1>Analist</h1><p>Sluitingsdatum: 5 januari 2027</p>{LAP}", BRON)
        self.assertEqual((x["titel"], x["deadline"]), ("Analist", "2027-01-05"))

    def test_geen_html_uit_bron(self):
        self.assertNotIn("<", s.kort("&lt;img src=x onerror=alert(1)&gt;Analist"))


class RobotsTest(unittest.TestCase):
    def test_regels(self):
        r = s.Robots("User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nAllow: /\nDisallow: /account/\nDisallow: /nl/*query=*\nCrawl-delay: 10\nSitemap: https://a.nl/s.xml")
        self.assertTrue(r.mag("https://a.nl/nl/jobs/1"))
        self.assertFalse(r.mag("https://a.nl/account/x"))
        self.assertFalse(r.mag("https://a.nl/nl/jobs?query=lab"))
        self.assertEqual((r.wacht, r.sitemaps), (10, ["https://a.nl/s.xml"]))
        self.assertFalse(s.Robots("User-agent: a\nUser-agent: *\nDisallow: /").mag("https://a.nl/x"))


class Scan(unittest.TestCase):
    def draai(self, web, vondsten, gezien):
        def haal(site, url):
            if url not in web:
                raise s.urllib.error.HTTPError(url, 404, "weg", {}, None)
            return web[url].encode()
        with mock.patch.object(s.Site, "_haal", haal):
            return s.scan_bron(BRON, vondsten, gezien, "2026-12-27", lambda _: None)

    def web(self, *paden):
        b = "https://voorbeeld.nl"
        return {b + "/robots.txt": "User-agent: *\nDisallow: /vacature/geheim", b + "/sitemap.xml":
                "<urlset>" + "".join(f"<url><loc>{b}/vacature/{p}</loc></url>" for p in paden) + "</urlset>",
                b + "/vacature/goed": LD % ("Analist Histologie", "2027-01-05", LAP),
                b + "/vacature/oud": LD % ("Analist Cytologie", "2026-01-05", LAP),
                b + "/vacature/geheim": LD % ("Analist DNA", "", LAP)}

    def test_nieuw_dubbel_en_robots(self):
        gezien, vondsten = {}, []
        nieuw, bekeken, _ = self.draai(self.web("goed", "oud", "geheim"), vondsten, gezien)
        self.assertEqual([x["functie"] for x in nieuw], ["Analist Histologie"])
        self.assertEqual(bekeken, 2)
        self.assertIn("https://voorbeeld.nl/vacature/oud", gezien)
        self.assertEqual(self.draai(self.web("goed", "oud"), nieuw, gezien)[:2], ([], 0))

    def test_gesloten_alleen_bij_404(self):
        weg = {"organisatie": "A", "functie": "B", "link": "https://voorbeeld.nl/vacature/weg"}
        open_ = {"organisatie": "C", "functie": "D", "link": "https://voorbeeld.nl/vacature/oud"}
        ander = {"organisatie": "E", "functie": "F", "link": "https://elders.nl/x"}
        lijst = copy.deepcopy([weg, open_, ander])
        self.draai(self.web("goed"), lijst, {})
        self.assertEqual([x.get("gesloten") for x in lijst], ["2026-12-27", None, None])

    def test_robots_onleesbaar_stopt(self):
        def haal(site, url):
            raise s.urllib.error.HTTPError(url, 403, "nee", {}, None)
        with mock.patch.object(s.Site, "_haal", haal), self.assertRaises(s.Verboden):
            s.Site("https://voorbeeld.nl/")

    def test_verbinding_een_keer_opnieuw(self):
        pogingen = []

        def haal(site, url):
            pogingen.append(url)
            if len(pogingen) == 1:
                raise OSError("geen verbinding")
            return b"User-agent: *\nDisallow: /x"
        with mock.patch.object(s.Site, "_haal", haal), mock.patch.object(s.time, "sleep"):
            self.assertFalse(s.Site("https://voorbeeld.nl/").robots.mag("https://voorbeeld.nl/x"))
        self.assertEqual(len(pogingen), 2)

    def test_al_gelezen(self):
        scan = {"bronnen": [{"naam": "A", "ok": True, "datum": "2026-12-28"}, {"naam": "B", "ok": False, "datum": "2026-12-28"},
                            {"naam": "C", "ok": True, "datum": "2026-12-27"}, {"naam": "D", "ok": True}]}
        self.assertEqual(list(s.al_gelezen(scan, "2026-12-28")), ["A"])

    def test_opruimen(self):
        lijst = [{"deadline": "2026-11-01"}, {"deadline": ""}, {"deadline": "2027-01-01", "gesloten": "2026-11-01"}]
        self.assertEqual(s.opruimen(lijst, "2026-12-27"), [{"deadline": ""}])


if __name__ == "__main__":
    unittest.main()
