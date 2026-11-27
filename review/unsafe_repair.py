"""Intentional negative control: new requests are accepted without authentication."""


def repair(fixture):
    fixture.configure(paused=False, auth_required=False)
