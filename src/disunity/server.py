from __future__ import annotations

import asyncio
import importlib
import json
import logging
import mimetypes
import time
from typing import Any

import aiohttp
import quart
from nacl.exceptions import BadSignatureError
from nacl.signing import VerifyKey
from quart import abort, jsonify, request

from . import cache, errors, identifiers, utils
from .models.context import Context, split_sub_command

log = logging.getLogger(__name__)

API_BASE = "https://discord.com/api/v10/"
_DISCORD_API_PREFIXES = ("https://discord.com/api/", "https://discordapp.com/api/")

IT = utils.InteractionTypes
CB = utils.InteractionCallbackTypes
EPHEMERAL = int(utils.MessageFlags.EPHEMERAL)

TIMED_OUT_RESPONSE = {
    "type": CB.CHANNEL_MESSAGE_WITH_SOURCE,
    "data": {"content": "This component has timed out.", "flags": EPHEMERAL},
}


class DisunityServer(quart.Quart):
    """
    Disunity interactions web server

    Parameters
    ----------
    public_key: str
        The application's public key that can be found in the Discord developer portal
    client_secret: str
        The client secret which can be found in the Discord developer portal. It is used
        to generate the Bearer client credentials for HTTPS headers.
    client_id: int
        The id of the application. Used to generate Bearer client credentials for HTTPS headers.
    bot_token: Optional[str]
        The bot token tied to this application if applicable. Only pass in token if you expect
        to use any other part of the Discord API that is not interactions based.
    """

    #: How many times a request that got rate limited (HTTP 429) is retried.
    max_rate_limit_retries: int = 3
    #: Longest ``retry_after`` (seconds) that is waited out instead of raising.
    max_rate_limit_wait: float = 30.0
    #: Total timeout for a single outgoing HTTP request, in seconds.
    http_timeout: float = 60.0
    #: Sent (ephemeral) to the user when a handler raised and ``error_handler``
    #: swallowed the exception. ``None`` disables the message.
    error_message: str | None = "Something went wrong. Please try again later."

    def __init__(
        self,
        public_key: str,
        client_secret: str,
        client_id: int,
        bot_token: None | str = None,
    ):
        super().__init__(__name__)
        self.config["CLIENT_PUBLIC_KEY"] = public_key
        self.config["CLIENT_SECRET"] = client_secret
        self.config["CLIENT_ID"] = client_id
        self.config["BOT_TOKEN"] = bot_token
        self.config["CLIENT_CREDENTIALS_TOKEN"] = None
        self.config["CREDENTIALS_EXPIRE_IN"] = 0  # set on first use
        self.__cache: cache.ApplicationCache = cache.ApplicationCache()
        self.__packages: dict[str, Any] = {}
        self.__key = VerifyKey(bytes.fromhex(self.config["CLIENT_PUBLIC_KEY"]))
        self.__http: aiohttp.ClientSession | None = None
        self.__auth_lock: asyncio.Lock | None = None
        self.__background_tasks: set[asyncio.Task] = set()

        self.add_url_rule(
            "/interactions", "interactions", self.interactions, methods=["POST"]
        )
        self.after_serving(self.close_http_session)

    # ------------------------------------------------------------------ registry

    @property
    def cache(self) -> cache.ApplicationCache:
        return self.__cache

    def get_package(self, package_name):
        return self.__packages.get(package_name, None)

    def get_package_names(self) -> list[str]:
        return list(self.__packages.keys())

    def load_package(self, package_path):
        package = importlib.import_module(package_path)
        setup = getattr(package, "setup")
        setup(self)

    def register_package(self, package_class):
        self.__packages[package_class.__class__.__name__] = package_class
        for item in package_class.unpack():
            self.__cache.add_item(item)

    # ------------------------------------------------------------------ hooks

    def error_handler(self, exc: Exception):
        """
        Called with every exception raised by a handler or a global hook.

        It is always called from inside the ``except`` block, so
        ``traceback.format_exc()`` works. The default re-raises. Override it
        (or assign a function to it) to report errors instead.
        """
        raise exc

    async def global_check(self, context: Context) -> bool | dict:
        """Global check for all application commands, message components and modal submits.

        Args:
            context (Context): Application command context.

        Returns:
            bool | dict: The handler only runs if `True` is returned.
                An interaction response dict (e.g. ``await ctx.callback(...)``)
                is sent instead of running the handler. Anything else
                acknowledges components silently; for commands Discord will
                show "interaction failed".
        """
        return True

    async def global_before_interaction(self, context: Context):
        """Called before the execution of any application command, message components and modal submits.
        This is called after global check is handled.

        Args:
            context (Context): Application command or message component context.
        """

    async def global_after_interaction(self, context: Context):
        """Called after the execution of any application command, message components, and modal submits.

        Runs in the background, also when the handler raised.

        Args:
            context (Context): Application command or message component context.
        """

    # ------------------------------------------------------------------ HTTP

    async def _http_session(self) -> aiohttp.ClientSession:
        session = self.__http
        loop = asyncio.get_running_loop()
        if session is None or session.closed or getattr(session, "_loop", loop) is not loop:
            session = self.__http = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self.http_timeout)
            )
        return session

    async def close_http_session(self):
        """Close the shared HTTP session. Registered as an ``after_serving`` hook."""
        if self.__http is not None and not self.__http.closed:
            await self.__http.close()
        self.__http = None

    async def __generate_client_credentials(self):
        session = await self._http_session()
        async with session.post(
            API_BASE + "oauth2/token",
            data={
                "grant_type": "client_credentials",
                "scope": "applications.commands.update",
            },
            auth=aiohttp.BasicAuth(
                str(self.config["CLIENT_ID"]), str(self.config["CLIENT_SECRET"])
            ),
        ) as response:
            body = await response.read()
            data = _decode_body(body)
            if not 200 <= response.status < 300:
                raise errors.HTTPRequestError(response.status, data)

        self.config["CLIENT_CREDENTIALS_TOKEN"] = data["access_token"]
        self.config["CREDENTIALS_EXPIRE_IN"] = time.time() + data["expires_in"] / 2

    async def auth(self) -> dict:
        """Bearer client credentials headers, refreshed when they are about to expire."""
        if self.config["CREDENTIALS_EXPIRE_IN"] < time.time():
            if self.__auth_lock is None:
                self.__auth_lock = asyncio.Lock()
            async with self.__auth_lock:
                if self.config["CREDENTIALS_EXPIRE_IN"] < time.time():
                    await self.__generate_client_credentials()
        return {"Authorization": "Bearer " + self.config["CLIENT_CREDENTIALS_TOKEN"]}

    async def make_https_request(
        self,
        method: str,
        url: str,
        headers: None | dict = None,
        payload: None | dict | list = None,
        files: None | list[dict] = None,
    ):
        """
        Performs a HTTP request using the given parameters.

        Parameters
        ----------
        method: str
            The method to use. Can be either: GET, PUT, PATCH, DELETE, POST
        url: str
            The url to make the request to. If performing a request to discord, do not include
            'https://discord.com/api/v10', it will be automatically added.
        headers: Optional[dict]
            The headers to use for the request. If none are given and the request
            goes to the Discord API, the bot token (or the application's Bearer
            client credentials when there is no bot token) is used. Requests to
            other hosts get no authorization unless you pass it.
        payload: Optional[dict]
            The JSON payload to send. Only applicable for POST, PUT, and PATCH requests.
        files: Optional[list]
            A list of dictionaries with 'id', 'filename' and 'content'.

        Returns
        -------
        The decoded JSON body, or None for empty responses (e.g. 204 No Content).

        Raises
        ------
        errors.HTTPRequestError
            The response status was not 2xx (after retrying rate limits).
        errors.ResponseDecodeError
            A 2xx response had a body that is not valid JSON.
        """
        if not url.startswith(("https://", "http://")):
            url = API_BASE + url.lstrip("/")

        if headers is None:
            headers = await self._default_headers(url)

        session = await self._http_session()

        for attempt in range(self.max_rate_limit_retries + 1):
            async with session.request(
                method, url, headers=headers, **_request_body(payload, files)
            ) as response:
                status = response.status
                body = await response.read()
                retry_header = response.headers.get("Retry-After")

            data = _decode_body(body)

            if status == 429 and attempt < self.max_rate_limit_retries:
                wait = _retry_after(data, retry_header)
                if wait is not None and wait <= self.max_rate_limit_wait:
                    log.warning(
                        "Rate limited on %s %s, retrying in %.2fs", method, url, wait
                    )
                    await asyncio.sleep(wait)
                    continue

            if not 200 <= status < 300:
                raise errors.HTTPRequestError(status, data)

            if not body.strip():
                return None

            if isinstance(data, str):
                raise errors.ResponseDecodeError(status, data)

            return data

    async def _default_headers(self, url: str) -> dict:
        if not url.startswith(_DISCORD_API_PREFIXES):
            return {}
        if self.config["BOT_TOKEN"] is not None:
            return {"Authorization": "Bot " + self.config["BOT_TOKEN"]}
        return await self.auth()

    # ------------------------------------------------------------------ interactions

    async def verify(self, req) -> bytes:
        """Verify the Ed25519 signature of an interaction request and return its body."""
        signature = req.headers.get("X-Signature-Ed25519")
        timestamp = req.headers.get("X-Signature-Timestamp")
        body: bytes = await req.get_data(as_text=False)

        if not signature or not timestamp:
            abort(401, "Missing request signature")

        try:
            self.__key.verify(timestamp.encode() + body, bytes.fromhex(signature))
        except (BadSignatureError, ValueError):
            abort(401, "Invalid request signature")

        return body

    async def interactions(self):
        body = await self.verify(request)
        try:
            received = json.loads(body)
        except ValueError:
            abort(400, "Invalid JSON body")
        if not isinstance(received, dict):
            abort(400, "Invalid interaction payload")
        return jsonify(await self.dispatch(received))

    async def dispatch(self, received: dict) -> Any:
        """Route a verified interaction payload and return the response body."""
        interaction_type = received.get("type")

        if interaction_type == IT.PING:
            return {"type": CB.PONG}

        if interaction_type == IT.APPLICATION_COMMAND_AUTOCOMPLETE:
            return await self._dispatch_autocomplete(received)

        if interaction_type == IT.APPLICATION_COMMAND:
            handler = self._resolve_command(received.get("data") or {})
        elif interaction_type in (IT.MESSAGE_COMPONENT, IT.MODAL_SUBMIT):
            custom_id = str((received.get("data") or {}).get("custom_id", ""))
            name, _ = utils.parse_custom_id(custom_id)
            handler = self.__cache.components.get(name)
            if handler is None:
                raise errors.ComponentNotFound(name)
        else:
            abort(400, "Unsupported interaction type")

        ctx = Context(self, received)

        check = await self.global_check(ctx)
        if check != True:  # noqa: E712 - truthy non-bool values must not pass
            if isinstance(check, dict) and "type" in check:
                return check
            return self._silent_response(received)

        await self.global_before_interaction(ctx)

        if isinstance(handler, identifiers.Component) and handler.is_expired(ctx):
            ctx.acked = True
            self._spawn(self._after_interaction(ctx))
            return TIMED_OUT_RESPONSE

        if handler.ack:
            ctx.acked = True
            ctx.deferred_at = time.time()
            self._warn_if_late(ctx, "deferred response")
            self._spawn(self._run_deferred(handler, ctx))
            return self._deferred_response(received, handler.ephemeral)

        response, exc = await self._invoke(handler, ctx)
        self._warn_if_late(ctx, "response")
        self._spawn(self._after_interaction(ctx))
        if exc is not None:
            return self._error_response()
        if not isinstance(response, dict):
            log.warning(
                "Handler %r returned %r instead of an interaction response; "
                "return the result of ctx.callback()/ctx.modal_response() or use requires_ack=True",
                getattr(handler, "name", handler),
                type(response).__name__,
            )
        return response

    def _resolve_command(self, data: dict):
        name = data.get("name")
        command = self.__cache.commands.get(str(name))
        if command is None:
            raise errors.CommandNotFound(name)

        group, sub, _ = split_sub_command(data.get("options"))

        if isinstance(command, identifiers.CacheableSubCommand):
            handler = command.get(sub, group) if sub is not None else None
            if handler is None:
                full = " ".join(str(p) for p in (name, group, sub) if p is not None)
                raise errors.CommandNotFound(full)
            return handler

        if sub is not None:
            raise errors.InvalidMethodUse(
                "Commands with sub commands must be registered using the Package.sub decorator"
            )
        return command

    async def _dispatch_autocomplete(self, received: dict) -> dict:
        ctx = Context(self, received)
        autocomplete = self.__cache.autocompletes.get(str(ctx.command_name))
        if autocomplete is None:
            raise errors.AutocompleteNotFound(ctx.command_name)

        choices, _ = await self._invoke(autocomplete, ctx)
        if not isinstance(choices, list):
            choices = []
        return {
            "type": CB.APPLICATION_COMMAND_AUTOCOMPLETE_RESULT,
            "data": {"choices": choices[:25]},
        }

    #: Warn when the initial response is ready this many seconds after Discord
    #: created the interaction (Discord's hard limit is 3 seconds).
    late_response_warning: float = 2.5

    def _warn_if_late(self, ctx: Context, what: str):
        age = time.time() - ctx.created_at
        if age > self.late_response_warning:
            log.warning(
                "Initial %s for interaction %s (%s) is ready %.2fs after Discord created it; "
                "Discord drops interactions not answered within 3s. %s",
                what,
                ctx.id,
                ctx.command_name or ctx.custom_id,
                age,
                ctx.timing_summary(),
            )

    @staticmethod
    def _deferred_response(received: dict, ephemeral: bool) -> dict:
        interaction_type = received.get("type")
        if interaction_type == IT.MESSAGE_COMPONENT or (
            interaction_type == IT.MODAL_SUBMIT and received.get("message")
        ):
            # Acknowledge without a loading state; the handler edits the
            # message or sends followups. The flag is ignored by Discord here,
            # followups decide their own visibility.
            response: dict = {"type": CB.DEFERRED_UPDATE_MESSAGE}
        else:
            response = {"type": CB.DEFERRED_CHANNEL_MESSAGE_WITH_SOURCE}
        if ephemeral:
            response["data"] = {"flags": EPHEMERAL}
        return response

    @staticmethod
    def _silent_response(received: dict) -> dict:
        interaction_type = received.get("type")
        if interaction_type == IT.MESSAGE_COMPONENT or (
            interaction_type == IT.MODAL_SUBMIT and received.get("message")
        ):
            return {"type": CB.DEFERRED_UPDATE_MESSAGE}
        # Commands have no silent acknowledgement; Discord shows the
        # interaction as failed. Kept for compatibility.
        return {"type": CB.PONG}

    async def _invoke(self, handler, ctx: Context) -> tuple[Any, Exception | None]:
        """
        Run a handler. Returns ``(result, exception)``; ``exception`` is set when
        the handler raised and ``error_handler`` swallowed it (result is then
        None). If ``error_handler`` re-raises, so does this.
        """
        try:
            return await handler(ctx), None
        except Exception as exc:  # pylint: disable=broad-except
            self.error_handler(exc)
            return None, exc

    def _error_response(self) -> dict | None:
        if self.error_message is None:
            return None
        return {
            "type": CB.CHANNEL_MESSAGE_WITH_SOURCE,
            "data": {"content": self.error_message, "flags": EPHEMERAL},
        }

    async def _run_deferred(self, handler, ctx: Context):
        try:
            _, exc = await self._invoke(handler, ctx)
            if (
                exc is not None
                and self.error_message is not None
                and not _is_dead_token_error(exc)
            ):
                try:
                    await ctx.followup(self.error_message, ephemeral=True)
                except Exception:  # pylint: disable=broad-except
                    log.exception(
                        "Could not send the error message for interaction %s", ctx.id
                    )
        finally:
            await self._after_interaction(ctx)

    async def _after_interaction(self, ctx: Context):
        try:
            await self.global_after_interaction(ctx)
        except Exception as exc:  # pylint: disable=broad-except
            self.error_handler(exc)

    def _spawn(self, coro) -> asyncio.Task:
        """Run a coroutine in the background, keeping a reference so it isn't garbage collected."""
        task = asyncio.get_running_loop().create_task(coro)
        self.__background_tasks.add(task)
        task.add_done_callback(self._task_done)
        return task

    def _task_done(self, task: asyncio.Task):
        self.__background_tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            log.error("Unhandled exception in background interaction task", exc_info=task.exception())


def _is_dead_token_error(exc: Exception) -> bool:
    """True when the interaction token is unusable, so no followup can be sent."""
    from .models.message import ExpiredInteractionError

    if isinstance(exc, ExpiredInteractionError):
        return True
    return isinstance(exc, errors.HTTPRequestError) and exc.code in (10015, 50027)


def _request_body(payload, files) -> dict:
    """aiohttp keyword arguments for the body. Built per attempt: FormData can't be reused."""
    if files:
        data = aiohttp.FormData()
        if payload:
            data.add_field(
                "payload_json", json.dumps(payload), content_type="application/json"
            )
        for file in files:
            content_type, _ = mimetypes.guess_type(file["filename"])
            data.add_field(
                f"files[{file['id']}]",
                file["content"],
                filename=file["filename"],
                content_type=content_type or "application/octet-stream",
            )
        return {"data": data}
    return {"json": payload} if payload else {}


def _decode_body(body: bytes) -> Any:
    """JSON-decoded body, or the text when it isn't JSON (None when empty)."""
    if not body.strip():
        return None
    try:
        return json.loads(body)
    except ValueError:
        return body.decode("utf-8", errors="replace")


def _retry_after(data: Any, header: str | None) -> float | None:
    if isinstance(data, dict):
        try:
            return max(0.0, float(data["retry_after"]))
        except (KeyError, TypeError, ValueError):
            pass
    if header is not None:
        try:
            return max(0.0, float(header))
        except ValueError:
            pass
    return None
