import { expect, it } from "vitest";
import { freteSintetico } from "@/test/fixtures/fretes";
import { etapaDetalhamento } from "./etapa-detalhamento";

it("oferece recebimento apenas com permissão do servidor, sem exigir retirada prévia", () => {
  const frete = freteSintetico({ situacao: "aguardando_entrega", permissoes: { gerenciar: false, confirmar_entrega: true, registrar_retirada: false } });
  expect(etapaDetalhamento(frete).acao).toBe("recebimento");
  expect(etapaDetalhamento({ ...frete, permissoes: { ...frete.permissoes, confirmar_entrega: false } }).acao).toBeNull();
});

it("não oferece novas operações para processo cancelado ou recebido", () => {
  const frete = freteSintetico({ permissoes: { gerenciar: true, confirmar_entrega: true, registrar_retirada: true } });
  expect(etapaDetalhamento({ ...frete, situacao: "cancelado" }).acao).toBeNull();
  expect(etapaDetalhamento({ ...frete, recebimento_confirmado: true })).toMatchObject({ rotulo: "Recebimento confirmado", acao: null });
});

it("direciona proposta e pagamento somente ao participante autorizado", () => {
  const frete = freteSintetico({ pedido_id: "pedido-1", situacao: "aguardando_conferencia", contratacao_compra: { situacao: "aguardando_pagamento", expira_em: "2099-01-01", condicoes_carga: "", contratante: "Compradora", entrega_informada: false, mtr: { status: "pendente", number: null, documentAvailable: false } } });
  expect(etapaDetalhamento(frete)).toMatchObject({ rotulo: "Aguardando pagamento", acao: null });
  expect(etapaDetalhamento({ ...frete, permissoes: { ...frete.permissoes, contratar: true } }).acao).toBe("pedido");
  expect(etapaDetalhamento({ ...frete, contratacao_compra: { ...frete.contratacao_compra!, situacao: "cotando" } }).acao).toBe("cotacoes");
  expect(etapaDetalhamento({ ...frete, contratacao_compra: { ...frete.contratacao_compra!, situacao: "aguardando_carga", expira_em: "2000-01-01" } })).toMatchObject({ rotulo: "Prazo encerrado", acao: null });
});
