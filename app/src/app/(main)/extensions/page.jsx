import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import {
  Blocks,
  BookOpenCheck,
  CheckCircle2,
  CircleAlert,
  ExternalLink,
  KeyRound,
  Link2,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  ShieldCheck,
  TerminalSquare,
  Trash2,
  X,
} from "lucide-react";

const labels = {
  builtin: "内置工具",
  skill: "Skill",
  mcp: "MCP",
};

function ToolBadge({ ok, children }) {
  return (
    <span className={ok ? "ext-badge ok" : "ext-badge warn"}>{children}</span>
  );
}

function RolePicker({ roles, value, onChange }) {
  return (
    <div className="ext-roles">
      {roles.map((role) => (
        <label key={role}>
          <input
            type="checkbox"
            checked={value.includes(role)}
            onChange={(e) =>
              onChange(
                e.target.checked
                  ? [...value, role]
                  : value.filter((x) => x !== role),
              )
            }
          />
          {role}
        </label>
      ))}
    </div>
  );
}

function Modal({ title, children, onClose }) {
  return (
    <div className="modal ext-modal">
      <div className="card">
        <h3>
          {title}
          <button className="right" onClick={onClose} aria-label="关闭">
            <X />
          </button>
        </h3>
        {children}
      </div>
    </div>
  );
}

function McpForm({ initial, roles, onSave, onClose }) {
  const item = initial || {};
  const config = item.config || {};
  const [form, setForm] = useState({
    id: item.id || "",
    name: item.name || "",
    description: item.description || "",
    url: config.url || "",
    token: "",
    authMode: config.authMode || "header",
    authName: config.authName || config.tokenHeader || "Authorization",
    timeout: config.timeout || 12,
    allowPrivate: !!config.allowPrivate,
    autoApprove: !!config.autoApprove,
    roles: config.roles || ["逻辑审查员", "文学编辑"],
    source_url: item.source_url || "",
  });
  const patch = (value) =>
    setForm((old) => ({ ...old, ...value }));
  return (
    <Modal title={item.id ? "编辑 MCP Server" : "添加 MCP Server"} onClose={onClose}>
      <form
        className="ext-form"
        onSubmit={(e) => {
          e.preventDefault();
          onSave({ ...form, kind: "mcp", enabled: !!item.enabled });
        }}
      >
        <label>
          <span>名称</span>
          <input
            required
            value={form.name}
            onChange={(e) => patch({ name: e.target.value })}
          />
        </label>
        <label>
          <span>HTTP MCP 端点</span>
          <input
            required
            type="url"
            placeholder="https://example.com/mcp"
            value={form.url}
            onChange={(e) => patch({ url: e.target.value })}
          />
          <small>
            远程端点必须 HTTPS；本机可用 http://127.0.0.1:端口。
          </small>
        </label>
        <label>
          <span>说明</span>
          <input
            value={form.description}
            onChange={(e) => patch({ description: e.target.value })}
          />
        </label>
        <div className="ext-form-grid">
          <label>
            <span>认证位置</span>
            <select
              value={form.authMode}
              onChange={(e) =>
                patch({
                  authMode: e.target.value,
                  authName: e.target.value === "header" ? "Authorization" : "",
                })
              }
            >
              <option value="header">请求头</option>
              <option value="query">URL 查询参数</option>
              <option value="path">URL 路径 {"{token}"}</option>
            </select>
          </label>
          <label>
            <span>
              {form.authMode === "header"
                ? "认证头名称"
                : form.authMode === "query"
                  ? "查询参数名"
                  : "路径占位符"}
            </span>
            <input
              disabled={form.authMode === "path"}
              value={form.authMode === "path" ? "{token}" : form.authName}
              onChange={(e) => patch({ authName: e.target.value })}
            />
          </label>
          <label>
            <span>Token / PAT</span>
            <input
              type="password"
              autoComplete="off"
              placeholder={
                config.hasToken ? "已配置；留空保持不变" : "可留空；仅驻留当前进程"
              }
              value={form.token}
              onChange={(e) => patch({ token: e.target.value })}
            />
          </label>
          <label>
            <span>超时（秒）</span>
            <input
              type="number"
              min="3"
              max="30"
              value={form.timeout}
              onChange={(e) => patch({ timeout: Number(e.target.value) })}
            />
          </label>
          <label>
            <span>来源</span>
            <input
              type="url"
              placeholder="https://github.com/..."
              value={form.source_url}
              onChange={(e) => patch({ source_url: e.target.value })}
            />
          </label>
        </div>
        <div>
          <b>允许调用的角色</b>
          <RolePicker
            roles={roles}
            value={form.roles}
            onChange={(roles) => patch({ roles })}
          />
        </div>
        <div className="ext-checks">
          <label>
            <input
              type="checkbox"
              checked={form.allowPrivate}
              onChange={(e) => patch({ allowPrivate: e.target.checked })}
            />
            允许解析到内网地址（仅用于明确配置的本机/内网 MCP）
          </label>
        </div>
        <div className="ext-warning">
          <CircleAlert />
          墨序不会执行 MCP 仓库中的安装命令。请自行运行可信 Server；Token
          只保存在当前服务进程，重启后需重填。保存后需先“发现工具”，检查工具清单再批准自动调用。
          查询/路径认证的密钥只在发请求时由内存拼接，不写入已保存 URL。
        </div>
        <div className="ext-actions">
          <button type="button" onClick={onClose}>
            取消
          </button>
          <button className="primary">保存配置</button>
        </div>
      </form>
    </Modal>
  );
}

function SkillForm({ initial, roles, onSave, onClose }) {
  const config = initial?.config || {};
  const pack = config.style_pack || {};
  const paragraph = pack.paragraph_profile || {};
  const [form, setForm] = useState({
    id: initial?.id || "",
    name: initial?.name || "",
    description: initial?.description || "",
    roles: config.roles || ["主笔作家"],
    content: config.content || "",
    source_url: initial?.source_url || "",
    license: config.license || "",
    version: config.version || "",
    attribution: config.attribution || "",
    enabled: !!initial?.enabled,
    style_pack_enabled: !!config.style_pack,
    style_genre: pack.genre || "",
    style_auto_bind: pack.auto_bind !== false,
    style_genre_terms: (pack.genre_terms || []).join("、"),
    style_positioning: pack.positioning || "",
    style_reader_promise: pack.reader_promise || "",
    style_story_rules: pack.story_rules || "",
    style_prose_rules: pack.prose_rules || "",
    style_narrative_distance: pack.narrative_distance || "",
    style_rhythm: pack.rhythm || "",
    style_power_expression: pack.power_expression || "",
    style_progression: pack.progression || "",
    style_dialogue: pack.dialogue || "",
    style_ending: pack.ending || "",
    style_paragraph_target: paragraph.target_chars || 45,
    style_short_ratio: paragraph.short_ratio_min ?? 0.2,
    style_long_ratio: paragraph.long_ratio_min ?? 0.1,
    style_very_long_ratio: paragraph.very_long_ratio_min ?? 0.015,
    style_dialogue_ratio: paragraph.dialogue_ratio_min ?? 0.18,
    style_dialogue_paragraph_ratio:
      paragraph.dialogue_paragraph_ratio_min ?? 0.35,
    style_near_median_run: paragraph.near_median_run_max ?? 3,
    style_positive_examples: pack.positive_examples || "",
    style_negative_examples: pack.negative_examples || "",
  });
  const patch = (value) => setForm((old) => ({ ...old, ...value }));
  return (
    <Modal
      title={
        form.style_pack_enabled
          ? initial
            ? "编辑题材文风包"
            : "新建题材文风包"
          : initial
            ? "编辑 Skill"
            : "新建 Skill"
      }
      onClose={onClose}
    >
      <form
        className="ext-form"
        onSubmit={(e) => {
          e.preventDefault();
          const { style_pack_enabled, ...base } = form;
          onSave({
            ...base,
            kind: "skill",
            style_pack: style_pack_enabled
              ? {
                  genre: form.style_genre,
                  auto_bind: form.style_auto_bind,
                  genre_terms: form.style_genre_terms,
                  positioning: form.style_positioning,
                  reader_promise: form.style_reader_promise,
                  story_rules: form.style_story_rules,
                  prose_rules: form.style_prose_rules,
                  narrative_distance: form.style_narrative_distance,
                  rhythm: form.style_rhythm,
                  power_expression: form.style_power_expression,
                  progression: form.style_progression,
                  dialogue: form.style_dialogue,
                  ending: form.style_ending,
                  paragraph_profile: {
                    target_chars: Number(form.style_paragraph_target),
                    short_ratio_min: Number(form.style_short_ratio),
                    long_ratio_min: Number(form.style_long_ratio),
                    very_long_ratio_min: Number(form.style_very_long_ratio),
                    dialogue_ratio_min: Number(form.style_dialogue_ratio),
                    dialogue_paragraph_ratio_min: Number(
                      form.style_dialogue_paragraph_ratio,
                    ),
                    near_median_run_max: Number(form.style_near_median_run),
                  },
                  positive_examples: form.style_positive_examples,
                  negative_examples: form.style_negative_examples,
                }
              : null,
          });
        }}
      >
        <div className="ext-form-grid">
          <label>
            <span>名称</span>
            <input
              required
              value={form.name}
              onChange={(e) => patch({ name: e.target.value })}
            />
          </label>
          <label>
            <span>来源 URL</span>
            <input
              value={form.source_url}
              placeholder="https://github.com/..."
              onChange={(e) => patch({ source_url: e.target.value })}
            />
          </label>
          <label>
            <span>许可证</span>
            <input
              value={form.license}
              onChange={(e) => patch({ license: e.target.value })}
            />
          </label>
          <label>
            <span>版本 / commit</span>
            <input
              value={form.version}
              onChange={(e) => patch({ version: e.target.value })}
            />
          </label>
        </div>
        <label>
          <span>说明</span>
          <input
            value={form.description}
            onChange={(e) => patch({ description: e.target.value })}
          />
        </label>
        <div>
          <b>注入到哪些角色</b>
          <RolePicker
            roles={roles}
            value={form.roles}
            onChange={(roles) => patch({ roles })}
          />
        </div>
        <div className="ext-checks">
          <label>
            <input
              type="checkbox"
              checked={form.style_pack_enabled}
              onChange={(e) => {
                const checked = e.target.checked;
                patch({
                  style_pack_enabled: checked,
                  roles:
                    checked && !form.roles.includes("文风润色师")
                      ? ["总导演", "编剧", "主笔作家", "文风润色师"]
                      : form.roles,
                });
              }}
            />
            作为“题材主场文风”使用：创建对应题材小说时自动绑定，并分别驱动故事设计、主笔和文风润色
          </label>
        </div>
        {form.style_pack_enabled && (
          <section className="style-pack-config">
            <div className="ext-form-grid">
              <label>
                <span>题材名称</span>
                <input
                  required
                  placeholder="例如：玄幻、末日、悬疑"
                  value={form.style_genre}
                  onChange={(e) => patch({ style_genre: e.target.value })}
                />
              </label>
              <label>
                <span>自动绑定关键词</span>
                <input
                  required
                  placeholder="用逗号或顿号分隔，例如：玄幻、仙侠、修仙"
                  value={form.style_genre_terms}
                  onChange={(e) => patch({ style_genre_terms: e.target.value })}
                />
              </label>
            </div>
            <div className="ext-checks">
              <label>
                <input
                  type="checkbox"
                  checked={form.style_auto_bind}
                  onChange={(e) => patch({ style_auto_bind: e.target.checked })}
                />
                创建匹配题材任务时自动绑定该文风包
              </label>
            </div>
            <label>
              <span>文风定位</span>
              <input
                value={form.style_positioning}
                placeholder="一句说清目标读者与核心阅读体验"
                onChange={(e) => patch({ style_positioning: e.target.value })}
              />
            </label>
            <label>
              <span>读者承诺</span>
              <textarea
                rows="3"
                value={form.style_reader_promise}
                onChange={(e) => patch({ style_reader_promise: e.target.value })}
              />
            </label>
            <label>
              <span>故事层规则（总导演、编剧、主笔）</span>
              <textarea
                rows="7"
                value={form.style_story_rules}
                onChange={(e) => patch({ style_story_rules: e.target.value })}
              />
            </label>
            <label>
              <span>文笔层规则（文风润色师）</span>
              <textarea
                rows="7"
                value={form.style_prose_rules}
                onChange={(e) => patch({ style_prose_rules: e.target.value })}
              />
            </label>
            <details className="ext-style-advanced">
              <summary>叙事、节奏与场景参数</summary>
              <div className="ext-form-grid">
                <label>
                  <span>叙述方式</span>
                  <input
                    value={form.style_narrative_distance}
                    onChange={(e) =>
                      patch({ style_narrative_distance: e.target.value })
                    }
                  />
                </label>
                <label>
                  <span>节奏与段落</span>
                  <input
                    value={form.style_rhythm}
                    onChange={(e) => patch({ style_rhythm: e.target.value })}
                  />
                </label>
                <label>
                  <span>力量 / 世界呈现</span>
                  <input
                    value={form.style_power_expression}
                    onChange={(e) =>
                      patch({ style_power_expression: e.target.value })
                    }
                  />
                </label>
                <label>
                  <span>推进与回报</span>
                  <input
                    value={form.style_progression}
                    onChange={(e) => patch({ style_progression: e.target.value })}
                  />
                </label>
                <label>
                  <span>对话规则</span>
                  <input
                    value={form.style_dialogue}
                    onChange={(e) => patch({ style_dialogue: e.target.value })}
                  />
                </label>
                <label>
                  <span>章末规则</span>
                  <input
                    value={form.style_ending}
                    onChange={(e) => patch({ style_ending: e.target.value })}
                  />
                </label>
              </div>
              <div className="ext-form-grid">
                <label>
                  <span>中位段长参考（字）</span>
                  <input
                    type="number"
                    min="20"
                    max="200"
                    value={form.style_paragraph_target}
                    onChange={(e) =>
                      patch({ style_paragraph_target: e.target.value })
                    }
                  />
                </label>
                <label>
                  <span>短段参考下限</span>
                  <input
                    type="number"
                    min="0"
                    max="1"
                    step="0.01"
                    value={form.style_short_ratio}
                    onChange={(e) =>
                      patch({ style_short_ratio: e.target.value })
                    }
                  />
                </label>
                <label>
                  <span>长段（≥101字）下限</span>
                  <input
                    type="number"
                    min="0"
                    max="1"
                    step="0.01"
                    value={form.style_long_ratio}
                    onChange={(e) =>
                      patch({ style_long_ratio: e.target.value })
                    }
                  />
                </label>
                <label>
                  <span>超长段（≥161字）下限</span>
                  <input
                    type="number"
                    min="0"
                    max="1"
                    step="0.01"
                    value={form.style_very_long_ratio}
                    onChange={(e) =>
                      patch({ style_very_long_ratio: e.target.value })
                    }
                  />
                </label>
                <label>
                  <span>对白占比参考下限</span>
                  <input
                    type="number"
                    min="0"
                    max="1"
                    step="0.01"
                    value={form.style_dialogue_ratio}
                    onChange={(e) =>
                      patch({ style_dialogue_ratio: e.target.value })
                    }
                  />
                </label>
                <label>
                  <span>含对白段落比例下限</span>
                  <input
                    type="number"
                    min="0"
                    max="1"
                    step="0.01"
                    value={form.style_dialogue_paragraph_ratio}
                    onChange={(e) =>
                      patch({
                        style_dialogue_paragraph_ratio: e.target.value,
                      })
                    }
                  />
                </label>
                <label>
                  <span>近似段长最长连续数</span>
                  <input
                    type="number"
                    min="1"
                    max="12"
                    step="1"
                    value={form.style_near_median_run}
                    onChange={(e) =>
                      patch({ style_near_median_run: e.target.value })
                    }
                  />
                </label>
              </div>
              <label>
                <span>原创正例</span>
                <textarea
                  rows="4"
                  value={form.style_positive_examples}
                  onChange={(e) =>
                    patch({ style_positive_examples: e.target.value })
                  }
                />
              </label>
              <label>
                <span>原创反例</span>
                <textarea
                  rows="3"
                  value={form.style_negative_examples}
                  onChange={(e) =>
                    patch({ style_negative_examples: e.target.value })
                  }
                />
              </label>
            </details>
          </section>
        )}
        <label>
          <span>Skill 正文（Markdown / SKILL.md 主体）</span>
          <textarea
            required
            rows="13"
            value={form.content}
            onChange={(e) => patch({ content: e.target.value })}
          />
          <small>{form.content.length} / 12000 字符</small>
        </label>
        <label>
          <span>署名与来源说明</span>
          <input
            value={form.attribution}
            onChange={(e) => patch({ attribution: e.target.value })}
          />
        </label>
        <div className="ext-actions">
          <button type="button" onClick={onClose}>
            取消
          </button>
          <button className="primary">
            {form.style_pack_enabled ? "保存文风包" : "保存 Skill"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function Extensions({ data }) {
  const [view, setView] = useState({ extensions: [], catalog: [], roles: [] });
  const [tab, setTab] = useState("catalog");
  const [editing, setEditing] = useState(null);
  const [message, setMessage] = useState("");
  const [running, setRunning] = useState(null);
  const [tool, setTool] = useState(null);
  const [args, setArgs] = useState("{}");
  const [result, setResult] = useState(null);
  const refresh = () =>
    api("extensions")
      .then((next) => setView(next))
      .catch((e) => setMessage(e.message));
  useEffect(() => {
    refresh();
  }, []);
  const act = async (action, payload) => {
    try {
      await api(action, payload);
      setMessage("操作已完成");
      await refresh();
    } catch (e) {
      setMessage(e.message);
    }
  };
  const save = async (payload) => {
    await act("extension-save", payload);
    setEditing(null);
  };
  const check = async (id) => {
    setRunning(id);
    try {
      const out = await api("extension-check", { id });
      setMessage(out.message);
      await refresh();
    } catch (e) {
      setMessage(e.message);
    } finally {
      setRunning(null);
    }
  };
  const run = async () => {
    try {
      const parsed = JSON.parse(args);
      const out = await api("extension-run", {
        ...tool,
        arguments: parsed,
        book: data.books?.[0]?.id,
      });
      setResult(out);
      await refresh();
    } catch (e) {
      setMessage(e.message);
    }
  };
  const extensions = view.extensions || [];
  const catalog = view.catalog || [];
  const skills = extensions.filter((x) => x.kind === "skill");
  const mcps = extensions.filter((x) => x.kind === "mcp");
  const builtins = extensions.filter((x) => x.kind === "builtin");
  const visible =
    tab === "skills"
      ? skills
      : tab === "mcp"
        ? mcps
        : tab === "tools"
          ? [...builtins, ...mcps]
          : [];
  const tabs = [
    ["catalog", "GitHub 推荐", <Blocks key="i" />],
    ["skills", `Skills ${skills.length}`, <BookOpenCheck key="i" />],
    ["mcp", `MCP ${mcps.length}`, <Link2 key="i" />],
    ["tools", `工具 ${builtins.reduce((n, x) => n + x.tools.length, 0) + mcps.reduce((n, x) => n + x.tools.length, 0)}`, <TerminalSquare key="i" />],
  ];
  return (
    <div className="extensions-page">
      <header className="ext-hero">
        <div>
          <h2>扩展与工具</h2>
          <p>
            按角色装配 Skill、只读上下文工具和已审批的远程 MCP。状态账本与审稿门禁仍由墨序本地控制。
          </p>
        </div>
        <div className="ext-hero-actions">
          <button onClick={refresh}>
            <RefreshCw />
            刷新
          </button>
          <button className="primary" onClick={() => setEditing({ mode: "mcp" })}>
            <Plus />
            添加 MCP
          </button>
          <button onClick={() => setEditing({ mode: "skill" })}>
            <Plus />
            新建 Skill
          </button>
        </div>
      </header>
      <div className="ext-tabs">
        {tabs.map(([value, label, icon]) => (
          <button
            key={value}
            className={tab === value ? "active" : ""}
            onClick={() => setTab(value)}
          >
            {icon}
            {label}
          </button>
        ))}
        {message && (
          <div className="ext-message" role="status">
            {message}
          </div>
        )}
      </div>

      {tab === "catalog" && (
        <section className="catalog-grid">
          {catalog.map((item) => (
            <article key={item.id} className="catalog-card">
              <header>
                <span className={`risk risk-${item.risk[0]}`}>{item.risk}</span>
                <em>{item.license}</em>
              </header>
              <h3>{item.name}</h3>
              <small>{item.repo}</small>
              <p>{item.recommendation}</p>
              <footer>
                <a href={item.url} target="_blank" rel="noreferrer">
                  GitHub
                  <ExternalLink />
                </a>
                {item.builtin ? (
                  <span className="ext-badge ok">已内置</span>
                ) : item.preset || item.template ? (
                  <button
                    className={item.installed ? "" : "primary"}
                    onClick={() => {
                      if (item.installed) {
                        setTab(item.kind === "skill" ? "skills" : "mcp");
                      } else {
                        act("extension-install", { id: item.id });
                      }
                    }}
                  >
                    {item.installed ? "查看已加入" : "加入墨序"}
                  </button>
                ) : (
                  <span className="ext-note">仅作外部参考</span>
                )}
              </footer>
            </article>
          ))}
          <div className="catalog-note">
            <ShieldCheck />
            <div>
              <b>审核策略</b>
              <p>
                仅预置 MIT 文本 Skill 与只读 HTTP 配置模板；不复制
                AGPL 代码，不自动运行未知安装脚本，不开放宿主 Shell。
                GitHub 数据核验日期：2026-12-27。
              </p>
            </div>
          </div>
        </section>
      )}

      {tab !== "catalog" && (
        <section className="ext-list">
          {visible.map((item) => {
            const config = item.config || {};
            const health = config.health;
            const editable =
              item.kind !== "builtin" && !item.id.startsWith("builtin-");
            const canAddConfig =
              item.kind === "mcp" && item.id.startsWith("community-");
            return (
              <article key={item.id} className="ext-card">
                <header>
                  <div className={`ext-icon ${item.kind}`}>
                    {item.kind === "mcp" ? <Link2 /> : <BookOpenCheck />}
                  </div>
                  <div>
                    <h3>{item.name}</h3>
                    <small>
                      {labels[item.kind]} · {item.id}
                    </small>
                  </div>
                  <div className="ext-card-state">
                    {config.style_pack?.genre && (
                      <ToolBadge ok>
                        文风包 · {config.style_pack.genre}
                      </ToolBadge>
                    )}
                    {health && (
                      <ToolBadge ok={health.ok}>
                        {health.ok ? "连接正常" : "连接失败"}
                      </ToolBadge>
                    )}
                    <button
                      className={item.enabled ? "ext-toggle on" : "ext-toggle"}
                      onClick={() =>
                        act("extension-toggle", {
                          id: item.id,
                          enabled: !item.enabled,
                        })
                      }
                    >
                      {item.enabled ? "已启用" : "已停用"}
                    </button>
                  </div>
                </header>
                <p>{item.description || "暂无说明"}</p>
                {item.kind === "mcp" && config.url && (
                  <code>{config.url}</code>
                )}
                {item.source_url && (
                  <small className="ext-source">
                    来源：{item.source_url}
                  </small>
                )}
                {health && (
                  <div className="ext-health" data-ok={health.ok}>
                    {health.ok ? <CheckCircle2 /> : <CircleAlert />}
                    {health.message}
                  </div>
                )}
                {!!item.tools?.length && (
                  <div className="ext-tool-chips">
                    {item.tools.map((t) => (
                      <button
                        key={t.name}
                        onClick={() => {
                          setTool({
                            id: item.id,
                            tool: t.name,
                          });
                          setArgs("{}");
                          setResult(null);
                        }}
                      >
                        {t.name}
                        {item.kind === "mcp" && !t.approved && " · 待批准"}
                      </button>
                    ))}
                  </div>
                )}
                <footer className="ext-card-actions">
                  {item.kind === "mcp" && (
                    <>
                      <button
                        disabled={running === item.id}
                        onClick={() => check(item.id)}
                      >
                        <RefreshCw />
                        {running === item.id ? "检查中…" : "发现工具"}
                      </button>
                      {health?.ok && !config.autoApprove && (
                        <button
                          onClick={() =>
                            act("extension-trust", {
                              id: item.id,
                              autoApprove: true,
                            })
                          }
                        >
                          <ShieldCheck />
                          批准自动调用
                        </button>
                      )}
                    </>
                  )}
                  {editable && (
                    <button
                      onClick={() =>
                        setEditing({
                          mode: item.kind,
                          item,
                        })
                      }
                    >
                      <Pencil />
                      编辑
                    </button>
                  )}
                  {!item.builtin_definition && !item.id.startsWith("builtin-") && (
                    <button
                      className="danger"
                      onClick={() => {
                        if (confirm(`删除扩展“${item.name}”？`))
                          act("extension-delete", { id: item.id });
                      }}
                    >
                      <Trash2 />
                      删除
                    </button>
                  )}
                </footer>
              </article>
            );
          })}
          {!visible.length && (
            <p className="empty">
              暂无配置。可从 GitHub 推荐中加入 Skill，或添加 HTTP MCP。
            </p>
          )}
        </section>
      )}

      {editing?.mode === "mcp" && (
        <McpForm
          initial={editing.item}
          roles={view.roles}
          onSave={save}
          onClose={() => setEditing(null)}
        />
      )}
      {editing?.mode === "skill" && (
        <SkillForm
          initial={editing.item}
          roles={view.roles}
          onSave={save}
          onClose={() => setEditing(null)}
        />
      )}
      {tool && (
        <Modal title={`测试工具 · ${tool.tool}`} onClose={() => setTool(null)}>
          <div className="ext-tool-run">
            <label>
              <span>JSON 参数</span>
              <textarea
                rows="6"
                value={args}
                onChange={(e) => setArgs(e.target.value)}
              />
            </label>
            <button className="primary" onClick={run}>
              <Play />
              运行测试
            </button>
            {result != null && <pre>{JSON.stringify(result, null, 2)}</pre>}
          </div>
        </Modal>
      )}
    </div>
  );
}
