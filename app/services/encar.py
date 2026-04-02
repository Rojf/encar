from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from playwright.sync_api import (
    Page,
    sync_playwright,
    TimeoutError as PlaywrightTimeoutError,
)

LIST_CARD_WAIT_JS = """
() => {
    const nodes = Array.from(document.querySelectorAll("li, article, section, div"));
    // Numbers on ENCAR may appear with or without thousand separators (e.g. "123,456 km" vs "123456 km")
    // and price may have 4+ digits without commas (e.g. "5000만원").
    const mileageRe = /(?:\\d{1,3}(?:,\\d{3})+|\\d+)\\s*km/i;
    const priceRe = /(?:\\d{1,3}(?:,\\d{3})+|\\d+)\\s*만원/i;

    for (const node of nodes) {
        const text = (node.innerText || "").replace(/\\s+/g, " ").trim();
        if (!text) continue;
        if (text.length > 900) continue;
        if (!mileageRe.test(text) || !priceRe.test(text)) continue;

        // Be conservative: require at least one price+e mileage pair in the same node.
        const mileageCount = (text.match(/(?:\\d{1,3}(?:,\\d{3})+|\\d+)\\s*km/ig) || []).length;
        const priceCount = (text.match(/(?:\\d{1,3}(?:,\\d{3})+|\\d+)\\s*만원/ig) || []).length;
        if (mileageCount > 0 && priceCount > 0) return true;
    }

    return false;
}
"""

LIST_CARD_EXTRACT_JS = """
() => {
    const clean = (value) => (value || "").replace(/\\s+/g, " ").trim();
    const toAbs = (value) => {
        if (!value) return "";
        try {
            return new URL(value, location.origin).toString();
        } catch (error) {
            return "";
        }
    };

    const mileageRe = /(?:\\d{1,3}(?:,\\d{3})+|\\d+)\\s*km/i;
    const priceRe = /(?:\\d{1,3}(?:,\\d{3})+|\\d+)\\s*만원/i;
    const skipText = /^(엔카진단|엔카믿고|찜하기|찜|비교|상담|광고|더보기|리스|할부)$/;

    const pickTitleFromLines = (lines) => {
        for (const line of lines) {
            const value = clean(line);
            if (!value) continue;
            if (value.length < 2 || value.length > 80) continue;
            if (mileageRe.test(value) || priceRe.test(value)) continue;
            if (/\\d{2}\\/\\d{2}\\s*식/.test(value)) continue;
            if (skipText.test(value)) continue;
            return value;
        }
        return "";
    };

    const nodes = Array.from(document.querySelectorAll("li, article, section, div"));
    const rows = [];
    const seen = new Set();

    for (const node of nodes) {
        const text = clean(node.innerText);
        if (!text) continue;
        if (text.length > 900) continue;
        if (!mileageRe.test(text) || !priceRe.test(text)) continue;

        const mileageCount = (text.match(/(?:\\d{1,3}(?:,\\d{3})+|\\d+)\\s*km/ig) || []).length;
        const priceCount = (text.match(/(?:\\d{1,3}(?:,\\d{3})+|\\d+)\\s*만원/ig) || []).length;
        if (mileageCount === 0 || priceCount === 0) continue;
        if (mileageCount > 5 || priceCount > 5) continue;

        const lines = (node.innerText || "")
            .split(/\\n+/)
            .map(clean)
            .filter(Boolean);

        let title = "";
        const titleSelectors = [
            "[data-testid*=title]",
            "[class*=title]",
            "[class*=name]",
            "h1, h2, h3, h4, h5",
            "strong",
            "b"
        ];

        for (const selector of titleSelectors) {
            const el = node.querySelector(selector);
            if (!el) continue;

            const value = clean(el.textContent || "");
            if (!value) continue;
            if (value.length < 2 || value.length > 80) continue;
            if (mileageRe.test(value) || priceRe.test(value)) continue;
            if (/\\d{2}\\/\\d{2}\\s*식/.test(value)) continue;
            if (skipText.test(value)) continue;

            title = value;
            break;
        }

        if (!title) {
            title = pickTitleFromLines(lines);
        }
        if (!title) continue;

        let linkNode = null;
        const linkSelectors = [
            "a[href*='vehicleid=']",
            "a[href*='carid=']",
            "a[href*='dc_cardetailview']",
            "a[href*='/cars/detail/']",
            "a[href*='car.encar.com']",
            "a[href]"
        ];
        for (const selector of linkSelectors) {
            linkNode = node.querySelector(selector);
            if (linkNode) break;
        }

        const imageNode = node.querySelector("img");
        if (!linkNode && !imageNode) continue;

        const href = linkNode ? toAbs(linkNode.getAttribute("href")) : "";
        const image = imageNode
            ? toAbs(
                imageNode.currentSrc ||
                imageNode.getAttribute("src") ||
                imageNode.getAttribute("data-src") ||
                imageNode.getAttribute("data-lazy-src") ||
                ""
            )
            : "";

        const key = [title, href, mileageCount, priceCount].join("|");
        if (seen.has(key)) continue;
        seen.add(key);

        rows.push({
            title,
            text,
            href,
            image,
        });
    }

    return rows;
}
"""


@dataclass(slots=True)
class CarPayload:
    source_id: str
    source_url: str
    brand: str
    model: str
    title: str
    year: int | None
    mileage_km: int | None
    price_krw: int | None
    photo_url: str

    def to_dict(self) -> dict:
        return asdict(self)


class EncarScraper:
    def __init__(self, headless: bool = True) -> None:
        self.headless = headless
        self.debug_dir = Path("debug")
        self.debug_dir.mkdir(exist_ok=True)

    def scrape(self, urls: list[str], limit: int = 24) -> list[CarPayload]:
        items: list[CarPayload] = []
        seen_ids: set[str] = set()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless)
            context = browser.new_context(
                locale="ko-KR",
                timezone_id="Asia/Seoul",
                viewport={"width": 1440, "height": 2400},
                user_agent=(
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/123.0.0.0 Safari/537.36"
                ),
            )
            page = context.new_page()
            page.set_default_timeout(60000)

            for raw_url in urls:
                if len(items) >= limit:
                    break

                url = self._normalize_url(raw_url)

                page_items = self._scrape_list_page(
                    page=page,
                    url=url,
                    limit=limit - len(items),
                )

                for item in page_items:
                    if item.source_id in seen_ids:
                        continue
                    seen_ids.add(item.source_id)
                    items.append(item)

            context.close()
            browser.close()

        if not items:
            raise RuntimeError(
                "ENCAR scraper parsed 0 cars. "
                "Check debug/encar_last.txt and debug/encar_last.png"
            )

        return items

    def _normalize_url(self, url: str) -> str:
        return re.sub(r"\\([?=&#!])", r"\1", url).strip()

    def _wait_for_cards(self, page: Page, timeout: int = 35000) -> None:
        page.wait_for_function(LIST_CARD_WAIT_JS, timeout=timeout)

    def _save_debug_artifacts(self, page: Page) -> None:
        html = page.content()
        text = page.locator("body").inner_text()

        (self.debug_dir / "encar_last.html").write_text(html, encoding="utf-8")
        (self.debug_dir / "encar_last.txt").write_text(text, encoding="utf-8")
        page.screenshot(path=str(self.debug_dir / "encar_last.png"), full_page=True)

    def _scrape_list_page(self, page: Page, url: str, limit: int) -> list[CarPayload]:
        page.goto(url, wait_until="domcontentloaded")

        try:
            page.wait_for_load_state("networkidle", timeout=10000)
        except PlaywrightTimeoutError:
            pass

        wait_attempts = 0
        for _ in range(4):
            try:
                self._wait_for_cards(page)
                break
            except PlaywrightTimeoutError:
                wait_attempts += 1
                page.mouse.wheel(0, 2200)

        for _ in range(2):
            page.mouse.wheel(0, 2200)

        self._save_debug_artifacts(page)

        raw_rows: Any = page.evaluate(LIST_CARD_EXTRACT_JS)
        if not isinstance(raw_rows, list):
            raw_rows = []

        items: list[CarPayload] = []
        seen_ids: set[str] = set()
        skipped_none = 0
        skipped_dupe = 0

        for row in raw_rows:
            item = self._build_item(row, page.url)
            if not item:
                skipped_none += 1
                continue
            if item.source_id in seen_ids:
                skipped_dupe += 1
                continue
            seen_ids.add(item.source_id)
            items.append(item)
            if len(items) >= limit:
                break

        return items

    def _build_item(self, row: dict[str, Any], page_url: str) -> CarPayload | None:
        text = (row.get("text") or "").strip()
        title = (row.get("title") or "").strip()

        if not text:
            return None

        if not title:
            title = self._extract_title_from_text(text)

        if not title:
            return None

        source_url = (row.get("href") or "").strip()
        if not source_url or source_url.startswith("javascript:"):
            source_url = page_url

        photo = (row.get("image") or "").strip()
        if photo.startswith("data:"):
            photo = ""

        brand, model = self._split_brand_model(title)
        year = self._extract_year(text)
        mileage = self._extract_mileage(text)
        price = self._extract_price(text)
        external_id = self._make_external_id(source_url, title, mileage, price)

        return CarPayload(
            source_id=external_id,
            source_url=source_url,
            brand=brand,
            model=model,
            title=title,
            year=year,
            mileage_km=mileage,
            price_krw=price,
            photo_url=photo,
        )

    def _extract_title_from_text(self, text: str) -> str:
        match = re.search(r"(.+?)\s+\d{2}/\d{2}\s*식", text)
        if match:
            title = match.group(1).strip()
            if len(title) >= 2:
                return title

        stop_words = {"엔카진단", "엔카믿고", "찜하기", "찜", "비교", "상담", "광고"}
        chunks = text.split()
        title_parts: list[str] = []

        for chunk in chunks:
            if re.search(r"(\d{1,3}(?:,\d{3})+|\d+)\s*km", chunk, flags=re.I):
                break
            if "만원" in chunk:
                break
            if chunk in stop_words:
                continue
            title_parts.append(chunk)

        title = " ".join(title_parts).strip()
        if len(title) >= 2:
            return title[:120]
        return ""

    def _split_brand_model(self, title: str) -> tuple[str, str]:
        parts = title.split(maxsplit=1)
        if not parts:
            return "", ""
        if len(parts) == 1:
            return parts[0], ""
        return parts[0], parts[1]

    def _normalize_yy(self, yy: int) -> int:
        return 2000 + yy if yy < 40 else 1900 + yy

    def _extract_year(self, text: str) -> int | None:
        m = re.search(r"\((\d{2}|\d{4})년형\)", text)
        if not m:
            m = re.search(r"\b(\d{2}|\d{4})년형\b", text)
        if m:
            value = m.group(1)
            if len(value) == 4:
                return int(value)
            return self._normalize_yy(int(value))

        m = re.search(r"\b(20\d{2}|19\d{2})\b", text)
        if m:
            return int(m.group(1))

        m = re.search(r"\b(\d{2})/\d{2}\s*식\b", text)
        if m:
            return self._normalize_yy(int(m.group(1)))

        return None

    def _extract_mileage(self, text: str) -> int | None:
        m = re.search(r"(\d{1,3}(?:,\d{3})+|\d+)\s*km", text, flags=re.I)
        if not m:
            return None
        return int(m.group(1).replace(",", ""))

    def _extract_price(self, text: str) -> int | None:
        m = re.search(r"(\d{1,3}(?:,\d{3})*|\d+)\s*만원", text)
        if not m:
            return None

        value = int(m.group(1).replace(",", ""))
        return value * 10000

    def _make_external_id(
        self,
        source_url: str,
        title: str,
        mileage: int | None,
        price: int | None,
    ) -> str:
        m = re.search(r"(?:vehicleid|carid|id)=(\d+)", source_url, flags=re.I)
        if m:
            return f"encar-{m.group(1)}"

        m = re.search(r"/(?:cars?/detail|car|ca)/(\d{5,})", source_url, flags=re.I)
        if m:
            return f"encar-{m.group(1)}"

        seed = f"{source_url}|{title}|{mileage or 0}|{price or 0}"
        digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:24]
        return f"encar-{digest}"
