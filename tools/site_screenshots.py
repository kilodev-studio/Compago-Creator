"""English app pictures for the two web pages, made from demo data. Only after big visual changes.

    .venv\\Scripts\\python.exe tools\\site_screenshots.py
    .venv\\Scripts\\python.exe tools\\site_screenshots.py --link-page ..\\kilodev-studio.github.io

Writes site/assets/home|create|organise|grow.webp (download page). With --link-page it also
writes assets/home.webp in the link page checkout. Run it when the look changes a lot (new font,
new colours, new layout), not on every release: the pictures stay valid between such changes.

It reuses the demo data of tools/screenshots.py, with the visible German demo texts swapped
for English ones and the UI set to English. Everything runs on a temporary database, never on
your own data. If a demo text in screenshots.py changes, this script stops and names it, so the
pages can never show half-German pictures.
"""

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# picture on the page <- screenshot name in tools/screenshots.py
PAGES = {"home": "home-board", "create": "planner", "organise": "calendar", "grow": "analytics"}

EN = {
    "Alex": "Alex", "Mehr Videos": "More videos",
    "Solar Motor Miniatur": "Solar motor miniature", "Kleiner Motor, der nur mit Licht läuft.":
        "A tiny motor that runs on light alone.",
    "YouTube Kanal 2027": "YouTube channel 2027", "Upload-Rhythmus und Formate planen.":
        "Plan upload rhythm and formats.",
    "Schule: Biologie": "School: biology",
    "Solarzelle bestellen": "Order solar cell", "Gehäuse zeichnen": "Sketch the case",
    "Spule wickeln": "Wind the coil", "Thumbnail testen": "Test thumbnail",
    "Skript Folge 3": "Script episode 3", "Bio-Referat lesen": "Read bio paper",
    "Magnete kaufen": "Buy magnets", "Einkauf": "Shopping",
    "Dreh Folge 3": "Shoot episode 3", "Upload-Tag": "Upload day", "Bio-Klausur": "Bio exam",
    "Kanal auf 15.000 Abonnenten": "Channel to 15,000 subscribers",
    "Regelmäßig hochladen, Thumbnails verbessern.": "Upload regularly, improve thumbnails.",
    "2.500 Abos": "2,500 subs", "5.000 Abos": "5,000 subs", "10.000 Abos": "10,000 subs",
    "15.000 Abos": "15,000 subs", "Upload-Rhythmus festlegen": "Set the upload rhythm",
    "Nur noch ein Video pro Woche": "One video a week from now on",
    "Neues Mikrofon?": "New microphone?",
    "Solar-Motor in 60 Sekunden": "Solar motor in 60 seconds", "Setup-Tour 2027": "Setup tour 2027",
    "Löten im Zeitraffer": "Soldering time-lapse", "3 Fehler beim Wickeln": "3 coil winding mistakes",
    "Behind the Scenes: Dreh": "Behind the scenes: shoot",
    "Folge 3: Der Motor läuft": "Ep. 3: The motor runs", "Thumbnail-Abstimmung": "Thumbnail vote",
    "Q&A Livestream": "Q&A livestream", "Wirkungsgrad gemessen": "Efficiency measured",
    "Werkstatt-Rundgang": "Workshop tour", "Solarzellen im Vergleich": "Solar cells compared",
    "Mein Werkstatt-Setup": "My workshop setup", "Lötkolben im Test": "Soldering iron test",
    "Solarzelle zerlegt": "Solar cell taken apart", "Was ist Gleichstrom?": "What is DC?",
    "Motor Teil 1": "Motor part 1", "Motor Teil 2": "Motor part 2",
    "5 Tools unter 20 €": "5 tools under 20 €", "Q&A mit euch": "Q&A with you",
    "Spule wickeln in 60 s": "Coil winding in 60 s", "Ein Tag ohne Strom": "A day without power",
    "Licht für Videos": "Lighting for videos", "Mikrofon-Vergleich": "Microphone comparison",
    "Werkstatt-Tour": "Workshop walk-through", "Upcycling-Lampe": "Upcycled lamp",
    "Kabelsalat lösen": "Taming cable mess", "Thumbnail-Fehler": "Thumbnail mistakes",
    "Schnitt-Workflow": "Editing workflow", "Kamera-Einstellungen": "Camera settings",
    "Live-Bau": "Live build", "Projekt-Update": "Project update",
    "Fragen aus den Kommentaren": "Questions from the comments", "Mini-Motor läuft!": "Mini motor runs!",
    "Lichtsensor-Hack": "Light sensor hack", "Energie sparen": "Saving energy",
    "Schaltplan erklärt": "Circuit explained", "Reaktion auf Kommentare": "Reacting to comments",
    "Mein erstes Video": "My first video", "Ideen-Brainstorm": "Idea brainstorm",
    "Akkus im Vergleich": "Batteries compared", "Werkzeug-Hacks": "Tool hacks",
    "Sommer-Projekt": "Summer project", "Winter-Projekt": "Winter project",
    "Solar-Boot: erste Skizze": "Solar boat: first sketch", "Duett mit Studio Nord": "Duet with Studio Nord",
    "Karussell: 5 Lötfehler": "Carousel: 5 solder mistakes",
    "Solar-Boot für den Teich": "Solar boat for the pond",
    "Mini-Doku: Ein Tag in der Werkstatt": "Mini doc: a day in the workshop",
    "Kooperation mit Studio Nord": "Collab with Studio Nord",
    "Short: Fehler, die ich gemacht habe": "Short: mistakes I made",
    "Livestream: Zuschauer bauen mit": "Livestream: viewers build along", "Merch: Sticker-Set": "Merch: sticker set",
    "Schnitt Folge 3": "Edit episode 3", "Call mit Lena": "Call with Lena",
    "Thumbnail-Shooting": "Thumbnail shoot", "Materiallieferung": "Parts delivery",
    "Werkstatt aufräumen": "Tidy workshop", "Kooperation Studio Nord": "Studio Nord collab",
    "Dreh Folge 4": "Shoot episode 4", "Schnitt Folge 4": "Edit episode 4",
    "Creator-Treffen Köln": "Creator meetup Cologne", "Jahresrückblick drehen": "Shoot year in review",
    "Intro schneiden": "Cut the intro", "Musik lizenzieren": "License music",
    "Shorts-Briefing an Lena": "Send shorts brief to Lena", "Licht testen": "Test lighting",
    "Kommentare beantworten": "Answer comments", "Hashtags recherchieren": "Research hashtags",
    "Rohmaterial sichern": "Back up footage",
    "Briefing für Folge 3 schicken": "Send brief for episode 3",
    "Shorts-Paket besprochen, Preis offen.": "Talked about a shorts package, price open.",
    # workspace names: the app makes them in English, the lookup must match
    "Aufnahme": "Recording", "Schnitt": "Editing", "Fokus": "Focus",
}


def english_source():
    """tools/screenshots.py with its demo texts in English; stops if one is missing."""
    source = (ROOT / "tools" / "screenshots.py").read_text(encoding="utf-8")
    missing = [de for de in EN if f'"{de}"' not in source]
    if missing:
        sys.exit("Demo texts changed in tools/screenshots.py, update EN here: " + ", ".join(missing))
    for de, en in sorted(EN.items(), key=lambda kv: -len(kv[0])):
        source = source.replace(f'"{de}"', f'"{en}"')
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--link-page", type=Path, help="checkout of kilodev-studio.github.io")
    args = parser.parse_args()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    out = Path(tempfile.mkdtemp(prefix="compago-site-shots-"))
    from compago import i18n
    i18n.set_language("en")                         # before any UI module is imported
    shots = {"__name__": "site_shots", "__file__": str(ROOT / "tools" / "screenshots.py")}
    exec(compile(english_source(), "screenshots.py (English)", "exec"), shots)
    shots["OUT"] = out
    sys.argv = [sys.argv[0], *PAGES.values()]
    shots["main"]()

    from PySide6.QtGui import QImage
    targets = [(ROOT / "site" / "assets" / f"{page}.webp", shot) for page, shot in PAGES.items()]
    if args.link_page:
        targets.append((args.link_page / "assets" / "home.webp", PAGES["home"]))
    for target, shot in targets:
        image = QImage(str(out / f"{shot}.png"))
        if image.isNull() or not image.save(str(target), "WEBP", 82):
            sys.exit(f"Could not write {target}")
        print("written", target)


if __name__ == "__main__":
    main()
