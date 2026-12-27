#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DataX-Web 容器化部署验收测试（在 WSL/Linux 宿主机运行，依赖 docker CLI）。

覆盖：
  CT-01 两个镜像关键组件（web 仅含 admin；executor 含 JDK11 / Python3 / DataX / executor jar）
  CT-02 两个镜像内 apt 国内源配置 & 未携带构建期代理
  CT-03 三个容器健康状态
  CT-04 前端页面与静态资源可访问
  CT-05 AI API 鉴权：无 Token 401，引导 Token 签发正式 Token
  CT-06 AI API 业务：health / schema
  CT-07 执行器注册（/ai/v1/executors 与 job_registry）
  CT-08 前端 JWT 链路（不带 AI Token 登录、/api/job/pageList 正常）
  CT-09 权限隔离：仅 AI Token 不能访问后台 /api/job/pageList
  CT-10 数据库初始化（核心表与 admin 种子用户）
  CT-11 容器内 DataX 同步任务端到端（创建 → 触发 → 执行 → 目标表数据一致）
  CT-13 Python 脚本任务：venv 安装第三方包并按首行 # venv: 选择独立解释器
  CT-14 venv 管理：列出 venv 与任务引用、拒绝删除使用中 venv、清理未使用 venv 与 venv-manager CLI
  CT-12 容器重建后数据持久化、执行器重新注册
  CT-13 Python 脚本任务：创建 venv，按首行 # venv: 选择独立解释器（可选经代理 pip 安装并 import 第三方包）

用法：
  ENV_FILE=/opt/datax-web-deploy/.env python3 docker/smoke_test.py [--report /path/report.md]
环境变量（可选）：
  ENV_FILE   部署 .env 路径，默认 /opt/datax-web-deploy/.env
  ADMIN_URL  宿主机映射的 admin 地址，默认 http://127.0.0.1:28456
  SMOKE_PIP_PROXY  可选；CT-13 中 venv 执行 pip install 时临时使用的 HTTP(S) 代理（不写入镜像/容器环境）
"""
import argparse
import ctypes
import ctypes.util
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE = os.environ.get("ENV_FILE", "/opt/datax-web-deploy/.env")
ADMIN_URL = os.environ.get("ADMIN_URL", "http://127.0.0.1:28456").rstrip("/")
DEFAULT_WEB_IMAGE = "datax-web:3.0.0"
DEFAULT_EXECUTOR_IMAGE = "datax-executor:3.0.0"
C_MYSQL = "datax-web-mysql"
C_ADMIN = "datax-web-admin"
C_EXEC = "datax-web-executor"
JOB_DESC = "docker-smoke-mysql-sync"

RESULTS = []


def load_env(path):
    env = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


ENV = load_env(ENV_FILE)
MYSQL_ROOT_PASSWORD = ENV["MYSQL_ROOT_PASSWORD"]
AI_ADMIN_TOKEN = ENV.get("AI_ADMIN_TOKEN", "")
WEB_IMAGE = ENV.get("DATAX_WEB_IMAGE", DEFAULT_WEB_IMAGE)
EXECUTOR_IMAGE = ENV.get("DATAX_EXECUTOR_IMAGE", DEFAULT_EXECUTOR_IMAGE)
PIP_PROXY = os.environ.get("SMOKE_PIP_PROXY", "").strip()


def record(cid, title, ok, detail=""):
    RESULTS.append((cid, title, ok, detail))
    print("[%s] %-5s %s  %s" % ("PASS" if ok else "FAIL", cid, title, detail), flush=True)


def check(cid, title):
    def deco(fn):
        try:
            detail = fn() or ""
            record(cid, title, True, detail)
            return True
        except Exception as e:
            record(cid, title, False, "%s: %s" % (type(e).__name__, e))
            return False
    return deco


def run(cmd, timeout=120, env=None):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


def must(rc_out, msg=""):
    rc, out, err = rc_out
    if rc != 0:
        raise RuntimeError("%s rc=%d out=%s err=%s" % (msg, rc, out[-400:], err[-400:]))
    return out


def compose(*args, timeout=180):
    cmd = ["docker", "compose", "--env-file", ENV_FILE, "-f", os.path.join(REPO, "docker", "docker-compose.yml")] + list(args)
    return run(cmd, timeout=timeout)


def http(method, path, body=None, headers=None, timeout=15):
    url = ADMIN_URL + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            status = resp.status
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        status = e.code
    try:
        parsed = json.loads(raw)
    except Exception:
        parsed = raw
    return status, parsed


def mysql(sql, db="datax_web", timeout=60):
    cmd = ["docker", "exec", "-e", "MYSQL_PWD=" + MYSQL_ROOT_PASSWORD, C_MYSQL,
           "mysql", "-uroot", "-N", "-B", "--default-character-set=utf8mb4", "-e", sql, db]
    return must(run(cmd, timeout=timeout), "mysql")


def container_health(name):
    rc, out, err = run(["docker", "inspect", "-f", "{{.State.Health.Status}}", name], timeout=20)
    return out if rc == 0 else ("missing:" + err[-80:])


def wait_healthy(timeout=180):
    deadline = time.time() + timeout
    last = {}
    while time.time() < deadline:
        last = {c: container_health(c) for c in (C_MYSQL, C_ADMIN, C_EXEC)}
        if all(v == "healthy" for v in last.values()):
            return last
        time.sleep(3)
    raise RuntimeError("容器未全部 healthy: %s" % last)


def bcrypt_hash(password):
    lib = ctypes.CDLL(ctypes.util.find_library("crypt") or "libcrypt.so.1")
    lib.crypt.restype = ctypes.c_char_p
    lib.crypt.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    alphabet = "./ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    salt = "$2a$10$" + "".join(secrets.choice(alphabet) for _ in range(22))
    out = lib.crypt(password.encode("utf-8"), salt.encode("ascii"))
    if not out or not out.startswith(b"$2a$"):
        raise RuntimeError("libcrypt 不支持 bcrypt")
    return out.decode("ascii")


def ensure_admin_password():
    """优先使用项目默认口令 123456；不可用时重置为运行时随机口令并仅告知调用方。"""
    for pwd in ("123456",):
        code, body = http("POST", "/api/auth/login",
                          {"username": "admin", "password": pwd, "rememberMe": 0})
        if code == 200 and isinstance(body, dict) and body.get("code") == 200:
            return pwd, False
    pwd = "Adm" + secrets.token_urlsafe(15)
    h = bcrypt_hash(pwd).replace("'", "''")
    mysql("UPDATE job_user SET password='%s' WHERE username='admin'" % h)
    os.makedirs(os.path.dirname(ENV_FILE), exist_ok=True)
    with open(os.path.join(os.path.dirname(ENV_FILE), "admin_password.txt"), "w", encoding="utf-8") as f:
        f.write(pwd + "\n")
    os.chmod(os.path.join(os.path.dirname(ENV_FILE), "admin_password.txt"), 0o600)
    return pwd, True


def admin_login(pwd):
    code, body = http("POST", "/api/auth/login", {"username": "admin", "password": pwd, "rememberMe": 0})
    if code != 200 or not isinstance(body, dict):
        raise RuntimeError("login failed http=%s body=%s" % (code, str(body)[:200]))
    data = (body.get("content") or {}).get("data")
    if not isinstance(data, str) or not data.startswith("Bearer "):
        raise RuntimeError("login response has no JWT: %s" % str(body)[:200])
    return data


def ai_token():
    code, body = http("POST", "/ai/v1/tokens",
                      {"name": "docker-smoke", "scopes": "read,job:write,job:execute,token:manage"},
                      headers={"X-API-Token": AI_ADMIN_TOKEN})
    if code != 200 or not isinstance(body, dict) or body.get("code") != 200:
        raise RuntimeError("bootstrap token failed http=%s body=%s" % (code, str(body)[:300]))
    token = (body.get("data") or {}).get("token")
    if not token:
        raise RuntimeError("no token in response: %s" % str(body)[:200])
    return token


def datax_job_json():
    jdbc = "jdbc:mysql://datax-mysql:3306/datax_web?useSSL=false&useUnicode=true&characterEncoding=UTF-8"
    job = {
        "job": {
            "setting": {"speed": {"channel": 1}},
            "content": [{
                "reader": {
                    "name": "mysqlreader",
                    "parameter": {
                        "username": ENV["DB_USERNAME"],
                        "password": ENV["DB_PASSWORD"],
                        "connection": [{"querySql": ["SELECT id, name, note FROM sync_src"], "jdbcUrl": [jdbc]}],
                    },
                },
                "writer": {
                    "name": "mysqlwriter",
                    "parameter": {
                        "username": ENV["DB_USERNAME"],
                        "password": ENV["DB_PASSWORD"],
                        "writeMode": "replace",
                        "column": ["id", "name", "note"],
                        "connection": [{"table": ["sync_dst"], "jdbcUrl": jdbc}],
                    },
                },
            }],
        }
    }
    return json.dumps(job, ensure_ascii=False)


def job_add_body():
    return {
        "jobGroup": 1,
        "jobCron": "0 0 0 * * ?",
        "jobDesc": JOB_DESC,
        "jobJson": datax_job_json(),
        "glueType": "BEAN",
        "executorHandler": "executorJobHandler",
        "executorRouteStrategy": "FIRST",
        "executorBlockStrategy": "SERIAL_EXECUTION",
        "executorParam": "",
        "executorFailRetryCount": 0,
        "executorTimeout": 0,
        "childJobId": "",
        "alarmEmail": "",
        "glueSource": "",
        "glueRemark": "",
        "replaceParam": "",
        "replaceParamType": "TIMESTAMP",
        "jvmParam": "",
        "partitionInfo": "",
        "incrementType": 0,
        "projectId": 1,
        "userId": 1,
    }


def wait_executor_online(max_wait=60):
    """等待 datax-executor 注册到 job_registry，并由 admin 同步到 job_group.address_list。"""
    deadline = time.time() + max_wait
    reg = ""
    addr = ""
    while time.time() < deadline:
        reg = mysql("SELECT registry_value FROM job_registry WHERE registry_group='EXECUTOR' "
                    "AND registry_key='datax-executor' ORDER BY id DESC LIMIT 1").strip()
        addr = mysql("SELECT IFNULL(address_list,'') FROM job_group WHERE app_name='datax-executor' LIMIT 1").strip()
        if reg and addr:
            return reg, addr
        time.sleep(3)
    raise RuntimeError("executor 未完成注册/地址同步: registry=%r address_list=%r" % (reg, addr))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default="")
    args = ap.parse_args()

    print("== DataX-Web 容器化部署验收 ==", flush=True)
    print("ENV_FILE=%s ADMIN_URL=%s" % (ENV_FILE, ADMIN_URL), flush=True)

    # ---------- 启动 / 等待 ----------
    compose("up", "-d", timeout=240)
    wait_healthy(180)

    # ---------- CT-01 / CT-02 镜像 ----------
    @check("CT-01", "镜像拆分组件：web 仅含 admin；executor 含 Python3/venv + executor jar，DataX 外置挂载且只读")
    def ct01():
        rc, out, err = run(["docker", "run", "--rm", "--entrypoint", "sh", WEB_IMAGE, "-c",
                            "java -version 2>&1 | head -1; "
                            "test -f /app/datax-admin.jar && test ! -e /app/datax-executor.jar && "
                            "test ! -e /opt/datax && ! command -v python3 >/dev/null && echo web-ok"])
        must((rc, out, err), "docker run web inspect")
        web_lines = out.splitlines()
        assert any("11." in ln for ln in web_lines), web_lines
        assert any("web-ok" in ln for ln in web_lines), web_lines

        rc, out, err = run(["docker", "run", "--rm", "--entrypoint", "sh", EXECUTOR_IMAGE, "-c",
                            "java -version 2>&1 | head -1; python --version 2>&1; "
                            "python3 -c 'import venv, ensurepip' && echo venv-ok; "
                            "ls /app/datax-executor.jar >/dev/null && test ! -e /app/datax-admin.jar && "
                            "test ! -e /opt/datax/bin/datax.py && test ! -e /opt/datax/plugin && echo executor-ok"])
        must((rc, out, err), "docker run executor inspect")
        ex_lines = out.splitlines()
        assert any("11." in ln for ln in ex_lines), ex_lines
        assert any(ln.startswith("Python 3") for ln in ex_lines), ex_lines
        assert any("venv-ok" in ln for ln in ex_lines), ex_lines
        assert any("executor-ok" in ln for ln in ex_lines), ex_lines

        rc, out, err = run(["docker", "exec", C_EXEC, "sh", "-c",
                            "test -f /opt/datax/bin/datax.py && "
                            "test -d /opt/datax/plugin/reader/mysqlreader && "
                            "test -d /opt/datax/plugin/writer/mysqlwriter && echo datax-mounted; "
                            "touch /opt/datax/plugin/.ro-test 2>/dev/null && echo ro-bad || echo ro-ok"])
        must((rc, out, err), "exec datax mount inspect")
        assert "datax-mounted" in out and "ro-ok" in out, out
        return "web: JRE11 + admin only | executor: JRE11 + Python3(venv) + executor，DataX 只读外置挂载"

    @check("CT-02", "两个镜像内 apt 源配置为阿里云且未残留构建代理")
    def ct02():
        for img in (WEB_IMAGE, EXECUTOR_IMAGE):
            rc, out, err = run(["docker", "run", "--rm", "--entrypoint", "sh", img, "-c",
                                "grep -hE '^(URIs:|deb )' /etc/apt/sources.list /etc/apt/sources.list.d/* 2>/dev/null | head -4; "
                                "echo '---env---'; env | grep -i proxy || echo no-proxy-env"])
            must((rc, out, err), "docker run sources " + img)
            assert "mirrors.aliyun.com" in out, (img, out)
            assert "no-proxy-env" in out, img + " 镜像环境残留代理变量: " + out
            envs = must(run(["docker", "image", "inspect", img, "--format", "{{json .Config.Env}}"]), "image env " + img)
            low = envs.lower()
            assert not any(k in low for k in ("http_proxy", "https_proxy", "all_proxy", "no_proxy")), img + " 镜像 Config.Env 含代理: " + envs
        return "web/executor 均 apt=aliyun, 镜像 Env 无代理"

    # ---------- CT-03 容器健康 ----------
    @check("CT-03", "mysql / admin / executor 三容器 healthy")
    def ct03():
        st = wait_healthy(120)
        return json.dumps(st, ensure_ascii=False)

    # ---------- CT-04 页面与静态资源 ----------
    @check("CT-04", "前端页面与静态资源可访问（无需 AI Token）")
    def ct04():
        code, html = http("GET", "/")
        assert code == 200 and isinstance(html, str), (code, str(html)[:100])
        assert "<div id=" in html or "<div id=app" in html or "<html" in html.lower(), html[:120]
        import re
        m = re.search(r"""(?:src|href)=["']?(/static/[^"'\s>]+)""", html)
        assert m, "index.html 中未找到 /static 资源引用"
        code2, _ = http("GET", m.group(1))
        assert code2 == 200, (m.group(1), code2)
        return "GET / 200, GET %s 200" % m.group(1)

    # ---------- CT-05 AI 鉴权 ----------
    state = {}

    @check("CT-05", "AI API 鉴权：无 Token 401；引导 Token 签发正式 Token")
    def ct05():
        c1, _ = http("GET", "/ai/v1/health")
        assert c1 == 401, "无 Token 应 401，实际 %s" % c1
        assert AI_ADMIN_TOKEN, "部署 .env 未设置 AI_ADMIN_TOKEN"
        tok = ai_token()
        state["ai_token"] = tok
        return "401；签发成功（前缀 %s...）" % tok[:8]

    # ---------- CT-06 AI 业务 ----------
    @check("CT-06", "AI API health / schema")
    def ct06():
        tok = state.get("ai_token") or ai_token()
        state["ai_token"] = tok
        c1, b1 = http("GET", "/ai/v1/health", headers={"X-API-Token": tok})
        assert c1 == 200 and isinstance(b1, dict) and b1.get("data", {}).get("status") == "UP", (c1, b1)
        c2, b2 = http("GET", "/ai/v1/schema", headers={"X-API-Token": tok})
        assert c2 == 200 and isinstance(b2, (dict, str)) and b2, (c2, str(b2)[:100])
        return "health=UP, schema 200"

    # ---------- CT-07 执行器注册 ----------
    @check("CT-07", "执行器已注册到 admin（job_registry + /ai/v1/executors）")
    def ct07():
        reg, addr = wait_executor_online(150)
        state["registry_value"] = reg
        tok = state.get("ai_token") or ai_token()
        c, b = http("GET", "/ai/v1/executors", headers={"X-API-Token": tok})
        assert c == 200 and isinstance(b, dict), (c, str(b)[:200])
        data = b.get("data") or {}
        keys = [r.get("registryKey") for r in (data.get("registry") or [])]
        assert "datax-executor" in keys, "registry=%s" % keys
        return "registry=%s, address_list=%s" % (reg, addr)

    # ---------- CT-10 数据库初始化 ----------
    @check("CT-10", "数据库初始化：核心表、AI 扩展表、admin 种子用户")
    def ct10():
        tables = mysql("SHOW TABLES").split()
        need = ["job_info", "job_group", "job_user", "job_role", "job_registry", "job_log",
                "job_jdbc_datasource", "ai_api_token", "ai_audit_log"]
        missing = [t for t in need if t not in tables]
        assert not missing, "缺表: %s" % missing
        admin = mysql("SELECT username, role FROM job_user WHERE username='admin'")
        assert "admin" in admin and "ROLE_ADMIN" in admin, admin
        return "%d 张表齐备, admin 存在 (ROLE_ADMIN)" % len(need)

    # ---------- CT-08 前端 JWT 链路 ----------
    @check("CT-08", "前端 JWT 链路：不带 AI Token 登录并访问 /api/job/pageList")
    def ct08():
        pwd, changed = ensure_admin_password()
        state["admin_pwd"] = pwd
        jwt = admin_login(pwd)
        c, b = http("GET", "/api/job/pageList?current=1&size=10&jobGroup=1&triggerStatus=-1",
                    headers={"Authorization": jwt})
        assert c == 200 and isinstance(b, dict) and b.get("code") == 200, (c, str(b)[:200])
        state["jwt"] = jwt
        return "登录 200, pageList 200%s" % ("（admin 口令已重置为随机值，见 admin_password.txt）" if changed else "")

    # ---------- CT-09 权限隔离 ----------
    @check("CT-09", "权限隔离：仅 AI Token（无 JWT）访问 /api/job/pageList 被拒绝")
    def ct09():
        tok = state.get("ai_token") or ai_token()
        c, b = http("GET", "/api/job/pageList?current=1&size=10&jobGroup=1&triggerStatus=-1",
                    headers={"X-API-Token": tok})
        assert c in (401, 403), "应拒绝，实际 HTTP %s %s" % (c, str(b)[:120])
        return "HTTP %s" % c

    # ---------- CT-11 同步任务端到端 ----------
    @check("CT-11", "容器内 DataX 同步任务：创建 → 触发 → executor 执行 → 数据一致")
    def ct11():
        mysql("DROP TABLE IF EXISTS sync_src; DROP TABLE IF EXISTS sync_dst; "
              "CREATE TABLE sync_src (id INT PRIMARY KEY, name VARCHAR(64) NOT NULL, note VARCHAR(255) NULL) "
              "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4; "
              "CREATE TABLE sync_dst (id INT PRIMARY KEY, name VARCHAR(64) NOT NULL, note VARCHAR(255) NULL) "
              "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4; "
              "INSERT INTO sync_src VALUES (1,'中文测试','ok'),(2,'emoji-😀',NULL),(3,'boundary','x');")
        mysql("DELETE FROM job_info WHERE job_desc='%s'" % JOB_DESC)
        # 触发调度依赖 job_group.address_list 已由 admin 监控线程从注册表同步
        wait_executor_online(150)
        jwt = state.get("jwt") or admin_login(state.get("admin_pwd") or ensure_admin_password()[0])
        c, b = http("POST", "/api/job/add", job_add_body(), headers={"Authorization": jwt})
        assert c == 200 and isinstance(b, dict) and b.get("code") == 200, (c, str(b)[:300])
        job_id = int(mysql("SELECT id FROM job_info WHERE job_desc='%s' ORDER BY id DESC LIMIT 1" % JOB_DESC).strip())
        state["job_id"] = job_id
        c, b = http("POST", "/api/job/trigger", {"jobId": job_id, "executorParam": ""},
                    headers={"Authorization": jwt})
        assert c == 200 and isinstance(b, dict) and b.get("code") == 200, (c, str(b)[:300])
        trig_code = handle_code = ""
        deadline = time.time() + 150
        while time.time() < deadline:
            row = mysql("SELECT CONCAT(IFNULL(trigger_code,''),'|',IFNULL(handle_code,'')) "
                        "FROM job_log WHERE job_id=%d ORDER BY id DESC LIMIT 1" % job_id).strip()
            if row:
                trig_code, _, handle_code = row.partition("|")
                if trig_code and trig_code != "200":
                    raise RuntimeError("触发失败 trigger_code=%s（检查 job_group.address_list 是否已同步）" % trig_code)
                if handle_code == "200":
                    break
                if handle_code not in ("", "0"):
                    raise RuntimeError("执行失败 handle_code=%s" % handle_code)
            time.sleep(3)
        assert handle_code == "200", "job_log trigger_code=%r handle_code=%r（150s 内未成功）" % (trig_code, handle_code)
        rows = mysql("SELECT COUNT(*) FROM sync_dst").strip()
        assert rows == "3", "sync_dst 行数=%s" % rows
        name2 = mysql("SELECT name FROM sync_dst WHERE id=2").strip()
        assert name2 == "emoji-😀", "emoji 数据不一致: %r" % name2
        return "job_id=%d, trigger_code=200, handle_code=200, sync_dst=3 行（含中文/emoji）" % job_id

    # ---------- CT-13 Python 脚本任务 + venv ----------
    @check("CT-13", "Python 脚本任务：venv 安装第三方包并按首行 # venv: 选择独立解释器")
    def ct13():
        rc, out, err = run(["docker", "exec", "-u", "10001", C_EXEC, "sh", "-c",
                            "rm -rf /data/venvs/smoke-venv && python3 -m venv /data/venvs/smoke-venv && "
                            "test -x /data/venvs/smoke-venv/bin/python && "
                            "/data/venvs/smoke-venv/bin/pip --version"], timeout=90)
        must((rc, out, err), "create venv")
        if PIP_PROXY:
            env_args = ["-e", "http_proxy=" + PIP_PROXY, "-e", "https_proxy=" + PIP_PROXY,
                        "-e", "HTTP_PROXY=" + PIP_PROXY, "-e", "HTTPS_PROXY=" + PIP_PROXY]
            rc, out, err = run(["docker", "exec", "-u", "10001"] + env_args + [
                C_EXEC, "/data/venvs/smoke-venv/bin/pip", "install", "--no-cache-dir",
                "--disable-pip-version-check", "--quiet", "six"], timeout=180)
            must((rc, out, err), "pip install six")
        script = ("# venv: smoke-venv\n"
                  "import sys\n"
                  "print('python-venv-executable:', sys.executable)\n")
        if PIP_PROXY:
            script += ("import six\n"
                       "print('python-venv-package:', 'six', six.__version__)\n")
        mysql("DELETE FROM job_info WHERE job_desc='docker-smoke-python-venv'")
        wait_executor_online(150)
        jwt = state.get("jwt") or admin_login(state.get("admin_pwd") or ensure_admin_password()[0])
        body = job_add_body()
        body.update({
            "jobDesc": "docker-smoke-python-venv",
            "glueType": "GLUE_PYTHON",
            "executorHandler": "",
            "jobJson": "",
            "glueSource": script,
        })
        c, b = http("POST", "/api/job/add", body, headers={"Authorization": jwt})
        assert c == 200 and isinstance(b, dict) and b.get("code") == 200, (c, str(b)[:300])
        job_id = int(mysql("SELECT id FROM job_info WHERE job_desc='docker-smoke-python-venv' ORDER BY id DESC LIMIT 1").strip())
        c, b = http("POST", "/api/job/trigger", {"jobId": job_id, "executorParam": "arg-from-smoke"},
                    headers={"Authorization": jwt})
        assert c == 200 and isinstance(b, dict) and b.get("code") == 200, (c, str(b)[:300])
        trig_code = handle_code = log_id = ""
        deadline = time.time() + 120
        while time.time() < deadline:
            row = mysql("SELECT CONCAT(IFNULL(trigger_code,''),'|',IFNULL(handle_code,''),'|',id) "
                        "FROM job_log WHERE job_id=%d ORDER BY id DESC LIMIT 1" % job_id).strip()
            if row:
                trig_code, _, rest = row.partition("|")
                handle_code, _, log_id = rest.partition("|")
                if trig_code and trig_code != "200":
                    raise RuntimeError("触发失败 trigger_code=%s" % trig_code)
                if handle_code == "200":
                    break
                if handle_code not in ("", "0"):
                    raise RuntimeError("Python 脚本执行失败 handle_code=%s" % handle_code)
            time.sleep(2)
        assert handle_code == "200", "job_log trigger_code=%r handle_code=%r（120s 内未成功）" % (trig_code, handle_code)
        grep_cmd = ("find /data/applogs/executor/jobhandler -type f -name '" + log_id + ".log' "
                    "-printf '%T@ %p\\n' | sort -n | tail -1 | cut -d' ' -f2- | "
                    "xargs grep -hE 'python-venv-executable:|python-venv-package:' | tail -2")
        grep_out = must(run(["docker", "exec", C_EXEC, "sh", "-c", grep_cmd], timeout=30), "grep venv log")
        assert "/data/venvs/smoke-venv/bin/python" in grep_out, grep_out
        msg = "脚本以 /data/venvs/smoke-venv/bin/python 执行（job_id=%d）" % job_id
        if PIP_PROXY:
            m = re.search(r"python-venv-package: six (\S+)", grep_out)
            assert m, "未看到第三方包 import 结果: " + grep_out
            msg += "，venv 内 pip 安装并 import six %s" % m.group(1)
        else:
            msg += "（未设置 SMOKE_PIP_PROXY，未做联网 pip 安装）"
        return msg

    # ---------- CT-14 venv 管理 API 与 CLI ----------
    @check("CT-14", "venv 管理：列出/引用检查、拒绝删除使用中 venv、清理未使用 venv")
    def ct14():
        jwt = state.get("jwt") or admin_login(state.get("admin_pwd") or ensure_admin_password()[0])
        c, b = http("GET", "/api/venvs", headers={"Authorization": jwt})
        assert c == 200 and isinstance(b, dict) and b.get("code") == 200, (c, str(b)[:300])
        items = b.get("content") or []
        used = [x for x in items if x.get("name") == "smoke-venv"]
        assert used and used[0].get("inUse") is True, items
        py_job_id = int(mysql("SELECT id FROM job_info WHERE job_desc='docker-smoke-python-venv' "
                              "ORDER BY id DESC LIMIT 1").strip())
        assert py_job_id in (used[0].get("usedByJobIds") or []), used[0]

        # 正在使用的 venv 删除必须被拒绝
        c, b = http("DELETE", "/api/venvs/smoke-venv", headers={"Authorization": jwt})
        assert c == 200 and isinstance(b, dict) and b.get("code") == 500, (c, str(b)[:300])
        must(run(["docker", "exec", C_EXEC, "test", "-x", "/data/venvs/smoke-venv/bin/python"]),
             "smoke-venv still exists")

        # 非法名称必须被拒绝
        c, b = http("DELETE", "/api/venvs/bad.name%21", headers={"Authorization": jwt})
        assert c == 200 and isinstance(b, dict) and b.get("code") == 500, (c, str(b)[:300])

        # 通过 venv-manager 创建未使用 venv，再用 API 清理
        must(run(["docker", "exec", "-u", "10001", C_EXEC, "venv-manager", "create", "smoke-unused"]),
             "venv-manager create")
        c, b = http("GET", "/api/venvs", headers={"Authorization": jwt})
        unused = [x for x in (b.get("content") or []) if x.get("name") == "smoke-unused"]
        assert unused and unused[0].get("inUse") is False, unused
        c, b = http("DELETE", "/api/venvs/smoke-unused", headers={"Authorization": jwt})
        assert c == 200 and isinstance(b, dict) and b.get("code") == 200, (c, str(b)[:300])
        rc, out, _ = run(["docker", "exec", C_EXEC, "test", "!", "-e", "/data/venvs/smoke-unused"])
        assert rc == 0, "smoke-unused 未删除"
        cli_out = must(run(["docker", "exec", "-u", "10001", C_EXEC, "venv-manager", "list"]), "venv-manager list")
        assert "smoke-venv" in cli_out and "smoke-unused" not in cli_out, cli_out
        return "smoke-venv 引用 job_id=%d 且删除被拒；smoke-unused 创建后经 API 删除，CLI list 一致" % py_job_id

    # ---------- CT-12 重建容器后持久化与重新注册 ----------
    @check("CT-12", "重建容器（保留卷）后数据持久化、admin/executor 恢复")
    def ct12():
        compose("down", timeout=180)
        compose("up", "-d", timeout=240)
        wait_healthy(180)
        reg, addr = wait_executor_online(150)
        rows = mysql("SELECT COUNT(*) FROM sync_dst").strip()
        assert rows == "3", "重建后 sync_dst 行数=%s" % rows
        pwd = state.get("admin_pwd") or ensure_admin_password()[0]
        jwt = admin_login(pwd)
        c, b = http("GET", "/api/job/list", headers={"Authorization": jwt})
        assert c == 200 and isinstance(b, dict) and b.get("code") == 200, (c, str(b)[:200])
        txt = json.dumps(b, ensure_ascii=False)
        assert JOB_DESC in txt, "重建后未查询到任务: %s" % txt[:300]
        return "数据保留 3 行, executor 重新注册 %s（address_list=%s）, 任务仍在" % (reg, addr)

    # ---------- 汇总 ----------
    total = len(RESULTS)
    passed = sum(1 for r in RESULTS if r[2])
    failed = total - passed
    lines = ["# DataX-Web 容器化部署验收报告", "",
             "- 时间：%s" % time.strftime("%Y-%m-%d %H:%M:%S"),
             "- 镜像：%s（%s）、%s（%s）" % (
                 WEB_IMAGE, ENV.get("DATAX_WEB_IMAGE", WEB_IMAGE),
                 EXECUTOR_IMAGE, ENV.get("DATAX_EXECUTOR_IMAGE", EXECUTOR_IMAGE)),
             "- 部署 env：`%s`" % ENV_FILE,
             "- 结果：**PASS %d / FAIL %d**" % (passed, failed), "",
             "| 编号 | 检查项 | 结果 | 详情 |", "|---|---|---|---|"]
    for cid, title, ok, detail in RESULTS:
        d = str(detail).replace("|", "\\|").replace("\n", " ")
        lines.append("| %s | %s | %s | %s |" % (cid, title, "PASS" if ok else "FAIL", d))
    lines.append("")
    report = "\n".join(lines) + "\n"
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            f.write(report)
        print("\nreport: %s" % args.report, flush=True)
    print("=" * 60)
    print("PASS=%d FAIL=%d" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print("[FATAL] %s: %s" % (type(e).__name__, e), flush=True)
        sys.exit(2)
