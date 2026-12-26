# Creator Ghostwriter

**Give an AI a creator's name. It researches them, learns how they speak and write, and then writes in their style.**

You don't collect samples, paste transcripts or fill in a form. You type a name.

```text
/creator-ghostwriter Ali Abdaal
```

You get a style guide with real quotes and links, a table of what was studied, and two sample drafts. After that, ask for anything: "a Reel about sleep", "five X posts", "a 10-minute YouTube script".

Free. No API keys, nothing to install except Python 3. Works with Google Antigravity, Claude Code, Codex, Cursor, and other tools that read `SKILL.md`.

## Install

**One command** (needs Node.js):

```bash
npx skills add ashad001oooo/creator-ghostwriter
```

**By hand**: download this repo and copy `skills/creator-ghostwriter` into your tool's skills folder.

| Tool | For one project | For every project |
|---|---|---|
| Google Antigravity | `.agents/skills/` | `~/.gemini/config/skills/` |
| Claude Code | `.claude/skills/` | `~/.claude/skills/` |

For any other tool, see its docs for where skills go.

**No install**: open [`paste-version.md`](paste-version.md), copy all of it into ChatGPT, Claude or Gemini with web search on, and type the name at the end. It's simpler: the AI searches and counts by hand, so it studies far fewer pieces.

## What it does

1. **Finds the right person.** Checks that two profiles match, so it doesn't learn from a fan page or someone with the same name.
2. **Researches every platform.** Lists their whole YouTube channel, guest interviews and podcast episodes, saves the captions and articles, then goes through the other platforms one by one.
3. **Measures the style.** Words a second, sentence length, openings, endings, repeated phrases, emoji, hashtags, and what they never do. Speaking and writing are kept apart, because people do them differently.
4. **Writes a style guide.** One file, with a quote and a link behind each rule. It works in any AI.
5. **Tests itself.** It writes its own version of two real pieces, compares them with the originals and corrects the guide.
6. **Writes from real pieces.** For each draft it finds that person's closest pieces and follows their beats, with new words and new facts.
7. **Checks the draft.** Is it inside the person's normal range? Was any line copied? Is every fact sourced?

## What it can read

| Platform | How |
|---|---|
| YouTube, Shorts, guest interviews, YouTube posts | A script, from public captions and pages |
| Blogs, Substack, Medium, newsletters with a feed | A script, full text |
| Podcasts | Lists the episodes. Reads the ones that are also on YouTube or have a transcript |
| X, LinkedIn, TikTok, Threads | The AI, through web search or your signed-in browser |
| Instagram | Needs a login. The AI looks at some posts by hand, or a client exports their own |
| Old Instagram stories | Only the person can export them. They disappear after 24 hours |

It fills in a coverage table every time, so you can see what it read and what it couldn't.

## Things to ask for

```text
/creator-ghostwriter <name>
Write a 40-second Reel like <name> about <topic>
Write a 10-minute YouTube script like <name> about <topic>
Make a week of content for <name>
Turn this video into posts for <name>: <link>
Any news in <name>'s niche today?
Watch the news in <name>'s niche
```

The last one adds an hourly check in the Google Antigravity app. You switch it on under Automations. The check itself is a plain script that uses no AI. When something happens, it starts a chat with a draft, at most 3 times a day.

## What's inside

```text
skills/creator-ghostwriter/
  SKILL.md                 the method, step by step
  references/
    platforms.md           how to find and save each platform
    style.md               the seven layers of a style
    short-scripts.md       Reels, Shorts, ads, launch videos
    long-scripts.md        YouTube and podcasts
    posts.md               LinkedIn, X, newsletters, carousels
    news.md                writing from news, safely
    repurpose.md           one piece into many
    client-work.md         permission, approval, paid content
  resources/               empty templates: style guide, coverage, profile, drafts
  examples/                an invented founder, filled in
  scripts/
    study.py               find, read, measure, compare
    news.py                watch a niche
    check_drafts.py        sizes, timing, layout
paste-version.md           the short version for any chat
```

The scripts are plain Python with no packages. You can use them alone:

```bash
python3 skills/creator-ghostwriter/scripts/study.py find clients/ali --name "Ali Abdaal"
python3 skills/creator-ghostwriter/scripts/study.py read clients/ali
python3 skills/creator-ghostwriter/scripts/study.py style clients/ali
```

Test them, offline:

```bash
python3 skills/creator-ghostwriter/scripts/study.py --selftest
python3 skills/creator-ghostwriter/scripts/news.py --selftest
python3 skills/creator-ghostwriter/scripts/check_drafts.py --selftest
```

## Use it fairly

- **With permission**, use it to write for a client or for yourself.
- **Without it**, use it to study someone, or to send them a private sample. Don't publish under their name or make it look as if they said it.
- It never posts anything. It marks missing facts and opinions as `[CHECK: ...]` instead of making them up. Fill those in with the person.
- Don't upload your `clients/` folder. It holds other people's words. The `.gitignore` here already leaves it out.

## Limits

- AI imitation has a ceiling. Published tests found that models get closer when they're shown real samples, and [still struggle with informal writing](https://aclanthology.org/2025.findings-emnlp.532). Expect a strong first draft that the person corrects.
- YouTube captions mishear names and mixed languages. Good for rhythm, not for quotes.
- The YouTube scripts read the same public pages your browser does, not an official API. They can break when YouTube changes, and YouTube may slow you down if you read hundreds of videos at once. Follow each site's terms.
- Finding is as good as the search: an interview with a title that doesn't mention the person won't show up.

## License

[MIT](LICENSE)
