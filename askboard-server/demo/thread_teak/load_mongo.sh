#!/usr/bin/env bash
# Load the app sessions, product reviews and push campaigns that generate.py wrote (in the api container, under
# /tmp/thread_teak/app) into demo-mongo's threadteak_app database, then make the read-only login and indexes.
# The JSON lines stream from one container to the other, so nothing is copied onto this machine. Each collection
# is dropped and loaded again, so a re-run gives the same database.
# Usage, from askboard-server:  bash demo/thread_teak/load_mongo.sh [dir in the api container]
set -euo pipefail
export MSYS_NO_PATHCONV=1  # Git Bash on Windows would otherwise rewrite the container paths
SRC="${1:-/tmp/thread_teak}/app"
MONGO=(docker compose exec -T demo-mongo)
AUTH=(-u root -p demo-root --authenticationDatabase admin)  # the sample database's root login, local only

for name in push_campaigns product_reviews app_sessions; do
  docker compose exec -T api cat "$SRC/$name.jsonl" \
    | "${MONGO[@]}" mongoimport --quiet "${AUTH[@]}" --db threadteak_app --collection "$name" --drop \
        --numInsertionWorkers 1 --batchSize 500
  echo "mongo $name loaded"
done

# The reader's password is the sample one (local development only).
"${MONGO[@]}" mongosh --quiet "${AUTH[@]}" --eval '
const d = db.getSiblingDB("threadteak_app");
const reader = {pwd: "Sample-Read-2026", roles: [{role: "read", db: "threadteak_app"}]};
if (d.getUser("threadteak_reader")) d.updateUser("threadteak_reader", reader);
else d.createUser({user: "threadteak_reader", ...reader});
d.app_sessions.createIndex({started_at: 1}); d.app_sessions.createIndex({platform: 1, app_version: 1});
d.product_reviews.createIndex({sku: 1}); d.product_reviews.createIndex({created_at: 1});
d.push_campaigns.createIndex({sent_at: 1});
for (const n of ["app_sessions", "product_reviews", "push_campaigns"]) print(n, d[n].countDocuments());
'
