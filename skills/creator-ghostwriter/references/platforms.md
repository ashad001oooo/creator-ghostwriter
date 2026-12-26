# Every platform, one by one

Go down the whole list. For each: find it, read it, save it, and write the result in `coverage.md`.

Checked in December 2026. Platforms change what they show without a login, so trust what you see over this page.

| Platform | How to find them | Without a login | Who collects it |
|---|---|---|---|
| YouTube and Shorts | `study.py find` | Everything public, with captions | script |
| YouTube posts | `study.py find` | Their recent ones | script |
| Titles and descriptions | on each video | Everything | you, a quick look |
| Guest interviews | `study.py find` | On YouTube, with captions | script, you remove namesakes |
| Podcasts | `study.py find` | Listing only, no words | script lists, you look for transcripts |
| Blog, Substack, Medium | links on their channel, then `study.py feed` | Full text, unless it's for paying readers | script |
| X | links, then web search | Single posts, often old ones | you |
| LinkedIn | web search | Part of the profile, some single posts | you |
| Instagram | links | Almost nothing | you, see below |
| TikTok | links | Some | you |
| Threads, Facebook | links from Instagram | Some | you |
| Talks, press, Reddit AMAs, books | web search | Usually | you |

Start with `library/links.md`: the links on their own channel are the safest proof that an account is theirs. Then check the bio of each account for more.

## Two ways to open what the scripts can't

1. **Search first.** `site:x.com <handle>`, `site:linkedin.com/posts "<name>"`, `"<name>" newsletter`, `"<name>" interview transcript`. Open the original page. A search snippet isn't a source.
2. **The user's own browser.** If you can use a browser where they're signed in, open the profile and read about 20 posts by eye, one page at a time, as a person would. Don't sign in for them, don't bulk download and don't auto-scroll for hundreds of posts: most of these sites forbid it, and it's the user's account that gets blocked.

If neither works, ask the user once, for all platforms together, to paste 10 to 20 posts. Keep working on the rest meanwhile.

## Save it so it gets counted

One file per platform is enough. Put `---` alone on a line between posts:

```text
TITLE: LinkedIn posts
KIND: linkedin
URL: https://www.linkedin.com/in/...

First post, exactly as written. Keep the line breaks, emoji, spelling and mistakes.
---
Second post.
```

Save it as `clients/<name>/library/<platform>.txt`. Kinds: `x`, `linkedin`, `threads`, `caption`, `facebook`, `community`, `newsletter`, `article` for writing. `reel`, `tiktok`, `story`, `talk` for speech, one file each. Never tidy anything: the line breaks are the style.

Take posts by them, not reposts, and not "sponsored" ones. Mix recent with their most liked, and take a few replies too. Replies are the least polished writing they do, so they show the most.

## YouTube

- `read` picks the original language when YouTube has dubbed the video. The LANGUAGE line in each file shows which it used. If it names a language they don't speak, leave that file out.
- Captions mishear names, numbers and mixed languages. They're good for rhythm, not for exact quotes or facts.
- Hindi captions come in Devanagari even for Hinglish. That's YouTube's spelling, not theirs.
- `>>` marks a change of speaker and doesn't say who. In a skit or an interview, make sure the line is theirs.

- Titles and thumbnails are writing too. Look down the titles in `library/index.md` for capitals, emoji and patterns. Look at a few descriptions for their own words above the links.

## Podcasts

"podcast" rows are listings. Most episodes are also on YouTube, where `find` has them as "guest". For the rest, look for a transcript on the show's site. Long interviews are the best place to hear how they think when nobody has edited them, so read two in full.

## Instagram

Stop when you have enough:

1. **Shorts.** Many creators post the same video as a Reel and a Short. Compare a few covers or titles. If they match, you've read the Reels.
2. **The client's own export**, once they've said yes to working with you. This is the only way to get old stories. In Instagram: Settings, Meta Account (or Accounts Center), Your information and permissions, Export your information, Create export. Choose posts, reels and stories only, never messages. It can take Meta days.
3. **By hand** in the signed-in browser: the bio, pinned Reels, about ten recent ones, Highlights, and any story that's live. Captions go in `KIND: caption`. Words spoken in a Reel go in `KIND: reel`.

Stories disappear after 24 hours unless they're in Highlights. For anyone who isn't your client, older ones can't be read. Say so.
