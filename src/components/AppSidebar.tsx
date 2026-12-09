import { CalendarClock, ClipboardCheck, LayoutDashboard, Megaphone, Package, PlusCircle, LogOut, Truck, Leaf, Building2 } from "lucide-react";
import { NavLink } from "@/components/NavLink";
import { useLocation, useNavigate } from "react-router-dom";
import { useNotificacoes } from "@/hooks/use-notificacoes";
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
  { title: "Estoque", url: "/dashboard/inventory", icon: Package },
  { title: "Relatórios ESG", url: "/dashboard/esg", icon: Leaf },
  { title: "Coletas", url: "/dashboard/coletas", icon: CalendarClock },
  { title: "Aprovação de cargas", url: "/dashboard/aprovacao-cargas", icon: Truck },
  { title: "MTR Inteligente", url: "/dashboard/mtr", icon: ClipboardCheck },
  { title: "Meus Anúncios", url: "/dashboard/ads", icon: Megaphone },
  { title: "Criar Anúncio", url: "/dashboard/create-ad", icon: PlusCircle },
  { title: "Minha empresa", url: "/dashboard/minha-empresa", icon: Building2 },
];

export function AppSidebar() {
  const { lista } = useNotificacoes();
  const modulos: Record<string, string> = { "/dashboard/coletas": "coletas", "/dashboard/aprovacao-cargas": "fretes", "/dashboard/mtr": "mtr" };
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
                    <NavLink to={item.url} aria-label={item.title} end className="relative hover:bg-sidebar-accent/50" activeClassName="bg-sidebar-accent text-sidebar-primary font-medium">
                      <item.icon className="mr-2 h-4 w-4" />
                      {!collapsed && <span>{item.title}</span>}
                      {(lista.data?.pendingCounts?.[modulos[item.url]] ?? 0) > 0 && (
                        <span role="status" aria-label={`${lista.data!.pendingCounts[modulos[item.url]]} ações pendentes em ${item.title}`}
                          className={`rounded-full bg-sidebar-primary px-1.5 text-[10px] font-semibold text-sidebar-primary-foreground ${collapsed ? "absolute -right-1 -top-1" : "ml-auto"}`}>
                          {lista.data!.pendingCounts[modulos[item.url]] > 99 ? "99+" : lista.data!.pendingCounts[modulos[item.url]]}
                        </span>
                      )}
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
