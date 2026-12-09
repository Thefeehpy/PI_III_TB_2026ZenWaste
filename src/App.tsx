import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { lazy, Suspense } from "react";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { Toaster } from "@/components/ui/toaster";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AuthProvider } from "@/contexts/AuthContext";
import { InventoryProvider } from "@/contexts/InventoryContext";
import { MarketplaceProvider } from "@/contexts/MarketplaceContext";
import { ThemeProvider } from "@/components/theme-provider";
import { DashboardLayout } from "@/layouts/DashboardLayout";
import { MarketplaceLayout } from "@/layouts/MarketplaceLayout";
import Index from "./pages/Index";
import Login from "./pages/Login";
import Register from "./pages/Register";
import Marketplace from "./pages/Marketplace";
import MarketIntelligence from "./pages/MarketIntelligence";
import Dashboard from "./pages/Dashboard";
import Inventory from "./pages/Inventory";
import CreateAd from "./pages/CreateAd";
import MyAds from "./pages/MyAds";
import Coletas from "./pages/Coletas";
import MinhaEmpresa from "./pages/MinhaEmpresa";
import FreightAudit from "./pages/FreightAudit";
import DriverDeliveries from "./pages/DriverDeliveries";
import CarrierDashboard from "./pages/CarrierDashboard";
import ClientDeliverySignature from "./pages/ClientDeliverySignature";
import NotFound from "./pages/NotFound";
import PaginaMTR from "./features/mtr/PaginaMTR";
import { PaymentLoading } from "@/components/payment/CheckoutUI";
import { AtualizacoesNotificacoes } from "@/components/AtualizacoesNotificacoes";
import { pagamentoIntegrado } from "@/lib/payment-mode";

const CheckoutHospedado = lazy(() => import("./features/checkout-hospedado/PaginaCheckoutHospedado"));
const Checkout = lazy(() => import("./pages/Checkout"));
const CheckoutPayment = lazy(() => import("./pages/CheckoutPayment"));
const CheckoutPix = lazy(() => import("./pages/CheckoutPix"));
const OrderDetails = lazy(() => import("./pages/OrderDetails"));
const Orders = lazy(() => import("./pages/Orders"));
const RelatorioESG = lazy(() => import("./pages/RelatorioESG"));


const queryClient = new QueryClient();

function RedirecionarAuditoriaAnterior() {
  const { search, hash } = useLocation();
  return <Navigate to={`/dashboard/aprovacao-cargas${search}${hash}`} replace />;
}

function PaymentRoutes() {
  return pagamentoIntegrado() ? (
    <ProtectedRoute />
  ) : (
    <Outlet />
  );
}

function ConteudoAplicacao() {
  const { pathname } = useLocation();
  if (pathname === "/checkout/hospedado" || pathname.startsWith("/checkout/hospedado/")) {
    return <Suspense fallback={<PaymentLoading />}><Routes>
      <Route path="/checkout/hospedado/*" element={<CheckoutHospedado />} />
    </Routes></Suspense>;
  }
  return (
        <InventoryProvider>
          <MarketplaceProvider>
            <TooltipProvider>
              <Toaster />
              <Sonner />
              <AtualizacoesNotificacoes />
                <Routes>
                  <Route path="/" element={<Index />} />
                  <Route path="/login" element={<Login />} />
                  <Route path="/register" element={<Register />} />
                  <Route path="/driver/deliveries" element={<DriverDeliveries />} />
                  <Route path="/delivery-signature/:orderNumber" element={<ClientDeliverySignature />} />

                  {/* Marketplace (Navbar layout) */}
                  <Route element={<Suspense fallback={<PaymentLoading />}><MarketplaceLayout /></Suspense>}>
                    <Route path="/marketplace" element={<Marketplace />} />
                    <Route path="/market-intelligence" element={<MarketIntelligence />} />
                    <Route element={<PaymentRoutes />}>
                      <Route path="/checkout/:itemId" element={<Checkout />} />
                      <Route path="/checkout/payment/:orderId" element={<CheckoutPayment />} />
                      <Route path="/checkout/pix/:orderId" element={<CheckoutPix />} />
                      <Route path="/orders/:orderId" element={<OrderDetails />} />
                      <Route path="/orders" element={<Orders />} />
                    </Route>
                  </Route>

                  <Route element={<ProtectedRoute />}>
                    <Route path="/carrier/dashboard" element={<CarrierDashboard />} />
                    {/* Dashboard (Sidebar layout) */}
                    <Route path="/dashboard" element={<DashboardLayout />}>
                      <Route index element={<Dashboard />} />
                      <Route path="inventory" element={<Inventory />} />
                      <Route path="reservations" element={<Navigate to="/dashboard/inventory?aba=reservas" replace />} />
                      <Route path="coletas" element={<Coletas />} />
                      <Route path="minha-empresa" element={<MinhaEmpresa />} />
                      <Route path="notifications" element={<Navigate to="/dashboard?notificacoes=1" replace />} />
                      <Route path="ads" element={<MyAds />} />
                      <Route path="aprovacao-cargas" element={<FreightAudit />} />
                      <Route path="freight-audit" element={<RedirecionarAuditoriaAnterior />} />
                      <Route path="mtr" element={<PaginaMTR />} />
                      <Route path="esg" element={<Suspense fallback={<PaymentLoading />}><RelatorioESG /></Suspense>} />
                      <Route path="create-ad" element={<CreateAd />} />
                    </Route>
                  </Route>

                  <Route path="*" element={<NotFound />} />
                </Routes>
            </TooltipProvider>
          </MarketplaceProvider>
        </InventoryProvider>
  );
}
const App = () => <ThemeProvider><QueryClientProvider client={queryClient}><AuthProvider>
  <BrowserRouter><ConteudoAplicacao /></BrowserRouter>
</AuthProvider></QueryClientProvider></ThemeProvider>;

export default App;
