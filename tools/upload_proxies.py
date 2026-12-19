#!/usr/bin/env python3
"""Публикует signed proxies.json в наши зеркала.

  python3 tools/upload_proxies.py [--out proxies.json] [--push]

Формат payload совпадает с проверкой в AstralyouProxies.parsePushed:
  v = "v1\\n" + issued + "\\n" + join(links, "\\n")
  sig = base64url(HMAC_SHA256(proxy-hmac.key, v))

Куда едет (если заданы ключи в окружении):
  SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY -> storage bucket astralyou-config/proxies.json
  NETLIFY_TOKEN + NETLIFY_SITE_ID          -> /files/proxies.json (нужен deploy hook или site id)
Без ключей файл только генерится и печатается путь - можно залить руками.
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def build_document(alive_path, key_path):
    rows = json.load(open(alive_path, encoding="utf-8"))
    rows.sort(key=lambda r: r.get("ping_ms") or 10 ** 9)
    links = [r["link"] for r in rows if r.get("link")]
    if not links:
        raise SystemExit("alive.json пуст - нечего публиковать")
    issued = int(time.time())
    payload = ("v1\n%d\n" % issued) + "\n".join(links)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from keyenv import key_text
    key = key_text(key_path).strip().encode()
    sig = base64.urlsafe_b64encode(
        hmac.new(key, payload.encode(), hashlib.sha256).digest()
    ).decode().rstrip("=")
    return {"v": 1, "issued": issued, "proxies": links, "sig": sig}


def put_supabase(doc):
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    if not (url and key):
        return "supabase: ключи не заданы, пропущено"
    req = urllib.request.Request(
        url.rstrip("/") + "/storage/v1/object/astralyou-config/proxies.json",
        data=json.dumps(doc).encode(),
        method="POST",
        headers={
            "Authorization": "Bearer " + key,
            "apikey": key,
            "Content-Type": "application/json",
            "x-upsert": "true",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return "supabase: http %s" % r.status


def put_netlify(doc, zip_path):
    hook = os.environ.get("NETLIFY_DEPLOY_HOOK")
    if not hook:
        return "netlify: NETLIFY_DEPLOY_HOOK не задан, пропущено"
    with open(zip_path, "rb") as f:
        body = f.read()
    req = urllib.request.Request(hook, data=body,
                                headers={"Content-Type": "application/zip"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        return "netlify: http %s" % r.status


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--alive", default=os.path.join(ROOT, "astralyou", "keys", "alive.json"))
    ap.add_argument("--key", default=os.path.join(ROOT, "astralyou", "keys", "proxy-hmac.key"))
    ap.add_argument("--out", default="proxies.json")
    ap.add_argument("--push", action="store_true")
    a = ap.parse_args()

    doc = build_document(a.alive, a.key)
    data = json.dumps(doc, ensure_ascii=False, indent=1)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(data + "\n")
    print("файл: %s (%d прокси, issued %d)" % (a.out, len(doc["proxies"]), doc["issued"]))
    if not a.push:
        print("--push не задан: публикацию пропускаю")
        return doc

    print(put_supabase(doc))
    # Netlify deploy hook ждёт zip-архив новых файлов
    import zipfile
    zp = a.out + ".zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("files/proxies.json", data)
    print(put_netlify(doc, zp))
    return doc


if __name__ == "__main__":
    main()
