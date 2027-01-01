#!/usr/bin/env bash
# Load the app's onboarding events that generate.py wrote (in the api container, under /tmp/paylark/app) into
# demo-mongo's paylark_app database, then make the read-only login and the indexes.
# The JSON lines stream from one container to the other, so nothing is copied onto this machine.
# Usage, from askboard-server:  bash demo/paylark/load_mongo.sh [dir in the api container]
set -euo pipefail
export MSYS_NO_PATHCONV=1  # Git Bash on Windows would otherwise rewrite the container paths
SRC="${1:-/tmp/paylark}/app"
MONGO=(docker compose exec -T demo-mongo)
AUTH=(-u root -p demo-root --authenticationDatabase admin)  # the sample database's root login, local only

docker compose exec -T api cat "$SRC/onboarding_events.jsonl" \
  | "${MONGO[@]}" mongoimport --quiet "${AUTH[@]}" --db paylark_app --collection onboarding_events --drop
echo "mongo onboarding_events loaded"

# The reader's password is the sample one, for local development only.
"${MONGO[@]}" mongosh --quiet "${AUTH[@]}" --eval '
const d = db.getSiblingDB("paylark_app");
const reader = {pwd: "Sample-Read-2026", roles: [{role: "read", db: "paylark_app"}]};
if (d.getUser("paylark_reader")) d.updateUser("paylark_reader", reader);
else d.createUser({user: "paylark_reader", ...reader});
d.onboarding_events.createIndex({ts: 1});
d.onboarding_events.createIndex({event: 1});
d.onboarding_events.createIndex({journey_id: 1});
print("onboarding_events", d.onboarding_events.countDocuments());
'
