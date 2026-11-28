import json

from conftest import base


async def test_missing_headers_401(client, post_interaction):
    resp = await post_interaction(client, {"type": 1}, signed=False)
    assert resp.status_code == 401


async def test_bad_signature_401(client, post_interaction, signing_key):
    body = json.dumps({"type": 1}).encode()
    sig = signing_key.sign(b"other" + body).signature.hex()
    resp = await client.post(
        "/interactions",
        data=body,
        headers={"X-Signature-Ed25519": sig, "X-Signature-Timestamp": "1700000000"},
    )
    assert resp.status_code == 401


async def test_non_hex_signature_401(client):
    resp = await client.post(
        "/interactions",
        data=b"{}",
        headers={"X-Signature-Ed25519": "zzzz-not-hex", "X-Signature-Timestamp": "1"},
    )
    assert resp.status_code == 401


async def test_ping_returns_pong(client, post_interaction):
    resp = await post_interaction(client, {"type": 1})
    assert resp.status_code == 200
    assert await resp.get_json() == {"type": 1}


async def test_invalid_json_with_valid_signature_400(client, post_interaction):
    resp = await post_interaction(client, None, body=b"{not json")
    assert resp.status_code == 400


async def test_unsupported_type_400(client, post_interaction):
    resp = await post_interaction(client, base(99, {}))
    assert resp.status_code == 400
