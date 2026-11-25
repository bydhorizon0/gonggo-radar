"""Playwright 브라우저 수명주기 관리. 브라우저는 하나만 띄우고 소스마다 컨텍스트를 만든다."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import TracebackType
from typing import Self

from playwright.async_api import (
    APIRequestContext,
    Browser,
    BrowserContext,
    Playwright,
    Route,
    async_playwright,
)

from crawler.settings import CrawlerSettings

# 목록 파싱에 필요 없는 리소스는 받지 않는다.
_BLOCKED_RESOURCES = frozenset({"image", "media", "font"})


async def _block_heavy_resources(route: Route) -> None:
    if route.request.resource_type in _BLOCKED_RESOURCES:
        await route.abort()
    else:
        await route.continue_()


class BrowserPool:
    def __init__(self, settings: CrawlerSettings) -> None:
        self._settings = settings
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._request: APIRequestContext | None = None

    async def __aenter__(self) -> Self:
        self._pw = await async_playwright().start()
        try:
            self._browser = await self._pw.chromium.launch(
                headless=self._settings.crawl_headless,
                args=["--disable-dev-shm-usage"],
            )
            self._request = await self._pw.request.new_context(
                ignore_https_errors=True,
                extra_http_headers={"User-Agent": self._settings.user_agent},
                timeout=self._settings.crawl_nav_timeout_sec * 1000,
            )
        except BaseException:
            # 브라우저 기동이 실패해도 이미 띄운 Playwright 드라이버(node)는 정리한다.
            await self.__aexit__(None, None, None)
            raise
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        # 하나가 실패해도 나머지는 반드시 정리한다.
        try:
            if self._request:
                await self._request.dispose()
        finally:
            try:
                if self._browser:
                    await self._browser.close()
            finally:
                if self._pw:
                    await self._pw.stop()

    @property
    def request(self) -> APIRequestContext:
        assert self._request is not None, "BrowserPool을 async with로 열어야 합니다"
        return self._request

    @asynccontextmanager
    async def context(self) -> AsyncIterator[BrowserContext]:
        assert self._browser is not None, "BrowserPool을 async with로 열어야 합니다"
        ctx = await self._browser.new_context(
            ignore_https_errors=True,
            locale="ko-KR",
            timezone_id="Asia/Seoul",
            user_agent=self._settings.user_agent,
            viewport={"width": 1366, "height": 900},
        )
        try:
            ctx.set_default_navigation_timeout(self._settings.crawl_nav_timeout_sec * 1000)
            await ctx.route("**/*", _block_heavy_resources)
            yield ctx
        finally:
            await ctx.close()
