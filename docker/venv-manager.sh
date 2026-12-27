#!/usr/bin/env bash
# DataX-Web executor 虚拟环境管理：在 DATAX_PY_VENV_HOME（默认 /data/venvs）中列出/创建/安装/删除 Python venv。
# 建议以 uid 10001 执行，保持与 Java 进程一致的文件属主：
#   docker exec -u 10001 datax-web-executor venv-manager list
set -euo pipefail

VENV_HOME="${DATAX_PY_VENV_HOME:-/data/venvs}"
WHEELHOUSE="${WHEELHOUSE_DIR:-/opt/wheelhouse}"
NAME_RE='^[A-Za-z0-9][A-Za-z0-9._-]*$'

usage() {
  cat <<'EOF'
用法: venv-manager <command> [args]
  list                                    列出可用 venv（名称/大小/python 路径）
  create <name>                           创建虚拟环境
  install <name> <requirements.txt> [--offline]
                                          安装依赖；--offline 仅使用 WHEELHOUSE 离线 wheel
  remove <name> --force                   删除虚拟环境（请先确认未被任务引用）
  wheelhouse                              显示离线 wheelhouse 路径与准备方式
EOF
}

check_name() {
  if [[ ! "$1" =~ $NAME_RE ]]; then
    echo "非法 venv 名称: $1（仅允许字母、数字、点、下划线、连字符，且以字母或数字开头）" >&2
    exit 2
  fi
}

case "${1:-help}" in
  list)
    mkdir -p "$VENV_HOME"
    found=0
    for d in "$VENV_HOME"/*; do
      [ -d "$d" ] || continue
      n="$(basename "$d")"
      [[ "$n" =~ $NAME_RE ]] || continue
      if [ -x "$d/bin/python" ]; then
        size="$(du -sh "$d" 2>/dev/null | cut -f1)"
        printf '%-24s %8s  %s\n' "$n" "$size" "$d/bin/python"
        found=1
      fi
    done
    [ "$found" = "1" ] || echo "(no venv in $VENV_HOME)"
    ;;
  create)
    check_name "${2:-}"
    mkdir -p "$VENV_HOME"
    python3 -m venv "$VENV_HOME/$2"
    echo "created: $VENV_HOME/$2/bin/python"
    ;;
  install)
    check_name "${2:-}"
    req="${3:-}"
    if [ -z "$req" ]; then
      echo "用法: venv-manager install <name> <requirements.txt> [--offline]" >&2
      exit 2
    fi
    [ -f "$req" ] || { echo "找不到依赖文件: $req" >&2; exit 1; }
    py="$VENV_HOME/$2/bin/python"
    [ -x "$py" ] || { echo "venv 不存在: $2（先执行 venv-manager create $2）" >&2; exit 1; }
    if [ "${4:-}" = "--offline" ]; then
      [ -d "$WHEELHOUSE" ] || { echo "wheelhouse 目录不存在: $WHEELHOUSE" >&2; exit 1; }
      "$py" -m pip install --no-index --find-links "$WHEELHOUSE" -r "$req"
    else
      if [ -n "${4:-}" ]; then
        echo "未知参数: $4（仅支持 --offline）" >&2
        exit 2
      fi
      "$py" -m pip install -r "$req"
    fi
    ;;
  remove)
    check_name "${2:-}"
    if [ "${3:-}" != "--force" ]; then
      echo "删除不会检查任务引用；请先在 UI/API（/api/venvs）确认未被占用，再追加 --force" >&2
      exit 2
    fi
    target="$VENV_HOME/$2"
    [ -d "$target" ] || { echo "venv 不存在: $target" >&2; exit 1; }
    rm -rf -- "$target"
    echo "removed: $target"
    ;;
  wheelhouse)
    echo "WHEELHOUSE_DIR=$WHEELHOUSE"
    echo "宿主机准备: pip download -r requirements.txt -d <wheelhouse-dir>"
    echo "在 compose 中取消 wheelhouse 只读挂载注释，或执行 docker cp <wheelhouse-dir> datax-web-executor:$WHEELHOUSE"
    ;;
  help|-h|--help)
    usage
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
