import logging
from typing import Any
from urllib.parse import urlsplit

import aiohttp
import sentry_sdk


async def fetch(
    url: str,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    timeout: int = 5,
) -> Any:
    try:
        async with (
            aiohttp.ClientSession() as session,
            session.get(
                url,
                headers=headers,
                params=params,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as response,
        ):
            if response.status == 200:
                res = await response.json()
                return res if isinstance(res, dict) else {"value": res, "status": 200}
            return {"error": True, "status": response.status}
    except (aiohttp.ClientError, TimeoutError) as e:
        logging.warning("Weather Assist: %s didn't answer: %r", urlsplit(url).netloc, e)
        return {"error": True, "status": 999, "message": str(e)}
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return {"error": True, "status": 999, "message": str(e)}


async def _fetch_bytes(
    url: str,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    timeout: int = 5,
) -> bytes | None:
    try:
        async with (
            aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=timeout)
            ) as session,
            session.get(url, headers=headers, params=params) as response,
        ):
            return await response.read() if response.status == 200 else None
    except (aiohttp.ClientError, TimeoutError) as e:
        logging.warning("Weather Assist: %s didn't answer: %r", urlsplit(url).netloc, e)
        return None
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return None
