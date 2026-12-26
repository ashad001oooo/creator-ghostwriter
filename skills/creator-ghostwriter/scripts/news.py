#!/usr/bin/env python3
"""Watch a person's niche and start a draft when something happens. Python 3.8+, no installs, no keys.

  news.py check     clients/<name>            list news not handled yet, biggest story first
  news.py done      clients/<name> --all      mark what check listed as handled (or give the links)
  news.py watch-on  clients/<name>            add an hourly check to Antigravity (you switch it on there)
  news.py watch-off clients/<name>            remove it
  news.py tick      clients/<name>            what the hourly check runs
  news.py --selftest

Sources are in clients/<name>/news-sources.txt, one a line:
  search | home coffee brewing        Google News, any topic
  feed | https://example.com/rss      a website's feed
  channel | UCxxxxxxxxxxxxxxxxxxxxxx  a YouTube channel id
  region | IN | en                    country and language for the searches
"""
import argparse
import concurrent.futures
import datetime as dt
import email.utils
import gzip
import html
import json
import os
import pathlib
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

HOURS = 48
DAILY = 3  # new chats a day. Antigravity's free plan has a weekly limit, so the rest waits for the next one.
STOP = set("a an the to of in on for and is are its it with as at by from new now how why what will has have be after says".split())


def fetch(url):
    ctx = ssl.create_default_context()
    if os.path.exists("/etc/ssl/cert.pem"):
        ctx.load_verify_locations("/etc/ssl/cert.pem")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (personal news reader)", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
        body = r.read()
    return gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body


def when(s):
    for parse in (email.utils.parsedate_to_datetime, lambda x: dt.datetime.fromisoformat(x.replace("Z", "+00:00"))):
        try:
            return parse(s).timestamp()
        except Exception:
            pass
    return None


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()


def parse_feed(raw, fallback):
    out = []
    for e in ET.fromstring(raw).iter():
        if e.tag.split("}")[-1] not in ("item", "entry"):
            continue
        f = {}
        for c in e:
            k = c.tag.split("}")[-1]
            if k == "link" and c.get("href"):
                if c.get("rel", "alternate") == "alternate":
                    f["link"] = c.get("href")
            elif k not in f:
                f[k] = "".join(c.itertext()).strip()
        ts = when(f.get("pubDate") or f.get("published") or f.get("updated") or "")
        if f.get("link") and f.get("title") and ts:
            title, by = clean(f["title"]), clean(f.get("source")) or fallback
            if title.endswith(" - " + by):
                title = title[:-len(by) - 3]
            out.append({"url": f["link"], "title": title, "by": by, "ts": ts})
    return out


def read_sources(client):
    path, out, region = os.path.join(client, "news-sources.txt"), [], ("US", "en")
    if not os.path.isfile(path):
        sys.exit("No %s. Write one first: see the top of this script." % path)
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            kind, _, value = (p.strip() for p in line.partition("|"))
            if kind == "region":
                parts = [p.strip() for p in value.split("|")]
                region = (parts[0].upper(), parts[1] if len(parts) > 1 else "en")
            elif kind in ("search", "feed", "channel") and value:
                out.append((kind, value))
            else:
                sys.exit("news-sources.txt line %d isn't search, feed, channel or region: %s" % (n, line))
    if not out:
        sys.exit("news-sources.txt has no sources.")
    return out, region


def address(kind, value, region, hours):
    if kind == "search":
        country, lang = region
        return "https://news.google.com/rss/search?" + urllib.parse.urlencode(
            {"q": "%s when:%dh" % (value, hours), "hl": "%s-%s" % (lang, country), "gl": country, "ceid": "%s:%s" % (country, lang)})
    return "https://www.youtube.com/feeds/videos.xml?channel_id=" + value if kind == "channel" else value


def words(t):
    t = t.lower().replace("\u2019", "'").replace("'s", "")
    t = "".join(c if c == "." or unicodedata.category(c)[0] in "LMN" else " " for c in t)
    return {w.strip(".") for w in t.split() if w.strip(".") and w not in STOP}


def same_story(a, b):
    a, b = words(a), words(b)
    if {w for w in a if re.search(r"\d", w)} != {w for w in b if re.search(r"\d", w)}:
        return False  # version 5.5 is not version 5.6
    return len(a & b) >= 3 and len(a & b) / len(a | b) >= 0.5


def group(items):
    """One entry per story, with everyone who reported it. More outlets first, then newest.
    A feed or channel was picked by hand, usually the company itself, so it counts as three."""
    stories = []
    for i in sorted(items, key=lambda x: x["ts"]):
        home = next((s for s in stories if same_story(s["title"], i["title"])), None)
        if home:
            home["links"].append(i["url"])
            home["by"].append(i["by"])
            home["picked"] = home["picked"] or i.get("picked", False)
        else:
            stories.append({"title": i["title"], "ts": i["ts"], "links": [i["url"]], "by": [i["by"]],
                            "picked": i.get("picked", False)})
    return sorted(stories, key=lambda s: (-len(set(s["by"])) - 2 * s["picked"], -s["ts"]))


def state_path(client):
    return os.path.join(client, "news-state.json")


def load_state(client):
    try:
        with open(state_path(client), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"handled": {}, "titles": {}, "listed": [], "wakes": []}


def save_state(client, state):
    old = time.time() - 14 * 86400
    state["handled"] = {k: t for k, t in state["handled"].items() if t > old}
    state["titles"] = {k: t for k, t in state["titles"].items() if t > old}
    with open(state_path(client) + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    os.replace(state_path(client) + ".tmp", state_path(client))


def collect(client, hours):
    sources, region = read_sources(client)
    items, problems = [], []

    def one(src):
        got = parse_feed(fetch(address(src[0], src[1], region, hours)), src[1])
        return [dict(i, picked=src[0] != "search") for i in got if i["ts"] > time.time() - hours * 3600]
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        jobs = [(s, pool.submit(one, s)) for s in sources]
        for s, j in jobs:
            try:
                items += j.result()
            except Exception as e:
                problems.append("%s | %s: %s" % (s[0], s[1], str(e)[:100]))
    if len(problems) == len(sources):
        raise RuntimeError("no source opened, so this isn't 'no news'. " + problems[0])
    return items, problems


def fresh(items, state):
    """Stories nobody handled. A late copy of a handled story is not news."""
    out = []
    for s in group({i["url"]: i for i in items}.values()):
        if any(u in state["handled"] for u in s["links"]) or any(same_story(s["title"], t) for t in state["titles"]):
            continue
        out.append(s)
    return out


def write_list(client, stories, problems, limit):
    lines = ["# News not handled yet", "", "Headlines only, and headlines can be wrong. Open the source before writing.", ""]
    for n, s in enumerate(stories[:limit], 1):
        outlets = sorted(set(s["by"]))
        lines.append("%d. %s" % (n, s["title"]))
        lines.append("   %s | %d outlet%s: %s" % (dt.datetime.fromtimestamp(s["ts"]).strftime("%Y-%m-%d %H:%M"), len(outlets),
                                                 "" if len(outlets) == 1 else "s", ", ".join(outlets[:5])))
        lines.append("   " + s["links"][0])
    if len(stories) > limit:
        lines.append("\n%d smaller stories left out." % (len(stories) - limit))
    lines += ["COULDN'T OPEN  " + p for p in problems]
    with open(os.path.join(client, "news-inbox.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return "\n".join(lines)


def handle(state, stories):
    for s in stories:
        state["titles"][s["title"]] = time.time()
        for u in s["links"]:
            state["handled"][u] = time.time()


def cmd_check(a):
    state = load_state(a.client)
    items, problems = collect(a.client, a.hours)
    stories = fresh(items, state)
    state["listed"] = stories
    save_state(a.client, state)
    text = write_list(a.client, stories, problems, a.limit)
    print(text if stories else "\n".join(["NOTHING NEW"] + ["COULDN'T OPEN  " + p for p in problems]))
    return 0


def cmd_done(a):
    state = load_state(a.client)
    chosen = [s for s in state["listed"] if a.all or set(s["links"]) & set(a.links)]
    if not chosen:
        print("Nothing matched. Run check first, then use --all or a link from its list.")
        return 2
    handle(state, chosen)
    state["listed"] = [s for s in state["listed"] if s not in chosen]
    save_state(a.client, state)
    print("%d marked as handled%s" % (len(chosen), ", including the smaller ones that weren't shown" if len(chosen) > a.limit else ""))
    return 0


def prompt_for(client):
    skill = pathlib.Path(__file__).resolve().parent.parent / "SKILL.md"
    client = pathlib.Path(client).resolve()
    return ("Read %s and follow its news section for the client in %s. The new headlines are in %s. "
            "Pick at most two that fit this person, open the sources, write drafts and check them. "
            "If none fit, say so and stop. Drafts only: never post, send or publish." % (skill, client, client / "news-inbox.md"))


def cmd_tick(a):
    state = load_state(a.client)
    now = time.time()
    state["wakes"] = [t for t in state["wakes"] if t > now - 86400]
    if len(state["wakes"]) >= a.daily:
        print("Already started %d chats in 24 hours. Waiting." % len(state["wakes"]))
        return 0
    items, problems = collect(a.client, a.hours)
    stories = fresh(items, state)
    if not stories:
        print("NOTHING NEW")
        return 0
    write_list(a.client, stories, problems, a.limit)
    tool = shutil.which("agentapi")
    if not tool:
        print("agentapi not found. This command only works inside Antigravity's Automations. The list is in news-inbox.md.")
        return 1
    run = subprocess.run([tool, "new-conversation", "--", prompt_for(a.client)], timeout=120)
    if run.returncode:
        print("Antigravity didn't start the chat. The news stays on the list for the next check.")
        return 1
    handle(state, stories)
    state["wakes"].append(now)
    save_state(a.client, state)
    print("Started a chat for %d stories" % len(stories))
    return 0


def watch_folder(client):
    slug = re.sub(r"[^a-z0-9]+", "-", os.path.basename(os.path.abspath(client)).lower()).strip("-")
    return os.path.join(os.path.expanduser("~"), ".gemini", "config", "sidecars", "news-" + slug)


def cmd_on(a):
    read_sources(a.client)  # stop here if the list is missing or broken
    client = pathlib.Path(a.client).resolve()
    if client.parent.name != "clients":
        print("Expected clients/<name>, got %s" % client)
        return 2
    config = {
        "display_name": "News: " + client.name,
        "description": "Checks %s's niche every hour and starts a draft when there is news. At most %d chats a day. Never posts." % (client.name, a.daily),
        "builtin": "schedule",
        "args": ["%d * * * *" % (sum(map(ord, client.name)) % 60), sys.executable, str(pathlib.Path(__file__).resolve()),
                 "tick", str(client), "--daily", str(a.daily)],
        "agent_permissions": {"workspace_uris": [client.parent.parent.as_uri()], "access_grants": ["read_url(*)"]},
    }
    path = watch_folder(a.client)
    os.makedirs(path, exist_ok=True)
    with open(os.path.join(path, "sidecar.json"), "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    print("Added, but still off. In Antigravity open Automations, find \"%s\" and switch it on.\n%s" % (config["display_name"], path))
    return 0


def cmd_off(a):
    path = os.path.join(watch_folder(a.client), "sidecar.json")
    if not os.path.isfile(path):
        print("There was no hourly check for this client.")
        return 0
    os.remove(path)
    print("Removed the hourly check.")
    return 0


def selftest():
    bad = []

    def expect(label, ok):
        print("%s  %s" % ("ok  " if ok else "FAIL", label))
        if not ok:
            bad.append(label)
    now = time.time()

    def item(title, by, url, age=1):
        return {"title": title, "by": by, "url": url, "ts": now - age * 3600}
    items = [item("Acme launches a cheaper home grinder", "A", "u1", 3), item("Acme launches cheaper home grinder today", "B", "u2"),
             item("Bolt recalls its kettle over leaks", "A", "u3")]
    got = group(items)
    expect("two outlets on one story become one entry, biggest first", len(got) == 2 and len(got[0]["links"]) == 2)
    expect("a source picked by hand goes above two outlets", group(items + [dict(item("Crema sets a price", "Crema", "u5"), picked=True)])[0]["by"] == ["Crema"])
    expect("different versions stay different stories", not same_story("Acme ships Brew 5.5 to users", "Acme ships Brew 5.6 to users"))
    expect("Hindi headlines can match", same_story("\u0928\u092f\u093e \u0915\u0949\u092b\u0940 \u0915\u0930 \u0932\u093e\u0917\u0942", "\u0928\u092f\u093e \u0915\u0949\u092b\u0940 \u0915\u0930 \u0932\u093e\u0917\u0942"))
    state = {"handled": {}, "titles": {}, "listed": [], "wakes": []}
    handle(state, [got[0]])
    late = fresh(items + [item("Acme launches a cheaper home grinder now", "C", "u9")], state)
    expect("a late copy of a handled story doesn't come back", [s["title"] for s in late] == [items[2]["title"]])
    rss = b"<rss><channel><item><title>Big thing - Daily</title><link>http://x/1</link><source>Daily</source><pubDate>Sat, 26 Dec 2026 08:00:00 GMT</pubDate></item><item><title>No date</title><link>http://x/2</link></item></channel></rss>"
    expect("outlet is split from the title, undated items dropped", [(i["title"], i["by"]) for i in parse_feed(rss, "f")] == [("Big thing", "Daily")])
    real, home, path = globals()["collect"], os.environ.get("HOME"), os.environ.get("PATH")
    with tempfile.TemporaryDirectory() as tmp:
        client = os.path.join(tmp, "my work", "clients", "ira-sen")
        os.makedirs(client)
        with open(os.path.join(client, "news-sources.txt"), "w", encoding="utf-8") as f:
            f.write("search | coffee\nregion | IN | en\n")
        try:
            globals()["collect"] = lambda c, h: (list(items), [])
            a = argparse.Namespace(client=client, hours=48, limit=15, daily=1, all=True, links=[])
            os.environ["PATH"] = tmp
            expect("without Antigravity, nothing is marked as handled", cmd_tick(a) == 1 and len(fresh(items, load_state(client))) == 2)
            if os.name == "posix":
                log, tool = os.path.join(tmp, "log"), os.path.join(tmp, "agentapi")

                def fake(code):
                    with open(tool, "w") as f:
                        f.write('#!/bin/sh\nprintf "%%s\\n" "$@" >> "%s"\nexit %d\n' % (log, code))
                    os.chmod(tool, 0o755)
                fake(1)
                expect("a failed start keeps the news", cmd_tick(a) == 1 and len(fresh(items, load_state(client))) == 2)
                os.remove(log)
                fake(0)
                expect("news starts one chat", cmd_tick(a) == 0 and open(log).read().startswith("new-conversation\n--\nRead "))
                expect("headlines never enter the instruction", "grinder" not in open(log).read())
                before = open(log).read()
                items.append(item("Crema opens a roastery in Pune", "D", "u7"))
                expect("the daily limit holds, and the news waits", cmd_tick(a) == 0 and open(log).read() == before
                       and len(fresh(items, load_state(client))) == 1)
                os.environ["HOME"] = tmp
                cmd_on(a)
                with open(os.path.join(watch_folder(client), "sidecar.json"), encoding="utf-8") as f:
                    side = json.load(f)
                expect("the hourly check can read the web but not click or run extra commands",
                       side["agent_permissions"]["access_grants"] == ["read_url(*)"])
                expect("folders with spaces survive", side["args"][4] == str(pathlib.Path(client).resolve()) and "my%20work" in side["agent_permissions"]["workspace_uris"][0])
                cmd_off(a)
                expect("it can be removed", not os.path.exists(os.path.join(watch_folder(client), "sidecar.json")))
            cmd_check(a)
            cmd_done(a)
            expect("done clears the list", not fresh(items, load_state(client)))
        finally:
            globals()["collect"] = real
            for key, value in (("HOME", home), ("PATH", path)):
                if value is not None:
                    os.environ[key] = value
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
    for name, fn in (("check", cmd_check), ("done", cmd_done), ("tick", cmd_tick), ("watch-on", cmd_on), ("watch-off", cmd_off)):
        s = sub.add_parser(name)
        s.add_argument("client")
        s.add_argument("--hours", type=int, default=HOURS)
        s.add_argument("--limit", type=int, default=15)
        s.add_argument("--daily", type=int, default=DAILY)
        s.set_defaults(fn=fn)
        if name == "done":
            s.add_argument("links", nargs="*")
            s.add_argument("--all", action="store_true")
    a = p.parse_args()
    try:
        return a.fn(a)
    except RuntimeError as e:
        print("ERROR " + str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
