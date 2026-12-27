package com.wugui.datatx.core.util;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Stream;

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
    private static final Pattern VENV_NAME_PATTERN = Pattern.compile("^[A-Za-z0-9][A-Za-z0-9._-]*$");

    private PythonVenvUtil() {
    }

    /**
     * 虚拟环境根目录，由 DATAX_PY_VENV_HOME 指定，默认 /data/venvs。
     */
    public static File getVenvHome() {
        String home = System.getenv(VENV_HOME_ENV);
        if (home == null || home.trim().isEmpty()) {
            home = DEFAULT_VENV_HOME;
        }
        return new File(home.trim());
    }

    /**
     * 校验 venv 名称，防止路径穿越（仅允许字母、数字、点、下划线、连字符）。
     */
    public static boolean isValidVenvName(String name) {
        return name != null && VENV_NAME_PATTERN.matcher(name).matches();
    }

    /**
     * 列出 venv 根目录下包含 bin/python 的可用环境名称（按字母序）。
     */
    public static List<String> listVenvNames() {
        List<String> names = new ArrayList<>();
        File[] dirs = getVenvHome().listFiles(File::isDirectory);
        if (dirs == null) {
            return names;
        }
        for (File dir : dirs) {
            // admin 镜像不含 Python3，bin/python 在 admin 侧是悬空符号链接，故不跟随链接判断
            if (isValidVenvName(dir.getName())
                    && Files.exists(new File(dir, "bin/python").toPath(), LinkOption.NOFOLLOW_LINKS)) {
                names.add(dir.getName());
            }
        }
        Collections.sort(names);
        return names;
    }

    /**
     * 统计目录字节数（不跟随符号链接，避免循环引用）。
     */
    public static long directorySize(File dir) {
        if (dir == null || !dir.isDirectory()) {
            return 0L;
        }
        long size = 0L;
        try (Stream<Path> paths = Files.walk(dir.toPath())) {
            size = paths.filter(Files::isRegularFile)
                    .mapToLong(p -> {
                        try {
                            return Files.size(p);
                        } catch (IOException e) {
                            return 0L;
                        }
                    }).sum();
        } catch (IOException e) {
            return 0L;
        }
        return size;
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
        return new File(new File(getVenvHome(), venvName), "bin/python");
    }
}
