# Local Lead Finder (a Claude Code skill)

Builds lists of local US businesses with e-mail, phone, website, Google, Facebook and Instagram, on a filterable page with a download in Instantly's format.

## Install
Copy this folder to `~/.claude/skills/local-lead-finder/` and ask Claude: "build a lead list".

## What each person needs
- Claude Code and Python 3.9 or newer (no extra libraries).
- A DataForSEO account (paid per search, about US$ 0.002 per city and term).
- Optional: DeBounce or another e-mail verifier, and Instantly.

Keys stay on the user's own computer. Nothing is sent without confirmation.

## Tests
`python3 -m unittest discover -s tests`

## License
MIT. See [LICENSE](LICENSE).
