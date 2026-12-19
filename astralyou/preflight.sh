#!/bin/sh
# Дешёвые проверки до gradle. падают наstructural ошибках, а не через 40 минут CI.
set -e
cd "$(dirname "$0")/.."
DIR=TMessagesProj/src/main/java/com/astralyou
[ -d "$DIR" ] || { echo "preflight: нет $DIR"; exit 1; }

# только наш пакет: javac без classpath ловит дубли методов, синтаксис и прочее
for f in $(find "$DIR" -name '*.java'); do
  python3 - "$f" <<'PY'
import sys
p = sys.argv[1]
src = open(p, "rb").read()
if any(b > 0x7F for b in src):
    print(f"preflight: не-ASCII в {p}"); sys.exit(1)
text = src.decode()
if text.count("{") != text.count("}"):
    print(f"preflight: разбалансированы скобки в {p}"); sys.exit(1)
import re
decls = re.findall(r"^\s*(?:public|private|protected)[\w <>,\[\]]*?\b(\w+)\s*\(([^)]*)\)", text, re.M)
# дубль = то же имя и тот же список типов (перегрузки легальны)
seen = {}
for name, args in decls:
    if name in ("if", "for", "while", "switch", "catch", "return"):
        continue
    types = ",".join(sorted(a.strip().split()[0] for a in args.split(",") if a.strip())) \
        if args.strip() else ""
    key = (name, types)
    seen[key] = seen.get(key, 0) + 1
dup = sorted(k for k, v in seen.items() if v > 1)
if dup:
    print(f"preflight: дубли методов {dup} в {p}"); sys.exit(1)
PY
done

# баланс скобок в пропатченных gradle-файлах: ловит лишние/пропущенные скобки
# (именно так упал первый CI-прогон: правка storeFile добавила лишнюю ")")
for g in TMessagesProj/build.gradle build.gradle settings.gradle; do
  [ -f "$g" ] || continue
  python3 - "$g" <<'PYG'
import sys
p = sys.argv[1]
t = open(p, encoding="utf-8").read()
for a, b in (("(", ")"), ("{", "}"), ("[", "]")):
    if t.count(a) != t.count(b):
        print("preflight: %s: дисбаланс %s%s (%d/%d)" % (p, a, b, t.count(a), t.count(b)))
        sys.exit(1)
print("  balance %s: ok" % p)
PYG
  [ $? -eq 0 ] || exit 1
done

# иконки: слои, размеры, безопасная зона адаптивной иконки
python3 tools/verify_icons.py || { echo "preflight: иконки не проходят проверку"; exit 1; }

if [ -x "$(command -v javac)" ]; then
  mkdir -p /tmp/preflight-jo
  for f in $(find "$DIR" -name '*.java'); do
    javac -proc:none -nowarn -d /tmp/preflight-jo "$f" 2>&1 | grep "error:" |
      grep -vE "cannot find symbol|does not exist|cannot access|is public, should be declared" &&
      { echo "preflight: javac нашёл ошибки в $f"; exit 1; } || true
  done
  echo "preflight: javac чисто"
else
  echo "preflight: javac недоступен, пропущено"
fi
echo "preflight: ок"
