import { api } from "@/lib/api";
import { useState, useEffect, useCallback } from "react";
import { PanelLeft, ChevronRight } from "lucide-react";
import { AppSidebar } from "./_components/sidebar/app-sidebar";
import { useRoute } from "@/navigation/use-route";
import { Create } from "./create/page";
import { Shelf } from "./shelf/page";
import { Workspace } from "./workspace/page";
import { Extensions } from "./extensions/page";
import { ModelSettings } from "@/components/model-settings";
export function App() {
  const route = useRoute();
  const [connected, online] = useState(true);
  const [d, update] = useState({ books: [] }),
    [modal, show] = useState(false),
    [fold, toggle] = useState(innerWidth < 850);
  const go = (x) => {
    location.hash = x;
    if (innerWidth < 850) toggle(true);
  };
  function refresh() {
    api("list")
      .then((data) => {
        online(true);
        update(data);
      })
      .catch(() => online(false));
  }
  useEffect(() => {
    let id = setInterval(refresh, 2500);
    return () => clearInterval(id);
  }, []);
  useEffect(() => {
    refresh();
    document.querySelector("main").scrollTop = 0;
  }, [route]);
  useEffect(() => {
    if (route === "preview") location.hash = "new";
  }, [route]);
  const settings = () => show(true);
  const syncStatus = useCallback(
    (id, status) =>
      update((old) => ({
        ...old,
        books: old.books.map((book) =>
          book.id === id ? { ...book, status } : book,
        ),
      })),
    [],
  );
  return (
    <div className={"shell " + (fold ? "fold" : "")}>
      {!fold && <AppSidebar {...{ route, go, toggle, d, settings }} />}
      <main>
        <div className="top">
          {fold && (
            <button aria-label="展开侧栏" onClick={() => toggle(false)}>
              <PanelLeft />
            </button>
          )}
          <span>工作空间</span>
          <ChevronRight size={14} />
          {{ new: "创作新书", shelf: "全部作品" }[route] ||
            (route === "extensions" ? "扩展与工具" : null) ||
            "创作工作台"}
          <small className="right">
            <span className={connected ? "dot 已完结" : "dot 待处理"} />
            {connected ? "本地服务正常" : "正在重连"}
          </small>
        </div>
        {route === "new" && (
          <Create data={d} active go={go} settings={settings} />
        )}
        {route === "shelf" ? (
          <Shelf books={d.books} go={go} refresh={refresh} />
        ) : route === "extensions" ? (
          <Extensions data={d} />
        ) : (
          route !== "new" && (
            <Workspace key={route} id={route} syncStatus={syncStatus} />
          )
        )}
      </main>
      {modal && <ModelSettings {...{ d, show, refresh }} />}
    </div>
  );
}
