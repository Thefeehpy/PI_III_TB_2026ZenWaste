import { EstadoOperacoesFrete } from "./components/EstadoOperacoesFrete";
import { useEffect, useRef } from "react";
import { CargaCompra } from "./components/CargaCompra";
import { DetalhamentoCarga } from "./components/DetalhamentoCarga";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { usePainelAuditoriaIntegrada } from "./use-painel-auditoria-integrada";
import {
  apresentarMedida,
  apresentarTitulo,
} from "./apresentacao-api";
import { ProcessosAuditoriaIntegrada } from "./components/ProcessosAuditoriaIntegrada";
import type { ConfirmarCarga, RecusarCarga } from "./components/FilaAprovacaoCargas";
import {
  DialogosAuditoriaIntegrada,
} from "./components/DialogosAuditoriaIntegrada";
import type { ServicoHttpAuditoriaFretes } from "./servico-http-auditoria-fretes";

export function AuditoriaIntegrada({
  servico,
}: {
  servico?: ServicoHttpAuditoriaFretes;
}) {
  const painel = usePainelAuditoriaIntegrada(servico, true);
  const { dados } = painel;
  function acompanharFretes() {
    painel.definirTermoBusca("");
    dados.alterarConsulta({ secao: "acompanhamento", busca: undefined, situacao: undefined, transportadora_id: undefined, data_inicio: undefined, data_fim: undefined });
  }
  const confirmarCarga: ConfirmarCarga = (id, carga) => {
    void dados.executar(api => api.confirmarCarga(id, carga), undefined, "Aprovação da carga").then(resultado => { if (resultado) acompanharFretes(); });
  };
  const recusarCarga: RecusarCarga = (id, motivo) => {
    void dados.executar(api => api.recusarCarga(id, motivo), undefined, "Recusa da carga").then(resultado => { if (resultado) acompanharFretes(); });
  };
  const abrirPeloLink = painel.abrirDetalhes;
  const idDaUrl = new URLSearchParams(window.location.search).get("frete");
  const aprovacaoNaLista = dados.consulta.secao === "aguardando_aprovacao" && !idDaUrl;
  const linkAberto = useRef<{ sessao: object; id: string } | null>(null);
  useEffect(() => {
    if (!idDaUrl || !/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(idDaUrl)
      || (linkAberto.current?.id === idDaUrl && linkAberto.current.sessao === dados.sessao)) return;
    const abrir = window.setTimeout(() => { linkAberto.current = { sessao: dados.sessao, id: idDaUrl }; void abrirPeloLink(idDaUrl); }, 0);
    return () => window.clearTimeout(abrir);
  }, [idDaUrl, dados.sessao, abrirPeloLink]);
  const { atualizarDetalhe, executando } = dados;
  const idAberto = painel.detalhesAbertos ? dados.idSelecionado : null;
  useEffect(() => {
    if (!idAberto || executando) return;
    const atualizar = () => { if (document.visibilityState === "visible") void atualizarDetalhe(idAberto); };
    const intervalo = window.setInterval(atualizar, 15000);
    window.addEventListener("focus", atualizar);
    return () => { window.clearInterval(intervalo); window.removeEventListener("focus", atualizar); };
  }, [idAberto, executando, atualizarDetalhe]);
  const frete =
    dados.detalhe?.id === dados.idSelecionado ? dados.detalhe : null;
  const aprovacaoPendente = Boolean(frete?.permissoes.gerenciar && frete.contratacao_compra?.situacao === "aguardando_carga" && new Date(frete.contratacao_compra.expira_em).getTime() > Date.now());
  const estadoOperacoes = <EstadoOperacoesFrete operacao={dados.operacao} erroConsulta={dados.erro}
    pendentes={painel.intencoes.pendentes} erroProtecao={painel.intencoes.erro}
    atualizar={() => { void dados.recarregar(); if (dados.idSelecionado) void dados.abrirDetalhe(dados.idSelecionado); }} />;
  return (
    <div className="space-y-6">
      <header className="rounded-[26px] border border-emerald-300/20 bg-[linear-gradient(125deg,#0c3d30_0%,#167653_60%,#2b8a60_100%)] px-5 py-6 text-white shadow-sm sm:px-7">
        <h1 className="font-display text-2xl font-semibold tracking-tight sm:text-3xl">Aprovação de cargas</h1>
        <p className="mt-2 text-sm leading-6 text-white/80">{painel.podeCadastrar ? "Confirme a disponibilidade dos materiais para abrir a cotação de transporte." : "Acompanhe a aprovação das cargas e as etapas do transporte."}</p>
      </header>
      {dados.erro && (
        <div
          role="alert"
          className="rounded-2xl border border-destructive/30 p-4"
        >
          {dados.erro}{" "}
          <Button variant="outline" onClick={() => void dados.recarregar()}>
            Tentar novamente
          </Button>
        </div>
      )}
      {dados.erroComando && !painel.cadastroAberto && !painel.classificacaoAberta && !painel.cotacaoAberta && !painel.publicacaoAberta && !painel.detalhesAbertos && (
        <p role="alert" className="text-destructive">
          {dados.erroComando}
        </p>
      )}
      {estadoOperacoes}
      {dados.carregando && <p role="status">Atualizando cargas…</p>}
      <ProcessosAuditoriaIntegrada painel={painel} confirmarCarga={confirmarCarga} recusarCarga={recusarCarga} />
      <Dialog
        open={painel.detalhesAbertos && !aprovacaoNaLista}
        onOpenChange={painel.definirDetalhesAbertos}
      >
        <DialogContent className={`max-h-[calc(100dvh-2rem)] overflow-y-auto rounded-[26px] ${aprovacaoPendente ? "sm:max-w-2xl" : "sm:max-w-4xl"}`}>
          <DialogHeader>
            <DialogTitle>
              {frete ? apresentarTitulo(frete) : "Detalhes do frete"}
            </DialogTitle>
            <DialogDescription>
              {aprovacaoPendente ? "Ao confirmar, a cotação será aberta para todas as transportadoras ativas." : frete ? `${apresentarMedida(frete.quantidade, frete.unidade)} de ${frete.material} · ${frete.cliente}` : "Situação, documentos e histórico do transporte."}
            </DialogDescription>
          </DialogHeader>
          {dados.carregandoDetalhe && <p role="status">Carregando detalhes…</p>}
          {dados.erroDetalhe && (
            <p role="alert">
              {dados.erroDetalhe}{" "}
              <Button
                variant="outline"
                onClick={() => void dados.abrirDetalhe(dados.idSelecionado)}
              >
                Tentar novamente
              </Button>
            </p>
          )}
          {frete && !dados.carregandoDetalhe && (
            <>
              {estadoOperacoes}
              {dados.erroComando && !painel.classificacaoAberta && !painel.cotacaoAberta && !painel.publicacaoAberta && !painel.operacoes.retirada.aberto && !painel.documentoAberto && !painel.tratativaAberta && !painel.entregaAberta && !painel.resolucaoAberta && !painel.cancelamentoAberto && <p role="alert" className="text-sm text-destructive">{dados.erroComando}</p>}
              {aprovacaoPendente ? <CargaCompra key={frete.id} frete={frete} busy={dados.executando} salvar={carga => confirmarCarga(frete.id, carga)} recusar={motivo => recusarCarga(frete.id, motivo)} /> : <DetalhamentoCarga key={frete.id} frete={frete} painel={painel} />}
            </>
          )}
        </DialogContent>
      </Dialog>
      <DialogosAuditoriaIntegrada painel={painel} />
    </div>
  );
}
