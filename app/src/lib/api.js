export async function api(name, body) {
  let res = await fetch(
    "/api/" + name,
    body
      ? {
          method: "POST",
          body: JSON.stringify(body),
          headers: { "Content-Type": "application/json" },
        }
      : {},
  );
  let obj = await res.json();
  if (!res.ok) throw Error(String(obj));
  return obj;
}
