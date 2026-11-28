import { expectTypeOf, it } from "vitest";
import type { Entradas, Resposta, RespostasConsulta, Parametros } from "../contratos";
import type { ContratoId, ComandoMktId, ConsultaId } from "../catalogo";
import type { OportunidadeTransportadora, OperacaoTransporte, PropostaHistoricaRestrita } from "../dtos";

it("os 41 contratos têm parâmetros, entradas e respostas estáticas distintas", () => {
  expectTypeOf<keyof Parametros>().toEqualTypeOf<ContratoId>();
  expectTypeOf<keyof RespostasConsulta>().toEqualTypeOf<ConsultaId>();
  expectTypeOf<Exclude<keyof Entradas, "L01">>().toEqualTypeOf<ComandoMktId>();
  expectTypeOf<Resposta<"P03">["recurso"]>().toHaveProperty("versao_vigente");
  expectTypeOf<OportunidadeTransportadora>().not.toHaveProperty("frete_id");
  expectTypeOf<OportunidadeTransportadora>().not.toHaveProperty("valor_sugerido");
  expectTypeOf<PropostaHistoricaRestrita>().not.toHaveProperty("carga");
  expectTypeOf<OperacaoTransporte>().not.toHaveProperty("cte");
  expectTypeOf<OperacaoTransporte>().not.toHaveProperty("divergencias");
});

// Verificado pelo tsc, sem requisições ou valores privados em runtime.
function contratoEstatico(entrada: OportunidadeTransportadora) {
  // @ts-expect-error O DTO público não contém orçamento interno.
  void entrada.valor_sugerido;
  // @ts-expect-error O DTO público não contém identidade da vendedora.
  void entrada.empresa_vendedora;
  // @ts-expect-error P03 exige moeda string, sem float comercial.
  const proposta: Entradas["P03"] = { precondicao: "pc1", valor: 1200, prazo_dias: 2 };
  // @ts-expect-error Nenhum ID empresarial substitui o UUID da oportunidade.
  const parametros: Parametros["O02"] = { oportunidade_id: 17 };
  return [proposta, parametros];
}
void contratoEstatico;
