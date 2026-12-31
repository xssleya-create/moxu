import { useState, useEffect } from "react";
export function useRoute() {
  const [route, nav] = useState(location.hash.slice(1) || "new");
  useEffect(() => {
    const sync = () => nav(location.hash.slice(1) || "new");
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  return route;
}
