set -eu
set -a
. ./.env
set +a
bin=.local/node_modules/@embedded-postgres/darwin-arm64/native/bin
if [ ! -f .local/db/PG_VERSION ]; then
 "$bin/initdb" -D .local/db -U postgres -A scram-sha-256 --pwfile=<(printf '%s\n' "$POSTGRES_PASSWORD") -E UTF8 --locale=C
fi
exec "$bin/postgres" -D .local/db -k "$PWD/.local" -h 127.0.0.1 -p 55439
