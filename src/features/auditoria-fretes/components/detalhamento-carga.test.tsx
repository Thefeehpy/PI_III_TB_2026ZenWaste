import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { freteSintetico } from "@/test/fixtures/fretes";
import { acoesFrete } from "../permissoes-interface";
import type { FreteDetalheDTO } from "../tipos-api";
import type { usePainelAuditoriaIntegrada } from "../use-painel-auditoria-integrada";
import { DetalhamentoCarga } from "./DetalhamentoCarga";

function abrir(frete = freteSintetico({ situacao: "aguardando_entrega", permissoes: { gerenciar: true, confirmar_entrega: true, registrar_retirada: false }, valor_referencia: "450.00", transportadora: { id: 3, razao_social: "Rota Verde" }, previsao_entrega: "2026-12-10" })) {
  const painel = {
    acoes: acoesFrete(frete), dados: { executando: false, carregandoDetalhe: false, erroComando: null, atualizarDetalhe: vi.fn(), abrirDetalhe: vi.fn(), consultarTransportadoras: vi.fn(), informarErroComando: vi.fn() },
    definirEntregaAberta: vi.fn(), definirDetalhesAbertos: vi.fn(), definirCotacaoAberta: vi.fn(), definirClassificacaoAberta: vi.fn(), definirDocumentoAberto: vi.fn(), definirResolucaoAberta: vi.fn(), definirTratativaAberta: vi.fn(), definirCancelamentoAberto: vi.fn(), abrirPublicacaoTransporte: vi.fn(), aprovarCotacao: vi.fn(), operacoes: { abrirRetirada: vi.fn() },
  } as unknown as ReturnType<typeof usePainelAuditoriaIntegrada>;
  render(<MemoryRouter><Dialog open><DialogContent><DialogTitle>Carga de teste</DialogTitle><DialogDescription>Dados ilustrativos</DialogDescription><DetalhamentoCarga frete={frete} painel={painel} /></DialogContent></Dialog></MemoryRouter>);
  return painel;
}

it("mostra três abas e mantém dados técnicos e financeiro recolhidos no resumo", () => {
  const painel = abrir();
  expect(screen.getAllByRole("tab").map(el => el.textContent)).toEqual(["Resumo", "Documentos", "Histórico"]);
  expect(screen.getByText("Rota Verde")).toBeVisible();
  expect(screen.getByText("Referência de frete")).toBeVisible();
  expect(screen.queryByText("Frete aprovado")).not.toBeInTheDocument();
  expect(screen.getByText("Cubagem")).not.toBeVisible();
  expect(screen.getByText("Conferência financeira")).not.toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Confirmar recebimento comercial" }));
  expect(painel.definirEntregaAberta).toHaveBeenCalledWith(true);
});

it("revela a divergência sem condicionar o recebimento à resolução financeira", () => {
  abrir(freteSintetico({ situacao: "com_divergencia", divergencia_aberta: true, permissoes: { gerenciar: true, confirmar_entrega: true, registrar_retirada: false } }));
  expect(screen.getByRole("button", { name: "Confirmar recebimento comercial" })).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Ver divergência financeira" }));
  expect(screen.getByText("Conferência financeira")).toBeVisible();
  expect(screen.getByRole("button", { name: "Aceitar diferença com justificativa" })).toBeVisible();
});

it("permite consultar propostas sem criar uma quarta aba", () => {
  abrir(freteSintetico({ situacao: "em_cotacao" }));
  expect(screen.queryByRole("tab", { name: "Cotações" })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Consultar propostas" }));
  expect(screen.getByRole("region", { name: "Propostas de transporte" })).toBeVisible();
});

it("preserva o rascunho ambiental ao alternar abas, sem enviar operação", async () => {
  const frete: FreteDetalheDTO = freteSintetico({ recebimento_confirmado: true, entrega: { nome_recebedor: "Recebedora", confirmado_em: "2026-12-07T12:00:00Z", tipo_recebimento: "completo", ressalva: "", assinatura_registrada: true }, contratacao_compra: { situacao: "contratado", expira_em: "2099-01-01", condicoes_carga: "", contratante: "Compradora", entrega_informada: true, mtr: { number: "MOCK-TESTE", status: "confirmado", receiptStatus: "pendente", documentAvailable: false } } });
  abrir(frete);
  await act(async () => fireEvent.mouseDown(screen.getByRole("tab", { name: "Documentos" }), { button: 0, ctrlKey: false }));
  fireEvent.click(screen.getByText("Recebimento ambiental do MTR"));
  fireEvent.change(screen.getByLabelText("Usuário pessoal da destinadora"), { target: { value: "operadora-de-teste" } });
  await act(async () => fireEvent.mouseDown(screen.getByRole("tab", { name: "Histórico" }), { button: 0, ctrlKey: false }));
  expect(screen.getByLabelText("Usuário pessoal da destinadora")).not.toBeVisible();
  await act(async () => fireEvent.mouseDown(screen.getByRole("tab", { name: "Documentos" }), { button: 0, ctrlKey: false }));
  expect(screen.getByLabelText("Usuário pessoal da destinadora")).toHaveValue("operadora-de-teste");
});
