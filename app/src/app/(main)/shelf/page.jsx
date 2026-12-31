import { useState } from "react";
import {
  AlertTriangle,
  BookOpenText,
  ChevronRight,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { num } from "@/lib/format";
import { BookCover } from "@/components/book-cover";
import { BookReader } from "./_components/book-reader";

export function Shelf({ books, go, refresh }) {
  const [query, search] = useState("");
  const [pending, setPending] = useState(null);
  const [readingBook, setReadingBook] = useState(null);
  const [confirmTitle, setConfirmTitle] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState("");
  const filtered = books.filter((row) => {
    const keyword = query.trim().toLowerCase();
    if (!keyword) return true;
    return [
      row.title,
      row.synopsis,
      row.cover?.label,
      row.settings?.mode,
      row.stage,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase()
      .includes(keyword);
  });

  function askDelete(book) {
    setPending(book);
    setConfirmTitle("");
    setError("");
  }

  function closeDelete() {
    if (deleting) return;
    setPending(null);
    setConfirmTitle("");
    setError("");
  }

  async function removeBook() {
    if (!pending || confirmTitle !== pending.title || deleting) return;
    setDeleting(true);
    setError("");
    try {
      await api("delete-book", {
        id: pending.id,
        title: confirmTitle,
        confirmed: true,
      });
      setPending(null);
      setConfirmTitle("");
      refresh?.();
    } catch (e) {
      setError(e.message);
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="create shelf">
      <div className="flex">
        <h2>
          全部作品 <small>{books.length}</small>
        </h2>
        <button className="primary right" onClick={() => go("new")}>
          <Plus />
          创作新书
        </button>
      </div>
      <label className="finder">
        <Search />
        <input
          type="search"
          placeholder="搜索书名"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
      </label>
      <section>
        {filtered.map((b) => (
          <div key={b.id} className="bookline">
            <button className="bookline-main" onClick={() => go(b.id)}>
              <BookCover book={b} variant="thumb" />
              <div className="bookline-info">
                <div className="bookline-title">
                  <b>{b.title}</b>
                  <span>
                    <span className={"dot " + b.status} /> {b.status}
                  </span>
                </div>
                <small className="bookline-meta">
                  {b.cover?.label ? `${b.cover.label} · ` : ""}
                  {b.settings.mode} · {b.stage}
                </small>
                <small className="bookline-synopsis">
                  {b.synopsis ||
                    b.settings.idea ||
                    "开始阅读，进入这个故事。"}
                </small>
              </div>
              <div className="bookline-progress">
                <progress max={b.settings.count} value={b.done} />
                <small>
                  {b.done} / {b.settings.count} 章 · {num(b.words)} 字
                </small>
              </div>
              <ChevronRight />
            </button>
            <div className="book-actions">
              <button
                type="button"
                className="book-preview"
                disabled={!b.done}
                aria-label={`预览《${b.title}》`}
                title={b.done ? "以阅读器方式预览" : "尚无定稿章节"}
                onClick={() => setReadingBook(b)}
              >
                <BookOpenText />
                <span>预览</span>
              </button>
              <button
                type="button"
                className="book-delete"
                disabled={b.status === "运行中"}
                aria-label={`删除《${b.title}》`}
                title={
                  b.status === "运行中" ? "请先暂停作品再删除" : "删除作品"
                }
                onClick={() => askDelete(b)}
              >
                <Trash2 />
                <span>删除</span>
              </button>
            </div>
          </div>
        ))}
        {!filtered.length && (
          <p className="empty">{query ? "没有匹配的书名" : "还没有作品"}</p>
        )}
      </section>

      {pending && (
        <div className="modal delete-book-modal" role="dialog" aria-modal="true">
          <div className="card delete-book-card">
            <button
              type="button"
              className="icon-button delete-close"
              aria-label="关闭删除确认"
              onClick={closeDelete}
              disabled={deleting}
            >
              <X />
            </button>
            <div className="delete-warning-icon">
              <AlertTriangle />
            </div>
            <h3>永久删除《{pending.title}》？</h3>
            <p className="delete-summary">
              将删除 {pending.done} / {pending.settings.count} 章正文、
              {num(pending.words)} 字，以及该作品的全部规划、尝试、审校、记忆、
              伏笔、费用与工具调用记录。此操作不可恢复。
            </p>
            {pending.status === "待核对" && (
              <div className="delete-callout">
                此作品存在“待核对”的外部调用。建议先向服务商核对账单；继续删除会移除
                本地审计记录。
              </div>
            )}
            <label className="delete-confirm-field">
              <span>请输入完整书名以确认：</span>
              <input
                autoFocus
                value={confirmTitle}
                placeholder={pending.title}
                onChange={(e) => setConfirmTitle(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    removeBook();
                  }
                }}
              />
            </label>
            {error && <div className="model-alert error">{error}</div>}
            <div className="delete-actions">
              <button type="button" className="outline" onClick={closeDelete}>
                取消
              </button>
              <button
                type="button"
                className="danger-primary"
                disabled={deleting || confirmTitle !== pending.title}
                onClick={removeBook}
              >
                <Trash2 />
                {deleting ? "删除中…" : "永久删除"}
              </button>
            </div>
          </div>
        </div>
      )}

      {readingBook && (
        <BookReader
          key={readingBook.id}
          book={readingBook}
          onClose={() => setReadingBook(null)}
        />
      )}
    </div>
  );
}
