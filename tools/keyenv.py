"""Ключ HMAC для seed/upload: сначала переменная PROXY_HMAC_KEY, потом файл."""
import os
import sys


def key_text(path=None):
    if path and os.path.isfile(path):
        return open(path).read()
    env = os.environ.get("PROXY_HMAC_KEY")
    if env:
        return env.strip() + "\n"
    sys.exit("нет ключа: ни файла (%s), ни PROXY_HMAC_KEY" % path)
