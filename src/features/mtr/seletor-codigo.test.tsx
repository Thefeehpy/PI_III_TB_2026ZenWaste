import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { SeletorCodigoSIGOR } from "./SeletorCodigoSIGOR";
import * as http from "@/services/cliente-http";
afterEach(()=>{cleanup();vi.restoreAllMocks();});
it('seleciona codigo e descricao juntos sem enviar manifesto',async()=>{
  const req=vi.spyOn(http,'requisitar').mockResolvedValue({ambiente:'HOMOLOGACAO',fonte:'API SIGOR',itens:[{codigo:2,descricao:'Quilograma'}]});
  const selecionar=vi.fn();
  render(<SeletorCodigoSIGOR idManifesto="r1" unidade="123" operacao="unidades-medida" nome="Unidade" valor="" descricao="" selecionar={selecionar} manual={null}/>);
  await screen.findByRole('option',{name:'2 — Quilograma'});
  fireEvent.change(screen.getByLabelText('Unidade'),{target:{value:'2'}});
  expect(selecionar).toHaveBeenCalledWith({codigo:2,descricao:'Quilograma'},'API SIGOR');
  expect(req).toHaveBeenCalledTimes(1);
});
it('classe aguarda residuo e usa seu codigo na consulta',async()=>{
  const req=vi.spyOn(http,'requisitar').mockResolvedValue({ambiente:'HOMOLOGACAO',fonte:'API',itens:[]});
  const props={idManifesto:'r1',unidade:'123',operacao:'classes-por-residuo',nome:'Classe',valor:'',descricao:'',selecionar:vi.fn(),manual:null};
  const view=render(<SeletorCodigoSIGOR {...props}/>);
  expect(req).not.toHaveBeenCalled();
  view.rerender(<SeletorCodigoSIGOR {...props} parametro="170402"/>);
  await screen.findByRole('combobox');
  expect(req).toHaveBeenCalledWith('/mtr/sigor/rascunhos/r1/catalogos/classes-por-residuo/?parametro=170402',expect.anything());
});
it('falha de catalogo preserva acesso manual',async()=>{
  vi.spyOn(http,'requisitar').mockRejectedValue(new Error('SIGOR indisponivel'));
  render(<SeletorCodigoSIGOR idManifesto="r1" unidade="123" operacao="tratamentos" nome="Tratamento" valor="43" descricao="Reciclagem" selecionar={vi.fn()} manual={<input aria-label="Codigo manual"/>}/>);
  expect(await screen.findByRole('alert')).toHaveTextContent('SIGOR indisponivel');
  expect(screen.getByRole('combobox')).toBeDisabled();
  expect(screen.getByText('Conferir código e fonte')).toBeInTheDocument();
});
