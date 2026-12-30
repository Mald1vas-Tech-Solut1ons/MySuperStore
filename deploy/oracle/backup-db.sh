#!/usr/bin/env bash
# Dump diário do Postgres (formato custom), validado e com retenção.
set -euo pipefail
umask 077

APP_DIR=/home/ubuntu/mysuperstore
BACKUP_DIR=$APP_DIR/shared/backups
# Opcional, uma linha só: BACKUP_UPLOAD_URL=<pre-authenticated request do bucket, terminado em /o/>
UPLOAD_ENV=$APP_DIR/shared/backup.env
KEEP_DAYS=${KEEP_DAYS:-7}

mkdir -p "$BACKUP_DIR"
out="$BACKUP_DIR/mysuperstore-$(date +%Y%m%d-%H%M%S).dump"

if [ -f "$APP_DIR/shared/pg.env" ]; then
  # Modo Micro: Postgres da VM do banco. Na própria VM do banco o pg.env define
  # PGHOST=mss-postgres e PGPORT=5432; sem eles, o túnel antigo 172.18.0.1:15432.
  pg_host=$(sed -n 's/^PGHOST=//p' "$APP_DIR/shared/pg.env" | tr -d '\r')
  pg_port=$(sed -n 's/^PGPORT=//p' "$APP_DIR/shared/pg.env" | tr -d '\r')
  PG=(sudo docker run --rm -i --network oracle_default --env-file "$APP_DIR/shared/pg.env" postgres:18-alpine)
  "${PG[@]}" pg_dump -h "${pg_host:-172.18.0.1}" -p "${pg_port:-15432}" -U mysuperstore -d mysuperstore -Fc > "$out.tmp"
  check() { "${PG[@]}" pg_restore --list; }
else
  cid=$(sudo docker compose -p mysuperstore ps -q postgres)
  [ -n "$cid" ] || { echo "Container postgres não encontrado" >&2; exit 1; }
  sudo docker exec "$cid" sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$out.tmp"
  check() { sudo docker exec -i "$cid" pg_restore --list; }
fi

if ! check < "$out.tmp" >/dev/null; then
  rm -f "$out.tmp"
  echo "Dump inválido, descartado" >&2
  exit 1
fi
mv "$out.tmp" "$out"

find "$BACKUP_DIR" -name 'mysuperstore-*.dump' -mtime +"$KEEP_DAYS" -delete
size=$(du -h "$out" | cut -f1)

# Cópia fora do servidor. O endereço é um segredo: vai pela entrada do curl, nunca na linha de comando.
where="só no servidor"
failed=0
upload_url=""
[ -f "$UPLOAD_ENV" ] && upload_url=$(sed -n 's/^BACKUP_UPLOAD_URL=//p' "$UPLOAD_ENV" | tr -d '\r"')
if [ -n "$upload_url" ]; then
  if printf 'url = "%s/%s"\n' "${upload_url%/}" "$(basename "$out")" |
      curl --config - --silent --fail --retry 3 --max-time 1800 --upload-file "$out" >/dev/null; then
    where="com cópia externa"
  else
    where="a cópia externa falhou"
    failed=1
    echo "Backup local OK, mas a cópia externa falhou" >&2
  fi
fi

# Sinal para a tela Saúde do sistema. Sem ele o backup continua valendo.
api=$(sudo docker ps -q --filter "name=^/?mysuperstore-api" | head -n1)
if [ -n "$api" ]; then
  sudo docker exec "$api" python manage.py mark_backup "$size, $where" >/dev/null ||
    echo "Backup feito, mas a tela de saúde não foi avisada" >&2
fi

echo "Backup OK: $out ($size, $where)"
exit "$failed"
