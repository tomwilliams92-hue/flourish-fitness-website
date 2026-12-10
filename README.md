# Flourish Fitness with Amy: website

A home page (`index.html`) and four class pages (`pregnancy-pilates/`, `postnatal-classes/`, `pilates/`, `womens-hiit/`). `build_pages.py` writes the class pages, `llms.txt` and `sitemap.xml`, and fills the parts of `index.html` between `<!-- build:… -->` markers, so search engines and AI tools can read the classes without running JavaScript.

## Where the classes come from

Amy only has to keep **Bookwhen** up to date. The site does the rest:

- `update_classes.py` reads her public Bookwhen page (bookwhen.com/flourishfitnesswithamy) and writes `data/classes.js`: every class, its day, time, venue, prices, whether it's fully booked, and the next dates. (Amy asked on 16.11.2026 for the number of spaces left NOT to be shown.)
- The page builds the class cards, the "Coming up" list, the special-event card and each venue's class list from that file.
- Every 3 hours Tom's iMac runs it (launchd job `com.tw.flourish-classes`, script `~/Tools/flourish-sync/sync.sh`, log `sync.log` beside it) and pushes `data/classes.js` when something has changed, so the live site follows Bookwhen on its own. It pauses while the Mac is off.
- To move it off the Mac: give the GitHub token `workflow` scope and add `update-classes.yml` (kept in the Google Drive copy under `.github/workflows/`) to this repo. GitHub then runs it every 3 hours instead; unload the launchd job afterwards.
- Run it by hand any time: `python3 -I update_classes.py && python3 -I build_pages.py`
- `build_pages.py` runs after it in the sync, so the class pages, the static timetable and `llms.txt` follow Bookwhen too. Edit the page wording in the `PAGES` list at the bottom of `build_pages.py`, never in the generated `*/index.html` files.

A new class added on Bookwhen appears on the site automatically, using the first paragraph of its Bookwhen description. To give it nicer wording and tags, add an entry to `INFO` near the bottom of `index.html`.

Two weekly classes aren't on Bookwhen, so they're typed into `EXTRA` in `index.html`: **Chair Pilates** (Tuesdays 9.30am, just turn up) and **Sensory Steps** (Tuesdays 1.30pm, booked through Babi Actif). If Amy puts either on Bookwhen, the typed one drops out by itself.

If Bookwhen ever changes its page layout, the script stops with an error and the site keeps the last good list. The longer-term fix is Bookwhen's API (Amy would create a read-only API token in Bookwhen's settings).

## Other content

- Google reviews: 5.0 from 21 reviews (checked 16.11.2026). The eight quotes are typed in; update the count in the hero badge and the reviews section when it changes.
- Photos: from Amy's Instagram. `img/amy.jpg` is cropped from her "Hey, I'm Amy" post, with the overlay text removed from her hair.
- Live at https://flourishfitnesswithamy.com (domain at Fasthosts in Tom's account; DNS = 4 GitHub A records + CNAME www → tomwilliams92-hue.github.io). The old github.io link redirects there.

## Waiting on Amy (asked 10.12.2026 by WhatsApp and email)

The class pages are written with only facts already on the site or Bookwhen. When Amy replies, add to the `PAGES` wording in `build_pages.py`:

- Her own story (why she started Flourish, being a mum) for the "Your instructor" sections
- A typical session in her words for each class
- The exact C-section return guidance she gives (pages say 8 to 10 weeks, as on the home page)
- A phone number, if she wants one shown (would also go into the structured data)
- Age range of babies at MumFit Lift and Lift+
- Anything extra to bring to Preglates (mat? cushion?)
