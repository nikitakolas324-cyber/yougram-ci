#!/usr/bin/env python3
"""Ребрендинг exteraGram -> Yougram.

Правим только то, что видит пользователь:
 - string-значения в res/values*/extera.xml (имя приложения, тексты про разработчиков,
   никнеймы @exteraOwner/@exteraPlugins),
 - литералы "exteraGram" в java/kt (папки сохранений, fallback имени, User-Agent,
   URL обновлений, заголовок AI-бэкенда).

НЕ трогаем: лицензионные шапки в начало файлов, путь пакета com.exteragram,
имена классов, ключи R.string.*, URL их API (сервер лицензии/бейджей).
"""
import glob
import os
import re

# (относительный путь, старое, новое, ожидаемое число вхождений)
LITERALS = [
    # имя приложения в UI и fallback
    ("TMessagesProj/src/main/java/com/exteragram/messenger/utils/text/LocaleUtils.java",
     'return "exteraGram";', 'return "Yougram";', 1),
    ("TMessagesProj/src/main/java/org/telegram/messenger/LocaleController.java",
     'value.replaceAll("Telegram", "exteraGram")',
     'value.replaceAll("Telegram", "Yougram")', 1),
    # ссылки обновления приложения
    ("TMessagesProj/src/main/java/org/telegram/messenger/BuildVars.java",
     '"https://github.com/exteraSquad/exteraGram/releases/latest"',
     '"https://astralyougram.netlify.app"', 1),
    ("TMessagesProj/src/main/java/org/telegram/messenger/BuildVars.java",
     '"https://t.me/exteraReleases"', '"https://t.me/astrayoumod"', 1),
    # User-Agent и имена Device, видимые внешним сервисам
    ("TMessagesProj/src/main/java/com/exteragram/messenger/player/lyrics/LyricsRepository.java",
     '"exteraGram/"', '"Yougram/"', 1),
    ("TMessagesProj/src/main/java/com/exteragram/messenger/player/motion/YandexCanvasRepository.java",
     '"exteraGram"', '"Yougram"', 1),
    ("TMessagesProj/src/main/java/com/exteragram/messenger/pillstack/custom/CustomPillFetcher.java",
     '"exteraGram/"', '"Yougram/"', 1),
    ("TMessagesProj/src/main/java/com/exteragram/messenger/ai/network/backend/RestBackend.java",
     '"exteraGram"', '"Yougram"', 1),
    # папки сохранений и имена файловых коллекций (видно в проводнике)
    ("TMessagesProj/src/main/java/org/telegram/messenger/SharedConfig.java",
     '"exteraGram', '"Yougram', -1),
    ("TMessagesProj/src/main/java/org/telegram/messenger/ImageLoader.java",
     '"exteraGram', '"Yougram', -1),
    ("TMessagesProj/src/main/java/org/telegram/messenger/AndroidUtilities.java",
     '"exteraGram', '"Yougram', -1),
    ("TMessagesProj/src/main/java/com/exteragram/messenger/ExteraConfig.kt",
     'StringPref("exteraGram")', 'StringPref("Yougram")', 1),
    ("TMessagesProj/src/main/java/org/telegram/ui/Components/ChatAttachAlertDocumentLayout.java",
     '"exteraGram"', '"Yougram"', -1),
    # имя APK
    ("TMessagesProj/build.gradle",
     'outputFileName.set("exteraGram-', 'outputFileName.set("Yougram-', 1),

    # applicationId: Yougram вместо чужого пакета; иконки-алиасы остаются в исходном пакете
    ("gradle.properties",
     'APP_PACKAGE=com.exteragram.messenger',
     'APP_PACKAGE=com.astralyou.yougram', 1),
    ("TMessagesProj/google-services.json",
     '"package_name": "com.exteragram.messenger"',
     '"package_name": "com.astralyou.yougram"', 3),
    ("TMessagesProj/gradle/extera-appicons.gradle",
     'componentPackage.set(APP_PACKAGE.toString())',
     'componentPackage.set("com.exteragram.messenger")', 1),
]

# правки внутри <string ...>...</string> в файлах локали
STRING_FIXES = [
    ("exteraGram", "Yougram"),
    ("@exteraOwner", "@astrayoumod"),
    ("@exteraPlugins", "@astrayoumod"),
]
STRING_LINE = re.compile(r'^(?P<pre>\s*<string[^>]*>)(?P<body>.*?)(?P<post></string>.*)$')


def patch_res_strings(root, check):
    total = 0
    files = sorted(glob.glob(os.path.join(
        root, "TMessagesProj/src/main/res/values*/extera.xml")))
    for path in files:
        lines = open(path, encoding="utf-8").read().split("\n")
        changed = 0
        for i, line in enumerate(lines):
            m = STRING_LINE.match(line)
            if not m or "extera" not in m.group("body"):
                continue
            body = m.group("body")
            for old, new in STRING_FIXES:
                body = body.replace(old, new)
            if body != m.group("body"):
                lines[i] = m.group("pre") + body + m.group("post")
                changed += 1
        if changed and not check:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(lines))
        total += changed
    return len(files), total


def patch_literals(root, check):
    notes, bad = [], []
    for rel, old, new, expect in LITERALS:
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            bad.append(f"{rel}: файл не найден")
            continue
        text = open(path, encoding="utf-8").read()
        n = text.count(old)
        if n == 0:
            if new in text:
                notes.append(f"{os.path.basename(rel)}: {old[:28]} уже заменено")
            else:
                bad.append(f"{rel}: не найдено `{old[:48]}`")
            continue
        if expect > 0 and n != expect:
            bad.append(f"{rel}: `{old[:40]}` встречается {n} раз, ожидалось {expect}")
            continue
        if not check:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace(old, new))
        notes.append(f"{os.path.basename(rel)}: {old[:30]} -> {new[:24]} ({n})")
    return notes, bad


def apply(root, check=False):
    nf, ns = patch_res_strings(root, check)
    notes, bad = patch_literals(root, check)
    print(f"  локали: {ns} строк в {nf} файлах")
    for n in notes:
        print("  " + n)
    for b in bad:
        print("  FAIL " + b)
    return not bad
