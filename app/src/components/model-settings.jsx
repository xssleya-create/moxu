import { api } from "@/lib/api";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  Bot,
  Cable,
  Check,
  CheckCircle2,
  ChevronDown,
  KeyRound,
  Pencil,
  Plus,
  RefreshCw,
  ShieldCheck,
  Star,
  Trash2,
  X,
} from "lucide-react";

const defaults = {
  id: "",
  name: "",
  format: "openai",
  url: "https://api.openai.com/v1",
  model: "",
  api_key: "",
  max_tokens: 0,
  streaming: true,
  input_price: 0,
  output_price: 0,
  clear_key: false,
};

const formatLabels = {
  openai: "OpenAI 兼容",
  anthropic: "Anthropic 原生",
};

const profileOptionLabel = (profile) =>
  profile.name.includes(profile.model)
    ? profile.name
    : `${profile.name} · ${profile.model}`;

export function ModelSettings({ d, show, refresh }) {
  const [view, setView] = useState({
    profiles: [],
    roles: [],
    formats: [],
    routes: {},
    default_profile_id: "",
    secretPolicy: "",
  });
  const [form, setForm] = useState(defaults);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [modelOptions, setModelOptions] = useState([]);
  const [modelsBusy, setModelsBusy] = useState(false);
  const [modelMenuOpen, setModelMenuOpen] = useState(false);
  const editorRef = useRef(null);

  const apply = (next) => {
    setView(next || { ...view, profiles: [] });
    setError("");
  };

  useEffect(() => {
    api("model-settings")
      .then(apply)
      .catch((e) => setError(e.message));
  }, []);

  const current = useMemo(
    () => view.profiles.find((x) => x.id === form.id),
    [view.profiles, form.id],
  );

  const patch = (value) => {
    setForm((old) => ({ ...old, ...value }));
    setNotice("");
  };

  async function run(label, action, onSuccess) {
    setBusy(label);
    setError("");
    setNotice("");
    try {
      const result = await action();
      if (onSuccess) onSuccess(result);
      refresh();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  function editProfile(profile) {
    setForm({
      ...defaults,
      ...profile,
      api_key: "",
      clear_key: false,
      streaming: Boolean(profile.streaming),
      input_price: profile.input_price || 0,
      output_price: profile.output_price || 0,
    });
    setNotice("");
    setError("");
    setModelOptions(profile.model ? [profile.model] : []);
    setModelMenuOpen(false);
    editorRef.current?.scrollTo({ top: 0 });
    requestAnimationFrame(() => editorRef.current?.scrollTo({ top: 0 }));
  }

  function newProfile() {
    setForm({ ...defaults });
    setNotice("");
    setError("");
    setModelOptions([]);
    setModelMenuOpen(false);
    editorRef.current?.scrollTo({ top: 0 });
    requestAnimationFrame(() => editorRef.current?.scrollTo({ top: 0 }));
  }

  function changeFormat(format) {
    const oldDefault =
      form.url === "https://api.openai.com/v1" ||
      form.url === "https://api.anthropic.com/v1" ||
      !form.url;
    setModelOptions([]);
    setModelMenuOpen(false);
    patch({
      format,
      url: oldDefault
        ? format === "anthropic"
          ? "https://api.anthropic.com/v1"
          : "https://api.openai.com/v1"
        : form.url,
    });
  }

  async function fetchModels() {
    setModelsBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await api("model-profile-models", form);
      setModelOptions(result.models);
      setModelMenuOpen(true);
      setNotice(`已从接口获取 ${result.count} 个模型`);
    } catch (e) {
      setError(e.message);
    } finally {
      setModelsBusy(false);
    }
  }

  function saveProfile(event) {
    event.preventDefault();
    run(
      "save-profile",
      () => api("model-profile-save", form),
      (result) => {
        apply(result);
        const saved = result.profiles.find((x) => x.id === form.id);
        if (saved) {
          editProfile(saved);
          setNotice(`已保存模型配置：${saved.name}`);
        } else {
          newProfile();
          setNotice("已新建模型配置");
        }
      },
    );
  }

  function testProfile(profile = form) {
    run(
      "test-profile",
      () => api("model-profile-test", profile),
      (result) => {
        setNotice(
          `连接成功：${result.model} · ${result.elapsedMs}ms · ${
            result.preview || "已返回"
          }`,
        );
      },
    );
  }

  function removeProfile(profile) {
    if (
      !confirm(
        `删除模型配置“${profile.name}”？关联的角色路由会恢复为默认模型。`,
      )
    )
      return;
    run(
      "delete-profile",
      () => api("model-profile-delete", { id: profile.id }),
      (result) => {
        apply(result);
        if (form.id === profile.id) newProfile();
        setNotice(`已删除：${profile.name}`);
      },
    );
  }

  function makeDefault(profile) {
    run(
      "default-profile",
      () => api("model-default-profile", { id: profile.id }),
      (result) => {
        apply(result);
        setNotice(`默认模型已设为：${profile.name}`);
      },
    );
  }

  function routeRole(role, profileId) {
    run(
      "route-" + role,
      () => api("model-role-route", { role, profile_id: profileId }),
      (result) => {
        apply(result);
        const profile = result.profiles.find((x) => x.id === profileId);
        setNotice(
          profileId
            ? `${role} 已使用模型：${profile?.name || profileId}`
            : `${role} 已跟随默认模型`,
        );
      },
    );
  }

  return (
    <div className="modal model-settings-modal">
      <div className="card model-settings-card">
        <div className="model-settings-head">
          <div>
            <h3>
              模型与角色路由
              <small>多模型配置 · 按角色分配</small>
            </h3>
            <p>
              支持 OpenAI 兼容、Anthropic 原生和自定义 Base URL。每个角色可使用不同模型。
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            aria-label="关闭模型设置"
            onClick={() => show(false)}
          >
            <X />
          </button>
        </div>

        {error && <div className="model-alert error">{error}</div>}
        {notice && (
          <div className="model-alert success">
            <CheckCircle2 />
            {notice}
          </div>
        )}

        <div className="model-settings-grid">
          <section className="model-profiles-panel">
            <div className="section-title">
              <div>
                <b>已配置模型</b>
                <small>{view.profiles.length} 个档案</small>
              </div>
              <button type="button" className="outline" onClick={newProfile}>
                <Plus />
                新建模型
              </button>
            </div>

            <div className="model-profile-list">
              {view.profiles.map((profile) => (
                <article
                  key={profile.id}
                  className={
                    "model-profile-card " +
                    (form.id === profile.id ? "editing " : "") +
                    (profile.isDefault ? "default " : "")
                  }
                >
                  <div className="profile-main">
                    <div className="profile-name">
                      <Bot />
                      <b>{profile.name}</b>
                      {profile.isDefault && (
                        <em className="profile-badge">
                          <Star />
                          默认
                        </em>
                      )}
                    </div>
                    <code>{profile.model}</code>
                    <small>{profile.url}</small>
                    <div className="profile-meta">
                      <span>{formatLabels[profile.format] || profile.format}</span>
                      <span className={profile.hasKey ? "ok" : "missing"}>
                        <KeyRound />
                        {profile.hasKey ? "密钥已配置" : "缺少密钥"}
                      </span>
                      {!!profile.roles.length && (
                        <span>
                          <ShieldCheck />
                          {profile.roles.join("、")}
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="profile-actions">
                    {!profile.isDefault && (
                      <button
                        type="button"
                        onClick={() => makeDefault(profile)}
                        disabled={!!busy}
                      >
                        <Star />
                        设为默认
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => testProfile(profile)}
                      disabled={!!busy}
                    >
                      <Cable />
                      测试
                    </button>
                    <button type="button" onClick={() => editProfile(profile)}>
                      <Pencil />
                      编辑
                    </button>
                    <button
                      type="button"
                      className="danger"
                      onClick={() => removeProfile(profile)}
                      disabled={!!busy}
                    >
                      <Trash2 />
                      删除
                    </button>
                  </div>
                </article>
              ))}
              {!view.profiles.length && (
                <div className="model-empty">
                  <Bot />
                  <b>还没有模型配置</b>
                  <small>在右侧填写服务商格式、模型名和连接地址后保存。</small>
                </div>
              )}
            </div>

            <div className="role-routing">
              <div className="section-title">
                <div>
                  <b>角色模型路由</b>
                  <small>留空则跟随默认模型；主笔、审稿等可分别指定</small>
                </div>
              </div>
              <label className="default-route">
                <span>
                  <Star />
                  默认模型
                </span>
                <span className="model-select-wrap">
                  <select
                    value={view.default_profile_id || ""}
                    onChange={(e) =>
                      e.target.value &&
                      makeDefault(
                        view.profiles.find((x) => x.id === e.target.value),
                      )
                    }
                    disabled={!view.profiles.length || !!busy}
                  >
                    {!view.profiles.length && <option value="">未配置</option>}
                    {view.profiles.map((profile) => (
                      <option key={profile.id} value={profile.id}>
                        {profileOptionLabel(profile)}
                      </option>
                    ))}
                  </select>
                  <ChevronDown aria-hidden="true" />
                </span>
              </label>
              <div className="role-route-grid">
                {view.roles.map((role) => (
                  <label key={role}>
                    <span>{role}</span>
                    <span className="model-select-wrap">
                      <select
                        value={view.routes[role] || ""}
                        onChange={(e) => routeRole(role, e.target.value)}
                        disabled={!view.profiles.length || !!busy}
                      >
                        <option value="">跟随默认</option>
                        {view.profiles.map((profile) => (
                          <option key={profile.id} value={profile.id}>
                            {profile.name}
                          </option>
                        ))}
                      </select>
                      <ChevronDown aria-hidden="true" />
                    </span>
                  </label>
                ))}
              </div>
            </div>
          </section>

          <section className="model-editor-panel" ref={editorRef}>
            <div className="section-title">
              <div>
                <b>{form.id ? "编辑模型配置" : "新建模型配置"}</b>
                <small>
                  {form.id
                    ? "留空 API Key 会保留当前进程中的密钥"
                    : "密钥仅驻留服务进程"}
                </small>
              </div>
              {form.id && (
                <button type="button" onClick={newProfile}>
                  <Plus />
                  改为新建
                </button>
              )}
            </div>

            <form onSubmit={saveProfile}>
              <label>
                <span>名称</span>
                <input
                  required
                  aria-label="名称"
                  maxLength={80}
                  placeholder="例如：DeepSeek 主笔 / Claude 审稿"
                  value={form.name}
                  onChange={(e) => patch({ name: e.target.value })}
                />
              </label>
              <div className="model-field-row">
                <label>
                  <span>接口格式</span>
                  <span className="model-select-wrap">
                    <select
                      aria-label="接口格式"
                      value={form.format}
                      onChange={(e) => changeFormat(e.target.value)}
                    >
                      {(view.formats.length
                        ? view.formats
                        : [
                            { id: "openai", name: "OpenAI 兼容" },
                            { id: "anthropic", name: "Anthropic 原生" },
                          ]
                      ).map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.name}
                        </option>
                      ))}
                    </select>
                    <ChevronDown aria-hidden="true" />
                  </span>
                </label>
                <label>
                  <span>模型名称</span>
                  <div
                    className="model-name-control"
                    onBlur={(e) => {
                      if (!e.currentTarget.contains(e.relatedTarget)) {
                        setModelMenuOpen(false);
                      }
                    }}
                  >
                    <div className="model-name-input-wrap">
                      <input
                        required
                        aria-label="模型名称"
                        maxLength={120}
                        autoComplete="off"
                        placeholder={
                          form.format === "anthropic"
                            ? "例如：claude-sonnet-4-5"
                            : "例如：gpt-5 / deepseek-flash"
                        }
                        value={form.model}
                        onFocus={() =>
                          modelOptions.length && setModelMenuOpen(true)
                        }
                        onChange={(e) => patch({ model: e.target.value })}
                      />
                      <button
                        type="button"
                        className="model-name-arrow"
                        aria-label="选择模型"
                        disabled={!modelOptions.length}
                        onClick={() => setModelMenuOpen((open) => !open)}
                      >
                        <ChevronDown
                          className={modelMenuOpen ? "open" : ""}
                          aria-hidden="true"
                        />
                      </button>
                    </div>
                    <button
                      type="button"
                      className={
                        "model-refresh-button " +
                        (modelsBusy ? "loading " : "")
                      }
                      aria-label="从接口获取模型列表"
                      title="从接口获取模型列表"
                      disabled={modelsBusy}
                      onClick={fetchModels}
                    >
                      <RefreshCw />
                    </button>
                    {modelMenuOpen && !!modelOptions.length && (
                      <div
                        className="model-options-menu"
                        role="listbox"
                        aria-label="可用模型"
                      >
                        {modelOptions.map((name) => (
                          <button
                            type="button"
                            role="option"
                            aria-selected={form.model === name}
                            key={name}
                            className={form.model === name ? "selected" : ""}
                            onMouseDown={(e) => e.preventDefault()}
                            onClick={() => {
                              patch({ model: name });
                              setModelMenuOpen(false);
                            }}
                          >
                            <span>{name}</span>
                            {form.model === name && <Check />}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                  <small>
                    填写 Base URL 和 API Key 后，可点击右侧刷新按钮获取服务商模型列表；也支持手动输入。
                  </small>
                </label>
              </div>
              <label>
                <span>Base URL</span>
                <input
                  required
                  aria-label="Base URL"
                  type="url"
                  placeholder={
                    form.format === "anthropic"
                      ? "https://api.anthropic.com/v1"
                      : "https://api.openai.com/v1"
                  }
                  value={form.url}
                  onChange={(e) => {
                    setModelOptions([]);
                    setModelMenuOpen(false);
                    patch({ url: e.target.value });
                  }}
                />
                <small>
                  {form.format === "anthropic"
                    ? "系统将调用 /messages；可填写到 /v1 或完整接口地址。"
                    : "系统将调用 /chat/completions；适用于 OpenAI、DeepSeek、OpenRouter 和自定义网关。"}
                </small>
              </label>
              <label>
                <span>API Key</span>
                <input
                  aria-label="API Key"
                  type="password"
                  autoComplete="new-password"
                  placeholder={
                    current?.hasKey
                      ? "已配置，留空保留当前密钥"
                      : "只保存在当前服务进程内存中"
                  }
                  value={form.api_key}
                  onChange={(e) => {
                    setModelOptions([]);
                    setModelMenuOpen(false);
                    patch({ api_key: e.target.value });
                  }}
                />
              </label>
              {current?.hasKey && (
                <label className="check-row">
                  <input
                    type="checkbox"
                    checked={form.clear_key}
                    onChange={(e) => patch({ clear_key: e.target.checked })}
                  />
                  <span>清除当前进程中的 API Key</span>
                </label>
              )}
              <div className="model-field-row">
                <label className="model-option-card">
                  <span>单次输出上限 tokens</span>
                  <input
                    type="number"
                    min="0"
                    max="200000"
                    value={form.max_tokens}
                    onChange={(e) =>
                      patch({ max_tokens: Number(e.target.value || 0) })
                    }
                  />
                  <small>0 表示按目标篇幅自动决定。</small>
                </label>
                <div className="model-option-card stream-toggle">
                  <div className="option-head">
                    <span>流式输出</span>
                    <button
                      type="button"
                      role="switch"
                      aria-checked={form.streaming}
                      className={"switch " + (form.streaming ? "on" : "")}
                      onClick={() => patch({ streaming: !form.streaming })}
                    >
                      <i />
                    </button>
                  </div>
                  <div className="stream-value">
                    {form.streaming ? "SSE 流式响应" : "非流式完整响应"}
                  </div>
                  <small>
                    {form.streaming
                      ? "实时显示正文增量与首响时间。"
                      : "兼容不支持 SSE 的自定义网关。"}
                  </small>
                </div>
              </div>
              <details className="price-options">
                <summary>费用估算设置（可选）</summary>
                <div className="model-field-row">
                  <label>
                    <span>输入价 ¥ / 百万 tokens</span>
                    <input
                      type="number"
                      min="0"
                      step="0.0001"
                      value={form.input_price}
                      onChange={(e) =>
                        patch({ input_price: Number(e.target.value || 0) })
                      }
                    />
                  </label>
                  <label>
                    <span>输出价 ¥ / 百万 tokens</span>
                    <input
                      type="number"
                      min="0"
                      step="0.0001"
                      value={form.output_price}
                      onChange={(e) =>
                        patch({ output_price: Number(e.target.value || 0) })
                      }
                    />
                  </label>
                </div>
                <small>
                  填写后墨序按实际回执 tokens
                  估算；0 表示不估算，非 DeepSeek 模型不会套用默认单价。
                </small>
              </details>

              <div className="secret-note">
                <ShieldCheck />
                <span>
                  {view.secretPolicy ||
                    "API Key 仅驻留当前服务进程，不写入数据库、日志或输入快照。"}
                </span>
              </div>

              <div className="model-form-actions">
                <button
                  type="button"
                  className="outline"
                  disabled={!!busy}
                  onClick={() => testProfile(form)}
                >
                  <Cable />
                  {busy === "test-profile" ? "测试中…" : "测试连接"}
                </button>
                <button type="submit" className="primary" disabled={!!busy}>
                  <Check />
                  {busy === "save-profile"
                    ? "保存中…"
                    : form.id
                      ? "保存修改"
                      : "新建模型"}
                </button>
              </div>
            </form>
          </section>
        </div>

        <div className="model-settings-foot">
          <span>
            <RefreshCw />
            在线创作会按角色路由将对应设定与正文发送到该角色配置的模型。
          </span>
          <button type="button" className="primary" onClick={() => show(false)}>
            完成
          </button>
        </div>
      </div>
    </div>
  );
}
