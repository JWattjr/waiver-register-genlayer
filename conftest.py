"""Windows cleanup shim for gltest-direct's stdin-backed temporary message file."""
import os
import pytest


@pytest.fixture(autouse=True)
def defer_locked_stdin_unlinks(monkeypatch):
    if os.name != "nt":
        yield
        return

    original_unlink = os.unlink
    deferred = []

    def unlink_after_vm_cleanup(path, *args, **kwargs):
        try:
            return original_unlink(path, *args, **kwargs)
        except PermissionError:
            # gltest-direct has dup2'd this temp file onto fd 0. VMContext
            # restores the original stdin during fixture teardown; defer only
            # the locked deletion until then.
            deferred.append((path, args, kwargs))
            return None

    monkeypatch.setattr(os, "unlink", unlink_after_vm_cleanup)
    yield
    for path, args, kwargs in deferred:
        original_unlink(path, *args, **kwargs)
