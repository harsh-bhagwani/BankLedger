"""Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()/encryptor() with update() and finalize()."""
from Crypto.Cipher import AES as _AES


class algorithms:
    class AES:
        def __init__(self, key: bytes):
            self.key = bytes(key)


class modes:
    class CBC:
        def __init__(self, iv: bytes):
            self.iv = bytes(iv)


class _Context:
    def __init__(self, fn):
        self._fn, self._rest = fn, b""

    def update(self, data: bytes) -> bytes:
        data = self._rest + bytes(data)
        cut = len(data) - len(data) % 16
        self._rest = data[cut:]
        return self._fn(data[:cut]) if cut else b""

    def finalize(self) -> bytes:
        if self._rest:
            raise ValueError("The length of the provided data is not a multiple of the block length.")
        return b""


class Cipher:
    def __init__(self, algorithm, mode, backend=None):
        self.algorithm, self.mode = algorithm, mode

    def _new(self):
        return _AES.new(self.algorithm.key, _AES.MODE_CBC, self.mode.iv)

    def decryptor(self):
        return _Context(self._new().decrypt)

    def encryptor(self):
        return _Context(self._new().encrypt)
