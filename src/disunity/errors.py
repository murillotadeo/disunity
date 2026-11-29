class DisunityError(Exception):
    """Base class for every exception raised by disunity."""


class InvalidMethodUse(DisunityError):
    def __init__(self, reason):
        super().__init__(reason)


class ComponentsV2Error(DisunityError, ValueError):
    """Invalid Components V2 layout or an invalid mix of V2 and legacy message fields."""


class CommandNotFound(DisunityError):
    def __init__(self, command):
        super().__init__(f"Command with name {command} could not be found")


class ComponentNotFound(DisunityError):
    def __init__(self, component):
        super().__init__(f"No listener for components with name {component} exists")


class AutocompleteNotFound(DisunityError):
    def __init__(self, command_name):
        super().__init__(
            f"No listener for autocomplete for command {command_name} exists"
        )


class HTTPRequestError(DisunityError):
    """
    A request made with ``DisunityServer.make_https_request`` failed.

    Attributes
    ----------
    status: int
        HTTP status code of the response.
    data: dict | str | None
        Decoded JSON body of the response, or the raw text when it was not JSON.
    code: int | None
        Discord JSON error code (e.g. 10015 Unknown Webhook) when present.
    """

    def __init__(self, status_code, error_message):
        self.status: int = status_code
        self.data = error_message
        self.code: int | None = (
            error_message.get("code") if isinstance(error_message, dict) else None
        )
        # The message format is relied upon by callers that match on str(exc),
        # e.g. "'code': 10015" - keep it stable.
        super().__init__(
            f"HTTP request returned with status {status_code}: {error_message}"
        )


class ResponseDecodeError(HTTPRequestError):
    """A successful response had a body that could not be decoded as JSON."""

    def __init__(self, status_code, body_text):
        DisunityError.__init__(
            self, f"HTTP request returned with status {status_code}: body is not valid JSON"
        )
        self.status = status_code
        self.data = body_text
        self.code = None
