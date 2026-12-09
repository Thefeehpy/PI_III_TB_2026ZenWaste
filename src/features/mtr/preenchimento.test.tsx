import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { ComplementoComercialMTR } from "./ComplementoComercialMTR";
import { SeletorCatalogoSIGOR } from "./SeletorCatalogoSIGOR";
import { lerManifestoOperacional, operacionalMTR, type CatalogoLocal, type ManifestoOperacional } from "./operacional-api";
import { PainelMTROperacional } from "./PainelMTROperacional";
import * as http from "@/services/cliente-http";

// Fixtures de contrato: nao comprovam habilitacao, catalogo real ou transacao.
const manifesto:ManifestoOperacional = {
  id:"rascunho-ficticio", tipo:"HOMOLOGACAO_PEDIDO", ambiente:"HOMOLOGACAO", frete_id:"frete-ficticio",
  empresa:{id:1,cnpj:"00000000000001",razao_social:"Geradora FICTICIA"}, versao:1,estado:"RASCUNHO",
  criado_em:"2026-12-06T12:00:00Z",dados:{gerador_cnpj:"00000000000001",transportador_cnpj:"00000000000003",marQuantidade:"2.000"},
  contexto:{dados_simulados:false,descricoes:{},fonte_catalogo:"",evidencia_participantes:"",evidencia_classificacao:"",licencas_ficticias_homologacao:false},
  revisao:null,despacho:null,eventos:[],documento:{disponivel:false,motivo:"Ainda não emitido."},emissao_real_habilitada:false,
  preenchimento:{
    campos_comerciais:[
      {campo:"empresa_compradora",valor:"Compradora FICTICIA",fonte:"Empresa.razao_social",identificador_origem:"2"},
      {campo:"cnpj_compradora",valor:"00000000000002",fonte:"Empresa.cnpj",identificador_origem:"2"},
      {campo:"quantidade_remessa",valor:"2.000",fonte:"Frete.quantidade",identificador_origem:"frete-ficticio"},
    ],
    dados_sugeridos:{gerador_cnpj:"00000000000001",transportador_cnpj:"00000000000003",marQuantidade:"2.000",gerador_unidade:"99001"},
    vinculos_selecionados:{GERADOR:"v1"},vinculos_disponiveis:[
      {id:"v1",papel:"GERADOR",cpf_cnpj:"00000000000001",unidade:99001,simulado:false},
    ],pendencias:{},campos_protegidos:["gerador_cnpj","transportador_cnpj"],quantidade_origem:"Frete.quantidade",
    quantidade_expedida_confirmada:false,habilitacao_ambiental_inferida:false,divergencia_quantidade:false,
  },
};
const catalogo=(codigo=3,descricao="Unidade de teste"):CatalogoLocal=>({
  itens:[{codigo,descricao}],capturas:{"unidades-medida":"captura-ficticia"},
  paginacao:{pagina:1,total:1,total_paginas:1},
  fonte:{origem:"RESPOSTA_API",criada_em:"2026-12-06T12:00:00Z",resumo:"a".repeat(64)},
  pendencia:"",classificacao_aprovada:false,
});
afterEach(()=>{cleanup();vi.restoreAllMocks();sessionStorage.clear();window.history.replaceState({},"","/");});

describe("preenchimento comercial com backend como fonte",()=>{
  it("exibe CNPJ da compradora e origem como consulta, sem editar ou inferir destinadora",()=>{
    render(<ComplementoComercialMTR manifesto={manifesto} dados={manifesto.dados} contexto={manifesto.contexto} alterar={vi.fn()}/>);
    expect(screen.getByText("00000000000002")).toBeInTheDocument();
    expect(screen.getByText("Fonte: Empresa.cnpj")).toBeInTheDocument();
    expect(screen.queryByRole("textbox",{name:/CNPJ/})).not.toBeInTheDocument();
    expect(screen.getByRole("combobox",{name:/Unidade destinadora/})).toHaveValue("");
    expect(screen.getAllByText(/Não será inventada uma unidade SIGOR/)).toHaveLength(2);
  });
  it("carrega sugestoes do servidor na jornada normal e envia somente na acao de salvar",async()=>{
    window.history.replaceState({},"","/?rascunho=rascunho-ficticio");
    vi.spyOn(operacionalMTR,"obter").mockResolvedValue(manifesto);
    vi.spyOn(operacionalMTR,"catalogos").mockResolvedValue({residuos:[]} as never);
    const salvar=vi.spyOn(operacionalMTR,"salvar").mockResolvedValue({...manifesto,versao:2});
    render(<MemoryRouter><PainelMTROperacional empresaId="1" abrirLegado={vi.fn()}/></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button",{name:/Dados ambientais/}));
    expect(await screen.findByRole("textbox",{name:/Quantidade ambiental/})).toHaveValue("2.000");
    expect(salvar).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button",{name:"Salvar dados"}));
    await waitFor(()=>expect(salvar).toHaveBeenCalled());
    expect(salvar.mock.calls[0][1]).toMatchObject({marQuantidade:"2.000",gerador_unidade:"99001"});
    expect(salvar.mock.calls[0][2].vinculos_reutilizados).toEqual({GERADOR:"v1"});
    expect(screen.queryByRole("button",{name:"Preencher exemplo fictício"})).not.toBeInTheDocument();
  });
  it("recusa projecao que anuncia habilitacao automatica",()=>{
    expect(()=>lerManifestoOperacional({...manifesto,preenchimento:{...manifesto.preenchimento,habilitacao_ambiental_inferida:true}})).toThrow();
    expect(()=>lerManifestoOperacional({...manifesto,preenchimento:{...manifesto.preenchimento,dados_sugeridos:{segredo:[]}}})).toThrow();
  });
  it("nao confirma divergencia automaticamente ao preparar o comando de revisao",async()=>{
    const req=vi.spyOn(http,"requisitar").mockResolvedValue(manifesto);
    const r={...manifesto,preenchimento:{...manifesto.preenchimento!,divergencia_quantidade:true}};
    await operacionalMTR.revisar(r,"chave","PESSOA-FICTICIA");
    expect(JSON.parse(String(req.mock.calls[0][1]?.body)).confirmacoes.divergencia_quantidade).toBe(false);
    await operacionalMTR.revisar(r,"chave2","PESSOA-FICTICIA",true);
    expect(JSON.parse(String(req.mock.calls[1][1]?.body)).confirmacoes.divergencia_quantidade).toBe(true);
  });
});

describe("seletor SIGOR com transporte simulado",()=>{
  const props={rascunho:"r",operacao:"unidades-medida",label:"Unidade ambiental",valor:"",selecionar:vi.fn()};
  it("busca e seleciona por teclado, conservando codigo e captura",async()=>{
    const selecionar=vi.fn();
    vi.spyOn(operacionalMTR,"catalogoLocal").mockResolvedValue(catalogo());
    render(<SeletorCatalogoSIGOR {...props} selecionar={selecionar}/>);
    const input=screen.getByRole("combobox",{name:"Unidade ambiental"});
    fireEvent.focus(input);await screen.findByRole("option");
    fireEvent.keyDown(input,{key:"ArrowDown"});fireEvent.keyDown(input,{key:"Enter"});
    expect(selecionar).toHaveBeenCalledWith("3","Unidade de teste",{"unidades-medida":"captura-ficticia"});
    expect(input).toHaveAttribute("aria-expanded","false");
  });
  it("ignora resposta antiga mesmo quando o transporte nao respeita AbortSignal",async()=>{
    let resolver!:(v:CatalogoLocal)=>void;
    vi.spyOn(operacionalMTR,"catalogoLocal").mockReturnValueOnce(new Promise(r=>{resolver=r;})).mockResolvedValue(catalogo(4,"Resultado atual"));
    render(<SeletorCatalogoSIGOR {...props}/>);
    const input=screen.getByRole("combobox");
    fireEvent.focus(input);
    await waitFor(()=>expect(operacionalMTR.catalogoLocal).toHaveBeenCalledTimes(1));
    fireEvent.change(input,{target:{value:"atual"}});
    await screen.findByRole("option",{name:/Resultado atual/});
    resolver(catalogo(9,"Resposta antiga"));
    await waitFor(()=>expect(screen.queryByRole("option",{name:/Resposta antiga/})).not.toBeInTheDocument());
  });
  it("informa falha, permite retry e distingue catalogo indisponivel de classificacao aprovada",async()=>{
    vi.spyOn(operacionalMTR,"catalogoLocal").mockRejectedValueOnce(new Error("HTTP falso")).mockResolvedValue({...catalogo(),itens:[],pendencia:"Catálogo verificado indisponível"});
    render(<SeletorCatalogoSIGOR {...props}/>);
    fireEvent.focus(screen.getByRole("combobox"));
    fireEvent.click(await screen.findByRole("button",{name:"Tentar novamente"}));
    expect(await screen.findByText("Catálogo verificado indisponível")).toBeInTheDocument();
    expect(screen.queryByRole("option")).not.toBeInTheDocument();
  });
  it("pagina sem perder a selecao por ID nem escolher um resultado automaticamente",async()=>{
    const selecionar=vi.fn();
    const req=vi.spyOn(operacionalMTR,"catalogoLocal").mockResolvedValueOnce({...catalogo(),paginacao:{pagina:1,total:21,total_paginas:2}}).mockResolvedValue({...catalogo(8,"Outra pagina"),paginacao:{pagina:2,total:21,total_paginas:2}});
    render(<SeletorCatalogoSIGOR {...props} valor="3" selecionar={selecionar}/>);
    fireEvent.focus(screen.getByRole("combobox"));
    fireEvent.click(await screen.findByRole("button",{name:"Próxima"}));
    await screen.findByRole("option",{name:/Outra pagina/});
    expect(req.mock.calls.at(-1)?.[3]).toBe(2);
    expect(selecionar).not.toHaveBeenCalled();
    fireEvent.keyDown(screen.getByRole("combobox"),{key:"Escape"});
    expect(screen.getByRole("combobox")).toHaveValue("3");
  });
});
