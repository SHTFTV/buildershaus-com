"""Render the BuildersHaus project journal and city campaign from reviewed records."""

from datetime import date
from html import escape, unescape
from pathlib import Path
from urllib.parse import urlencode
from xml.etree import ElementTree as ET
import json
import re

ROOT = Path(__file__).resolve().parents[1]
RECORDS = ROOT / "content" / "editorial"
ORIGIN = "https://www.buildershaus.com"
CITY_HUB = "/contractor-marketing/cities"
PROJECT_HUB = "/projects"
BRAND = {"@type": "Organization", "name": "BuildersHaus", "url": ORIGIN + "/"}
SITEMAP_XML = "http://www.sitemaps.org/schemas/sitemap/0.9"

def safe_link(url):
    if not url.startswith(("https://", "/")) or url.startswith("//"):
        raise ValueError(f"Unsupported editorial link {url!r}")
    return escape(url, quote=True)

def inline(text):
    clean = escape(text)
    clean = re.sub(r"\[([^\]]+)\]\((https://[^)]+|/[^)]+)\)",
                   lambda m: f'<a href="{safe_link(unescape(m[2]))}">{m[1]}</a>', clean)
    clean = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", clean)
    return re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", clean)

def read_markdown(path):
    before, _, tail = path.read_text().partition("---\n")
    front, _, text = tail.partition("\n---")
    if before.strip() or not front or not text:
        raise ValueError(f"Missing front matter in {path}")
    metadata = {}
    for line in front.splitlines():
        name, _, value = line.partition(":")
        value = value.strip()
        try:
            metadata[name] = json.loads(value)
        except json.JSONDecodeError:
            metadata[name] = value
    return metadata, text.strip()

def table(block):
    rows = [tuple(cell.strip() for cell in line.strip("| ").split("|")) for line in block]
    headings = "".join(f"<th scope=\"col\">{inline(cell)}</th>" for cell in rows[0])
    body = "".join("<tr>" + "".join(f"<td>{inline(cell)}</td>" for cell in row) + "</tr>" for row in rows[2:])
    return f'<div class="table-wrap"><table><thead><tr>{headings}</tr></thead><tbody>{body}</tbody></table></div>'

def photo_tag(photo, *, hero=False, caption=None):
    attr = "fetchpriority=\"high\"" if hero else "loading=\"lazy\""
    image = f'<img src="{safe_link(photo["url"])}" alt="{escape(photo["alt"], quote=True)}" width="{photo["width"]}" height="{photo["height"]}" {attr} decoding="async">'
    style = ' class="hero"' if hero else ""
    credit = photo.get("caption") if caption is None else caption
    return f"<figure{style}>{image}<figcaption>{escape(credit or '')}</figcaption></figure>"

def read_body(text, photos):
    output = []
    parts = re.split(r"\n\s*\n", text)
    figures = {Path(photo["url"]).name: photo for photo in photos}
    for i, part in enumerate(parts):
        lines = part.splitlines()
        if not lines or not lines[0].strip():
            continue
        head = lines[0]
        if head.startswith("# "):
            continue
        if head.startswith(("## ", "### ")):
            prefix, _, heading = head.partition(" ")
            level = len(prefix)
            output.append(f"<h{level}>{inline(heading)}</h{level}>")
            if len(lines) > 1:
                output.append(f"<p>{inline(' '.join(lines[1:]))}</p>")
            continue
        image = re.fullmatch(r"!\[([^\]]+)\]\(([^)]+)\)", head)
        if image:
            name = Path(image[2]).name
            if name not in figures:
                raise ValueError(f"Unreviewed project photo {name}")
            output.append(photo_tag(figures[name]))
            continue
        if head.startswith("|") and all(line.startswith("|") for line in lines):
            output.append(table(lines))
            continue
        if all(line.startswith("- ") for line in lines):
            output.append("<ul>" + "".join(f"<li>{inline(line[2:])}</li>" for line in lines) + "</ul>")
            continue
        if all(re.match(r"\d+\. ", line) for line in lines):
            output.append("<ol>" + "".join(f"<li>{inline(line.split('. ',1)[1])}</li>" for line in lines) + "</ol>")
            continue
        if head.startswith("> "):
            quoted = " ".join(line.removeprefix("> ") for line in lines)
            output.append(f"<blockquote>{inline(quoted)}</blockquote>")
            continue
        if re.fullmatch(r"\*[^*]+\*", part) and i and parts[i - 1].startswith("!["):
            continue
        output.append(f"<p>{inline(' '.join(lines))}</p>")
    return "\n".join(output)

def faq(text):
    block = re.search(r"^## (?:Frequently asked questions|FAQ(?:s)?)\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S | re.I)
    if not block:
        return []
    return [
        {"@type": "Question", "name": name,
         "acceptedAnswer": {"@type": "Answer", "text": re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", answer.strip())}}
        for name, answer in re.findall(r"^### ([^\n]+)\n\s*(.*?)(?=^### |\Z)", block[1], re.M | re.S)
    ]

def page(title, description, path, content, *, image=None, image_alt=None, kind="website", graph=()):
    canonical = ORIGIN + path
    safe_title = escape(title)
    safe_description = escape(description, quote=True)
    share = ORIGIN + image if image else ORIGIN + "/public/business-directory-share.png"
    alt = f'<meta property="og:image:alt" content="{escape(image_alt, quote=True)}">' if image_alt else ""
    ids = [BRAND, *graph]
    schema = json.dumps({"@context": "https://schema.org", "@graph": ids}, ensure_ascii=False).replace("<", "\\u003c")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{safe_title} | BuildersHaus</title><meta name="description" content="{safe_description}">
<link rel="canonical" href="{canonical}"><link rel="icon" href="/public/favicon.svg"><link rel="stylesheet" href="/public/editorial.css">
<meta property="og:type" content="{kind}"><meta property="og:title" content="{safe_title}"><meta property="og:description" content="{safe_description}"><meta property="og:url" content="{canonical}"><meta property="og:image" content="{share}">
{alt}<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{safe_title}"><meta name="twitter:description" content="{safe_description}"><meta name="twitter:image" content="{share}"><meta name="robots" content="index,follow,max-image-preview:large">
<script type="application/ld+json">{schema}</script></head>
<body><header class="sitebar"><div class="wrap"><a class="wordmark" href="/">BuildersHaus</a><nav aria-label="Main"><ul>
<li><a href="/businesses">Trade Directory</a></li><li><a href="/projects">Project Journal</a></li><li><a href="/contractor-marketing">Contractor Marketing</a></li></ul></nav></div></header>
<main class="wrap">{content}</main>
<footer class="sitefoot"><div class="wrap">BuildersHaus · <a href="https://www.industryarmymarketing.com/">Powered by Industry Army Marketing</a></div></footer></body></html>
"""

def intro(crumb, title, description, published=None):
    when = f'<p class="article-date">BuildersHaus Editorial · <time datetime="{published}">{date.fromisoformat(published).strftime("%B %d, %Y").replace(" 0", " ")}</time></p>' if published else ""
    return f'<header class="intro"><div class="crumbs">{crumb}</div><h1>{escape(title)}</h1><p class="description">{escape(description)}</p>{when}</header>'

def action_link(path):
    query = urlencode({"ref_site": "buildershaus.com", "ref_page": path, "industry": "Building and Renovation",
                       "utm_source": "buildershaus.com", "utm_medium": "referral", "utm_campaign": "contractor-marketing-cities"})
    return safe_link("https://www.industryarmymarketing.com/contractors?" + query)

def render_article(record):
    meta, text = read_markdown(RECORDS / record["manuscript"])
    path = record["path"]
    title = record["title"]
    description = record["description"]
    published = record["published"]
    photos = record["photos"]
    hero = photos[0]
    city = record["kind"] == "city"
    if city:
        crumb = '<a href="/contractor-marketing">Contractor Marketing</a> / <a href="/contractor-marketing/cities">Cities</a>'
        end = f'<aside class="article-links"><p>Work through your next marketing brief with Industry Army Marketing.</p><a class="action" href="{action_link(path)}">Discuss contractor marketing</a><p><a href="{CITY_HUB}">Explore the city guides</a></p></aside>'
    else:
        crumb = '<a href="/projects">Project Journal</a>'
        end = f'<aside class="article-links"><p><a href="/businesses/{escape(record["business_slug"])}">Visit the BuildersHaus business profile</a></p><p><a href="{safe_link(record["original"])}">See the original project on the contractor’s website</a></p></aside>'
    content = intro(crumb, title, record.get("summary", description), published) + photo_tag(hero, hero=True)
    content += f'<article class="story">{read_body(text, photos)}{end}</article>'
    article = {"@type": "Article", "headline": title, "description": description,
               "image": ORIGIN + hero["url"], "datePublished": published, "dateModified": published,
               "mainEntityOfPage": ORIGIN + path, "author": BRAND, "publisher": BRAND}
    if tags := meta.get("tags"):
        article["keywords"] = tags
    if record.get("place"):
        article["about"] = {"@type": "Place", "name": record["place"]}
    related = faq(text)
    graph = [article] + ([{"@type": "FAQPage", "mainEntity": related}] if related else [])
    return page(title, description, path, content, image=record.get("social", hero["url"]),
                image_alt=hero["alt"], kind="article", graph=graph)

def card(record):
    image = record["photos"][0]
    place = f'<p class="place">{escape(record["place"])}</p>' if record.get("place") else ""
    return (f'<article class="card"><a href="{safe_link(record["path"])}">'
            f'<img src="{safe_link(image["url"])}" alt="{escape(image["alt"], quote=True)}" width="{image["width"]}" height="{image["height"]}" loading="lazy"></a>'
            f'<div class="copy">{place}<h2><a href="{safe_link(record["path"])}">{escape(record["title"])}</a></h2>'
            f'<p>{escape(record.get("summary", record["description"]))}</p></div></article>')

def render_hub(records, path, title, description, crumb, footer=""):
    chart = "".join(card(record) for record in records)
    graph = [{"@type": "ItemList", "itemListElement": [
        {"@type": "ListItem", "position": n, "url": ORIGIN + record["path"]}
        for n, record in enumerate(records, 1)
    ]}]
    return page(title, description, path, intro(crumb, title, description) + f'<section class="cards">{chart}</section>' + footer, graph=graph)

def write_page(path, html):
    target = ROOT / (path.lstrip("/") + ".html")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html)

def update_sitemap(records, hubs):
    path = ROOT / "public/sitemap.xml"
    ET.register_namespace("", SITEMAP_XML)
    tree = ET.parse(path)
    root = tree.getroot()
    prefix = "{" + SITEMAP_XML + "}"
    current = {node.findtext(prefix + "loc"): node for node in root}
    changes = {record["path"]: record["published"] for record in records}
    changes.update(hubs)
    for item, dated in changes.items():
        url = ORIGIN + item
        node = current.get(url)
        if node is None:
            node = ET.SubElement(root, prefix + "url")
            ET.SubElement(node, prefix + "loc").text = url
        stamp = node.find(prefix + "lastmod")
        if stamp is None:
            stamp = ET.SubElement(node, prefix + "lastmod")
        if stamp.text is None or stamp.text < dated:
            stamp.text = dated
    ET.indent(tree, space="  ")
    tree.write(path, encoding="utf-8", xml_declaration=True)

def main():
    records = json.loads((RECORDS / "records.json").read_text())
    assert len({r["path"] for r in records}) == len(records)
    for record in records:
        for photo in record["photos"]:
            assert (ROOT / photo["url"].lstrip("/")).is_file(), photo["url"]
        write_page(record["path"], render_article(record))
    projects = [r for r in records if r["kind"] == "project"]
    cities = [r for r in records if r["kind"] == "city"]
    hubs = {}
    if projects:
        published = max(r["published"] for r in projects)
        write_page(PROJECT_HUB, render_hub(projects, PROJECT_HUB, "BuildersHaus Project Journal",
                   "Project photographs and practical notes from businesses in the BuildersHaus directory.",
                   '<a href="/businesses">Trade Directory</a>'))
        hubs.update({PROJECT_HUB: published, "/businesses": published, "/": published})
        hubs.update({"/businesses/" + r["business_slug"]: published for r in projects})
    if cities:
        published = max(r["published"] for r in cities)
        write_page(CITY_HUB, render_hub(cities, CITY_HUB, "Contractor Marketing by City",
                   "City guides for North American contractors. Each one connects practical website decisions to local project enquiries and official sources.",
                   '<a href="/contractor-marketing">Contractor Marketing</a>',
                   '<aside class="coverage"><p>Read the <a href="/contractor-marketing">contractor marketing guide</a> for project photography, service pages and enquiry handoffs.</p></aside>'))
        hubs.update({CITY_HUB: published, "/contractor-marketing": published})
        (ROOT / "public/contractor-marketing-cities.json").write_text(json.dumps([
            {k: r[k] for k in ("path", "title", "description", "place", "published", "country", "sources")} for r in cities
        ], ensure_ascii=False, indent=2) + "\n")
    update_sitemap(records, hubs)
    print(f"Rendered {len(projects)} project posts and {len(cities)} city guides.")

if __name__ == "__main__":
    main()
