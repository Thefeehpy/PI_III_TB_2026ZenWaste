import { ShoppingBag, TrendingUp } from "lucide-react";
import { Link, Outlet } from "react-router-dom";

import { AppSidebar } from "@/components/AppSidebar";
import { ThemeToggle } from "@/components/theme-toggle";
import { BotaoNotificacoes } from "@/components/BotaoNotificacoes";
import { Button } from "@/components/ui/button";
import { SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar";

export function DashboardLayout() {
  return (
    <SidebarProvider>
      <div className="flex min-h-screen w-full bg-background">
        <AppSidebar />
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex min-h-14 flex-wrap items-center gap-x-2 gap-y-1 border-b border-border bg-card px-4 py-1.5 sm:px-6 lg:gap-x-3">
            <SidebarTrigger className="shrink-0" />
            <h1 className="text-sm font-medium text-muted-foreground">Painel de Gestão</h1>
            <nav
              aria-label="Ambiente externo"
              className="order-last flex w-full flex-wrap items-center gap-x-1 lg:order-none lg:w-auto lg:border-l lg:pl-3"
            >
              <Button asChild variant="ghost" className="h-11 px-2.5">
                <Link to="/marketplace"><ShoppingBag aria-hidden="true" />Marketplace</Link>
              </Button>
              <Button asChild variant="ghost" className="h-11 px-2.5">
                <Link to="/market-intelligence"><TrendingUp aria-hidden="true" />ZenWaste Intelligence</Link>
              </Button>
            </nav>
            <div className="ml-auto flex shrink-0 items-center gap-2">
              <BotaoNotificacoes />
              <ThemeToggle />
            </div>
          </header>
          <main className="flex-1 overflow-auto p-4 sm:p-6">
            <Outlet />
          </main>
        </div>
      </div>
    </SidebarProvider>
  );
}
