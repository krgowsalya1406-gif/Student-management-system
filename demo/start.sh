#!/bin/sh
# Start a throwaway local database, then the app. DEMO ONLY.
set -e
mkdir -p /run/mysqld /tmp/db
chown mysql:mysql /run/mysqld /tmp/db
mariadb-install-db --no-defaults --user=mysql --datadir=/tmp/db >/dev/null
mariadbd --no-defaults --user=mysql --datadir=/tmp/db --socket=/run/mysqld/mysqld.sock --bind-address=127.0.0.1 --port=3306 \
  --innodb-buffer-pool-size=32M --performance-schema=OFF --max-connections=20 --log-warnings=1 &
i=0
until mariadb-admin --no-defaults --socket=/run/mysqld/mysqld.sock ping >/dev/null 2>&1; do
  i=$((i+1)); [ "$i" -lt 60 ] || { echo "Database did not start"; exit 1; }; sleep 1
done
mariadb --no-defaults --socket=/run/mysqld/mysqld.sock -e "CREATE DATABASE sms CHARACTER SET utf8mb4;
  CREATE USER 'sms'@'127.0.0.1'; GRANT ALL ON sms.* TO 'sms'@'127.0.0.1';"
export MYSQL_HOST=127.0.0.1 MYSQL_USER=sms MYSQL_PASSWORD= MYSQL_DATABASE=sms APP_ENV=production
# sessions only need to last as long as this container
export SECRET_KEY="${SECRET_KEY:-$(python -c 'import secrets;print(secrets.token_hex(32))')}"
if [ -n "$DEMO_PASSWORD" ]; then export SEED_DEMO_DATA=true; else
  export SEED_DEMO_DATA=false; echo "Add DEMO_PASSWORD (8+ characters) in Render > Environment to load sample accounts."; fi
flask --app wsgi init-db
exec gunicorn wsgi:app --bind "0.0.0.0:${PORT:-10000}" --workers 1 --threads 4 --timeout 60
