#!/usr/bin/env bash
# One-shot build: frontend in web/ -> static resources -> Spring Boot jar.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATIC="$ROOT/datax-admin/src/main/resources/static"

echo "[1/4] Clean old static resources..."
rm -rf "$STATIC"
mkdir -p "$STATIC"

echo "[2/4] Build frontend in web..."
cd "$ROOT/web"
npm ci || npm install
npm run build:prod

echo "[3/4] Copy web/dist into static..."
cp -R "$ROOT/web/dist/." "$STATIC/"

echo "[4/4] Maven package (skip tests)..."
cd "$ROOT"
mvn -B clean package -DskipTests

echo "BUILD SUCCESS"
