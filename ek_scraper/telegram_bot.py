from __future__ import annotations

import asyncio
import logging
import os
import pathlib
import re
import statistics
from urllib.parse import quote

import aiohttp

from ek_scraper.data_store import AdItem
from ek_scraper.scraper import get_all_ad_items

_logger = logging.getLogger(__name__.split(".", 1)[0])

SEARCH_SUFFIX_RADIUS = "k0r10"
NUERNBERG_POSTAL_PREFIXES = ("90", "91")
MAX_DETAIL_MESSAGES = 12

WELCOME_TEXT = (
    "Send a search term (example: beats by dr dre).\n"
    "I will:\n"
    "1) scan whole Germany (radius),\n"
    "2) calculate mean(Q2,Q3) of prices,\n"
    "3) scan Nurnberg (postal code 90/91),\n"
    "4) send ads priced between 50% and 100% of that baseline.\n\n"
    "Use /help for commands."
)

HELP_TEXT = (
    "Commands:\n"
    "/start - show welcome message\n"
    "/help - show this help\n\n"
    "Usage:\n"
    "Just send any search term, for example:\n"
    "- iphone 15\n"
    "- ikea pax\n"
    "- beats by dr dre"
)


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")


def load_env_file(env_file: pathlib.Path) -> None:
    """Load KEY=VALUE pairs from a .env file into process environment."""
    if not env_file.exists():
        return

    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def normalize_search_term(term: str) -> str:
    normalized = "-".join(term.strip().split())
    return quote(normalized.lower(), safe="-")


def make_search_urls(term: str) -> dict[str, str]:
    normalized_term = normalize_search_term(term)
    return {
        "nuernberg": f"https://www.kleinanzeigen.de/s-nuernberg-%28mittelfr%29/{normalized_term}/k0l6810",
        "radius": f"https://www.kleinanzeigen.de/s-{normalized_term}/{SEARCH_SUFFIX_RADIUS}",
    }


def extract_postal_code(location: str) -> str | None:
    match = re.search(r"\b(\d{5})\b", location)
    return match.group(1) if match else None


def filter_nuernberg_postal_codes(ad_items: list[AdItem]) -> list[AdItem]:
    filtered_items: list[AdItem] = []
    for ad_item in ad_items:
        postal_code = extract_postal_code(ad_item.location)
        if postal_code is None:
            continue
        if postal_code.startswith(NUERNBERG_POSTAL_PREFIXES):
            filtered_items.append(ad_item)
    return filtered_items


def parse_price_eur(price_text: str) -> float | None:
    # Parse values like "1.299 € VB" or "899 €" and ignore non-numeric entries.
    match = re.search(r"(\d{1,3}(?:\.\d{3})*|\d+)(?:,\d+)?\s*€", price_text)
    if not match:
        return None
    normalized = match.group(1).replace(".", "")
    return float(normalized)


def extract_numeric_prices(ad_items: list[AdItem]) -> list[float]:
    prices: list[float] = []
    for ad_item in ad_items:
        price = parse_price_eur(ad_item.price)
        if price is not None:
            prices.append(price)
    return prices


def compute_q2_q3_mean(prices: list[float]) -> float | None:
    if len(prices) < 2:
        return None
    quartiles = statistics.quantiles(prices, n=4, method="inclusive")
    q2 = quartiles[1]
    q3 = quartiles[2]
    return (q2 + q3) / 2


def filter_items_in_price_window(
    ad_items: list[AdItem],
    min_threshold_eur: float,
    max_threshold_eur: float,
) -> list[tuple[AdItem, float]]:
    matches: list[tuple[AdItem, float]] = []
    for ad_item in ad_items:
        price = parse_price_eur(ad_item.price)
        if price is None:
            continue
        if min_threshold_eur <= price < max_threshold_eur:
            matches.append((ad_item, price))
    return sorted(matches, key=lambda item: item[1])


async def scrape_all_items(url: str) -> list[AdItem]:
    items: list[AdItem] = []
    async for ad_item in get_all_ad_items(url=url, recursive=True):
        items.append(ad_item)
    return items


class TelegramSearchBot:
    def __init__(self, token: str) -> None:
        self._token = token
        self._offset: int | None = None

    @property
    def _base_url(self) -> str:
        return f"https://api.telegram.org/bot{self._token}"

    async def send_message(self, session: aiohttp.ClientSession, chat_id: int, text: str) -> None:
        async with session.post(
            f"{self._base_url}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=aiohttp.ClientTimeout(total=20),
        ) as response:
            response.raise_for_status()

    async def get_updates(self, session: aiohttp.ClientSession) -> list[dict[str, object]]:
        payload: dict[str, int] = {"timeout": 30}
        if self._offset is not None:
            payload["offset"] = self._offset

        async with session.get(
            f"{self._base_url}/getUpdates",
            params=payload,
            timeout=aiohttp.ClientTimeout(total=40),
        ) as response:
            response.raise_for_status()
            data = await response.json()

        if not data.get("ok", False):
            raise RuntimeError(f"Telegram API error: {data}")
        results = data.get("result", [])
        if not isinstance(results, list):
            return []
        return results

    async def handle_term(self, session: aiohttp.ClientSession, chat_id: int, term: str) -> None:
        term = term.strip()
        if not term:
            await self.send_message(session, chat_id, "Please send a search term, e.g. ikea pax")
            return

        await self.send_message(session, chat_id, f"Starting search for: {term}")
        urls = make_search_urls(term)

        await self.send_message(session, chat_id, "Step 1/2: Scanning whole Germany (radius) and calculating baseline...")
        radius_items = await scrape_all_items(urls["radius"])
        radius_prices = extract_numeric_prices(radius_items)
        threshold_eur = compute_q2_q3_mean(radius_prices)
        if threshold_eur is None:
            await self.send_message(
                session,
                chat_id,
                (
                    "I found "
                    f"{len(radius_items)} ads in whole Germany (radius), "
                    f"but only {len(radius_prices)} had usable prices, so I could not calculate the mean."
                ),
            )
            return

        await self.send_message(session, chat_id, "Step 2/2: Scanning Nurnberg and comparing prices...")
        nuernberg_items = await scrape_all_items(urls["nuernberg"])
        nuernberg_items = filter_nuernberg_postal_codes(nuernberg_items)
        min_threshold_eur = threshold_eur * 0.5
        lower_priced_items = filter_items_in_price_window(
            nuernberg_items,
            min_threshold_eur=min_threshold_eur,
            max_threshold_eur=threshold_eur,
        )

        await self.send_message(
            session,
            chat_id,
            (
                f"I found {len(radius_items)} ads in whole Germany.\n"
                f"The mean of Q2 and Q3 prices was {threshold_eur:.2f} EUR "
                f"(calculated from {len(radius_prices)} priced ads).\n"
                f"I found {len(nuernberg_items)} ads in Nurnberg (postal code 90/91).\n"
                f"{len(lower_priced_items)} were between {min_threshold_eur:.2f} EUR and {threshold_eur:.2f} EUR."
            ),
        )

        if not lower_priced_items:
            await self.send_message(session, chat_id, "No matching cheaper ads right now.")
            return

        detail_items = lower_priced_items[:MAX_DETAIL_MESSAGES]
        remaining = len(lower_priced_items) - len(detail_items)
        await self.send_message(session, chat_id, f"Sending {len(detail_items)} best matches:")
        for index, (ad_item, numeric_price) in enumerate(detail_items, start=1):
            message = (
                f"{index}. {ad_item.title}\n"
                f"Price: {ad_item.price} ({numeric_price:.0f} EUR)\n"
                f"Location: {ad_item.location}\n"
                f"{ad_item.url}"
            )
            await self.send_message(session, chat_id, message)

        if remaining > 0:
            await self.send_message(
                session,
                chat_id,
                f"{remaining} more matches were found. Refine your search term if you want fewer, tighter results.",
            )

    async def run(self) -> None:
        async with aiohttp.ClientSession() as session:
            _logger.info("Telegram bot is running")
            while True:
                try:
                    updates = await self.get_updates(session)
                    for update in updates:
                        if not isinstance(update, dict):
                            continue

                        update_id = update.get("update_id")
                        if isinstance(update_id, int):
                            self._offset = update_id + 1

                        message = update.get("message")
                        if not isinstance(message, dict):
                            continue

                        chat = message.get("chat")
                        text = message.get("text")
                        if not isinstance(chat, dict) or not isinstance(text, str):
                            continue

                        chat_id = chat.get("id")
                        if not isinstance(chat_id, int):
                            continue

                        if text.startswith("/start"):
                            await self.send_message(
                                session,
                                chat_id,
                                WELCOME_TEXT,
                            )
                            continue

                        if text.startswith("/help"):
                            await self.send_message(session, chat_id, HELP_TEXT)
                            continue

                        if text.startswith("/"):
                            await self.send_message(
                                session,
                                chat_id,
                                "Unknown command. Use /help to see available commands.",
                            )
                            continue

                        try:
                            await self.handle_term(session, chat_id, text)
                        except Exception as exc:  # pragma: no cover - network/runtime guard
                            _logger.exception("Failed to process term '%s'", text)
                            await self.send_message(session, chat_id, f"Search failed: {exc}")
                except Exception:  # pragma: no cover - keep bot alive
                    _logger.exception("Polling failed, retrying")
                    await asyncio.sleep(3)


def main() -> None:
    configure_logging()
    load_env_file(pathlib.Path(".env"))
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Please set TELEGRAM_BOT_TOKEN environment variable")

    bot = TelegramSearchBot(token=token)
    asyncio.run(bot.run())


if __name__ == "__main__":
    main()