"""
funding_monitor.py
==================
Tracks new open-source funding and grant opportunities from multiple sources.
Saves previously seen opportunities to a JSON file so only NEW ones are shown
each run.

Sources monitored:
  1. FLOSS Fund           - https://floss.fund/
  2. NLnet Foundation     - https://nlnet.nl/
  3. Microsoft FOSS Fund  - GitHub (via GitHub HTML)
  4. Georgia Tech OSPO    - https://ospo.cc.gatech.edu/oss-funding-opportunities/
  5. Open Collective      - https://opencollective.com/

Optional notifications:
  - Email via Gmail (smtplib) — configure SMTP_* vars below
  - Telegram bot — configure TELEGRAM_* vars below

Usage:
  pip install requests beautifulsoup4
  python funding_monitor.py

Schedule (Replit):
  # In a shell script or Replit "Always On" + UptimeRobot ping, run daily:
  # 0 9 * * * python /path/to/funding_monitor.py
"""

import json
import os
import smtplib
import hashlib
import traceback
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import requests
from bs4 import BeautifulSoup

# ---------------------------------------------------------------------------
# Configuration — edit these or set as environment variables
# ---------------------------------------------------------------------------

# Path to the JSON file that stores previously seen opportunity IDs
SEEN_FILE = "seen_opportunities.json"

# Optional: Gmail SMTP settings for email notifications
# Set these as environment variables or replace the defaults with your values
SMTP_ENABLED = False                              # Set True to enable email
SMTP_FROM    = os.getenv("SMTP_FROM", "")        # your-email@gmail.com
SMTP_TO      = os.getenv("SMTP_TO", "")          # recipient@example.com
SMTP_PASS    = os.getenv("SMTP_PASS", "")        # Gmail App Password
SMTP_HOST    = "smtp.gmail.com"
SMTP_PORT    = 587

# Optional: Telegram bot notifications
TELEGRAM_ENABLED = False                                    # Set True to enable
TELEGRAM_TOKEN   = os.getenv("TELEGRAM_BOT_TOKEN", "")    # Bot token from @BotFather
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")      # Your chat ID

# Request timeout in seconds
REQUEST_TIMEOUT = 15

# User-Agent header to avoid being blocked by some sites
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; FundingMonitorBot/1.0; "
        "+https://github.com/your-repo)"
    )
}


# ---------------------------------------------------------------------------
# Category definitions
# Each source is assigned a display category for grouped output.
# ---------------------------------------------------------------------------

CATEGORIES = {
    "New Grants":           [],   # NLnet, FLOSS Fund, Georgia Tech OSPO
    "Company FOSS Funds":  [],   # Microsoft FOSS Fund
    "Recurring Sponsorships": [], # Open Collective
}


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------

def make_id(title: str, url: str) -> str:
    """Create a stable unique ID for an opportunity based on title + URL."""
    raw = f"{title.strip().lower()}|{url.strip().lower()}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def load_seen() -> set:
    """Load previously seen opportunity IDs from the JSON file."""
    if not os.path.exists(SEEN_FILE):
        return set()
    try:
        with open(SEEN_FILE, "r") as f:
            data = json.load(f)
        return set(data.get("seen", []))
    except (json.JSONDecodeError, IOError) as e:
        print(f"  [warn] Could not read {SEEN_FILE}: {e}")
        return set()


def save_seen(seen: set) -> None:
    """Persist seen opportunity IDs to the JSON file."""
    with open(SEEN_FILE, "w") as f:
        json.dump({"seen": list(seen), "last_run": datetime.utcnow().isoformat()}, f, indent=2)


def fetch_html(url: str) -> BeautifulSoup | None:
    """Fetch a URL and return a BeautifulSoup object, or None on failure."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        return BeautifulSoup(resp.text, "html.parser")
    except requests.RequestException as e:
        print(f"  [error] Failed to fetch {url}: {e}")
        return None


# ---------------------------------------------------------------------------
# Scrapers — one function per source
# Each returns a list of dicts with keys:
#   title, amount, deadline, apply_link, category, source
# ---------------------------------------------------------------------------

def scrape_floss_fund() -> list[dict]:
    """
    Scrape FLOSS Fund (https://floss.fund/) for open funding opportunities.
    FLOSS Fund offers small grants to maintainers of critical open-source projects.
    """
    results = []
    url = "https://floss.fund/"
    soup = fetch_html(url)
    if not soup:
        return results

    # Look for anchor tags that might list current grant rounds or blog posts
    # The site structure may change — this targets article/post listings
    for link in soup.find_all("a", href=True):
        href = link["href"]
        text = link.get_text(strip=True)

        # Filter for links that look like funding announcements
        if len(text) > 15 and any(
            kw in text.lower() for kw in ["fund", "grant", "apply", "round", "open"]
        ):
            full_url = href if href.startswith("http") else f"https://floss.fund{href}"
            results.append({
                "title":      text[:120],
                "amount":     "Varies",
                "deadline":   "See link",
                "apply_link": full_url,
                "category":   "New Grants",
                "source":     "FLOSS Fund",
            })

    # De-duplicate by link
    seen_links = set()
    unique = []
    for r in results:
        if r["apply_link"] not in seen_links:
            seen_links.add(r["apply_link"])
            unique.append(r)

    return unique[:5]  # Return up to 5 most recent links


def scrape_nlnet() -> list[dict]:
    """
    Scrape NLnet Foundation (https://nlnet.nl/) for open funding calls.
    NLnet offers grants of up to €50,000 for internet and open-source projects.
    """
    results = []
    url = "https://nlnet.nl/news/"
    soup = fetch_html(url)
    if not soup:
        return results

    # NLnet news page lists funding rounds — target article/news entries
    articles = soup.find_all(["article", "li", "div"], limit=30)
    for article in articles:
        link_tag = article.find("a", href=True)
        if not link_tag:
            continue

        text = link_tag.get_text(strip=True)
        href = link_tag["href"]

        if len(text) < 10:
            continue

        # Filter for call-for-proposals or grant-related content
        if any(kw in text.lower() for kw in ["call", "grant", "fund", "proposal", "open"]):
            full_url = href if href.startswith("http") else f"https://nlnet.nl{href}"
            results.append({
                "title":      text[:120],
                "amount":     "Up to €50,000",
                "deadline":   "See link",
                "apply_link": full_url,
                "category":   "New Grants",
                "source":     "NLnet Foundation",
            })

    # Also check the main funding page
    main_soup = fetch_html("https://nlnet.nl/funding/")
    if main_soup:
        for a in main_soup.find_all("a", href=True):
            text = a.get_text(strip=True)
            href = a["href"]
            if len(text) > 15 and "fund" in text.lower():
                full_url = href if href.startswith("http") else f"https://nlnet.nl{href}"
                results.append({
                    "title":      text[:120],
                    "amount":     "Up to €50,000",
                    "deadline":   "See link",
                    "apply_link": full_url,
                    "category":   "New Grants",
                    "source":     "NLnet Foundation",
                })

    # De-duplicate
    seen_links = set()
    unique = []
    for r in results:
        if r["apply_link"] not in seen_links:
            seen_links.add(r["apply_link"])
            unique.append(r)

    return unique[:5]


def scrape_microsoft_foss_fund() -> list[dict]:
    """
    Scrape the Microsoft FOSS Fund GitHub page for active voting/nomination cycles.
    The fund awards $10,000 to open-source projects chosen by Microsoft employees.
    GitHub page: https://github.com/microsoft/foss-fund
    """
    results = []
    url = "https://github.com/microsoft/foss-fund"
    soup = fetch_html(url)
    if not soup:
        return results

    # The README is rendered as HTML on the GitHub page
    readme = soup.find("article", {"class": lambda c: c and "markdown-body" in c})
    if not readme:
        # Fallback: look for any heading + link in the page
        readme = soup

    # Look for headings and list items describing active rounds or nominations
    for tag in readme.find_all(["h2", "h3", "li", "p"]):
        text = tag.get_text(strip=True)
        if len(text) < 10:
            continue
        if any(kw in text.lower() for kw in ["nominate", "voting", "round", "2024", "2025", "open"]):
            # Try to find a nearby link
            link_tag = tag.find("a", href=True) or tag.find_parent().find("a", href=True) if tag.find_parent() else None
            href = link_tag["href"] if link_tag else url
            if href.startswith("/"):
                href = f"https://github.com{href}"

            results.append({
                "title":      text[:120],
                "amount":     "$10,000",
                "deadline":   "See link",
                "apply_link": href if href.startswith("http") else url,
                "category":   "Company FOSS Funds",
                "source":     "Microsoft FOSS Fund",
            })

    # De-duplicate
    seen_links = set()
    unique = []
    for r in results:
        if r["apply_link"] not in seen_links:
            seen_links.add(r["apply_link"])
            unique.append(r)

    return unique[:4]


def scrape_gatech_ospo() -> list[dict]:
    """
    Scrape Georgia Tech OSPO's OSS Funding Opportunities page.
    This is a curated list of many funding sources — a good meta-list.
    URL: https://ospo.cc.gatech.edu/oss-funding-opportunities/
    """
    results = []
    url = "https://ospo.cc.gatech.edu/oss-funding-opportunities/"
    soup = fetch_html(url)
    if not soup:
        return results

    # The page typically lists opportunities as headings + paragraphs
    # Look for heading elements (h2, h3) as opportunity titles
    for heading in soup.find_all(["h2", "h3", "h4"]):
        text = heading.get_text(strip=True)
        if len(text) < 5:
            continue

        # Try to find an apply/more-info link near this heading
        apply_link = url  # default to page URL
        next_sibling = heading.find_next_sibling()
        if next_sibling:
            link_tag = next_sibling.find("a", href=True)
            if link_tag:
                href = link_tag["href"]
                apply_link = href if href.startswith("http") else f"https://ospo.cc.gatech.edu{href}"

        # Also look for inline link in the heading itself
        heading_link = heading.find("a", href=True)
        if heading_link:
            href = heading_link["href"]
            apply_link = href if href.startswith("http") else f"https://ospo.cc.gatech.edu{href}"

        # Determine amount from surrounding text if possible
        amount = "Varies"
        nearby_text = heading.get_text() + (
            next_sibling.get_text() if next_sibling else ""
        )
        for kw in ["$10,000", "$50,000", "€50,000", "$5,000", "€200,000"]:
            if kw in nearby_text:
                amount = kw
                break

        results.append({
            "title":      text[:120],
            "amount":     amount,
            "deadline":   "See link",
            "apply_link": apply_link,
            "category":   "New Grants",
            "source":     "Georgia Tech OSPO",
        })

    return results[:10]  # Cap at 10 entries


def scrape_open_collective() -> list[dict]:
    """
    Scrape Open Collective for active funds that accept applications.
    Focuses on the 'Open Source Collective' fiscal host which holds many
    recurring sponsorship programs.
    URL: https://opencollective.com/discover
    """
    results = []
    # The discover page lists collectives — filter for those under OSC
    url = "https://opencollective.com/discover?tag=open+source"
    soup = fetch_html(url)
    if not soup:
        return results

    # Open Collective renders pages client-side (React), so HTML scraping is limited.
    # Try to extract any og:title / meta info or static pre-rendered content.
    for meta in soup.find_all("meta", property=True):
        if meta.get("property") == "og:description":
            description = meta.get("content", "")
            if "collective" in description.lower():
                results.append({
                    "title":      "Open Source Collective — Active Fiscal Sponsorships",
                    "amount":     "Ongoing sponsorships",
                    "deadline":   "Rolling",
                    "apply_link": "https://opencollective.com/opensource",
                    "category":   "Recurring Sponsorships",
                    "source":     "Open Collective",
                })
                break

    # Also add the known top-level entry regardless (useful as a static pointer)
    results.append({
        "title":      "Open Collective — Apply for Fiscal Hosting",
        "amount":     "Crowdfunding + sponsorships",
        "deadline":   "Rolling",
        "apply_link": "https://opencollective.com/become-a-fiscal-host",
        "category":   "Recurring Sponsorships",
        "source":     "Open Collective",
    })

    return results[:3]


# ---------------------------------------------------------------------------
# Output formatters
# ---------------------------------------------------------------------------

def print_opportunity(opp: dict, is_new: bool = True) -> None:
    """Pretty-print a single funding opportunity to the terminal."""
    label = "[NEW]" if is_new else "     "
    print(f"\n  {label} {opp['title']}")
    print(f"         Source:   {opp['source']} ({opp['category']})")
    print(f"         Amount:   {opp['amount']}")
    print(f"         Deadline: {opp['deadline']}")
    print(f"         Link:     {opp['apply_link']}")


def print_section(title: str, items: list[dict]) -> None:
    """Print a labelled section of opportunities."""
    print(f"\n{'=' * 60}")
    print(f"  {title}  ({len(items)} found)")
    print(f"{'=' * 60}")
    if not items:
        print("  (none)")
    for opp in items:
        print_opportunity(opp)


# ---------------------------------------------------------------------------
# Notification helpers (optional)
# ---------------------------------------------------------------------------

def send_email(new_opps: list[dict]) -> None:
    """Send new opportunities via Gmail SMTP. Requires SMTP_* env vars."""
    if not SMTP_ENABLED or not new_opps:
        return
    if not all([SMTP_FROM, SMTP_TO, SMTP_PASS]):
        print("  [warn] SMTP settings incomplete — skipping email notification.")
        return

    body_lines = [f"Found {len(new_opps)} new open-source funding opportunities:\n"]
    for opp in new_opps:
        body_lines.append(
            f"[{opp['category']}] {opp['title']}\n"
            f"  Source:   {opp['source']}\n"
            f"  Amount:   {opp['amount']}\n"
            f"  Deadline: {opp['deadline']}\n"
            f"  Link:     {opp['apply_link']}\n"
        )
    body = "\n".join(body_lines)

    msg = MIMEMultipart()
    msg["Subject"] = f"[FundingMonitor] {len(new_opps)} New Opportunities — {datetime.utcnow().strftime('%Y-%m-%d')}"
    msg["From"]    = SMTP_FROM
    msg["To"]      = SMTP_TO
    msg.attach(MIMEText(body, "plain"))

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_FROM, SMTP_PASS)
            server.send_message(msg)
        print(f"\n  [email] Notification sent to {SMTP_TO}")
    except smtplib.SMTPException as e:
        print(f"\n  [email] Failed to send email: {e}")


def send_telegram(new_opps: list[dict]) -> None:
    """Send new opportunities via a Telegram bot. Requires TELEGRAM_* env vars."""
    if not TELEGRAM_ENABLED or not new_opps:
        return
    if not all([TELEGRAM_TOKEN, TELEGRAM_CHAT_ID]):
        print("  [warn] Telegram settings incomplete — skipping Telegram notification.")
        return

    lines = [f"*{len(new_opps)} New Open-Source Funding Opportunities*\n"]
    for opp in new_opps:
        lines.append(
            f"*{opp['title'][:80]}*\n"
            f"Source: {opp['source']}  |  Amount: {opp['amount']}\n"
            f"Deadline: {opp['deadline']}\n"
            f"[Apply / More Info]({opp['apply_link']})\n"
        )
    message = "\n".join(lines)

    api_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id":    TELEGRAM_CHAT_ID,
        "text":       message[:4096],   # Telegram message limit
        "parse_mode": "Markdown",
    }
    try:
        resp = requests.post(api_url, json=payload, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        print(f"\n  [telegram] Notification sent to chat {TELEGRAM_CHAT_ID}")
    except requests.RequestException as e:
        print(f"\n  [telegram] Failed to send Telegram message: {e}")


# ---------------------------------------------------------------------------
# Main runner
# ---------------------------------------------------------------------------

def run_all_scrapers() -> list[dict]:
    """
    Run all scrapers and return a flat list of all found opportunities.
    Add or remove scrapers here to extend coverage.
    """
    scrapers = [
        ("FLOSS Fund",          scrape_floss_fund),
        ("NLnet Foundation",    scrape_nlnet),
        ("Microsoft FOSS Fund", scrape_microsoft_foss_fund),
        ("Georgia Tech OSPO",   scrape_gatech_ospo),
        ("Open Collective",     scrape_open_collective),
    ]

    all_opps = []
    for name, scraper in scrapers:
        print(f"  Checking {name}...", end=" ", flush=True)
        try:
            found = scraper()
            print(f"{len(found)} opportunities found.")
            all_opps.extend(found)
        except Exception:
            print("ERROR")
            print(traceback.format_exc())

    return all_opps


def main() -> None:
    """Entry point: scrape all sources, filter for new ones, display results."""
    print(f"\nFunding Monitor — {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
    print("=" * 60)
    print("Scraping sources...")

    # Load previously seen IDs
    seen_ids = load_seen()

    # Run all scrapers
    all_opps = run_all_scrapers()

    # Assign unique IDs and split into new vs previously seen
    new_opps  = []
    old_opps  = []
    new_ids   = set()

    for opp in all_opps:
        opp_id = make_id(opp["title"], opp["apply_link"])
        opp["_id"] = opp_id
        new_ids.add(opp_id)
        if opp_id not in seen_ids:
            new_opps.append(opp)
        else:
            old_opps.append(opp)

    # Group new opportunities by category for display
    grouped: dict[str, list] = {cat: [] for cat in CATEGORIES}
    for opp in new_opps:
        cat = opp.get("category", "New Grants")
        if cat in grouped:
            grouped[cat].append(opp)
        else:
            grouped.setdefault(cat, []).append(opp)

    # Display results
    print(f"\nFound {len(all_opps)} total, {len(new_opps)} NEW since last run.")

    if new_opps:
        for category, items in grouped.items():
            if items:
                print_section(category, items)
    else:
        print("\n  No new opportunities found. All are already known.")
        print("  (Tip: delete seen_opportunities.json to reset and see all.)")

    # Save updated seen IDs (merge old + new)
    updated_seen = seen_ids | new_ids
    save_seen(updated_seen)
    print(f"\n  Saved {len(updated_seen)} total seen IDs to {SEEN_FILE}")

    # Optional notifications
    if new_opps:
        send_email(new_opps)
        send_telegram(new_opps)

    print("\nDone.\n")


# ---------------------------------------------------------------------------
# Schedule comment
# ---------------------------------------------------------------------------
# To run this script daily on Replit:
#
# Option A — Replit "Always On" + cron (shell):
#   Add a cron job in your shell startup or a separate cron script:
#   0 9 * * * cd /home/user/workspace && python funding_monitor.py >> funding_monitor.log 2>&1
#
# Option B — UptimeRobot (free):
#   1. Deploy this script as an HTTP endpoint (wrap in Flask/FastAPI, return 200).
#   2. Set UptimeRobot to ping that endpoint every 24 hours.
#   The ping triggers the scrape run.
#
# Option C — Replit Scheduled Deployments (if available on your plan):
#   Configure a scheduled deployment that runs `python funding_monitor.py`.
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    main()
