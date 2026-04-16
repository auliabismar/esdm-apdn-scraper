# ESDM APDN Scraper

Web scraper for Indonesian energy/oil & gas service company registry at [esdm.go.id/apdn/Jasa](https://www.esdm.go.id/apdn/Jasa).

## Purpose

Collect company lead data (name, PIC, phone) for outreach campaigns from the ESDM (Energi dan Sumber Daya Mineral) government registry.

## Features

- **Polite scraping** with 8-second delays to avoid IP bans
- **Resume capability** - interrupted runs resume from last successful page
- **Company deduplication** - same company with multiple services is scraped only once
- **SQLite storage** - tracks all scraped companies
- **CSV export** - ready for outreach tools

## Architecture

- `scraper/main.py` - Playwright orchestrator (pagination, entry extraction, modal dialog handling)
- `scraper/db.py` - SQLite operations (company storage, dedup logic)
- `scraper/state.py` - JSON state file (last_successful_page, processed_companies, failed_entries)
- `scraper/export.py` - CSV export for lead lists

## Setup

```bash
pip install -r requirements.txt
python -m playwright install chromium
```

## Usage

```bash
# Run scraper (will resume from last position if interrupted)
python -m scraper.main

# Export to CSV
python -m scraper.export
```

## Output Files

| File | Description |
|------|-------------|
| `leads.db` | SQLite database (created at runtime) |
| `state.json` | Resume state file (created at runtime) |
| `leads_export.csv` | Exported lead list (created on demand) |

## Data

| Field | Description |
|-------|-------------|
| `company_name` | Registered company name |
| `pic` | Contact person name |
| `phone` | Contact phone number |

## Constraints

- **Always** respect robots.txt
- **Always** 8-second delay between requests
- **Max** 3 retries per entry before skipping
- **Never** re-scrape a company once data is captured
