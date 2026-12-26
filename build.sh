#!/usr/bin/env bash
# One-shot build: frontend in web/ -> static resources -> Spring Boot admin jar.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATIC="$ROOT/datax-admin/src/main/resources/static"

echo "[1/4] Build frontend in web..."
cd "$ROOT/web"
npm ci || npm install
npm run build:prod
test -f "$ROOT/web/dist/index.html"

echo "[2/4] Clean and recreate static..."
rm -rf "$STATIC"
mkdir -p "$STATIC"

echo "[3/4] Copy web/dist into static..."
cp -R "$ROOT/web/dist/." "$STATIC/"

echo "[4/4] Maven package admin (skip tests)..."
echo "Note: stop any running admin process before packaging."
cd "$ROOT"
mvn -B -pl datax-admin -am package -DskipTests

echo "BUILD SUCCESS"
