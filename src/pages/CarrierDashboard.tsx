import { PortalTransportadora } from "@/features/transportadora/PortalTransportadora";
import { useAuth } from "@/contexts/AuthContext";
import { Link } from "react-router-dom";

export default function CarrierDashboard() {
  const { user, sessionVersion, logout } = useAuth();
  if (!user?.roles.includes("transportadora")) return <main className="p-6 space-y-4"><h1>Acesso da transportadora</h1><p>Esta conta não tem o perfil de transportadora.</p><Link to="/dashboard">Voltar ao painel</Link><button className="ml-4" onClick={logout}>Entrar com outra conta</button></main>;
  return <PortalTransportadora key={`${user.id}:${sessionVersion}`} />;
}
