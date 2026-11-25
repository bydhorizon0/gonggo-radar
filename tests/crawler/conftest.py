import threading
from collections.abc import Iterator
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from crawler.store import Store
from scrap_core.db import init_db, make_engine

SITE_DIR = Path(__file__).parent / "fixtures" / "site"


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture(scope="session")
def site_url() -> Iterator[str]:
    """fixtures/site를 서빙하는 로컬 HTTP 서버."""
    handler = partial(_QuietHandler, directory=str(SITE_DIR))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture
def tmp_site(tmp_path) -> Iterator[tuple[str, Path]]:
    """테스트 중에 파일을 바꿀 수 있는 로컬 HTTP 서버. (기본 URL, 문서 루트)를 준다."""
    root = tmp_path / "site"
    root.mkdir()
    handler = partial(_QuietHandler, directory=str(root))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", root
    server.shutdown()


@pytest.fixture
async def store(tmp_path) -> Iterator[Store]:
    engine = make_engine(tmp_path / "test.db")
    await init_db(engine)
    yield Store(engine)
    await engine.dispose()
