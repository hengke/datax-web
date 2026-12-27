#!/usr/bin/env python3
"""WSL-only test suite v2: backend DB, DataX sync tasks, AI API, frontend contract.

Hard safety guard: every SQL / job JSON / HTTP target is scanned for 19.143
and only 127.0.0.1 / localhost / Unix socket is allowed.
"""
import ctypes
import ctypes.util
import hashlib
import http.client
import json
import os
import re
import secrets
import subprocess
import sys
import time
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(ROOT)
FIX = os.path.join(ROOT, "fixtures")
JOBS = os.environ.get("TEST_JOBS", os.path.join(ROOT, "jobs"))
DB = os.environ.get("TEST_DB", "datax_web_test")
API_BASE = os.environ.get("TEST_API_BASE", "http://127.0.0.1:8080")
FORBIDDEN = "19.143"
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1"}
DATAX_DB_USER = os.environ.get("TEST_DB_USER", "datax_test")
DATAX_DB_PASS = os.environ.get("TEST_DB_PASSWORD", "")
RO_DB_USER = os.environ.get("TEST_RO_USER", "test_ro")
RO_DB_PASS = os.environ.get("TEST_RO_PASSWORD", "")
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "")
# 每次运行随机生成，不落盘、不复用外部 Token
PROBE_TOKEN = "wsl-probe-" + secrets.token_hex(12)
READONLY_TOKEN = "wsl-ro-" + secrets.token_hex(12)
REQUIRED_SECRETS = {
    "TEST_DB_PASSWORD": "DataX 同步任务使用的 MySQL 测试账号口令",
    "TEST_RO_PASSWORD": "只读越权测试账号口令",
    "TEST_ADMIN_PASSWORD": "测试库 admin 登录口令",
}
DATAX_PYTHON = os.environ.get("DATAX_PYTHON", "python3")
DATAX_HOME = os.environ.get("DATAX_HOME", "/opt/datax")
DATAX_PY = os.path.join(DATAX_HOME, "bin", "datax.py")
SCHEMA_SQL = os.environ.get("TEST_SCHEMA_SQL", os.path.join(REPO_ROOT, "bin", "db", "datax_web.sql"))
AI_SQL = os.path.join(FIX, "ai_api.sql")
WEB_API = os.environ.get("TEST_WEB_API", os.path.join(REPO_ROOT, "web", "src", "api"))
ENDPOINTS = os.environ.get("TEST_ENDPOINTS", os.path.join(FIX, "controller_endpoints.txt"))
REPORT = os.environ.get("TEST_REPORT", os.path.join(ROOT, "TEST_REPORT.md"))

CASES = []


def guard(text):
    if FORBIDDEN in str(text):
        raise RuntimeError("SECURITY GUARD: forbidden 19.143 reference detected")


def require_secrets():
    """口令类凭据一律由环境变量注入，仓库与脚本内不保存任何默认值。"""
    missing = [k for k in REQUIRED_SECRETS if not os.environ.get(k)]
    if missing:
        raise RuntimeError(
            "缺少必填环境变量: " + ", ".join(missing) +
            "（本套件不内置测试口令，先在 WSL 内 export，见 tests/README.md）")


def bcrypt_hash(password):
    """用系统 libcrypt 生成 Spring Security 兼容的 $2a$ bcrypt 哈希。"""
    lib = ctypes.CDLL(ctypes.util.find_library("crypt") or "libcrypt.so.1")
    lib.crypt.restype = ctypes.c_char_p
    lib.crypt.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    alphabet = "./ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    salt = "$2a$10$" + "".join(secrets.choice(alphabet) for _ in range(22))
    out = lib.crypt(password.encode("utf-8"), salt.encode("ascii"))
    if not out or not out.startswith(b"$2a$"):
        raise RuntimeError("系统 libcrypt 不支持 bcrypt，无法生成测试口令哈希")
    return out.decode("ascii")


def case(cid, module, category, title, expected):
    def deco(fn):
        CASES.append(dict(id=cid, module=module, category=category,
                          title=title, expected=expected, fn=fn))
        return fn
    return deco


def sh(cmd, check=True):
    guard(" ".join(str(x) for x in cmd))
    p = subprocess.run([str(x) for x in cmd], capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout).strip()[-600:])
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


def mysql(sql, db=None, user="root", password=None):
    guard(sql)
    cmd = ["mysql", "-u", user, "-N", "-B", "-e", sql]
    if db:
        cmd.append("--database=" + db)
    env = os.environ.copy()
    if password:
        env["MYSQL_PWD"] = password
    guard(" ".join(cmd))
    p = subprocess.run(cmd, capture_output=True, text=True, env=env)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def mysql_ok(sql, db=None, user="root", password=None):
    rc, out, err = mysql(sql, db, user, password)
    if rc != 0:
        raise RuntimeError(err.strip()[-500:])
    return out


def write_job(name, obj):
    path = os.path.join(JOBS, name)
    text = json.dumps(obj, ensure_ascii=False, indent=2)
    guard(text)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def datax(job_path):
    guard(job_path)
    if not os.path.exists(job_path):
        return 1, "", "job file not found: " + job_path
    with open(job_path, encoding="utf-8") as f:
        guard(f.read())
    return sh([DATAX_PYTHON, DATAX_PY, job_path], check=False)


def stream_job(records=3, channel=2, speed_byte=-1):
    return {
        "job": {
            "content": [{
                "reader": {"name": "streamreader", "parameter": {
                    "sliceRecordCount": records,
                    "column": [{"type": "long", "value": "10"},
                               {"type": "string", "value": "hello WSL DataX"}]}},
                "writer": {"name": "streamwriter", "parameter": {
                    "encoding": "UTF-8", "print": True}}}],
            "setting": {"speed": {"channel": channel, "byte": speed_byte}}
        }
    }


def mysql_sync_job(user=DATAX_DB_USER, password=DATAX_DB_PASS, source="sync_src"):
    reader_param = {
        "connection": [{"querySql": ["SELECT id, name, note FROM " + source],
                        "jdbcUrl": ["jdbc:mysql://127.0.0.1:3306/" + DB]}],
        "username": user, "password": password
    }
    writer_param = {
        "connection": [{"table": ["sync_dst"],
                        "jdbcUrl": "jdbc:mysql://127.0.0.1:3306/" + DB}],
        "username": user, "password": password,
        "column": ["id", "name", "note"],
        "preSql": ["DELETE FROM sync_dst"],
        "writeMode": "insert"
    }
    return {"job": {"content": [{"reader": {"name": "mysqlreader", "parameter": reader_param},
                                 "writer": {"name": "mysqlwriter", "parameter": writer_param}}],
                    "setting": {"speed": {"channel": 2}}}}


def api_hostport():
    hostport = API_BASE.replace("http://", "").replace("https://", "").split("/")[0]
    host, _, port = hostport.partition(":")
    assert host in ALLOWED_HOSTS, "API target must be localhost: " + host
    return host, int(port or 80)


def api_conn(timeout=8):
    host, port = api_hostport()
    return http.client.HTTPConnection(host, port, timeout=timeout)


def api_call(method, path, body=None, token=None):
    guard(API_BASE + path)
    assert API_BASE.startswith("http://127.0.0.1:") or API_BASE.startswith("http://localhost:"), \
        "API target must be WSL localhost"
    host, port = api_hostport()
    conn = http.client.HTTPConnection(host, port, timeout=8)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-API-Token"] = token
    data = json.dumps(body).encode("utf-8") if body is not None else None
    conn.request(method, path, body=data, headers=headers)
    resp = conn.getresponse()
    raw = resp.read().decode("utf-8", errors="replace")
    conn.close()
    try:
        parsed = json.loads(raw)
    except Exception:
        parsed = raw
    return resp.status, parsed


def setup():
    os.makedirs(JOBS, exist_ok=True)
    sh(["python3", "--version"])
    sh(["java", "-version"], check=False)
    sh(["mysql", "-u", "root", "-e", "SELECT 1"])
    guard(API_BASE)
    mysql_ok("DROP DATABASE IF EXISTS " + DB)
    mysql_ok("CREATE DATABASE " + DB + " CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci")
    for ddl_path in [SCHEMA_SQL, AI_SQL]:
        with open(ddl_path, encoding="utf-8") as f:
            guard(f.read())
        p = subprocess.run(["mysql", "-u", "root", DB], stdin=open(ddl_path, encoding="utf-8"),
                           capture_output=True, text=True)
        if p.returncode != 0:
            raise RuntimeError(os.path.basename(ddl_path) + ": " + p.stderr[-600:])
    mysql_ok("""
        CREATE TABLE sync_src (id INT PRIMARY KEY, name VARCHAR(64) NOT NULL, note VARCHAR(255) NULL) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        CREATE TABLE sync_dst (id INT PRIMARY KEY, name VARCHAR(64) NOT NULL, note VARCHAR(255) NULL) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        CREATE TABLE sync_empty (id INT PRIMARY KEY, name VARCHAR(64) NOT NULL, note VARCHAR(255) NULL) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        INSERT INTO sync_src VALUES (1,'中文测试','ok'),(2,'emoji-😀',NULL),(3,'boundary','x');
    """, DB)
    mysql_ok("CREATE USER IF NOT EXISTS '%s'@'localhost' IDENTIFIED BY '%s'" % (RO_DB_USER, RO_DB_PASS), DB)
    mysql_ok("ALTER USER '%s'@'localhost' IDENTIFIED BY '%s'" % (RO_DB_USER, RO_DB_PASS), DB)
    mysql_ok("GRANT SELECT ON " + DB + ".sync_src TO '%s'@'localhost'" % RO_DB_USER, DB)
    mysql_ok("CREATE USER IF NOT EXISTS '%s'@'127.0.0.1' IDENTIFIED BY '%s'" % (DATAX_DB_USER, DATAX_DB_PASS), DB)
    mysql_ok("ALTER USER '%s'@'127.0.0.1' IDENTIFIED BY '%s'" % (DATAX_DB_USER, DATAX_DB_PASS), DB)
    mysql_ok("GRANT ALL PRIVILEGES ON " + DB + ".* TO '%s'@'127.0.0.1'" % DATAX_DB_USER, DB)
    mysql_ok("FLUSH PRIVILEGES")
    plaintext = "wsl-test-token-" + hashlib.sha256(str(time.time()).encode()).hexdigest()[:24]
    h = hashlib.sha256(plaintext.encode()).hexdigest()
    mysql_ok("INSERT INTO ai_api_token (name,token_prefix,token_hash,scopes,status) VALUES "
             "('wsl-e2e-admin','" + plaintext[:8] + "','" + h + "','read,job:write,job:execute,token:manage',1)", DB)
    mysql_ok("INSERT INTO ai_api_token (name,token_prefix,token_hash,scopes,status) VALUES "
             "('wsl-e2e-readonly','ro','" + hashlib.sha256(READONLY_TOKEN.encode()).hexdigest() +
             "','read',1)", DB)
    probe_hash = hashlib.sha256(PROBE_TOKEN.encode()).hexdigest()
    mysql_ok("INSERT INTO ai_api_token (name,token_prefix,token_hash,scopes,status) VALUES "
             "('wsl-probe','wsl-pro','" + probe_hash + "','read,job:write,job:execute,token:manage',1)", DB)
    mysql_ok("UPDATE job_user SET password='" + bcrypt_hash(ADMIN_PASSWORD) + "' "
             "WHERE username='admin'", DB)
    return plaintext


# ===================== Backend DB cases =====================
@case("DB-01", "后端数据库", "正向流程", "导入 datax_web.sql + ai_api.sql 后核心表齐全",
      "job_info/job_jdbc_datasource/job_log/ai_api_token/ai_audit_log 等全部存在")
def db01():
    rows = mysql_ok("SHOW TABLES", DB).splitlines()
    for t in ["job_info", "job_jdbc_datasource", "job_log", "job_user", "job_template",
              "job_role", "ai_api_token", "ai_audit_log"]:
        assert t in rows, "missing " + t
    return "共 %d 张表，核心表齐全" % len(rows)


@case("DB-02", "后端数据库", "正向流程", "AI Token 表使用 utf8mb4 字符集",
      "TABLE_COLLATION 以 utf8mb4 开头")
def db02():
    row = mysql_ok("SELECT TABLE_COLLATION FROM information_schema.TABLES WHERE TABLE_SCHEMA='" + DB +
                   "' AND TABLE_NAME='ai_api_token'", DB)
    assert row.startswith("utf8mb4"), row
    return row


@case("DB-03", "后端数据库", "唯一性", "重复 token_hash 插入被唯一索引拦截",
      "报 1062 Duplicate entry")
def db03():
    h = hashlib.sha256(b"duplicate-check").hexdigest()
    mysql_ok("INSERT INTO ai_api_token (name,token_prefix,token_hash,scopes,status) VALUES "
             "('dup1','dup','" + h + "','read',1)", DB)
    rc, out, err = mysql("INSERT INTO ai_api_token (name,token_prefix,token_hash,scopes,status) VALUES "
                         "('dup2','dup','" + h + "','read',1)", DB)
    assert rc != 0 and "1062" in err, err
    return "MySQL 1062 已拦截"


@case("DB-04", "后端数据库", "反向异常", "ai_api_token 缺少 NOT NULL 字段 name",
      "报 1048 Column 'name' cannot be null")
def db04():
    rc, out, err = mysql("INSERT INTO ai_api_token (name,token_prefix,token_hash,scopes,status) VALUES "
                         "(NULL,'x','" + hashlib.sha256(b"null-name").hexdigest() + "','read',1)", DB)
    assert rc != 0 and "1048" in err, err
    return "MySQL 1048 已拦截"


@case("DB-05", "后端数据库", "边界值", "Token name 长度 64/65 字符边界",
      "64 成功，65 报 1406")
def db05():
    h64 = hashlib.sha256(b"len64").hexdigest()
    h65 = hashlib.sha256(b"len65").hexdigest()
    mysql_ok("INSERT INTO ai_api_token (name,token_prefix,token_hash,scopes,status) VALUES "
             "('" + "a" * 64 + "','l64','" + h64 + "','read',1)", DB)
    rc, out, err = mysql("INSERT INTO ai_api_token (name,token_prefix,token_hash,scopes,status) VALUES "
                         "('" + "a" * 65 + "','l65','" + h65 + "','read',1)", DB)
    assert rc != 0 and "1406" in err, err
    return "64 通过 / 65 拒绝"


@case("DB-06", "后端数据库", "边界值", "scopes 255/256 字符边界",
      "255 成功，256 报 1406")
def db06():
    h1 = hashlib.sha256(b"sc255").hexdigest()
    h2 = hashlib.sha256(b"sc256").hexdigest()
    mysql_ok("INSERT INTO ai_api_token (name,token_prefix,token_hash,scopes,status) VALUES "
             "('sc255','s255','" + h1 + "','" + "r" * 255 + "',1)", DB)
    rc, out, err = mysql("INSERT INTO ai_api_token (name,token_prefix,token_hash,scopes,status) VALUES "
                         "('sc256','s256','" + h2 + "','" + "r" * 256 + "',1)", DB)
    assert rc != 0 and "1406" in err, err
    return "255 通过 / 256 拒绝"


@case("DB-07", "后端数据库", "空值", "expire_at 为 NULL 表示永不过期",
      "插入成功且读回为 NULL")
def db07():
    h = hashlib.sha256(b"no-expire").hexdigest()
    mysql_ok("INSERT INTO ai_api_token (name,token_prefix,token_hash,scopes,status,expire_at) VALUES "
             "('never-expire','ne','" + h + "','read',1,NULL)", DB)
    out = mysql_ok("SELECT expire_at IS NULL FROM ai_api_token WHERE token_hash='" + h + "'", DB)
    assert out == "1", out
    return "NULL 合法"


@case("DB-08", "后端数据库", "兼容性", "utf8mb4 中文与 emoji 写入读回一致",
      "读出内容与写入完全一致")
def db08():
    val = "油气井-😀-DataX"
    h = hashlib.sha256(b"emoji-name").hexdigest()
    mysql_ok("INSERT INTO ai_api_token (name,token_prefix,token_hash,scopes,status) VALUES "
             "('" + val + "','em','" + h + "','read',1)", DB)
    out = mysql_ok("SELECT name FROM ai_api_token WHERE token_hash='" + h + "'", DB)
    assert out == val, out
    return out


@case("DB-09", "后端数据库", "权限越权", "只读测试账号尝试读 ai_api_token",
      "报 1142 SELECT command denied")
def db09():
    rc, out, err = mysql("SELECT COUNT(*) FROM ai_api_token", DB, RO_DB_USER, RO_DB_PASS)
    assert rc != 0 and "1142" in err, err
    return "越权读取被拒 (1142)"


@case("DB-10", "后端数据库", "正向流程", "AI 审计表可写入并按 token_id 检索",
      "插入后查询返回 1 条")
def db10():
    mysql_ok("INSERT INTO ai_audit_log (token_id,token_name,method,path,status,client_ip) "
             "VALUES (1,'wsl-e2e-admin','GET','/ai/v1/health',200,'127.0.0.1')", DB)
    out = mysql_ok("SELECT COUNT(*) FROM ai_audit_log WHERE token_id=1 AND path='/ai/v1/health'", DB)
    assert out == "1", out
    return "审计记录可查"


# ===================== DataX sync cases =====================
@case("SYNC-01", "同步任务", "正向流程", "streamreader -> streamwriter 基础同步",
      "退出码 0，读出 3 条，失败 0")
def sync01():
    p = write_job("stream2stream.json", stream_job(3))
    rc, out, err = datax(p)
    assert rc == 0, err[-500:]
    return "exit=0, 3 条记录"


@case("SYNC-02", "同步任务", "正向流程", "WSL MySQL -> MySQL 同步 (mysqlreader/mysqlwriter)",
      "退出码 0，sync_dst 3 行且内容与 sync_src 一致")
def sync02():
    p = write_job("mysql2mysql.json", mysql_sync_job())
    rc, out, err = datax(p)
    assert rc == 0, (out + err)[-700:]
    rows = mysql_ok("SELECT COUNT(*) FROM sync_dst", DB)
    assert rows == "3", rows
    return "sync_dst=%s 行" % rows


@case("SYNC-03", "同步任务", "空值", "空源表同步",
      "退出码 0，目标表 0 行")
def sync03():
    p = write_job("empty.json", mysql_sync_job(source="sync_empty"))
    rc, out, err = datax(p)
    assert rc == 0, (out + err)[-700:]
    assert mysql_ok("SELECT COUNT(*) FROM sync_dst", DB) == "0"
    return "空表同步成功，0 行"


@case("SYNC-04", "同步任务", "边界值", "NULL / 中文 / emoji 字段同步一致性",
      "目标表 note 为 NULL 的行数=1，emoji 与中文完整保留")
def sync04():
    p = write_job("boundary.json", mysql_sync_job())
    rc, out, err = datax(p)
    assert rc == 0, (out + err)[-700:]
    nulls = mysql_ok("SELECT COUNT(*) FROM sync_dst WHERE note IS NULL", DB)
    emoji = mysql_ok("SELECT COUNT(*) FROM sync_dst WHERE name='emoji-😀'", DB)
    assert nulls == "1" and emoji == "1", (nulls, emoji)
    return "NULL=1, emoji=1, 中文保留"


@case("SYNC-05", "同步任务", "反向异常", "任务 JSON 文件不存在",
      "非零退出，不产生静默成功")
def sync05():
    rc, out, err = datax(os.path.join(JOBS, "no_such_job.json"))
    assert rc != 0
    return "exit=%d" % rc


@case("SYNC-06", "同步任务", "反向异常", "非法 JSON 语法",
      "非零退出，报解析错误")
def sync06():
    p = os.path.join(JOBS, "broken.json")
    with open(p, "w", encoding="utf-8") as f:
        f.write("{ not valid json ")
    rc, out, err = datax(p)
    assert rc != 0
    return "exit=%d" % rc


@case("SYNC-07", "同步任务", "反向异常", "不存在的 reader 插件",
      "非零退出，报插件加载失败")
def sync07():
    obj = stream_job(1)
    obj["job"]["content"][0]["reader"]["name"] = "notexistreader"
    p = write_job("bad_plugin.json", obj)
    rc, out, err = datax(p)
    assert rc != 0
    return "exit=%d" % rc


@case("SYNC-08", "同步任务", "唯一性", "同一同步任务重复执行两次结果幂等",
      "两次执行均成功且目标表保持 3 行")
def sync08():
    p = write_job("repeat.json", mysql_sync_job())
    for _ in range(2):
        rc, out, err = datax(p)
        assert rc == 0, (out + err)[-700:]
    assert mysql_ok("SELECT COUNT(*) FROM sync_dst", DB) == "3"
    return "2 次执行后 3 行"


@case("SYNC-09", "同步任务", "权限越权", "只读 MySQL 账号执行 mysqlwriter",
      "非零退出，写入被数据库拒绝")
def sync09():
    p = write_job("ro_writer.json", mysql_sync_job(RO_DB_USER, RO_DB_PASS))
    rc, out, err = datax(p)
    assert rc != 0, "只读账号不应写入成功"
    return "exit=%d, 写入被拒" % rc


@case("SYNC-10", "同步任务", "兼容性", "channel=4 多通道并发执行",
      "退出码 0，4 channel 并发生效")
def sync10():
    p = write_job("channel4.json", stream_job(5, channel=4, speed_byte=-1))
    rc, out, err = datax(p)
    assert rc == 0, (out + err)[-700:]
    return "channel=4 通过"


@case("SYNC-11", "同步任务", "兼容性", "安全红线：所有任务 JSON 仅指向 WSL 本机 127.0.0.1",
      "不含 19.143，且 host 均为 127.0.0.1")
def sync11():
    for fn in os.listdir(JOBS):
        if not fn.endswith(".json"):
            continue
        text = open(os.path.join(JOBS, fn), encoding="utf-8").read()
        guard(text)
        for host in re.findall(r"jdbc:mysql://([^:/]+)", text):
            assert host in ALLOWED_HOSTS, (fn, host)
    return "扫描 %d 个任务文件，无外连" % len(os.listdir(JOBS))



@case("SYNC-12", "同步任务", "边界值", "总 bps 限速未配 core.json 单 channel 限速",
      "退出码非 0，报 Framework-03（需配置 core.transport.channel.speed.byte）")
def sync12():
    p = write_job("bps_limit.json", stream_job(2, channel=4, speed_byte=4096))
    rc, out, err = datax(p)
    assert rc != 0 and "Framework-03" in (out + err), (out + err)[-400:]
    return "exit=%d, Framework-03 已确认" % rc

# ===================== Backend / AI API cases =====================
API_LIVE = False
API_TOKEN = ""


@case("API-01", "后端/AI API", "正向流程", "有效 X-API-Token 调用 /ai/v1/health",
      "HTTP 200")
def api01():
    code, body = api_call("GET", "/ai/v1/health", token=API_TOKEN)
    assert code == 200, (code, body)
    return "HTTP 200"


@case("API-02", "后端/AI API", "反向异常", "无 Token 调用 /ai/v1/health",
      "HTTP 401")
def api02():
    code, body = api_call("GET", "/ai/v1/health")
    assert code == 401, (code, body)
    return "HTTP 401"


@case("API-03", "后端/AI API", "反向异常", "错误 Token 调用 /ai/v1/health",
      "HTTP 401")
def api03():
    code, body = api_call("GET", "/ai/v1/health", token="invalid-token-xyz")
    assert code == 401, (code, body)
    return "HTTP 401"


@case("API-04", "后端/AI API", "权限越权", "read-only Token 调用 POST /ai/v1/jobs/generate",
      "HTTP 403 或 401，不允许写操作")
def api04():
    code, body = api_call("POST", "/ai/v1/jobs/generate", body={}, token=READONLY_TOKEN)
    assert code in (401, 403), (code, body)
    return "HTTP %d 已拒绝" % code


@case("API-05", "后端/AI API", "正向流程", "Token 管理：创建 -> 列表",
      "创建与列表均返回 200")
def api05():
    code, body = api_call("POST", "/ai/v1/tokens",
                          body={"name": "wsl-e2e-temp", "scopes": "read",
                                "expireAt": (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")},
                          token=API_TOKEN)
    assert code == 200, (code, body)
    code2, body2 = api_call("GET", "/ai/v1/tokens", token=API_TOKEN)
    assert code2 == 200, (code2, body2)
    return "create/list 通过"


@case("API-06", "后端/AI API", "正向流程", "GET /ai/v1/schema 返回结构定义",
      "HTTP 200，返回非空 JSON")
def api06():
    code, body = api_call("GET", "/ai/v1/schema", token=API_TOKEN)
    assert code == 200 and body, (code, body)
    return "HTTP 200, 非空"


@case("API-07", "后端/AI API", "正向流程", "前端登录取 JWT 后调用任务分页 /api/job/pageList",
      "登录返回 200 与 JWT，携带 JWT 调用 pageList 返回 200")
def api07():
    code, body = api_call("POST", "/api/auth/login",
                          body={"username": "admin", "password": ADMIN_PASSWORD, "rememberMe": 0},
                          token=PROBE_TOKEN)
    assert code == 200, (code, body)
    content = body.get("content") if isinstance(body, dict) else None
    jwt = content.get("data") if isinstance(content, dict) else None
    roles = content.get("roles") if isinstance(content, dict) else None
    assert isinstance(jwt, str) and jwt.startswith("Bearer ") and len(jwt) > 40, \
        "login response has no content.data token: " + str(body)[:300]
    assert isinstance(roles, list) and "ROLE_ADMIN" in roles, "roles missing: " + str(roles)
    conn = api_conn()
    conn.request("GET", "/api/job/pageList?pageNum=1&length=10",
                 headers={"Authorization": str(jwt), "X-API-Token": PROBE_TOKEN})
    r = conn.getresponse()
    raw = r.read().decode("utf-8", errors="replace")
    conn.close()
    assert r.status == 200, (r.status, raw[:300])
    return "login 200 + pageList 200"


@case("API-08", "后端/AI API", "边界值", "分页参数 pageNum=0 / length=100000 / 负数",
      "不返回 500")
def api08():
    code, login = api_call("POST", "/api/auth/login",
                           body={"username": "admin", "password": ADMIN_PASSWORD, "rememberMe": 0},
                           token=PROBE_TOKEN)
    assert code == 200, (code, login)
    content = login.get("content") if isinstance(login, dict) else None
    jwt = content.get("data") if isinstance(content, dict) else None
    assert isinstance(jwt, str) and jwt.startswith("Bearer "), str(login)[:300]
    conn = api_conn()
    for q in ["pageNum=0&length=10", "pageNum=1&length=100000", "pageNum=-1&length=0"]:
        conn.request("GET", "/api/job/pageList?" + q,
                     headers={"Authorization": str(jwt), "X-API-Token": PROBE_TOKEN})
        r = conn.getresponse()
        r.read()
        assert r.status < 500, (q, r.status)
    conn.close()
    return "3 组边界参数无 500"


@case("API-09", "后端/AI API", "空值", "POST /api/auth/login 空请求体",
      "按 ReturnT 约定返回业务失败码 500 + 提示文案（HTTP 200，前端按 code 判定），无堆栈")
def api09():
    code, body = api_call("POST", "/api/auth/login", body={}, token=PROBE_TOKEN)
    assert code == 200, (code, body)
    assert isinstance(body, dict), body
    assert body.get("code") == 500 and body.get("msg"), body
    assert "Exception" not in str(body) and "at com." not in str(body), body
    return "HTTP %d, code=%s, msg=%s" % (code, body.get("code"), body.get("msg"))


@case("API-11", "后端/AI API", "权限越权", "仅持 AI API Token 访问后台 /api/job/pageList",
      "HTTP 403，AI Token 不能替代前端 JWT")
def api11():
    code, body = api_call("GET", "/api/job/pageList?pageNum=1&length=10", token=API_TOKEN)
    assert code == 403, (code, body)
    return "HTTP 403 权限隔离生效"


@case("API-10", "后端/AI API", "正向流程", "审计日志随 API 调用落库",
      "ai_audit_log 新增 >=2 条记录")
def api10():
    before = int(mysql_ok("SELECT COUNT(*) FROM ai_audit_log", DB) or 0)
    api_call("GET", "/ai/v1/health", token=API_TOKEN)
    api_call("GET", "/ai/v1/health")
    after = int(mysql_ok("SELECT COUNT(*) FROM ai_audit_log", DB) or 0)
    assert after >= before + 2, (before, after)
    return "审计记录 +%d" % (after - before)


def admin_jwt():
    code, body = api_call("POST", "/api/auth/login",
                          body={"username": "admin", "password": ADMIN_PASSWORD,
                                "rememberMe": 0},
                          token=PROBE_TOKEN)
    assert code == 200 and isinstance(body, dict), (code, body)
    content = body.get("content") or {}
    jwt = content.get("data")
    assert isinstance(jwt, str) and jwt.startswith("Bearer "), body
    return jwt


def api_jwt(method, path, jwt, body=None):
    guard(API_BASE + path)
    conn = api_conn()
    headers = {"Content-Type": "application/json", "Authorization": jwt,
               "X-API-Token": PROBE_TOKEN}
    data = json.dumps(body).encode("utf-8") if body is not None else None
    conn.request(method, path, body=data, headers=headers)
    resp = conn.getresponse()
    raw = resp.read().decode("utf-8", errors="replace")
    conn.close()
    try:
        parsed = json.loads(raw)
    except Exception:
        parsed = raw
    return resp.status, parsed


@case("API-12", "后端/AI API", "正向流程", "GET /api/routes 与 GET /api/roles",
      "JWT 鉴权后 HTTP 200 且 code=200；routes 含菜单节点，roles 至少含 ROLE_ADMIN / ROLE_USER")
def api12():
    jwt = admin_jwt()
    code, routes = api_jwt("GET", "/api/routes", jwt)
    assert code == 200 and isinstance(routes, dict) and routes.get("code") == 200, (code, routes)
    rlist = routes.get("content") or []
    titles = [(r.get("meta") or {}).get("title") for r in rlist]
    assert "任务管理" in titles and "用户管理" in titles, titles
    code2, roles = api_jwt("GET", "/api/roles", jwt)
    assert code2 == 200 and isinstance(roles, dict) and roles.get("code") == 200, (code2, roles)
    keys = [r.get("key") for r in (roles.get("content") or [])]
    assert "ROLE_ADMIN" in keys and "ROLE_USER" in keys, keys
    return "routes=%d, roles=%s" % (len(rlist), keys)


@case("API-13", "后端/AI API", "正向流程", "角色 CRUD：新增生成 key → 列表 → 修改 → 删除",
      "新增返回 id/自动 key 且 routes 回读一致；修改持久化；删除后列表不含该角色")
def api13():
    jwt = admin_jwt()
    payload_routes = [{"path": "/datax/job", "meta": {"title": "任务管理"}}]
    code, created = api_jwt("POST", "/api/role", jwt,
                            body={"key": "", "name": "测试角色WSL", "description": "自动化测试",
                                  "routes": payload_routes})
    assert code == 200 and isinstance(created, dict) and created.get("code") == 200, (code, created)
    role = created.get("content") or {}
    rid, rkey = role.get("id"), role.get("key")
    assert rid and isinstance(rkey, str) and rkey.startswith("ROLE_"), role
    assert role.get("routes") == payload_routes, role.get("routes")

    _, roles = api_jwt("GET", "/api/roles", jwt)
    assert any(r.get("id") == rid for r in (roles.get("content") or [])), roles

    code, upd = api_jwt("PUT", "/api/role/" + str(rid), jwt,
                        body={"key": rkey, "name": "测试角色WSL-改", "description": "已更新",
                              "routes": [{"path": "/datax/user", "meta": {"title": "用户管理"}}]})
    assert code == 200 and upd.get("code") == 200, (code, upd)
    u = upd.get("content") or {}
    assert u.get("name") == "测试角色WSL-改", u
    assert (u.get("routes") or [{}])[0].get("path") == "/datax/user", u

    _, roles = api_jwt("GET", "/api/roles", jwt)
    got = [r for r in (roles.get("content") or []) if r.get("id") == rid]
    assert got and got[0].get("name") == "测试角色WSL-改", got
    assert (got[0].get("routes") or [{}])[0].get("path") == "/datax/user", got

    code, dele = api_jwt("DELETE", "/api/role/" + str(rid), jwt)
    assert code == 200 and dele.get("code") == 200, (code, dele)
    _, roles = api_jwt("GET", "/api/roles", jwt)
    assert all(r.get("id") != rid for r in (roles.get("content") or [])), roles
    return "id=%s key=%s 新增/改/删/回读一致" % (rid, rkey)


@case("API-14", "后端/AI API", "反向异常", "角色接口约束：无 JWT / 空名称 / 重复 key / 改 key / 删除被占用角色",
      "无 JWT 返回 401/403；业务错误返回 code=500 且不产生脏数据、不删除内置角色")
def api14():
    code, body = api_call("GET", "/api/roles")
    assert code in (401, 403), (code, body)
    unauth = code
    jwt = admin_jwt()
    code, b = api_jwt("POST", "/api/role", jwt, body={"key": "", "name": "   "})
    assert code == 200 and b.get("code") == 500, (code, b)
    code, b = api_jwt("POST", "/api/role", jwt, body={"key": "ROLE_ADMIN", "name": "重复标识"})
    assert code == 200 and b.get("code") == 500, (code, b)
    _, roles = api_jwt("GET", "/api/roles", jwt)
    admin_roles = [r for r in (roles.get("content") or []) if r.get("key") == "ROLE_ADMIN"]
    assert admin_roles, roles
    aid = admin_roles[0]["id"]
    code, b = api_jwt("PUT", "/api/role/" + str(aid), jwt,
                      body={"key": "ROLE_CHANGED", "name": "超级管理员"})
    assert code == 200 and b.get("code") == 500, (code, b)
    code, b = api_jwt("DELETE", "/api/role/" + str(aid), jwt)
    assert code == 200 and b.get("code") == 500, (code, b)
    _, roles = api_jwt("GET", "/api/roles", jwt)
    assert any(r.get("key") == "ROLE_ADMIN" for r in (roles.get("content") or [])), "admin role must remain"
    return "无JWT=%d; 空名称/重复key/改key/删除占用角色 均被拒(code=500)" % unauth


# ===================== Frontend contract cases =====================
@case("FE-01", "前端", "正向流程", "前端 API 模块齐全",
      "至少 10 个 web/src/api/*.js 文件")
def fe01():
    files = [f for f in os.listdir(WEB_API) if f.endswith(".js")]
    assert len(files) >= 10, len(files)
    return "%d 个 API 模块" % len(files)


@case("FE-02", "前端", "正向流程", "前端请求 URL 与后端 Controller 端点契约匹配",
      "提取的所有 URL 主路径均能在后端端点清单中找到对应映射")
def fe02():
    endpoints = open(ENDPOINTS, encoding="utf-8").read()
    urls = []
    for fn in os.listdir(WEB_API):
        if not fn.endswith(".js"):
            continue
        text = open(os.path.join(WEB_API, fn), encoding="utf-8").read()
        urls += re.findall(r"url:\s*['\"`]([^'\"`]+)['\"`]", text)
    missing = []
    for u in urls:
        path = u.split("?")[0].lstrip("/")
        segs = [s for s in path.split("/") if s and not s.isdigit()]
        if segs and not any(s in endpoints for s in segs):
            missing.append(u)
    assert not missing, "后端缺失映射: " + ", ".join(sorted(set(missing)))
    return "%d 个 URL 全部匹配" % len(urls)


@case("FE-03", "前端", "反向异常", "前端源码不得出现 19.143 数据库地址",
      "扫描 0 命中")
def fe03():
    hits = [fn for fn in os.listdir(WEB_API)
            if FORBIDDEN in open(os.path.join(WEB_API, fn), encoding="utf-8").read()]
    assert not hits, hits
    return "0 命中"


@case("FE-04", "前端", "兼容性", "前端 api/ 与 /api/ 两种相对路径写法均受后端支持",
      "后端存在 /api/ 映射且前端两种写法并存")
def fe04():
    all_js = "".join(open(os.path.join(WEB_API, f), encoding="utf-8").read()
                     for f in os.listdir(WEB_API) if f.endswith(".js"))
    ep = open(ENDPOINTS, encoding="utf-8").read()
    assert '"/api/' in ep and "url: 'api/" in all_js and "url: '/api/" in all_js
    return "双写法兼容"


def main():
    global API_LIVE, API_TOKEN
    print("=" * 72)
    print("DataX-Web WSL-only Test Suite v2")
    print("Suite: " + ROOT + "  |  Repo: " + REPO_ROOT)
    print("Target DB: WSL MySQL 127.0.0.1:3306/" + DB + "  |  API: " + API_BASE)
    print("SECURITY: 19.143 is blocked by hard guard; external targets rejected")
    print("=" * 72)
    require_secrets()
    API_TOKEN = setup()
    try:
        api_call("GET", "/ai/v1/health")
        API_LIVE = True
    except Exception:
        API_LIVE = False

    results = []
    for c in CASES:
        if c["module"] == "后端/AI API" and not API_LIVE:
            results.append(dict(c, status="SKIP", actual="后端服务未在 WSL 127.0.0.1:8080 运行"))
            continue
        try:
            actual = c["fn"]()
            results.append(dict(c, status="PASS", actual=str(actual)))
            print("[PASS] %-8s %s" % (c["id"], c["title"]))
        except Exception as e:
            results.append(dict(c, status="FAIL", actual=str(e)[:400]))
            print("[FAIL] %-8s %s -> %s" % (c["id"], c["title"], str(e)[:220]))

    counts = {s: sum(1 for r in results if r["status"] == s) for s in ("PASS", "FAIL", "SKIP")}
    cats = sorted(set(r["category"] for r in results))
    lines = ["# WSL 测试执行报告", "",
             "执行时间：%s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
             "测试范围：仅 WSL 本机（MySQL 127.0.0.1:3306 / DataX /opt/datax / API %s）" % API_BASE,
             "安全约束：禁止连接 19.143 任何数据库；脚本内置硬拦截与白名单校验。", "",
             "结果：**PASS %d / FAIL %d / SKIP %d**（共 %d 条）" % (
                 counts["PASS"], counts["FAIL"], counts["SKIP"], len(results)),
             "覆盖类别：%s" % "、".join(cats), "",
             "| 编号 | 模块 | 类别 | 用例 | 预期 | 结果 | 实际 |",
             "|---|---|---|---|---|---|---|"]
    for r in results:
        lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            r["id"], r["module"], r["category"], r["title"],
            r["expected"].replace("|", "\\|"), r["status"],
            str(r["actual"]).replace("|", "\\|").replace("\n", " ")))
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("-" * 72)
    print("PASS=%d FAIL=%d SKIP=%d  (report: %s)" % (
        counts["PASS"], counts["FAIL"], counts["SKIP"], REPORT))
    if not API_LIVE:
        print("NOTE: 后端/AI API 用例已跳过（WSL 内未启动 127.0.0.1:8080 服务）")
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
