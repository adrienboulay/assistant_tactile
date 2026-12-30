from .base import InputBackend


def get_backend() -> InputBackend:
    from .pynput_backend import PynputBackend

    return PynputBackend()


__all__ = ["InputBackend", "get_backend"]
