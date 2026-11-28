import asyncio
import json
import time

import pytest
from nacl.signing import SigningKey

from disunity import DisunityServer, Package, SubOption


# --------------------------------------------------------------------- payloads

def new_id() -> str:
    """Snowflake whose embedded timestamp is 'now'."""
    return str((int(time.time() * 1000) - 1420070400000) << 22)


def user_dict(uid="42", name="tester"):
    return {
        "id": uid,
        "username": name,
        "global_name": name.title(),
        "discriminator": "0",
        "avatar": None,
    }


def member_dict(uid="42", name="tester"):
    return {
        "user": user_dict(uid, name),
        "roles": [],
        "permissions": "8",
        "joined_at": "2020-01-01T00:00:00.000000+00:00",
        "deaf": False,
        "mute": False,
        "flags": 0,
    }


def base(type_, data):
    return {
        "id": new_id(),
        "token": "interaction-token",
        "type": type_,
        "application_id": "123",
        "channel_id": "555",
        "guild_id": "777",
        "locale": "en-US",
        "member": member_dict(),
        "data": data,
    }


def iso_ago(seconds: float) -> str:
    from datetime import datetime, timedelta, timezone

    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()


def command_payload(name, options=None):
    data = {"id": "1", "name": name, "type": 1}
    if options is not None:
        data["options"] = options
    return base(2, data)


def component_payload(custom_id, message_age=0.0, with_metadata=True, type_=3):
    message = {"id": "9", "timestamp": iso_ago(message_age)}
    if with_metadata:
        message["interaction_metadata"] = {"user": user_dict()}
    return base(type_, {"custom_id": custom_id, "component_type": 2}) | {"message": message}


def modal_payload(custom_id, components, with_message=False):
    payload = base(5, {"custom_id": custom_id, "components": components})
    if with_message:
        payload["message"] = {"id": "9", "timestamp": iso_ago(0)}
    return payload


def autocomplete_payload(name, options):
    return base(4, {"id": "1", "name": name, "type": 1, "options": options})


# --------------------------------------------------------------------- package

class SamplePackage(Package):
    def __init__(self):
        super().__init__()
        self.calls = []

    @Package.command("ping")
    async def ping(self, ctx):
        self.calls.append(("ping", ctx))
        return await ctx.callback("pong")

    @Package.command("opts")
    async def opts(self, ctx):
        self.calls.append(("opts", ctx))
        return await ctx.callback("ok")

    @Package.command("slow", requires_ack=True, requires_ephemeral=True)
    async def slow(self, ctx):
        self.calls.append(("slow", ctx))
        await ctx.followup("done")

    @Package.command("slowpub", requires_ack=True)
    async def slowpub(self, ctx):
        self.calls.append(("slowpub", ctx))
        await ctx.followup("done")

    @Package.command("boom")
    async def boom(self, ctx):
        self.calls.append(("boom", ctx))
        raise RuntimeError("boom")

    @Package.command("boomack", requires_ack=True)
    async def boomack(self, ctx):
        self.calls.append(("boomack", ctx))
        raise RuntimeError("boomack")

    @Package.sub("base", ["a", SubOption("b", True)])
    async def base_sub(self, ctx):
        self.calls.append(("base:" + ctx.sub_command, ctx))
        return await ctx.callback(ctx.sub_command)

    @Package.sub("base2", "x", group="g")
    async def g_x(self, ctx):
        self.calls.append(("g_x", ctx))
        return await ctx.callback("x")

    @Package.sub("base2", "y", group="g")
    async def g_y(self, ctx):
        self.calls.append(("g_y", ctx))
        return await ctx.callback("y")

    @Package.component("btn")
    async def btn(self, ctx):
        self.calls.append(("btn", ctx))
        return await ctx.callback("clicked", response_type=7)

    @Package.component("timed", timeout=60)
    async def timed(self, ctx):
        self.calls.append(("timed", ctx))
        return await ctx.callback("ran")

    @Package.component("timedack", requires_ack=True, timeout=60)
    async def timedack(self, ctx):
        self.calls.append(("timedack", ctx))

    @Package.component("ackc", requires_ack=True)
    async def ackc(self, ctx):
        self.calls.append(("ackc", ctx))

    @Package.component("ackeph", requires_ack=True, requires_ephemeral=True)
    async def ackeph(self, ctx):
        self.calls.append(("ackeph", ctx))

    @Package.component("modal")
    async def modal(self, ctx):
        self.calls.append(("modal", ctx))
        return await ctx.callback("modal ok")

    @Package.component("modalack", requires_ack=True)
    async def modalack(self, ctx):
        self.calls.append(("modalack", ctx))

    @Package.autocomplete("opts")
    async def opts_ac(self, ctx):
        self.calls.append(("ac:opts", ctx))
        return [{"name": str(i), "value": str(i)} for i in range(30)]

    @Package.autocomplete("none")
    async def none_ac(self, ctx):
        return None

    @Package.autocomplete("base")
    async def base_ac(self, ctx):
        self.calls.append(("ac:base", ctx))
        return [{"name": "n", "value": "v"}]


FAKE_MESSAGE = {"id": "1", "channel_id": "2", "content": "", "embeds": [], "components": []}


@pytest.fixture
def signing_key():
    return SigningKey.generate()


@pytest.fixture
def package():
    return SamplePackage()


@pytest.fixture
def app(signing_key, package, monkeypatch):
    server = DisunityServer(
        public_key=signing_key.verify_key.encode().hex(),
        client_secret="s",
        client_id="123",
        bot_token="tok",
    )
    server.register_package(package)
    server.http_calls = []

    async def fake_request(method, url, headers=None, payload=None, files=None):
        server.http_calls.append((method, url, payload, files))
        return dict(FAKE_MESSAGE)

    monkeypatch.setattr(server, "make_https_request", fake_request)
    return server


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def post_interaction(signing_key):
    async def post(client, payload, *, signed=True, body=None):
        raw = body if body is not None else json.dumps(payload).encode()
        timestamp = "1700000000"
        headers = {}
        if signed:
            sig = signing_key.sign(timestamp.encode() + raw).signature.hex()
            headers = {"X-Signature-Ed25519": sig, "X-Signature-Timestamp": timestamp}
        return await client.post("/interactions", data=raw, headers=headers)

    return post


@pytest.fixture
def drain(app):
    """Await every background task spawned by the server."""

    async def _drain():
        for _ in range(100):
            tasks = list(app._DisunityServer__background_tasks)
            if not tasks:
                return
            await asyncio.gather(*tasks, return_exceptions=True)
            await asyncio.sleep(0)

    return _drain


def names(package):
    return [c[0] for c in package.calls]
