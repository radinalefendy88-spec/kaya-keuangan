import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { ChevronDown, LogOut, Menu, HardHat } from "lucide-react";
import { Sheet, SheetContent } from "./ui/sheet";
import { Button } from "./ui/button";
import { NAV } from "../lib/nav";
import { useAuth } from "../context/AuthContext";
import { ROLE_LABEL } from "../lib/format";

function NavGroup({ g, path, onNav }) {
  const active = g.items?.some((i) => path.startsWith(i.to));
  const [open, setOpen] = useState(active);
  const Icon = g.icon;
  if (!g.items) {
    return (
      <NavLink to={g.to} end onClick={onNav} data-testid={`nav-${g.key}`}
        className={({ isActive }) => `flex items-center gap-3 rounded-sm px-3 py-2 text-sm font-medium transition-colors ${isActive ? "bg-amber-500 text-slate-950" : "text-slate-300 hover:bg-slate-800 hover:text-white"}`}>
        <Icon className="h-4 w-4" /> {g.label}
      </NavLink>
    );
  }
  return (
    <div>
      <button data-testid={`nav-group-${g.key}`} onClick={() => setOpen(!open)}
        className={`flex w-full items-center gap-3 rounded-sm px-3 py-2 text-sm font-medium transition-colors hover:bg-slate-800 ${active ? "text-amber-400" : "text-slate-300"}`}>
        <Icon className="h-4 w-4" /> <span className="flex-1 text-left">{g.label}</span>
        <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <div className="ml-5 mt-0.5 space-y-0.5 border-l border-slate-800 pl-3">
          {g.items.map((i) => (
            <NavLink key={i.to} to={i.to} onClick={onNav} data-testid={`nav-link-${i.to.replaceAll("/", "-").slice(1)}`}
              className={({ isActive }) => `block rounded-sm px-2 py-1.5 text-[13px] transition-colors ${isActive ? "bg-slate-800 font-semibold text-white" : "text-slate-400 hover:text-white"}`}>
              {i.label}
            </NavLink>
          ))}
        </div>
      )}
    </div>
  );
}

function Sidebar({ onNav }) {
  const { pathname } = useLocation();
  const { can } = useAuth();
  const nav = NAV.map((g) => (g.items ? { ...g, items: g.items.filter((i) => !i.admin || can("users")) } : g));
  return (
    <div className="flex h-full flex-col bg-slate-950 text-slate-100">
      <div className="flex items-center gap-3 border-b border-slate-800 px-5 py-5">
        <div className="flex h-9 w-9 items-center justify-center rounded-sm bg-amber-500 text-slate-950"><HardHat className="h-5 w-5" /></div>
        <div className="leading-tight">
          <p className="font-heading text-sm font-bold">LSP Gatensi</p>
          <p className="text-[11px] text-slate-400">Kaya Konstruksi · Keuangan</p>
        </div>
      </div>
      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {nav.map((g) => <NavGroup key={g.key} g={g} path={pathname} onNav={onNav} />)}
      </nav>
    </div>
  );
}

export default function Layout() {
  const { user, logout } = useAuth();
  const [mobile, setMobile] = useState(false);
  const { pathname } = useLocation();
  return (
    <div className="min-h-screen bg-slate-50">
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 lg:block print:hidden"><Sidebar /></aside>
      <Sheet open={mobile} onOpenChange={setMobile}>
        <SheetContent side="left" className="w-72 border-0 p-0"><Sidebar onNav={() => setMobile(false)} /></SheetContent>
      </Sheet>
      <div className="lg:pl-64 print:pl-0">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur-md sm:px-8 print:hidden">
          <Button variant="ghost" size="icon" className="lg:hidden" data-testid="mobile-menu-btn" onClick={() => setMobile(true)}><Menu className="h-5 w-5" /></Button>
          <p className="hidden text-xs text-slate-500 lg:block">Sistem Informasi Keuangan · Tahun Buku {new Date().getFullYear()}</p>
          <div className="flex items-center gap-3">
            <div className="text-right leading-tight">
              <p data-testid="current-user-name" className="text-sm font-semibold text-slate-900">{user?.name}</p>
              <p data-testid="current-user-role" className="text-[11px] uppercase tracking-wider text-amber-600">{ROLE_LABEL[user?.role]}</p>
            </div>
            <Button variant="outline" size="sm" data-testid="logout-btn" onClick={logout}><LogOut className="mr-1 h-4 w-4" /> Keluar</Button>
          </div>
        </header>
        <main key={pathname} className="animate-in fade-in mx-auto max-w-[1400px] px-4 py-6 sm:px-8 sm:py-8 print:p-0">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
