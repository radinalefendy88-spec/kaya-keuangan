import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { Toaster } from "./components/ui/sonner";
import { AuthProvider, useAuth } from "./context/AuthContext";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Masters from "./pages/Masters";
import Journals from "./pages/Journals";
import Opening from "./pages/Opening";
import Cash from "./pages/Cash";
import Reconcile from "./pages/Reconcile";
import Docs from "./pages/Docs";
import Payments from "./pages/Payments";
import Stock from "./pages/Stock";
import InventoryOps from "./pages/InventoryOps";
import Assets from "./pages/Assets";
import Reports from "./pages/Reports";
import Company from "./pages/Company";
import Closing from "./pages/Closing";
import Gallery from "./pages/Gallery";

function Protected() {
  const { user } = useAuth();
  if (user === null) return <div className="flex min-h-screen items-center justify-center text-sm text-slate-400">Memuat...</div>;
  if (!user) return <Navigate to="/login" replace />;
  return <Layout />;
}

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<Protected />}>
            <Route index element={<Dashboard />} />
            <Route path="master/:entity" element={<Masters />} />
            <Route path="settings/users" element={<Masters entity="users" />} />
            <Route path="settings/company" element={<Company />} />
            <Route path="gl/opening" element={<Opening />} />
            <Route path="gl/closing" element={<Closing />} />
            <Route path="gl/journals/:type" element={<Journals />} />
            <Route path="cash/reconcile" element={<Reconcile />} />
            <Route path="cash/:kind" element={<Cash />} />
            <Route path="doc/:doctype" element={<Docs />} />
            <Route path="payment/:kind" element={<Payments />} />
            <Route path="inventory/stock" element={<Stock />} />
            <Route path="inventory/adjustments" element={<InventoryOps mode="adjustments" />} />
            <Route path="inventory/transfers" element={<InventoryOps mode="transfers" />} />
            <Route path="assets/:tab" element={<Assets />} />
            <Route path="reports/:key" element={<Reports />} />
            <Route path="gallery" element={<Gallery />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
      <Toaster richColors position="top-right" />
    </AuthProvider>
  );
}

export default App;
