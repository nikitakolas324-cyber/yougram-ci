#!/usr/bin/env python3
"""Порт авто-прокси Astralyou на исходник клиента Telegram.

    python3 port.py <корень_репо>      применить (идемпотентно)
    python3 port.py <корень_репо> -c   только проверить якоря, ничего не писать

Падает с rc=1 и печатает контекст, если якорь не найден или найден не один раз:
это дешевле одного цикла CI. Все добавляемые файлы ASCII-only.
"""
import argparse
import hashlib
import os
import shutil
import sys

JAVA_DIR = os.path.join("com", "astralyou", "proxies")
SOURCES = ("AstralyouProxies.java", "AstralyouProxySeed.java")
SRC_ROOT = "java"

INIT_ANCHOR = "        ProxyRotationController.init();\n"
INIT_CALL = "        com.astralyou.proxies.AstralyouProxies.init();\n"

APP = "TMessagesProj/src/main/java/org/telegram/messenger/ApplicationLoader.java"
BUILD = "TMessagesProj/build.gradle"

KS_OLD = '            storeFile file("config/exteraGram.jks")\n'
KS_NEW = ('            storeFile file(localProperties.getProperty("SIGNING_KEY_PATH")'
          ' ?: "config/exteraGram.jks")\n')


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


class Port:
    def __init__(self, root, mod_dir, check):
        self.root = root
        self.mod = mod_dir
        self.check = check
        self.notes = []
        self.failed = False

    def fail(self, msg, ctx=""):
        self.failed = True
        print(f"  FAIL {msg}", file=sys.stderr)
        if ctx:
            print(f"       {ctx}", file=sys.stderr)

    def copy_java(self, name):
        src = os.path.join(self.mod, SRC_ROOT, *JAVA_DIR.split(os.sep), name)
        if not os.path.isfile(src):
            return self.fail(f"нет исходника {src}")
        data = open(src, "rb").read()
        if any(b > 0x7F for b in data):
            return self.fail(f"{name}: не-ASCII байты")
        dst = os.path.join(self.root, "TMessagesProj", "src", "main", "java",
                           *JAVA_DIR.split(os.sep), name)
        if os.path.isfile(dst) and sha256(dst) == sha256(src):
            return self.notes.append(f"{name:26} уже на месте")
        if self.check:
            return self.notes.append(f"{name:26} ок" if os.path.isfile(dst)
                                     else f"{name:26} будет добавлен")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        self.notes.append(f"{name:26} добавлен")

    def patch(self, rel, anchor, replacement, what, marker):
        path = os.path.join(self.root, *rel.split("/"))
        if not os.path.isfile(path):
            return self.fail(f"{what}: нет файла {rel}")
        text = read(path)
        if marker in text:
            return self.notes.append(f"{what:26} уже применён")
        n = text.count(anchor)
        if n != 1:
            return self.fail(f"{what}: якорь встречается {n} раз, нужно 1",
                             snippet(text, anchor))
        if self.check:
            return self.notes.append(f"{what:26} якорь жив")
        write(path, text.replace(anchor, replacement, 1))
        self.notes.append(f"{what:26} применён")


def snippet(text, needle, width=110):
    i = text.find(needle)
    if i < 0:
        return ""
    return repr(text[max(0, i - 40):i + width])


def revert(p):
    app = os.path.join(p.root, *APP.split("/"))
    if os.path.isfile(app):
        t = read(app)
        if INIT_CALL in t:
            write(app, t.replace(INIT_CALL, ""))
            print("  хук снят")
    build = os.path.join(p.root, *BUILD.split("/"))
    if os.path.isfile(build):
        t = read(build)
        if KS_NEW in t:
            write(build, t.replace(KS_NEW, KS_OLD))
            print("  keystore放回")
    d = os.path.join(p.root, "TMessagesProj", "src", "main", "java", *JAVA_DIR.split(os.sep))
    if os.path.isdir(d):
        shutil.rmtree(d)
        print("  java удалены")
    print("  откат готов")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("-c", "--check", action="store_true")
    ap.add_argument("-r", "--revert", action="store_true", help="снять порт")
    ap.add_argument("--mod", default=os.path.dirname(os.path.abspath(__file__)))
    a = ap.parse_args()
    p = Port(os.path.abspath(a.root), os.path.abspath(a.mod), a.check)
    if a.revert:
        print(f"откат {os.path.abspath(a.root)}")
        return revert(p)
    print(f"{'проверка' if a.check else 'порт'} {p.root}")
    for name in SOURCES:
        p.copy_java(name)
    p.patch(APP, INIT_ANCHOR, INIT_ANCHOR + INIT_CALL,
            "хук ApplicationLoader", INIT_CALL.strip())
    p.patch(BUILD, KS_OLD, KS_NEW, "путь keystore", "SIGNING_KEY_PATH")
    import brand, ui
    if not brand.apply(p.root, p.check) or not ui.apply(p.root, p.check):
        p.failed = True
    for n in p.notes:
        print("  " + n)
    if p.failed:
        sys.exit(1)
    print("  всё чисто" if a.check else "  готово")


if __name__ == "__main__":
    main()
