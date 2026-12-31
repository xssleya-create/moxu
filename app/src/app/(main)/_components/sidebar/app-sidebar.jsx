import {
  LibraryBig,
  PenLine,
  PanelLeftClose,
  Settings,
  Blocks,
} from "lucide-react";
export function AppSidebar({ route, go, toggle, d, settings }) {
  const navitem = (id, icon, label) => (
    <button
      className={"nav " + (route === id ? "current" : "")}
      onClick={() => go(id)}
    >
      {icon}
      {label}
    </button>
  );
  return (
    <>
      <div className="veil" onClick={() => toggle(true)} />
      <aside>
        <div className="brand">
          <i>
            <svg viewBox="0 0 36 36" width="32" height="32" fill="none">
              <path
                d="M4 25V10L18 21L32 10V25"
                stroke="#533de8"
                strokeWidth="5"
                strokeLinejoin="round"
                strokeLinecap="round"
              />
              <path
                d="M5 17L14 25Q18 28 22 25L31 17"
                stroke="#8c7aff"
                strokeWidth="4"
                strokeLinecap="round"
              />
            </svg>
          </i>
          墨序 <strong>MOXU</strong>
          <button
            aria-label="折叠侧栏"
            className="right"
            onClick={() => toggle(true)}
          >
            <PanelLeftClose />
          </button>
        </div>
        {navitem("new", <PenLine />, "创作新书")}
        {navitem("shelf", <LibraryBig />, "全部作品")}
        <hr />
        <div className="caption">最近创作</div>
        <div className="recent">
          {d.books.slice(0, 12).map((b) => (
            <button
              key={b.id}
              onClick={() => go(b.id)}
              className={"nav " + (route === b.id ? "current" : "")}
            >
              <span className={"dot " + b.status} />
              <span>{b.title}</span>
            </button>
          ))}
        </div>
        <hr />
        {navitem("extensions", <Blocks />, "扩展与工具")}
        <button className="nav bottom" onClick={settings}>
          <Settings />
          模型设置
          <small className="right">{d.model ? "已配置" : "未配置"}</small>
        </button>
      </aside>
    </>
  );
}
