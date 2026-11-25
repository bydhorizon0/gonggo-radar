"""목록 한 페이지를 가져와 RawItem 목록으로 돌려준다. 오류는 FetchError로 분류한다."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from urllib.parse import parse_qsl

from playwright.async_api import APIRequestContext, BrowserContext
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from crawler.engine.parser import RawItem, SelectorError, parse_html_list, parse_json_list
from crawler.sites.models import SiteConfig
from scrap_core.enums import ErrorType, FetchMode

log = logging.getLogger(__name__)


class FetchError(Exception):
    def __init__(self, error_type: ErrorType, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.error_type = error_type
        self.message = message
        self.status = status

    @property
    def retryable(self) -> bool:
        """일시적 오류만 재시도한다: 시간 초과, 네트워크, HTTP 429(과다 요청)·5xx(서버 오류)."""
        if self.error_type in (ErrorType.TIMEOUT, ErrorType.NETWORK):
            return True
        return self.status is not None and (self.status == 429 or self.status >= 500)


def http_error(status: int) -> FetchError:
    return FetchError(ErrorType.HTTP, f"HTTP {status}", status=status)


def classify_exception(exc: BaseException) -> FetchError:
    if isinstance(exc, FetchError):
        return exc
    if isinstance(exc, SelectorError):
        return FetchError(ErrorType.SELECTOR, str(exc))
    if isinstance(exc, PlaywrightTimeoutError | TimeoutError):
        return FetchError(ErrorType.TIMEOUT, _first_line(exc) or "시간 초과")
    if isinstance(exc, PlaywrightError):
        msg = _first_line(exc)
        if "net::ERR_" in msg or "ECONNRE" in msg or "ENOTFOUND" in msg:
            return FetchError(ErrorType.NETWORK, msg)
        return FetchError(ErrorType.UNKNOWN, msg)
    return FetchError(ErrorType.UNKNOWN, f"{type(exc).__name__}: {_first_line(exc)}")


def _first_line(exc: BaseException) -> str:
    text = str(exc).strip()
    return text.splitlines()[0][:500] if text else ""


async def with_retry[T](
    fn: Callable[[], Awaitable[T]], *, retries: int, base_delay: float = 1.0
) -> T:
    """일시적 오류(FetchError.retryable)만 지수 백오프로 재시도한다."""
    attempt = 0
    while True:
        try:
            return await fn()
        except Exception as exc:
            err = classify_exception(exc)
            if not err.retryable or attempt >= retries:
                raise err from exc
            attempt += 1
            delay = base_delay * 2 ** (attempt - 1)
            log.debug("재시도 %d/%d (%s) %.1fs 후", attempt, retries, err.message, delay)
            await asyncio.sleep(delay)


async def fetch_html_page(
    ctx: BrowserContext, cfg: SiteConfig, url: str, *, list_wait_sec: float
) -> list[RawItem]:
    page = await ctx.new_page()
    try:
        response = await page.goto(url, wait_until="domcontentloaded")
        if response is not None and response.status >= 400:
            raise http_error(response.status)
        try:
            # JS로 그려지는 목록을 기다린다. 없으면(빈 게시판/iframe) 그대로 진행한다.
            await page.locator(cfg.list_selector).first.wait_for(
                state="attached", timeout=list_wait_sec * 1000
            )
        except PlaywrightTimeoutError:
            pass
        except PlaywrightError as exc:
            raise FetchError(ErrorType.SELECTOR, _first_line(exc)) from exc
        if cfg.wait_sec:
            await asyncio.sleep(cfg.wait_sec)

        items = parse_html_list(await page.content(), cfg)
        if not items:
            # 목록이 iframe 안에 있는 사이트 대응
            for frame in page.frames[1:]:
                try:
                    frame_html = await frame.content()
                except PlaywrightError:
                    continue
                if items := parse_html_list(frame_html, cfg):
                    break
        return items
    finally:
        await page.close()


async def fetch_api_page(req: APIRequestContext, cfg: SiteConfig, url: str) -> list[RawItem]:
    if cfg.fetch_mode is FetchMode.API_POST:
        base, _, query = url.partition("?")
        form = dict(parse_qsl(query, keep_blank_values=True))
        response = await req.post(base, form=form)
    else:
        response = await req.get(url)
    if not response.ok:
        raise http_error(response.status)
    try:
        payload = await response.json()
    except Exception as exc:
        raise FetchError(ErrorType.PARSE, "JSON 응답이 아닙니다") from exc
    return parse_json_list(payload, cfg)
