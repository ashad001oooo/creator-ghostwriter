#!/usr/bin/env python3
"""Check a creator-ghostwriter drafts file. Python 3.8+, no installs, no network.

  check_drafts.py <drafts.md>           check sizes, timing and layout
  check_drafts.py <drafts.md> --week    also require 5 LINKEDIN, 3 REEL, 5 X, 1 NEWSLETTER
  check_drafts.py <drafts.md> --news    also require a dated [NEWS: source link | date] in every piece
  check_drafts.py <drafts.md> --pace 4  the person speaks 4 words a second (from library/style.md)
  check_drafts.py <drafts.md> --seconds 40-90   their Reels run this long, instead of the usual 30-45
  check_drafts.py <drafts.md> --final   also fail on open [CHECK: ...] notes
  check_drafts.py --selftest            check the examples, then plant mistakes that must be caught

Exit 0 = no errors, 1 = errors, 2 = wrong usage. It counts. It can't judge voice or truth.
"""
import datetime
import os
import re
import sys
import unicodedata

WEEK = {"LINKEDIN": 5, "REEL": 3, "X": 5, "NEWSLETTER": 1}
SECONDS = {"REEL": (30, 45), "AD": (15, 30), "LAUNCH": (60, 90)}
TYPES = set(WEEK) | set(SECONDS) | {"CAROUSEL", "YOUTUBE", "PODCAST"}
MAX_PACE = 3.2  # spoken words a second. A guide: reading aloud with a timer is the real test.
STOCK = ["game-changer", "game changer", "in today's world", "in today's fast-paced", "let's dive in",
         "here's the thing", "unlock your", "supercharge", "take it to the next level", "elevate your", "seamless"]
HEAD = re.compile(r"^##\s+([A-Z]+)(?:\s+(\d+))?\s*(?:\|\s*(.*))?$")
CLOCK = r"(\d{1,2}(?::\d{2})?)"
BEAT = re.compile(r"^\[" + CLOCK + r"\s*-\s*" + CLOCK + r"\]$")


def words(text):
    return len([w for w in text.split() if any(c.isalnum() for c in w)])


def secs(clock):
    parts = [int(p) for p in clock.split(":")]
    return parts[0] if len(parts) == 1 else parts[0] * 60 + parts[1]


def x_length(text):
    """X's weighted count: links 23, emoji and most non-Latin scripts 2, the rest 1."""
    text = unicodedata.normalize("NFC", text.strip())
    text, links = re.subn(r"https?://\S+", "", text)
    text = re.sub("[\ufe0e\ufe0f]", "", text)
    total = links * 23
    for ch in text:
        c = ord(ch)
        light = c <= 4351 or 8192 <= c <= 8205 or 8208 <= c <= 8223 or 8242 <= c <= 8247
        total += 1 if light else 2
    return total


def parse(text):
    head, items, cur = [], [], None
    for raw in text.splitlines():
        line = raw.rstrip()
        m = HEAD.match(line)
        if m:
            cur = {"type": m.group(1), "name": (m.group(1) + " " + (m.group(2) or "")).strip(),
                   "title": m.group(3) or "", "lines": []}
            items.append(cur)
        elif cur is None:
            head.append(line)
        else:
            cur["lines"].append(line.strip())
    return head, items


def notes(item, key):
    """All values of [KEY: value] in one piece."""
    out = []
    for line in item["lines"]:
        m = re.match(r"^\[" + re.escape(key) + r":\s*(.*)\]$", line)
        if m:
            out.append(m.group(1).strip())
    return out


def bullets(lines):
    return [l[2:].strip() for l in lines if l.startswith("- ")]


def prose(item):
    return "\n".join(l for l in item["lines"] if not (l.startswith("[") and l.endswith("]"))).strip()


def check_timed(item, err, warn, pace=None):
    low, high = SECONDS[item["type"]]
    limit = max(MAX_PACE, pace * 1.1) if pace else MAX_PACE
    least, most = 70, 100
    if pace or (low, high) != (30, 45):  # measured from the person, so it wins over the usual size
        least, most = min(70, int(low * 2.3)), max(100, int(high * (pace or 2.3)))
    beats, cur = [], None
    for line in item["lines"]:
        m = BEAT.match(line)
        if m:
            cur = [secs(m.group(1)), secs(m.group(2)), 0]
            beats.append(cur)
        elif line.startswith("- "):
            if cur is None:
                err("spoken line before the first [00-03] time")
            else:
                cur[2] += words(line[2:])
    if not beats:
        return err("no times, such as [00-03]")
    if beats[0][0] != 0:
        err("times must start at 00")
    for a, b in zip(beats, beats[1:]):
        if a[1] != b[0]:
            err("times don't join: one ends at %d, the next starts at %d" % (a[1], b[0]))
    for start, end, count in beats:
        if end <= start:
            err("time %d-%d runs backwards" % (start, end))
        elif count / (end - start) > limit * 1.15:
            warn("%d-%d seconds is a rush: %d words" % (start, end, count))
    total, spoken = beats[-1][1], sum(b[2] for b in beats)
    if not low <= total <= high:
        err("%d seconds, needs %d-%d" % (total, low, high))
    if item["type"] == "REEL" and not least <= spoken <= most:
        err("%d spoken words, needs %d-%d" % (spoken, least, most))
    if total > 0 and spoken / total > limit:
        err("%.1f words a second, too fast to say (limit %.1f)" % (spoken / total, limit))
    if item["type"] == "REEL" and beats[0][1] > 3:
        err("the hook runs to %d seconds, limit 3" % beats[0][1])
    if not notes(item, "VISUAL"):
        err("no [VISUAL: ...] line")
    return "%ds, %d spoken words" % (total, spoken)


def check_youtube(item, err, warn, pace=None):
    limit = max(MAX_PACE, pace * 1.1) if pace else MAX_PACE
    titles, thumbs, length = notes(item, "TITLE"), notes(item, "THUMBNAIL"), notes(item, "LENGTH")
    if len(titles) < 3:
        err("%d title options, needs 3" % len(titles))
    for t in titles:
        if len(t) > 100:
            err("title is %d characters, YouTube allows 100" % len(t))
    if not thumbs:
        err("no [THUMBNAIL: ...] text")
    for t in thumbs:
        if words(t) > 5:
            err("thumbnail text is %d words, limit 5" % words(t))
    chapters = [secs(m.group(1)) for m in (re.match(r"^\[CHAPTER " + CLOCK + r"\s*\|", l) for l in item["lines"]) if m]
    if len(chapters) < 3 or chapters[0] != 0:
        err("needs 3 or more chapters, the first at 00:00")
    if not length or not re.fullmatch(CLOCK, length[0]):
        err("no [LENGTH: 08:00]")
        end = None
    else:
        end = secs(length[0])
    marks = chapters + ([end] if end is not None else [])
    if any(b - a < 10 for a, b in zip(marks, marks[1:])):
        err("chapters must run in order and last 10 seconds or more")
    opening, inside = [], False
    for line in item["lines"]:
        if line.startswith("[OPENING"):
            inside = True
        elif line.startswith("[CHAPTER"):
            inside = False
        elif inside:
            opening.append(line)
    count = sum(words(b) for b in bullets(opening))
    if not count:
        err("the first 30 seconds aren't written under [OPENING 00:00-00:30]")
    elif count > 30 * limit:
        err("the opening is %d words, too many for 30 seconds" % count)
    spoken = sum(words(b) for b in bullets(item["lines"]))
    if end and spoken / end > limit:
        err("%d spoken words won't fit in %s" % (spoken, length[0]))
    return "%d titles, %d chapters, %d-word opening" % (len(titles), len(chapters), count)


def check_item(item, err, warn, pace=None):
    kind, body = item["type"], prose(item)
    if kind in SECONDS:
        return check_timed(item, err, warn, pace)
    if kind == "YOUTUBE":
        return check_youtube(item, err, warn, pace)
    if kind == "LINKEDIN":
        n = words(body)
        if not 70 <= n <= 130:
            err("%d words, needs 70-130" % n)
        return "%d words" % n
    if kind == "X":
        sizes = [x_length(p) for p in re.split(r"(?m)^---$", body)]
        for n in sizes:
            if n == 0:
                err("empty post")
            if n >= 280:
                err("%d characters, must be under 280" % n)
        return "/".join(map(str, sizes)) + " characters"
    if kind == "NEWSLETTER":
        n = words(body)
        if not 180 <= n <= 300:
            err("%d words, needs 180-300" % n)
        for key in ("SUBJECT", "PREVIEW"):
            if not any(notes(item, key)):
                err("no [%s: ...]" % key)
        return "%d words" % n
    if kind == "CAROUSEL":
        slides, cur = [], None
        for line in item["lines"]:
            if re.match(r"^\[SLIDE \d+\]$", line):
                cur = [0]
                slides.append(cur)
            elif line.startswith("- ") and cur is not None:
                cur[0] += words(line[2:])
        if not 5 <= len(slides) <= 10:
            err("%d slides, needs 5-10" % len(slides))
        for i, (n,) in enumerate(slides, 1):
            if not 1 <= n <= 30:
                err("slide %d has %d words, needs 1-30" % (i, n))
        return "%d slides" % len(slides)
    qs = bullets(item["lines"])  # PODCAST
    if not 8 <= len(qs) <= 12:
        err("%d questions, needs 8-12" % len(qs))
    for q in qs:
        if not q.rstrip('"').endswith("?"):
            err("not a question: " + q[:50])
    intro = notes(item, "INTRO")
    if not intro or words(intro[0]) >= 60:
        err("needs an [INTRO: ...] under 60 words")
    return "%d questions" % len(qs)


def first_words(item):
    spoken = item["type"] in SECONDS or item["type"] in ("YOUTUBE", "PODCAST", "CAROUSEL")
    source = bullets(item["lines"]) if spoken else [l for l in prose(item).splitlines() if l]
    return " ".join(re.sub(r"[^\w ]", "", source[0].lower()).split()[:5]) if source else ""


def check_news(value, today, err, warn):
    link, _, day = (p.strip() for p in value.partition("|"))
    if not re.match(r"https?://\S+$", link):
        err("NEWS needs the source link first")
    elif "news.google.com" in link:
        err("NEWS links to Google News. Link the page you read")
    try:
        age = (today - datetime.date.fromisoformat(day)).days
    except ValueError:
        return err("NEWS needs the date it happened, such as 2027-01-05")
    if age < 0:
        err("NEWS date is in the future: " + day)
    elif age > 3:
        warn("the news is %d days old" % age)


def check(text, week=False, final=False, news=False, today=None, pace=None):
    """Returns (errors, warnings, report lines)."""
    errors, warns, report = [], [], []
    head, items = parse(text)
    if not any(l.startswith("STATUS:") for l in head):
        errors.append("FILE: no STATUS line at the top, such as STATUS: DRAFT, not approved")
    pieces = [i for i in items if i["type"] in TYPES]
    for i in items:
        if i["type"] not in TYPES and i["type"] != "SOURCES":
            errors.append("%s: unknown type" % i["name"])
    # A heading the parser can't read would silently vanish into the piece above it.
    for line in text.splitlines():
        if re.match(r"^#{1,4}\s*(%s)\b" % "|".join(sorted(TYPES)), line, re.I) and not HEAD.match(line.rstrip()):
            errors.append("FILE: heading not in the right layout: " + line.strip()[:60])
    if not pieces:
        errors.append("FILE: no drafts found")
    sources = [i for i in items if i["type"] == "SOURCES"]
    if not sources or not any(sources[0]["lines"]):
        errors.append("FILE: no ## SOURCES, or it's empty")
    seen = {}
    for item in pieces:
        name = item["name"]
        size = check_item(item, lambda m: errors.append(name + ": " + m), lambda m: warns.append(name + ": " + m), pace)
        report.append("%-13s %-38s %s" % (name, item["title"][:38], size or ""))
        stories = notes(item, "NEWS")
        if news and not stories:
            errors.append(name + ": no [NEWS: source link | date]")
        for value in stories:
            check_news(value, today or datetime.date.today(), lambda m: errors.append(name + ": " + m),
                       lambda m: warns.append(name + ": " + m))
        if notes(item, "PAID") and not any(notes(item, "AD LABEL")):
            errors.append(name + ": paid work without [AD LABEL: ...]")
        start = first_words(item)
        if start and start in seen:
            errors.append("%s: opens the same way as %s" % (name, seen[start]))
        seen.setdefault(start, name)
        blob = " ".join(item["lines"]).lower().replace("\u2019", "'")
        for phrase in STOCK:
            if phrase in blob:
                warns.append('%s: stock phrase "%s"' % (name, phrase))
        for gap in re.findall(r"\[CHECK:?\s*([^\]]*)\]", "\n".join(item["lines"])):
            (errors if final else warns).append("%s: client must confirm: %s" % (name, gap))
    if week:
        for kind, need in WEEK.items():
            have = sum(i["type"] == kind for i in pieces)
            if have != need:
                errors.append("FILE: %d %s, the weekly pack needs %d" % (have, kind, need))
    return errors, warns, report


def cut_time(scripts):
    """Drop every beat of the launch video after its first two."""
    m = re.search(r"(?ms)^## LAUNCH .*?(?=^## )", scripts)
    marks = [b.start() for b in re.finditer(r"(?m)^\[\d+(?::\d+)?-\d+(?::\d+)?\]$", m.group(0))]
    return scripts[:m.start()] + m.group(0)[:marks[2]] + "\n" + scripts[m.end():]


def selftest():
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples")

    def load(name):
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            return f.read()

    week, scripts, bad = load("sample-week.md"), load("sample-scripts.md"), []

    def expect(label, ok):
        if not ok:
            bad.append(label)
        print("%s  %s" % ("ok  " if ok else "FAIL", label))

    expect("sample week passes", not check(week, week=True, final=True)[0])
    expect("sample scripts pass", not check(scripts, final=True)[0])
    # a, space, link, space, emoji, space, one Hindi letter
    expect("X count: link 23, emoji 2, Hindi 1",
           x_length("a https://example.com/long/path \U0001F600 \u0915") == 1 + 1 + 23 + 1 + 2 + 1 + 1)

    def cut(text, name):  # remove one whole piece
        return re.sub(r"(?ms)^## %s \|.*?(?=^## )" % name, "", text)

    def add(text, name, extra):  # put a line at the start of one piece
        return re.sub(r"(?m)^(## %s \|.*)$" % name, lambda m: m.group(1) + "\n" + extra, text)

    same = "Same five words open this"
    plants = [
        (week, "missing post", cut(week, "LINKEDIN 5"), "weekly pack needs 5"),
        (week, "long LinkedIn post", add(week, "LINKEDIN 1", "word " * 80), "needs 70-130"),
        (week, "long X post", add(week, "X 1", "a" * 280), "must be under 280"),
        (week, "newsletter without a subject", week.replace("[SUBJECT:", "[SUBJ:"), "no [SUBJECT"),
        (week, "gap in the times", week.replace("[00-03]", "[00-02]", 1), "times don't join"),
        (week, "too many spoken words", week.replace("[00-03]", "[00-03]\n- " + "bolo " * 60, 1), "needs 70-100"),
        (week, "same opening twice", add(add(week, "X 1", same), "X 2", same), "opens the same way"),
        (week, "paid work without a label", add(week, "X 1", "[PAID: Brand]"), "paid work without"),
        (week, "open fact at the end", add(week, "X 1", "[CHECK: the price]"), "client must confirm"),
        (week, "no sources", week.split("## SOURCES")[0], "no ## SOURCES"),
        (week, "broken heading", week.replace("## X 2 |", "## X two |"), "heading not in the right layout"),
        (scripts, "chapter not at 00:00", scripts.replace("[CHAPTER 00:00 |", "[CHAPTER 00:05 |"), "first at 00:00"),
        (scripts, "only two titles", scripts.replace("[TITLE:", "[OLD:", 1), "needs 3"),
        (scripts, "launch video too short", cut_time(scripts), "needs 60-90"),
        (scripts, "podcast line that isn't a question",
         re.sub(r"(?ms)(^## PODCAST .*?^- [^\n]*)\?$", r"\1.", scripts, count=1), "not a question"),
        (scripts, "wordy slide", scripts.replace("[SLIDE 1]", "[SLIDE 1]\n- " + "word " * 31), "needs 1-30"),
    ]
    for original, label, text, needle in plants:
        found = any(needle in e for e in check(text, week=original is week, final=True)[0])
        expect("caught: " + label, text != original and found)
    fast = week.replace("[00-03]", "[00-03]\n- " + "bolo " * 5, 1)
    fast = re.sub(r"(?m)^(- .*)$", lambda m: m.group(1) + " aur haan sun lo", fast)
    expect("a fast speaker is allowed more words", any("REEL" in e and "needs 70-100" in e for e in check(fast)[0])
           and not any("REEL" in e and "words" in e for e in check(fast, pace=4.5)[0]))
    day = datetime.date(2027, 1, 5)
    for label, line, needle in [
            ("news without a source", "", "no [NEWS"),
            ("news linking to Google News", "[NEWS: https://news.google.com/rss/articles/x | 2027-01-05]", "Google News"),
            ("news without a date", "[NEWS: https://example.com/a]", "needs the date"),
            ("news from the future", "[NEWS: https://example.com/a | 2027-01-06]", "in the future")]:
        text = add(week, "X 1", line)
        expect("caught: " + label, any(e.startswith("X 1:") and needle in e for e in check(text, news=True, today=day)[0]))
    dated = add(week, "X 1", "[NEWS: https://example.com/a | 2027-01-05]")
    expect("dated news passes", not any(e.startswith("X 1:") for e in check(dated, news=True, today=day)[0]))
    print("%d failed" % len(bad) if bad else "all passed")
    return 1 if bad else 0


def main(args):
    for stream in (sys.stdout, sys.stderr):  # Windows consoles can't print every script and would crash
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    pace = None
    if "--pace" in args:
        i = args.index("--pace")
        try:
            pace = float(args[i + 1])
        except (IndexError, ValueError):
            print("--pace needs a number, such as --pace 3.8")
            return 2
        if not 1 <= pace <= 6:
            print("--pace is words a second, from 1 to 6")
            return 2
        args = args[:i] + args[i + 2:]
    if "--seconds" in args:
        i = args.index("--seconds")
        m = re.fullmatch(r"(\d+)-(\d+)", args[i + 1]) if i + 1 < len(args) else None
        if not m or not 5 <= int(m.group(1)) < int(m.group(2)) <= 180:
            print("--seconds needs a range from 5 to 180, such as --seconds 40-90")
            return 2
        SECONDS["REEL"] = (int(m.group(1)), int(m.group(2)))
        args = args[:i] + args[i + 2:]
    flags = {a for a in args if a.startswith("--")}
    paths = [a for a in args if not a.startswith("--")]
    if flags == {"--selftest"} and not paths:
        return selftest()
    if "--help" in flags or flags - {"--week", "--final", "--news"} or len(paths) != 1 or not os.path.isfile(paths[0]):
        print(__doc__)
        return 0 if "--help" in flags else 2
    with open(paths[0], encoding="utf-8") as f:
        errors, warns, report = check(f.read(), "--week" in flags, "--final" in flags, "--news" in flags, pace=pace)
    print("\n".join(report))
    for w in warns:
        print("WARN  " + w)
    for e in errors:
        print("ERROR " + e)
    print("%d errors, %d warnings" % (len(errors), len(warns)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
