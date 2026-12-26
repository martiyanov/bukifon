# Деплой сайта на VDS (bukifon.ru / bukifon.com)

Сайт собран из `docs/` (RU/EN) и задеплоен на VDS (тот же, что agonarena.ru) по HTTPS.
Веб-приложение и DAW-плагин — бэклог ([docs/86](86-backlog-webapp-plugin.md)).

## 1. Что задеплоено

| Что | Где |
|---|---|
| Сайт RU | `/` (index.html) |
| Сайт EN | `/en/` |
| Демо (RU/EN, `?lang=en`) | `/demo/` |
| Пресскит/ассеты | `/assets/`, `/press/` |
| `sitemap.xml`, `robots.txt`, `llms.txt` | корень |
| Временный HTTPS | `https://bukifon.37-46-18-40.sslip.io/` |

Файлы: `/var/www/bukifon` (root:root, read-only); nginx vhost — `deploy/nginx/bukifon.conf`.

## 1a. 26.12.2026: переезд на новый VDS

DNS `bukifon.ru`/`bukifon.com` указывает на новый VDS (не 37.46.18.40). Сайт там уже работает
(v0.57.0, `/var/www/bukifon`), но каталог принадлежит `root`, а `sudo` у `openclaw` требует пароль.
`tools/deploy_vds.sh` загружает файлы в `~/bukifon-site`, но install не проходит.

**26.12.2026, итог:** финский VDS `179.253.70.107` (vm2273036) — основной; старый `37.46.18.40` — NAT-форвардер (`chown` на старом не нужен). Деплой v0.62.0 сделан по root-SSH: `VDS_HOST=root@179.253.70.107 bash tools/deploy_vds.sh`; `deploy_vds.sh` теперь включает `virtual/` и `crowdfunding/` и работает под root. Бэкап прежнего сайта — `/root/backups/bukifon-pre-v062-2026-12-26.tgz`.

**Чтобы обновить сайт**, выполните на VDS один раз (дайте пользователю права на каталог):
`sudo chown -R openclaw:openclaw /var/www/bukifon`
либо вручную:
`sudo rsync -a --delete ~/bukifon-site/ /var/www/bukifon/ && sudo chmod -R a+rX /var/www/bukifon`
После этого деплой: `VDS_HOST=openclaw@<ip> bash tools/deploy_vds.sh`.

## 2. DNS (у регистратора)

| Тип | Имя | Значение |
|---|---|---|
| A | `@` (bukifon.ru) | **37.46.18.40** |
| A | `www` (bukifon.ru) | **37.46.18.40** |
| A | `@` (bukifon.com) | **37.46.18.40** |
| A | `www` (bukifon.com) | **37.46.18.40** |
| AAAA | — | **удалить старые** (были 2a03:…) |

Без A-записей TLS не выпустить; после DNS — `bash tools/deploy_vds.sh --tls bukifon.ru www.bukifon.ru bukifon.com www.bukifon.com`.

## 3. Деплой/обновление

```bash
export VDS_HOST=openclaw@<ip>       # не коммитить в репо
bash tools/deploy_vds.sh            # сайт (rsync + reload)
bash tools/deploy_vds.sh --nginx    # + vhost
bash tools/deploy_vds.sh --tls bukifon.ru www.bukifon.ru bukifon.com www.bukifon.com
```

Требования: ssh-ключ, sudo на VDS, rsync/certbot/nginx (уже есть).

## 4. TLS

- **авто-TLS watcher** `deploy/vds/bukifon-tls-wait.sh` (cron каждые 5 мин на VDS; исправлена инвертированная проверка A-записи): проверяет
  A/AAAA через DoH (dns.google), ждёт «чистый» DNS (A = 37.46.18.40, без старых AAAA), затем
  выпускает `.com` (и расширяет на www), позже `.ru`; логи `/var/log/bukifon-tls.log`;
- **bukifon.com уже с HTTPS** (certbot, `www` → 301 `https://bukifon.com`); отдельные vhost'ы `bukifon.…sslip.io` (TLS), `bukifon.com`/`www` (TLS есть),
  `bukifon.ru`/`www` (TLS после делегации NS); общие локации — `deploy/nginx/bukifon-site.inc`;
- certbot --nginx, авто-renew (systemd timer); HSTS можно включить после стабилизации DNS;
- временный сертификат — `bukifon.37-46-18-40.sslip.io` (sslip.io), чтобы сайт был доступен до DNS.

## 5. Проверки

```bash
curl -sI https://bukifon.ru/ | head
curl -s -o /dev/null -w '%{http_code}\n' https://bukifon.ru/demo/?lang=en
curl -s https://bukifon.ru/robots.txt
```

Ожидаемо: 200, HTTPS, `/demo/` 200, RU/EN, sitemap/robots на месте.

## 6. Безопасность/эксплуатация

- никаких секретов/ключей в репозитории; `VDS_HOST` — только в окружении;
- сайт статический (root:root read-only), отдача nginx, gzip, кэш статики;
- бэкап: `rsync` сайта и `/etc/nginx/sites-available/bukifon` (в приватный бэкап);
- UFW: 22/80/443; fail2ban — по возможности;
- канонические URL/OG обновляются после стабилизации доменов.

## 7. Откат

```bash
# на VDS
sudo rsync -a /var/backups/bukifon/last/ /var/www/bukifon/
sudo systemctl reload nginx
```

## 8. Бэкапы (VDS)

- `/usr/local/bin/bukifon-backup.sh` + cron **03:30** ежедневно: tar.gz `/var/backups/bukifon/bukifon-YYYYMMDD.tar.gz`
  (сайт + nginx-конфиг), retention 7; лог `/var/log/bukifon-backup.log`.
- Восстановление: `sudo tar -xzf /var/backups/bukifon/bukifon-YYYYMMDD.tar.gz -C /tmp && sudo rsync -a /tmp/site-YYYYMMDD/ /var/www/bukifon/ && sudo systemctl reload nginx`.
- Проверка: `sudo /usr/local/bin/bukifon-backup.sh` → строка `backup ok`.


## 26.12.2026 — bukifon.com = EN, bukifon.ru = RU

- `.com/` → 301 `https://bukifon.com/en/`; `.com/en/*` отдаётся с `.com`; `.com/virtual/` и `.com/crowdfunding/` →
  `/en/...`; `.ru/en/*` → 301 `https://bukifon.com/en/*`; `www` → без www.
- RU/EN-переключатели на страницах — кросс-доменные (`bukifon.com/en/…` ↔ `bukifon.ru/…`); canonical/hreflang/og:url,
  `sitemap.xml` — под пары доменов. Демо: `.com` → EN по умолчанию, `.ru` → RU (`?lang=` работает).
- nginx: `/etc/nginx/sites-available/bukifon` (live) + `deploy/nginx/bukifon.conf` (репо). Проверено:
  `.com/` 301 → `.com/en/`, `.ru/en/` 301 → `.com/en/`, `.com/en/` 200, `.com/assets/site.css` 200; agonarena/lumafon/
  martiyanov/diagnorium — 200. Бэкапы: `/etc/nginx/sites-available/bukifon.bak-*`.
