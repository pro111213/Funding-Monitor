# Funding Monitor

A lightweight Python script that tracks new open-source funding and grant
opportunities across multiple sources. Each run only surfaces NEW entries
you haven't seen before.

---

## Sources Monitored

| Category | Source | Details |
|---|---|---|
| New Grants | [FLOSS Fund](https://floss.fund/) | Small grants for critical open-source maintainers |
| New Grants | [NLnet Foundation](https://nlnet.nl/) | Up to €50,000 for internet & open-source projects |
| New Grants | [Georgia Tech OSPO](https://ospo.cc.gatech.edu/oss-funding-opportunities/) | Curated meta-list of OSS funding programs |
| Company FOSS Funds | [Microsoft FOSS Fund](https://github.com/microsoft/foss-fund) | $10,000 chosen by Microsoft employees |
| Recurring Sponsorships | [Open Collective](https://opencollective.com/) | Fiscal hosting + crowdfunding platform |

---

## Requirements

- Python 3.10+
- Two packages: `requests` and `beautifulsoup4`

Install them:

```bash
pip install requests beautifulsoup4
```

---

## Running the Script

```bash
python funding_monitor.py
```

On first run, all found opportunities are shown as "new". Subsequent runs only
show opportunities that weren't in the previous run. The script stores seen
opportunity IDs in `seen_opportunities.json` in the same directory.

To reset and see everything again, delete that file:

```bash
rm seen_opportunities.json
```

---

## Adding More URLs

Open `funding_monitor.py` and add a new scraper function following the same
pattern as the existing ones. For example:

```python
def scrape_my_new_source() -> list[dict]:
    """Scrape My New Source for grants."""
    results = []
    url = "https://example.com/grants"
    soup = fetch_html(url)
    if not soup:
        return results

    for heading in soup.find_all("h2"):
        text = heading.get_text(strip=True)
        if len(text) > 10:
            results.append({
                "title":      text[:120],
                "amount":     "Varies",
                "deadline":   "See link",
                "apply_link": url,
                "category":   "New Grants",   # or "Company FOSS Funds" / "Recurring Sponsorships"
                "source":     "My New Source",
            })
    return results
```

Then register it in `run_all_scrapers()`:

```python
scrapers = [
    ...
    ("My New Source", scrape_my_new_source),
]
```

---

## Optional Notifications

### Email (Gmail)

1. Create a [Gmail App Password](https://myaccount.google.com/apppasswords) (requires 2FA).
2. Set environment variables:
   ```bash
   export SMTP_FROM="you@gmail.com"
   export SMTP_TO="recipient@example.com"
   export SMTP_PASS="your-app-password"
   ```
3. In `funding_monitor.py`, set `SMTP_ENABLED = True`.

### Telegram Bot

1. Create a bot with [@BotFather](https://t.me/BotFather) and get the token.
2. Find your chat ID by messaging [@userinfobot](https://t.me/userinfobot).
3. Set environment variables:
   ```bash
   export TELEGRAM_BOT_TOKEN="123456:ABCdef..."
   export TELEGRAM_CHAT_ID="987654321"
   ```
4. In `funding_monitor.py`, set `TELEGRAM_ENABLED = True`.

---

## Running on a Schedule

### Replit — UptimeRobot (free, recommended)

1. Wrap the script in a minimal Flask server:
   ```python
   from flask import Flask
   import subprocess
   app = Flask(__name__)

   @app.route("/run")
   def run():
       subprocess.run(["python", "funding_monitor.py"])
       return "OK", 200
   ```
2. Deploy to Replit and set "Always On".
3. Set UptimeRobot to ping `https://your-repl.replit.app/run` every 24 hours.

### Linux/macOS — cron

```bash
# Run at 9am UTC every day
0 9 * * * cd /path/to/your/project && python funding_monitor.py >> funding_monitor.log 2>&1
```

Edit your crontab with `crontab -e`.

### Replit Scheduled Deployments

If your Replit plan supports scheduled runs, set the command to:

```
python funding_monitor.py
```

---

## Output Example

```
Funding Monitor — 2025-06-01 09:00 UTC
============================================================
Scraping sources...
  Checking FLOSS Fund... 3 opportunities found.
  Checking NLnet Foundation... 2 opportunities found.
  Checking Microsoft FOSS Fund... 2 opportunities found.
  Checking Georgia Tech OSPO... 8 opportunities found.
  Checking Open Collective... 2 opportunities found.

Found 17 total, 17 NEW since last run.

============================================================
  New Grants  (10 found)
============================================================

  [NEW] NLnet NGI Zero Entrust — Call for Proposals
         Source:   NLnet Foundation (New Grants)
         Amount:   Up to €50,000
         Deadline: See link
         Link:     https://nlnet.nl/entrust/

  ...

============================================================
  Company FOSS Funds  (2 found)
============================================================

  [NEW] Microsoft FOSS Fund Round 22 — Nominate a Project
         Source:   Microsoft FOSS Fund (Company FOSS Funds)
         Amount:   $10,000
         Deadline: See link
         Link:     https://github.com/microsoft/foss-fund

  ...

Done.
```

---

## File Structure

```
funding_monitor.py         # Main script
seen_opportunities.json    # Auto-generated; tracks what you've seen
README_funding_monitor.md  # This file
```

---

## License

MIT — use freely, modify, share.
