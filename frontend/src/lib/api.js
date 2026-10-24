import axios from "axios";

export const api = axios.create({ baseURL: `${process.env.REACT_APP_BACKEND_URL}/api` });

api.interceptors.request.use((c) => {
  const t = localStorage.getItem("token");
  if (t) c.headers.Authorization = `Bearer ${t}`;
  return c;
});

api.interceptors.response.use(
  (r) => r,
  async (e) => {
    const cfg = e.config || {};
    const isAuth = (cfg.url || "").includes("/auth/");
    if (e.response?.status === 401 && !isAuth && !cfg._retry && localStorage.getItem("refresh")) {
      cfg._retry = true;
      try {
        const { data } = await api.post("/auth/refresh", { refresh_token: localStorage.getItem("refresh") });
        localStorage.setItem("token", data.access_token);
        return api(cfg);
      } catch {
        localStorage.clear();
        if (window.location.pathname !== "/login") window.location.href = "/login";
      }
    }
    return Promise.reject(e);
  }
);

export function errMsg(e) {
  const d = e?.response?.data?.detail;
  if (d == null) return e?.message || "Terjadi kesalahan. Coba lagi.";
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x) => x?.msg || JSON.stringify(x)).join(" ");
  return d.msg || String(d);
}
