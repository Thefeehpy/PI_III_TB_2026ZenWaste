import { Link } from "react-router-dom";
import type { ManifestoOperacional } from "./operacional-api";

function recebimento(r: ManifestoOperacional) {
  const resultado = r.frete_id
    ? [...r.eventos].reverse().find(e => e.acao === "recebimento_homologacao")
    : r.despacho?.historico.slice().reverse().find(e => e.acao === "API14_ENSAIO_RESULTADO");
  if (resultado?.detalhes?.estado === "recebido") return "recebido";
  const tentativa = r.despacho?.historico.some(e => e.acao === "API14_ENSAIO_TENTATIVA");
  return resultado || tentativa ? "indeterminado" : "pendente";
}

export function estadoRecebimentoMTR(r: ManifestoOperacional) {
  const estado = recebimento(r);
  if (estado === "recebido") return "Recebimento ambiental confirmado em homologação.";
  if (estado === "indeterminado") return "Recebimento ambiental inconclusivo. Consulte a situação antes de qualquer intervenção.";
  return "Recebimento ambiental pendente.";
}

export function descricaoEventoMTR(evento: string) {
  const rotulos: Record<string, string> = {
    rascunho_criado: "Rascunho criado",
    rascunho_alterado: "Dados atualizados",
    revisao_aprovada: "Revisão aprovada",
    revisao_reaberta_para_regularizacao: "Revisão reaberta para regularizar quantidade",
    intencao_preparada: "Emissão preparada",
    RESULTADO_REGISTRADO: "Resultado de emissão registrado",
    API11_PDF_ENSAIO_VALIDADO: "PDF disponibilizado",
    API20_ENSAIO_CONFERIDO: "Consulta ao SIGOR conferida",
    API20_ENSAIO_INCONCLUSIVO: "Consulta ao SIGOR inconclusiva",
    API20_CONFERENCIA_COMERCIAL: "Conferência comercial no SIGOR registrada",
    API14_ENSAIO_TENTATIVA: "Recebimento ambiental iniciado",
    API14_ENSAIO_RESULTADO: "Resultado de recebimento registrado",
    recebimento_homologacao: "Resultado de recebimento registrado",
    pdf_homologacao_recuperado: "PDF disponibilizado",
  };
  return rotulos[evento] ?? "Etapa registrada";
}

export function CicloManifestoMTR({ manifesto: r }: { manifesto: ManifestoOperacional }) {
  const emissao = r.despacho?.emissao_oficial ? "Confirmada" :
    r.despacho?.estado === "INDETERMINADA" ? "Inconclusiva" :
    r.despacho?.estado === "REJEITADA" ? "Rejeitada" :
    r.despacho?.simulado && r.despacho.estado === "CONFIRMADA" ? "Simulação concluída" : "Pendente";
  const baixa = recebimento(r);
  const etapas = [
    ["Rascunho", r.revisao ? "Dados registrados" : "Em preenchimento"],
    ["Revisão", r.revisao ? "Aprovada" : "Pendente"],
    ["Emissão", emissao],
    ["Documento", r.documento.disponivel ? "PDF disponível" : "PDF pendente"],
    ["Transporte", r.frete_id ? "Acompanhe no frete" : "Ensaio independente"],
    ["Recebimento", baixa === "recebido" ? "Confirmado" : baixa === "indeterminado" ? "Inconclusivo" : "Pendente"],
  ];
  return <section aria-label="Ciclo do manifesto" className="space-y-3 rounded-xl border p-4">
    <ol className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3 lg:grid-cols-6">
      {etapas.map(([etapa, estado]) => <li key={etapa} className="min-w-0 rounded-lg bg-muted/60 p-2">
        <p className="font-medium">{etapa}</p>
        <p className="break-words text-muted-foreground">{estado}</p>
      </li>)}
    </ol>
    {r.frete_id && <Link className="text-sm font-medium text-primary underline" to={`/dashboard/freight-audit?frete=${r.frete_id}`}>Acompanhar entrega e recebimento do frete</Link>}
    <p className="text-sm text-muted-foreground">O recebimento ambiental registra a chegada do resíduo. A destinação final depende de comprovação própria.</p>
  </section>;
}
