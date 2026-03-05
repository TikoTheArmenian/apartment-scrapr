import os
from dataclasses import dataclass
from typing import List


def _split_csv(value: str) -> List[str]:
    return [item.strip() for item in value.split(',') if item.strip()]


@dataclass(frozen=True)
class Settings:
    db_path: str = os.getenv('DB_PATH', 'listings.db')
    scrape_interval_minutes: int = int(os.getenv('SCRAPE_INTERVAL_MINUTES', '15'))
    min_confidence: float = float(os.getenv('MIN_CONFIDENCE', '0.7'))

    # Optional filters used by scraper matching layer.
    keywords: List[str] = None  # type: ignore[assignment]
    group_urls: List[str] = None  # type: ignore[assignment]

    # Auth/session settings for the browser scraper.
    facebook_email: str = os.getenv('FACEBOOK_EMAIL', '')
    facebook_password: str = os.getenv('FACEBOOK_PASSWORD', '')
    facebook_login_url: str = os.getenv('FACEBOOK_LOGIN_URL', 'https://www.facebook.com/login')
    browser_headless: bool = os.getenv('BROWSER_HEADLESS', 'true').lower() == 'true'
    browser_slow_mo_ms: int = int(os.getenv('BROWSER_SLOW_MO_MS', '0'))
    browser_timeout_ms: int = int(os.getenv('BROWSER_TIMEOUT_MS', '30000'))
    session_state_path: str = os.getenv('SESSION_STATE_PATH', 'fb_storage_state.json')
    posts_per_group: int = int(os.getenv('POSTS_PER_GROUP', '30'))
    max_scrolls_per_group: int = int(os.getenv('MAX_SCROLLS_PER_GROUP', '8'))

    # LLM provider settings.
    llm_provider: str = os.getenv('LLM_PROVIDER', 'anthropic').lower()
    anthropic_api_key: str = os.getenv('ANTHROPIC_API_KEY', '')
    openai_api_key: str = os.getenv('OPENAI_API_KEY', '')
    anthropic_model: str = os.getenv('ANTHROPIC_MODEL', 'claude-opus-4-5')
    openai_model: str = os.getenv('OPENAI_MODEL', 'gpt-4.1')

    # Web server settings.
    host: str = os.getenv('HOST', '127.0.0.1')
    port: int = int(os.getenv('PORT', '8000'))
    debug: bool = os.getenv('DEBUG', 'false').lower() == 'true'


settings = Settings(
    keywords=_split_csv(os.getenv('KEYWORDS', 'rent,sublet,roommate,apartment,housing,lease')),
    group_urls=_split_csv(os.getenv('GROUP_URLS', '')),
)
