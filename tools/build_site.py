#!/usr/bin/env python3
"""Build docs/ (GitHub Pages) from README.md, letters_ru.md and the facsimiles.

Usage: python3 tools/build_site.py     Needs pandoc and ImageMagick.
The edition's texts are taken from the source files; only page furniture is written here.
"""
import html
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs"
BASE = "https://mary-lev.github.io/turgenev-letters-bern/"
REPO = "https://github.com/mary-lev/turgenev-letters-bern"
DOI = "10.5281/zenodo.25343275"
PDF = "two_turgenev_letters.pdf"
PUBLISHED, MODIFIED = "2026-12-17", "2026-12-21"
ORCID = "https://orcid.org/0009-0008-2649-0729"
ACADEMY = "Полное собрание сочинений и писем И. С. Тургенева в 30 томах, 2-е изд."

LETTERS = [
    dict(
        slug="georg-august-baur-1860", key="Baur", md="1. To Georg August Baur, 22 June 1860",
        md_ru="Георгу Августу Бауру", scan="SLA-Rhyn-10-p-01", img="turgenev-letter-to-baur-1860",
        shelfmark="SLA-Rhyn-10-p/01", source_doi="10.7891/e-manuscripta-71273", lang="de", date="1860-06-22",
        place="Bad Soden am Taunus", tei="letter_1860_baur.tei.xml",
        about={"@type": "Person", "name": "Georg August Baur", "birthDate": "1797", "deathDate": "1877",
               "sameAs": "https://d-nb.info/gnd/1102263699"},
        en=dict(h1="Ivan Turgenev to Georg August Baur, 22 June 1860",
                meta="Soden, 22 June 1860 (10 June Old Style). In German.",
                desc="Turgenev's letter from Soden asking the Darmstadt forester Georg August Baur for a hunting dog: "
                     "facsimile, German text and identification of the recipient.",
                teaser="Turgenev asks a forester in Darmstadt to help him find a good hunting dog."),
        ru=dict(h1="И. С. Тургенев — Георгу Августу Бауру, 10 (22) июня 1860 г.",
                meta="Соден, 10 (22) июня 1860 г. На немецком языке.",
                desc="Письмо Тургенева дармштадтскому лесничему Георгу Августу Бауру с просьбой достать охотничью "
                     "собаку: факсимиле, немецкий текст, русский перевод и примечания.",
                teaser="Тургенев просит дармштадтского лесничего достать ему хорошую охотничью собаку.")),
    dict(
        slug="arthur-ballue-1877", key="Ballue", md="2. Probably to Arthur Ballue, 5 May 1877",
        md_ru="Артюру Баллю (?)", scan="SLA-Rhyn-10-p-02", img="turgenev-letter-to-ballue-1877",
        shelfmark="SLA-Rhyn-10-p/02", source_doi="10.7891/e-manuscripta-71277", lang="fr", date="1877-05-05",
        place="Paris", tei="letter_1877_ballue.tei.xml",
        about={"@type": "Person", "name": "Arthur Ballue", "birthDate": "1835", "deathDate": "1894",
               "sameAs": "https://data.bnf.fr/ark:/12148/cb102991642", "description": "Probable recipient"},
        en=dict(h1="Ivan Turgenev, probably to Arthur Ballue, 5 May 1877",
                meta="Paris, Saturday 5 May [1877] (23 April Old Style). In French.",
                desc="Turgenev's letter on the proofs of Le Ferrailleur in Musée universel, probably to its publisher "
                     "Arthur Ballue: facsimile, French text and dating.",
                teaser="Turgenev returns the first corrected proof of Le Ferrailleur, the French translation of his story «Бретер»."),
        ru=dict(h1="И. С. Тургенев — Артюру Баллю\u00a0(?), 23 апреля (5 мая) 1877 г.",
                meta="Париж, 23 апреля (5 мая) 1877 г. На французском языке.",
                desc="Письмо Тургенева о корректуре французского перевода «Бретера» в журнале Musée universel, вероятно "
                     "Артюру Баллю: факсимиле, французский текст, русский перевод и примечания.",
                teaser="Тургенев возвращает первую выправленную гранку «Бретера» во французском переводе.")),
]

UI = {
    "en": dict(site="Two letters by Ivan Turgenev", other="Русский", autograph="Autograph, page 1", full="Open the full-size image", download="TEI XML", pdf="PDF of the edition", cite="How to cite", data="Data on GitHub",
               sheet="Blue sheet with pencil notes and an auction catalogue cutting, kept with the letter"),
    "ru": dict(site="Два письма И. С. Тургенева", other="English", autograph="Автограф, с. 1", full="Открыть изображение в полном размере", download="TEI XML", pdf="PDF издания", cite="Как цитировать", data="Данные на GitHub",
               sheet="Голубой лист с карандашными пометами и вырезкой из аукционного каталога, хранящийся с письмом"),
}
TITLE_EN = "Two letters by Ivan Turgenev in the Swiss Literary Archives (1860 and 1877)"
DESC_EN = ("Two letters by Ivan Turgenev from the Swiss Literary Archives in Bern, with their recipients identified: "
           "facsimiles, transcriptions, Russian translations and commentary.")
DESC_RU = ("Два письма Тургенева из Швейцарского литературного архива в Берне, 1860 и 1877 гг.: факсимиле, тексты "
           "на немецком и французском языках, русские переводы и примечания.")


def md(text):
    return subprocess.run(["pandoc", "-f", "markdown-smart-auto_identifiers-implicit_figures-tex_math_dollars-citations-subscript-superscript-example_lists-fancy_lists", "-t", "html", "--wrap=none"], input=text, text=True,
                          capture_output=True, check=True).stdout


def section(text, title, level):
    """Body under one exact heading, up to the next heading of the same or a higher level."""
    m = re.search(rf"^{'#' * level} {re.escape(title)}\n(.*?)(?=^#{{1,{level}}} |\Z)", text, re.S | re.M)
    if not m:
        raise SystemExit(f"Heading not found: {'#' * level} {title}")
    return m[1].strip()


def pages_of(block):
    """README block quote -> one list of manuscript lines per page."""
    pages = []
    for line in block.splitlines():
        line = line.lstrip(">").strip()
        if re.fullmatch(r"\*\[page \d\]\*", line):
            pages.append([])
        elif line:
            pages[-1].append(line)
    return pages


def link_files(fragment):
    def repl(m):
        return f'<a href="{REPO}/blob/main/{m[1]}">{m[0]}</a>' if (ROOT / m[1]).is_file() else m[0]
    return re.sub(r"<code>([^<]+)</code>", repl, fragment)


def note_links(fragment, target, own):
    """Turn the edition's note numbers (superscript digits) into links between text and notes."""
    def repl(m):
        n = "¹²³".index(m[0]) + 1
        return f'<a class="note" id="{own}{n}" href="#{target}{n}">{m[0]}</a>'
    return re.sub("[¹²³]", repl, fragment)


def picture(name, alt, up, ui, w, h):
    return (f'<a class="scan" href="{up}img/{name}-large.jpg" title="{ui["full"]}">'
            f'<img src="{up}img/{name}.jpg" srcset="{up}img/{name}.jpg 900w, {up}img/{name}-large.jpg 1800w" '
            f'sizes="(max-width: 800px) 100vw, 600px" width="{w}" height="{h}" alt="{html.escape(alt)}"></a>')


def make_images():
    sizes = {}
    (OUT / "img").mkdir(parents=True, exist_ok=True)
    jobs = [(f"{l['scan']}_{n}.jpg", f"{l['img']}-page-{n}") for l in LETTERS for n in (1, 2)]
    jobs.append(("SLA-Rhyn-10-p-01_Beilage.jpg", "turgenev-letter-to-baur-1860-auction-cutting"))
    for src, name in jobs:
        for width, suffix in ((900, ""), (1800, "-large")):
            dest = OUT / "img" / f"{name}{suffix}.jpg"
            if not dest.exists():
                subprocess.run(["convert", ROOT / src, "-resize", f"{width}x", "-strip", "-interlace", "Plane",
                                "-quality", "82", dest], check=True)
        dim = subprocess.run(["identify", "-format", "%w %h", OUT / "img" / f"{name}.jpg"], text=True,
                             capture_output=True, check=True).stdout.split()
        sizes[name] = tuple(map(int, dim))
    for l in LETTERS:
        dest = OUT / "img" / f"{l['img']}-share.jpg"
        if not dest.exists():
            subprocess.run(["convert", ROOT / f"{l['scan']}_1.jpg", "-resize", "1200x", "-gravity", "North",
                            "-crop", "1200x630+0+130", "+repage", "-strip", "-quality", "85", dest], check=True)
    return sizes


PERSON = {"@type": "Person", "@id": ORCID, "name": "Mariia Levchenko", "url": "https://mary-lev.github.io/",
          "affiliation": {"@type": "Organization", "name": "University of Bologna"}}
TURGENEV = {"@type": "Person", "name": "Ivan Turgenev", "alternateName": "Иван Сергеевич Тургенев",
            "sameAs": "https://d-nb.info/gnd/118643010"}
CC = "https://creativecommons.org/licenses/by/4.0/"


def letter_ld(l, lang):
    url = f"{BASE}{'ru/' if lang == 'ru' else ''}{l['slug']}/"
    return {"@context": "https://schema.org", "@type": "WebPage", "@id": url, "url": url, "name": l[lang]["h1"],
            "description": l[lang]["desc"], "inLanguage": lang, "author": PERSON, "license": CC,
            "datePublished": PUBLISHED, "dateModified": MODIFIED,
            "isPartOf": {"@type": "Dataset", "@id": f"https://doi.org/{DOI}"},
            "image": f"{BASE}img/{l['img']}-page-1-large.jpg",
            "mainEntity": {"@type": ["Message", "ArchiveComponent"], "name": l[lang]["h1"], "author": TURGENEV,
                           "dateCreated": l["date"], "locationCreated": {"@type": "Place", "name": l["place"]},
                           "inLanguage": l["lang"], "recipient": l["about"], "identifier": l["shelfmark"],
                           "sameAs": f"https://doi.org/{l['source_doi']}",
                           "holdingArchive": {"@type": "ArchiveOrganization", "name": "Schweizerisches Literaturarchiv",
                                              "alternateName": "Swiss Literary Archives"}}}


def home_ld(lang, title, desc):
    raw = REPO.replace("github.com", "raw.githubusercontent.com") + "/v1.0.2/"
    files = [(PDF, "application/pdf"), ("letters.trig", "application/trig"), ("claims.csv", "text/csv"),
             ("letters.cmif.xml", "application/tei+xml")] + [(l["tei"], "application/tei+xml") for l in LETTERS]
    return {"@context": "https://schema.org", "@type": "Dataset", "@id": f"https://doi.org/{DOI}", "name": title,
            "description": desc, "url": BASE + ("ru/" if lang == "ru" else ""), "identifier": f"https://doi.org/{DOI}",
            "sameAs": [f"https://doi.org/{DOI}", REPO], "creator": PERSON, "license": CC, "version": "1.0.2",
            "datePublished": PUBLISHED, "inLanguage": ["en", "ru", "de", "fr"], "isAccessibleForFree": True,
            "about": [TURGENEV] + [l["about"] for l in LETTERS],
            "keywords": ["Ivan Turgenev", "letters", "Georg August Baur", "Arthur Ballue", "Afanasy Fet",
                         "Swiss Literary Archives", "scholarly digital edition", "TEI"],
            "distribution": [{"@type": "DataDownload", "name": f, "contentUrl": raw + f, "encodingFormat": t}
                             for f, t in files]}


def shell(lang, path, title, desc, body, ld, share, extra_head=""):
    """path is the page's path below the language root ('' for the home page)."""
    ui, rel = UI[lang], ("ru/" if lang == "ru" else "") + path
    up = "../" * rel.count("/") or "./"
    home = up + ("ru/" if lang == "ru" else "")
    other = up + ("" if lang == "ru" else "ru/") + path
    en_url, ru_url = BASE + path, BASE + "ru/" + path
    e = html.escape
    ld_text = json.dumps(ld, ensure_ascii=False).replace('</', '<\\/')
    page = f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{BASE}{rel}">
<link rel="alternate" hreflang="en" href="{en_url}">
<link rel="alternate" hreflang="ru" href="{ru_url}">
<link rel="alternate" hreflang="x-default" href="{en_url}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="{e(ui['site'])}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{BASE}{rel}">
<meta property="og:locale" content="{'ru_RU' if lang == 'ru' else 'en_US'}">
<meta property="og:image" content="{BASE}img/{share}-share.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
{extra_head}<link rel="icon" href="{up}favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{up}fonts.css">
<link rel="stylesheet" href="{up}style.css">
<script type="application/ld+json">{ld_text}</script>
</head>
<body>
<header class="bar"><a href="{home}">{ui['site']}</a><a href="{other}" lang="{'en' if lang == 'ru' else 'ru'}" hreflang="{'en' if lang == 'ru' else 'ru'}">{ui['other']}</a></header>
<main>
{body}
</main>
<footer>
<h2>{ui['cite']}</h2>
<p>Levchenko, M. (2026). <cite>Two letters by Ivan Turgenev in the Swiss Literary Archives (1860 and 1877): identification of the recipients, TEI transcriptions and Russian translations</cite> (v1.0.2). Zenodo. <a href="https://doi.org/{DOI}">https://doi.org/{DOI}</a></p>
<p class="links"><a href="{up}{PDF}">{ui['pdf']}</a> <a href="{REPO}">{ui['data']}</a> <a href="{ORCID}">Mariia Levchenko, ORCID</a> <a href="{CC}">CC BY 4.0</a></p>
</footer>
</body>
</html>
"""
    dest = OUT / rel / "index.html"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(page, encoding="utf-8")


def cards(lang, up, sizes):
    out = []
    for l in LETTERS:
        t, name = l[lang], f"{l['img']}-page-1"
        w, h = sizes[name]
        out.append(f'<a class="letter" href="{l["slug"]}/"><img src="{up}img/{name}.jpg" width="{w}" height="{h}" alt="{UI[lang]["autograph"]}">'
                   f'<span class="name">{t["h1"]}</span><span>{t["teaser"]}</span></a>')
    return '<div class="letters">' + "".join(out) + "</div>"


def source_line(l, lang):
    ui = UI[lang]
    return (f'<p class="source">{l[lang]["meta"]}<br>Schweizerisches Literaturarchiv, Sammlung Hans Rhyn, {l["shelfmark"]}. '
            f'<a href="https://doi.org/{l["source_doi"]}">e-manuscripta</a>, '
            f'<a href="{REPO}/blob/main/{l["tei"]}">{ui["download"]}</a></p>')


def sheet(lang, up, sizes, text):
    name = "turgenev-letter-to-baur-1860-auction-cutting"
    return f'<div class="spread">{picture(name, UI[lang]["sheet"], up, UI[lang], *sizes[name])}<div class="prose">{text}</div></div>'


def build():
    en, ru = (ROOT / "README.md").read_text("utf-8"), (ROOT / "letters_ru.md").read_text("utf-8")
    sizes = make_images()
    shutil.copy(ROOT / PDF, OUT / PDF)
    (OUT / ".nojekyll").touch()
    (OUT / "favicon.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><path fill="#17566a" d="M0 0h32v32H0z"/><path fill="#fdfefe" d="M7 4h18v24H7z"/><path stroke="#1f1a17" stroke-width="2" d="M11 11h10M11 16h10M11 21h6"/></svg>\n')
    shutil.copy(ROOT / "tools" / "style.css", OUT / "style.css")

    # English home page
    about = section(en, "About this edition", 2)
    prose = md(about)
    for l in LETTERS:  # the table of the two letters leads to their pages
        prose = re.sub(rf"(<th[^>]*>)Letter {LETTERS.index(l) + 1}(</th>)", rf'\1<a href="{l["slug"]}/">Letter {LETTERS.index(l) + 1}</a>\2', prose)
    for title in ("Bibliographical search", "Methods and use of AI", "Files", "Acknowledgements", "Sources and rights"):
        prose += f"<h2>{title}</h2>" + md(section(en, title, 2))
    prose = prose.replace("quoted above", f'<a href="{LETTERS[0]["slug"]}/#sheet">quoted above</a>')
    prose = link_files(prose.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>"))
    body = f'<div class="slate"><h1>{TITLE_EN}</h1>{cards("en", "./", sizes)}</div><div class="prose">{prose}</div>'
    scholar = "".join(f'<meta name="{k}" content="{html.escape(v)}">\n' for k, v in (
        ("citation_title", en.splitlines()[0].lstrip("# ")), ("citation_author", "Levchenko, Mariia"),
        ("citation_author_orcid", ORCID), ("citation_publication_date", PUBLISHED.replace("-", "/")),
        ("citation_publisher", "Zenodo"), ("citation_doi", DOI), ("citation_language", "en"),
        ("citation_pdf_url", BASE + PDF)))
    shell("en", "", TITLE_EN, DESC_EN, body, home_ld("en", TITLE_EN, DESC_EN), LETTERS[0]["img"], scholar)

    # Russian home page
    title_ru = ru.splitlines()[0].lstrip("# ")
    intro = md(re.search(r"^# .*?\n(.*?)^## Письма", ru, re.S | re.M)[1])
    intro = intro.replace("файле README", f'<a href="../">английской версии</a>')
    body = (f'<div class="slate"><h1>{title_ru}</h1>{cards("ru", "../", sizes)}</div><div class="prose">{intro}</div>')
    shell("ru", "", title_ru, DESC_RU, body, home_ld("ru", title_ru, DESC_RU), LETTERS[0]["img"])

    numbers = re.search(r"^Unless otherwise indicated.*$", about, re.M)[0]
    originals, translations, notes = (section(ru, t, 2) for t in ("Письма", "Переводы", "Примечания"))
    for i, l in enumerate(LETTERS):
        nxt = LETTERS[1 - i]
        # English: facsimile beside the line-by-line transcription
        part, up = section(en, l["md"], 2), "../"
        spreads = ""
        for n, lines in enumerate(pages_of(section(part, "Text", 3)), 1):
            name = f"{l['img']}-page-{n}"
            alt = f"{l['en']['h1']}: autograph, page {n}"
            spreads += (f'<div class="spread">{picture(name, alt, up, UI["en"], *sizes[name])}'
                        f'<p class="lines" lang="{l["lang"]}">' + "<br>\n".join(html.escape(x, quote=False) for x in lines) + "</p></div>")
        rest = part[part.index("### ", part.index("### Text") + 5):]
        head, _, extra = rest.partition("### Accompanying material\n")
        body = (f'<div class="slate"><h1>{l["en"]["h1"]}</h1>{source_line(l, "en")}{spreads}</div>'
                f'<div class="prose">{md(head).replace("h3", "h2")}<p class="aside">{md(numbers)[3:-5]}</p></div>')
        if extra:
            body += f'<section class="sheet" id="sheet"><h2>Accompanying material</h2>{sheet("en", up, sizes, link_files(md(extra)))}</section>'
        body += f'<nav class="prose"><a href="../{nxt["slug"]}/">{nxt["en"]["h1"]}</a></nav>'
        shell("en", l["slug"] + "/", l["en"]["h1"], l["en"]["desc"], body, letter_ld(l, "en"), l["img"])

        # Russian: facsimiles, then reading text beside the translation, then notes
        up = "../../"
        scans = "".join(picture(f"{l['img']}-page-{n}", f"{l['ru']['h1']} Автограф, с. {n}", up, UI["ru"],
                                *sizes[f"{l['img']}-page-{n}"]) for n in (1, 2))
        orig = note_links(md(section(originals, l["md_ru"], 3).split("\n", 1)[1]), "n", "r")
        tran = md(section(translations, l["md_ru"], 3))
        note = md(section(notes, l["md_ru"], 3))
        note = re.sub(r"<p>([¹²³])", lambda m: "<p>" + note_links(m[1], "r", "n"), note)
        note = re.sub(r"ПССиП\(2\)(?!\))", f'<abbr title="{ACADEMY}">ПССиП(2)</abbr>', note)
        body = (f'<div class="slate"><h1>{l["ru"]["h1"]}</h1>{source_line(l, "ru")}<div class="pair">{scans}</div></div>'
                f'<div class="texts"><div lang="{l["lang"]}">{orig}</div><div>{tran}</div></div>'
                f'<div class="prose"><h2>Примечания</h2>{note}</div>')
        if i == 0:
            extra = section(ru, "Приложение. Лист, хранящийся с письмом к Бауру", 2)
            extra = re.sub(r"^Факсимиле: .*\n", "", extra)
            body += f'<section class="sheet"><h2>Приложение. Лист, хранящийся с письмом к Бауру</h2>{sheet("ru", up, sizes, md(extra))}</section>'
        body += f'<nav class="prose"><a href="../{nxt["slug"]}/">{nxt["ru"]["h1"]}</a></nav>'
        shell("ru", l["slug"] + "/", l["ru"]["h1"], l["ru"]["desc"], body, letter_ld(l, "ru"), l["img"])

    urls = [""] + [l["slug"] + "/" for l in LETTERS]
    items = "".join(f"<url><loc>{BASE}{p}{u}</loc><lastmod>{MODIFIED}</lastmod></url>\n" for p in ("", "ru/") for u in urls)
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + items + "</urlset>\n", encoding="utf-8")


if __name__ == "__main__":
    build()
