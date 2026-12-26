#!/usr/bin/env python3
"""Find what a person has said and written in public, and measure how they do it.
Python 3.8+, no installs, no keys, no login.

  study.py who     "Full Name"                                   who is this? channels and podcasts with that name
  study.py find    clients/<name> --name "Full Name" [--channel @handle]
                                                                 list videos, Shorts, streams, interviews, podcasts, links, and save their YouTube posts
  study.py read    clients/<name> [--limit 60]                   save the spoken words of pieces not read yet
  study.py feed    clients/<name> <blog or newsletter address>   save the full text of their recent articles
  study.py style   clients/<name>                                measure how they speak and how they write
  study.py like    clients/<name> "topic" [--kind short]         their own pieces closest to a topic, to model a draft on
  study.py compare clients/<name> <drafts.md>                    is a draft inside their normal range? any copied lines?
  study.py --selftest                                            check the logic, no internet

Everything lands in clients/<name>/library/. Run read again to continue where it stopped.
Add pieces by hand as library/<anything>.txt: this top, a blank line, then the words.
  TITLE: ...
  KIND: linkedin
  URL: ...
Spoken kinds: video short live reel tiktok story talk. Written kinds: x linkedin threads caption
facebook community newsletter article.
guest and podcast are kept out of the counts. Several short posts can share a file, with a line of only --- between them.
"""
import argparse
import collections
import html
import json
import math
import os
import re
import ssl
import sys
import tempfile
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/143.0 Safari/537.36")
YT = "https://www.youtube.com"
SPOKEN = {"video", "short", "live", "reel", "tiktok", "story", "talk"}  # guest and podcast have a host in them too
WRITTEN = {"x", "linkedin", "threads", "caption", "facebook", "community", "newsletter", "article"}


def fetch(url, data=None):
    ctx = ssl.create_default_context()
    if os.path.exists("/etc/ssl/cert.pem"):
        ctx.load_verify_locations("/etc/ssl/cert.pem")
    head = {"User-Agent": UA, "Accept-Language": "en"}
    body = None
    if data is not None:
        head["Content-Type"] = "application/json"
        body = json.dumps(data).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=head), timeout=30, context=ctx) as r:
        return r.read().decode("utf-8", "replace")


def walk(node):
    """Every dict inside a JSON tree, in page order."""
    stack = [node]
    while stack:
        x = stack.pop()
        if isinstance(x, dict):
            yield x
            stack.extend(reversed(list(x.values())))
        elif isinstance(x, list):
            stack.extend(reversed(x))


def text_of(node):
    if not isinstance(node, dict):
        return ""
    return node.get("content") or node.get("simpleText") or "".join(r.get("text", "") for r in node.get("runs", []))


def cards(tree):
    """Video cards on a YouTube page: id, title, who uploaded it, when, how long."""
    for d in walk(tree):
        if "shortsLockupViewModel" in d:
            v = d["shortsLockupViewModel"]
            vid = next((x["videoId"] for x in walk(v) if isinstance(x.get("videoId"), str)), None)
            title = text_of(v.get("overlayMetadata", {}).get("primaryText", {}))
            if vid and title:
                yield {"id": vid, "title": title, "by": "", "when": "", "length": "",
                       "views": next((w for w in (text_of(x) for x in walk(v.get("overlayMetadata", {}))) if w.endswith("views")), "")}
        elif "lockupViewModel" in d:
            v = d["lockupViewModel"]
            if v.get("contentType") not in (None, "LOCKUP_CONTENT_TYPE_VIDEO"):
                continue
            meta = v.get("metadata", {}).get("lockupMetadataViewModel", {})
            parts = [text_of(p.get("text", {})) for x in walk(meta.get("metadata", {})) for p in x.get("metadataParts", [])]
            flat = json.dumps(v)
            length = re.search(r'"text": "(\d+(?::\d\d)+)"', flat)
            if v.get("contentId"):
                yield {"id": v["contentId"], "title": text_of(meta.get("title", {})), "by": parts[0] if parts else "",
                       "when": next((p for p in parts if p.endswith("ago")), ""), "length": length.group(1) if length else "",
                       "views": next((p for p in parts if p.endswith("views")), "")}
        elif "videoRenderer" in d:
            v = d["videoRenderer"]
            if v.get("videoId"):
                yield {"id": v["videoId"], "title": text_of(v.get("title", {})), "by": text_of(v.get("ownerText", {})),
                       "when": text_of(v.get("publishedTimeText", {})), "length": text_of(v.get("lengthText", {})),
                       "views": text_of(v.get("shortViewCountText", {}))}


def page_data(page):
    m = re.search(r"ytInitialData\s*=\s*(\{.*?\});\s*</script>", page, re.S)
    return json.loads(m.group(1)) if m else {}


def next_token(tree):
    tokens = [d["continuationCommand"]["token"] for d in walk(tree)
              if isinstance(d.get("continuationCommand"), dict) and "token" in d["continuationCommand"]]
    return tokens[-1] if tokens else None


def channel_items(channel, tab, kind, cap=5000):
    page = fetch("%s/%s/%s?hl=en" % (YT, channel, tab))
    tree = page_data(page)
    picked = [d["tabRenderer"] for d in walk(tree) if d.get("tabRenderer", {}).get("selected")]
    # YouTube sends the home tab when a channel has no such tab, so check which one came back.
    url = json.dumps(picked[0].get("endpoint", {})) if picked else ""
    if "/" + tab not in url:
        return []
    version = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', page)
    out, tree, pages = {}, picked[0], 0
    while tree and len(out) < cap:
        before = len(out)
        for c in cards(tree):
            out.setdefault(c["id"], dict(c, kind=kind))
        token = next_token(tree)
        if not token or not version or (pages and len(out) == before):
            break
        pages += 1
        time.sleep(0.4)
        tree = json.loads(fetch(YT + "/youtubei/v1/browse?prettyPrint=false", {
            "context": {"client": {"clientName": "WEB", "clientVersion": version.group(1), "hl": "en"}},
            "continuation": token}))
    return list(out.values())


def mentions(name, text):
    """True if every part of the name is in the text."""
    low = text.lower()
    return all(p in low for p in name.lower().split())


def guest_items(name, own_ids):
    out = {}
    for query in ('"%s" podcast', '"%s" interview', '"%s" podcast full episode'):
        for c in cards(page_data(fetch(YT + "/results?hl=en&search_query=" + urllib.parse.quote(query % name)))):
            if c["id"] not in own_ids and c["length"] and mentions(name, c["title"]):
                out.setdefault(c["id"], dict(c, kind="guest"))
    return list(out.values())


def podcast_items(name):
    raw = fetch("https://itunes.apple.com/search?media=podcast&entity=podcastEpisode&limit=200&term=" + urllib.parse.quote(name))
    out = []
    for r in json.loads(raw).get("results", []):
        if mentions(name, r.get("trackName", "") + " " + (r.get("description") or "")):
            out.append({"id": "apple-%s" % r.get("trackId"), "title": r.get("trackName", ""), "by": r.get("collectionName", ""),
                        "when": (r.get("releaseDate") or "")[:10], "length": "", "kind": "podcast", "url": r.get("trackViewUrl", "")})
    return out


def number(words):
    """'1.2M views' or '120K subscribers' as a number, 0 if there isn't one."""
    m = re.match(r"([\d.,]+)\s*([KMB]?)", words or "")
    return float(m.group(1).replace(",", "")) * {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}[m.group(2)] if m else 0.0


def channels(name):
    tree = page_data(fetch(YT + "/results?hl=en&sp=EgIQAg%3D%3D&search_query=" + urllib.parse.quote(name)))
    out = []
    for c in (d["channelRenderer"] for d in walk(tree) if "channelRenderer" in d):
        handle, size = text_of(c.get("subscriberCountText", {})), text_of(c.get("videoCountText", {}))
        out.append({"title": text_of(c.get("title", {})), "handle": handle, "size": size,
                    "about": text_of(c.get("descriptionSnippet", {}))[:140]})
    return out


def sure_channel(name, found):
    """The one channel that must be them, or None. Same name, and ten times bigger than any other with that name."""
    same = sorted((c for c in found if c["title"].lower().strip() == name.lower().strip()), key=lambda c: -number(c["size"]))
    if same and number(same[0]["size"]) >= 1000 and (len(same) == 1 or number(same[0]["size"]) >= 10 * number(same[1]["size"])):
        return same[0]
    return None


def community_posts(channel):
    """Their own posts on the YouTube Posts tab. It's writing, and it opens without a login."""
    tree = page_data(fetch("%s/%s/posts?hl=en" % (YT, channel)))
    posts = [d["backstagePostRenderer"] for d in walk(tree) if "backstagePostRenderer" in d]
    first = collections.Counter(text_of(p.get("authorText", {})) for p in posts).most_common(1)
    return [text_of(p.get("contentText", {})) for p in posts
            if text_of(p.get("authorText", {})) == first[0][0] and text_of(p.get("contentText", {})).strip()]


def channel_links(channel):
    """Where they send people: their other accounts, site and newsletter."""
    tree = page_data(fetch("%s/%s/about?hl=en" % (YT, channel)))
    return [(text_of(v.get("title", {})), text_of(v.get("link", {}))) for v in
            (d["channelExternalLinkViewModel"] for d in walk(tree) if "channelExternalLinkViewModel" in d)]


def cmd_who(a):
    print("YouTube channels")
    for c in channels(a.name)[:8]:
        print("- %s | %s | %s | %s" % (c["title"], c["handle"], c["size"], c["about"]))
    raw = fetch("https://itunes.apple.com/search?media=podcast&entity=podcast&limit=8&term=" + urllib.parse.quote(a.name))
    print("\nPodcast shows")
    for p in json.loads(raw).get("results", []):
        print("- %s | by %s | %s" % (p.get("collectionName", ""), p.get("artistName", ""), p.get("collectionViewUrl", "")))
    return 0


def folder(client):
    path = os.path.join(client, "library")
    os.makedirs(path, exist_ok=True)
    return path


def load(client):
    try:
        with open(os.path.join(folder(client), "index.json"), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save(client, index):
    path = os.path.join(folder(client), "index.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def table(client, index):
    """What was found and how much of it was read."""
    rows = collections.OrderedDict()
    for v in index.values():
        row = rows.setdefault(v["kind"], collections.Counter())
        row["found"] += 1
        row[v.get("status", "not read")] += 1
    for p in by_hand(client, index):
        row = rows.setdefault(p["kind"], collections.Counter())
        row["found"] += 1
        row["read"] += 1
    lines = ["| Kind | Found | Read | No captions | Failed | Not read |", "|---|---|---|---|---|---|"]
    for kind, r in rows.items():
        lines.append("| %s | %d | %d | %d | %d | %d |" % (
            kind, r["found"], r["read"], r["no captions"], r["failed"], r["not read"] + r["listen"]))
    return "\n".join(lines)


def cmd_find(a):
    index = load(a.client)
    found, problems = [], []

    def attempt(label, fn):
        try:
            got = fn()
            print("%-22s %d" % (label, len(got)))
            found.extend(got)
        except Exception as e:  # one closed door must not lose the others
            problems.append("%s: %s" % (label, e))
    if not a.channel:
        options = channels(a.name)
        pick = sure_channel(a.name, options)
        if pick:
            a.channel = pick["handle"]
            print("Channel: %s, %s, %s. Check that this is the right person." % (pick["title"], pick["handle"], pick["size"]))
        else:
            print("Not sure which channel is theirs, so none was used. If one of these is, run find again with --channel:")
            for c in options[:6]:
                print("- %s | %s | %s | %s" % (c["title"], c["handle"], c["size"], c["about"]))
            print()
    if a.channel:
        channel = re.sub(r"^https?://(www\.|m\.)?youtube\.com/", "", a.channel).split("?")[0].strip("/")
        channel = re.sub(r"/(videos|shorts|streams|featured|podcasts|playlists)$", "", channel)
        if not re.match(r"^(@|channel/|c/|user/)", channel):
            channel = "channel/" + channel if re.match(r"^UC[\w-]{22}$", channel) else "@" + channel
        for tab, kind in (("videos", "video"), ("shorts", "short"), ("streams", "live")):
            attempt("own " + tab, lambda: channel_items(channel, tab, kind))
        try:
            links = channel_links(channel)
            with open(os.path.join(folder(a.client), "links.md"), "w", encoding="utf-8") as f:
                f.write("# Links on their channel\n\n" + "".join("- %s: %s\n" % kv for kv in links))
            print("%-22s %d" % ("links to other places", len(links)))
        except Exception as e:
            problems.append("links: %s" % e)
        try:
            posts = community_posts(channel)
            if posts:
                with open(os.path.join(folder(a.client), "community.txt"), "w", encoding="utf-8") as f:
                    f.write("TITLE: YouTube posts\nKIND: community\nURL: %s/%s/posts\n\n%s\n" % (YT, channel, "\n---\n".join(posts)))
            print("%-22s %d, saved" % ("their YouTube posts", len(posts)))
        except Exception as e:
            problems.append("YouTube posts: %s" % e)
    own = {c["id"] for c in found} | {k for k, v in index.items() if v["kind"] in SPOKEN}
    attempt("guest on YouTube", lambda: guest_items(a.name, own))
    attempt("podcast episodes", lambda: podcast_items(a.name))
    for c in found:
        old = index.get(c["id"], {})
        c.setdefault("url", (YT + "/shorts/" if c["kind"] == "short" else YT + "/watch?v=") + c["id"])
        c["status"] = old.get("status") or ("listen" if c["kind"] == "podcast" else "not read")
        index[c["id"]] = dict(old, **c)
    save(a.client, index)
    with open(os.path.join(folder(a.client), "index.md"), "w", encoding="utf-8") as f:
        f.write("# Found\n\n" + table(a.client, index) + "\n")
        for kind in sorted({v["kind"] for v in index.values()}):
            f.write("\n## %s\n\n" % kind)
            for v in index.values():
                if v["kind"] == kind:
                    f.write("- %s\n" % " | ".join(x for x in (v["title"], v["by"], v["when"], v["length"], v.get("views", ""), v["url"]) if x))
    for p in problems:
        print("COULDN'T OPEN  " + p)
    print("\nSaved library/index.md. Guests and podcasts matched on the name only: remove namesakes before trusting them.")
    return 1 if not found else 0


def pick_track(captions):
    """(caption track, language they really spoke). YouTube dubs videos by itself, and each dub brings its own
    captions, so the first track in the list is often a language the person never spoke. An audio id ending in .4 is
    the original, and the first caption index beside it belongs to the original audio."""
    tracks, audios = captions.get("captionTracks", []), captions.get("audioTracks", [])
    if not tracks:
        return None, ""
    original = next((a for a in audios if a.get("audioTrackId", "").endswith(".4")), audios[0] if audios else {})
    spoken = original.get("audioTrackId", "") if original.get("audioTrackId", "").endswith(".4") else ""
    order = original.get("captionTrackIndices") or [0]
    first = tracks[order[0]] if order[0] < len(tracks) else tracks[0]
    if not spoken:
        first = next((t for t in tracks if t.get("kind") == "asr"), first) if len(audios) < 2 else first
    lang = first["languageCode"].split("-")[0]
    hand = next((t for t in tracks if t.get("kind") != "asr" and t["languageCode"].split("-")[0] == lang), None)
    return hand or first, spoken.split(".")[0]


def lines_from(captions):
    out = []
    for e in captions.get("events", []):
        words = re.sub(r"\s+", " ", "".join(s.get("utf8", "") for s in e.get("segs", []))).strip()
        if words:
            t = e.get("tStartMs", 0) // 1000
            if out and t - out[-1][0] < 15:  # one time mark every 15 seconds is enough to find a line, and far less to read
                out[-1] = (out[-1][0], out[-1][1] + " " + words)
            else:
                out.append((t, words))
    return out


def length_of(captions):
    return max((e.get("tStartMs", 0) + e.get("dDurationMs", 0) for e in captions.get("events", []) if e.get("segs")), default=0) // 1000


def transcript(vid):
    """Returns (language note, seconds, [(second, words)]) or None if there are no captions."""
    reply = json.loads(fetch(YT + "/youtubei/v1/player?prettyPrint=false", {
        "context": {"client": {"clientName": "ANDROID", "clientVersion": "20.10.38", "androidSdkVersion": 30, "hl": "en"}},
        "videoId": vid}))
    status = reply.get("playabilityStatus", {})
    if status.get("status") != "OK":
        raise RuntimeError(status.get("reason") or status.get("status") or "no answer")
    track, spoken = pick_track(reply.get("captions", {}).get("playerCaptionsTracklistRenderer", {}))
    if not track:
        return None
    raw = fetch(re.sub(r"&fmt=\w+", "", track["baseUrl"]) + "&fmt=json3")
    captions = json.loads(raw) if raw.strip() else {}
    lines = lines_from(captions)
    note = track["languageCode"] + (" (automatic captions)" if track.get("kind") == "asr" else "")
    if spoken and spoken.split("-")[0] != track["languageCode"].split("-")[0]:
        note = "%s (YouTube labels these captions %s: open the file and see if it's the language they speak)" % (spoken, track["languageCode"])
    return (note, length_of(captions), lines) if lines else None


def queue(index):
    """Unread pieces, one of each kind in turn, so a short run still covers every format.
    Inside a kind it alternates newest and most watched: how they talk now, and what people came for."""
    piles = collections.OrderedDict()
    for k, v in index.items():
        if v.get("status") in ("not read", "failed") and v["kind"] != "podcast":
            piles.setdefault(v["kind"], []).append(k)
    for kind, keys in piles.items():
        loved = sorted(keys, key=lambda k: -number(index[k].get("views")))
        piles[kind] = collections.deque(dict.fromkeys(k for pair in zip(keys, loved) for k in pair))
    while piles:
        for kind in list(piles):
            yield index[piles[kind].popleft()]
            if not piles[kind]:
                del piles[kind]


def cmd_read(a):
    index = load(a.client)
    if not index:
        print("Nothing listed yet. Run find first.")
        return 2
    done = streak = 0
    for v in list(queue(index))[:a.limit]:
        try:
            got = transcript(v["id"])
            streak = 0
            if got:
                lang, seconds, lines = got
                with open(os.path.join(folder(a.client), "yt-%s.txt" % v["id"]), "w", encoding="utf-8") as f:
                    f.write("TITLE: %s\nKIND: %s\nBY: %s\nURL: %s\nLANGUAGE: %s\nSECONDS: %d\n\n" % (
                        v["title"], v["kind"], v["by"], v["url"], lang, seconds))
                    f.writelines("[%d:%02d] %s\n" % (t // 60, t % 60, w) for t, w in lines)
                done += 1
            v["status"] = "read" if got else "no captions"
        except Exception as e:
            v["status"], v["why"] = "failed", str(e)[:120]
            streak += 1
        save(a.client, index)
        if streak == 5:
            print("STOPPED: five in a row failed (%s). YouTube may be limiting this connection. Try again later." % v["why"])
            break
        time.sleep(a.pause)
    print("%d saved\n\n%s" % (done, table(a.client, index)))
    return 1 if streak == 5 else 0


def read_pieces(path):
    """One file is one piece, except written posts, which can share a file with --- between them."""
    with open(path, encoding="utf-8") as f:
        top, _, body = f.read().replace("\r\n", "\n").partition("\n\n")
    head = dict(re.findall(r"(?m)^([A-Z]+): *(.*)$", top))
    kind = head.get("KIND", "other").strip().lower()
    out = []
    for part in re.split(r"(?m)^---\s*$", body) if kind in WRITTEN else [body]:
        marks = [int(m) * 60 + int(s) for m, s in re.findall(r"(?m)^\[(\d+):(\d\d)\]", part)]
        text = re.sub(r"\[[^\]]*\]|>>", " ", part) if kind not in WRITTEN else part.strip()
        if text.split():
            out.append({"title": head.get("TITLE", os.path.basename(path)), "kind": kind, "url": head.get("URL", ""),
                        "language": head.get("LANGUAGE", ""), "file": os.path.basename(path), "text": text,
                        "words": text.split(), "seconds": int(head.get("SECONDS") or 0) or (marks[-1] if marks else 0)})
    return out


def all_pieces(client):
    lib = folder(client)
    return [p for n in sorted(os.listdir(lib)) if n.endswith(".txt") for p in read_pieces(os.path.join(lib, n))]


def by_hand(client, index):
    return [p for p in all_pieces(client) if not (p["file"].startswith("yt-") and p["file"][3:-4] in index)]


def middle(values):
    return sorted(values)[len(values) // 2] if values else 0


def spread(values):
    """The range that holds the middle 80% of their pieces."""
    v = sorted(values)
    return v[int(len(v) * 0.1)], v[min(len(v) - 1, int(len(v) * 0.9))]


def is_emoji(ch):
    return unicodedata.category(ch) == "So" or 0x1F3FB <= ord(ch) <= 0x1F3FF


def measure(text, seconds=0):
    """What can be counted in one piece. Sentences are left out when captions have no punctuation."""
    words = [w for w in text.split() if any(unicodedata.category(c)[0] in "LN" for c in w)]
    plain = re.sub(r"https?://\S+", "", text)
    sentences = [len(s.split()) for s in re.split(r"[.!?\u0964\u2026]+(?=[\s\"')\u201d]|$)|\n+", plain) if s.split()]
    paragraphs = [len(p.split()) for p in re.split(r"\n\s*\n", plain) if p.split()]
    m = {"words": len(words), "paragraphs": len(paragraphs), "words a paragraph": middle(paragraphs),
         "emoji": sum(map(is_emoji, plain)), "hashtags": len(re.findall(r"(?<!\w)#\w+", plain)),
         "questions": plain.count("?"), "exclamation marks": plain.count("!"),
         "long dashes": plain.count("\u2014") + plain.count("\u2013"), "links": len(re.findall(r"https?://", text)),
         "list lines": len(re.findall(r"(?m)^\s*(?:[-*\u2022\u2192]|\d+[.)])\s", plain)),
         "words in capitals": len([w for w in words if len(w) > 3 and w.isupper()])}
    if len(words) < 40 * max(1, len(sentences)):
        m["words a sentence"] = middle(sentences)
    if seconds:
        m["seconds"] = seconds
    if seconds >= 15 and len(words) >= 40:  # a clip that's mostly music says nothing about pace
        m["words a second"] = round(len(words) / seconds, 1)
    return m


HABITS = ["emoji", "hashtags", "questions", "exclamation marks", "long dashes", "links", "list lines", "words in capitals"]
SIZES = ["words", "seconds", "words a second", "words a sentence", "paragraphs", "words a paragraph"]


def bare(word):
    """Lower case, without punctuation. Hindi vowel signs aren't \\w in Python, so \\W would cut words in half."""
    keep = [i for i, ch in enumerate(word) if unicodedata.category(ch)[0] in "LMN"]
    return word[keep[0]:keep[-1] + 1].lower() if keep else ""


def phrases(pieces, least):
    """Phrases of 2 to 5 words, counted once per piece, so one long video can't fake a habit."""
    seen, spoken = collections.Counter(), [[bare(x) for x in p["words"]] for p in pieces]
    glue = {w for w, _ in collections.Counter(w for ws in spoken for w in ws if w).most_common(60)}
    for w in spoken:
        grams = (tuple(w[i:i + n]) for n in (2, 3, 4, 5) for i in range(len(w) - n + 1))
        seen.update({" ".join(g) for g in grams if all(g) and (len(g) > 3 or set(g) - glue)})
    keep = [(k, c) for k, c in seen.items() if c >= least]
    # "thing is" is noise when "the thing is" turns up just as often
    keep = [(k, c) for k, c in keep if not any(k != o and c <= d and " %s " % k in " %s " % o for o, d in keep)] if len(keep) < 4000 else keep
    return sorted(keep, key=lambda kc: (-kc[1] * len(kc[0].split()), kc[0]))


def newest(pieces, index, most=60):
    """At most 60 of each kind, newest first: people change, and a habit from three years ago isn't one."""
    place = {"yt-%s.txt" % k: i for i, k in enumerate(index)}
    out = []
    for kind in dict.fromkeys(p["kind"] for p in pieces):
        out += sorted((p for p in pieces if p["kind"] == kind), key=lambda p: place.get(p["file"], -1))[:most]
    return out


def hold_back(pieces, count=2):
    """Two pieces kept out of style.md, so there's something honest to test the guide on."""
    big = collections.Counter(p["kind"] for p in pieces if p["kind"] in SPOKEN | WRITTEN).most_common(1)
    group = [p for p in pieces if big and p["kind"] == big[0][0] and len(p["words"]) >= 40]
    return [group[len(group) // 3], group[2 * len(group) // 3]][:count] if len(group) >= 12 else []


def report(kind, group, show):
    spoken = kind in SPOKEN
    counts = [measure(p["text"], p["seconds"]) for p in group]
    out = ["### %s: %d pieces" % (kind, len(group)), "", "| | Middle | Usual range |", "|---|---|---|"]
    for key in SIZES[:4] if spoken else [k for k in SIZES if "second" not in k]:
        values = [c[key] for c in counts if key in c]
        if len(values) >= max(1, len(group) // 2):
            out.append("| %s | %s | %s to %s |" % ((key, middle(values)) + spread(values)))
    if not spoken:
        out += ["", "How many of the %d pieces have:" % len(group), ""]
        for key in HABITS:
            used = [c[key] for c in counts if c[key]]
            out.append("- %s: %s" % (key, "%d pieces, usually %d" % (len(used), middle(used)) if used else
                                     "NEVER" if len(group) >= 10 else "none seen, but %d pieces is too few to call it a rule" % len(group)))
    out += ["", "Openings and endings:", ""]
    for p in group[:show]:
        w = " ".join(p["words"]).split()
        out.append("- %s | %s" % (" ".join(w) if len(w) <= 32 else " ".join(w[:18]) + " ... " + " ".join(w[-14:]), p["url"] or p["file"]))
    return out + [""]


def cmd_style(a):
    index = load(a.client)
    pieces = newest(all_pieces(a.client), index)
    held = hold_back(pieces)
    pieces = [p for p in pieces if p not in held]
    spoken = [p for p in pieces if p["kind"] in SPOKEN and len(p["words"]) >= 20]
    written = [p for p in pieces if p["kind"] in WRITTEN]
    if not spoken and not written:
        print("Nothing in their own voice yet. Run read or feed first, or add pieces by hand.")
        return 2
    views = {"yt-%s.txt" % k: number(v.get("views")) for k, v in index.items()}
    out = ["# Counted, not judged", "", "Interviews and podcasts are left out of the counts because the host is in them too.", "", table(a.client, index), ""]
    langs = collections.Counter(p["language"].split(" ")[0] for p in pieces if p["language"])
    if langs:
        out += ["Caption languages: " + ", ".join("%s %d" % kv for kv in langs.most_common()), ""]
    for title, own in (("How they speak", spoken), ("How they write", written)):
        out += ["## " + title, ""]
        if not own:
            out += ["Nothing collected. Don't guess it from the other half: people speak and write differently.", ""]
            continue
        for kind in sorted({p["kind"] for p in own}):
            group = sorted((p for p in own if p["kind"] == kind), key=lambda p: -views.get(p["file"], 0))
            out += report(kind, group, a.show)
        if len(own) >= 3:
            least = max(3, len(own) // 10)
            out += ["### Phrases in at least %d different pieces" % least, "", "Many are ordinary speech. Keep the ones that sound like them.", ""]
            out += ["- %s (%d)" % kc for kc in phrases(own, least)[:50]] or ["- none"]
            out.append("")
    if held:
        out += ["## Held back for the test", "", "Not counted above. Write your own version from the title before you open these.", ""]
        out += ["- %s | %s | library/%s" % (p["title"], p["kind"], p["file"]) for p in held]
    path = os.path.join(folder(a.client), "style.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print("Saved library/style.md: %d spoken and %d written pieces\n\n%s" % (len(spoken), len(written), table(a.client, index)))
    if not written:
        print("\nNo writing yet. Add posts from X, LinkedIn or a newsletter before writing text in their name.")
    return 0


def plain_text(markup):
    markup = re.sub(r"(?is)<(script|style|figcaption|figure)\b.*?</\1>", "", markup)
    markup = re.sub(r"(?i)<li\b[^>]*>", "\n- ", markup)
    markup = re.sub(r"(?i)</(p|h\d|blockquote|ul|ol|div)>", "\n\n", re.sub(r"(?i)<br\s*/?>", "\n", markup))
    text = html.unescape(re.sub(r"<[^>]+>", "", markup)).replace("\xa0", " ")
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", re.sub(r" *\n *", "\n", text))).strip()


def feed_posts(raw):
    out = []
    for e in ET.fromstring(raw).iter():
        if e.tag.split("}")[-1] not in ("item", "entry"):
            continue
        f = {}
        for c in e:
            k = c.tag.split("}")[-1]
            words = "".join(c.itertext()).strip()
            if k == "link":
                f[k] = f.get(k) or c.get("href") or words
            elif len(words) > len(f.get(k, "")):
                f[k] = words
        body = max((f.get(k, "") for k in ("encoded", "content", "description", "summary")), key=len)
        out.append({"title": f.get("title", ""), "url": f.get("link", ""), "by": f.get("creator") or f.get("author") or "",
                    "date": f.get("pubDate") or f.get("published") or "", "text": plain_text(body)})
    return out


def cmd_feed(a):
    address = a.address if "://" in a.address else "https://" + a.address
    raw = fetch(address)
    if "<rss" not in raw[:3000] and "<feed" not in raw[:3000]:
        found = [t for t in re.findall(r"<link\b[^>]*>", raw) if re.search(r"application/(rss|atom)\+xml", t)]
        link = re.search(r"href=[\"']([^\"']+)", found[0]) if found else None
        address = urllib.parse.urljoin(address, html.unescape(link.group(1)) if link else "/feed")
        print("Using " + address)
        raw = fetch(address)
    posts = [p for p in feed_posts(raw) if len(p["text"].split()) >= 80]
    if not posts:
        print("The feed only has short previews. Open the articles and add them by hand.")
        return 1
    for p in posts:
        slug = re.sub(r"[^a-z0-9]+", "-", (p["title"] or p["url"]).lower()).strip("-")[:60] or "post-%d" % posts.index(p)
        with open(os.path.join(folder(a.client), "feed-%s.txt" % slug), "w", encoding="utf-8") as f:
            f.write("TITLE: %s\nKIND: %s\nBY: %s\nDATE: %s\nURL: %s\n\n%s\n" % (
                " ".join(p["title"].split()), a.kind, " ".join(p["by"].split()), p["date"], p["url"], p["text"]))
    print("%d saved as %s" % (len(posts), a.kind))
    names = collections.Counter(p["by"] or "not named" for p in posts)
    print("Written by: " + ", ".join("%s %d" % kv for kv in names.most_common()))
    if len(names) > 1:
        print("More than one author. Delete the files that aren't theirs.")
    return 0


def tokens(text):
    return [w for w in (bare(x) for x in text.split()) if w]


def cmd_like(a):
    pieces = [p for p in all_pieces(a.client) if p["kind"] in SPOKEN | WRITTEN and (not a.kind or p["kind"] == a.kind)]
    if not pieces:
        print("No pieces of that kind.")
        return 2
    index = load(a.client)
    bags = [(set(tokens(p["title"])), set(tokens(p["text"]))) for p in pieces]
    seen = collections.Counter(w for title, body in bags for w in title | body)
    want = set(tokens(a.topic))

    def score(i):
        title, body = bags[i]
        return sum(math.log(1 + len(pieces) / seen[w]) * (3 * (w in title) + (w in body)) for w in want if seen[w])
    views = [number(index.get(p["file"][3:-4], {}).get("views")) for p in pieces]
    order = sorted(range(len(pieces)), key=lambda i: (-score(i), -views[i]))[:a.top]
    if not any(score(i) for i in order):
        print("Nothing on this topic, so these are the most watched. Captions may use another alphabet: try the words both ways.\n")
    for i in order:
        p = pieces[i]
        print("- library/%s | %s | %s%s\n  %s ..." % (p["file"], p["kind"], p["title"], " | %d views" % views[i] if views[i] else "", " ".join(" ".join(p["words"]).split()[:25])))
    return 0


SAME = {"REEL": ("short", "reel", "tiktok"), "AD": ("short", "reel", "tiktok"), "LAUNCH": ("short", "reel", "video"),
        "YOUTUBE": ("video",), "X": ("x", "threads"), "LINKEDIN": ("linkedin", "community"), "NEWSLETTER": ("newsletter", "article")}


def copied(text, sources, run=9):
    """The first run of words lifted from a real piece, or nothing."""
    have = {}
    for p in sources:
        w = tokens(p["text"])
        for i in range(len(w) - run + 1):
            have.setdefault(tuple(w[i:i + run]), p["file"])
    w = tokens(text)
    for i in range(len(w) - run + 1):
        if tuple(w[i:i + run]) in have:
            return " ".join(w[i:i + run]), have[tuple(w[i:i + run])]
    return None


def compare(draft_text, pieces):
    """Lines to print, and how many numbers fall outside the person's own range."""
    def latin(p):
        letters = [c for c in p["text"][:2000] if c.isalpha()]
        return not letters or sum(c < "\u0250" for c in letters) > len(letters) / 2
    sys.dont_write_bytecode = True
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import check_drafts as cd
    out, off = [], 0
    for item in cd.parse(draft_text)[1]:
        kinds = SAME.get(item["type"])
        if not kinds:
            continue
        spoken = kinds[0] in SPOKEN
        text = "\n".join(cd.bullets(item["lines"])) if spoken else cd.prose(item)
        marks = [cd.BEAT.match(l) for l in item["lines"]]
        ends = [cd.secs(m.group(2)) for m in marks if m]
        group = [p for p in pieces if p["kind"] in kinds]
        out.append("%s, against %d of their %s" % (item["name"], len(group), "/".join(kinds)))
        lifted = copied(text, pieces)
        if group and latin({"text": text}) != (sum(map(latin, group)) > len(group) / 2):
            out.append("  NOT CHECKED for copying: their captions use another alphabet. Compare by eye with the piece you modelled it on.")
        if lifted:
            off += 1
            out.append("  COPIED    \"%s\" is in %s" % lifted)
        if len(group) < 5:
            out.append("  Too few real pieces to compare. Collect at least 5.")
            continue
        real = [measure(p["text"], p["seconds"]) for p in group]
        mine = measure(text, ends[-1] if ends else 0)
        for key in (SIZES[:4] if spoken else SIZES + HABITS):
            values = [m[key] for m in real if key in m]
            if key not in mine or len(values) < 5:
                continue
            low, high = spread(values)
            slack = max(1, 0.15 * high) if key in SIZES and key != "words a second" else 0.15 * high if key == "words a second" else 0
            fits = low - slack <= mine[key] <= high + slack
            off += not fits
            if not fits or key in SIZES:
                out.append("  %-9s %s: %s. Theirs: %s, usually %s to %s" % ("ok" if fits else "OUTSIDE", key, mine[key], middle(values), low, high))
    return out, off


def cmd_compare(a):
    with open(a.drafts, encoding="utf-8") as f:
        out, off = compare(f.read(), newest(all_pieces(a.client), load(a.client)))
    print("\n".join(out + ["", "%d outside their range. This counts habits. Only reading the draft beside a real piece tells you if it sounds like them." % off]))
    return 1 if off else 0


def selftest():
    bad = []

    def expect(label, ok):
        print("%s  %s" % ("ok  " if ok else "FAIL", label))
        if not ok:
            bad.append(label)
    def track(lang, auto=True):
        return dict({"languageCode": lang}, **({"kind": "asr"} if auto else {}))

    def caps(tracks, *audio):
        return {"captionTracks": tracks, "audioTracks": [dict({"captionTrackIndices": o}, **({"audioTrackId": n} if n else {})) for n, o in audio]}
    bn, en, hi = track("bn"), track("en"), track("hi")
    expect("a dubbed track never beats the language they spoke",
           pick_track(caps([bn, en, hi], ("bn.10", [2, 0, 1]), ("hi.4", [2, 0, 1]))) == (hi, "hi"))
    hand = track("en", False)
    expect("hand-made captions win in the same language", pick_track(caps([hand, en, track("de", False)], ("", [0, 2, 1])))[0] is hand)
    expect("a hand-made translation doesn't beat the spoken language", pick_track(caps([hand, hi], ("", [0, 1])))[0] is hi)
    expect("no captions is not an error", pick_track({}) == (None, ""))
    expect("Hindi words stay whole", bare("\u0939\u0948\u0902,") == "\u0939\u0948\u0902")
    expect("a namesake with half the name is dropped", mentions("Ira Sen", "Ira Sen on pricing") and not mentions("Ira Sen", "Ira Khan on pricing"))
    tree = {"a": [{"lockupViewModel": {"contentId": "x1", "contentType": "LOCKUP_CONTENT_TYPE_VIDEO", "metadata": {"lockupMetadataViewModel": {"title": {"content": "One"}}}}},
                  {"lockupViewModel": {"contentId": "PL1", "contentType": "LOCKUP_CONTENT_TYPE_PLAYLIST"}}]}
    expect("playlists are not listed as videos", [c["id"] for c in cards(tree)] == ["x1"])
    idx = {str(i): {"kind": k, "status": s} for i, (k, s) in enumerate(
        [("video", "not read"), ("video", "not read"), ("short", "not read"), ("short", "read"), ("podcast", "listen")])}
    expect("a short run covers every kind", [v["kind"] for v in queue(idx)] == ["video", "short", "video"])
    idx = {k: {"n": k, "kind": "video", "status": "not read", "views": v} for k, v in (("new", "10 views"), ("mid", "1K views"), ("hit", "2M views"))}
    expect("the most watched piece is read early", [v["n"] for v in queue(idx)] == ["new", "hit", "mid"])
    with tempfile.TemporaryDirectory() as tmp:
        lib = folder(tmp)
        for i in range(4):
            with open(os.path.join(lib, "r%d.txt" % i), "w", encoding="utf-8") as f:
                f.write("TITLE: R\nKIND: reel\nURL: u%d\n\n[0:00] dekho simple si baat hai number %s\n[0:20] %s\n" % (i, "abcd"[i], "word%d " % i * 40))
        with open(os.path.join(lib, "g.txt"), "w", encoding="utf-8") as f:
            f.write("TITLE: G\nKIND: guest\n\n" + "welcome to my show " * 20)
        posts = ["I packed %s lunches today.\n\nNobody asked why. So I counted the %s lids twice and went home early." % (n, c)
                 for n, c in zip("two three four five six seven eight nine ten eleven".split(), "red blue green pink grey black white brown gold tan".split())]
        with open(os.path.join(lib, "x.txt"), "w", encoding="utf-8") as f:
            f.write("TITLE: Posts\nKIND: x\nURL: u\n\n" + "\n---\n".join(posts))
        code = cmd_style(argparse.Namespace(client=tmp, show=80))
        with open(os.path.join(lib, "style.md"), encoding="utf-8") as f:
            got = f.read()
        expect("their repeated phrase is found", code == 0 and "- dekho simple si baat hai (4)" in got)
        expect("the host's words are kept out", "welcome to" not in got)
        expect("pace is measured", "words a second" in got)
        expect("ten posts in one file count as ten", "### x: 10 pieces" in got)
        expect("what they never do is listed", "- emoji: NEVER" in got)
        real = all_pieces(tmp)
        good = "## X 1 | a\nI washed twelve boxes today.\n\nNobody saw it. So I stacked the steel ones first and left early.\n"
        lines, off = compare(good, real)
        if off:
            print("\n".join(lines))
        expect("a draft in their style passes", off == 0 and "against 10" in lines[0])
        lines, off = compare(good.replace("today.", "today \U0001F680 #grind"), real)
        expect("caught: emoji and hashtags they never use", off >= 2 and any("OUTSIDE" in l and "emoji" in l for l in lines))
        lines, off = compare("## X 1 | a\nSo I counted the red lids twice and went home early.\n", real)
        expect("caught: a line lifted from a real post", any("COPIED" in l for l in lines))
        with open(os.path.join(lib, "hindi.txt"), "w", encoding="utf-8") as f:
            f.write("TITLE: H\nKIND: reel\nSECONDS: 40\n\n" + "\u0939\u0948 \u0915\u094b " * 30)
        hindi = [p for p in all_pieces(tmp) if p["file"] == "hindi.txt"]
        expect("the real length beats the last time mark", hindi[0]["seconds"] == 40)
        lines, off = compare("## REEL 1 | a\n[00-30]\n- ye wali line roman mein hai\n", hindi)
        expect("copying isn't called checked across alphabets", any("NOT CHECKED" in l for l in lines))
    many = [{"kind": "short", "words": ["w"] * 50, "file": "yt-%d.txt" % i, "title": str(i)} for i in range(90)]
    recent = newest(many, {str(i): 0 for i in reversed(range(90))})
    expect("old pieces drop out of the counts", len(recent) == 60 and recent[0]["title"] == "89")
    expect("two pieces are held back for the test, none from a small set", len(hold_back(recent)) == 2 and hold_back(recent[:11]) == [])
    events = {"events": [{"tStartMs": t * 1000, "dDurationMs": 3000, "segs": [{"utf8": "w%d" % t}]} for t in (0, 2, 4, 16, 18)]}
    expect("captions are joined into readable lines", lines_from(events) == [(0, "w0 w2 w4"), (16, "w16 w18")] and length_of(events) == 21)
    short = {"shortsLockupViewModel": {"videoId": "s1", "overlayMetadata": {"primaryText": {"content": "T"}, "secondRow": {"metadataParts": [{"text": {"content": "15K views"}}]}}}}
    expect("Shorts carry their view count", [number(c["views"]) for c in cards(short)] == [15000.0])
    big, small = {"title": "Ira Sen", "size": "120K subscribers"}, {"title": "Ira Sen", "size": "2 subscribers"}
    expect("one clear channel is picked from the name", sure_channel("ira sen", [small, big]) is big)
    expect("two real people with one name are not guessed", sure_channel("Ira Sen", [big, dict(big, size="60K subscribers")]) is None)
    expect("a tiny channel is not trusted", sure_channel("Ira Sen", [small]) is None)
    rss = "<rss><channel><item><title>T</title><link>http://x/1</link><description>short</description><content>&lt;p&gt;One.&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Two&lt;/li&gt;&lt;/ul&gt;</content></item></channel></rss>"
    expect("articles keep their paragraphs", feed_posts(rss)[0]["text"] == "One.\n\n- Two")
    print("%d failed" % len(bad) if bad else "all passed")
    return 1 if bad else 0


def main():
    for stream in (sys.stdout, sys.stderr):  # Windows consoles can't print every script and would crash
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    if sys.argv[1:] == ["--selftest"]:
        return selftest()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("who")
    s.add_argument("name")
    s.set_defaults(fn=cmd_who)
    for name, fn in (("find", cmd_find), ("read", cmd_read), ("feed", cmd_feed), ("style", cmd_style), ("like", cmd_like), ("compare", cmd_compare)):
        s = sub.add_parser(name)
        s.add_argument("client")
        s.set_defaults(fn=fn)
        if name == "find":
            s.add_argument("--name", required=True)
            s.add_argument("--channel")
        elif name == "read":
            s.add_argument("--limit", type=int, default=60)
            s.add_argument("--pause", type=float, default=1.0)
        elif name == "feed":
            s.add_argument("address")
            s.add_argument("--kind", choices=["article", "newsletter"], default="article")
        elif name == "style":
            s.add_argument("--show", type=int, default=60)
        elif name == "like":
            s.add_argument("topic")
            s.add_argument("--kind", choices=sorted(SPOKEN | WRITTEN))
            s.add_argument("--top", type=int, default=5)
        else:
            s.add_argument("drafts")
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
