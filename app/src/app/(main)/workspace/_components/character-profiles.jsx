import { useEffect, useMemo, useRef, useState } from "react";
import {
  Archive,
  ChevronLeft,
  Clock3,
  Link2,
  Lock,
  Plus,
  RotateCcw,
  Save,
  Search,
  Trash2,
  UserRoundPen,
} from "lucide-react";
import { api } from "@/lib/api";

const ROLE_LABELS = {
  protagonist: "主角",
  antagonist: "核心对手",
  core: "核心角色",
  supporting: "配角",
  minor: "次要人物",
  cameo: "临时人物",
};

const ACTIVITY_LABELS = {
  active: "活跃",
  inactive: "暂不活跃",
  archived: "已归档",
};

const ACTIVITY_KIND_LABELS = {
  planned: "计划出场",
  present: "实际出场",
  spoke: "开口对白",
  mentioned: "被提及",
  status: "状态更新",
};

const FILTERS = [
  ["all", "全部"],
  ["active", "活跃"],
  ["inactive", "暂不活跃"],
  ["draft", "待确认"],
  ["archived", "已归档"],
];

function lines(value) {
  return String(value || "")
    .split(/\n+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function splitWords(value) {
  return String(value || "")
    .split(/[,，、;；\n]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function parsePairs(value) {
  return lines(value)
    .map((line) => {
      const match = line.match(/^(.+?)\s*(?:[:：|｜=])\s*(.+)$/);
      return match ? [match[1].trim(), match[2].trim()] : null;
    })
    .filter(Boolean);
}

function parseCatchphrases(value) {
  return lines(value)
    .map((line) => {
      const [text = "", trigger = "", cooldown = "2"] = line
        .split(/[|｜]/)
        .map((item) => item.trim());
      return text ? { text, trigger, cooldown_chapters: Number(cooldown) || 2 } : null;
    })
    .filter(Boolean);
}

function blankForm() {
  return {
    id: "",
    version: 0,
    name: "",
    aliases: "",
    role_type: "supporting",
    importance: 3,
    record_state: "confirmed",
    identity: "",
    personality: "",
    background: "",
    goals: "",
    secrets: "",
    abilities: "",
    attributes: {
      age: "",
      gender: "",
      occupation: "",
      faction: "",
      appearance: "",
      values: "",
      public_goal: "",
      private_goal: "",
      fear: "",
      flaw: "",
      taboo: "",
      limits: "",
      custom: [],
    },
    speech: {
      register: "",
      summary: "",
      tempo: "",
      sentence_style: "",
      conflict_strategy: "",
      strategies: [],
      favorite_words: [],
      occupational_terms: [],
      forbidden_words: [],
      catchphrases: [],
      address_terms: [],
      emotion_leaks: [],
      sample_lines: [],
    },
    activity_mode: "auto",
    is_archived: 0,
    voice_locked: 0,
    source: "manual",
    customText: "",
    aliasesText: "",
    favoriteWordsText: "",
    occupationalTermsText: "",
    forbiddenWordsText: "",
    strategiesText: "",
    catchphrasesText: "",
    addressTermsText: "",
    emotionLeaksText: "",
    samplesText: "",
  };
}

function detailToForm(profile) {
  const base = blankForm();
  const speech = profile.speech || {};
  const attributes = profile.attributes || {};
  return {
    ...base,
    ...profile,
    attributes: { ...base.attributes, ...attributes },
    speech: { ...base.speech, ...speech },
    aliasesText: (profile.aliases || []).join("、"),
    favoriteWordsText: (speech.favorite_words || []).join("、"),
    occupationalTermsText: (speech.occupational_terms || []).join("、"),
    forbiddenWordsText: (speech.forbidden_words || []).join("、"),
    strategiesText: (speech.strategies || []).join("、"),
    catchphrasesText: (speech.catchphrases || [])
      .map(
        (item) =>
          `${item.text} | ${item.trigger || ""} | ${item.cooldown_chapters ?? 2}`,
      )
      .join("\n"),
    addressTermsText: (speech.address_terms || [])
      .map((item) => `${item.target}：${item.term}`)
      .join("\n"),
    emotionLeaksText: (speech.emotion_leaks || [])
      .map((item) => `${item.emotion}：${item.behavior}`)
      .join("\n"),
    samplesText: (speech.sample_lines || []).join("\n"),
    customText: (attributes.custom || [])
      .map((item) => `${item.label}：${item.value}`)
      .join("\n"),
  };
}

function formToProfile(form) {
  const attributes = {
    ...form.attributes,
    custom: parsePairs(form.customText).map(([label, value]) => ({
      label,
      value,
    })),
  };
  const speech = {
    ...form.speech,
    strategies: splitWords(form.strategiesText),
    favorite_words: splitWords(form.favoriteWordsText),
    occupational_terms: splitWords(form.occupationalTermsText),
    forbidden_words: splitWords(form.forbiddenWordsText),
    catchphrases: parseCatchphrases(form.catchphrasesText),
    address_terms: parsePairs(form.addressTermsText).map(([target, term]) => ({
      target,
      term,
    })),
    emotion_leaks: parsePairs(form.emotionLeaksText).map(
      ([emotion, behavior]) => ({ emotion, behavior }),
    ),
    sample_lines: lines(form.samplesText),
  };
  return {
    id: form.id || undefined,
    name: form.name,
    aliases: splitWords(form.aliasesText),
    role_type: form.role_type,
    importance: Number(form.importance) || 3,
    record_state: form.record_state,
    identity: form.identity,
    personality: form.personality,
    background: form.background,
    goals: form.goals,
    secrets: form.secrets,
    abilities: form.abilities,
    attributes,
    speech,
    activity_mode: form.activity_mode,
    is_archived: Boolean(form.is_archived),
    voice_locked: Boolean(form.voice_locked),
    source: form.source || "manual",
  };
}

function ActivityBadge({ status }) {
  return (
    <span className={`character-status ${status}`}>
      <i />
      {ACTIVITY_LABELS[status] || status}
    </span>
  );
}

export function CharacterProfiles({ x, reload }) {
  const bookId = x.id;
  const profiles = x.characterProfiles || [];
  const stats = x.characterProfileStats || {};
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [form, setForm] = useState(blankForm);
  const [creating, setCreating] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [queueNext, setQueueNext] = useState(false);
  const [mobileEditor, setMobileEditor] = useState(false);
  const [relationForm, setRelationForm] = useState({
    to_character: "",
    target_name: "",
    relation_type: "",
    public_attitude: "",
    private_attitude: "",
    address_term: "",
  });
  const detailRequest = useRef(0);
  const skipDetailSync = useRef("");

  useEffect(() => {
    if (!selectedId && !creating && profiles.length) {
      setSelectedId(profiles[0].id);
    }
  }, [creating, profiles, selectedId]);

  useEffect(() => {
    if (!selectedId || creating) return;
    if (skipDetailSync.current) {
      const skip = skipDetailSync.current === selectedId;
      skipDetailSync.current = "";
      if (skip) return;
    }
    let live = true;
    const request = ++detailRequest.current;
    setLoading(true);
    setError("");
    api(
      `character?id=${encodeURIComponent(bookId)}&character=${encodeURIComponent(selectedId)}`,
    )
      .then((data) => {
        if (!live || request !== detailRequest.current) return;
        setDetail(data);
        setForm(detailToForm(data));
        setDirty(false);
        setLoading(false);
        setRelationForm({
          to_character: "",
          target_name: "",
          relation_type: "",
          public_attitude: "",
          private_attitude: "",
          address_term: "",
        });
      })
      .catch((reason) => {
        if (!live) return;
        setLoading(false);
        setError(reason.message);
      });
    return () => {
      live = false;
    };
  }, [bookId, creating, selectedId]);

  const visibleProfiles = useMemo(() => {
    const keyword = query.trim().toLowerCase();
    return profiles.filter((profile) => {
      if (filter === "active" && profile.activity_status !== "active") return false;
      if (filter === "inactive" && profile.activity_status !== "inactive") return false;
      if (filter === "archived" && profile.activity_status !== "archived") return false;
      if (filter === "draft" && profile.record_state !== "draft") return false;
      if (!keyword) return true;
      const words = profile.voice_summary?.favorite_words || [];
      return [
        profile.name,
        ...(profile.aliases || []),
        profile.identity,
        profile.personality,
        ...words,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
        .includes(keyword);
    });
  }, [filter, profiles, query]);

  function patch(key, value) {
    setDirty(true);
    setNotice("");
    setForm((old) => ({ ...old, [key]: value }));
  }

  function patchAttribute(key, value) {
    setDirty(true);
    setNotice("");
    setForm((old) => ({
      ...old,
      attributes: { ...old.attributes, [key]: value },
    }));
  }

  function startCreate() {
    detailRequest.current += 1;
    setCreating(true);
    setSelectedId(null);
    setDetail(null);
    setForm(blankForm());
    setDirty(false);
    setError("");
    setNotice("");
    setQueueNext(false);
    setMobileEditor(true);
  }

  function selectProfile(id) {
    if (dirty && selectedId !== id && !window.confirm("当前修改尚未保存，确定切换人物吗？")) {
      return;
    }
    setCreating(false);
    setSelectedId(id);
    setMobileEditor(true);
    setQueueNext(false);
    setError("");
    setNotice("");
  }

  async function saveProfile() {
    if (saving) return;
    if (!form.name.trim()) {
      setError("请填写人物姓名");
      return;
    }
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const result = await api("character-save", {
        book: bookId,
        profile: formToProfile(form),
        base_version: form.id ? Number(form.version || 0) : undefined,
        queue_next: queueNext,
      });
      skipDetailSync.current = result.profile.id;
      setCreating(false);
      setSelectedId(result.profile.id);
      setDetail(result.profile);
      setForm(detailToForm(result.profile));
      setDirty(false);
      setNotice(result.message);
      setQueueNext(false);
      reload?.();
    } catch (reason) {
      setError(reason.message);
    } finally {
      setSaving(false);
    }
  }

  async function updateStatus(changes) {
    if (saving || !form.id) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const result = await api("character-status", {
        book: bookId,
        character_id: form.id,
        base_version: Number(form.version || 0),
        ...changes,
      });
      setDetail(result.profile);
      setForm(detailToForm(result.profile));
      setDirty(false);
      setNotice(result.message);
      reload?.();
    } catch (reason) {
      setError(reason.message);
    } finally {
      setSaving(false);
    }
  }

  async function addRelationship() {
    if (!form.id) {
      setError("请先保存人物档案，再添加关系");
      return;
    }
    if (
      !relationForm.to_character &&
      !relationForm.target_name.trim()
    ) {
      setError("请选择或填写关系对象");
      return;
    }
    if (!relationForm.relation_type.trim()) {
      setError("请填写关系类型");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const next = await api("character-relationship-save", {
        book: bookId,
        relationship: { from_character: form.id, ...relationForm },
      });
      setDetail(next);
      setRelationshipReset();
      setNotice("人物关系已保存");
      reload?.();
    } catch (reason) {
      setError(reason.message);
    } finally {
      setSaving(false);
    }
  }

  async function removeRelationship(id) {
    setSaving(true);
    setError("");
    try {
      const next = await api("character-relationship-delete", {
        book: bookId,
        relationship_id: id,
      });
      setDetail(next);
      setNotice("人物关系已移除");
      reload?.();
    } catch (reason) {
      setError(reason.message);
    } finally {
      setSaving(false);
    }
  }

  function setRelationshipReset() {
    setRelationForm({
      to_character: "",
      target_name: "",
      relation_type: "",
      public_attitude: "",
      private_attitude: "",
      address_term: "",
    });
  }

  const relationTargets = profiles.filter((item) => item.id !== form.id);
  const selectedSummary = profiles.find((item) => item.id === (form.id || selectedId));
  const status = form.is_archived
    ? "archived"
    : selectedSummary?.activity_status || "active";

  return (
    <div className={`character-profiles-page ${mobileEditor ? "show-editor" : ""}`}>
      <div className="character-head">
        <div>
          <h3>人物档案</h3>
          <small>
            活跃人物进入后续章节上下文；暂不活跃人物保留索引，已归档人物不进入默认生成。
          </small>
        </div>
        <div className="character-head-stats">
          <span>全部 <b>{stats.total || profiles.length}</b></span>
          <span className="active">活跃 <b>{stats.active || 0}</b></span>
          <span>暂不活跃 <b>{stats.inactive || 0}</b></span>
          <span>待确认 <b>{stats.draft || 0}</b></span>
          <span>已归档 <b>{stats.archived || 0}</b></span>
        </div>
        <button type="button" className="primary" onClick={startCreate}>
          <Plus />
          新增人物
        </button>
      </div>

      <div className="character-layout">
        <aside className="character-list-panel" aria-label="人物列表">
          <div className="character-filters">
            {FILTERS.map(([value, label]) => (
              <button
                type="button"
                key={value}
                className={filter === value ? "chosen" : ""}
                aria-pressed={filter === value}
                onClick={() => setFilter(value)}
              >
                {label}
              </button>
            ))}
          </div>
          <label className="character-search">
            <Search />
            <input
              type="search"
              placeholder="搜索姓名、身份或常用词"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>
          <div className="character-list">
            {visibleProfiles.map((profile) => (
              <button
                type="button"
                key={profile.id}
                className={`character-list-item ${
                  profile.id === (form.id || selectedId) && !creating ? "selected" : ""
                }`}
                onClick={() => selectProfile(profile.id)}
              >
                <span className="character-monogram">
                  {profile.name.slice(0, 1)}
                </span>
                <span className="character-list-copy">
                  <span className="character-list-title">
                    <b>{profile.name}</b>
                    <ActivityBadge status={profile.activity_status} />
                  </span>
                  <small>
                    {ROLE_LABELS[profile.role_type] || "配角"}
                    {profile.identity ? ` · ${profile.identity}` : ""}
                  </small>
                  <em>{profile.activity_reason}</em>
                  <span className="character-word-row">
                    {(profile.voice_summary?.favorite_words || [])
                      .slice(0, 3)
                      .map((word) => (
                        <i key={word}>{word}</i>
                      ))}
                    {profile.record_state === "draft" && <i>待确认</i>}
                  </span>
                </span>
              </button>
            ))}
            {!visibleProfiles.length && (
              <p className="character-list-empty">
                {profiles.length ? "没有符合条件的人物" : "还没有人物档案"}
              </p>
            )}
          </div>
        </aside>

        <section className="character-editor-panel" aria-label="人物档案编辑">
          <button
            type="button"
            className="character-mobile-back"
            onClick={() => setMobileEditor(false)}
          >
            <ChevronLeft />
            返回人物列表
          </button>
          {!creating && !form.id && profiles.length > 0 && (
            <p className="character-loading">
              {loading ? "正在读取人物档案…" : "请选择一个人物"}
            </p>
          )}
          {(creating || form.id) && (
            <>
              <header className="character-editor-head">
                <div className="character-editor-title">
                  <span className="character-monogram">
                    {(form.name || "新").slice(0, 1)}
                  </span>
                  <div>
                    <div>
                      <h4>{form.name || "新增人物"}</h4>
                      {form.id && <ActivityBadge status={status} />}
                      {form.record_state === "draft" && <i>待确认</i>}
                    </div>
                    <small>
                      {creating
                        ? "保存后默认活跃，可在下一章安排出场"
                        : `${form.activity_reason || selectedSummary?.activity_reason || ""}${
                            form.version ? ` · v${form.version}` : ""
                          }`}
                    </small>
                  </div>
                </div>
                <div className="character-editor-actions">
                  {form.id && !Boolean(form.is_archived) && (
                    <button
                      type="button"
                      className="outline"
                      disabled={saving}
                      onClick={() => updateStatus({ is_archived: true })}
                    >
                      <Archive />
                      归档人物
                    </button>
                  )}
                  {form.id && Boolean(form.is_archived) && (
                    <button
                      type="button"
                      className="outline"
                      disabled={saving}
                      onClick={() => updateStatus({ is_archived: false })}
                    >
                      <RotateCcw />
                      恢复档案
                    </button>
                  )}
                  <button
                    type="button"
                    className="primary"
                    aria-label="保存人物档案"
                    disabled={saving || (!dirty && Boolean(form.id))}
                    onClick={saveProfile}
                  >
                    <Save />
                    {saving ? "保存中…" : "保存并应用"}
                  </button>
                </div>
              </header>

              {error && (
                <div className="character-alert error">
                  {error}
                  {form.id && (
                    <button
                      type="button"
                      onClick={() => {
                        setDirty(false);
                        setSelectedId(form.id);
                        setCreating(false);
                        detailRequest.current += 1;
                        api(
                          `character?id=${encodeURIComponent(bookId)}&character=${encodeURIComponent(form.id)}`,
                        ).then((next) => {
                          setDetail(next);
                          setForm(detailToForm(next));
                        });
                      }}
                    >
                      重新加载
                    </button>
                  )}
                </div>
              )}
              {notice && (
                <div className="character-alert success">
                  {notice}
                </div>
              )}

              {form.id && (
                <div className="character-status-bar">
                  <span>活跃控制</span>
                  <div className="character-mode-buttons">
                    {[
                      ["auto", "自动"],
                      ["pinned", "固定活跃"],
                      ["paused", "暂停使用"],
                    ].map(([value, label]) => (
                      <button
                        type="button"
                        key={value}
                        aria-pressed={form.activity_mode === value}
                        className={form.activity_mode === value ? "chosen" : ""}
                        disabled={saving || Boolean(form.is_archived)}
                        onClick={() => {
                          if (form.activity_mode === value) return;
                          updateStatus({ activity_mode: value });
                        }}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                  <small>
                    {form.activity_reason || "自动依据计划出场与已定稿章节计算"}
                  </small>
                </div>
              )}
              <label className="character-queue-next character-queue-top">
                <input
                  type="checkbox"
                  checked={queueNext}
                  onChange={(event) => {
                    setQueueNext(event.target.checked);
                    if (form.id) setDirty(true);
                  }}
                />
                安排下一章出场
                <small>
                  保存时把该人物作为下一章的明确作者安排，不改变长期活跃模式。
                </small>
              </label>

              <div className="character-form-scroll">
                <details open className="character-section">
                  <summary>基础档案与角色属性</summary>
                  <div className="character-form-grid two">
                    <label>
                      <span>人物姓名</span>
                      <input
                        value={form.name}
                        maxLength={40}
                        placeholder="姓名"
                        onChange={(event) => patch("name", event.target.value)}
                      />
                    </label>
                    <label>
                      <span>别名与称谓</span>
                      <input
                        value={form.aliasesText}
                        placeholder="多个别名用顿号或逗号分隔"
                        onChange={(event) =>
                          patch("aliasesText", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>人物层级</span>
                      <select
                        value={form.role_type}
                        onChange={(event) => patch("role_type", event.target.value)}
                      >
                        {Object.entries(ROLE_LABELS).map(([value, label]) => (
                          <option key={value} value={value}>
                            {label}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      <span>档案状态</span>
                      <select
                        value={form.record_state}
                        onChange={(event) =>
                          patch("record_state", event.target.value)
                        }
                      >
                        <option value="confirmed">已确认</option>
                        <option value="draft">待确认</option>
                      </select>
                    </label>
                    <label className="wide">
                      <span>身份与职业</span>
                      <input
                        value={form.identity}
                        placeholder="例如：青岚城西铁铺学徒、药师、矿监"
                        onChange={(event) => patch("identity", event.target.value)}
                      />
                    </label>
                    <label>
                      <span>年龄</span>
                      <input
                        value={form.attributes.age}
                        onChange={(event) => patchAttribute("age", event.target.value)}
                      />
                    </label>
                    <label>
                      <span>职业</span>
                      <input
                        value={form.attributes.occupation}
                        onChange={(event) =>
                          patchAttribute("occupation", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>阵营</span>
                      <input
                        value={form.attributes.faction}
                        onChange={(event) =>
                          patchAttribute("faction", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>性别</span>
                      <input
                        value={form.attributes.gender}
                        onChange={(event) =>
                          patchAttribute("gender", event.target.value)
                        }
                      />
                    </label>
                    <label className="wide">
                      <span>性格与内在矛盾</span>
                      <textarea
                        value={form.personality}
                        placeholder="性格特质、价值观、反差与缺点"
                        onChange={(event) =>
                          patch("personality", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>公开目标</span>
                      <textarea
                        value={form.attributes.public_goal}
                        onChange={(event) =>
                          patchAttribute("public_goal", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>隐藏欲望</span>
                      <textarea
                        value={form.attributes.private_goal}
                        onChange={(event) =>
                          patchAttribute("private_goal", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>恐惧</span>
                      <textarea
                        value={form.attributes.fear}
                        onChange={(event) =>
                          patchAttribute("fear", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>弱点与底线</span>
                      <textarea
                        value={form.attributes.flaw}
                        onChange={(event) =>
                          patchAttribute("flaw", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>能力与资源</span>
                      <textarea
                        value={form.abilities}
                        onChange={(event) =>
                          patch("abilities", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>能力限制</span>
                      <textarea
                        value={form.attributes.limits}
                        onChange={(event) =>
                          patchAttribute("limits", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>秘密</span>
                      <textarea
                        value={form.secrets}
                        onChange={(event) => patch("secrets", event.target.value)}
                      />
                    </label>
                    <label>
                      <span>经历与背景</span>
                      <textarea
                        value={form.background}
                        onChange={(event) =>
                          patch("background", event.target.value)
                        }
                      />
                    </label>
                    <label className="wide">
                      <span>自定义属性</span>
                      <textarea
                        value={form.customText}
                        placeholder="每行一项，例如：灵根：火属性"
                        onChange={(event) =>
                          patch("customText", event.target.value)
                        }
                      />
                    </label>
                  </div>
                </details>

                <details open className="character-section">
                  <summary>说话档案与常用词</summary>
                  <div className="character-voice-note">
                    常用词是语言习惯参考，不要求每章机械复现；口头禅格式为
                    “台词 | 触发场景 | 冷却章数”。
                  </div>
                  <div className="character-form-grid two">
                    <label>
                      <span>语域</span>
                      <input
                        value={form.speech.register}
                        placeholder="市井、学院、官场、军中、宗门"
                        onChange={(event) => patch("speech", {
                          ...form.speech,
                          register: event.target.value,
                        })}
                      />
                    </label>
                    <label>
                      <span>说话总结</span>
                      <input
                        value={form.speech.summary}
                        placeholder="一句话概括声线核心"
                        onChange={(event) => patch("speech", {
                          ...form.speech,
                          summary: event.target.value,
                        })}
                      />
                    </label>
                    <label>
                      <span>语速与节奏</span>
                      <input
                        value={form.speech.tempo}
                        placeholder="短句、抢话、停顿多、先说结论"
                        onChange={(event) => patch("speech", {
                          ...form.speech,
                          tempo: event.target.value,
                        })}
                      />
                    </label>
                    <label>
                      <span>句法习惯</span>
                      <input
                        value={form.speech.sentence_style}
                        placeholder="完整长句、条件句、反问、省略主语"
                        onChange={(event) => patch("speech", {
                          ...form.speech,
                          sentence_style: event.target.value,
                        })}
                      />
                    </label>
                    <label className="wide">
                      <span>冲突与受压策略</span>
                      <input
                        value={form.speech.conflict_strategy}
                        placeholder="报数、反问、客套施压、先示弱后反击、沉默"
                        onChange={(event) => patch("speech", {
                          ...form.speech,
                          conflict_strategy: event.target.value,
                        })}
                      />
                    </label>
                    <label>
                      <span>常用词</span>
                      <input
                        value={form.favoriteWordsText}
                        placeholder="用逗号或顿号分隔"
                        onChange={(event) =>
                          patch("favoriteWordsText", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>职业与生活词汇</span>
                      <input
                        value={form.occupationalTermsText}
                        placeholder="火候、脉象、账册、矿脉"
                        onChange={(event) =>
                          patch("occupationalTermsText", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>语言禁区</span>
                      <input
                        value={form.forbiddenWordsText}
                        placeholder="绝不会说的词或腔调"
                        onChange={(event) =>
                          patch("forbiddenWordsText", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>说话策略</span>
                      <input
                        value={form.strategiesText}
                        placeholder="试探、讨价还价、隐瞒、转移话题"
                        onChange={(event) =>
                          patch("strategiesText", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>情绪泄漏</span>
                      <textarea
                        value={form.emotionLeaksText}
                        placeholder={"生气：越生气越客气\n害怕：开始报数"}
                        onChange={(event) =>
                          patch("emotionLeaksText", event.target.value)
                        }
                      />
                    </label>
                    <label>
                      <span>称呼方式</span>
                      <textarea
                        value={form.addressTermsText}
                        placeholder={"陆昭：连名带姓\n客人：掌柜腔"}
                        onChange={(event) =>
                          patch("addressTermsText", event.target.value)
                        }
                      />
                    </label>
                    <label className="wide">
                      <span>口头禅</span>
                      <textarea
                        value={form.catchphrasesText}
                        placeholder={"账上没这笔 | 拒绝赊账 | 2"}
                        onChange={(event) =>
                          patch("catchphrasesText", event.target.value)
                        }
                      />
                    </label>
                    <label className="wide">
                      <span>场景示例台词</span>
                      <textarea
                        value={form.samplesText}
                        placeholder="每行一句，分别覆盖请求、拒绝、受压或亲近关系"
                        onChange={(event) =>
                          patch("samplesText", event.target.value)
                        }
                      />
                    </label>
                  </div>
                  <label className="character-lock-toggle">
                    <input
                      type="checkbox"
                      checked={Boolean(form.voice_locked)}
                      onChange={(event) =>
                        patch("voice_locked", event.target.checked)
                      }
                    />
                    <Lock />
                    锁定人工说话档案，后续 AI 只能提交建议
                  </label>
                </details>

                <details className="character-section">
                  <summary>人物关系</summary>
                  {detail?.relationships?.length ? (
                    <div className="character-relations">
                      {detail.relationships.map((item) => (
                        <article key={item.id}>
                          <div>
                            <b>{item.relation_type}</b>
                            <span>
                              {item.from_character === form.id ? "对方" : "由对方指向"}：
                              {item.target_name}
                            </span>
                          </div>
                          <p>
                            {item.public_attitude || "未填写公开态度"}
                            {item.private_attitude
                              ? ` · 隐藏态度：${item.private_attitude}`
                              : ""}
                          </p>
                          <small>
                            {item.address_term
                              ? `称呼：${item.address_term}`
                              : "未设置专属称呼"}
                          </small>
                          <button
                            type="button"
                            aria-label="删除人物关系"
                            onClick={() => removeRelationship(item.id)}
                          >
                            <Trash2 />
                          </button>
                        </article>
                      ))}
                    </div>
                  ) : (
                    <p className="character-inline-empty">还没有人物关系</p>
                  )}
                  <div className="character-relation-form">
                    <label>
                      <span>关联已有人物</span>
                      <select
                        value={relationForm.to_character}
                        onChange={(event) =>
                          setRelationForm((old) => ({
                            ...old,
                            to_character: event.target.value,
                          }))
                        }
                      >
                        <option value="">其他或未建档人物</option>
                        {relationTargets.map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.name}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      <span>对象姓名</span>
                      <input
                        value={
                          relationForm.to_character
                            ? relationTargets.find(
                                (item) => item.id === relationForm.to_character,
                              )?.name || ""
                            : relationForm.target_name
                        }
                        disabled={Boolean(relationForm.to_character)}
                        onChange={(event) =>
                          setRelationForm((old) => ({
                            ...old,
                            target_name: event.target.value,
                          }))
                        }
                      />
                    </label>
                    <label>
                      <span>关系类型</span>
                      <input
                        value={relationForm.relation_type}
                        placeholder="师徒、亲人、对手、盟友"
                        onChange={(event) =>
                          setRelationForm((old) => ({
                            ...old,
                            relation_type: event.target.value,
                          }))
                        }
                      />
                    </label>
                    <label>
                      <span>专属称呼</span>
                      <input
                        value={relationForm.address_term}
                        placeholder="例如：阿青、陆师傅"
                        onChange={(event) =>
                          setRelationForm((old) => ({
                            ...old,
                            address_term: event.target.value,
                          }))
                        }
                      />
                    </label>
                    <label>
                      <span>公开态度</span>
                      <input
                        value={relationForm.public_attitude}
                        onChange={(event) =>
                          setRelationForm((old) => ({
                            ...old,
                            public_attitude: event.target.value,
                          }))
                        }
                      />
                    </label>
                    <label>
                      <span>隐藏态度</span>
                      <input
                        value={relationForm.private_attitude}
                        onChange={(event) =>
                          setRelationForm((old) => ({
                            ...old,
                            private_attitude: event.target.value,
                          }))
                        }
                      />
                    </label>
                    <button
                      type="button"
                      className="outline"
                      disabled={saving || !form.id}
                      onClick={addRelationship}
                    >
                      <Link2 />
                      添加关系
                    </button>
                  </div>
                </details>

                {form.id && detail && (
                  <>
                    <details open className="character-section">
                      <summary>活跃动态与上下文</summary>
                      <div className="character-activity-summary">
                        <div>
                          <span>当前上下文</span>
                          <b>
                            {detail.context_tier === "full"
                              ? "完整声线卡"
                              : detail.context_tier === "compact"
                                ? "紧凑人物信息"
                                : "未注入"}
                          </b>
                        </div>
                        <div>
                          <span>最近活跃</span>
                          <b>
                            {detail.last_active_chapter
                              ? `第 ${detail.last_active_chapter} 章`
                              : "暂无"}
                          </b>
                        </div>
                        <div>
                          <span>最近开口</span>
                          <b>
                            {detail.last_spoken_chapter
                              ? `第 ${detail.last_spoken_chapter} 章`
                              : "暂无"}
                          </b>
                        </div>
                        <div>
                          <span>下次计划</span>
                          <b>
                            {detail.next_planned_chapter
                              ? `第 ${detail.next_planned_chapter} 章`
                              : "未安排"}
                          </b>
                        </div>
                      </div>
                      <div className="character-timeline">
                        {(detail.activities || []).slice(0, 20).map((activity) => (
                          <article key={activity.id} data-kind={activity.kind}>
                            <span>
                              <Clock3 />
                              第 {activity.chapter} 章
                            </span>
                            <b>
                              {ACTIVITY_KIND_LABELS[activity.kind] || activity.kind}
                            </b>
                            <p>{activity.evidence_quote || "无原文摘录"}</p>
                          </article>
                        ))}
                        {!detail.activities?.length && (
                          <p className="character-inline-empty">暂无活动记录</p>
                        )}
                      </div>
                    </details>

                    {(detail.story_state?.length > 0 ||
                      detail.revisions?.length > 0) && (
                      <details className="character-section">
                        <summary>当前状态与修订记录</summary>
                        {detail.story_state?.length > 0 && (
                          <div className="character-facts">
                            <h5>当前故事状态</h5>
                            {detail.story_state.map((fact, index) => (
                              <p key={index}>
                                <small>第 {fact.chapter} 章</small>
                                <b>{fact.subject}</b>
                                · {fact.predicate}：{fact.value}
                              </p>
                            ))}
                          </div>
                        )}
                        {detail.revisions?.length > 0 && (
                          <div className="character-revisions">
                            <h5>修订记录</h5>
                            {detail.revisions.map((revision) => (
                              <p key={revision.id}>
                                <b>v{revision.version}</b>
                                <span>{revision.action}</span>
                                <small>
                                  {revision.source} · {revision.actor}
                                  {revision.effective_chapter
                                    ? ` · 第${revision.effective_chapter}章生效`
                                    : ""}
                                </small>
                              </p>
                            ))}
                          </div>
                        )}
                      </details>
                    )}
                  </>
                )}
              </div>
            </>
          )}
          {!creating && !profiles.length && (
            <div className="character-empty">
              <UserRoundPen />
              <h4>还没有人物档案</h4>
              <p>新增人物并填写角色属性、常用词与语言禁区，后续章节会自动按声线生成对白。</p>
              <button type="button" className="primary" onClick={startCreate}>
                <Plus />
                新增第一个人物
              </button>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
