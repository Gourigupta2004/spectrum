"""
The Help page is the User Guide for Institutions, and the guide is a PDF the
team uploads in the admin. This reads that PDF into what the page shows: the
cover, "How to use this guide", each part and its numbered steps (wording,
IMPORTANT / CAUTION notes, the screenshot), and the closing page.

It relies on the guide's own layout, which every edition keeps:
  * a part opens on a page reading "PART A", its title, then "Steps 01–03";
  * a step is a page with "STEP 01 | Title", bullets starting "•", an optional
    note starting "IMPORTANT •" or "CAUTION •", and one screenshot;
  * "How to use this guide" lists each part as "PART A — NAME Steps 01–03 | …".
Parts, steps and wording can change freely between editions. A PDF with no
such steps is refused, and the guide already on the site stays.
"""

import io
import re
import secrets
from collections import Counter
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from spectrum.storages import public_storage

DASH = r"[—–-]"
FOOTER = re.compile(r"\|\s*\d+$")
STEP = re.compile(r"^STEP\s+(\d+)\s*\|\s*(.+)$", re.I)
PART_OPEN = re.compile(r"^PART\s+([A-Z])$")
PART_LINE = re.compile(rf"^PART\s+([A-Z])\s+{DASH}\s+(.+)$")
PART_ROW = re.compile(rf"^PART\s+([A-Z])\s+{DASH}\s+(.+?)\s+(Steps?\s+\d+\s*{DASH}\s*\d+)\s*\|\s*(.+)$")
RANGE = re.compile(rf"^Steps?\s+\d+(\s*{DASH}\s*\d+)?$", re.I)
LISTED = re.compile(r"^(\d{1,3})\s+(.+)$")
NOTE = re.compile(r"^([A-Z]{3,12})\s*•\s*(.+)$")
SENTENCE_END = (".", "!", "?", ":", "”", '"', "’")

# Screenshots wider than this are scaled down; nothing on the page shows them larger.
MAX_IMAGE_WIDTH = 2000
MIN_IMAGE_WIDTH = 300


@dataclass
class Shot:
    data: bytes
    extension: str
    width: int
    height: int


@dataclass
class ParsedGuide:
    content: dict
    shots: dict[str, Shot] = field(default_factory=dict)  # step number -> its screenshot

    @property
    def steps(self) -> int:
        return sum(len(part["steps"]) for part in self.content["parts"])


def _clean(text: str) -> list[str]:
    lines = (re.sub(r"\s+", " ", line).strip() for line in (text or "").splitlines())
    return [line for line in lines if line and not FOOTER.search(line)]


def _is_heading(line: str) -> bool:
    return line == line.upper() and any(c.isalpha() for c in line) and len(line) <= 60 and not line.endswith(".")


def _paragraphs(lines: list[str]) -> list[str]:
    """A PDF breaks a paragraph wherever the line ran out: a line is joined to
    the one before unless that one ended a sentence."""
    out: list[str] = []
    for line in lines:
        if out and not out[-1].endswith(SENTENCE_END):
            out[-1] = f"{out[-1]} {line}"
        else:
            out.append(line)
    return out


def _screenshot(page) -> Shot | None:
    from PIL import Image

    best = None
    for item in page.images:
        try:
            image = Image.open(io.BytesIO(item.data))
            image.load()
        except Exception:
            continue
        if image.width >= MIN_IMAGE_WIDTH and (best is None or image.width * image.height > best[1].width * best[1].height):
            best = (item, image)
    if best is None:
        return None
    item, image = best
    if image.format == "JPEG" and image.width <= MAX_IMAGE_WIDTH:
        return Shot(item.data, "jpg", image.width, image.height)
    if image.width > MAX_IMAGE_WIDTH:
        image = image.resize((MAX_IMAGE_WIDTH, round(image.height * MAX_IMAGE_WIDTH / image.width)), Image.LANCZOS)
    out = io.BytesIO()
    image.convert("RGB").save(out, "JPEG", quality=88, optimize=True)
    return Shot(out.getvalue(), "jpg", image.width, image.height)


def _cover(lines: list[str]) -> dict:
    unique = list(dict.fromkeys(lines))
    # The cover's text is drawn twice in the file; a clipped copy of a line is not a line.
    unique = [a for a in unique if not any(b != a and b.startswith(a) for b in unique)]
    title = unique[0] if unique else ""
    rest = unique[1:]
    sections_line = next((line for line in rest if "•" in line), "")
    subtitle = next((line for line in rest if line != sections_line), "")
    return {
        "title": title,
        "subtitle": subtitle,
        "sections": [part.strip() for part in sections_line.split("•") if part.strip()],
        "warnings": [line for line in rest if line not in (subtitle, sections_line)],
    }


def _how_to(lines: list[str], parts: dict) -> dict:
    title = lines[0] if lines and not PART_ROW.match(lines[0]) else ""
    aside_title, aside_lines, aside_before, closing = "", [], "", []
    in_aside = False
    last_row = max((i for i, line in enumerate(lines) if PART_ROW.match(line)), default=-1)
    for i, line in enumerate(lines[1:] if title else lines, start=1 if title else 0):
        row = PART_ROW.match(line)
        if row:
            letter, short, steps, summary = row.groups()
            parts.setdefault(letter, {}).update(shortTitle=short, range=steps, summary=summary)
            if in_aside and not aside_before:
                aside_before = letter
            in_aside = False
        elif _is_heading(line) and i < last_row and not aside_title:
            aside_title, in_aside = line, True
        elif in_aside:
            aside_lines.append(line)
        elif i > last_row:
            closing.append(line)
    return {
        "title": title,
        "nextStage": ({"title": aside_title, "text": _paragraphs(aside_lines), "before": aside_before}
                      if aside_title else None),
        "closing": " ".join(closing),
    }


def _part_page(lines: list[str], parts: dict) -> None:
    start = next(i for i, line in enumerate(lines) if PART_OPEN.match(line))
    letter = PART_OPEN.match(lines[start]).group(1)
    part = parts.setdefault(letter, {})
    rest = lines[start + 1:]
    if rest:
        part["title"] = rest.pop(0)
    intro, aside_title, aside, listed = [], "", [], {}
    for line in rest:
        number = LISTED.match(line)
        if RANGE.match(line):
            part.setdefault("range", line)
            part["pageRange"] = line
        elif number:
            listed[number.group(1).zfill(2)] = number.group(2)
        elif _is_heading(line) and intro and not aside_title:
            aside_title = line
        elif aside_title:
            aside.append(line)
        else:
            intro.append(line)
    part["intro"] = " ".join(intro)
    part["aside"] = {"title": aside_title, "text": " ".join(aside)} if aside_title else None
    part["listed"] = listed


def _step_page(lines: list[str], parts: dict) -> tuple[str, dict]:
    at = next(i for i, line in enumerate(lines) if STEP.match(line))
    number, title = STEP.match(lines[at]).groups()
    number = number.zfill(2)
    letter, part_title = "", ""
    for line in lines[:at]:
        match = PART_LINE.match(line)
        if match:
            letter, part_title = match.groups()
    points: list[str] = []
    note = None
    for line in lines[at + 1:]:
        flagged = NOTE.match(line)
        if line.startswith("•"):
            points.append(line.lstrip("• ").strip())
        elif flagged and note is None:
            note = {"kind": flagged.group(1), "text": flagged.group(2)}
        elif note is not None:
            note["text"] = f"{note['text']} {line}"
        elif points:
            points[-1] = f"{points[-1]} {line}"
        else:
            points.append(line)
    if not letter:
        # A step page without its part's name belongs to the part before it.
        letter = next(reversed(parts), "A")
    part = parts.setdefault(letter, {})
    if part_title:
        part.setdefault("title", part_title)
    step = {"number": number, "title": title, "points": [p for p in points if p], "note": note}
    part.setdefault("steps", []).append(step)
    return number, step


def parse_guide(source) -> ParsedGuide:
    """Read an uploaded guide. Raises ValidationError, in words for the admin, when it can't be shown."""
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(source)
        if reader.is_encrypted:
            raise ValidationError("This PDF is password-protected. Upload it without a password.")
        pages = list(reader.pages)
        texts = [_clean(page.extract_text()) for page in pages]
    except ValidationError:
        raise
    except (PyPdfError, OSError, ValueError, KeyError) as error:
        raise ValidationError("This file could not be read as a PDF. Export the guide as a PDF and try again.") \
            from error

    # The running header: the line most pages open with.
    firsts = Counter(lines[0] for lines in texts[1:] if lines)
    header = firsts.most_common(1)[0][0] if firsts and firsts.most_common(1)[0][1] > len(texts) / 2 else None

    parts: dict[str, dict] = {}
    shots: dict[str, Shot] = {}
    cover = {"title": header or "", "subtitle": "", "sections": [], "warnings": []}
    how_to = {"title": "", "nextStage": None, "closing": ""}
    closing = {"title": "", "text": ""}

    for index, (page, lines) in enumerate(zip(pages, texts)):
        body = lines[1:] if index and header and lines and lines[0] == header else lines
        if not body:
            continue
        if any(STEP.match(line) for line in body):
            number, step = _step_page(body, parts)
            shot = _screenshot(page)
            if shot:
                shots[number] = shot
                step.update(width=shot.width, height=shot.height)
        elif any(PART_OPEN.match(line) for line in body):
            _part_page(body, parts)
        elif any(PART_ROW.match(line) for line in body):
            how_to = _how_to(body, parts)
        elif index == 0:
            cover = _cover(lines)
        else:
            closing = {"title": body[0], "text": " ".join(body[1:])}

    out = []
    for letter, part in parts.items():
        steps = part.get("steps") or []
        if not steps:
            continue
        listed = part.get("listed") or {}
        title = part.get("title") or part.get("shortTitle") or f"PART {letter}"
        out.append({
            "letter": letter,
            "title": title,
            "shortTitle": part.get("shortTitle") or title,
            "range": part.get("range") or f"Steps {steps[0]['number']}–{steps[-1]['number']}",
            "summary": part.get("summary") or part.get("intro") or "",
            "intro": part.get("intro") or part.get("summary") or "",
            "aside": part.get("aside"),
            "steps": [{**step, "listed": listed.get(step["number"]) or step["title"]} for step in steps],
        })
    if not out:
        raise ValidationError(
            "No steps were found in this PDF, so the Help page was left as it is. Each step needs its own page "
            "headed like “STEP 01 | Open the Spectrum website”, as in the current guide.")
    return ParsedGuide({"cover": cover, "howTo": how_to, "parts": out, "help": closing}, shots)


def _images_of(content: dict) -> list[str]:
    return [step["image"] for part in (content or {}).get("parts", []) for step in part["steps"] if step.get("image")]


def store_guide(page, parsed: ParsedGuide, pdf=None) -> None:
    """Make `parsed` the guide on the site: save its screenshots, then the page.
    The previous edition's screenshots are removed once the new one is in."""
    storage = public_storage()
    folder = f"help/{secrets.token_hex(6)}"
    old_images = _images_of(page.content)
    for part in parsed.content["parts"]:
        for step in part["steps"]:
            shot = parsed.shots.get(step["number"])
            step["image"] = (storage.save(f"{folder}/step-{step['number']}.{shot.extension}", ContentFile(shot.data))
                             if shot else "")
    page.content = parsed.content
    page.read_at = timezone.now()
    if pdf is not None:
        page.pdf = pdf
    page.save()

    def remove_old():
        for name in old_images:
            try:
                storage.delete(name)
            except Exception:  # a leftover file is harmless; never fail the upload over it
                pass

    transaction.on_commit(remove_old)


def public_guide(page) -> dict:
    """What /api/pages/help/ returns: the guide with its screenshots' addresses, or none yet."""
    from apps.core.models import public_url, storage_url

    if not (page.content or {}).get("parts"):
        return {"guide": None, "pdf": ""}
    guide = {**page.content, "parts": [
        {**part, "steps": [{**step, "image": storage_url(step.get("image") or "")} for step in part["steps"]]}
        for part in page.content["parts"]
    ]}
    return {"guide": guide, "pdf": public_url(page.pdf)}
