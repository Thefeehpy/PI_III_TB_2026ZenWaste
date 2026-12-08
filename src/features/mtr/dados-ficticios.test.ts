import { expect, it } from "vitest";
import { preencherDadosFicticios, removerCodigosFicticios } from "./dados-ficticios";

it("preserva dados verificados e não fabrica comprovantes ou autorização", () => {
  const dados = { gerador_cnpj: "00000000000001", gerador_unidade: "12345", resCodigoIbama: "010101", origem_codigo: "referencia_operador_homologacao", uniCodigo: "3", marQuantidade: "0.500" };
  const contexto = { dados_simulados: false, descricoes: { uniCodigo: "Unidade conferida" }, fonte_catalogo: "Fonte registrada", evidencia_participantes: "a".repeat(64), evidencia_classificacao: "", licencas_ficticias_homologacao: false };
  const preenchido = preencherDadosFicticios(dados, contexto);
  expect(preenchido.dados).toMatchObject(dados);
  expect(preenchido.contexto).toMatchObject(contexto);
  expect(dados).not.toHaveProperty("claCodigo");
  expect(contexto.descricoes).not.toHaveProperty("claCodigo");
  const limpos = removerCodigosFicticios(preenchido.dados, preenchido.contexto);
  expect(limpos.dados).toEqual(dados);
  expect(limpos.contexto).toEqual(contexto);
});
