#!/usr/bin/env bash
# Load the product usage that generate.py wrote (in the api container, under /tmp/quillstack/product) into
# demo-mongo's quillstack_product database, then make the read-only login and indexes. The JSON lines stream from
# one container to the other, so nothing is copied onto this machine. Only Quillstack's database is touched.
# Usage, from askboard-server:  bash demo/quillstack/load_mongo.sh [dir in the api container]
set -euo pipefail
export MSYS_NO_PATHCONV=1  # Git Bash on Windows would otherwise rewrite the container paths
SRC="${1:-/tmp/quillstack}/product"
MONGO=(docker compose exec -T demo-mongo)
AUTH=(-u root -p demo-root --authenticationDatabase admin)  # the sample database's root login, local only

for name in usage_monthly usage_daily feature_events; do
  docker compose exec -T api cat "$SRC/$name.jsonl" \
    | "${MONGO[@]}" mongoimport --quiet "${AUTH[@]}" --db quillstack_product --collection "$name" --drop
  echo "mongo $name loaded"
done

# The reader's password is the sample one, for local development only.
"${MONGO[@]}" mongosh --quiet "${AUTH[@]}" --eval '
const d = db.getSiblingDB("quillstack_product");
const reader = {pwd: "Sample-Read-2026", roles: [{role: "read", db: "quillstack_product"}]};
if (d.getUser("quillstack_reader")) d.updateUser("quillstack_reader", reader);
else d.createUser({user: "quillstack_reader", ...reader});
d.usage_monthly.createIndex({month: 1}); d.usage_monthly.createIndex({"account.id": 1});
d.usage_daily.createIndex({date: 1});
d.feature_events.createIndex({ts: 1}); d.feature_events.createIndex({feature: 1});
for (const n of ["usage_monthly", "usage_daily", "feature_events"]) print(n, d[n].countDocuments());
'
