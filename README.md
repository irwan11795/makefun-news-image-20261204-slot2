# The World in One Day — Painted Real

[![news-image-20261204](https://make.fun/badge/news-image-20261204.svg)](https://make.fun/bounty/news-image-20261204)
[![rank](https://make.fun/badge/news-image-20261204/irwan11795/makefun-news-image-20261204-meguri-slot2/rank.svg)](https://make.fun/bounty/news-image-20261204)
[![reward](https://make.fun/badge/news-image-20261204/irwan11795/makefun-news-image-20261204-meguri-slot2/reward.svg)](https://make.fun/bounty/news-image-20261204)

A one-page broadsheet front page summing up Friday 4 December 2026's world
news in a single 1024×1024 image: masthead, red ticker, FRIDAY IN NUMBERS
strip, 15 illustrated story cards in a painted-real watercolour style, a
hand-drawn world map with 15 numbered pins, 21 more dated briefs, a DATE
CHECK box excluding neighbouring days' news, and a chip legend. Lead story:
a US F-16 goes down over the Strait of Hormuz; the pilot ejected and was
picked up by an uncrewed drone boat.

## Build

Python 3, standard library only — no network, no dependencies, fully
deterministic. The program renders the page with a from-scratch TrueType
reader and glyph rasterizer, a scanline polygon filler, painterly scene
painters, a hand-written coastline set, and a from-scratch PNG encoder
(zlib deflate + CRC32). All text is set in the real Liberation fonts
(Serif Bold for display, Sans Regular/Bold for body) in `fonts/`.

```sh
mkdir -p out && MAKEFUN_OUTPUT_DIR=out python3 main.py
```

This writes a single `entry.png` (1024×1024, ≤1 MiB) into the output
directory. Two runs from any directory produce byte-identical files.

## Stories

15 illustrated stories (F-16 down over Hormuz · Kyiv mourns 14 killed ·
Papua riot toll 62 · Sarov nuclear institute accident, 5 killed · Shiveluch
erupts, 10 km ash · US payrolls −6,000 · AI-stock rout, KOSPI −5,01% ·
RBI hikes to 6.00% · Iran claims three tankers hit by mines · Woolworths
misled on 'Prices Dropped', 266 products · migrant boat sinks off Tunisia,
23 dead · Saudis intercept missile over the Red Sea · six killed in strikes
on Yarmouk Basin · Yoon's sentence cut 30 → 23 years · Sydney 41.7°C)
plus 21 more dated briefs — 36 stories in total. All figures are actual
4 December results (UTC), verified against named primary sources. Stories
from 1–3 December and earlier that aggregators resurface as 4 December
news are listed in the DATE CHECK box (17 items, including Kim's train
home from China, 3 Dec UTC) and deliberately excluded from the main list.
