#!/bin/sh
set -eu
cp /tls/private.key /tmp/db.key
chown postgres /tmp/db.key
chmod 600 /tmp/db.key
printf 'local all all trust\nhostssl all all all scram-sha-256\n' > /tmp/pg_hba.conf
exec docker-entrypoint.sh postgres -c ssl=on -c ssl_cert_file=/tls/public.crt -c ssl_key_file=/tmp/db.key -c hba_file=/tmp/pg_hba.conf
