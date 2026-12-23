---
name: local-lead-finder
description: Builds prospect lists of local US businesses (contractors and other local services) by state or city, with verified e-mails, clean company names, website, Google, Facebook and Instagram, on a filterable page with an Instantly-ready download. Asks for whatever it needs. Use when someone asks for "a list of X companies in Y", "prospect painters/roofers/tree services", "contractor leads", "lead list", "/local-lead-finder", or in Portuguese "criar lista de prospecção".
---

# Local Lead Finder

Reply in the user's language, in plain words, one question at a time. Never show keys. Nothing paid and nothing sent without a clear yes for that specific time.

## 1. See what is on this computer
`python3 <skill folder>/scripts/lead_finder.py check`

## 2. Ask (only what the person has not said yet)
1. **Niche**: which service? (becomes the search terms in English, e.g. `house painters`)
2. **Where**: which states or cities?
3. **Criteria**: the default is 15 to 150 reviews, rating 4.0 or higher, cities with 10,000+ people, no franchises and nobody already in the top 5 in 3+ cities. Change anything?
4. **Verify the e-mails?** If yes, name the tool `check` found: "I found DeBounce connected, use it?". If more than one, ask which. If none, explain how to connect one (DeBounce key in `~/.config/debounce/api-key`) or go on without verifying.
5. **Where does it go**: just the list, or Instantly too?

If DataForSEO (the search) is missing, explain: create an account at dataforseo.com and save `DATAFORSEO_LOGIN` and `DATAFORSEO_PASSWORD` in `~/.config/dataforseo.env`. The person types the password; you do not.

## 3. Local notes
If `references/local.md` exists on this computer, read it first: it may describe a system the owner already has for some niches. Otherwise follow the steps below.

## 4. Build the list
Create a folder for the list (e.g. `~/lead-lists/roofing-fl`) with a `job.json` holding only what differs from the defaults:

```json
{"terms": ["roofing contractor"], "states": ["FL"], "name_must_match": "roof", "exclude_words": ["supply", "store"]}
```
Other fields: `niche` (the short name of the list, e.g. `roofing`), `cities`, `min_population`, `max_cities`, `min_reviews`, `max_reviews`, `min_rating`, `drop_leaders`. Painting franchises and paint stores are already excluded (`assets/franchises.json`); put the franchises of the requested niche in `exclude_words`.

1. `lead_finder.py plan --job DIR`: show the number of cities and the cost. Ask before going on.
2. `lead_finder.py search --job DIR --max-usd <approved amount>` (in the background if long).
3. `lead_finder.py emails --job DIR`.
4. To verify: `lead_finder.py verify --job DIR` shows the cost; after the yes, add `--yes`. With another tool (a connector in the conversation), verify with it and save the results with `lead_finder.py import-checks --job DIR results.csv` (columns `email,result`).
5. `lead_finder.py build --job DIR`: open `list.html` for the person. It also writes `instantly.csv` (approved only), `other-channels.csv` and `leads.json` (the same rows, for other tools).

**Instantly**: by default the person imports `instantly.csv`. If an Instantly connector is available and they ask, ask first: upload to a list only, or add to a campaign (which one)? Confirm the count and the name. An active campaign starts sending by itself.

When done, report in 3 lines: how many businesses, how many with an approved e-mail, and how much was spent.
