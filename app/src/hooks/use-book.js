import { api } from "@/lib/api";
import { useState, useEffect } from "react";
export function useBook(id) {
  const [x, set] = useState(),
    [err, error] = useState(""),
    [nonce, reload] = useState(0);
  useEffect(() => {
    let delay = 350,
      seq = -1,
      items = new Map(),
      chapters = [],
      stop = false,
      timer;
    async function pull() {
      try {
        const y = await api(
          "book?id=" + encodeURIComponent(id) + "&since=" + seq,
        );
        if (stop) return;
        delay = ["已完结", "本次完成"].includes(y.status) ? 5000 : 350;
        for (let r of y.tasks) items.set(r.id, r);
        if (y.chapters) chapters = y.chapters;
        seq = y.seq;
        set({ ...y, tasks: [...items.values()], chapters });
        error("");
      } catch (e) {
        if (!stop) error(e.message);
      }
      if (!stop) timer = setTimeout(pull, delay);
    }
    pull();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [id, nonce]);

  return { x, err, reload: () => reload((value) => value + 1) };
}
export function useChapter(id, cn, entry) {
  const [page, load] = useState(null);
  useEffect(() => {
    let on = true;
    load(null);
    if (entry)
      api("chapter?id=" + id + "&n=" + cn)
        .then((v) => {
          if (on) load(v);
        })
        .catch(() => {
          if (on) load(null);
        });
    return () => (on = false);
  }, [id, cn, entry?.version]);
  return page?.n === cn ? page : null;
}
