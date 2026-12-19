#!/usr/bin/env python3
"""Страж seed-списка перед сборкой.

Проверяет, что в astralyou/keys/alive.json есть живые прокси и что зашитый
AstralyouProxySeed.java не пустой. Падает с NonZero, если CI собирался бы
с пустым или битым списком.

    python3 tools/check_seed.py
"""
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALIVE = os.path.join(ROOT, "astralyou", "keys", "alive.json")
SEED = os.path.join(ROOT, "TMessagesProj", "src", "main", "java",
                    "com", "astralyou", "proxies", "AstralyouProxySeed.java")
MAX_AGE_DAYS = 21


def fail(msg):
    print("check_seed: " + msg)
    sys.exit(1)


def main():
    if not os.path.isfile(ALIVE):
        fail("нет %s" % ALIVE)
    rows = json.load(open(ALIVE, encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        fail("alive.json пуст")
    bad = [r for r in rows if not r.get("link") or not r.get("secret")]
    if bad:
        fail("alive.json: %d записей без link/secret" % len(bad))
    age_days = (time.time() - os.path.getmtime(ALIVE)) / 86400.0
    if age_days > MAX_AGE_DAYS:
        fail("alive.json протух: %.0f дн. (> %d)" % (age_days, MAX_AGE_DAYS))
    if not os.path.isfile(SEED):
        fail("нет %s - не запущен gen_seed.py?" % SEED)
    text = open(SEED, encoding="utf-8").read()
    body = re.search(r"LINKS = new String\[\]\{(.*?)\}", text, re.S)
    if not body or "t.me/proxy" not in body.group(1):
        fail("AstralyouProxySeed.LINKS пуст")
    n = len(re.findall(r"https://t\.me/proxy\?", body.group(1)))
    print("check_seed: ok (%d проверенных, seed %d, возраст %.1f дн.)"
          % (len(rows), n, age_days))


if __name__ == "__main__":
    main()
