import json
import re
from typing import Any, Dict, Optional

from config import settings

try:
    import anthropic  # type: ignore
except Exception:  # pragma: no cover
    anthropic = None

try:
    from openai import OpenAI  # type: ignore
except Exception:  # pragma: no cover
    OpenAI = None


SYSTEM_PROMPT = """
You are a housing listing parser. Extract structured data from Facebook group posts.
Return ONLY valid JSON with these fields:
{
  "is_housing_listing": true/false,
  "listing_type": "rent|sublet|roommate|sale|unknown",
  "price": "$X/mo or null",
  "location": "neighborhood/city or null",
  "bedrooms": number or null,
  "bathrooms": number or null,
  "available_date": "date string or null",
  "duration": "short-term|long-term|unknown",
  "amenities": ["list", "of", "features"],
  "contact_info": "phone/email if mentioned or null",
  "post_summary": "2 sentence summary",
  "confidence": 0.0-1.0
}
If it's not a housing listing, return is_housing_listing: false.
""".strip()


def _default_payload() -> Dict[str, Any]:
    return {
        "is_housing_listing": False,
        "listing_type": "unknown",
        "price": None,
        "location": None,
        "bedrooms": None,
        "bathrooms": None,
        "available_date": None,
        "duration": "unknown",
        "amenities": [],
        "contact_info": None,
        "post_summary": "",
        "confidence": 0.0,
    }


def _extract_json_object(text: str) -> Dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith('```'):
        cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned)
        cleaned = re.sub(r'\s*```$', '', cleaned)

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    match = re.search(r'\{.*\}', cleaned, flags=re.DOTALL)
    if not match:
        raise ValueError('No JSON object found in model output')
    return json.loads(match.group(0))


def _normalize_payload(data: Dict[str, Any]) -> Dict[str, Any]:
    result = _default_payload()
    result.update({k: v for k, v in data.items() if k in result})

    result['is_housing_listing'] = bool(result['is_housing_listing'])
    result['listing_type'] = str(result['listing_type'] or 'unknown').lower()
    if result['listing_type'] not in {'rent', 'sublet', 'roommate', 'sale', 'unknown'}:
        result['listing_type'] = 'unknown'

    result['duration'] = str(result['duration'] or 'unknown').lower()
    if result['duration'] not in {'short-term', 'long-term', 'unknown'}:
        result['duration'] = 'unknown'

    for key in ('bedrooms', 'bathrooms'):
        value = result[key]
        if value is None:
            continue
        try:
            result[key] = int(float(value))
        except (TypeError, ValueError):
            result[key] = None

    amenities = result.get('amenities')
    if isinstance(amenities, list):
        result['amenities'] = [str(item).strip() for item in amenities if str(item).strip()]
    else:
        result['amenities'] = []

    try:
        confidence = float(result.get('confidence') or 0.0)
    except (TypeError, ValueError):
        confidence = 0.0
    result['confidence'] = max(0.0, min(1.0, confidence))

    for key in ('price', 'location', 'available_date', 'contact_info', 'post_summary'):
        value = result.get(key)
        result[key] = str(value).strip() if value not in (None, '') else None

    if result['post_summary'] is None:
        result['post_summary'] = ''

    return result


def _heuristic_fallback(post_text: str) -> Dict[str, Any]:
    payload = _default_payload()
    lowered = post_text.lower()
    keyword_hit = any(token in lowered for token in ('rent', 'sublet', 'room', 'lease', 'apartment', 'housing'))
    payload['is_housing_listing'] = keyword_hit
    payload['confidence'] = 0.35 if keyword_hit else 0.0
    payload['post_summary'] = ' '.join(post_text.split())[:300]
    return payload


def _parse_with_anthropic(post_text: str) -> Optional[Dict[str, Any]]:
    if anthropic is None or not settings.anthropic_api_key:
        return None
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    response = client.messages.create(
        model=settings.anthropic_model,
        max_tokens=500,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": post_text}],
    )
    text = ''
    for part in response.content:
        if getattr(part, 'type', None) == 'text':
            text += part.text
    return _extract_json_object(text)


def _parse_with_openai(post_text: str) -> Optional[Dict[str, Any]]:
    if OpenAI is None or not settings.openai_api_key:
        return None
    client = OpenAI(api_key=settings.openai_api_key)
    response = client.responses.create(
        model=settings.openai_model,
        input=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": post_text},
        ],
        max_output_tokens=500,
    )
    text = getattr(response, 'output_text', '') or ''
    return _extract_json_object(text)


def parse_post(post_text: str) -> Dict[str, Any]:
    parser_order = [_parse_with_anthropic, _parse_with_openai]
    if settings.llm_provider == 'openai':
        parser_order = [_parse_with_openai, _parse_with_anthropic]

    for parser in parser_order:
        try:
            result = parser(post_text)
            if result is not None:
                return _normalize_payload(result)
        except Exception:
            continue

    return _normalize_payload(_heuristic_fallback(post_text))
