from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from axora_api.errors import ApiError
from axora_api.identity.registration import RegistrationLimits


def test_registration_rate_limit_shared_per_address_and_window(monkeypatch):
    now = [120.0]
    monkeypatch.setattr("axora_api.identity.registration.monotonic", lambda: now[0])
    limits = RegistrationLimits()
    for i in range(5):
        with limits.admit(str(i), "same@example.com"):
            pass
    with pytest.raises(ApiError) as denied, limits.admit("another", "same@example.com"):
        pass
    assert denied.value.status == 429
    with limits.admit("another", "different@example.com"):
        pass
    now[0] += 60
    with limits.admit("another", "same@example.com"):
        pass


def test_registration_concurrent_kdf_admission():
    limits = RegistrationLimits()
    ready = [Event(), Event()]
    release = Event()

    def hold(i):
        with limits.admit(str(i)):
            ready[i].set()
            assert release.wait(5)

    with ThreadPoolExecutor(2) as executor:
        futures = [executor.submit(hold, i) for i in range(2)]
        try:
            assert all(e.wait(5) for e in ready)
            with pytest.raises(ApiError) as denied, limits.admit("third"):
                pass
            assert denied.value.status == 429
        finally:
            release.set()
        for future in futures:
            future.result()
    with limits.admit("third"):
        pass
