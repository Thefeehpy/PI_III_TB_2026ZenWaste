import { useAuth } from "@/contexts/AuthContext";
import { PainelIntelligence } from "@/features/inteligencia-mercado/PainelIntelligence";

export default function MarketIntelligence() {
  const sessao = useAuth();
  return <PainelIntelligence key={`${sessao.user?.id ?? "anonima"}:${sessao.sessionVersion}`} sessao={sessao} />;
}
