from __future__ import annotations


class HelperBotError(Exception):
    pass


class GameAbortedError(HelperBotError):
    def __init__(self, code: str, message: str = "") -> None:
        if message:
            super().__init__(f"{code}: {message}")
        else:
            super().__init__(code)
        self.code = code
        self.message = message


class IllegalActionError(HelperBotError):
    pass


class EncoderUnknownCardError(HelperBotError):
    pass


class InvalidDeckError(HelperBotError):
    pass
