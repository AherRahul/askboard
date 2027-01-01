#!/usr/bin/env bash
# Load the support tickets, app events and product reviews that generate.py wrote (in the api container, under
# /tmp/bluebird/engage) into demo-mongo's bluebird_engage database, then make the read-only login and indexes.
# The JSON lines stream from one container to the other, so nothing is copied onto this machine.
# Usage, from askboard-server:  bash demo/bluebird/load_mongo.sh [dir in the api container]
set -euo pipefail
export MSYS_NO_PATHCONV=1  # Git Bash on Windows would otherwise rewrite the container paths
SRC="${1:-/tmp/bluebird}/engage"
MONGO=(docker compose exec -T demo-mongo)
AUTH=(-u root -p demo-root --authenticationDatabase admin)  # the sample database's root login, local only

for name in support_tickets app_events product_reviews; do
  docker compose exec -T api cat "$SRC/$name.jsonl" \
    | "${MONGO[@]}" mongoimport --quiet "${AUTH[@]}" --db bluebird_engage --collection "$name" --drop
  echo "mongo $name loaded"
done

"${MONGO[@]}" mongosh --quiet "${AUTH[@]}" --eval '
const d = db.getSiblingDB("bluebird_engage");
const reader = {pwd: "Sample-Read-2026", roles: [{role: "read", db: "bluebird_engage"}]};
if (d.getUser("bluebird_reader")) d.updateUser("bluebird_reader", reader);
else d.createUser({user: "bluebird_reader", ...reader});
d.support_tickets.createIndex({created_at: 1}); d.support_tickets.createIndex({status: 1, priority: 1});
d.app_events.createIndex({ts: 1}); d.app_events.createIndex({event: 1});
d.product_reviews.createIndex({sku: 1});
for (const n of ["support_tickets", "app_events", "product_reviews"]) print(n, d[n].countDocuments());
'
