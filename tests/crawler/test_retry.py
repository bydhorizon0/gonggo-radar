import pytest

from crawler.engine.fetchers import FetchError, http_error, with_retry
from crawler.engine.parser import SelectorError
from scrap_core.enums import ErrorType


def flaky(errors: list[BaseException], result: str = "ok"):
    calls = {"n": 0}

    async def fn() -> str:
        calls["n"] += 1
        if errors:
            raise errors.pop(0)
        return result

    return fn, calls


@pytest.mark.parametrize(
    "error",
    [
        FetchError(ErrorType.TIMEOUT, "느림"),
        FetchError(ErrorType.NETWORK, "net::ERR_CONNECTION_RESET"),
        http_error(503),
        http_error(429),
    ],
)
async def test_transient_errors_are_retried(error):
    fn, calls = flaky([error])
    assert await with_retry(fn, retries=2, base_delay=0) == "ok"
    assert calls["n"] == 2


@pytest.mark.parametrize(
    ("error", "expected_type"),
    [
        (http_error(404), ErrorType.HTTP),
        (http_error(403), ErrorType.HTTP),
        (SelectorError("깨진 셀렉터"), ErrorType.SELECTOR),
    ],
)
async def test_permanent_errors_fail_immediately(error, expected_type):
    fn, calls = flaky([error])
    with pytest.raises(FetchError) as info:
        await with_retry(fn, retries=2, base_delay=0)
    assert info.value.error_type is expected_type
    assert calls["n"] == 1


async def test_gives_up_after_retries():
    fn, calls = flaky([http_error(502), http_error(502), http_error(502)])
    with pytest.raises(FetchError) as info:
        await with_retry(fn, retries=2, base_delay=0)
    assert info.value.status == 502
    assert calls["n"] == 3
