package com.wugui.datatx.core.util;

import java.io.File;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * GLUE(Python) 脚本虚拟环境支持。
 * <p>
 * 脚本首行可声明 {@code # venv: <name>}（也支持 {@code #venv=<name>}），executor 将使用
 * {@code ${DATAX_PY_VENV_HOME:-/data/venvs}/<name>/bin/python} 执行该脚本；
 * 未声明时继续使用 PATH 中的 python（与 DataX 任务一致）。
 */
public final class PythonVenvUtil {

    public static final String VENV_HOME_ENV = "DATAX_PY_VENV_HOME";
    public static final String DEFAULT_VENV_HOME = "/data/venvs";

    private static final Pattern VENV_DIRECTIVE = Pattern.compile(
            "^\\s*#\\s*venv\\s*[:=]\\s*([A-Za-z0-9][A-Za-z0-9._-]*)\\s*$", Pattern.CASE_INSENSITIVE);

    private PythonVenvUtil() {
    }

    /**
     * 解析脚本首行的 venv 名称；无指令或格式不合法时返回 null。
     */
    public static String parseVenvName(String source) {
        if (source == null || source.isEmpty()) {
            return null;
        }
        String normalized = source;
        if (normalized.charAt(0) == '\uFEFF') {
            normalized = normalized.substring(1);
        }
        int lineEnd = normalized.indexOf('\n');
        String firstLine = lineEnd >= 0 ? normalized.substring(0, lineEnd) : normalized;
        if (firstLine.endsWith("\r")) {
            firstLine = firstLine.substring(0, firstLine.length() - 1);
        }
        Matcher matcher = VENV_DIRECTIVE.matcher(firstLine);
        return matcher.matches() ? matcher.group(1) : null;
    }

    /**
     * 解析 venv 对应的 python 可执行文件路径。
     */
    public static File resolvePython(String venvName) {
        String home = System.getenv(VENV_HOME_ENV);
        if (home == null || home.trim().isEmpty()) {
            home = DEFAULT_VENV_HOME;
        }
        return new File(new File(home.trim(), venvName), "bin/python");
    }
}
