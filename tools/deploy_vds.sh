#!/usr/bin/env bash
# Деплой статического сайта Букифона на VDS (nginx + TLS через certbot).
# Использование:
#   VDS_HOST=user@host bash tools/deploy_vds.sh            # только сайт (rsync + reload)
#   VDS_HOST=user@host bash tools/deploy_vds.sh --nginx    # + установить/обновить vhost
#   VDS_HOST=user@host bash tools/deploy_vds.sh --tls bukifon.ru www.bukifon.ru bukifon.com www.bukifon.com
# Требуется: ssh-доступ (ключ), sudo на VDS, домены с A-записью на этот VDS.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${VDS_HOST:?задайте VDS_HOST=user@host}"
REMOTE_STAGE="bukifon-site"
SITE="docs"
FILES=(index.html en demo brand assets press virtual crowdfunding sitemap.xml robots.txt llms.txt)

case "${1:-}" in
  --nginx|--tls|"") ;;
  *) echo "неизвестный аргумент: $1"; exit 2;;
esac

echo "== upload"
ssh "$VDS_HOST" "mkdir -p ~/$REMOTE_STAGE"
for f in "${FILES[@]}"; do
  rsync -az --delete "$SITE/$f" "$VDS_HOST:$REMOTE_STAGE/$(dirname "$f")/" 2>/dev/null || rsync -az "$SITE/$f" "$VDS_HOST:$REMOTE_STAGE/"
done
# аккуратно: каталоги и файлы
rsync -az --delete "$SITE/en" "$SITE/demo" "$SITE/brand" "$SITE/assets" "$SITE/press" "$SITE/virtual" "$SITE/crowdfunding" "$VDS_HOST:$REMOTE_STAGE/"
rsync -az "$SITE/index.html" "$SITE/sitemap.xml" "$SITE/robots.txt" "$SITE/llms.txt" "$VDS_HOST:$REMOTE_STAGE/"

echo "== install"
if ssh "$VDS_HOST" "id -u | grep -qx 0"; then
  ssh "$VDS_HOST" "install -d -m 755 /var/www/bukifon && rsync -a --delete ~/$REMOTE_STAGE/ /var/www/bukifon/ && chown -R root:root /var/www/bukifon && chmod -R a+rX /var/www/bukifon"
elif ! ssh "$VDS_HOST" "sudo install -d -m 755 /var/www/bukifon && sudo rsync -a --delete ~/$REMOTE_STAGE/ /var/www/bukifon/ && sudo chown -R root:root /var/www/bukifon && sudo chmod -R a+rX /var/www/bukifon"; then
    echo "ОШИБКА install: на VDS нужен sudo без пароля, root-доступ или chown /var/www/bukifon на пользователя деплоя."
  echo "Файлы уже загружены в ~/$REMOTE_STAGE — выполните на VDS:"
  echo "  sudo rsync -a --delete ~/$REMOTE_STAGE/ /var/www/bukifon/ && sudo chmod -R a+rX /var/www/bukifon"
  echo "и повторите деплой (или: sudo chown -R \$USER:\$USER /var/www/bukifon)."
  exit 1
fi

if [ "${1:-}" = "--nginx" ] || [ "${1:-}" = "--tls" ]; then
  echo "== nginx vhost + site include"
  scp -q deploy/nginx/bukifon.conf "$VDS_HOST:/tmp/bukifon-nginx.conf"
  scp -q deploy/nginx/bukifon-site.inc "$VDS_HOST:/tmp/bukifon-site.inc"
  ssh "$VDS_HOST" "sudo cp /tmp/bukifon-nginx.conf /etc/nginx/sites-available/bukifon && sudo install -m 644 /tmp/bukifon-site.inc /etc/nginx/snippets/bukifon-site.inc && sudo ln -sf /etc/nginx/sites-available/bukifon /etc/nginx/sites-enabled/bukifon && sudo nginx -t && sudo systemctl reload nginx"
fi

if [ "${1:-}" = "--tls" ]; then
  shift
  DOMAINS=("$@")
  [ ${#DOMAINS[@]} -gt 0 ] || { echo "укажите домены для --tls"; exit 2; }
  args=(); for d in "${DOMAINS[@]}"; do args+=(-d "$d"); done
  echo "== certbot (${DOMAINS[*]})"
  ssh "$VDS_HOST" "sudo certbot --nginx ${args[*]} --non-interactive --agree-tos --redirect"
fi

echo "== check"
for u in "https://bukifon.ru/" "https://bukifon.ru/en/" "https://bukifon.ru/demo/"; do
  echo "$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 "$u") $u"
done
echo "готово"
