#!/bin/bash
# WSL 测试后端启动器：只连接本机 127.0.0.1 测试库，须与 run_tests.py 在同一次 WSL 会话内执行。
set -euo pipefail

JAR="${DATAX_ADMIN_JAR:-/root/tests/datax-admin.jar}"
JAVA_BIN="${JAVA_BIN:-/opt/jdk11/bin/java}"
DATA_PATH="${TEST_DATA_PATH:-/root/tests/data}"
SERVER_PORT="${TEST_SERVER_PORT:-8080}"
TEST_DB="${TEST_DB:-datax_web_test}"
TEST_DB_USER="${TEST_DB_USER:-datax_test}"
TEST_DB_PASSWORD="${TEST_DB_PASSWORD:-DataXTest_2026_WslOnly}"
ACCESS_TOKEN="${DATAX_JOB_ACCESS_TOKEN:-wsl-local-test-secret}"

export DB_HOST=127.0.0.1
export DB_PORT=3306
export DB_DATABASE="$TEST_DB"
export DB_USERNAME="$TEST_DB_USER"
export DB_PASSWORD="$TEST_DB_PASSWORD"

mkdir -p "$DATA_PATH"
exec "$JAVA_BIN" -jar "$JAR" \
  --server.port="$SERVER_PORT" \
  --data.path="$DATA_PATH" \
  --mail.username=test@local \
  --mail.password=test \
  --datax.job.accessToken="$ACCESS_TOKEN" \
  --spring.datasource.url="jdbc:mysql://127.0.0.1:3306/${TEST_DB}?serverTimezone=Asia/Shanghai&useSSL=false&allowPublicKeyRetrieval=true&useUnicode=true&characterEncoding=UTF-8"
