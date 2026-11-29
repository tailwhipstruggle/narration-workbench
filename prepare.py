"""Prepare editable narration and dialogue takes from a DRM-free EPUB."""
import argparse
import json
from pathlib import Path
import posixpath
import re
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET
from zipfile import ZipFile


def member(base, href):
    url = urlsplit(href)
    path = unquote(url.path)
    if url.scheme or url.netloc or path.startswith("/") or "\\" in path:
        raise ValueError("An EPUB chapter must be a local archive member.")
    name = posixpath.normpath(posixpath.join(base, path))
    if name.startswith("../") or name == "..":
        raise ValueError("An EPUB path points outside the archive.")
    return name


def xml(book, name):
    if book.getinfo(name).file_size > 16 * 1024 * 1024:
        raise ValueError(f"XML member is too large: {name}")
    return ET.fromstring(book.read(name))


def tag(element):
    return element.tag.rsplit("}", 1)[-1]


def blocks(element):
    if tag(element) in {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li"}:
        for child in element.iter():
            if tag(child) == "br":
                child.tail = " " + (child.tail or "")
        text = " ".join("".join(element.itertext()).split())
        if text:
            yield tag(element), text
    elif tag(element) not in {"script", "style", "nav"}:
        for child in element:
            yield from blocks(child)


QUOTES = re.compile(r'“([^”]+)(?:”|$)|"([^"]+)(?:"|$)')


def spans(paragraph):
    cursor = 0
    for ordinal, match in enumerate(QUOTES.finditer(paragraph), 1):
        before = paragraph[cursor:match.start()].strip()
        if before:
            yield "narration", f"n{ordinal}", before
        yield "dialogue", f"q{ordinal}", (match[1] or match[2]).strip()
        cursor = match.end()
    if tail := paragraph[cursor:].strip():
        yield "narration", "end", tail


def pronunciations(path):
    if path is None:
        return lambda text: text
    entries = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(entries, dict) or any(not term.strip() or not isinstance(spoken, str)
                                            or not spoken.strip() for term, spoken in entries.items()):
        raise ValueError("The pronunciation file must map words to nonempty spoken spellings.")
    if not entries:
        return lambda text: text
    terms = sorted(entries, key=len, reverse=True)
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, terms)) + r")(?!\w)", re.I)
    forms = {term.casefold(): entries[term] for term in terms}
    return lambda text: pattern.sub(lambda m: forms.get(m[0].casefold(), m[0]), text)


def prepare(epub, lexicon=None):
    pronounce = pronunciations(lexicon)
    chapters = []
    with ZipFile(epub) as book:
        package_path = xml(book, "META-INF/container.xml").find(".//{*}rootfile").attrib["full-path"]
        package = xml(book, package_path)
        title = package.findtext("./{*}metadata/{*}title") or epub.stem
        manifest = {item.attrib["id"]: item for item in package.findall("./{*}manifest/{*}item")}
        for ref in package.findall("./{*}spine/{*}itemref"):
            item = manifest[ref.attrib["idref"]]
            if (ref.get("linear") == "no" or item.get("media-type") != "application/xhtml+xml"
                    or "nav" in item.get("properties", "").split()):
                continue
            name = member(posixpath.dirname(package_path), item.attrib["href"])
            body = xml(book, name).find(".//{*}body")
            paragraphs = list(blocks(body)) if body is not None else []
            if not paragraphs:
                continue
            heading = next((value for kind, value in paragraphs if kind.startswith("h")), Path(name).stem)
            takes = []
            for index, (_, paragraph) in enumerate(paragraphs, 1):
                for kind, suffix, text in spans(paragraph):
                    takes.append(dict(address=f"{index}.{suffix}", kind=kind, voice="narrator",
                                      text=text, spoken=pronounce(text)))
            chapters.append(dict(title=heading, takes=takes))
    if not chapters:
        raise ValueError("No readable XHTML chapters in the EPUB spine.")
    return dict(title=title, chapters=chapters)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("epub", type=Path)
    parser.add_argument("plan", type=Path, help="Destination for the private JSON plan")
    parser.add_argument("--lexicon", type=Path)
    args = parser.parse_args()
    plan = prepare(args.epub, args.lexicon)
    args.plan.parent.mkdir(parents=True, exist_ok=True)
    with args.plan.open("x", encoding="utf-8") as output:
        json.dump(plan, output, ensure_ascii=False, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
