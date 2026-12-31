export const num = (x) => Number(x).toLocaleString("en-US");
export const safe = (s, d = {}) => {
  try {
    return JSON.parse(s) ?? d;
  } catch {
    return d;
  }
};
