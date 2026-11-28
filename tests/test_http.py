import json

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from disunity import errors


@pytest.fixture
async def serve(app):
    servers = []

    async def _serve(routes):
        web_app = web.Application()
        for method, path, handler in routes:
            web_app.router.add_route(method, path, handler)
        server = TestServer(web_app, host="127.0.0.1")
        await server.start_server()
        servers.append(server)
        return server

    yield _serve
    for s in servers:
        await s.close()
    await app.close_http_session()


@pytest.fixture
def real_request(app, monkeypatch):
    # the shared `app` fixture fakes make_https_request; use the real one
    monkeypatch.undo()
    return app.make_https_request


def url(server, path="/x"):
    return str(server.make_url(path))


async def test_json_200(serve, real_request):
    async def h(request):
        return web.json_response({"a": 1})

    s = await serve([("GET", "/x", h)])
    assert await real_request("GET", url(s)) == {"a": 1}


async def test_204_returns_none(serve, real_request):
    async def h(request):
        return web.Response(status=204)

    s = await serve([("DELETE", "/x", h)])
    assert await real_request("DELETE", url(s)) is None


async def test_404_json_error(serve, real_request):
    async def h(request):
        return web.json_response({"message": "Unknown Webhook", "code": 10015}, status=404)

    s = await serve([("GET", "/x", h)])
    with pytest.raises(errors.HTTPRequestError) as info:
        await real_request("GET", url(s))
    exc = info.value
    assert exc.status == 404
    assert exc.code == 10015
    assert "'code': 10015" in str(exc)


async def test_500_html_body(serve, real_request):
    async def h(request):
        return web.Response(status=500, text="<html>oops</html>", content_type="text/html")

    s = await serve([("GET", "/x", h)])
    with pytest.raises(errors.HTTPRequestError) as info:
        await real_request("GET", url(s))
    assert info.value.status == 500
    assert info.value.data == "<html>oops</html>"
    assert info.value.code is None


async def test_200_non_json_raises_decode_error(serve, real_request):
    async def h(request):
        return web.Response(text="not json at all")

    s = await serve([("GET", "/x", h)])
    with pytest.raises(errors.ResponseDecodeError) as info:
        await real_request("GET", url(s))
    assert info.value.data == "not json at all"
    assert info.value.status == 200


async def test_429_retried_once_then_success(serve, real_request):
    hits = []

    async def h(request):
        hits.append(1)
        if len(hits) == 1:
            return web.json_response({"retry_after": 0.01, "global": False}, status=429)
        return web.json_response({"ok": True})

    s = await serve([("GET", "/x", h)])
    assert await real_request("GET", url(s)) == {"ok": True}
    assert len(hits) == 2


async def test_429_long_retry_after_raises_without_sleeping(app, serve, real_request, monkeypatch):
    hits = []

    async def h(request):
        hits.append(1)
        return web.json_response({"retry_after": 9999, "global": False}, status=429)

    sleeps = []
    import asyncio

    real_sleep = asyncio.sleep

    async def spy(delay, *a, **k):
        sleeps.append(delay)
        return await real_sleep(0)

    monkeypatch.setattr("disunity.server.asyncio.sleep", spy)
    s = await serve([("GET", "/x", h)])
    assert 9999 > app.max_rate_limit_wait
    with pytest.raises(errors.HTTPRequestError) as info:
        await real_request("GET", url(s))
    assert info.value.status == 429
    assert len(hits) == 1
    assert sleeps == []


async def test_file_upload_multipart(serve, real_request):
    seen = {}

    async def h(request):
        reader = await request.multipart()
        async for part in reader:
            seen[part.name] = (part.filename, await part.read())
        return web.json_response({})

    s = await serve([("POST", "/x", h)])
    await real_request(
        "POST",
        url(s),
        payload={"content": "hi"},
        files=[{"id": 0, "filename": "a.txt", "content": b"data"}],
    )
    assert json.loads(seen["payload_json"][1]) == {"content": "hi"}
    assert seen["files[0]"] == ("a.txt", b"data")


async def test_json_payload_sent(serve, real_request):
    async def h(request):
        return web.json_response(await request.json())

    s = await serve([("POST", "/x", h)])
    assert await real_request("POST", url(s), payload={"k": "v"}) == {"k": "v"}


async def test_non_discord_url_default_headers_have_no_auth(serve, real_request):
    async def h(request):
        return web.json_response({"auth": request.headers.get("Authorization")})

    s = await serve([("GET", "/x", h)])
    assert await real_request("GET", url(s)) == {"auth": None}


async def test_default_headers_for_discord_url(app):
    assert await app._default_headers("https://discord.com/api/v10/users/@me") == {
        "Authorization": "Bot tok"
    }
    assert await app._default_headers("https://evil.example/api/") == {}


async def test_explicit_headers_are_sent(serve, real_request):
    async def h(request):
        return web.json_response({"auth": request.headers.get("Authorization")})

    s = await serve([("GET", "/x", h)])
    assert await real_request("GET", url(s), headers={"Authorization": "X"}) == {"auth": "X"}


async def test_relative_url_gets_discord_prefix(app, monkeypatch):
    monkeypatch.undo()
    captured = {}

    class FakeResp:
        status = 200
        headers = {}

        async def read(self):
            return b"{}"

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    class FakeSession:
        def request(self, method, u, **kw):
            captured["url"] = u
            captured["headers"] = kw["headers"]
            return FakeResp()

    async def fake_session():
        return FakeSession()

    monkeypatch.setattr(app, "_http_session", fake_session)
    await app.make_https_request("GET", "users/@me")
    assert captured["url"] == "https://discord.com/api/v10/users/@me"
    assert captured["headers"] == {"Authorization": "Bot tok"}
