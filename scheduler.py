import time

import schedule

from config import settings
from db import init_db, is_duplicate, record_scan_run, save_listing
from llm_parser import parse_post
from scraper import scrape_all_groups


def run_job() -> None:
    posts_seen = 0
    inserted_count = 0
    parse_errors = 0

    posts = scrape_all_groups()
    for post in posts:
        posts_seen += 1
        post_id = post.get('id')
        if not post_id or is_duplicate(post_id):
            continue

        try:
            parsed = parse_post(post.get('text', ''))
        except Exception:
            parse_errors += 1
            continue

        if parsed.get('is_housing_listing') and (parsed.get('confidence') or 0) >= settings.min_confidence:
            if save_listing(post, parsed):
                inserted_count += 1

    record_scan_run(posts_seen=posts_seen, inserted_count=inserted_count, parse_errors=parse_errors)


def start_scheduler_loop() -> None:
    init_db()
    schedule.every(settings.scrape_interval_minutes).minutes.do(run_job)
    run_job()

    while True:
        schedule.run_pending()
        time.sleep(1)
