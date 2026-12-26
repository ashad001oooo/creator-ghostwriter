# Draft file layout

The checker reads this layout. Start each piece with `## TYPE number | title`.

Types: LINKEDIN, X, NEWSLETTER, CAROUSEL, REEL, AD, LAUNCH, YOUTUBE, PODCAST.

- A line in square brackets is a note. It's never counted as post text or spoken words. Give each note its own line.
- In scripts, carousels and podcasts, a bullet (`- `) is the only thing that's spoken or shown on a slide.
- Mark an unconfirmed fact `[CHECK: what the client must confirm]`.
- Mark paid work `[PAID: brand]` with `[AD LABEL: Ad]`.
- A draft from news needs `[NEWS: source link | YYYY-MM-DD]`: the page you read, and the day it happened.
- End the file with `## SOURCES`.

```text
# <Client>: drafts
STATUS: DRAFT, not approved
APPROVED: none

## LINKEDIN 1 | Title
The post.

## X 1 | Title
The post. For a thread, put a line with only --- between posts.

## NEWSLETTER 1 | Title
[SUBJECT: ...]
[PREVIEW: ...]
The body.

## CAROUSEL 1 | Title
[SLIDE 1]
- Text on the slide
[VISUAL: ...]

## REEL 1 | Title
[00-03]
- Spoken words
[VISUAL: ...]
[03-12]
- Spoken words
[HOOK OPTION: ...]
[HOOK OPTION: ...]

## YOUTUBE 1 | Title
[MODE: outline]
[LENGTH: 08:00]
[TITLE: option one]
[TITLE: option two]
[TITLE: option three]
[THUMBNAIL: five words or fewer]
[CHAPTER 00:00 | Name]
[OPENING 00:00-00:30]
- Every word of the first 30 seconds
[CHAPTER 00:30 | Name]
- Key lines

## PODCAST 1 | Title
[INTRO: spoken intro, under 60 words]
- Question?
[WHY: reason or follow-up]

## SOURCES
- https://... what it supports
```

AD and LAUNCH use the same layout as REEL.
