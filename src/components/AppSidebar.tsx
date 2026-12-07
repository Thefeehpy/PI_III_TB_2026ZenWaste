import { Bell, ClipboardCheck, LayoutDashboard, Megaphone, Package, PlusCircle, TrendingUp, ShoppingBag, LogOut, Truck, Leaf } from "lucide-react";
import { NavLink } from "@/components/NavLink";
import { useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "@/contexts/AuthContext";
import logo from "@/assets/logo-zenwaste.png";
import logoIcon from "@/assets/icone-logo.png";
import { rotaPermitida } from "@/lib/rotas-autenticacao";
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarFooter,
  useSidebar,
} from "@/components/ui/sidebar";

const dashboardItems = [
  { title: "Visão Geral", url: "/dashboard", icon: LayoutDashboard },
  { title: "Notificações", url: "/dashboard/notifications", icon: Bell },
  { title: "Estoque", url: "/dashboard/inventory", icon: Package },
  { title: "Relatórios ESG", url: "/dashboard/esg", icon: Leaf },
  { title: "Reservas", url: "/dashboard/reservations", icon: ClipboardCheck },
  { title: "Auditoria de Fretes", url: "/dashboard/freight-audit", icon: Truck },
  { title: "MTR Inteligente", url: "/dashboard/mtr", icon: ClipboardCheck },
  { title: "Meus Anúncios", url: "/dashboard/ads", icon: Megaphone },
  { title: "Criar Anúncio", url: "/dashboard/create-ad", icon: PlusCircle },
];

const externalItems = [
  { title: "Marketplace", url: "/marketplace", icon: ShoppingBag },
  { title: "Bolsa de Valores", url: "/market-intelligence", icon: TrendingUp },
];

export function AppSidebar() {
  const { state } = useSidebar();
  const collapsed = state === "collapsed";
  const location = useLocation();
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const isActive = (path: string) => location.pathname === path;

  return (
    <Sidebar collapsible="icon">
      <SidebarContent>
        <div className={`p-4 ${collapsed ? "flex justify-center" : "flex flex-col items-center gap-4 text-center"}`}>
          <img
            src={collapsed ? logoIcon : logo}
            alt="ZenWaste"
            className={collapsed ? "h-10 w-10 shrink-0 object-contain" : "h-auto w-full max-w-[9.5rem] shrink-0"}
          />
          {!collapsed && user && (
            <div className="w-full rounded-2xl border border-sidebar-border/60 bg-sidebar-accent/35 px-4 py-3 shadow-sm">
              <p className="text-[0.65rem] font-medium uppercase tracking-[0.22em] text-sidebar-foreground/45">
                Empresa ativa
              </p>
              <p className="mt-2 break-words text-sm font-semibold leading-5 text-sidebar-foreground">
                {user.razaoSocial}
              </p>
            </div>
          )}
        </div>

        <SidebarGroup>
          <SidebarGroupLabel>Gestão Interna</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {[...dashboardItems, ...(user?.roles.includes("transportadora") ? [{ title: "Portal da Transportadora", url: "/carrier/dashboard", icon: Truck }] : [])].filter(item => rotaPermitida(user, item.url)).map((item) => (
                <SidebarMenuItem key={item.title}>
                  <SidebarMenuButton asChild isActive={isActive(item.url)}>
                    <NavLink to={item.url} end className="hover:bg-sidebar-accent/50" activeClassName="bg-sidebar-accent text-sidebar-primary font-medium">
                      <item.icon className="mr-2 h-4 w-4" />
                      {!collapsed && <span>{item.title}</span>}
                    </NavLink>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>

        <SidebarGroup>
          <SidebarGroupLabel>Ambiente Externo</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {externalItems.map((item) => (
                <SidebarMenuItem key={item.title}>
                  <SidebarMenuButton asChild isActive={isActive(item.url)}>
                    <NavLink to={item.url} end className="hover:bg-sidebar-accent/50" activeClassName="bg-sidebar-accent text-sidebar-primary font-medium">
                      <item.icon className="mr-2 h-4 w-4" />
                      {!collapsed && <span>{item.title}</span>}
                    </NavLink>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>

      <SidebarFooter className="p-4">
        <SidebarMenuButton
          onClick={() => {
            logout();
            navigate("/marketplace");
          }}
          className="w-full justify-start text-sidebar-foreground/70 hover:text-sidebar-foreground"
        >
          <LogOut className="mr-2 h-4 w-4" />
          {!collapsed && <span>Sair</span>}
        </SidebarMenuButton>
      </SidebarFooter>
    </Sidebar>
  );
}
