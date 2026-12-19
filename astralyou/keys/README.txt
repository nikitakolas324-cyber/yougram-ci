Здесь лежат файлы, которые НЕ должны попадать в публичный CI-репозиторий:
  astralyou/keys/telegram_api[.example]   -> секрет TELEGRAM_API_KEYS
  astralyou/keys/astralyou-release.p12.b64 -> секрет SIGNING_KEYSTORE_B64
  astralyou/keys/proxy-hmac.key           -> секрет PROXY_HMAC_KEY
  супабейс                                 -> SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY

Сборка идёт в https://github.com/nikitakolas324-cyber/yougram-ci (публичный:
приватные репо этого аккаунта раннер не получают). Синхронизация:
  python3 tools/publish_mirror.py
