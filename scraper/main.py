import os
import sys
import time
import re
from playwright.sync_api import (
    sync_playwright,
    Browser,
    Page,
    TimeoutError as PlaywrightTimeout,
)

sys.path.insert(0, os.path.dirname(__file__))
from db import init_db, company_exists, add_company
from state import (
    load_state,
    save_state,
    update_page_complete,
    add_failed_entry,
    get_pending_failures,
    get_seen_companies,
)
from export import export_to_csv

BASE_URL = "https://www.esdm.go.id/apdn/Jasa"
TOTAL_PAGES = 360
DELAY_BETWEEN_PAGES = 8
MAX_RETRIES = 3


def check_robots_txt(browser: Browser) -> bool:
    try:
        page = browser.new_page()
        robots_url = f"{BASE_URL.split('/apdn')[0]}/robots.txt"
        response = page.goto(robots_url, timeout=10000)
        if response and response.status == 200:
            content = page.content()
            page.close()
            if "Disallow" in content:
                print(f"[robots.txt] Found - checking directives...")
                return True
        page.close()
        return True
    except Exception as e:
        print(f"[robots.txt] Could not check: {e}")
        return True


def extract_entries_from_page(page: Page) -> list:
    entries = page.evaluate("""
    () => {
        const seen = new Set();
        const entries = [];
        const table = document.querySelector('table#DataTables_Table_0');
        if (!table) return entries;

        const tbody = table.querySelector('tbody');
        if (!tbody) return entries;

        const rows = tbody.querySelectorAll('tr');
        rows.forEach(row => {
            const cells = row.querySelectorAll('td');
            if (cells.length < 1) return;

            const firstCell = cells[0];
            const link = firstCell.querySelector('a.detail');
            if (!link) return;

            const companyName = link.textContent.trim();
            if (seen.has(companyName)) return;
            seen.add(companyName);

            entries.push({
                company_name: companyName
            });
        });
        return entries;
    }
    """)
    print(f"Found {len(entries)} entries")
    return entries


def extract_detail_from_modal(page: Page) -> dict:
    data = {"pic": None, "phone": None}
    try:
        pic_element = page.locator("text=PIC Kontak").locator("..")
        if pic_element.count() > 0:
            pic_text = pic_element.inner_text()
            if "PIC Kontak" in pic_text:
                data["pic"] = pic_text.replace("PIC Kontak", "").strip()

        phone_element = page.locator("text=Telepon").locator("..")
        if phone_element.count() > 0:
            phone_text = phone_element.inner_text()
            if "Telepon" in phone_text:
                data["phone"] = phone_text.replace("Telepon", "").strip()
    except Exception as e:
        print(f"[detail] Error extracting data: {e}")
    return data


def process_entry(page: Page, entry: dict, seen_companies: set) -> bool:
    company_name = entry["company_name"]
    if company_name in seen_companies:
        return False

    retry_count = 0
    while retry_count < MAX_RETRIES:
        try:
            link = page.locator(f"a:has-text('{company_name}')").first
            link.click()

            page.wait_for_selector("text=Detail", timeout=10000)
            time.sleep(0.5)

            detail_data = extract_detail_from_modal(page)

            add_company(
                name=company_name,
                pic=detail_data.get("pic"),
                phone=detail_data.get("phone"),
            )

            close_btn = page.locator("button:has-text('Tutup')").first
            if close_btn.count() > 0:
                close_btn.click()
            else:
                page.keyboard.press("Escape")

            page.wait_for_selector("text=Detail", state="hidden", timeout=5000)
            return True

        except PlaywrightTimeout:
            retry_count += 1
            add_failed_entry(company_name, entry.get("page_num", 0), "timeout")
        except Exception as e:
            retry_count += 1
            add_failed_entry(company_name, entry.get("page_num", 0), str(e))
            if retry_count >= MAX_RETRIES:
                break

    try:
        close_btn = page.locator("button:has-text('Tutup')").first
        if close_btn.count() > 0:
            close_btn.click()
        else:
            page.keyboard.press("Escape")
    except:
        pass

    return False


def run():
    init_db()
    state = load_state()
    last_page = state.get("last_successful_page", 0)
    seen_companies = set(get_seen_companies())

    print(f"Starting from page {last_page + 1}")
    print(f"Companies already processed: {len(seen_companies)}")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        check_robots_txt(browser)

        page = browser.new_page()
        page.set_default_timeout(30000)

        failed_this_run = []
        page.goto(BASE_URL, timeout=30000)
        page.wait_for_timeout(5000)

        for page_num in range(last_page + 1, TOTAL_PAGES + 1):
            print(f"Processing page {page_num}/{TOTAL_PAGES}")

            retry_count = 0
            while retry_count < MAX_RETRIES:
                try:
                    if page_num > 1:
                        page.get_by_role("link", name=str(page_num), exact=True).click()
                        page.wait_for_timeout(3000)

                    entries = extract_entries_from_page(page)
                    print(f"  Found {len(entries)} entries")

                    processed_companies = []
                    for entry in entries:
                        entry["page_num"] = page_num
                        if process_entry(page, entry, seen_companies):
                            seen_companies.add(entry["company_name"])
                            processed_companies.append(entry["company_name"])
                        time.sleep(DELAY_BETWEEN_PAGES)

                    update_page_complete(page_num, processed_companies, failed_this_run)
                    failed_this_run = []
                    break

                except PlaywrightTimeout:
                    retry_count += 1
                    print(
                        f"  Timeout on page {page_num}, retry {retry_count}/{MAX_RETRIES}"
                    )
                except Exception as e:
                    retry_count += 1
                    print(
                        f"  Error on page {page_num}: {e}, retry {retry_count}/{MAX_RETRIES}"
                    )

            if retry_count >= MAX_RETRIES:
                print(f"  Skipping page {page_num} after {MAX_RETRIES} failures")

            time.sleep(DELAY_BETWEEN_PAGES)

        pending = get_pending_failures()
        if pending:
            print(f"Retrying {len(pending)} failed entries...")

        browser.close()

    print("Scraping complete!")
    csv_path = export_to_csv()
    print(f"Exported leads to {csv_path}")


if __name__ == "__main__":
    run()
