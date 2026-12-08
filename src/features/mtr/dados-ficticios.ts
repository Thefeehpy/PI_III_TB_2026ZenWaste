import type { ContextoOperacional } from "./operacional-api";
import type { DadosAmbientais } from "./servico";

// Identificadores fictícios já reconhecidos e bloqueados pelo validador HML.
const codigos = { uniCodigo: "9001", traCodigo: "9002", tieCodigo: "9003", tiaCodigo: "9004", claCodigo: "9005" } as const;
const descricoes = { uniCodigo: "FICTÍCIO · quilograma", traCodigo: "FICTÍCIO · tratamento", tieCodigo: "FICTÍCIO · sólido", tiaCodigo: "FICTÍCIO · embalagem", claCodigo: "FICTÍCIO · classe" };
const vazio = (v: unknown) => v === null || v === undefined || String(v).trim() === "";

export function temDadosFicticios(dados: DadosAmbientais) {
  return dados.origem_codigo === "fixture_fase1a" || Object.entries(codigos).some(([campo, codigo]) => String(dados[campo]) === codigo);
}

export function preencherDadosFicticios(dados: DadosAmbientais, contexto: ContextoOperacional) {
  const preenchidos = { ...dados };
  const nomes = { ...contexto.descricoes };
  if (vazio(preenchidos.resCodigoIbama)) {
    preenchidos.resCodigoIbama = "000001";
    preenchidos.origem_codigo = "fixture_fase1a";
  }
  if (vazio(preenchidos.marQuantidade)) preenchidos.marQuantidade = "2.000";
  for (const campo of Object.keys(codigos) as (keyof typeof codigos)[]) {
    if (vazio(preenchidos[campo])) {
      preenchidos[campo] = codigos[campo];
      nomes[campo] = descricoes[campo];
    }
  }
  // Preserva CNPJ/unidades, natureza HML, fontes e comprovantes existentes.
  return { dados: preenchidos, contexto: { ...contexto, descricoes: nomes } };
}

export function removerCodigosFicticios(dados: DadosAmbientais, contexto: ContextoOperacional) {
  const limpos = { ...dados }; const nomes = { ...contexto.descricoes };
  if (limpos.origem_codigo === "fixture_fase1a") {
    if (limpos.resCodigoIbama === "000001") delete limpos.resCodigoIbama;
    delete limpos.origem_codigo;
  }
  for (const campo of Object.keys(codigos) as (keyof typeof codigos)[]) {
    if (String(limpos[campo]) === codigos[campo]) {
      delete limpos[campo];
    }
    if (nomes[campo] === descricoes[campo]) delete nomes[campo];
  }
  return { dados: limpos, contexto: { ...contexto, descricoes: nomes } };
}
