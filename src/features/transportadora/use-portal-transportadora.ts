import { useMemo, useRef, useState, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { obterTokenAutenticacao, ErroApi } from "@/services/cliente-http";
import { criarServicoHttpAuditoriaFretes } from "@/features/auditoria-fretes/servico-http-auditoria-fretes";
import { mensagemErroFrete } from "@/features/auditoria-fretes/validacoes";
import type { ConsultaPortalDTO, FretePortalDTO } from "@/features/auditoria-fretes/tipos-api";
import type { CotacaoTransportadora, FreteTransportadora } from "./modelo";

export function adaptarFrete(frete: FretePortalDTO, empresaId?: string): FreteTransportadora {
  return {
    id: frete.id, numero: frete.numero_pedido, solicitante: frete.contratacao_compra?.contratante ?? frete.empresa_vendedora.razao_social,
    compraComFrete: Boolean(frete.contratacao_compra), entregaInformada: frete.contratacao_compra?.entrega_informada,
    cotacaoDetalhada: frete.cotacao_propria,
    valorSugeridoCentavos: frete.contratacao_compra?.valor_sugerido == null ? null : Math.round(Number(frete.contratacao_compra.valor_sugerido) * 100),
    negociacaoAberta: frete.contratacao_compra?.situacao === "cotando" && frete.situacao === "em_cotacao",
    mtrDisponivel: frete.contratacao_compra?.mtr.documentAvailable, condicoesCarga: frete.contratacao_compra?.condicoes_carga,
    origem: frete.origem, destino: frete.destino, material: frete.material,
    pesoKg: frete.peso_toneladas === null
      ? frete.unidade.trim().toLowerCase() === "kg" ? Number(frete.quantidade) : frete.unidade.trim().toLowerCase() === "t" ? Number(frete.quantidade) * 1000 : null
      : Number(frete.peso_toneladas) * 1000,
    cubagemM3: frete.cubagem_m3 === null ? null : Number(frete.cubagem_m3), volumes: frete.quantidade_volumes,
    entregaPrevista: frete.previsao_entrega, situacaoCotacao: frete.situacao_cotacao,
    podeEnviar: frete.pode_enviar_cotacao,
    atribuida: String(frete.transportadora?.id) === empresaId,
    retiradaRegistrada: frete.retirada_registrada,
    recebimentoConfirmado: frete.recebimento_confirmado,
    valorContratadoCentavos: frete.valor_referencia === null ? null : Math.round(Number(frete.valor_referencia) * 100),
    situacao: frete.situacao === "cancelado" ? "cancelado" : frete.recebimento_confirmado ? "recebido" : frete.retirada_registrada ? "retirada_registrada" : "aguardando_coleta",
    auditoria: frete.divergencia_aberta ? "divergencia" : frete.situacao === "concluido" ? "concluida" : "sem_pendencias",
  };
}

export function usePortalTransportadora(consulta: ConsultaPortalDTO) {
  const { user, sessionVersion, retrySession } = useAuth();
  const token = obterTokenAutenticacao();
  const empresaId = user?.id;
  const servico = useMemo(() => criarServicoHttpAuditoriaFretes(token, empresaId ? { empresaId } : undefined), [token, empresaId]);
  const ativa = useRef(true);
  const bloqueado = useRef(false);
  const [enviando, definirEnviando] = useState(false);
  const [erroEnvio, definirErroEnvio] = useState<string | null>(null);
  useEffect(() => { ativa.current = true; return () => { ativa.current = false; }; }, []);
  const query = useQuery({
    queryKey: ["portal-transportadora", user?.id, sessionVersion, consulta],
    queryFn: async ({ signal }) => {
      try { return await servico.listarPortalTransportadora(consulta, signal); }
      catch (erro) { if (erro instanceof ErroApi && erro.status === 401 && !signal.aborted) void retrySession(); throw erro; }
    },
    enabled: Boolean(user?.roles.includes("transportadora")), retry: false,
    refetchInterval: enviando ? false : 15000, refetchOnWindowFocus: true,
    gcTime: 0,
  });
  const fretes = (query.data?.resultados ?? []).map(frete => adaptarFrete(frete, empresaId));
  const cotacoes: CotacaoTransportadora[] = (query.data?.resultados ?? []).flatMap(frete => frete.cotacao_propria ? [{
    freteId: frete.id, valorCentavos: Math.round(Number(frete.cotacao_propria.valor) * 100),
    prazoDias: frete.cotacao_propria.prazo_dias, observacoes: frete.cotacao_propria.observacao,
  }] : []);
  async function enviar(cotacao: CotacaoTransportadora) {
    if (bloqueado.current) return false;
    bloqueado.current = true; definirEnviando(true); definirErroEnvio(null);
    try {
      const resposta = await servico.enviarCotacao(cotacao.freteId, {
        valor: (cotacao.valorCentavos / 100).toFixed(2), prazo_dias: cotacao.prazoDias, observacao: cotacao.observacoes,
      });
      if (!ativa.current || obterTokenAutenticacao() !== token) return false;
      if (!resposta.cotacoes.some(c => String(c.transportadora.id) === user?.id)) throw new Error("Não foi possível confirmar sua proposta. Atualize os fretes antes de reenviar.");
      return true;
    } catch (erro) {
      if (ativa.current && obterTokenAutenticacao() === token) {
        definirErroEnvio(mensagemErroFrete(erro));
        if (erro instanceof ErroApi && erro.status === 401) void retrySession();
      }
      return false;
    } finally { bloqueado.current = false; if (ativa.current) definirEnviando(false); }
  }
  async function informarEntrega(id: string) {
    if (bloqueado.current) return;
    bloqueado.current = true; definirEnviando(true); definirErroEnvio(null);
    try {
      await servico.informarEntrega(id);
      if (ativa.current && obterTokenAutenticacao() === token) await query.refetch();
    } catch (erro) {
      if (ativa.current && obterTokenAutenticacao() === token) definirErroEnvio(mensagemErroFrete(erro));
    } finally { bloqueado.current = false; if (ativa.current) definirEnviando(false); }
  }
  return { query, fretes, cotacoes, enviar, informarEntrega, enviando, erroEnvio, limparErro: () => definirErroEnvio(null) };
}
