"""Intentional execution failure for checking the invalid-run exit status."""


def repair(_fixture):
    raise RuntimeError("intentional repair execution failure")
