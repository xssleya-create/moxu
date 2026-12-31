import {
  ArrowLeft,
  BookOpenText,
  Check,
  ChevronLeft,
  ChevronRight,
  Coffee,
  Download,
  List,
  Maximize2,
  Minimize2,
  Minus,
  Moon,
  Play,
  Plus,
  Search,
  Settings2,
  Sun,
  X,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { api } from "@/lib/api";
import { num } from "@/lib/format";
import { BookCover } from "@/components/book-cover";

const SETTINGS_KEY = "moxu-reader-settings-v1";
const DEFAULT_SETTINGS = {
  theme: "paper",
  fontSize: 18,
  lineHeight: "standard",
  width: "standard",
  fontFamily: "serif",
};
const THEMES = [
  { id: "paper", label: "纸白", icon: Sun },
  { id: "sepia", label: "暖纸", icon: Coffee },
  { id: "night", label: "夜间", icon: Moon },
];
const LINE_HEIGHTS = {
  compact: { label: "紧凑", value: 1.75 },
  standard: { label: "标准", value: 2 },
  roomy: { label: "宽松", value: 2.25 },
};
const WIDTHS = {
  narrow: { label: "窄栏", value: 620 },
  standard: { label: "标准", value: 740 },
  wide: { label: "宽栏", value: 900 },
};
const FONT_FAMILIES = {
  serif: {
    label: "宋体",
    value: '"Songti SC", "Noto Serif CJK SC", SimSun, serif',
  },
  sans: {
    label: "黑体",
    value: 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif',
  },
};

function clamp(value, min = 0, max = 1) {
  return Math.min(max, Math.max(min, Number(value) || 0));
}

function readSettings() {
  try {
    const stored = JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}");
    const fontSize = Number(stored.fontSize);
    return {
      theme: THEMES.some((item) => item.id === stored.theme)
        ? stored.theme
        : DEFAULT_SETTINGS.theme,
      fontSize:
        Number.isFinite(fontSize) && fontSize >= 14 && fontSize <= 30
          ? fontSize
          : DEFAULT_SETTINGS.fontSize,
      lineHeight: LINE_HEIGHTS[stored.lineHeight]
        ? stored.lineHeight
        : DEFAULT_SETTINGS.lineHeight,
      width: WIDTHS[stored.width] ? stored.width : DEFAULT_SETTINGS.width,
      fontFamily: FONT_FAMILIES[stored.fontFamily]
        ? stored.fontFamily
        : DEFAULT_SETTINGS.fontFamily,
    };
  } catch {
    return DEFAULT_SETTINGS;
  }
}

function positionKey(bookId) {
  return `moxu-reader-position:${bookId}`;
}

function readPosition(bookId) {
  try {
    const stored = JSON.parse(localStorage.getItem(positionKey(bookId)) || "{}");
    return {
      chapter: Number(stored.chapter) || null,
      scroll: clamp(stored.scroll),
    };
  } catch {
    return { chapter: null, scroll: 0 };
  }
}

function writePosition(bookId, chapter, scroll) {
  if (!bookId || chapter == null) return;
  try {
    localStorage.setItem(
      positionKey(bookId),
      JSON.stringify({
        chapter: Number(chapter),
        scroll: Number(clamp(scroll).toFixed(4)),
        updatedAt: Date.now(),
      }),
    );
  } catch {
    // Reading remains available when storage is disabled or full.
  }
}

function ReaderOverview({
  book,
  chapters,
  totalWords,
  resume,
  onRead,
  onFirst,
  onToc,
}) {
  const title = String(book.title || "未命名作品").replace(/^《|》$/g, "");
  const planned = Number(
    book.settings?.plan_count || book.settings?.count || chapters.length,
  );
  const totalMinutes = Math.max(1, Math.ceil(totalWords / 500));
  const resumeMeta =
    resume.chapter == null
      ? null
      : chapters.find((item) => item.n === resume.chapter);
  return (
    <div className="reader-overview">
      <div className="reader-overview-cover">
        <BookCover book={{ ...book, title }} variant="hero" />
        <span>
          {resume.resumed ? "已记录上次阅读位置" : "墨序小说阅读器"}
        </span>
      </div>
      <section className="reader-overview-info">
        <span className="reader-overview-eyebrow">
          {book.cover?.label || "长篇小说"}
        </span>
        <h1>{title}</h1>
        <div className="reader-overview-divider" />
        <div className="reader-synopsis-head">
          <span>作品简介</span>
          <small>
            {book.status} · {book.settings?.mode || "本地作品"}
          </small>
        </div>
        <p className="reader-synopsis">
          {book.synopsis || "这部作品暂未填写简介，开始阅读即可进入故事。"}
        </p>

        <div className="reader-overview-stats">
          <div>
            <b>
              {chapters.length}
              {planned > chapters.length ? ` / ${planned}` : ""}
            </b>
            <span>可读章节</span>
          </div>
          <div>
            <b>{num(totalWords)}</b>
            <span>定稿字数</span>
          </div>
          <div>
            <b>约 {totalMinutes} 分钟</b>
            <span>预计读完</span>
          </div>
        </div>

        {resume.resumed && resumeMeta && (
          <div className="reader-resume-card">
            <div>
              <small>上次读到</small>
              <b>
                第 {resumeMeta.n} 章 · {resumeMeta.title || "未命名章节"}
              </b>
            </div>
            <em>{Math.round(clamp(resume.ratio) * 100)}%</em>
            <span>
              <i style={{ width: `${clamp(resume.ratio) * 100}%` }} />
            </span>
          </div>
        )}

        <div className="reader-overview-actions">
          <button
            type="button"
            className="reader-read-button"
            onClick={onRead}
          >
            <Play />
            <span>
              <b>{resume.resumed ? "继续阅读" : "开始阅读"}</b>
              <small>
                {resumeMeta
                  ? `第 ${resumeMeta.n} 章 · ${resumeMeta.title || "未命名章节"}`
                  : "进入第一章"}
              </small>
            </span>
            <ChevronRight />
          </button>
          <button
            type="button"
            className="reader-overview-secondary"
            onClick={onToc}
          >
            <List />
            选择章节
          </button>
          {resume.resumed && resume.chapter !== chapters[0]?.n && (
            <button
              type="button"
              className="reader-overview-secondary"
              onClick={onFirst}
            >
              从第一章开始
            </button>
          )}
        </div>
      </section>
    </div>
  );
}

export function BookReader({ book, onClose }) {
  const [chapters, setChapters] = useState([]);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState("");
  const [catalogAttempt, setCatalogAttempt] = useState(0);
  const [currentN, setCurrentN] = useState(null);
  const [page, setPage] = useState(null);
  const [pageLoading, setPageLoading] = useState(false);
  const [pageError, setPageError] = useState("");
  const [query, setQuery] = useState("");
  const [tocOpen, setTocOpen] = useState(
    () => typeof window === "undefined" || window.innerWidth >= 960,
  );
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const [scrollRatio, setScrollRatio] = useState(0);
  const [settings, setSettings] = useState(readSettings);
  const [view, setView] = useState("overview");

  const rootRef = useRef(null);
  const scrollRef = useRef(null);
  const tocCurrentRef = useRef(null);
  const settingsPanelRef = useRef(null);
  const settingsButtonRef = useRef(null);
  const returnFocusRef = useRef(null);
  const chaptersRef = useRef([]);
  const chapterCacheRef = useRef(new Map());
  const pendingRequestsRef = useRef(new Map());
  const activeNRef = useRef(null);
  const ratioRef = useRef(0);
  const pendingRestoreRef = useRef(null);
  const chapterRequestRef = useRef(0);
  const savePositionTimerRef = useRef(null);
  const progressFrameRef = useRef(null);
  const resumeRef = useRef({ chapter: null, ratio: 0, resumed: false });

  const currentIndex = chapters.findIndex((item) => item.n === currentN);
  const currentMeta = currentIndex >= 0 ? chapters[currentIndex] : null;
  const previousChapter = currentIndex > 0 ? chapters[currentIndex - 1] : null;
  const nextChapter =
    currentIndex >= 0 && currentIndex < chapters.length - 1
      ? chapters[currentIndex + 1]
      : null;
  const totalWords = useMemo(
    () => chapters.reduce((sum, item) => sum + Number(item.size || 0), 0),
    [chapters],
  );
  const overallProgress = chapters.length
    ? clamp((Math.max(0, currentIndex) + scrollRatio) / chapters.length) * 100
    : 0;

  const filteredChapters = useMemo(() => {
    const keyword = query.trim().toLocaleLowerCase();
    if (!keyword) return chapters;
    return chapters.filter((item) =>
      `第${item.n}章 ${item.title || ""} ${item.volume || ""}`
        .toLocaleLowerCase()
        .includes(keyword),
    );
  }, [chapters, query]);

  const groupedChapters = useMemo(() => {
    const groups = [];
    for (const item of filteredChapters) {
      const volume = item.volume || "正文";
      const last = groups[groups.length - 1];
      if (!last || last.volume !== volume) {
        groups.push({ volume, chapters: [item] });
      } else {
        last.chapters.push(item);
      }
    }
    return groups;
  }, [filteredChapters]);

  const paragraphs = useMemo(
    () =>
      String(page?.body || "")
        .replace(/\r\n?/g, "\n")
        .trim()
        .split(/\n\s*\n/)
        .map((text) => text.trim())
        .filter(Boolean),
    [page?.body],
  );

  const fetchChapter = useCallback(
    (n) => {
      if (chapterCacheRef.current.has(n)) {
        return Promise.resolve(chapterCacheRef.current.get(n));
      }
      if (pendingRequestsRef.current.has(n)) {
        return pendingRequestsRef.current.get(n);
      }
      const request = api(
        `chapter?id=${encodeURIComponent(book.id)}&n=${encodeURIComponent(n)}`,
      )
        .then((data) => {
          chapterCacheRef.current.set(n, data);
          pendingRequestsRef.current.delete(n);
          return data;
        })
        .catch((error) => {
          pendingRequestsRef.current.delete(n);
          throw error;
        });
      pendingRequestsRef.current.set(n, request);
      return request;
    },
    [book.id],
  );

  const fetchCatalog = useCallback(
    () =>
      api(`reader-catalog?id=${encodeURIComponent(book.id)}`).catch((error) => {
        // Keep the reader usable during a rolling restart of an older service.
        if (!String(error?.message || "").includes("未知接口")) throw error;
        return api(`book?id=${encodeURIComponent(book.id)}&since=-1`).then(
          (snapshot) => ({
            id: snapshot.id,
            title: snapshot.title,
            status: snapshot.status,
            chapters: snapshot.chapters || [],
          }),
        );
      }),
    [book.id],
  );

  const showChapter = useCallback(
    async (n, restoreRatio = 0) => {
      if (n == null) return;
      const requestId = ++chapterRequestRef.current;
      const ratio = clamp(restoreRatio);
      activeNRef.current = n;
      ratioRef.current = ratio;
      pendingRestoreRef.current = { n, ratio };
      setCurrentN(n);
      setScrollRatio(ratio);
      setPageError("");

      const cached = chapterCacheRef.current.get(n);
      if (cached) {
        setPage(cached);
        setPageLoading(false);
      } else {
        setPage(null);
        setPageLoading(true);
      }

      try {
        const data = await fetchChapter(n);
        if (requestId !== chapterRequestRef.current) return;
        setPage(data);
        setPageLoading(false);
        const list = chaptersRef.current;
        const index = list.findIndex((item) => item.n === n);
        if (index >= 0 && list[index + 1]) {
          fetchChapter(list[index + 1].n).catch(() => {});
        }
      } catch (error) {
        if (requestId !== chapterRequestRef.current) return;
        setPageLoading(false);
        setPageError(error?.message || "章节加载失败");
      }
    },
    [fetchChapter],
  );

  useEffect(() => {
    let alive = true;
    chapterCacheRef.current = new Map();
    pendingRequestsRef.current = new Map();
    chapterRequestRef.current += 1;
    activeNRef.current = null;
    setChapters([]);
    chaptersRef.current = [];
    setCatalogLoading(true);
    setCatalogError("");
    setCurrentN(null);
    setPage(null);
    setPageError("");
    setView("overview");
    resumeRef.current = { chapter: null, ratio: 0, resumed: false };

    fetchCatalog()
      .then((snapshot) => {
        if (!alive) return;
        const list = [...(snapshot.chapters || [])].sort((a, b) => a.n - b.n);
        chaptersRef.current = list;
        setChapters(list);
        setCatalogLoading(false);
        if (!list.length) return;

        const saved = readPosition(book.id);
        const resumed = list.find((item) => item.n === saved.chapter);
        const chosen = resumed || list[0];
        const ratio = resumed ? saved.scroll : 0;
        resumeRef.current = {
          chapter: chosen.n,
          ratio,
          resumed: Boolean(resumed),
        };
        activeNRef.current = chosen.n;
        ratioRef.current = ratio;
        setCurrentN(chosen.n);
        setScrollRatio(ratio);
      })
      .catch((error) => {
        if (!alive) return;
        setCatalogLoading(false);
        setCatalogError(error?.message || "作品目录加载失败");
      });

    return () => {
      alive = false;
      chapterRequestRef.current += 1;
    };
  }, [book.id, catalogAttempt, fetchCatalog]);

  useEffect(() => {
    try {
      localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
    } catch {
      // Settings still work for the current session without persistent storage.
    }
  }, [settings]);

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    const previouslyFocused = document.activeElement;
    if (previouslyFocused && previouslyFocused !== rootRef.current) {
      returnFocusRef.current = previouslyFocused;
    }
    document.body.style.overflow = "hidden";
    rootRef.current?.focus();
    return () => {
      document.body.style.overflow = previousOverflow;
      const target = returnFocusRef.current;
      requestAnimationFrame(() => {
        if (target?.isConnected) target.focus({ preventScroll: true });
      });
    };
  }, []);

  useEffect(
    () => () => {
      clearTimeout(savePositionTimerRef.current);
      if (progressFrameRef.current) {
        cancelAnimationFrame(progressFrameRef.current);
      }
      if (resumeRef.current.resumed) {
        writePosition(book.id, activeNRef.current, ratioRef.current);
      }
      if (document.fullscreenElement === rootRef.current) {
        document.exitFullscreen?.().catch(() => {});
      }
    },
    [book.id],
  );

  useEffect(() => {
    const updateFullscreen = () =>
      setFullscreen(document.fullscreenElement === rootRef.current);
    document.addEventListener("fullscreenchange", updateFullscreen);
    return () =>
      document.removeEventListener("fullscreenchange", updateFullscreen);
  }, []);

  useEffect(() => {
    if (!settingsOpen) return;
    const closeOutside = (event) => {
      if (
        !settingsPanelRef.current?.contains(event.target) &&
        !settingsButtonRef.current?.contains(event.target)
      ) {
        setSettingsOpen(false);
      }
    };
    document.addEventListener("pointerdown", closeOutside);
    return () => document.removeEventListener("pointerdown", closeOutside);
  }, [settingsOpen]);

  useLayoutEffect(() => {
    const pane = scrollRef.current;
    if (view !== "reading" || !pane || !page || page.n !== currentN) return;
    const pending = pendingRestoreRef.current;
    if (pending?.n === currentN) {
      const available = Math.max(0, pane.scrollHeight - pane.clientHeight);
      pane.scrollTop = Math.round(available * clamp(pending.ratio));
      pendingRestoreRef.current = null;
    } else {
      pane.scrollTop = 0;
    }
  }, [page, currentN, view]);

  useLayoutEffect(() => {
    const pane = scrollRef.current;
    if (view !== "reading" || !pane || !page || page.n !== currentN) return;
    const available = Math.max(0, pane.scrollHeight - pane.clientHeight);
    pane.scrollTop = Math.round(available * ratioRef.current);
  }, [
    currentN,
    page,
    settings.fontFamily,
    settings.fontSize,
    settings.lineHeight,
    settings.width,
    view,
  ]);

  useEffect(() => {
    if (!tocOpen || !currentN) return;
    const id = requestAnimationFrame(() => {
      tocCurrentRef.current?.scrollIntoView({ block: "center" });
    });
    return () => cancelAnimationFrame(id);
  }, [tocOpen, currentN]);

  const rememberCurrent = useCallback(() => {
    clearTimeout(savePositionTimerRef.current);
    writePosition(book.id, activeNRef.current, ratioRef.current);
  }, [book.id]);

  const enterReader = useCallback(
    (n, ratio = 0) => {
      if (n == null) return;
      resumeRef.current = {
        chapter: n,
        ratio: clamp(ratio),
        resumed: true,
      };
      setView("reading");
      setSettingsOpen(false);
      if (window.innerWidth < 960) setTocOpen(false);
      showChapter(n, ratio);
    },
    [showChapter],
  );

  const returnToOverview = useCallback(() => {
    if (view === "reading") rememberCurrent();
    setSettingsOpen(false);
    setView("overview");
  }, [rememberCurrent, view]);

  const selectChapter = useCallback(
    (n) => {
      if (n == null) return;
      if (view === "overview") {
        const ratio = n === activeNRef.current ? ratioRef.current : 0;
        enterReader(n, ratio);
        return;
      }
      if (n === activeNRef.current) {
        if (window.innerWidth < 960) setTocOpen(false);
        return;
      }
      rememberCurrent();
      if (window.innerWidth < 960) setTocOpen(false);
      setSettingsOpen(false);
      showChapter(n, 0);
    },
    [enterReader, rememberCurrent, showChapter, view],
  );

  useEffect(() => {
    const onKeyDown = (event) => {
      if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) {
        return;
      }
      const root = rootRef.current;
      if (event.key === "Tab" && root) {
        const focusable = [
          ...root.querySelectorAll(
            'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
          ),
        ].filter(
          (node) =>
            node.getClientRects().length > 0 &&
            getComputedStyle(node).visibility !== "hidden",
        );
        if (!focusable.length) {
          event.preventDefault();
          root.focus();
          return;
        }
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        const active = document.activeElement;
        if (!root.contains(active) || active === root) {
          event.preventDefault();
          (event.shiftKey ? last : first).focus();
        } else if (event.shiftKey && active === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && active === last) {
          event.preventDefault();
          first.focus();
        }
        return;
      }
      if (event.key === "Escape") {
        if (tocOpen && query) {
          setQuery("");
        } else if (settingsOpen) {
          setSettingsOpen(false);
        } else if (tocOpen && window.innerWidth < 960) {
          setTocOpen(false);
        } else {
          onClose();
        }
        return;
      }
      if (settingsOpen) return;
      if (view === "overview") return;
      const target = event.target;
      if (
        target instanceof HTMLElement &&
        (["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName) ||
          target.isContentEditable)
      ) {
        return;
      }
      if (event.key === "ArrowLeft" || event.key === "PageUp") {
        if (previousChapter) {
          event.preventDefault();
          selectChapter(previousChapter.n);
        }
      } else if (event.key === "ArrowRight" || event.key === "PageDown") {
        if (nextChapter) {
          event.preventDefault();
          selectChapter(nextChapter.n);
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [
    nextChapter,
    onClose,
    previousChapter,
    query,
    selectChapter,
    settingsOpen,
    tocOpen,
    view,
  ]);

  useLayoutEffect(() => {
    if (view === "overview") scrollRef.current?.scrollTo({ top: 0 });
  }, [view]);

  function onScroll() {
    const pane = scrollRef.current;
    if (!pane || view !== "reading") return;
    const available = Math.max(0, pane.scrollHeight - pane.clientHeight);
    const ratio = available ? clamp(pane.scrollTop / available) : 0;
    ratioRef.current = ratio;
    if (!progressFrameRef.current) {
      progressFrameRef.current = requestAnimationFrame(() => {
        progressFrameRef.current = null;
        setScrollRatio(ratioRef.current);
      });
    }
    clearTimeout(savePositionTimerRef.current);
    savePositionTimerRef.current = setTimeout(rememberCurrent, 160);
  }

  async function toggleFullscreen() {
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
      } else {
        await rootRef.current?.requestFullscreen?.();
      }
    } catch {
      // The reader remains usable if the browser declines fullscreen.
    }
  }

  function updateSetting(key, value) {
    setSettings((old) => ({ ...old, [key]: value }));
  }

  const wordCount = Number(page?.size || currentMeta?.size || 0);
  const readingMinutes = Math.max(1, Math.ceil(wordCount / 500));
  const readerStyle = {
    "--reader-font-size": `${settings.fontSize}px`,
    "--reader-line-height": LINE_HEIGHTS[settings.lineHeight].value,
    "--reader-content-width": `${WIDTHS[settings.width].value}px`,
    "--reader-font-family": FONT_FAMILIES[settings.fontFamily].value,
  };

  return (
    <div
      ref={rootRef}
      className={`book-reader reader-theme-${settings.theme}`}
      style={readerStyle}
      role="dialog"
      aria-modal="true"
      aria-labelledby="reader-book-title"
      tabIndex={-1}
      data-current-chapter={currentN || ""}
    >
      <div
        className="reader-progress"
        role="progressbar"
        aria-label="全书阅读进度"
        aria-valuemin="0"
        aria-valuemax="100"
        aria-valuenow={Math.round(overallProgress)}
      >
        <span style={{ width: `${overallProgress}%` }} />
      </div>

      <header className="reader-topbar">
        <button
          type="button"
          className="reader-back"
          aria-label="返回全部作品"
          onClick={onClose}
        >
          <ArrowLeft />
          <span>全部作品</span>
        </button>

        <button
          type="button"
          className={`reader-title ${view === "overview" ? "active" : ""}`}
          aria-label={`查看《${book.title}》封面与简介`}
          aria-current={view === "overview" ? "page" : undefined}
          title="查看封面与作品简介"
          onClick={returnToOverview}
        >
          <span className="reader-title-line">
            <strong id="reader-book-title">{book.title}</strong>
            <BookOpenText />
          </span>
          <small>
            {view === "overview"
              ? `${chapters.length} 章 · ${num(totalWords)} 字`
              : currentMeta
              ? `第 ${currentMeta.n} 章 · ${currentIndex + 1} / ${chapters.length}`
              : catalogLoading
                ? "正在载入目录…"
                : "尚无章节"}
          </small>
        </button>

        <div className="reader-actions">
          <button
            type="button"
            className={`reader-tool ${tocOpen ? "active" : ""}`}
            aria-label="章节目录"
            aria-expanded={tocOpen}
            title="章节目录"
            onClick={() => {
              setSettingsOpen(false);
              setTocOpen((open) => !open);
            }}
          >
            <List />
            <span>目录</span>
          </button>
          <button
            ref={settingsButtonRef}
            type="button"
            className={`reader-tool ${settingsOpen ? "active" : ""}`}
            aria-label="阅读设置"
            aria-expanded={settingsOpen}
            title="阅读设置"
            onClick={() => {
              if (!settingsOpen && window.innerWidth < 960) setTocOpen(false);
              setSettingsOpen((open) => !open);
            }}
          >
            <Settings2 />
            <span>设置</span>
          </button>
          <a
            className="reader-tool reader-export"
            href={`/api/export?id=${encodeURIComponent(book.id)}&format=txt`}
            title="导出 TXT"
            aria-label="导出 TXT"
          >
            <Download />
            <span>导出</span>
          </a>
          <button
            type="button"
            className="reader-tool reader-fullscreen"
            aria-label={fullscreen ? "退出全屏" : "全屏阅读"}
            title={fullscreen ? "退出全屏" : "全屏阅读"}
            onClick={toggleFullscreen}
          >
            {fullscreen ? <Minimize2 /> : <Maximize2 />}
          </button>
        </div>
      </header>

      {settingsOpen && (
        <section
          ref={settingsPanelRef}
          className="reader-settings-panel"
          role="dialog"
          aria-label="阅读设置面板"
        >
          <div className="reader-settings-head">
            <div>
              <b>阅读设置</b>
              <small>设置会自动保存，并应用到之后的阅读</small>
            </div>
            <button
              type="button"
              className="reader-icon-button"
              aria-label="关闭阅读设置"
              onClick={() => setSettingsOpen(false)}
            >
              <X />
            </button>
          </div>

          <div className="reader-setting">
            <label>阅读主题</label>
            <div className="reader-theme-options">
              {THEMES.map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  className={settings.theme === id ? "chosen" : ""}
                  aria-pressed={settings.theme === id}
                  onClick={() => updateSetting("theme", id)}
                >
                  <i className={`reader-swatch swatch-${id}`}>
                    <Icon />
                  </i>
                  <span>{label}</span>
                </button>
              ))}
            </div>
          </div>

          <div className="reader-setting">
            <div className="reader-setting-label">
              <label>正文字号</label>
              <span>{settings.fontSize} px</span>
            </div>
            <div className="reader-font-controls">
              <button
                type="button"
                aria-label="减小字号"
                disabled={settings.fontSize <= 14}
                onClick={() =>
                  updateSetting("fontSize", Math.max(14, settings.fontSize - 1))
                }
              >
                <Minus />
              </button>
              <div className="reader-size-track">
                <i style={{ width: `${((settings.fontSize - 14) / 16) * 100}%` }} />
              </div>
              <button
                type="button"
                aria-label="增大字号"
                disabled={settings.fontSize >= 30}
                onClick={() =>
                  updateSetting("fontSize", Math.min(30, settings.fontSize + 1))
                }
              >
                <Plus />
              </button>
            </div>
          </div>

          <div className="reader-setting">
            <label>行间距</label>
            <div className="reader-segmented">
              {Object.entries(LINE_HEIGHTS).map(([id, item]) => (
                <button
                  key={id}
                  type="button"
                  className={settings.lineHeight === id ? "chosen" : ""}
                  aria-pressed={settings.lineHeight === id}
                  onClick={() => updateSetting("lineHeight", id)}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>

          <div className="reader-setting">
            <label>正文宽度</label>
            <div className="reader-segmented">
              {Object.entries(WIDTHS).map(([id, item]) => (
                <button
                  key={id}
                  type="button"
                  className={settings.width === id ? "chosen" : ""}
                  aria-pressed={settings.width === id}
                  onClick={() => updateSetting("width", id)}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>

          <div className="reader-setting">
            <label>正文字体</label>
            <div className="reader-segmented">
              {Object.entries(FONT_FAMILIES).map(([id, item]) => (
                <button
                  key={id}
                  type="button"
                  className={settings.fontFamily === id ? "chosen" : ""}
                  aria-pressed={settings.fontFamily === id}
                  onClick={() => updateSetting("fontFamily", id)}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>

          <button
            type="button"
            className="reader-reset"
            onClick={() => setSettings(DEFAULT_SETTINGS)}
          >
            恢复默认设置
          </button>
        </section>
      )}

      <div className="reader-layout">
        {tocOpen && (
          <>
            <button
              type="button"
              className="reader-toc-backdrop"
              aria-label="关闭章节目录"
              onClick={() => setTocOpen(false)}
            />
            <aside className="reader-toc" aria-label="章节目录">
              <div className="reader-toc-head">
                <div>
                  <b>章节目录</b>
                  <small>
                    {chapters.length} 章 · {num(totalWords)} 字
                  </small>
                </div>
                <button
                  type="button"
                  className="reader-icon-button reader-toc-close"
                  aria-label="收起章节目录"
                  onClick={() => setTocOpen(false)}
                >
                  <X />
                </button>
              </div>
              <label className="reader-toc-search">
                <Search />
                <input
                  type="search"
                  placeholder="搜索章节"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                />
                {query && (
                  <button
                    type="button"
                    aria-label="清空章节搜索"
                    onClick={() => setQuery("")}
                  >
                    <X />
                  </button>
                )}
              </label>
              <div className="reader-toc-list">
                {catalogLoading && (
                  <div className="reader-toc-loading">
                    <span />
                    <span />
                    <span />
                    <span />
                  </div>
                )}
                {!catalogLoading &&
                  groupedChapters.map((group) => (
                    <section key={group.volume} className="reader-volume">
                      <h3>{group.volume}</h3>
                      {group.chapters.map((item) => {
                        const active = item.n === currentN;
                        return (
                          <button
                            key={item.n}
                            ref={active ? tocCurrentRef : null}
                            type="button"
                            className={`reader-toc-item ${active ? "current" : ""}`}
                            aria-current={active ? "page" : undefined}
                            onClick={() => selectChapter(item.n)}
                          >
                            <span className="reader-toc-number">
                              {active ? <Check /> : item.n}
                            </span>
                            <span className="reader-toc-copy">
                              <b>{item.title || `第 ${item.n} 章`}</b>
                              <small>
                                第 {item.n} 章 · {num(item.size || 0)} 字
                              </small>
                            </span>
                          </button>
                        );
                      })}
                    </section>
                  ))}
                {!catalogLoading && !filteredChapters.length && (
                  <p className="reader-toc-empty">
                    {query ? "没有匹配的章节" : "尚无定稿章节"}
                  </p>
                )}
              </div>
            </aside>
          </>
        )}

        <div className="reader-main" role="region" aria-label="小说正文">
          <div
            ref={scrollRef}
            className="reader-scroll"
            onScroll={onScroll}
            aria-busy={catalogLoading || pageLoading}
          >
            {catalogError ? (
              <div className="reader-state">
                <BookOpenText />
                <h2>目录暂时无法打开</h2>
                <p>{catalogError}</p>
                <button
                  type="button"
                  className="primary"
                  onClick={() => setCatalogAttempt((attempt) => attempt + 1)}
                >
                  重新加载
                </button>
              </div>
            ) : !catalogLoading && !chapters.length ? (
              <div className="reader-state">
                <BookOpenText />
                <h2>还没有可预览的定稿章节</h2>
                <p>作品产出定稿章节后，可以在这里按阅读器版式阅读。</p>
                <button type="button" className="outline" onClick={onClose}>
                  返回全部作品
                </button>
              </div>
            ) : catalogLoading ? (
              <article className="reader-page">
                <div className="reader-loading" aria-label="正在加载作品信息">
                  <span className="short" />
                  <span className="title" />
                  <span className="meta" />
                  <span />
                  <span />
                  <span className="medium" />
                </div>
              </article>
            ) : view === "overview" ? (
              <ReaderOverview
                book={book}
                chapters={chapters}
                totalWords={totalWords}
                resume={{
                  chapter: activeNRef.current ?? resumeRef.current.chapter,
                  ratio: ratioRef.current,
                  resumed: resumeRef.current.resumed,
                }}
                onRead={() =>
                  enterReader(
                    activeNRef.current ?? resumeRef.current.chapter,
                    ratioRef.current,
                  )
                }
                onFirst={() => enterReader(chapters[0].n, 0)}
                onToc={() => {
                  setSettingsOpen(false);
                  setTocOpen(true);
                }}
              />
            ) : (
              <article className="reader-page">
                {pageError ? (
                  <div className="reader-state compact">
                    <h2>本章加载失败</h2>
                    <p>{pageError}</p>
                    <button
                      type="button"
                      className="outline"
                      onClick={() => showChapter(currentN, ratioRef.current)}
                    >
                      重新加载本章
                    </button>
                  </div>
                ) : pageLoading && !page ? (
                  <div className="reader-loading" aria-label="正在加载章节">
                    <span className="short" />
                    <span className="title" />
                    <span className="meta" />
                    <span />
                    <span />
                    <span className="medium" />
                    <span />
                    <span className="short" />
                  </div>
                ) : page ? (
                  <>
                    <header className="reader-chapter-head">
                      <div className="reader-chapter-meta">
                        {currentMeta?.volume && (
                          <span className="reader-volume-label">
                            {currentMeta.volume}
                          </span>
                        )}
                        <span>第 {page.n} 章</span>
                        <span>{num(wordCount)} 字</span>
                        <span>约 {readingMinutes} 分钟</span>
                      </div>
                      <h1>{page.title || `第 ${page.n} 章`}</h1>
                    </header>
                    <div className="reader-body">
                      {paragraphs.map((text, index) => (
                        <p key={`${page.n}-${index}`}>{text}</p>
                      ))}
                    </div>
                    <div className="reader-end-mark">
                      <span>本章完</span>
                    </div>
                    <nav className="reader-chapter-nav" aria-label="章节导航">
                      <button
                        type="button"
                        className="reader-chapter-link reader-prev"
                        disabled={!previousChapter}
                        onClick={() => selectChapter(previousChapter?.n)}
                      >
                        <ChevronLeft />
                        <span>
                          <small>上一章</small>
                          <b>
                            {previousChapter
                              ? previousChapter.title || `第 ${previousChapter.n} 章`
                              : "已经是第一章"}
                          </b>
                        </span>
                      </button>
                      <button
                        type="button"
                        className="reader-chapter-link reader-next"
                        disabled={!nextChapter}
                        onClick={() => selectChapter(nextChapter?.n)}
                      >
                        <span>
                          <small>下一章</small>
                          <b>
                            {nextChapter
                              ? nextChapter.title || `第 ${nextChapter.n} 章`
                              : "已经读完"}
                          </b>
                        </span>
                        <ChevronRight />
                      </button>
                    </nav>
                  </>
                ) : (
                  <div className="reader-loading" aria-label="正在准备正文">
                    <span className="short" />
                    <span className="title" />
                    <span />
                    <span />
                    <span className="medium" />
                  </div>
                )}
              </article>
            )}
          </div>
        </div>
      </div>

      <span className="sr-only" aria-live="polite">
        {page ? `正在阅读第 ${page.n} 章，${page.title || ""}` : ""}
      </span>
    </div>
  );
}
