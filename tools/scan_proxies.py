#!/usr/bin/env python3
"""Скан публичных mtproto-каналов: парсит tg://proxy-ссылки и проверяет каждую
настоящим handshake'ом Telegram (help.getConfig без авторизации) через сам прокси.

Выход: JSON-массив {link, server, port, secret, tag, ping_ms}.
"""
import asyncio, json, re, html as _html, sys, time, urllib.parse
from telethon import TelegramClient
from telethon.network.connection.tcpmtproxy import ConnectionTcpMTProxyRandomizedIntermediate
from telethon.functions import help

# берём из astralyou/keys/telegram_api (приватный репозиторий) или из окружения;
# в публичное дерево ключи не попадают
def _api_creds():
    import os
    fid = os.environ.get("TG_API_ID", "").strip()
    fhash = os.environ.get("TG_API_HASH", "").strip()
    if fid and fhash:
        return int(fid), fhash
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "astralyou", "keys", "telegram_api")
    if not os.path.isfile(path):
        path = path + ".example"
    kv = {}
    for line in open(path, encoding="utf-8"):
        m = re.match(r"^\s*([A-Z_]+)\s*=\s*(.*)$", line)
        if m:
            kv[m.group(1)] = m.group(2).strip().strip('"')
    return int(kv["APP_ID"]), kv["APP_HASH"]


API_ID, API_HASH = _api_creds()
CHANNELS = ["ProxyMTProto", "mtp4tg"]
CONC = 12
TMO = 30


def fetch_channel(name):
    import urllib.request
    req = urllib.request.Request(f"https://t.me/s/{name}",
                                 headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")


def parse(html):
    out, seen = [], set()
    for m in re.findall(r"https://t\.me/proxy\?[^\s\"'<>]+", html):
        q = urllib.parse.parse_qs(_html.unescape(m).split("?", 1)[1])
        try:
            srv, port, sec = q["server"][-1], int(q["port"][-1]), q["secret"][-1].lower()
        except Exception:
            continue
        if not re.fullmatch(r"(?:ee|dd)?[0-9a-f]{32,}", sec):
            continue
        key = (srv.lower().rstrip("."), port, sec)
        if key in seen:
            continue
        seen.add(key)
        out.append(key)
    return out


async def check(srv, port, sec):
    t0 = time.time()
    cli = TelegramClient(":memory:", API_ID, API_HASH,
                         connection=ConnectionTcpMTProxyRandomizedIntermediate,
                         proxy=(srv, port, sec))
    try:
        await asyncio.wait_for(cli.connect(), timeout=TMO)
        r = await asyncio.wait_for(cli(help.GetConfigRequest()), timeout=TMO)
        if not getattr(r, "dc_options", None):
            return None
        return round((time.time() - t0) * 1000)
    except Exception:
        return None
    finally:
        try:
            await cli.disconnect()
        except Exception:
            pass


async def main():
    pages = []
    for ch in CHANNELS:
        try:
            pages.append(fetch_channel(ch))
        except Exception as e:
            print(f"[warn] канал {ch}: {type(e).__name__} {e}", file=sys.stderr)
    rows = []
    for h in pages:
        rows += parse(h)
    print(f"спаршено уникальных ссылок: {len(rows)}", file=sys.stderr)
    sem = asyncio.Semaphore(CONC)

    async def worker(row):
        async with sem:
            srv, port, sec = row
            ping = await check(srv, port, sec)
            return {"link": f"https://t.me/proxy?server={srv}&port={port}&secret={sec}",
                    "server": srv, "port": port, "secret": sec,
                    "tag": sec[:2], "ping_ms": ping}

    res = await asyncio.gather(*[worker(r) for r in rows])
    alive = sorted([r for r in res if r["ping_ms"]], key=lambda r: r["ping_ms"])
    print(f"живых (handshake + getConfig через прокси): {len(alive)}/{len(res)}", file=sys.stderr)
    json.dump(alive, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    asyncio.run(main())
