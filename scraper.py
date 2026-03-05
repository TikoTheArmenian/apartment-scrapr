import re
import time
from typing import Dict, List, Optional, Set
from urllib.parse import urljoin

from browser import BrowserSession
from config import settings

try:
    from playwright.sync_api import Locator, Page
except Exception:  # pragma: no cover
    Locator = None  # type: ignore[assignment]
    Page = None  # type: ignore[assignment]


def _contains_keyword(text: str) -> bool:
    lowered = text.lower()
    return any(keyword.lower() in lowered for keyword in settings.keywords)


def _normalize_facebook_url(url: str) -> str:
    if not url:
        return ''
    if url.startswith('http://') or url.startswith('https://'):
        return url
    return urljoin('https://www.facebook.com', url)


def _extract_post_id(post_url: str) -> Optional[str]:
    if not post_url:
        return None

    patterns = [
        r'/posts/(\d+)',
        r'story_fbid=(\d+)',
        r'multi_permalinks=(\d+)',
        r'/permalink/(\d+)',
    ]
    for pattern in patterns:
        match = re.search(pattern, post_url)
        if match:
            return match.group(1)
    return None


def _best_text(article: Locator) -> str:
    selectors = [
        "div[data-ad-preview='message']",
        "div[dir='auto'] span",
    ]
    chunks: List[str] = []
    for selector in selectors:
        loc = article.locator(selector)
        count = min(loc.count(), 20)
        for idx in range(count):
            try:
                text = loc.nth(idx).inner_text().strip()
            except Exception:
                continue
            if text:
                chunks.append(text)
    if chunks:
        text = '\n'.join(chunks)
    else:
        try:
            text = article.inner_text()
        except Exception:
            text = ''
    return ' '.join(text.split())[:6000]


def _safe_text(locator: Locator) -> Optional[str]:
    try:
        if locator.count() == 0:
            return None
        value = locator.first.inner_text().strip()
        return value or None
    except Exception:
        return None


def _safe_attr(locator: Locator, attr: str) -> Optional[str]:
    try:
        if locator.count() == 0:
            return None
        value = locator.first.get_attribute(attr)
        return value.strip() if value else None
    except Exception:
        return None


def _extract_post(article: Locator, source_group: str) -> Optional[Dict[str, str]]:
    link_locator = article.locator(
        "a[href*='/posts/'], a[href*='story_fbid='], a[href*='permalink.php'], a[href*='multi_permalinks=']"
    )
    post_href = _safe_attr(link_locator, 'href')
    post_url = _normalize_facebook_url(post_href or '')
    post_id = _extract_post_id(post_url)

    if not post_id:
        return None

    raw_text = _best_text(article)
    if not raw_text or not _contains_keyword(raw_text):
        return None

    author_anchor = article.locator("h2 a, h3 a, strong a, span[dir='auto'] a")
    author_name = _safe_text(author_anchor) or 'Unknown'
    author_profile_url = _normalize_facebook_url(_safe_attr(author_anchor, 'href') or '')

    timestamp_anchor = article.locator("a[aria-label][href*='/posts/'], a[href*='story_fbid='], a[href*='permalink.php']")
    timestamp = _safe_attr(timestamp_anchor, 'aria-label') or _safe_text(timestamp_anchor) or ''

    return {
        'id': post_id,
        'text': raw_text,
        'url': post_url,
        'author_name': author_name,
        'author_profile_url': author_profile_url,
        'timestamp': timestamp,
        'source_group': source_group,
    }


def _dismiss_common_popups(page: Page) -> None:
    dismiss_selectors = [
        "div[aria-label='Close']",
        "div[role='button'][aria-label='Close']",
        "div[role='button']:has-text('Not Now')",
        "div[role='button']:has-text('Allow essential and optional cookies')",
        "div[role='button']:has-text('Only allow essential cookies')",
    ]
    for selector in dismiss_selectors:
        try:
            loc = page.locator(selector)
            if loc.count() > 0:
                loc.first.click(timeout=1500)
        except Exception:
            continue


def _group_name(page: Page, fallback_url: str) -> str:
    try:
        title = page.title().strip()
        if title:
            return title
    except Exception:
        pass
    return fallback_url


def _scrape_group(page: Page, group_url: str, seen_post_ids: Set[str]) -> List[Dict[str, str]]:
    page.goto(group_url, wait_until='domcontentloaded')
    page.wait_for_timeout(1200)
    _dismiss_common_popups(page)

    source_group = _group_name(page, group_url)
    collected: List[Dict[str, str]] = []

    for _ in range(settings.max_scrolls_per_group):
        article_nodes = page.locator("div[role='feed'] div[role='article'], div[role='article']")
        count = min(article_nodes.count(), settings.posts_per_group * 2)

        for idx in range(count):
            article = article_nodes.nth(idx)
            post = _extract_post(article, source_group)
            if not post:
                continue
            post_id = post['id']
            if post_id in seen_post_ids:
                continue
            seen_post_ids.add(post_id)
            collected.append(post)

            if len(collected) >= settings.posts_per_group:
                return collected

        page.mouse.wheel(0, 1800)
        page.wait_for_timeout(1200)

    return collected


def scrape_all_groups() -> List[Dict[str, str]]:
    if not settings.group_urls:
        return []

    session = BrowserSession(settings.facebook_email, settings.facebook_password)
    all_posts: List[Dict[str, str]] = []
    seen_post_ids: Set[str] = set()

    try:
        if not session.ensure_login():
            return []

        page = session.new_page()
        try:
            for group_url in settings.group_urls:
                group_posts = _scrape_group(page, group_url, seen_post_ids)
                all_posts.extend(group_posts)
                time.sleep(0.5)
        finally:
            page.close()
    finally:
        session.close()

    return all_posts
