#!/bin/bash
# 从后端 Controller 源码重新生成 tests/fixtures/controller_endpoints.txt
# 仅提取 @RequestMapping/@GetMapping/@PostMapping/@PutMapping/@DeleteMapping 注解行。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ADMIN_JAVA="$ROOT/../datax-admin/src/main/java/com/wugui/datax/admin"
OUT="$ROOT/fixtures/controller_endpoints.txt"

{
  for dir in "$ADMIN_JAVA/controller" "$ADMIN_JAVA/ai/controller"; do
    [ -d "$dir" ] || continue
    grep -hE '^[[:space:]]*@(RequestMapping|GetMapping|PostMapping|PutMapping|DeleteMapping)' \
      "$dir"/*Controller.java || true
  done
} | tr -d '\r' > "$OUT"

echo "generated $OUT ($(wc -l < "$OUT") lines)"
