python3 astralyou/port/port.py "$REPO"
python3 astralyou/port/port.py "$REPO" -c
sh astralyou/preflight.sh
if [ -f astralyou/keys/proxy-hmac.key ]; then
  python3 tools/gen_seed.py \
    --alive astralyou/keys/alive.json \
    --key astralyou/keys/proxy-hmac.key \
    --urls "${PROXY_LIST_URLS:-https://bcbrumbsivdosqbcbuex.supabase.co/storage/v1/object/public/astralyou-config/proxies.json,https://astralyougram.netlify.app/files/proxies.json}" \
    --out TMessagesProj/src/main/java/com/astralyou/proxies \
    --top 10
else
  echo "apply: ключ подписи не найден, беру seed из astralyou/port/java" >&2
fi

sh astralyou/preflight.sh
