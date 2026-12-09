import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { FichaResiduo } from "./FichaResiduo";
import { aplicarFicha, type FichaAmbiental } from "./ficha-residuo";
import { FilaMTR } from "./FilaMTR";
import { operacionalMTR as api, type ContextoOperacional, type ManifestoOperacional } from "./operacional-api";
import * as http from "@/services/cliente-http";

const contexto: ContextoOperacional = { dados_simulados:false, descricoes:{uniCodigo:'kg'}, fonte_catalogo:'', evidencia_classificacao:'', evidencia_participantes:'participantes-desta-operacao', licencas_ficticias_homologacao:false };
const ficha: FichaAmbiental = { id:1, nome:'Madeira da origem confirmada', dados:{resCodigoIbama:'CODIGO-TESTE', origem_codigo:'REFERENCIA-TESTE',uniCodigo:'CODIGO-UNIDADE-TESTE'}, descricoes:{uniCodigo:'Quilograma'}, fonte_catalogo:'Fonte declarada do teste', evidencia_classificacao:'b'.repeat(64) };
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it('preenche codigos preservando participantes e quantidade na mesma unidade', () => {
  const v = aplicarFicha(ficha, {gerador_cnpj:'GERADOR',transportador_unidade:'22',marQuantidade:'876'}, contexto, 'kg');
  expect(v.dados).toMatchObject({gerador_cnpj:'GERADOR',transportador_unidade:'22',marQuantidade:'876',resCodigoIbama:'CODIGO-TESTE'});
  expect(v.contexto.evidencia_participantes).toBe(contexto.evidencia_participantes);
  expect(v.contexto.evidencia_classificacao).toBe(ficha.evidencia_classificacao);
});
it('nao mantem quantidade se ficha troca kg por toneladas ou unidade anterior e desconhecida', () => {
  expect(aplicarFicha({...ficha,descricoes:{uniCodigo:'Tonelada'}}, {marQuantidade:'876'},contexto,'kg').dados.marQuantidade).toBe('');
  expect(aplicarFicha(ficha,{marQuantidade:'876'},contexto).dados.marQuantidade).toBe('');
});
it('selecionar ficha preenche formulario sem salvar, revisar ou enviar automaticamente', async () => {
  const req = vi.spyOn(http,'requisitar').mockResolvedValue({resultados:[ficha]});
  const aplicar = vi.fn();
  render(<FichaResiduo manifesto={{id:'r',versao:1,empresa:{id:1},unidade_negociada:'kg'} as ManifestoOperacional} dados={{marQuantidade:'876'}} contexto={contexto} bloqueado={false} aplicar={aplicar} />);
  await screen.findByRole('option',{name:/Madeira da origem confirmada/});
  fireEvent.change(screen.getByLabelText('Tipo de resíduo · ficha da empresa'),{target:{value:'1'}});
  expect(aplicar).toHaveBeenCalledWith(expect.objectContaining({dados:expect.objectContaining({marQuantidade:'876'})}));
  expect(req).toHaveBeenCalledTimes(1);
});
it('retirada paga tem acao propria que preserva o pedido', async () => {
  vi.spyOn(api,'painel').mockResolvedValue({resultados:[{id:'pedido',pedido_id:'pedido',retirada_propria:true,rascunho_id:null,frete_id:null,versao:null,referencia:'ZW-TESTE',material:'Madeira',quantidade:'876',unidade:'kg',compradora:'Compradora',transportadora:null,situacao:'aguardando_emissao',processamento:'PEDIDO_PAGO',simulado:false,emissao_oficial:false,pode_excluir:false,atualizado_em:'2026-12-09T10:00:00Z'}],contagens:{aguardando_pagamento:0,aguardando_emissao:1,rascunhos:0,historico:0},paginacao:{pagina:1,total_paginas:1,tamanho_pagina:20,total:1}});
  const preparar = vi.fn();
  render(<MemoryRouter><FilaMTR reload={0} bloqueado={false} abrir={vi.fn()} excluir={vi.fn()} prepararRetirada={preparar} /></MemoryRouter>);
  fireEvent.click(await screen.findByRole('button',{name:'Preparar MTR da retirada'}));
  expect(preparar).toHaveBeenCalledWith('pedido');
  expect(screen.getByText('Retirada pela compradora')).toBeVisible();
});
