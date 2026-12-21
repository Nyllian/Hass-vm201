"""Structured VM201 client errors."""


class Vm201Error(Exception):
    """Base exception for VM201 communication."""


class Vm201AuthError(Vm201Error):
    """The VM201 rejected configured credentials."""


class Vm201ConnectionError(Vm201Error):
    """The VM201 is unavailable or returned an invalid response."""


class Vm201ParseError(Vm201Error):
    """A VM201 response did not match the expected device contract."""
