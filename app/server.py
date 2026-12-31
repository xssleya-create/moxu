"""Single local server. Each attempt is a durable record; a chapter and its facts commit together."""

import sys, zlib

if __name__ == "__main__":
    sys.modules["server"] = sys.modules[__name__]
import os, json, time, threading, sqlite3, re, pathlib, contextlib, functools, hashlib, uuid
import urllib.error, urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote
from engine import produce, ModelUnknown, Interrupted


def dump(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def profile():
    return dict(
        url=os.getenv("MOXU_URL", "https://api.deepseek.com"),
        model=os.getenv("MOXU_MODEL", ""),
        key=os.getenv("MOXU_KEY", ""),
    )


config = profile()
lock = threading.Lock()
workers = set()


@contextlib.contextmanager
def db():
    with contextlib.closing(sqlite3.connect(path, timeout=20)) as c:
        c.row_factory = sqlite3.Row
        with c:
            yield c


def init(root):
    global path
    folder = pathlib.Path(root)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / "books.db"
    with db() as c:
        c.executescript("""
        pragma journal_mode=WAL;
        create table if not exists books(id text primary key, settings text, title text, status text,
          stage text, reason text, updated real, version integer default 1, seq integer default 0);
        create table if not exists tasks(id integer primary key, book text, n integer, role text,
          label text, goal text, inputs text, deps text, started real, ended real, state text,
          output text, usage text, seq integer, attempt_id integer, stage text,
          input_hash text, request_key text, selected_path integer default 0);
        create index if not exists bybook on tasks(book,n,label);
        create table if not exists trace_inputs(task integer primary key, payload blob not null);
        create table if not exists trace_events(id integer primary key,task integer not null,at real,kind text,data text);
        create index if not exists trace_by_task on trace_events(task,id);
        create table if not exists chapters(book text,n integer,title text,volume text,body text,
          size integer,memory text,version integer,attempt_id integer,primary key(book,n));
        create table if not exists chapter_attempts(id integer primary key,book text not null,n integer not null,
          ordinal integer not null,parent_id integer,state text not null,reason text default '',
          selected integer default 0,created real,updated real,unique(book,n,ordinal));
        create table if not exists chapter_versions(id integer primary key,book text not null,n integer not null,
          version integer not null,attempt_id integer not null,title text,volume text,body text not null,
          body_sha text not null,memory text not null,created real,unique(book,n,version));
        create table if not exists quality_issues(id text primary key,book text not null,n integer,
          attempt_id integer,candidate_task_id integer,task_id integer,type text not null,
          severity text not null,quote text default '',start_offset integer,end_offset integer,
          claim text not null,minimal_fix text default '',must_preserve text default '[]',
          confidence text default 'medium',status text default 'open',created real);
        create table if not exists story_events(id integer primary key,book text not null,chapter integer not null,
          attempt_id integer,version_id integer,kind text not null,subject text not null,predicate text not null,
          value text not null,holder text default '',valid_from integer not null,valid_to integer,
          evidence_quote text not null,evidence_start integer not null,evidence_end integer not null,created real);
        create table if not exists thread_events(id integer primary key,book text not null,chapter integer not null,
          attempt_id integer,version_id integer,thread_key text not null,action text not null,
          title text default '',kind text default 'promise',must_payoff integer default 0,
          due_from integer,due_to integer,evidence_quote text not null,evidence_start integer not null,
          evidence_end integer not null,note text default '',created real);
        create table if not exists memory_summaries(id integer primary key,book text not null,
          kind text not null,from_chapter integer not null,to_chapter integer not null,
          version integer not null default 1,content text not null,source_hash text not null,
          created real not null,unique(book,kind,from_chapter,to_chapter,version));
        create table if not exists memory_entities(book text not null,entity_key text not null,
          name text not null,aliases text not null default '[]',entity_type text not null default '实体',
          identity text not null default '',state text not null default '{}',
          first_chapter integer not null,last_chapter integer not null,updated real not null,
          primary key(book,entity_key));
        create table if not exists character_profiles(id text primary key,book text not null,
          entity_key text not null,name text not null,aliases text not null default '[]',
          role_type text not null default 'supporting',importance integer not null default 3,
          identity text not null default '',personality text not null default '',
          background text not null default '',goals text not null default '',
          secrets text not null default '',abilities text not null default '',
          attributes text not null default '{}',speech text not null default '{}',
          record_state text not null default 'confirmed',activity_mode text not null default 'auto',
          activity_reason text not null default '',is_archived integer not null default 0,
          last_active_chapter integer,last_spoken_chapter integer,next_planned_chapter integer,
          first_chapter integer not null default 0,created_chapter integer not null default 0,
          consecutive_active integer not null default 0,
          directive_chapter integer,directive_note text not null default '',
          voice_locked integer not null default 0,locked_fields text not null default '[]',
          version integer not null default 1,source text not null default 'manual',
          created real not null,updated real not null,unique(book,entity_key));
        create table if not exists character_relationships(id text primary key,book text not null,
          from_character text not null,to_character text,target_name text not null default '',
          relation_type text not null default '',public_attitude text not null default '',
          private_attitude text not null default '',address_term text not null default '',
          status text not null default 'active',valid_from integer,valid_to integer,
          evidence_quote text not null default '',created real not null,updated real not null);
        create table if not exists character_activity(id integer primary key autoincrement,
          book text not null,character_id text not null,chapter integer not null,
          kind text not null,source text not null default 'archive',
          evidence_quote text not null default '',evidence_start integer,evidence_end integer,
          attempt_id text default '',created real not null);
        create table if not exists character_profile_revisions(id integer primary key autoincrement,
          book text not null,character_id text not null,version integer not null,
          action text not null,snapshot text not null,source text not null default 'manual',
          actor text not null default 'user',effective_chapter integer,
          status text not null default 'applied',created real not null,applied_at real);
        create table if not exists extensions(id text primary key,kind text not null,name text not null,
          description text default '',enabled integer default 1,source_url text default '',
          config text not null default '{}',created real,updated real);
        create table if not exists extension_tools(id text primary key,extension_id text not null,
          name text not null,description text default '',schema text not null default '{}',
          enabled integer default 1,approved integer default 0,discovered real);
        create table if not exists extension_calls(id integer primary key,extension_id text,
          tool text not null,book text,role text,args text default '',result text default '',
          state text not null,error text default '',started real,ended real);
        create table if not exists model_profiles(id text primary key,name text not null,
          format text not null default 'openai',url text not null,model text not null,
          max_tokens integer default 0,streaming integer default 1,
          input_price real default 0,output_price real default 0,created real,updated real);
        create table if not exists model_role_routes(role text primary key,
          profile_id text not null,updated real);
        create table if not exists app_settings(key text primary key,value text not null,updated real);
        """)
        def column(table, name, ddl):
            if not any(row["name"] == name for row in c.execute(f"pragma table_info({table})")):
                c.execute(f"alter table {table} add column {name} {ddl}")

        for name, ddl in (
            ("attempt_id", "integer"),
            ("stage", "text"),
            ("input_hash", "text"),
            ("request_key", "text"),
            ("selected_path", "integer default 0"),
        ):
            column("tasks", name, ddl)
        column("chapters", "attempt_id", "integer")
        column("memory_entities", "character_id", "text default ''")
        column(
            "character_profiles",
            "first_chapter",
            "integer not null default 0",
        )
        column("chapter_attempts", "failure_fingerprint", "text default ''")
        column("tasks", "model", "text default ''")
        c.execute(
            "create unique index if not exists task_request_key on tasks(request_key) where request_key is not null"
        )
        c.execute("create index if not exists attempt_bybook on chapter_attempts(book,n,ordinal)")
        c.execute("create index if not exists version_bybook on chapter_versions(book,n,version)")
        c.execute("create index if not exists issue_bybook on quality_issues(book,n,attempt_id)")
        c.execute("create index if not exists state_bybook on story_events(book,chapter)")
        c.execute("create index if not exists state_subject_bybook on story_events(book,subject,chapter)")
        c.execute("create index if not exists state_holder_bybook on story_events(book,holder,chapter)")
        c.execute("create index if not exists thread_bybook on thread_events(book,chapter)")
        c.execute("create index if not exists summary_bybook on memory_summaries(book,kind,to_chapter,version)")
        c.execute("create index if not exists entity_bybook on memory_entities(book,last_chapter)")
        c.execute(
            "create index if not exists character_bybook on character_profiles(book,name)"
        )
        c.execute(
            "create index if not exists character_activity_bybook on character_activity(book,character_id,chapter)"
        )
        c.execute(
            "create index if not exists character_relation_bybook on character_relationships(book,from_character)"
        )
        c.execute(
            "create index if not exists character_revision_bybook on character_profile_revisions(book,character_id,version)"
        )
        c.execute("create index if not exists extension_tools_byid on extension_tools(extension_id)")
        c.execute("create index if not exists extension_calls_byid on extension_calls(extension_id,started)")
        for row in c.execute("select * from books where status='运行中'"):
            b = row["id"]
            if (
                json.loads(row["settings"])["mode"] == "在线"
                and c.execute(
                    "select 1 from tasks where book=? and state='运行中'", (b,)
                ).fetchone()
            ):
                c.execute(
                    "update books set status='待核对',reason='服务重启，模型请求回执不明，请核对后继续' where id=?",
                    (b,),
                )
                c.execute(
                    "update chapter_attempts set state='unknown',updated=? where book=? and state='active'",
                    (time.time(), b),
                )
        c.execute(
            "update tasks set state='已中断',ended=? where state='运行中'",
            (time.time(),),
        )
        # 长摘要只在 10 章弧光或完整卷边界生成；不要用临时截断摘要污染上下文的
        # 长期记忆。
        c.execute(
            """delete from memory_summaries
               where from_chapter=1 and to_chapter<10
                 and book in (
                   select id from books
                   where status not in ('已完结','本次完成')
                 )"""
        )
    import extensions

    extensions.install_defaults()
    _seed_model_profile_from_env()
    with db() as c:
        for row in c.execute("select id,settings from books"):
            settings = json.loads(row["settings"] or "{}")
            ensure_character_profiles(c, row["id"], settings)
            _refresh_character_statuses(c, row["id"], write=True)


MODEL_ROLES = [
    "总导演",
    "世界观设计师",
    "角色设计师",
    "编剧",
    "主笔作家",
    "逻辑审查员",
    "文学编辑",
    "文风润色师",
    "记忆管理员",
]
MODEL_FORMATS = [
    {"id": "openai", "name": "OpenAI 兼容"},
    {"id": "anthropic", "name": "Anthropic 原生"},
]
_model_keys = {}


def _model_url_valid(url):
    parsed = urlparse(str(url or "").strip())
    return parsed.scheme == "https" or (
        parsed.scheme == "http"
        and parsed.hostname in ("localhost", "127.0.0.1", "::1")
    )


def _model_url_local(url):
    return urlparse(str(url or "").strip()).hostname in (
        "localhost",
        "127.0.0.1",
        "::1",
    )


def _legacy_model_profile():
    if not config.get("url") or not config.get("model"):
        return None
    return {
        "id": "legacy",
        "name": "环境默认模型",
        "format": "openai",
        "url": config["url"].rstrip("/"),
        "model": config["model"],
        "max_tokens": 0,
        "streaming": True,
        "input_price": 0,
        "output_price": 0,
        "api_key": config.get("key") or "",
        "legacy": True,
    }


def _profile_secret(row):
    profile_id = row["id"]
    if profile_id in _model_keys:
        return _model_keys[profile_id]
    if row["url"].rstrip("/") == config.get("url", "").rstrip("/") and row["model"] == config.get(
        "model", ""
    ):
        return config.get("key") or ""
    return ""


def _profile_dict(row):
    item = dict(row)
    item["url"] = str(item.get("url") or "").rstrip("/")
    item["format"] = item.get("format") if item.get("format") in ("openai", "anthropic") else "openai"
    item["streaming"] = bool(item.get("streaming"))
    item["max_tokens"] = int(item.get("max_tokens") or 0)
    item["input_price"] = float(item.get("input_price") or 0)
    item["output_price"] = float(item.get("output_price") or 0)
    item["api_key"] = _profile_secret(row)
    return item


def _seed_model_profile_from_env():
    global _model_keys
    if not config.get("url") or not config.get("model"):
        return
    with db() as c:
        if c.execute("select count(*) from model_profiles").fetchone()[0]:
            return
        profile_id = "default-openai"
        now = time.time()
        c.execute(
            """insert into model_profiles(id,name,format,url,model,max_tokens,streaming,
               input_price,output_price,created,updated) values(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                profile_id,
                "环境默认模型 · " + config["model"],
                "openai",
                config["url"].rstrip("/"),
                config["model"],
                0,
                1,
                0,
                0,
                now,
                now,
            ),
        )
        c.execute(
            "insert or replace into app_settings(key,value,updated) values('default_model_profile',?,?)",
            (profile_id, now),
        )
        if config.get("key"):
            _model_keys[profile_id] = config["key"]


def _default_model_profile(c=None):
    owns = c is None
    ctx = db() if owns else contextlib.nullcontext(c)
    with ctx as conn:
        configured = conn.execute(
            "select value from app_settings where key='default_model_profile'"
        ).fetchone()
        row = None
        if configured:
            row = conn.execute(
                "select * from model_profiles where id=?", (configured["value"],)
            ).fetchone()
        if not row:
            row = conn.execute(
                "select * from model_profiles order by created,id limit 1"
            ).fetchone()
        if not row:
            return _legacy_model_profile()
        item = _profile_dict(row)
        item["legacy"] = False
        return item


def resolve_model_profile(role=""):
    with db() as c:
        if role:
            route = c.execute(
                "select profile_id from model_role_routes where role=?", (role,)
            ).fetchone()
            if route:
                row = c.execute(
                    "select * from model_profiles where id=?", (route["profile_id"],)
                ).fetchone()
                if row:
                    item = _profile_dict(row)
                    item["legacy"] = False
                    item["route"] = "role"
                    return item
        item = _default_model_profile(c)
        if item:
            item["route"] = item.get("route") or "default"
        return item


def model_settings_view():
    with db() as c:
        rows = list(c.execute("select * from model_profiles order by created,id"))
        profiles = []
        default = _default_model_profile(c)
        for row in rows:
            item = _profile_dict(row)
            item["hasKey"] = bool(item.pop("api_key", ""))
            item["isDefault"] = bool(default and default.get("id") == item["id"])
            item["roles"] = [
                r["role"]
                for r in c.execute(
                    "select role from model_role_routes where profile_id=? order by role",
                    (item["id"],),
                )
            ]
            profiles.append(item)
        routes = {
            row["role"]: row["profile_id"]
            for row in c.execute("select role,profile_id from model_role_routes")
        }
    return {
        "profiles": profiles,
        "roles": MODEL_ROLES,
        "formats": MODEL_FORMATS,
        "routes": routes,
        "default_profile_id": default["id"] if default and not default.get("legacy") else "",
        "legacy": {
            "url": config.get("url", ""),
            "model": config.get("model", ""),
            "hasKey": bool(config.get("key")),
        },
        "secretPolicy": "API Key 仅保存在当前服务进程内存，不写入数据库、输入追踪或日志；服务重启后需重新输入。",
    }


def _clean_profile_payload(p):
    name = str(p.get("name") or "").strip()
    fmt = str(p.get("format") or "openai").strip()
    url = str(p.get("url") or "").strip().rstrip("/")
    model = str(p.get("model") or "").strip()
    if not name or len(name) > 80:
        raise ValueError("请填写1到80个字符的模型配置名称")
    if fmt not in ("openai", "anthropic"):
        raise ValueError("不支持的模型接口格式")
    if not url or not _model_url_valid(url):
        raise ValueError("Base URL 必须使用 HTTPS 或本机 HTTP 地址")
    if not model or len(model) > 120:
        raise ValueError("请填写有效的模型名称")
    try:
        max_tokens = int(p.get("max_tokens") or 0)
    except (TypeError, ValueError):
        raise ValueError("输出上限必须是整数") from None
    if max_tokens < 0 or max_tokens > 200000:
        raise ValueError("输出上限应在0到200000之间，0表示使用默认值")
    try:
        input_price = float(p.get("input_price") or 0)
        output_price = float(p.get("output_price") or 0)
    except (TypeError, ValueError):
        raise ValueError("价格必须是数字") from None
    if input_price < 0 or output_price < 0:
        raise ValueError("价格不能为负数")
    return {
        "name": name,
        "format": fmt,
        "url": url,
        "model": model,
        "max_tokens": max_tokens,
        "streaming": 1 if p.get("streaming", True) else 0,
        "input_price": input_price,
        "output_price": output_price,
    }


def save_model_profile(p):
    data = _clean_profile_payload(p)
    profile_id = str(p.get("id") or "").strip()
    now = time.time()
    with db() as c:
        if profile_id:
            existing = c.execute(
                "select * from model_profiles where id=?", (profile_id,)
            ).fetchone()
            if not existing:
                raise ValueError("模型配置不存在")
            c.execute(
                """update model_profiles set name=?,format=?,url=?,model=?,max_tokens=?,
                   streaming=?,input_price=?,output_price=?,updated=? where id=?""",
                (
                    data["name"],
                    data["format"],
                    data["url"],
                    data["model"],
                    data["max_tokens"],
                    data["streaming"],
                    data["input_price"],
                    data["output_price"],
                    now,
                    profile_id,
                ),
            )
        else:
            profile_id = "mp-" + hashlib.sha1(
                f"{data['name']}:{data['model']}:{time.time_ns()}".encode()
            ).hexdigest()[:12]
            c.execute(
                """insert into model_profiles(id,name,format,url,model,max_tokens,streaming,
                   input_price,output_price,created,updated) values(?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    profile_id,
                    data["name"],
                    data["format"],
                    data["url"],
                    data["model"],
                    data["max_tokens"],
                    data["streaming"],
                    data["input_price"],
                    data["output_price"],
                    now,
                    now,
                ),
            )
        default = c.execute(
            "select value from app_settings where key='default_model_profile'"
        ).fetchone()
        if not default:
            c.execute(
                "insert or replace into app_settings(key,value,updated) values('default_model_profile',?,?)",
                (profile_id, now),
            )
    api_key = str(p.get("api_key") or "").strip()
    if p.get("clear_key"):
        _model_keys.pop(profile_id, None)
    elif api_key:
        _model_keys[profile_id] = api_key
    return model_settings_view()


def delete_model_profile(profile_id):
    with db() as c:
        row = c.execute(
            "select * from model_profiles where id=?", (profile_id,)
        ).fetchone()
        if not row:
            raise ValueError("模型配置不存在")
        c.execute("delete from model_role_routes where profile_id=?", (profile_id,))
        c.execute("delete from model_profiles where id=?", (profile_id,))
        default = c.execute(
            "select value from app_settings where key='default_model_profile'"
        ).fetchone()
        if default and default["value"] == profile_id:
            first = c.execute(
                "select id from model_profiles order by created,id limit 1"
            ).fetchone()
            c.execute(
                "insert or replace into app_settings(key,value,updated) values('default_model_profile',?,?)",
                (first["id"] if first else "", time.time()),
            )
    _model_keys.pop(profile_id, None)
    return model_settings_view()


def assign_role_model(role, profile_id):
    if role not in MODEL_ROLES:
        raise ValueError("未知角色")
    with db() as c:
        if profile_id:
            if not c.execute(
                "select 1 from model_profiles where id=?", (profile_id,)
            ).fetchone():
                raise ValueError("模型配置不存在")
            c.execute(
                """insert into model_role_routes(role,profile_id,updated) values(?,?,?)
                   on conflict(role) do update set profile_id=excluded.profile_id,updated=excluded.updated""",
                (role, profile_id, time.time()),
            )
        else:
            c.execute("delete from model_role_routes where role=?", (role,))
    return model_settings_view()


def set_default_model_profile(profile_id):
    with db() as c:
        if not c.execute(
            "select 1 from model_profiles where id=?", (profile_id,)
        ).fetchone():
            raise ValueError("模型配置不存在")
        c.execute(
            "insert or replace into app_settings(key,value,updated) values('default_model_profile',?,?)",
            (profile_id, time.time()),
        )
    return model_settings_view()


def test_model_profile(p):
    profile_id = str(p.get("id") or "").strip()
    existing = None
    if profile_id:
        with db() as c:
            row = c.execute(
                "select * from model_profiles where id=?", (profile_id,)
            ).fetchone()
            if row:
                existing = _profile_dict(row)
    merged = {**(existing or {}), **p}
    data = _clean_profile_payload(merged)
    api_key = str(p.get("api_key") or "").strip() or str(
        (existing or {}).get("api_key") or ""
    )
    if not api_key and not _model_url_local(data["url"]):
        raise ValueError("测试前请填写 API Key")
    from types import SimpleNamespace
    from engine import produce as engine_produce

    profile = {**data, "id": profile_id or "test-profile", "api_key": api_key}
    job = SimpleNamespace(
        online=True,
        b=None,
        n=0,
        role="模型连接测试",
        current_task_id=None,
        a={
            "model": data["model"],
            "words": 32,
            "maxTokens": data["max_tokens"] or 32,
            "strict": False,
        },
        creds=config.copy(),
        model_profile=profile,
    )
    usage = {}
    started = time.time()
    out = engine_produce(
        job,
        "连接测试",
        "这是一次连接测试，只回复“OK”。",
        {},
        "OK",
        False,
        lambda _: None,
        usage,
    )
    return {
        "ok": True,
        "model": data["model"],
        "format": data["format"],
        "preview": str(out)[:120],
        "usage": usage,
        "elapsedMs": round((time.time() - started) * 1000),
    }


def list_model_profile_models(p):
    """Fetch the provider model catalog with the current form's non-persisted key."""
    profile_id = str(p.get("id") or "").strip()
    existing = None
    if profile_id:
        with db() as c:
            row = c.execute(
                "select * from model_profiles where id=?", (profile_id,)
            ).fetchone()
            if row:
                existing = _profile_dict(row)
    merged = {**(existing or {}), **p}
    fmt = str(merged.get("format") or "openai").strip()
    base_url = str(merged.get("url") or "").strip().rstrip("/")
    if fmt not in ("openai", "anthropic"):
        raise ValueError("不支持的模型接口格式")
    if not base_url or not _model_url_valid(base_url):
        raise ValueError("Base URL 必须使用 HTTPS 或本机 HTTP 地址")
    api_key = str(p.get("api_key") or "").strip() or str(
        (existing or {}).get("api_key") or ""
    )
    if not api_key and not _model_url_local(base_url):
        raise ValueError("请先填写或保存 API Key，再获取模型列表")

    if fmt == "anthropic":
        for suffix in ("/messages", "/models"):
            if base_url.endswith(suffix):
                base_url = base_url[: -len(suffix)]
                break
    else:
        for suffix in ("/chat/completions", "/models"):
            if base_url.endswith(suffix):
                base_url = base_url[: -len(suffix)]
                break
    endpoint = base_url + "/models"
    headers = {"Accept": "application/json"}
    if fmt == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
        if api_key:
            headers["x-api-key"] = api_key
    elif api_key:
        headers["Authorization"] = "Bearer " + api_key
    req = urllib.request.Request(endpoint, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            raw = res.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as exc:
        raise ValueError(
            f"获取模型列表失败：模型服务返回 HTTP {exc.code}，请检查地址、格式和 API Key"
        ) from None
    except (OSError, ValueError) as exc:
        raise ValueError(f"获取模型列表失败：{type(exc).__name__}") from None
    try:
        payload = json.loads(raw or "{}")
    except json.JSONDecodeError:
        raise ValueError("模型列表接口没有返回合法 JSON") from None
    rows = (
        payload
        if isinstance(payload, list)
        else payload.get("data")
        if isinstance(payload, dict) and isinstance(payload.get("data"), list)
        else payload.get("models")
        if isinstance(payload, dict) and isinstance(payload.get("models"), list)
        else []
    )
    models = []
    for item in rows[:1000]:
        value = item.get("id") or item.get("name") if isinstance(item, dict) else item
        value = str(value or "").strip()
        if value and value not in models:
            models.append(value)
    if not models:
        raise ValueError("接口连接成功，但没有返回可用模型；仍可手动填写模型名称")
    models.sort(key=str.lower)
    return {
        "models": models,
        "count": len(models),
        "endpoint": endpoint,
        "format": fmt,
    }


SUMMARY_KEYS = ("简介", "作品简介", "内容简介", "synopsis", "summary", "description")
SUMMARY_LABELS = ("全书梗概", "故事梗概", "内容简介", "作品简介", "简介", "梗概")


def _clean_summary(value):
    text = re.sub(r"[ \t\u3000]+", " ", str(value or ""))
    text = re.sub(r"\s*\n+\s*", "\n", text).strip()
    return text


def _shorten_summary(text, limit=320):
    text = str(text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    boundary = max(cut.rfind(mark) for mark in "。！？；")
    if boundary >= int(limit * 0.62):
        cut = cut[: boundary + 1]
    return cut.rstrip("，、；： \n") + "…"


def _idea_synopsis(value):
    text = _clean_summary(value)
    if not text:
        return ""
    parts = re.findall(r"[^。！？!?]+[。！？!?]?", text)
    instructions = (
        "帮我写",
        "请写",
        "每章",
        "无需严格",
        "严格按照",
        "故事不写",
    )
    kept = [
        part.strip()
        for part in parts
        if part.strip()
        and not any(marker in part for marker in instructions)
        and not re.search(r"(?:大概|全书|总共|写)\s*\d+\s*章", part)
    ]
    return "".join(kept).strip()


def book_synopsis(settings, c, book_id):
    """Build a stable blurb from explicit metadata, outline, idea, or opening."""
    settings = settings or {}
    for key in SUMMARY_KEYS:
        value = _clean_summary(settings.get(key))
        if value:
            return _shorten_summary(value)

    outline = str(settings.get("故事大纲") or "")
    label_pattern = "|".join(re.escape(label) for label in SUMMARY_LABELS)
    for line in outline.splitlines():
        match = re.match(rf"^\s*(?:{label_pattern})\s*[:：]\s*(.+?)\s*$", line)
        if match:
            value = _clean_summary(match.group(1))
            if value:
                return _shorten_summary(value)
    for paragraph in re.split(r"\n\s*\n", outline):
        value = _clean_summary(paragraph)
        if not value or re.match(r"^书名\s*[:：]", value):
            continue
        first = value.splitlines()[0]
        if first and not re.match(rf"^(?:{label_pattern})\s*[:：]?$", first):
            return _shorten_summary(first)

    idea = _idea_synopsis(settings.get("idea"))
    if idea:
        return _shorten_summary(idea)

    row = c.execute(
        "select body from chapters where book=? order by n limit 1", (book_id,)
    ).fetchone()
    if row:
        opening = re.sub(r"\s+", "", str(row["body"] or "")).strip()
        if opening:
            return _shorten_summary(opening, 180)
    return "这部作品尚未填写简介，开始阅读即可进入故事。"


def _book_tags(settings):
    values = []
    for key in ("小说题材", "世界风格", "剧情流派", "故事氛围"):
        raw = settings.get(key)
        items = raw if isinstance(raw, list) else [raw] if raw else []
        for item in items:
            text = str(item or "").strip()
            if text and text != "自动" and text not in values:
                values.append(text)
    return values


COVER_MOTIFS = ("gate", "forge", "field", "orbit", "city", "ink")


def book_cover(title, settings):
    """Return a compact recipe for deterministic, offline book covers."""
    settings = settings or {}
    tags = _book_tags(settings)
    haystack = " ".join([str(title or ""), *tags]).lower()
    if any(
        word in haystack
        for word in (
            "末日",
            "废土",
            "诡异",
            "恐怖",
            "丧尸",
            "克苏鲁",
            "无限流",
            "副本",
            "代位",
        )
    ):
        motif = "gate"
    elif any(
        word in haystack
        for word in ("玄幻", "仙侠", "武侠", "东方玄幻", "升级流", "器道")
    ):
        motif = "forge"
    elif any(
        word in haystack
        for word in ("历史", "古代", "种田", "穿越", "架空", "农庄")
    ):
        motif = "field"
    elif any(word in haystack for word in ("科幻", "赛博", "星际", "太空")):
        motif = "orbit"
    elif any(word in haystack for word in ("都市", "悬疑", "奇", "城", "来信")):
        motif = "city"
    else:
        motif = "ink"
    label = " · ".join(tags[:2]) if tags else "长篇小说"
    seed = sum(ord(char) for char in str(title or "")) % 4
    return {"motif": motif, "label": label, "seed": seed}


CHARACTER_ROLE_TYPES = (
    "protagonist",
    "antagonist",
    "core",
    "supporting",
    "minor",
    "cameo",
)
CHARACTER_ACTIVITY_MODES = ("auto", "pinned", "paused")
CHARACTER_RECORD_STATES = ("draft", "confirmed")
CHARACTER_ACTIVITY_KINDS = ("planned", "present", "spoke", "mentioned", "status")
CHARACTER_RECENT_WINDOW = max(1, int(os.getenv("MOXU_CHARACTER_RECENT_WINDOW", "3")))
CHARACTER_LOOKAHEAD_WINDOW = max(
    1, int(os.getenv("MOXU_CHARACTER_LOOKAHEAD_WINDOW", "3"))
)


def _json_value(raw, default):
    if isinstance(raw, (dict, list)):
        return raw
    try:
        value = json.loads(raw or "")
        return value if isinstance(value, type(default)) else default
    except (TypeError, json.JSONDecodeError):
        return default


def _text_value(value, limit=400):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _text_list(value, limit=30, each=80):
    if isinstance(value, str):
        parts = re.split(r"[\n,，、;；]+", value)
    elif isinstance(value, list):
        parts = value
    else:
        parts = []
    result = []
    for item in parts:
        text = _text_value(item, each)
        if text and text not in result:
            result.append(text)
        if len(result) >= limit:
            break
    return result


def _character_key(name):
    return re.sub(r"[\s　]+", "", str(name or "")).lower()[:100]


def _clean_character_speech(raw):
    raw = raw if isinstance(raw, dict) else {}
    catchphrases = []
    catch_raw = raw.get("catchphrases") or []
    if isinstance(catch_raw, str):
        catch_raw = re.split(r"[\n；;]+", catch_raw)
    for item in catch_raw:
        if isinstance(item, str):
            parts = [part.strip() for part in item.split("|")]
            text = parts[0] if parts else ""
            trigger = parts[1] if len(parts) > 1 else ""
            try:
                cooldown = int(parts[2]) if len(parts) > 2 else 2
            except ValueError:
                cooldown = 2
        elif isinstance(item, dict):
            text = item.get("text") or item.get("台词") or ""
            trigger = item.get("trigger") or item.get("触发") or ""
            try:
                cooldown = int(item.get("cooldown_chapters") or item.get("冷却章节") or 2)
            except (TypeError, ValueError):
                cooldown = 2
        else:
            continue
        text = _text_value(text, 100)
        if text:
            catchphrases.append(
                {
                    "text": text,
                    "trigger": _text_value(trigger, 80),
                    "cooldown_chapters": max(0, min(20, cooldown)),
                }
            )
        if len(catchphrases) >= 12:
            break

    def remarks(value, first, second):
        result = []
        if isinstance(value, dict):
            items = [
                {first: key, second: val}
                for key, val in value.items()
                if str(key).strip() and str(val).strip()
            ]
        elif isinstance(value, list):
            items = value
        elif isinstance(value, str):
            items = []
            for line in re.split(r"[\n；;]+", value):
                if "=" in line:
                    a, b = line.split("=", 1)
                elif ":" in line:
                    a, b = line.split(":", 1)
                elif "：" in line:
                    a, b = line.split("：", 1)
                else:
                    continue
                items.append({first: a.strip(), second: b.strip()})
        else:
            items = []
        for item in items:
            if not isinstance(item, dict):
                continue
            a = _text_value(item.get(first) or item.get("对象") or item.get("情绪"), 70)
            b = _text_value(
                item.get(second) or item.get("称呼") or item.get("表现"), 180
            )
            if a and b:
                result.append({first: a, second: b})
            if len(result) >= 20:
                break
        return result

    sample_raw = raw.get("sample_lines") or raw.get("示例台词") or []
    if isinstance(sample_raw, str):
        sample_raw = re.split(r"[\n；;]+", sample_raw)

    return {
        "register": _text_value(raw.get("register") or raw.get("语域"), 80),
        "summary": _text_value(raw.get("summary") or raw.get("说话总结"), 300),
        "tempo": _text_value(raw.get("tempo") or raw.get("语速节奏"), 160),
        "sentence_style": _text_value(
            raw.get("sentence_style") or raw.get("句法习惯"), 240
        ),
        "conflict_strategy": _text_value(
            raw.get("conflict_strategy") or raw.get("冲突策略"), 240
        ),
        "strategies": _text_list(raw.get("strategies") or raw.get("策略"), 12, 50),
        "favorite_words": _text_list(
            raw.get("favorite_words") or raw.get("常用词"), 30, 40
        ),
        "occupational_terms": _text_list(
            raw.get("occupational_terms") or raw.get("职业词"), 30, 40
        ),
        "forbidden_words": _text_list(
            raw.get("forbidden_words") or raw.get("语言禁区"), 30, 50
        ),
        "sample_lines": _text_list(sample_raw, 5, 120),
        "catchphrases": catchphrases,
        "address_terms": remarks(
            raw.get("address_terms") or raw.get("称呼方式"),
            "target",
            "term",
        ),
        "emotion_leaks": remarks(
            raw.get("emotion_leaks") or raw.get("情绪泄漏"),
            "emotion",
            "behavior",
        ),
    }


def _clean_character_attributes(raw):
    raw = raw if isinstance(raw, dict) else {}
    custom = []
    value = raw.get("custom") or raw.get("custom_attributes") or []
    if isinstance(value, dict):
        value = [{"label": key, "value": val} for key, val in value.items()]
    if isinstance(value, list):
        for item in value:
            if not isinstance(item, dict):
                continue
            label = _text_value(item.get("label") or item.get("名称"), 40)
            text = _text_value(item.get("value") or item.get("内容"), 240)
            if label and text:
                custom.append({"label": label, "value": text})
            if len(custom) >= 20:
                break
    return {
        "age": _text_value(raw.get("age"), 40),
        "gender": _text_value(raw.get("gender"), 40),
        "occupation": _text_value(raw.get("occupation"), 100),
        "faction": _text_value(raw.get("faction"), 100),
        "appearance": _text_value(raw.get("appearance"), 400),
        "values": _text_value(raw.get("values"), 300),
        "public_goal": _text_value(raw.get("public_goal"), 300),
        "private_goal": _text_value(raw.get("private_goal"), 300),
        "relationship_summary": _text_value(raw.get("relationship_summary"), 500),
        "fear": _text_value(raw.get("fear"), 300),
        "flaw": _text_value(raw.get("flaw"), 300),
        "taboo": _text_value(raw.get("taboo"), 400),
        "limits": _text_value(raw.get("limits"), 400),
        "custom": custom,
    }


def _normalize_character_input(payload, existing=None):
    old = _profile_row_dict(existing) if existing else {}
    raw = payload if isinstance(payload, dict) else {}

    def pick(key, fallback="", limit=1000):
        value = raw.get(key)
        if value is None:
            value = old.get(key, fallback)
        return _text_value(value, limit)

    name = pick("name", old.get("name", ""), 40)
    if not name:
        raise ValueError("人物姓名不能为空")
    aliases = _text_list(
        raw.get("aliases") if raw.get("aliases") is not None else old.get("aliases", []),
        20,
        40,
    )
    aliases = [item for item in aliases if item and item != name][:20]
    role_type = pick("role_type", "supporting", 30)
    if role_type not in CHARACTER_ROLE_TYPES:
        role_type = "supporting"
    try:
        importance = int(raw.get("importance", old.get("importance", 3)))
    except (TypeError, ValueError):
        importance = 3
    importance = max(1, min(5, importance))
    record_state = pick("record_state", "confirmed", 20)
    if record_state not in CHARACTER_RECORD_STATES:
        record_state = "confirmed"
    activity_mode = pick("activity_mode", "auto", 20)
    if activity_mode not in CHARACTER_ACTIVITY_MODES:
        activity_mode = "auto"
    attributes = _clean_character_attributes(
        raw.get("attributes") if isinstance(raw.get("attributes"), dict) else old.get("attributes", {})
    )
    speech = _clean_character_speech(
        raw.get("speech") if isinstance(raw.get("speech"), dict) else old.get("speech", {})
    )
    identity = pick("identity", old.get("identity", ""), 500)
    if not identity:
        identity = " · ".join(
            filter(None, [attributes.get("occupation"), attributes.get("faction")])
        )[:500]
    goals = pick("goals", old.get("goals", ""), 800)
    if not goals:
        goals = "；".join(
            filter(
                None,
                [
                    attributes.get("public_goal"),
                    attributes.get("private_goal"),
                ],
            )
        )[:800]
    locked = _text_list(
        raw.get("locked_fields")
        if raw.get("locked_fields") is not None
        else old.get("locked_fields", []),
        30,
        40,
    )
    if "voice_locked" in raw:
        if raw.get("voice_locked") and "speech" not in locked:
            locked.append("speech")
        elif not raw.get("voice_locked"):
            locked = [item for item in locked if item != "speech"]
    return {
        "entity_key": _character_key(name),
        "name": name,
        "aliases": aliases,
        "role_type": role_type,
        "importance": importance,
        "identity": identity,
        "personality": pick("personality", old.get("personality", ""), 800),
        "background": pick("background", old.get("background", ""), 1200),
        "goals": goals,
        "secrets": pick("secrets", old.get("secrets", ""), 1000),
        "abilities": pick("abilities", old.get("abilities", ""), 1000),
        "attributes": attributes,
        "speech": speech,
        "record_state": record_state,
        "activity_mode": activity_mode,
        "is_archived": 1
        if raw.get("is_archived", old.get("is_archived", 0))
        else 0,
        "voice_locked": 1 if "speech" in locked or raw.get("voice_locked") else 0,
        "locked_fields": locked,
        "source": pick("source", old.get("source", "manual"), 40) or "manual",
    }


def _profile_row_dict(row):
    if not row:
        return {}
    item = dict(row)
    item["aliases"] = _json_value(item.get("aliases"), [])
    item["attributes"] = _json_value(item.get("attributes"), {})
    item["speech"] = _json_value(item.get("speech"), {})
    item["locked_fields"] = _json_value(item.get("locked_fields"), [])
    for key in (
        "importance",
        "is_archived",
        "voice_locked",
        "version",
        "created_chapter",
        "consecutive_active",
    ):
        item[key] = int(item.get(key) or 0)
    for key in (
        "last_active_chapter",
        "last_spoken_chapter",
        "next_planned_chapter",
        "directive_chapter",
    ):
        item[key] = int(item[key]) if item.get(key) is not None else None
    return item


def _character_frontier(c, b):
    done = int(
        c.execute("select count(*) from chapters where book=?", (b,)).fetchone()[0]
    )
    active_n = c.execute(
        """select max(n) from chapter_attempts
           where book=? and state in ('active','unknown')""",
        (b,),
    ).fetchone()[0]
    row = c.execute("select status from books where id=?", (b,)).fetchone()
    status = row["status"] if row else ""
    next_chapter = max(1, done + 1)
    if active_n is not None:
        return int(active_n), max(int(active_n) + 1, next_chapter)
    if status in ("已完结", "本次完成") and done:
        return done, done + 1
    return next_chapter, next_chapter


def _refresh_character_statuses(c, b, chapter=None, write=True):
    frontier, next_chapter = _character_frontier(c, b)
    book_status = c.execute(
        "select status from books where id=?", (b,)
    ).fetchone()
    completed = bool(
        book_status and book_status["status"] in ("已完结", "本次完成")
    )
    plan_floor = next_chapter if completed else frontier
    view_chapter = int(chapter or frontier)
    rows = list(
        c.execute(
            """select * from character_profiles where book=?
               order by case role_type
                 when 'protagonist' then 0
                 when 'antagonist' then 1
                 when 'core' then 2
                 when 'supporting' then 3
                 when 'minor' then 4
                 else 5 end, created,name""",
            (b,),
        )
    )
    if not rows:
        return []
    activity_floor = max(0, min(frontier, view_chapter) - CHARACTER_RECENT_WINDOW)
    activity_rows = {
        row["id"]: row
        for row in c.execute(
            """select id,character_id,chapter,kind,evidence_quote,created
               from character_activity where book=? and chapter>=?
               order by chapter desc,id desc""",
            (b, activity_floor),
        )
    }
    for row in c.execute(
        """select a.id,a.character_id,a.chapter,a.kind,a.evidence_quote,a.created
           from character_activity a
           where a.book=? and a.kind in ('present','spoke','mentioned')
             and a.chapter=(
               select max(b.chapter) from character_activity b
               where b.book=a.book and b.character_id=a.character_id
                 and b.kind in ('present','spoke','mentioned')
             )""",
        (b,),
    ):
        activity_rows[row["id"]] = row
    activities = sorted(
        activity_rows.values(),
        key=lambda item: (item["chapter"] or 0, item["id"]),
        reverse=True,
    )
    by_character = {}
    for activity in activities:
        by_character.setdefault(activity["character_id"], []).append(activity)
    now = time.time()
    result = []
    for row in rows:
        item = _profile_row_dict(row)
        acts = by_character.get(item["id"], [])
        actual = [a for a in acts if a["kind"] in ("present", "spoke", "mentioned")]
        actual_chapters = sorted(
            {int(a["chapter"]) for a in actual if a["chapter"] is not None},
            reverse=True,
        )
        planned_chapters = sorted(
            {
                int(a["chapter"])
                for a in acts
                if a["kind"] == "planned"
                and a["chapter"] is not None
                and int(a["chapter"]) >= plan_floor
            }
        )
        last_active = max(actual_chapters) if actual_chapters else None
        spoken = [
            int(a["chapter"])
            for a in acts
            if a["kind"] == "spoke" and a["chapter"] is not None
        ]
        last_spoken = max(spoken) if spoken else None
        next_planned = planned_chapters[0] if planned_chapters else None
        directive = item.get("directive_chapter")
        if directive and directive >= frontier:
            next_planned = min(next_planned or directive, directive)
        consecutive = 0
        if actual_chapters:
            cursor = actual_chapters[0]
            present_set = set(actual_chapters)
            while cursor in present_set:
                consecutive += 1
                cursor -= 1
        if item["is_archived"]:
            status = "archived"
            reason = item.get("activity_reason") or "作者归档"
            if not reason.startswith("作者归档"):
                reason = "作者归档"
        elif item["activity_mode"] == "paused":
            status, reason = "inactive", "作者暂停使用"
        elif item["activity_mode"] == "pinned":
            status, reason = "active", "作者固定活跃"
        elif directive and directive >= frontier:
            status, reason = "active", f"已安排第 {directive} 章出场"
        elif planned_chapters and planned_chapters[0] <= plan_floor + CHARACTER_LOOKAHEAD_WINDOW - 1:
            status, reason = "active", f"第 {planned_chapters[0]} 章计划出场"
        elif last_active is not None and frontier - last_active <= CHARACTER_RECENT_WINDOW:
            status, reason = "active", f"第 {last_active} 章有活动"
        elif (
            last_active is None
            and item["created_chapter"]
            and view_chapter - item["created_chapter"] <= 2
        ):
            status, reason = "active", "新建待安排"
        else:
            status = "inactive"
            if last_active:
                reason = f"已连续 {max(1, frontier - last_active - 1)} 章未活跃"
            else:
                reason = "尚未安排出场"
        if write:
            c.execute(
                """update character_profiles set activity_reason=?,last_active_chapter=?,
                   last_spoken_chapter=?,next_planned_chapter=?,consecutive_active=?
                   where id=? and book=?""",
                (
                    reason,
                    last_active,
                    last_spoken,
                    next_planned,
                    consecutive,
                    item["id"],
                    b,
                ),
            )
        item.update(
            activity_status=status,
            activity_reason=reason,
            last_active_chapter=last_active,
            last_spoken_chapter=last_spoken,
            next_planned_chapter=next_planned,
            consecutive_active=consecutive,
        )
        current_chapters = {
            int(a["chapter"])
            for a in acts
            if a["chapter"] is not None and a["kind"] in ("planned", "present", "spoke")
        }
        if directive == view_chapter:
            current_chapters.add(view_chapter)
        item["context_tier"] = (
            "excluded"
            if status in ("inactive", "archived")
            else "full"
            if view_chapter in current_chapters
            else "compact"
        )
        item["activity_updated"] = (
            max((a["created"] or 0 for a in acts), default=item.get("updated") or now)
        )
        result.append(item)
    return result


def _character_summary(item):
    speech = item.get("speech") or {}
    return {
        "id": item["id"],
        "book": item["book"],
        "name": item["name"],
        "aliases": item.get("aliases") or [],
        "role_type": item.get("role_type") or "supporting",
        "importance": item.get("importance") or 3,
        "identity": item.get("identity") or "",
        "personality": item.get("personality") or "",
        "record_state": item.get("record_state") or "confirmed",
        "activity_mode": item.get("activity_mode") or "auto",
        "activity_status": item.get("activity_status") or "inactive",
        "activity_reason": item.get("activity_reason") or "",
        "is_archived": bool(item.get("is_archived")),
        "last_active_chapter": item.get("last_active_chapter"),
        "last_spoken_chapter": item.get("last_spoken_chapter"),
        "next_planned_chapter": item.get("next_planned_chapter"),
        "created_chapter": item.get("created_chapter") or 0,
        "consecutive_active": item.get("consecutive_active") or 0,
        "directive_chapter": item.get("directive_chapter"),
        "context_tier": item.get("context_tier") or "excluded",
        "voice_summary": {
            "register": speech.get("register") or "",
            "summary": speech.get("summary") or "",
            "strategies": (speech.get("strategies") or [])[:4],
            "favorite_words": (speech.get("favorite_words") or [])[:6],
        },
        "version": item.get("version") or 1,
        "source": item.get("source") or "manual",
        "updated": item.get("updated"),
    }


def character_profile_summaries(c, b, chapter=None):
    return [
        _character_summary(item)
        for item in _refresh_character_statuses(c, b, chapter, write=False)
    ]


def _profile_snapshot(c, b, profile_id):
    row = c.execute(
        "select * from character_profiles where id=? and book=?", (profile_id, b)
    ).fetchone()
    if not row:
        raise ValueError("人物档案不存在")
    return _profile_row_dict(row)


def _write_character_revision(
    c,
    b,
    profile_id,
    version,
    action,
    source="manual",
    actor="user",
    effective_chapter=None,
):
    snapshot = _profile_snapshot(c, b, profile_id)
    now = time.time()
    c.execute(
        """insert into character_profile_revisions(book,character_id,version,action,
           snapshot,source,actor,effective_chapter,status,created,applied_at)
           values(?,?,?,?,?,?,?,?,'applied',?,?)""",
        (
            b,
            profile_id,
            version,
            action,
            dump(snapshot),
            source,
            actor,
            effective_chapter,
            now,
            now,
        ),
    )
    return snapshot


def _bump_book_character_seq(c, b):
    c.execute(
        "update books set seq=seq+1,updated=? where id=?", (time.time(), b)
    )


def _insert_profile_row(c, b, clean, *, created_chapter=None, created=None):
    profile_id = "chr-" + uuid.uuid4().hex[:12]
    now = created or time.time()
    c.execute(
        """insert into character_profiles(id,book,entity_key,name,aliases,role_type,
           importance,identity,personality,background,goals,secrets,abilities,
           attributes,speech,record_state,activity_mode,activity_reason,is_archived,
           created_chapter,directive_chapter,directive_note,voice_locked,locked_fields,
           version,source,created,updated)
           values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            profile_id,
            b,
            clean["entity_key"],
            clean["name"],
            dump(clean["aliases"]),
            clean["role_type"],
            clean["importance"],
            clean["identity"],
            clean["personality"],
            clean["background"],
            clean["goals"],
            clean["secrets"],
            clean["abilities"],
            dump(clean["attributes"]),
            dump(clean["speech"]),
            clean["record_state"],
            clean["activity_mode"],
            "新建待安排",
            clean["is_archived"],
            int(created_chapter or 0),
            clean.get("directive_chapter"),
            clean.get("directive_note") or "",
            clean["voice_locked"],
            dump(clean["locked_fields"]),
            1,
            clean["source"],
            now,
            now,
        ),
    )
    return profile_id


def _person_from_raw(item):
    if isinstance(item, str):
        text = item.strip()
        parts = re.split(r"[，,：:]", text, maxsplit=1)
        item = {
            "姓名": parts[0].strip() if parts else "",
            "身份": parts[1].strip() if len(parts) > 1 else "",
        }
    if not isinstance(item, dict):
        return {}
    name = item.get("姓名") or item.get("name") or ""
    if not name:
        return {}
    speech_raw = (
        item.get("speech")
        if isinstance(item.get("speech"), dict)
        else item.get("说话档案")
        if isinstance(item.get("说话档案"), dict)
        else {}
    )
    if not speech_raw:
        speech_raw = {
            "register": item.get("语域") or item.get("register"),
            "tempo": item.get("语速节奏") or item.get("tempo"),
            "sentence_style": item.get("句法习惯") or item.get("sentence_style"),
            "conflict_strategy": item.get("冲突策略") or item.get("conflict_strategy"),
            "favorite_words": item.get("常用词") or item.get("favorite_words"),
            "occupational_terms": item.get("职业词") or item.get("occupational_terms"),
            "catchphrases": item.get("口头禅") or item.get("catchphrases"),
            "forbidden_words": item.get("语言禁区") or item.get("forbidden_words"),
            "sample_lines": item.get("示例台词") or item.get("sample_lines"),
            "address_terms": item.get("称呼方式") or item.get("address_terms"),
            "emotion_leaks": item.get("情绪泄漏") or item.get("emotion_leaks"),
        }
    attrs = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}
    return {
        "姓名": str(name),
        "身份": item.get("身份") or item.get("identity") or "",
        "性格": item.get("性格") or item.get("personality") or "",
        "动机": item.get("动机") or item.get("motivation") or attrs.get("public_goal") or "",
        "关系": item.get("关系") or item.get("relationships") or "",
        "背景": item.get("来历") or item.get("背景") or item.get("background") or "",
        "秘密": item.get("秘密") or item.get("秘密") or item.get("secrets") or "",
        "能力": item.get("能力") or item.get("abilities") or "",
        "角色定位": item.get("角色定位") or item.get("role_type") or "",
        "别名": item.get("别名") or item.get("aliases") or [],
        "语音": speech_raw,
        "附加属性": attrs,
    }


def _clean_person_profile(person, source="manual", record_state="confirmed"):
    role_map = {
        "主角": "protagonist",
        "主人公": "protagonist",
        "反派": "antagonist",
        "核心角色": "core",
        "核心配角": "core",
        "配角": "supporting",
        "次要人物": "minor",
        "临时人物": "cameo",
    }
    role = str(person.get("角色定位") or "supporting").strip()
    role = role_map.get(role, role)
    payload = {
        "name": person.get("姓名"),
        "aliases": person.get("别名"),
        "role_type": role,
        "identity": person.get("身份"),
        "personality": person.get("性格"),
        "background": person.get("背景"),
        "goals": person.get("动机"),
        "secrets": person.get("秘密"),
        "abilities": person.get("能力"),
        "attributes": {
            **(person.get("附加属性") or {}),
            "relationship_summary": person.get("关系") or "",
        },
        "speech": person.get("语音") or {},
        "record_state": record_state,
        "source": source,
    }
    return _normalize_character_input(payload)


def _link_profile_entities(c, b, profile):
    names = [profile["name"], *(profile.get("aliases") or [])]
    for name in names:
        c.execute(
            """update memory_entities set character_id=?
               where book=? and entity_key=?""",
            (profile["id"], b, _entity_key(name)),
        )


_INVALID_MIGRATED_NAMES = {
    "身份",
    "性格",
    "动机",
    "关系",
    "背景",
    "秘密",
    "能力",
    "弱点",
    "欲望",
    "恐惧",
    "底线",
    "语域",
    "语速节奏",
    "句法习惯",
    "冲突策略",
    "常用词",
    "职业词",
    "口头禅",
    "语言禁区",
    "示例台词",
    "代表台词",
    "称呼方式",
    "情绪泄漏",
    "说话习惯",
    "说话风格",
    "角色定位",
    "人物定位",
    "角色属性",
}


def _repair_character_profiles(c, b):
    """Repair partial migrations without touching user-created profiles."""
    for entity in list(
        c.execute(
            """select entity_key from memory_entities
               where book=? and entity_type='人物'""",
            (b,),
        )
    ):
        if str(entity["entity_key"] or "").strip() in _INVALID_MIGRATED_NAMES:
            c.execute(
                """delete from memory_entities
                   where book=? and entity_type='人物' and entity_key=?""",
                (b, entity["entity_key"]),
            )
    for row in list(
        c.execute(
            """select * from character_profiles
               where book=? and source like 'migration%'""",
            (b,),
        )
    ):
        name = str(row["name"] or "").strip()
        if name not in _INVALID_MIGRATED_NAMES:
            continue
        used = c.execute(
            """select 1 from character_activity
               where book=? and character_id=? and source<>'migration'
               limit 1""",
            (b, row["id"]),
        ).fetchone()
        entity = c.execute(
            "select 1 from memory_entities where book=? and entity_key=?",
            (b, row["entity_key"]),
        ).fetchone()
        if used or entity:
            continue
        c.execute(
            """delete from character_relationships
               where book=? and (from_character=? or to_character=?)""",
            (b, row["id"], row["id"]),
        )
        for table in ("character_activity", "character_profile_revisions"):
            c.execute(
                f"delete from {table} where book=? and character_id=?",
                (b, row["id"]),
            )
        c.execute(
            "delete from character_profiles where id=? and book=?",
            (row["id"], b),
        )
    for entity in c.execute(
        """select * from memory_entities
           where book=? and entity_type='人物' order by last_chapter desc""",
        (b,),
    ):
        profile = c.execute(
            "select * from character_profiles where book=? and entity_key=?",
            (b, entity["entity_key"]),
        ).fetchone()
        if not profile:
            continue
        c.execute(
            """update memory_entities set character_id=?
               where book=? and entity_key=?""",
            (profile["id"], b, entity["entity_key"]),
        )
        c.execute(
            """update character_profiles set
               first_chapter=case when first_chapter=0 then ? else first_chapter end
               where id=? and book=?""",
            (entity["first_chapter"], profile["id"], b),
        )
        exists = c.execute(
            """select 1 from character_activity
               where book=? and character_id=? limit 1""",
            (b, profile["id"]),
        ).fetchone()
        if not exists:
            c.execute(
                """insert into character_activity(book,character_id,chapter,kind,
                   source,evidence_quote,created) values(?,?,?,'mentioned',
                   'migration',?,?)""",
                (
                    b,
                    profile["id"],
                    int(entity["last_chapter"] or 1),
                    "由既有实体索引回填",
                    time.time(),
                ),
            )
    _refresh_character_statuses(c, b, write=True)


def ensure_character_profiles(c, b, settings=None):
    count = c.execute(
        "select count(*) from character_profiles where book=?", (b,)
    ).fetchone()[0]
    if count:
        _repair_character_profiles(c, b)
        return
    if settings is None:
        row = c.execute("select settings from books where id=?", (b,)).fetchone()
        settings = json.loads(row["settings"] or "{}") if row else {}
    settings = settings or {}
    raw_cast = []
    manual = str(settings.get("人物设定") or "").strip()
    source = "migration"
    record_state = "draft"
    try:
        if (
            manual
            and str(settings.get("人物来源") or "人工填写") == "人工填写"
        ):
            from engine import manual_cast_contract

            raw_cast = manual_cast_contract(
                manual, settings
            ).get("人物", [])
            source, record_state = "migration_manual", "confirmed"
        elif isinstance(settings.get("characters"), list):
            raw_cast = [
                x
                for x in settings["characters"]
                if isinstance(x, dict) and (x.get("name") or x.get("姓名"))
            ]
            source, record_state = "migration_cast", "confirmed"
    except Exception:
        raw_cast = []
    seen = set()
    actual_first, _ = _character_frontier(c, b)
    for index, item in enumerate(raw_cast[:40]):
        person = _person_from_raw(item)
        if not person:
            continue
        if index == 0 and not person.get("角色定位"):
            person["角色定位"] = "主角"
        key = _character_key(person["姓名"])
        if not key or key in seen:
            continue
        seen.add(key)
        try:
            clean = _clean_person_profile(person, source, record_state)
        except ValueError:
            continue
        pid = _insert_profile_row(
            c, b, clean, created_chapter=1
        )
        profile = _profile_snapshot(c, b, pid)
        _link_profile_entities(c, b, profile)
        _write_character_revision(
            c, b, pid, 1, "migration", source, "system", actual_first
        )
    for entity in c.execute(
        """select * from memory_entities
           where book=? and entity_type='人物' order by last_chapter,name""",
        (b,),
    ):
        key = _entity_key(entity["name"])
        if not key or key in seen:
            continue
        state = _json_value(entity["state"], {})
        person = {
            "姓名": entity["name"],
            "身份": entity["identity"] or state.get("身份") or "",
            "性格": state.get("性格") or "",
            "动机": state.get("动机") or "",
            "关系": state.get("关系") or "",
            "别名": _json_value(entity["aliases"], []),
        }
        clean = _clean_person_profile(person, "migration_entity", "draft")
        pid = _insert_profile_row(
            c, b, clean, created_chapter=max(1, int(entity["first_chapter"] or 1))
        )
        c.execute(
            """update character_profiles set first_chapter=?,last_active_chapter=?,
               created_chapter=?,is_archived=0 where id=? and book=?""",
            (
                entity["first_chapter"],
                entity["last_chapter"],
                max(1, int(entity["first_chapter"] or 1)),
                pid,
                b,
            ),
        )
        profile = _profile_snapshot(c, b, pid)
        _link_profile_entities(c, b, profile)
        c.execute(
            """insert into character_activity(book,character_id,chapter,kind,
               source,evidence_quote,created) values(?,?,?,'mentioned',
               'migration',?,?)""",
            (
                b,
                pid,
                int(entity["last_chapter"] or 1),
                "由既有实体索引回填",
                time.time(),
            ),
        )
        _write_character_revision(
            c,
            b,
            pid,
            1,
            "migration",
            "migration_entity",
            "system",
            entity["last_chapter"],
        )
        seen.add(key)
    _refresh_character_statuses(c, b)


def sync_cast_character_profiles(
    c, b, cast, *, source="role_designer", record_state="confirmed"
):
    people = cast.get("人物") if isinstance(cast, dict) else cast
    if not isinstance(people, list):
        ensure_character_profiles(c, b)
        return
    frontier, _ = _character_frontier(c, b)
    for index, item in enumerate(people[:40]):
        person = _person_from_raw(item)
        if not person:
            continue
        key = _character_key(person["姓名"])
        existing = c.execute(
            "select * from character_profiles where book=? and entity_key=?",
            (b, key),
        ).fetchone()
        if existing:
            profile = _profile_row_dict(existing)
            _link_profile_entities(c, b, profile)
            continue
        clean = _clean_person_profile(person, source, record_state)
        if not clean.get("role_type") or clean["role_type"] == "supporting":
            clean["role_type"] = "protagonist" if index == 0 else "supporting"
        pid = _insert_profile_row(c, b, clean, created_chapter=frontier)
        profile = _profile_snapshot(c, b, pid)
        _link_profile_entities(c, b, profile)
        _write_character_revision(
            c, b, pid, 1, "create", source, "ai", frontier
        )
    _refresh_character_statuses(c, b)


def _profile_aliases_hit(text, profile):
    haystack = str(text or "")
    return any(
        name and name in haystack
        for name in [profile.get("name"), *(profile.get("aliases") or [])]
    )


def _profile_speaks_in_text(text, profile):
    names = [
        name
        for name in [profile.get("name"), *(profile.get("aliases") or [])]
        if name
    ]
    if not names:
        return False
    haystack = str(text or "")
    for match in list(re.finditer(r"[“\"「]([^”\"」]{1,500})[”\"」]", haystack))[:80]:
        window = haystack[max(0, match.start() - 100) : match.end() + 45]
        if any(name in window for name in names):
            return True
    return False


def sync_planned_characters(c, b, plan):
    ensure_character_profiles(c, b)
    profiles = [
        _profile_row_dict(row)
        for row in c.execute("select * from character_profiles where book=?", (b,))
    ]
    for n, entry in enumerate(plan, 1):
        if not isinstance(entry, dict):
            continue
        c.execute(
            """delete from character_activity where book=? and chapter=?
               and kind='planned' and source='plan'""",
            (b, n),
        )
        requested = entry.get("characters") or entry.get("角色出场") or []
        if isinstance(requested, str):
            requested = _text_list(requested, 12, 40)
        requested_names = []
        for item in requested if isinstance(requested, list) else []:
            if isinstance(item, dict):
                value = item.get("name") or item.get("姓名") or ""
            else:
                value = item
            value = _text_value(value, 40)
            if value:
                requested_names.append(value)
        context_text = " ".join(
            [
                str(entry.get("title") or ""),
                str(entry.get("goal") or ""),
                json.dumps(entry.get("character_beat") or {}, ensure_ascii=False),
            ]
        )
        chosen = set()
        for profile in profiles:
            names = [profile["name"], *(profile.get("aliases") or [])]
            if any(
                requested_name in names or any(requested_name in name for name in names)
                for requested_name in requested_names
            ) or any(name and name in context_text for name in names):
                chosen.add(profile["id"])
        for profile_id in chosen:
            c.execute(
                """insert into character_activity(book,character_id,chapter,kind,source,
                   evidence_quote,created) values(?,?,?,'planned','plan',?,?)""",
                (
                    b,
                    profile_id,
                    n,
                    _text_value(entry.get("goal"), 180),
                    time.time(),
                ),
            )
    _refresh_character_statuses(c, b)


def record_character_activity(c, b, n, text, entry, memory, attempt_id=""):
    ensure_character_profiles(c, b)
    profiles = [
        _profile_row_dict(row)
        for row in c.execute("select * from character_profiles where book=?", (b,))
    ]
    by_key = {_character_key(item["name"]): item for item in profiles}
    events = {}

    def mark(profile_id, kind, quote="", start=None, end=None):
        if not profile_id or kind not in CHARACTER_ACTIVITY_KINDS:
            return
        key = (profile_id, kind)
        current = events.get(key)
        if not current or (quote and not current.get("quote")):
            events[key] = {
                "quote": quote or "",
                "start": start,
                "end": end,
            }

    explicit = memory.get("character_activity") if isinstance(memory, dict) else None
    explicit_seen = set()
    for item in explicit if isinstance(explicit, list) else []:
        if not isinstance(item, dict):
            continue
        name = _text_value(
            item.get("name") or item.get("姓名") or item.get("character"), 40
        )
        if not name or _character_key(name) in by_key:
            continue
        clean = _normalize_character_input(
            {
                "name": name,
                "record_state": "draft",
                "source": "archive_extract",
                "created_chapter": n,
            }
        )
        pid = _insert_profile_row(c, b, clean, created_chapter=n)
        _write_character_revision(
            c, b, pid, 1, "create", "archive_extract", "ai", n
        )
        profile = _profile_snapshot(c, b, pid)
        profiles.append(profile)
        by_key[_character_key(name)] = profile
    if isinstance(explicit, list):
        for item in explicit[:60]:
            if not isinstance(item, dict):
                continue
            name = _text_value(
                item.get("name") or item.get("姓名") or item.get("character"), 40
            )
            profile = by_key.get(_character_key(name))
            if not profile:
                continue
            explicit_seen.add(profile["id"])
            evidence = _text_value(item.get("evidence") or item.get("证据"), 240)
            start = end = None
            if evidence and evidence in str(text or ""):
                start = str(text).find(evidence)
                end = start + len(evidence)
            if item.get("present") or item.get("出场"):
                mark(profile["id"], "present", evidence, start, end)
            if item.get("speaks") or item.get("spoke") or item.get("开口"):
                mark(profile["id"], "spoke", evidence, start, end)
            if item.get("mentioned") or item.get("被提及"):
                mark(profile["id"], "mentioned", evidence, start, end)

    for profile in profiles:
        if profile["id"] in explicit_seen:
            continue
        if not _profile_aliases_hit(text, profile):
            continue
        name = next(
            (
                value
                for value in [profile["name"], *(profile.get("aliases") or [])]
                if value and value in str(text or "")
            ),
            "",
        )
        start = str(text).find(name) if name else None
        end = start + len(name) if start is not None else None
        mark(profile["id"], "present", name, start, end)
        if _profile_speaks_in_text(text, profile):
            mark(profile["id"], "spoke", name, start, end)

    requested = entry.get("characters") if isinstance(entry, dict) else []
    if isinstance(requested, list):
        for value in requested:
            name = (
                value.get("name") or value.get("姓名")
                if isinstance(value, dict)
                else value
            )
            profile = by_key.get(_character_key(name))
            if profile and all(
                (profile["id"], kind) not in events for kind in ("present", "spoke")
            ):
                mark(profile["id"], "mentioned", "", None, None)

    c.execute(
        """delete from character_activity where book=? and chapter=?
           and source in ('archive','archive_fallback')""",
        (b, n),
    )
    now = time.time()
    for (profile_id, kind), detail in events.items():
        c.execute(
            """insert into character_activity(book,character_id,chapter,kind,source,
               evidence_quote,evidence_start,evidence_end,attempt_id,created)
               values(?,?,?,?,?,?,?,?,?,?)""",
            (
                b,
                profile_id,
                n,
                kind,
                "archive" if explicit_seen else "archive_fallback",
                detail["quote"],
                detail["start"],
                detail["end"],
                str(attempt_id or ""),
                now,
            ),
        )

    known_names = {
        name
        for profile in profiles
        for name in [profile["name"], *(profile.get("aliases") or [])]
        if name
    }
    new_names = []
    for item in explicit if isinstance(explicit, list) else []:
        if not isinstance(item, dict):
            continue
        name = _text_value(item.get("name") or item.get("姓名"), 40)
        if name and name not in known_names and name not in new_names:
            new_names.append(name)
    for name in new_names[:12]:
        clean = _normalize_character_input(
            {
                "name": name,
                "record_state": "draft",
                "source": "archive_extract",
                "created_chapter": n,
            }
        )
        pid = _insert_profile_row(c, b, clean, created_chapter=n)
        _write_character_revision(
            c, b, pid, 1, "create", "archive_extract", "ai", n
        )
        by_key[_character_key(name)] = _profile_snapshot(c, b, pid)
    c.execute(
        "update character_profiles set directive_chapter=null,directive_note='' where book=? and directive_chapter=?",
        (b, n),
    )
    _refresh_character_statuses(c, b)


def character_context(c, b, chapter, requested_names=None):
    ensure_character_profiles(c, b)
    profiles = _refresh_character_statuses(c, b, chapter, write=False)
    activities = list(
        c.execute(
            """select character_id,kind,evidence_quote from character_activity
               where book=? and chapter=?""",
            (b, chapter),
        )
    )
    current_ids = {
        row["character_id"]
        for row in activities
        if row["kind"] in ("planned", "present", "spoke")
    }
    requested = [
        _text_value(x, 40)
        for x in (requested_names or [])
        if _text_value(x, 40)
    ]
    selected = set()
    for profile in profiles:
        names = [profile["name"], *(profile.get("aliases") or [])]
        if profile["id"] in current_ids or any(name in requested for name in names):
            selected.add(profile["id"])
        if profile.get("directive_chapter") == chapter:
            selected.add(profile["id"])
    full, compact = [], []
    relationships = {}
    for row in c.execute(
        """select * from character_relationships
           where book=? and status='active' order by updated desc""",
        (b,),
    ):
        relationships.setdefault(row["from_character"], []).append(
            {
                "对象": row["target_name"],
                "关系": row["relation_type"],
                "公开态度": row["public_attitude"],
                "隐藏态度": row["private_attitude"],
                "称呼": row["address_term"],
            }
        )
    for profile in profiles:
        if profile["activity_status"] == "archived":
            continue
        if profile["id"] in selected:
            speech = profile.get("speech") or {}
            compact_speech = {
                "语域": speech.get("register") or "",
                "说话总结": speech.get("summary") or "",
                "语速节奏": speech.get("tempo") or "",
                "句法习惯": speech.get("sentence_style") or "",
                "冲突策略": speech.get("conflict_strategy") or "",
                "常用词": (speech.get("favorite_words") or [])[:8],
                "职业词": (speech.get("occupational_terms") or [])[:8],
                "口头禅": (speech.get("catchphrases") or [])[:4],
                "语言禁区": (speech.get("forbidden_words") or [])[:8],
                "称呼方式": (speech.get("address_terms") or [])[:8],
                "情绪泄漏": (speech.get("emotion_leaks") or [])[:6],
                "示例台词": (speech.get("sample_lines") or [])[:3],
            }
            attributes = profile.get("attributes") or {}
            card = {
                    "id": profile["id"],
                    "姓名": profile["name"],
                    "别名": profile.get("aliases") or [],
                    "定位": profile.get("role_type") or "supporting",
                    "身份": str(profile.get("identity") or "")[:220],
                    "性格": str(profile.get("personality") or "")[:320],
                    "目标": str(profile.get("goals") or "")[:400],
                    "背景": str(profile.get("background") or "")[:320],
                    "秘密": str(profile.get("secrets") or "")[:260],
                    "能力": str(profile.get("abilities") or "")[:320],
                    "附加属性": {
                        key: attributes.get(key)
                        for key in (
                            "public_goal",
                            "private_goal",
                            "fear",
                            "flaw",
                            "taboo",
                            "limits",
                        )
                        if attributes.get(key)
                    },
                    "说话档案": compact_speech,
                    "人物关系": relationships.get(profile["id"], [])[:8],
                    "版本": profile.get("version") or 1,
                    "活跃原因": profile.get("activity_reason") or "",
                }
            if profile.get("directive_chapter") == chapter:
                card["作者安排"] = (
                    profile.get("directive_note")
                    or f"本章安排{profile['name']}出场"
                )
            full.append(card)
        elif profile["activity_status"] == "active":
            compact.append(
                {
                    "id": profile["id"],
                    "姓名": profile["name"],
                    "身份": profile.get("identity") or "",
                    "目标": profile.get("goals") or "",
                    "活跃原因": profile.get("activity_reason") or "",
                    "版本": profile.get("version") or 1,
                }
            )
    return {
        "当前章": chapter,
        "规则": "本章出场人物必须遵守完整说话档案；只被提及或不活跃人物不得凭空获得本场声线或知识。",
        "优先级": (
            "人物身份、来历、关键事件和定稿事实以作者前提与状态账本为准；"
            "生效后的句法、常用词、称谓、情绪反应和语言禁区以最新人物档案版本为准；"
            "当前位置、伤势、物品与人物认知以状态账本为准。"
        ),
        "本章出场人物": full[:8],
        "活跃但本章不出场": compact[:20],
        "本章作者安排": [
            {
                "姓名": item["姓名"],
                "要求": item.get("作者安排") or "",
            }
            for item in full
            if item.get("作者安排")
        ],
        "未注入人物数": max(
            0,
            len(profiles)
            - len(full)
            - len(compact)
            - sum(1 for item in profiles if item["activity_status"] == "archived"),
        ),
    }


def save_character_profile(data):
    book_id = str(data.get("book") or "").strip()
    payload = data.get("profile") if isinstance(data.get("profile"), dict) else {}
    if not book_id:
        raise ValueError("缺少作品 ID")
    with db() as c:
        raw_book = c.execute("select * from books where id=?", (book_id,)).fetchone()
        if not raw_book:
            raise ValueError("未找到作品")
        settings = json.loads(raw_book["settings"] or "{}")
        ensure_character_profiles(c, book_id, settings)
        profile_id = str(
            payload.get("id") or data.get("profile_id") or ""
        ).strip()
        existing = (
            c.execute(
                "select * from character_profiles where id=? and book=?",
                (profile_id, book_id),
            ).fetchone()
            if profile_id
            else None
        )
        if profile_id and not existing:
            raise ValueError("人物档案不存在")
        base_version = data.get("base_version")
        if (
            existing
            and base_version not in (None, "")
            and int(base_version) != int(existing["version"] or 1)
        ):
            raise ValueError("人物档案已在其他窗口更新，请刷新后再保存")
        clean = _normalize_character_input(payload, existing)
        duplicate = c.execute(
            """select id,name from character_profiles
               where book=? and entity_key=? and id<>?""",
            (book_id, clean["entity_key"], profile_id or ""),
        ).fetchone()
        if duplicate:
            raise ValueError(f"已存在同名人物“{duplicate['name']}”")
        frontier, next_chapter = _character_frontier(c, book_id)
        effective = next_chapter
        if data.get("queue_next"):
            clean["directive_chapter"] = effective
            clean["directive_note"] = _text_value(data.get("directive_note"), 160)
        if data.get("clear_directive"):
            clean["directive_chapter"] = None
            clean["directive_note"] = ""
        now = time.time()
        if existing:
            version = int(existing["version"] or 1) + 1
            c.execute(
                """update character_profiles set entity_key=?,name=?,aliases=?,
                   role_type=?,importance=?,identity=?,personality=?,background=?,
                   goals=?,secrets=?,abilities=?,attributes=?,speech=?,record_state=?,
                   activity_mode=?,is_archived=?,directive_chapter=?,directive_note=?,
                   voice_locked=?,locked_fields=?,version=?,source=?,updated=?
                   where id=? and book=?""",
                (
                    clean["entity_key"],
                    clean["name"],
                    dump(clean["aliases"]),
                    clean["role_type"],
                    clean["importance"],
                    clean["identity"],
                    clean["personality"],
                    clean["background"],
                    clean["goals"],
                    clean["secrets"],
                    clean["abilities"],
                    dump(clean["attributes"]),
                    dump(clean["speech"]),
                    clean["record_state"],
                    clean["activity_mode"],
                    clean["is_archived"],
                    clean.get("directive_chapter")
                    if "directive_chapter" in clean
                    else existing["directive_chapter"],
                    clean.get("directive_note")
                    or (existing["directive_note"] if not data.get("clear_directive") else ""),
                    clean["voice_locked"],
                    dump(clean["locked_fields"]),
                    version,
                    clean["source"],
                    now,
                    profile_id,
                    book_id,
                ),
            )
            action = "update"
        else:
            profile_id = _insert_profile_row(
                c, book_id, clean, created_chapter=frontier
            )
            version = 1
            action = "create"
        profile = _profile_snapshot(c, book_id, profile_id)
        _link_profile_entities(c, book_id, profile)
        _write_character_revision(
            c,
            book_id,
            profile_id,
            version,
            action,
            clean["source"],
            "user",
            effective,
        )
        _refresh_character_statuses(c, book_id)
        _bump_book_character_seq(c, book_id)
    return {
        "profile": character_profile_detail(book_id, profile_id),
        "effective_from_chapter": effective,
        "message": f"已保存，将从第 {effective} 章开始使用",
    }


def set_character_status(data):
    book_id = str(data.get("book") or "").strip()
    profile_id = str(data.get("character_id") or data.get("profile_id") or "").strip()
    if not book_id or not profile_id:
        raise ValueError("缺少作品或人物 ID")
    with db() as c:
        raw = c.execute(
            "select * from character_profiles where id=? and book=?",
            (profile_id, book_id),
        ).fetchone()
        if not raw:
            raise ValueError("人物档案不存在")
        base_version = data.get("base_version")
        if base_version not in (None, "") and int(base_version) != int(raw["version"]):
            raise ValueError("人物档案已在其他窗口更新，请刷新后再操作")
        mode = data.get("activity_mode")
        if mode is not None and mode not in CHARACTER_ACTIVITY_MODES:
            raise ValueError("人物活跃模式无效")
        archived = data.get("is_archived")
        frontier, next_chapter = _character_frontier(c, book_id)
        directive = raw["directive_chapter"]
        if data.get("queue_next"):
            directive = next_chapter
        if data.get("clear_directive"):
            directive = None
        version = int(raw["version"] or 1) + 1
        c.execute(
            """update character_profiles set activity_mode=?,is_archived=?,
               directive_chapter=?,version=?,updated=? where id=? and book=?""",
            (
                mode if mode is not None else raw["activity_mode"],
                1
                if archived is True or raw["is_archived"] and archived is None
                else 0
                if archived is False
                else int(raw["is_archived"]),
                directive,
                version,
                time.time(),
                profile_id,
                book_id,
            ),
        )
        action = (
            "archive"
            if archived is True
            else "restore"
            if archived is False and raw["is_archived"]
            else "status"
        )
        _write_character_revision(
            c, book_id, profile_id, version, action, "manual", "user", next_chapter
        )
        _refresh_character_statuses(c, book_id)
        _bump_book_character_seq(c, book_id)
    return {
        "profile": character_profile_detail(book_id, profile_id),
        "effective_from_chapter": next_chapter,
        "message": f"状态已更新，将从第 {next_chapter} 章开始使用",
    }


def save_character_relationship(data):
    book_id = str(data.get("book") or "").strip()
    rel = data.get("relationship") if isinstance(data.get("relationship"), dict) else {}
    from_id = str(rel.get("from_character") or "").strip()
    to_id = str(rel.get("to_character") or "").strip() or None
    target_name = _text_value(rel.get("target_name"), 80)
    if not book_id or not from_id:
        raise ValueError("缺少人物关系主体")
    with db() as c:
        source = c.execute(
            "select * from character_profiles where id=? and book=?",
            (from_id, book_id),
        ).fetchone()
        if not source:
            raise ValueError("关系所属人物不存在")
        if to_id:
            target = c.execute(
                "select * from character_profiles where id=? and book=?",
                (to_id, book_id),
            ).fetchone()
            if not target:
                raise ValueError("关系对象人物不存在")
            target_name = target["name"]
        if not target_name:
            raise ValueError("请填写关系对象")
        relation_type = _text_value(rel.get("relation_type"), 80)
        if not relation_type:
            raise ValueError("请填写关系类型")
        rel_id = str(rel.get("id") or "").strip()
        now = time.time()
        if rel_id:
            exists = c.execute(
                "select 1 from character_relationships where id=? and book=?",
                (rel_id, book_id),
            ).fetchone()
            if not exists:
                raise ValueError("人物关系不存在")
            c.execute(
                """update character_relationships set to_character=?,target_name=?,
                   relation_type=?,public_attitude=?,private_attitude=?,address_term=?,
                   status=?,valid_from=?,valid_to=?,evidence_quote=?,updated=?
                   where id=? and book=?""",
                (
                    to_id,
                    target_name,
                    relation_type,
                    _text_value(rel.get("public_attitude"), 500),
                    _text_value(rel.get("private_attitude"), 500),
                    _text_value(rel.get("address_term"), 100),
                    _text_value(rel.get("status") or "active", 20),
                    rel.get("valid_from"),
                    rel.get("valid_to"),
                    _text_value(rel.get("evidence_quote"), 300),
                    now,
                    rel_id,
                    book_id,
                ),
            )
        else:
            rel_id = "rel-" + uuid.uuid4().hex[:12]
            c.execute(
                """insert into character_relationships(id,book,from_character,
                   to_character,target_name,relation_type,public_attitude,
                   private_attitude,address_term,status,valid_from,valid_to,
                   evidence_quote,created,updated)
                   values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    rel_id,
                    book_id,
                    from_id,
                    to_id,
                    target_name,
                    relation_type,
                    _text_value(rel.get("public_attitude"), 500),
                    _text_value(rel.get("private_attitude"), 500),
                    _text_value(rel.get("address_term"), 100),
                    _text_value(rel.get("status") or "active", 20),
                    rel.get("valid_from"),
                    rel.get("valid_to"),
                    _text_value(rel.get("evidence_quote"), 300),
                    now,
                    now,
                ),
            )
        _bump_book_character_seq(c, book_id)
    return character_profile_detail(book_id, from_id)


def delete_character_relationship(data):
    book_id = str(data.get("book") or "").strip()
    relation_id = str(data.get("relationship_id") or "").strip()
    if not book_id or not relation_id:
        raise ValueError("缺少关系 ID")
    with db() as c:
        row = c.execute(
            "select from_character from character_relationships where id=? and book=?",
            (relation_id, book_id),
        ).fetchone()
        if not row:
            raise ValueError("人物关系不存在")
        from_id = row["from_character"]
        c.execute(
            "delete from character_relationships where id=? and book=?",
            (relation_id, book_id),
        )
        _bump_book_character_seq(c, book_id)
    return character_profile_detail(book_id, from_id)


def character_profile_detail(book_id, profile_id):
    with db() as c:
        raw_book = c.execute(
            "select settings from books where id=?", (book_id,)
        ).fetchone()
        if not raw_book:
            raise ValueError("未找到作品")
        profiles = _refresh_character_statuses(c, book_id, write=False)
        profile = next((x for x in profiles if x["id"] == profile_id), None)
        if not profile:
            raise ValueError("人物档案不存在")
        relations = [
            dict(row)
            for row in c.execute(
                """select * from character_relationships
                   where book=? and (from_character=? or to_character=?)
                   order by updated desc""",
                (book_id, profile_id, profile_id),
            )
        ]
        activities = [
            dict(row)
            for row in c.execute(
                """select * from character_activity
                   where book=? and character_id=?
                   order by chapter desc,id desc limit 80""",
                (book_id, profile_id),
            )
        ]
        revisions = [
            {
                "id": row["id"],
                "version": row["version"],
                "action": row["action"],
                "source": row["source"],
                "actor": row["actor"],
                "effective_chapter": row["effective_chapter"],
                "status": row["status"],
                "created": row["created"],
            }
            for row in c.execute(
                """select id,version,action,source,actor,effective_chapter,status,created
                   from character_profile_revisions
                   where book=? and character_id=? order by version desc,id desc limit 30""",
                (book_id, profile_id),
            )
        ]
        names = [profile["name"], *(profile.get("aliases") or [])]
        facts = []
        for row in c.execute(
            """select subject,holder,predicate,value,chapter,evidence_quote
               from story_events where book=? and valid_to is null
               order by chapter desc,id desc limit 120""",
            (book_id,),
        ):
            if row["subject"] in names or row["holder"] in names:
                facts.append(dict(row))
            if len(facts) >= 20:
                break
        profile["relationships"] = relations
        profile["activities"] = activities
        profile["revisions"] = revisions
        profile["story_state"] = facts
        return profile


def book(c, b):
    row = c.execute("select * from books where id=?", (b,)).fetchone()
    if not row:
        raise ValueError("未找到作品")
    v = dict(row)
    v["settings"] = json.loads(v["settings"])
    v.update(
        c.execute(
            "select count(*) done,coalesce(sum(size),0) words from chapters where book=?",
            (b,),
        ).fetchone()
    )
    v["synopsis"] = book_synopsis(v["settings"], c, b)
    v["cover"] = book_cover(v["title"], v["settings"])
    return v


def list_books():
    with db() as c:
        return [
            book(c, r[0])
            for r in c.execute("select id from books order by updated desc")
        ]


def delete_book(book_id, confirm_title, confirmed=False):
    """Permanently remove one work and every row derived from it."""
    if confirmed is not True:
        raise ValueError("删除作品需要二次确认")
    with db() as c:
        c.execute("begin immediate")
        x = book(c, book_id)
        if confirm_title != x["title"]:
            raise ValueError("输入的书名与作品标题不一致，未删除")
        if x["status"] == "运行中" or book_id in workers:
            raise ValueError("作品正在运行或停止中，请先暂停并等待当前调用结束")
        task_ids = [
            row[0]
            for row in c.execute("select id from tasks where book=?", (book_id,))
        ]
        if task_ids:
            marks = ",".join("?" for _ in task_ids)
            c.execute(
                f"delete from trace_inputs where task in ({marks})", task_ids
            )
            c.execute(
                f"delete from trace_events where task in ({marks})", task_ids
            )
        for table in (
            "tasks",
            "chapters",
            "chapter_attempts",
            "chapter_versions",
            "quality_issues",
            "story_events",
            "thread_events",
            "memory_summaries",
            "memory_entities",
            "character_activity",
            "character_profile_revisions",
            "character_relationships",
            "character_profiles",
        ):
            c.execute(f"delete from {table} where book=?", (book_id,))
        c.execute("delete from extension_calls where book=?", (book_id,))
        c.execute("delete from books where id=?", (book_id,))
    return {
        "deleted": book_id,
        "title": x["title"],
        "chapters": x["done"],
        "words": x["words"],
        "tasks": len(task_ids),
    }


def rewrite_book_from_scratch(book_id, confirmed=False):
    """Archive written chapters and reset only the chapter-writing state of one book.

    Planning tasks (n=0), author settings, confirmed character profiles, revision
    history and all token/cost audits are retained.  The caller can therefore
    run the book again without paying to regenerate its 500-chapter plan or its
    immutable author premise.
    """
    if confirmed is not True:
        raise ValueError("从零重写需要二次确认")
    with db() as c:
        c.execute("begin immediate")
        x = book(c, book_id)
        if x["status"] == "运行中" or book_id in workers:
            raise ValueError("作品正在运行或停止中，请先暂停并等待当前调用结束")
        archived_tasks = c.execute(
            "select count(*) from tasks where book=? and n>=1", (book_id,)
        ).fetchone()[0]
        retained_planning = c.execute(
            "select count(*) from tasks where book=? and n=0 and state='完成'",
            (book_id,),
        ).fetchone()[0]
        c.execute(
            """update tasks
               set state='已归档',selected_path=0,attempt_id=null
               where book=? and n>=1""",
            (book_id,),
        )
        for table in (
            "chapters",
            "chapter_attempts",
            "chapter_versions",
            "quality_issues",
            "story_events",
            "thread_events",
            "character_activity",
        ):
            c.execute(f"delete from {table} where book=?", (book_id,))
        for table in ("memory_summaries", "memory_entities"):
            c.execute(f"delete from {table} where book=?", (book_id,))
        # Draft profiles extracted from the discarded body no longer have a
        # textual basis.  Confirmed/manual profiles remain intact.
        c.execute(
            """delete from character_profiles
               where book=? and source='archive_extract' and record_state='draft'""",
            (book_id,),
        )
        c.execute(
            """update character_profiles
               set last_active_chapter=null,last_spoken_chapter=null,
                   next_planned_chapter=null,first_chapter=0,created_chapter=0,
                   consecutive_active=0,activity_reason='等待重写安排',
                   updated=?
               where book=?""",
            (time.time(), book_id),
        )
        c.execute(
            """update books
               set status='已暂停',stage='等待重写',reason='',updated=?,
                   version=version+1,seq=seq+1
               where id=?""",
            (time.time(), book_id),
        )
        retained_characters = c.execute(
            "select count(*) from character_profiles where book=?", (book_id,)
        ).fetchone()[0]
    return {
        "rewritten": book_id,
        "title": x["title"],
        "archivedChapters": x["done"],
        "archivedTasks": archived_tasks,
        "retainedPlanning": retained_planning,
        "retainedCharacters": retained_characters,
    }


def thread_projection(c, b, before=None):
    sql = "select * from thread_events where book=?"
    args = [b]
    if before is not None:
        sql += " and chapter<=?"
        args.append(before)
    state = {}
    for e in c.execute(sql + " order by id", args):
        key = e["thread_key"]
        item = state.setdefault(
            key,
            {
                "key": key,
                "title": key,
                "kind": "promise",
                "status": "open",
                "must_payoff": False,
                "due_from": None,
                "due_to": None,
                "last_advanced_chapter": e["chapter"],
            },
        )
        if e["title"]:
            item["title"] = e["title"]
        if e["kind"]:
            item["kind"] = e["kind"]
        if e["must_payoff"]:
            item["must_payoff"] = True
        if e["due_from"] is not None:
            item["due_from"] = e["due_from"]
        if e["due_to"] is not None:
            item["due_to"] = e["due_to"]
        action = e["action"]
        if action == "plant":
            item["status"] = "open"
            item["planted_chapter"] = e["chapter"]
        elif action == "advance":
            item["status"] = "advanced"
            item["last_advanced_chapter"] = e["chapter"]
        elif action == "payoff":
            item["status"] = "resolved"
            item["last_advanced_chapter"] = e["chapter"]
        elif action == "defer":
            item["status"] = "deferred"
        elif action == "drop":
            item["status"] = "dropped"
            item["last_advanced_chapter"] = e["chapter"]
        elif action == "supersede":
            item["status"] = "superseded"
            item["last_advanced_chapter"] = e["chapter"]
        item.update(
            last_chapter=e["chapter"],
            last_action=action,
            evidence_quote=e["evidence_quote"],
            evidence_start=e["evidence_start"],
            evidence_end=e["evidence_end"],
            note=e["note"],
        )
    return sorted(
        state.values(),
        key=lambda t: (
            not t.get("must_payoff", False),
            t.get("due_to") is None,
            t.get("due_to") or 10**9,
            t["key"],
        ),
    )


def ledger_projection(c, b, before=None):
    sql = "select * from story_events where book=?"
    args = [b]
    if before is not None:
        sql += " and chapter<=?"
        args.append(before)
    events = [dict(r) for r in c.execute(sql + " order by id", args)]
    if before is not None:
        events = [
            e
            for e in events
            if e["valid_from"] <= before
            and (e["valid_to"] is None or e["valid_to"] >= before)
        ]
    else:
        events = [e for e in events if e["valid_to"] is None]
    return {
        "facts": events,
        "threads": thread_projection(c, b, before),
        "before": before,
    }


def _entity_key(name):
    return re.sub(r"[\s　]+", "", str(name or "")).lower()[:100]


def _upsert_memory_entity(
    c, book, name, chapter, *, entity_type="实体", identity="", state=None, aliases=None
):
    name = re.sub(r"\s+", " ", str(name or "")).strip()
    key = _entity_key(name)
    if not key or len(name) > 80:
        return
    row = c.execute(
        "select * from memory_entities where book=? and entity_key=?", (book, key)
    ).fetchone()
    now = time.time()
    if row:
        old_aliases = json.loads(row["aliases"] or "[]")
        for alias in aliases or []:
            alias = str(alias).strip()
            if alias and alias != row["name"] and alias not in old_aliases:
                old_aliases.append(alias)
        old_state = json.loads(row["state"] or "{}")
        old_state.update(state or {})
        c.execute(
            """update memory_entities set name=?,aliases=?,entity_type=?,
               identity=case when identity='' then ? else identity end,state=?,
               first_chapter=min(first_chapter,?),last_chapter=max(last_chapter,?),updated=?
               where book=? and entity_key=?""",
            (
                name,
                dump(old_aliases[:12]),
                entity_type if entity_type != "实体" else row["entity_type"],
                identity or row["identity"],
                dump(old_state),
                chapter,
                chapter,
                now,
                book,
                key,
            ),
        )
    else:
        c.execute(
            """insert into memory_entities(book,entity_key,name,aliases,entity_type,identity,state,
               first_chapter,last_chapter,updated) values(?,?,?,?,?,?,?,?,?,?)""",
            (
                book,
                key,
                name,
                dump(aliases or []),
                entity_type,
                identity or "",
                dump(state or {}),
                chapter,
                chapter,
                now,
            ),
        )
    profile = c.execute(
        "select id from character_profiles where book=? and entity_key=?",
        (book, key),
    ).fetchone()
    if profile:
        c.execute(
            "update memory_entities set character_id=? where book=? and entity_key=?",
            (profile["id"], book, key),
        )


def seed_memory_entities(c, book, world, cast):
    people = cast.get("人物") if isinstance(cast, dict) else cast
    if not isinstance(people, list):
        return
    for item in people[:40]:
        if not isinstance(item, dict) or not item.get("姓名"):
            continue
        state = {
            k: str(item.get(v) or "")
            for k, v in (
                ("身份", "身份"),
                ("性格", "性格"),
                ("动机", "动机"),
                ("关系", "关系"),
                ("初始认知", "初始认知"),
            )
            if item.get(v)
        }
        _upsert_memory_entity(
            c,
            book,
            item["姓名"],
            1,
            entity_type="人物",
            identity=str(item.get("身份") or "")[:500],
            state=state,
        )


def update_memory_entities(c, book, memory, chapter):
    if not isinstance(memory, dict):
        return
    changes = memory.get("state_changes") or []
    for change in changes[:24]:
        if not isinstance(change, dict):
            continue
        kind = str(change.get("kind") or "")
        subject = str(change.get("subject") or "").strip()
        holder = str(change.get("holder") or "").strip()
        subject_type = (
            "物品" if kind == "item" else "地点" if kind == "location" else "实体"
        )
        if subject:
            _upsert_memory_entity(
                c,
                book,
                subject,
                chapter,
                entity_type=subject_type,
                state={
                    str(change.get("predicate") or "状态"): str(
                        change.get("value") or ""
                    )[:500]
                },
            )
        if holder and holder != subject:
            _upsert_memory_entity(
                c,
                book,
                holder,
                chapter,
                entity_type="人物" if kind in {"knowledge", "reader"} else "实体",
            )
    for name in (memory.get("knowledge") or {}).keys():
        if name and name != "读者":
            _upsert_memory_entity(c, book, name, chapter, entity_type="人物")
    for edge in (memory.get("edges") or [])[:30]:
        if not isinstance(edge, list):
            continue
        for name in edge[:3:2]:
            if name:
                _upsert_memory_entity(c, book, name, chapter)


def snapshot(b, since):
    with db() as c:
        c.execute("begin")
        x = book(c, b)
        characters = character_profile_summaries(c, b)
        x["characterProfiles"] = characters
        x["characterProfileStats"] = {
            "total": len(characters),
            "active": sum(
                1 for item in characters if item["activity_status"] == "active"
            ),
            "inactive": sum(
                1 for item in characters if item["activity_status"] == "inactive"
            ),
            "archived": sum(
                1 for item in characters if item["activity_status"] == "archived"
            ),
            "draft": sum(
                1 for item in characters if item["record_state"] == "draft"
            ),
        }
        x["tasks"] = [
            dict(r)
            for r in c.execute(
                "select * from tasks where book=? and seq>? order by id", (b, since)
            )
        ]
        if since < 0 or x["seq"] > since:
            x["chapters"] = [
                dict(r)
                for r in c.execute(
                    "select n,title,volume,size,version,attempt_id from chapters where book=? order by n",
                    (b,),
                )
            ]
        attempts = [
            dict(r)
            for r in c.execute(
                "select * from chapter_attempts where book=? order by n,ordinal", (b,)
            )
        ]
        active = {
            a["id"] for a in attempts if a["state"] in ("active", "unknown")
        }
        selected_attempts = {a["id"] for a in attempts if a["selected"]}
        selected_chapters = {a["n"] for a in attempts if a["selected"]}
        latest = {}
        for attempt in attempts:
            latest[attempt["n"]] = attempt
        visible_attempts = active | {
            a["id"]
            for n, a in latest.items()
            if a["state"] == "blocked" and n not in selected_chapters
        }
        x["attempts"] = attempts
        x["activeAttemptIds"] = sorted(active)
        selected_task_ids = {
            r[0]
            for r in c.execute(
                "select id from tasks where book=? and selected_path=1", (b,)
            )
        }
        visible_task_ids = set(selected_task_ids)
        for r in c.execute("select id,n,attempt_id,state from tasks where book=?", (b,)):
            if r["n"] == 0 or r["attempt_id"] in visible_attempts:
                visible_task_ids.add(r["id"])
        x["selectedTaskIds"] = sorted(selected_task_ids)
        x["visibleTaskIds"] = sorted(visible_task_ids)
        current_attempts = selected_attempts | visible_attempts
        if current_attempts:
            marks = ",".join("?" for _ in current_attempts)
            issues = [
                dict(r)
                for r in c.execute(
                    f"select * from quality_issues where book=? and attempt_id in ({marks}) and status='open' order by created,id",
                    (b, *sorted(current_attempts)),
                )
            ]
        else:
            issues = []
        for issue in issues:
            issue["must_preserve"] = json.loads(issue["must_preserve"] or "[]")
        x["qualityIssues"] = issues
        x["issueSummary"] = {
            "total": len(issues),
            "blocking": sum(i["severity"] == "blocking" for i in issues),
            "review_required": sum(
                i["severity"] == "review_required" for i in issues
            ),
            "advisory": sum(i["severity"] == "advisory" for i in issues),
        }
        x["ledger"] = ledger_projection(c, b)
        summaries, seen_summaries = [], set()
        for row in c.execute(
            """select kind,from_chapter,to_chapter,version,content,created
               from memory_summaries where book=?
               order by to_chapter desc,id desc""",
            (b,),
        ):
            key = (row["kind"], row["from_chapter"], row["to_chapter"])
            if key in seen_summaries:
                continue
            seen_summaries.add(key)
            try:
                content = json.loads(row["content"])
            except (TypeError, json.JSONDecodeError):
                content = {}
            summaries.append(
                {
                    "kind": row["kind"],
                    "from_chapter": row["from_chapter"],
                    "to_chapter": row["to_chapter"],
                    "version": row["version"],
                    "content": content,
                }
            )
            if len(summaries) >= 12:
                break
        x["memorySummaries"] = summaries
        entity_rows = list(
            c.execute(
                """select entity_key,name,entity_type,identity,state,first_chapter,last_chapter
                   from memory_entities where book=? order by last_chapter desc,name limit 40""",
                (b,),
            )
        )
        x["memoryEntities"] = [
            {
                **dict(r),
                "state": json.loads(r["state"] or "{}"),
            }
            for r in entity_rows
        ]
        x["memoryEntityCount"] = c.execute(
            "select count(*) from memory_entities where book=?", (b,)
        ).fetchone()[0]
        all_rows = [
            dict(r)
            for r in c.execute(
                "select id,state,attempt_id,selected_path,usage from tasks where book=?",
                (b,),
            )
        ]

        def usage(rows):
            prompt = completion = total = cached = reasoning = 0
            yuan = 0.0
            for row in rows:
                if not row["usage"]:
                    continue
                u = json.loads(row["usage"])
                prompt += int(u.get("prompt_tokens") or 0)
                completion += int(u.get("completion_tokens") or 0)
                total += int(u.get("total_tokens") or 0)
                cached += int(
                    u.get("prompt_cache_hit_tokens")
                    or (u.get("prompt_tokens_details") or {}).get("cached_tokens")
                    or 0
                )
                reasoning += int(
                    (u.get("completion_tokens_details") or {}).get(
                        "reasoning_tokens"
                    )
                    or 0
                )
                yuan += float(u.get("peak_cny") or 0)
            return {
                "calls": len(rows),
                "prompt_tokens": prompt,
                "cached_tokens": cached,
                "uncached_prompt_tokens": max(0, prompt - cached),
                "completion_tokens": completion,
                "reasoning_tokens": reasoning,
                "total_tokens": total,
                "peak_cny": round(yuan, 6),
            }

        effective = [
            r for r in all_rows if r["selected_path"] or r["attempt_id"] in active
        ]
        effective_ids = {r["id"] for r in effective}
        abandoned = [
            r
            for r in all_rows
            if r["id"] not in effective_ids and r["state"] != "运行中"
        ]
        x["usageSummary"] = {
            "effective": usage(effective),
            "abandoned": usage(abandoned),
            "total": usage(all_rows),
        }
        return x


def chapters(b):
    with db() as c:
        return [
            dict(r)
            for r in c.execute("select * from chapters where book=? order by n", (b,))
        ]


def reader_catalog(b):
    """Return only the metadata a reader needs, without task or memory payloads."""
    with db() as c:
        row = book(c, b)
        items = [
            dict(r)
            for r in c.execute(
                """select n,title,volume,size,version,attempt_id
                   from chapters where book=? order by n""",
                (b,),
            )
        ]
    return {
        "id": row["id"],
        "title": row["title"],
        "status": row["status"],
        "done": len(items),
        "synopsis": row["synopsis"],
        "cover": row["cover"],
        "chapters": items,
    }


def export(b, md):
    with db() as c:
        title = book(c, b)["title"]
    items = chapters(b)
    if not items:
        raise ValueError("尚无定稿")
    lines = [("# " if md else "") + title]
    vol = ""
    for r in items:
        if r["volume"] and r["volume"] != vol:
            vol = r["volume"]
            lines.append(("## " if md else "") + vol)
        lines.extend(
            [("### " if md else "") + f"第{r['n']}章　{r['title']}", r["body"]]
        )
    return "\n\n".join(lines)


PLANNING_SOURCE_AUTO = "自动生成"
PLANNING_SOURCE_MANUAL = "人工填写"
MAX_MANUAL_CHARACTERS = 10000
MAX_MANUAL_OUTLINE = 16000
MAX_MANUAL_TOTAL = 16000


def _normalize_planning_material(a, source_key, text_key, label, max_chars):
    raw_source = a.get(source_key)
    raw_text = a.get(text_key)
    if raw_source not in (
        None,
        "",
        PLANNING_SOURCE_AUTO,
        PLANNING_SOURCE_MANUAL,
    ):
        raise ValueError(f"{label}来源无效，请选择自动生成或人工填写")
    if raw_text not in (None, "") and not isinstance(raw_text, str):
        raise ValueError(f"{label}必须填写为文本")
    text = str(raw_text or "").strip()
    source = str(raw_source or "").strip()
    # 兼容直接提交文本的旧调用；界面始终显式发送人工填写来源。
    if not source:
        source = PLANNING_SOURCE_MANUAL if text else PLANNING_SOURCE_AUTO
    if source == PLANNING_SOURCE_MANUAL and not text:
        source = PLANNING_SOURCE_AUTO
    if source == PLANNING_SOURCE_AUTO:
        text = ""
    if len(text) > max_chars:
        raise ValueError(f"{label}最多填写 {max_chars} 个字符")
    a[source_key] = source
    a[text_key] = text
    return text


def create(p):
    b = p["id"]
    if not re.fullmatch("[a-zA-Z0-9-]{1,60}", b):
        raise ValueError("编号无效")
    if not isinstance(p.get("settings"), dict):
        raise ValueError("创作设置格式无效")
    a = p["settings"].copy()
    for private in (
        "key",
        "api_key",
        "url",
        "strict",
        "maxTokens",
        "maxBytes",
        "model_profile_id",
        "preplanning_usage",
    ):
        a.pop(private, None)
    manual_characters = _normalize_planning_material(
        a,
        "人物来源",
        "人物设定",
        "人物设定",
        MAX_MANUAL_CHARACTERS,
    )
    manual_outline = _normalize_planning_material(
        a,
        "大纲来源",
        "故事大纲",
        "故事大纲",
        MAX_MANUAL_OUTLINE,
    )
    if len(manual_characters) + len(manual_outline) > MAX_MANUAL_TOTAL:
        raise ValueError(
            f"人物设定与故事大纲合计最多填写 {MAX_MANUAL_TOTAL} 个字符，"
            "请精简内容，或留空其中一项后由 AI 自动生成"
        )
    if "skill_ids" in a or a.get("小说题材"):
        import extensions

        required = extensions.required_style_skill_ids(a)
        if "skill_ids" in a or required:
            a["skill_ids"] = extensions.normalize_book_skills(
                list(a.get("skill_ids") or []) + required
            )
    if not all(type(a[k]) == int and a[k] > 0 for k in ["count", "words"]):
        raise ValueError("篇幅必须为正整数")
    plan_count = a.get("plan_count", a["count"])
    if type(plan_count) is not int or plan_count < a["count"]:
        raise ValueError("全书规划章数必须为不小于本次生成章数的整数")
    if plan_count > 2000:
        raise ValueError("全书规划章数最多为2000章")
    a["plan_count"] = plan_count
    if a["words"] < 100 or a["words"] > 50000:
        raise ValueError("每章目标字数必须在100到50000之间，避免误填为个位数或失控长文")
    if a["count"] > 2000:
        raise ValueError("章数最多为2000章")
    if a["mode"] == "在线":
        model_profile = resolve_model_profile("")
        if not model_profile or not model_profile.get("model") or not model_profile.get("url"):
            raise ValueError("请先配置并激活至少一个模型")
        if not model_profile.get("api_key") and not _model_url_local(
            model_profile["url"]
        ):
            raise ValueError(
                f"请为模型配置“{model_profile.get('name') or model_profile['model']}”输入 API Key"
            )
        a.update(
            url=model_profile["url"],
            model=model_profile["model"],
            model_profile_id=model_profile.get("id") or "",
        )
        if type(a.get("limit")) != int or a["limit"] < 1:
            raise ValueError("请设置调用次数上限")
    else:
        a.update(mode="离线演示", model="本地样例")
    with db() as c:
        inserted = c.execute(
            "insert or ignore into books(id,settings,title,status,stage,reason,updated) values(?,?,?,'运行中','准备创作','',?)",
            (b, dump(a), a.get("title") or "未命名新作", time.time()),
        )
        if inserted.rowcount:
            ensure_character_profiles(c, b, a)
    return b


def control(b, action, limit=None):
    with db() as c:
        c.execute("begin immediate")
        x = book(c, b)
        if action == "pause" and x["status"] == "运行中":
            c.execute(
                "update books set status='已暂停',version=version+1 where id=?", (b,)
            )
        elif action in ("resume", "reconciled") and x["status"] in (
            "已暂停",
            "待处理",
            "待核对",
        ):
            if x["status"] == "待核对" and action != "reconciled":
                raise ValueError("请先核实在途调用")
            if limit is not None:
                if type(limit) != int or limit <= x["settings"].get("limit", 0):
                    raise ValueError("请输入高于当前上限的整数")
                x["settings"]["limit"] = limit
                c.execute(
                    "update books set settings=? where id=?", (dump(x["settings"]), b)
                )
            if action == "reconciled":
                c.execute(
                    "update chapter_attempts set state='active',updated=? where book=? and state='unknown'",
                    (time.time(), b),
                )
            c.execute(
                "update books set status='运行中',seq=seq+1,version=version+1,reason='' where id=?",
                (b,),
            )


def start_attempt(b, n):
    with db() as c:
        c.execute("begin immediate")
        latest = c.execute(
            "select * from chapter_attempts where book=? and n=? order by ordinal desc limit 1",
            (b, n),
        ).fetchone()
        if latest and latest["state"] in ("active", "unknown"):
            return dict(latest)
        ordinal = (latest["ordinal"] if latest else 0) + 1
        cur = c.execute(
            "insert into chapter_attempts(book,n,ordinal,parent_id,state,created,updated) values(?,?,?,?, 'active',?,?)",
            (
                b,
                n,
                ordinal,
                latest["id"] if latest else None,
                time.time(),
                time.time(),
            ),
        )
        return {
            "id": cur.lastrowid,
            "book": b,
            "n": n,
            "ordinal": ordinal,
            "parent_id": latest["id"] if latest else None,
            "state": "active",
        }


def mark_attempt(attempt_id, state, reason=""):
    if attempt_id is None:
        return
    fingerprint = failure_fingerprint(reason) if state == "blocked" else ""
    with db() as c:
        c.execute(
            """update chapter_attempts
               set state=?,reason=?,failure_fingerprint=?,updated=? where id=?""",
            (state, reason[:500], fingerprint, time.time(), attempt_id),
        )


def failure_fingerprint(reason):
    """Stable category signature so manual resume cannot reset the same retry loop."""
    text = str(reason or "").strip()
    body = text.split("：", 1)[1] if "：" in text else text
    categories = []
    for part in re.split(r"[；;]", body):
        category = re.split(r"[：:]", part, maxsplit=1)[0].strip()
        if category:
            categories.append(re.sub(r"\d+", "#", category)[:80])
    if categories:
        return "|".join(sorted(set(categories)))[:300]
    fallback = re.sub(r"\d+", "#", text)
    return hashlib.sha1(fallback.encode()).hexdigest()[:24]


def mark_selected_path(c, b, end_task):
    c.execute("update tasks set selected_path=0 where book=?", (b,))
    pending = [end_task]
    seen = set()
    while pending:
        rid = pending.pop()
        if rid is None or rid in seen:
            continue
        row = c.execute(
            "select deps from tasks where id=? and book=?", (rid, b)
        ).fetchone()
        if not row:
            continue
        seen.add(rid)
        c.execute(
            "update tasks set selected_path=1,seq=seq+1 where id=? and book=?",
            (rid, b),
        )
        try:
            pending.extend(json.loads(row["deps"] or "[]"))
        except (TypeError, json.JSONDecodeError):
            pass
    return seen


def log_event(c, rid, kind, data):
    c.execute(
        "insert into trace_events(task,at,kind,data) values(?,?,?,?)",
        (rid, time.time(), kind, dump(data)),
    )


def trace(book_id, task_id, since=0):
    with db() as c:
        c.execute("begin")
        if not c.execute(
            "select 1 from tasks where id=? and book=?", (task_id, book_id)
        ).fetchone():
            raise ValueError("会话不存在")
        result = {}
        if not since:
            row = c.execute(
                "select payload from trace_inputs where task=?", (task_id,)
            ).fetchone()
            result["inputs"] = json.loads(zlib.decompress(row[0])) if row else None
        result["events"] = [
            dict(id=r[0], at=r[1], kind=r[2], data=json.loads(r[3]))
            for r in c.execute(
                "select id,at,kind,data from trace_events where task=? and id>? order by id",
                (task_id, since),
            )
        ]
        return result


class Job:
    def __init__(self, b):
        with db() as c:
            x = book(c, b)
        self.b = b
        self.a = x["settings"]
        self.ver = x["version"]
        self.deps = []
        self.n = 0
        self.attempt_id = None
        self.current_task_id = None
        self.online = self.a["mode"] == "在线"
        self.creds = config.copy()
        self.model_profile = None
        self.cache = {}
        with db() as c:
            for r in c.execute(
                "select * from tasks where book=? and state='完成' order by id", (b,)
            ):
                # Patch tasks keep their JSON patch list in trace deltas, while
                # tasks.output is replaced with the resulting prose.  Caching
                # that prose under the same structured label makes resume try
                # to JSON-decode chapter text as a patch object.
                if r["label"] == "局部修补":
                    continue
                key = (r["attempt_id"], r["label"])
                self.cache[key] = (r["id"], r["output"])

    def tick(self, c, stage=None):
        row = c.execute(
            """update books set seq=seq+1,updated=?,stage=coalesce(?,stage)
        where id=? and version=? and status='运行中' returning seq""",
            (time.time(), stage, self.b, self.ver),
        ).fetchone()
        if not row:
            raise Interrupted()
        return row[0]

    def record(self, kind, data, ids=None):
        with db() as c:
            seq = self.tick(c)
            for rid in ids or self.deps:
                log_event(c, rid, kind, data)
                c.execute(
                    "update tasks set seq=? where id=? and book=?", (seq, rid, self.b)
                )

    def call(
        self, role, label, goal, inputs, demo, structured=True, _retry=0, stage=None
    ):
        k = (self.attempt_id, label)
        if k in self.cache:
            rid, out = self.cache[k]
            self.deps = [rid]
            return json.loads(out) if structured else out
        if stage is None:
            stage = (
                "style"
                if role == "文风润色师"
                else "outline"
                if "细纲" in label
                else "draft"
                if role == "主笔作家"
                else "choice"
                if label == "角色抉择"
                else "logic_review"
                if role == "逻辑审查员"
                else "literary_review"
                if role == "文学编辑"
                else "archive"
                if role == "记忆管理员"
                else "final_review"
                if "终审" in label
                else "review"
                if "审核" in label or "复盘" in label or "终审" in label
                else "plan"
            )
        selected_profile = resolve_model_profile(role) if self.online else None
        self.model_profile = selected_profile
        input_hash = hashlib.sha256(
            dump(
                {
                    "role": role,
                    "label": label,
                    "goal": goal,
                    "inputs": inputs,
                    "model_profile": (selected_profile or {}).get("id") or "",
                    "model": (selected_profile or {}).get("model") or self.a.get("model", ""),
                }
            ).encode()
        ).hexdigest()
        request_key = f"{self.b}:{self.attempt_id or 0}:{self.n}:{label}:{_retry}:{(selected_profile or {}).get('id') or 'legacy'}:{time.time_ns()}"
        with db() as c:
            seq = self.tick(c, (f"第{self.n}章 · " if self.n else "") + label)
            if self.online:
                reused = c.execute(
                    """select id,output from tasks
                       where book=? and role=? and label=? and input_hash=?
                         and state='完成' and trim(output)<>'' and label<>'局部修补'
                       order by id desc limit 1""",
                    (self.b, role, label, input_hash),
                ).fetchone()
                if reused:
                    log_event(
                        c,
                        reused["id"],
                        "reuse",
                        {
                            "by_attempt": self.attempt_id,
                            "n": self.n,
                            "label": label,
                            "input_hash": input_hash[:16],
                        },
                    )
                    c.execute(
                        "update tasks set seq=? where id=? and book=?",
                        (seq, reused["id"], self.b),
                    )
                    self.deps = [reused["id"]]
                    return (
                        json.loads(reused["output"])
                        if structured
                        else reused["output"]
                    )
            if self.online:
                if selected_profile and not selected_profile.get("legacy"):
                    if (
                        not selected_profile.get("api_key")
                        and not _model_url_local(selected_profile.get("url"))
                    ):
                        raise ValueError(
                            f"请为角色“{role}”使用的模型配置“{selected_profile.get('name')}”恢复 API Key"
                        )
                else:
                    if (
                        self.a["url"] == "https://api.deepseek.com"
                        and not self.creds["key"]
                    ):
                        raise ValueError("请恢复模型密钥后继续")
                    if (
                        self.a["url"] != self.creds["url"]
                        or self.a["model"] != self.creds["model"]
                    ):
                        raise ValueError("请恢复此前模型配置再继续")
                if (
                    c.execute(
                        "select count(*) from tasks where book=?", (self.b,)
                    ).fetchone()[0]
                    >= self.a["limit"]
                ):
                    raise ValueError("本书模型调用已达到授权上限")
                chapter_limit = int(os.getenv("MOXU_CHAPTER_CALL_LIMIT", "50"))
                if self.n and chapter_limit > 0:
                    chapter_calls = c.execute(
                        """select count(*) from tasks
                           where book=? and n=? and attempt_id=?
                             and state!='已归档'""",
                        (self.b, self.n, self.attempt_id),
                    ).fetchone()[0]
                    if chapter_calls >= chapter_limit:
                        raise ValueError(
                            f"本章模型调用已达到预算上限（{chapter_limit} 次），"
                            "请检查失败原因或调整 MOXU_CHAPTER_CALL_LIMIT 后再继续"
                        )
            rid = c.execute(
                """insert into tasks(book,n,role,label,goal,inputs,deps,started,state,output,seq,
                    attempt_id,stage,input_hash,request_key,selected_path,model)
              values(?,?,?,?,?,?,?,?,'运行中','',?,?,?,?,?,0,?)""",
                (
                    self.b,
                    self.n,
                    role,
                    label,
                    goal,
                    dump({k: len(dump(v)) for k, v in inputs.items()}),
                    dump(self.deps),
                    time.time(),
                    seq,
                    self.attempt_id,
                    stage,
                    input_hash,
                    request_key,
                    (selected_profile or {}).get("model") or self.a.get("model", ""),
                ),
            ).lastrowid
            self.current_task_id = rid

            # Store only story material, separate from credentials and transport headers.
            c.execute(
                "insert into trace_inputs values(?,?)",
                (rid, zlib.compress(dump(inputs).encode(), 3)),
            )
            log_event(
                c,
                rid,
                "start",
                {
                    "model": (selected_profile or {}).get("model") or self.a["model"],
                    "modelProfile": (selected_profile or {}).get("name") or "环境默认模型",
                    "mode": self.a["mode"],
                    "format": "JSON" if structured else "正文",
                    "stage": stage,
                    "attempt": self.attempt_id,
                },
            )
        previous = ""

        def write(out):
            nonlocal previous
            if out == previous:
                return
            with db() as c:
                seq = self.tick(c)
                append = out.startswith(previous)
                log_event(
                    c,
                    rid,
                    "delta" if append else "replace",
                    out[len(previous) :] if append else out,
                )
                previous = out
                c.execute("update tasks set output=?,seq=? where id=?", (out, seq, rid))

        state = "失败"
        usage = {}
        retry_error = None
        try:
            out = produce(self, role, goal, inputs, demo, structured, write, usage)
            result = json.loads(out) if structured else out
            if structured and not isinstance(result, dict):
                raise ValueError("模型结构格式错误")
            if structured:
                if (
                    label.startswith(
                        (
                            "一致性检查",
                            "文学审校",
                            "阶段复盘",
                            "全书终审",
                        )
                    )
                    and result.get("passed") is True
                    and "issues" not in result
                ):
                    # A passed review with no problems commonly omits the
                    # empty array despite the schema request.  Treat it as a
                    # valid pass and normalise the cached/stored output.
                    result["issues"] = []
                    out = dump(result)
                    with db() as c:
                        c.execute(
                            "update tasks set output=? where id=?",
                            (out, rid),
                        )
                required = {
                    "故事构思": ["title", "summary", "ending"],
                    "卷章规划": ["chapters"],
                    "一致性检查": ["issues"],
                    "文学审校": ["issues"],
                    "阶段复盘": ["issues"],
                    "全书终审": ["issues"],
                    "提取定稿事实": ["event"],
                }
                for prefix, keys in required.items():
                    if label.startswith(prefix) and not all(
                        field in result for field in keys
                    ):
                        raise ValueError("模型输出缺少必要字段，可重新请求")
            state = "完成"
        except json.JSONDecodeError as exc:
            retry_error = exc
            with db() as c:
                log_event(c, rid, "error", f"结构化输出无法解析：{exc.msg}")
        except ValueError as exc:
            retry_hint = str(exc)
            if structured and any(
                text in retry_hint
                for text in (
                    "模型未返回内容",
                    "模型输出缺少必要字段",
                    "结构化输出被截断",
                    "模型结构格式错误",
                )
            ):
                retry_error = exc
                with db() as c:
                    log_event(c, rid, "error", f"结构化输出无效：{retry_hint[:200]}")
            else:
                with db() as c:
                    log_event(c, rid, "error", retry_hint[:240])
                raise
        except Interrupted:
            state = "已中断"
            raise
        except Exception as exc:
            with db() as c:
                message = (
                    str(exc)[:240]
                    if isinstance(exc, ValueError)
                    else type(exc).__name__
                )
                log_event(c, rid, "error", message)
            raise
        finally:
            with db() as c:
                row = c.execute(
                    "update books set seq=seq+1 where id=? returning seq,version",
                    (self.b,),
                ).fetchone()
                stale = row[1] != self.ver
                if stale:
                    state = "已中断"
                log_event(c, rid, "finish", state)
                c.execute(
                    "update tasks set ended=?,state=?,usage=?,seq=? where id=?",
                    (time.time(), state, dump(usage), row[0], rid),
                )
            if stale and state == "已中断" and not self.online:
                raise Interrupted()
        if stale:
            raise Interrupted()
        if retry_error is not None:
            if _retry < 1:
                retry_instruction = (
                    " 上一次输出不是合法JSON。本次必须只返回一个合法JSON对象：字符串全部使用双引号并正确转义，禁止多余符号、解释或代码围栏。"
                    if isinstance(retry_error, json.JSONDecodeError)
                    else " 上一次结构化输出为空、缺字段或被截断。本次必须完成全部字段并只返回合法JSON，不得停止在工具调用或中途。"
                )
                return self.call(
                    role,
                    label,
                    goal + retry_instruction,
                    inputs,
                    demo,
                    structured,
                    _retry + 1,
                    stage,
                )
            raise retry_error
        self.deps = [rid]
        return result

    def commit(self, entry, text, memory, version):
        with db() as c:
            seq = self.tick(c)
            log_event(
                c,
                version,
                "commit",
                {
                    "章": self.n,
                    "标题": entry["title"],
                    "字数": len("".join(text.split())),
                },
            )
            c.execute(
                "update tasks set seq=? where id=? and book=?", (seq, version, self.b)
            )
            c.execute(
                "insert into chapters(book,n,title,volume,body,size,memory,version) values(?,?,?,?,?,?,?,?)",
                (
                    self.b,
                    self.n,
                    entry["title"],
                    entry["volume"],
                    text,
                    len("".join(text.split())),
                    dump(memory),
                    version,
                ),
            )

    def commit_v2(self, entry, text, memory, state_changes, thread_ops):
        import hashlib

        if not self.attempt_id:
            raise ValueError("缺少章节尝试")
        with db() as c:
            seq = self.tick(c)
            version_no = (
                c.execute(
                    "select coalesce(max(version),0)+1 from chapter_versions where book=? and n=?",
                    (self.b, self.n),
                ).fetchone()[0]
            )
            body_sha = hashlib.sha256(text.encode()).hexdigest()
            cur = c.execute(
                """insert into chapter_versions(book,n,version,attempt_id,title,volume,body,body_sha,memory,created)
                   values(?,?,?,?,?,?,?,?,?,?)""",
                (
                    self.b,
                    self.n,
                    version_no,
                    self.attempt_id,
                    entry["title"],
                    entry.get("volume", ""),
                    text,
                    body_sha,
                    dump(memory),
                    time.time(),
                ),
            )
            version_id = cur.lastrowid
            c.execute(
                """insert into chapters(book,n,title,volume,body,size,memory,version,attempt_id)
                   values(?,?,?,?,?,?,?,?,?)
                   on conflict(book,n) do update set
                   title=excluded.title,volume=excluded.volume,body=excluded.body,
                   size=excluded.size,memory=excluded.memory,version=excluded.version,
                   attempt_id=excluded.attempt_id""",
                (
                    self.b,
                    self.n,
                    entry["title"],
                    entry.get("volume", ""),
                    text,
                    len("".join(text.split())),
                    dump(memory),
                    self.deps[0],
                    self.attempt_id,
                ),
            )
            for change in state_changes:
                c.execute(
                    """update story_events set valid_to=?
                       where book=? and valid_to is null and kind=? and subject=? and predicate=? and holder=?""",
                    (
                        self.n - 1,
                        self.b,
                        change["kind"],
                        change["subject"],
                        change["predicate"],
                        change.get("holder", ""),
                    ),
                )
                c.execute(
                    """insert into story_events(book,chapter,attempt_id,version_id,kind,subject,predicate,value,
                       holder,valid_from,valid_to,evidence_quote,evidence_start,evidence_end,created)
                       values(?,?,?,?,?,?,?,?,?,?,null,?,?,?,?)""",
                    (
                        self.b,
                        self.n,
                        self.attempt_id,
                        version_id,
                        change["kind"],
                        change["subject"],
                        change["predicate"],
                        str(change["value"]),
                        change.get("holder", ""),
                        self.n,
                        change["evidence"],
                        change["start"],
                        change["end"],
                        time.time(),
                    ),
                )
            for op in thread_ops:
                c.execute(
                    """insert into thread_events(book,chapter,attempt_id,version_id,thread_key,action,title,kind,
                       must_payoff,due_from,due_to,evidence_quote,evidence_start,evidence_end,note,created)
                       values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        self.b,
                        self.n,
                        self.attempt_id,
                        version_id,
                        op["key"],
                        op["action"],
                        op.get("title", ""),
                        op.get("kind", "promise"),
                        1 if op.get("must_payoff") else 0,
                        op.get("due_from"),
                        op.get("due_to"),
                        op["evidence"],
                        op["start"],
                        op["end"],
                        op.get("note", ""),
                        time.time(),
                    ),
                )
            update_memory_entities(c, self.b, memory, self.n)
            record_character_activity(
                c,
                self.b,
                self.n,
                text,
                entry,
                memory,
                str(self.attempt_id or ""),
            )
            c.execute(
                "update chapter_attempts set selected=0 where book=? and n=?", (self.b, self.n)
            )
            c.execute(
                "update chapter_attempts set state='committed',selected=1,reason='',updated=? where id=?",
                (time.time(), self.attempt_id),
            )
            selected = mark_selected_path(c, self.b, self.deps[0])
            c.execute("update tasks set seq=? where id=? and book=?", (seq, self.deps[0], self.b))
            log_event(
                c,
                self.deps[0],
                "commit",
                {
                    "章": self.n,
                    "标题": entry["title"],
                    "字数": len("".join(text.split())),
                    "attempt": self.attempt_id,
                    "version": version_no,
                    "有效路径任务": len(selected),
                    "状态事件": len(state_changes),
                    "线索操作": len(thread_ops),
                },
            )


def run(b):
    from engine import compose

    j = Job(b)
    kind = "done"
    try:
        compose(j)
        partial = int(j.a.get("plan_count", j.a["count"])) > int(j.a["count"])
        status, reason = ("本次完成" if partial else "已完结"), ""
    except Interrupted:
        return {"status": "已中断", "kind": "interrupted"}
    except ModelUnknown:
        status, reason = (
            "待核对",
            "模型请求中断，结果未知。请先查服务商记录，核对费用后再重新请求。",
        )
        mark_attempt(j.attempt_id, "unknown", reason)
        with db() as c:
            c.execute(
                "update books set status=?,reason=? where id=?", (status, reason, b)
            )
        return {"status": status, "kind": "unknown", "reason": reason}
    except Exception as e:
        status = "待处理"
        kind = "quality" if getattr(e, "quality_blocked", False) else (
            "transient" if isinstance(e, ValueError) else "error"
        )
        if getattr(e, "quality_blocked", False):
            mark_attempt(j.attempt_id, "blocked", str(e))
        reason = (
            str(e)[:400]
            if isinstance(e, ValueError)
            else f"执行异常 {type(e).__name__}，已保留检查点"
        )
        if not isinstance(e, ValueError) or os.getenv("MOXU_DEBUG_ERRORS") == "1":
            import traceback

            traceback.print_exc()
    with db() as c:
        c.execute(
            "update books set status=?,reason=?,updated=? where id=? and version=?",
            (status, reason, time.time(), b, j.ver),
        )
        done = c.execute(
            "select count(*) from chapters where book=?", (b,)
        ).fetchone()[0]
        return {
            "status": status,
            "kind": kind,
            "reason": reason,
            "done": done,
            "version": j.ver,
        }
    done = 0
    with db() as c:
        done = c.execute(
            "select count(*) from chapters where book=?", (b,)
        ).fetchone()[0]
    return {
        "status": status,
        "kind": "done",
        "reason": reason,
        "done": done,
        "version": j.ver,
    }


def run_auto(b):
    """Automatically resume bounded quality/transient failures in the same worker."""
    restarts = int(os.getenv("MOXU_AUTO_RESTARTS", "3"))
    same_failure_limit = max(2, int(os.getenv("MOXU_SAME_FAILURE_LIMIT", "2")))
    delay = float(os.getenv("MOXU_AUTO_RETRY_DELAY", "0.5"))
    consecutive = 0
    last_done = -1
    non_auto = (
        "调用已达到授权上限",
        "恢复模型密钥",
        "恢复此前模型配置",
        "章节规划数量不合",
        "请先恢复",
        "本章模型调用",
    )
    while True:
        result = run(b)
        if result.get("status") != "待处理":
            return result
        if result.get("kind") not in ("quality", "transient"):
            return result
        if any(marker in str(result.get("reason") or "") for marker in non_auto):
            return result
        done = int(result.get("done") or 0)
        if done != last_done:
            consecutive = 0
            last_done = done
        if result.get("kind") in ("quality", "transient"):
            with db() as c:
                latest = c.execute(
                    """select failure_fingerprint from chapter_attempts
                       where book=? and n=? and state='blocked'
                       order by ordinal desc limit 1""",
                    (b, done + 1),
                ).fetchone()
                fingerprint = latest["failure_fingerprint"] if latest else ""
                same = (
                    c.execute(
                        """select count(*) from chapter_attempts
                           where book=? and n=? and state='blocked'
                             and failure_fingerprint=?""",
                        (b, done + 1, fingerprint),
                    ).fetchone()[0]
                    if fingerprint
                    else 0
                )
            if fingerprint and same >= same_failure_limit:
                return result
        if consecutive >= restarts:
            return result
        with db() as c:
            row = c.execute(
                "select status from books where id=?", (b,)
            ).fetchone()
        if not row or row["status"] != "待处理":
            return result
        consecutive += 1
        try:
            control(b, "resume")
        except ValueError:
            return result
        if delay > 0:
            time.sleep(min(2.0, delay * consecutive))
        with db() as c:
            row = c.execute(
                "select status from books where id=?", (b,)
            ).fetchone()
        if not row or row["status"] != "运行中":
            return result


def launch(b):
    def job():
        try:
            run_auto(b)
        finally:
            with lock:
                workers.discard(b)

    with lock:
        if b not in workers:
            workers.add(b)
            threading.Thread(target=job, daemon=True).start()


def scheduler():
    while True:
        with db() as c:
            for r in c.execute("select id from books where status='运行中'"):
                launch(r[0])
        time.sleep(0.25)


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def end_headers(self):
        if not self.path.startswith("/api/"):
            self.send_header(
                "Cache-Control", "no-store, no-cache, must-revalidate, max-age=0"
            )
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
        super().end_headers()

    def reply(self, v, status=200, filename=None):
        raw = (v if filename else dump(v)).encode()
        self.send_response(status)
        self.send_header(
            "Content-Type",
            ("text/plain" if filename else "application/json") + "; charset=UTF-8",
        )
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        if filename:
            self.send_header(
                "Content-Disposition", "attachment; filename*=UTF-8''" + quote(filename)
            )
        self.end_headers()
        self.wfile.write(raw)

    def api(self, post=False):
        global config
        import extensions

        url = urlparse(self.path)
        action = url.path.split("/")[-1]
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            host = self.headers.get("Host", "")
            if host not in (
                f"127.0.0.1:{self.server.server_port}",
                f"localhost:{self.server.server_port}",
            ):
                raise ValueError("仅限本地访问")
            if post:
                if (
                    self.headers.get("Origin", "http://" + host) != "http://" + host
                    or self.headers.get_content_type() != "application/json"
                ):
                    raise ValueError("请求来源无效")
                p = json.loads(
                    self.rfile.read(min(int(self.headers["Content-Length"]), 262144))
                )
                if action == "skill-suggestions":
                    return self.reply(
                        extensions.suggest_skills(p.get("settings") or {})
                    )
                if action == "extension-save":
                    return self.reply(extensions.save_extension(p))
                if action == "extension-toggle":
                    return self.reply(extensions.toggle_extension(p))
                if action == "extension-delete":
                    return self.reply(extensions.delete_extension(p))
                if action == "extension-check":
                    return self.reply(extensions.check_extension(p))
                if action == "extension-trust":
                    return self.reply(extensions.trust_extension(p))
                if action == "extension-run":
                    return self.reply(extensions.run_tool(p))
                if action == "extension-install":
                    return self.reply(extensions.install_catalog(p))
                if action == "start":
                    return self.reply(create(p))
                if action == "delete-book":
                    return self.reply(
                        delete_book(
                            p["id"],
                            str(p.get("title") or ""),
                            bool(p.get("confirmed")),
                        )
                    )
                if action == "rewrite-from-scratch":
                    return self.reply(
                        rewrite_book_from_scratch(
                            p["id"],
                            bool(p.get("confirmed")),
                        )
                    )
                if action == "character-save":
                    return self.reply(save_character_profile(p))
                if action == "character-status":
                    return self.reply(set_character_status(p))
                if action == "character-relationship-save":
                    return self.reply(save_character_relationship(p))
                if action == "character-relationship-delete":
                    return self.reply(delete_character_relationship(p))
                if action == "config":
                    u = p["url"].strip().rstrip("/")
                    parsed = urlparse(u)
                    if parsed.scheme != "https" and not (
                        parsed.scheme == "http"
                        and parsed.hostname in ("localhost", "127.0.0.1")
                    ):
                        raise ValueError("请使用 HTTPS 或本机地址")
                    config = dict(
                        url=u,
                        model=p["model"].strip(),
                        key=p["key"] or (config["key"] if u == config["url"] else ""),
                    )
                elif action == "model-profile-save":
                    return self.reply(save_model_profile(p))
                elif action == "model-profile-delete":
                    return self.reply(delete_model_profile(p["id"]))
                elif action == "model-role-route":
                    return self.reply(
                        assign_role_model(p["role"], p.get("profile_id") or "")
                    )
                elif action == "model-default-profile":
                    return self.reply(set_default_model_profile(p["id"]))
                elif action == "model-profile-test":
                    return self.reply(test_model_profile(p))
                elif action == "model-profile-models":
                    return self.reply(list_model_profile_models(p))
                elif action in ("pause", "resume", "reconciled"):
                    control(p["id"], action, p.get("limit"))
                else:
                    raise ValueError("无效操作")
                return self.reply(True)
            if action == "extensions":
                return self.reply(extensions.list_view())
            if action == "list":
                default_model = resolve_model_profile("")
                return self.reply(
                    dict(
                        books=list_books(),
                        url=(default_model or {}).get("url") or config["url"],
                        model=(default_model or {}).get("model") or config["model"],
                        hasKey=bool((default_model or {}).get("api_key") or config["key"]),
                        modelProfileId=(default_model or {}).get("id") or "",
                        modelProfiles=len(model_settings_view()["profiles"]),
                    )
                )
            if action == "model-settings":
                return self.reply(model_settings_view())
            b = q["id"]
            if action == "character":
                return self.reply(
                    character_profile_detail(b, q["character"])
                )
            if action == "reader-catalog":
                return self.reply(reader_catalog(b))
            if action == "book":
                return self.reply(snapshot(b, int(q.get("since", "-1"))))
            if action == "trace":
                return self.reply(trace(b, int(q["task"]), int(q.get("since", "0"))))
            if action == "chapter":
                with db() as c:
                    return self.reply(
                        dict(
                            c.execute(
                                "select * from chapters where book=? and n=?",
                                (b, int(q["n"])),
                            ).fetchone()
                        )
                    )
            if action == "export":
                with db() as c:
                    title = book(c, b)["title"]
                return self.reply(
                    export(b, q["format"] == "md"),
                    filename=title + (".md" if q["format"] == "md" else ".txt"),
                )
            raise ValueError("未知接口")
        except (ValueError, TypeError, KeyError) as e:
            self.reply(str(e), 400)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self.api()
        return super().do_GET()

    def do_POST(self):
        self.api(True)


if __name__ == "__main__":
    http = ThreadingHTTPServer(
        ("127.0.0.1", int(os.getenv("PORT", "8736"))),
        functools.partial(Handler, directory="dist"),
    )
    init(os.getenv("MOXU_DATA", "data"))
    threading.Thread(target=scheduler, daemon=True).start()
    print("墨序 http://127.0.0.1:" + str(http.server_port), flush=True)
    http.serve_forever()
