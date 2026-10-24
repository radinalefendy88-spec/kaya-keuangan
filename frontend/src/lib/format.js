export const rupiah = (n) =>
  "Rp " + Number(n || 0).toLocaleString("id-ID", { minimumFractionDigits: 0, maximumFractionDigits: 2 });

export const num = (n) => Number(n || 0).toLocaleString("id-ID", { maximumFractionDigits: 2 });

export const fdate = (d) =>
  d ? new Date(d + "T00:00:00").toLocaleDateString("id-ID", { day: "2-digit", month: "short", year: "numeric" }) : "-";

export const today = () => {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
};

export const yearStart = () => today().slice(0, 4) + "-01-01";

export const ACC_TYPES = {
  1: "Aset", 2: "Kewajiban", 3: "Ekuitas", 4: "Pendapatan", 5: "Beban Pokok",
  6: "Beban Operasional", 7: "Pendapatan Lain", 8: "Beban Lain",
};

export const accOpts = (list, f = () => true) =>
  (list || []).filter(f).map((a) => ({ value: a.code, label: `${a.code} · ${a.name}` }));

export const ROLE_LABEL = { admin: "Admin", akuntan: "Akuntan", kasir: "Kasir", viewer: "Viewer" };
