"""Web page fetcher and parser.

Fetch is httpx with a timeout, size cap, redirect cap and a descriptive
User-Agent. Each hop is SSRF-checked. Main content is extracted with
trafilatura; heading structure is preserved as `heading_path`.
"""

from __future__ import annotations

import logging
import time
from urllib.parse import urljoin, urlparse

import httpx
import trafilatura
from lxml import etree
from lxml import html as lxml_html

from app.core.config import get_settings
from app.db.models import SourceType
from app.ingestion.exceptions import ParseError, UnsafeURLError
from app.ingestion.schemas import ParsedBlock, ParsedDocument
from app.ingestion.ssrf import validate_url

logger = logging.getLogger(__name__)

_MAX_ATTEMPTS = 3
_RETRY_AFTER_CAP_SECONDS = 30.0
_BACKOFF_BASE_SECONDS = 0.5
_BACKOFF_CAP_SECONDS = 8.0
_BLOCK_TAGS = {"p", "li", "item", "pre", "blockquote", "quote", "td", "th", "cell"}
_SKIP_TAGS = {"script", "style", "nav", "footer", "noscript", "form"}


def parse_web(url: str, *, name: str | None = None) -> ParsedDocument:
    html = fetch_url(url)
    page_name = name or _name_from_url(url)
    return parse_html(html, name=page_name, source_uri=url)


def parse_html(html: str, *, name: str, source_uri: str | None) -> ParsedDocument:
    # HTML output keeps h1–h6, which we walk into heading_path. XML is a fallback
    # for pages where the HTML serializer drops structure.
    extracted_html = trafilatura.extract(
        html,
        output_format="html",
        include_comments=False,
        favor_recall=True,
        url=source_uri,
    )
    blocks: list[ParsedBlock] = []
    if extracted_html:
        blocks = _blocks_from_html(extracted_html, source_uri=source_uri)
    if not blocks:
        xml = trafilatura.extract(
            html,
            output_format="xml",
            include_comments=False,
            favor_recall=True,
            url=source_uri,
        )
        if xml:
            blocks = _blocks_from_xml(xml, source_uri=source_uri)
    if not blocks:
        blocks = _blocks_from_html(html, source_uri=source_uri)
    if not blocks:
        raise ParseError("Could not extract main content from the page")

    title = _title_from_html(html)
    return ParsedDocument(
        name=title or name,
        source_type=SourceType.WEB,
        blocks=blocks,
        page_count=None,
    )


def fetch_url(url: str) -> str:
    last_error: Exception | None = None
    for attempt in range(_MAX_ATTEMPTS):
        try:
            return _fetch_once(url)
        except _Retryable as exc:
            last_error = exc
            delay = _backoff(attempt, exc.retry_after)
            logger.warning(
                "url fetch retrying",
                extra={"url": url, "attempt": attempt + 1, "delay": delay, "error": str(exc)},
            )
            time.sleep(delay)
        except UnsafeURLError:
            raise
        except httpx.HTTPError as exc:
            raise ParseError(f"Failed to fetch URL: {exc}") from exc
    raise ParseError(f"Failed to fetch URL after retries: {last_error}")


class _Retryable(Exception):
    def __init__(self, message: str, retry_after: str | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def _fetch_once(url: str) -> str:
    settings = get_settings()
    headers = {
        "User-Agent": settings.fetch_user_agent,
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    }
    timeout = httpx.Timeout(settings.fetch_timeout_seconds)
    current = url
    with httpx.Client(timeout=timeout, follow_redirects=False, headers=headers) as client:
        for _ in range(settings.fetch_max_redirects + 1):
            validate_url(current)
            with client.stream("GET", current) as response:
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location:
                        raise ParseError("Redirect without a Location header")
                    current = urljoin(current, location)
                    continue
                if response.status_code == 429 or response.status_code >= 500:
                    raise _Retryable(
                        f"Upstream returned HTTP {response.status_code}",
                        retry_after=response.headers.get("retry-after"),
                    )
                if response.status_code >= 400:
                    raise ParseError(f"Upstream returned HTTP {response.status_code}")
                chunks: list[bytes] = []
                total = 0
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > settings.fetch_max_bytes:
                        raise ParseError("Remote document exceeds the size limit")
                    chunks.append(chunk)
                data = b"".join(chunks)
                encoding = response.encoding or "utf-8"
                return data.decode(encoding, errors="replace")
        raise ParseError("Too many redirects")


def _backoff(attempt: int, retry_after: str | None) -> float:
    if retry_after:
        try:
            return min(float(retry_after), _RETRY_AFTER_CAP_SECONDS)
        except ValueError:
            pass
    return min(_BACKOFF_BASE_SECONDS * (2**attempt), _BACKOFF_CAP_SECONDS)


def _name_from_url(url: str) -> str:
    parsed = urlparse(url)
    path = parsed.path.rstrip("/")
    leaf = path.rsplit("/", 1)[-1] if path else parsed.netloc
    return leaf or parsed.netloc or url


def _title_from_html(html: str) -> str | None:
    try:
        tree = lxml_html.fromstring(html)
    except Exception:
        return None
    titles = tree.xpath("//title/text()")
    if titles and str(titles[0]).strip():
        return str(titles[0]).strip()
    return None


def _blocks_from_xml(xml: str, *, source_uri: str | None) -> list[ParsedBlock]:
    try:
        root = etree.fromstring(xml.encode("utf-8"))
    except etree.XMLSyntaxError:
        return []
    return _walk_tree(root, source_uri=source_uri, heading_attr="rend")


def _blocks_from_html(html: str, *, source_uri: str | None) -> list[ParsedBlock]:
    try:
        tree = lxml_html.fromstring(html)
    except Exception:
        return []
    main = tree.xpath("//article") or tree.xpath("//main") or [tree]
    return _walk_tree(main[0], source_uri=source_uri, heading_attr=None)


def _walk_tree(
    root: etree._Element,
    *,
    source_uri: str | None,
    heading_attr: str | None,
) -> list[ParsedBlock]:
    blocks: list[ParsedBlock] = []
    heading_stack: list[tuple[int, str]] = []
    index_by_path: dict[tuple[str, ...], int] = {}

    def emit(text: str) -> None:
        cleaned = " ".join(text.split())
        if not cleaned:
            return
        path = [title for _, title in heading_stack]
        key = tuple(path)
        index = index_by_path.get(key, 0)
        index_by_path[key] = index + 1
        blocks.append(
            ParsedBlock(
                text=cleaned,
                page=None,
                paragraph_index=index,
                heading_path=path,
                source_uri=source_uri,
            )
        )

    def heading_level(elem: etree._Element) -> int | None:
        tag = _localname(elem)
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            return int(tag[1])
        if tag in {"head", "heading"}:
            rend = (elem.get(heading_attr) if heading_attr else None) or elem.get("rend") or ""
            if len(rend) >= 2 and rend[0] in {"h", "H"} and rend[1].isdigit():
                return int(rend[1])
            return 2
        return None

    def visit(elem: etree._Element) -> None:
        tag = _localname(elem)
        if tag in _SKIP_TAGS:
            return
        level = heading_level(elem)
        if level is not None:
            title = _element_text(elem)
            if title:
                heading_stack[:] = [(lvl, text) for lvl, text in heading_stack if lvl < level]
                heading_stack.append((level, title))
            return
        if tag in _BLOCK_TAGS:
            emit(_element_text(elem))
            return
        for child in elem:
            visit(child)

    visit(root)
    return blocks


def _localname(elem: etree._Element) -> str:
    return etree.QName(elem).localname.lower()


def _element_text(elem: etree._Element) -> str:
    return " ".join("".join(elem.itertext()).split())
