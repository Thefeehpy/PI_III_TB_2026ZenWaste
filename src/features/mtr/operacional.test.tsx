import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { PainelMTROperacional } from "./PainelMTROperacional";
import { conexaoSIGOR } from "./conexao-api";
import { lerManifestoOperacional, operacionalMTR, rotuloProcessamento } from "./operacional-api";
import { ErroApi } from "@/services/cliente-http";
import { resultadoIncerto, servicoMTR } from "./servico";
import { proximoPassoMTR } from "./proximo-passo";
import { estadoRecebimentoMTR } from "./CicloManifestoMTR";
import { ResponsavelMTR } from "./ResponsavelMTR";
import { BaixaAmbiental } from "./BaixaAmbiental";
import * as http from "@/services/cliente-http";
import * as documentos from "./documento";
import type { FreteDetalheDTO } from "@/features/auditoria-fretes/tipos-api";

const raw = { id: "r1", tipo: "HOMOLOGACAO_INDEPENDENTE", ambiente: "HOMOLOGACAO", frete_id: null, empresa: { id: 1, cnpj: "00000000000001", razao_social: "Empresa FICTÍCIA" }, versao: 1, estado: "RASCUNHO", criado_em: "2026-11-16T12:00:00Z", dados: { gerador_cnpj: "00000000000001" }, contexto: { dados_simulados: false, descricoes: {}, fonte_catalogo: "", evidencia_participantes: "", evidencia_classificacao: "", licencas_ficticias_homologacao: false }, revisao: null, despacho: null, eventos: [], documento: { disponivel: false, motivo: "Documento não recuperado." }, emissao_real_habilitada: false };
const despacho = { id: "d1", referencia: "ZWM2-REFERENCIA-DE-TESTE", estado: "CONFIRMADA", simulado: true, tentativas: 1, numero_oficial: null, emissao_oficial: false, emissao_real_habilitada: false, resultado: { codigo: "API10_CONFIRMADA" }, historico: [] };
afterEach(() => { cleanup(); vi.restoreAllMocks(); sessionStorage.clear(); });

it("salvamento normaliza textos copiados sem alterar natureza, evidências ou edição original", async () => {
  const enviar = vi.spyOn(http, "requisitar").mockResolvedValue(raw);
  const contexto = { ...raw.contexto, descricoes: { uniCodigo: "Tonelada\t", traCodigo: " Aterro\r\nClasses IIA e IIB " }, fonte_catalogo: "Manual\tSIGOR\n" };
  await operacionalMTR.salvar(lerManifestoOperacional(raw), raw.dados, contexto, "chave-teste");
  const body = JSON.parse(enviar.mock.calls[0][1]!.body as string);
  expect(body.contexto).toEqual({ ...contexto, descricoes: { uniCodigo: "Tonelada", traCodigo: "Aterro Classes IIA e IIB" }, fonte_catalogo: "Manual SIGOR" });
  expect(contexto.descricoes.uniCodigo).toBe("Tonelada\t");
  expect(body.dados).toEqual(raw.dados);
});

describe("Projeções operacionais", () => {
  it("preserva contexto de homologacao e dados textuais", () => {
    expect(lerManifestoOperacional(raw).frete_id).toBeNull();
    expect(lerManifestoOperacional(raw).empresa.cnpj).toBe("00000000000001");
  });
  it.each(["PRODUCAO", "MOCK", null])("recusa ambiente inesperado %s", ambiente => {
    expect(() => lerManifestoOperacional({ ...raw, ambiente })).toThrow();
  });
  it("nao transforma simulacao confirmada em numero oficial", () => {
    const r = lerManifestoOperacional({ ...raw, despacho });
    expect(rotuloProcessamento(r)).toContain("Simulação confirmada");
    expect(proximoPassoMTR(r)).toContain("A simulação terminou");
    expect(proximoPassoMTR(r)).not.toContain("Baixe o PDF");
    for (const adulteracao of [{ numero_oficial: "900000000001" }, { emissao_oficial: true }, { tentativas: 2 }]) {
      expect(() => lerManifestoOperacional({ ...raw, despacho: { ...despacho, ...adulteracao } })).toThrow();
    }
  });
  it("rotula indeterminacao, revisao e autorizacao pendente", () => {
    expect(rotuloProcessamento(lerManifestoOperacional({ ...raw, despacho: { ...despacho, estado: "INDETERMINADA" } }))).toContain("novo envio bloqueado");
    expect(rotuloProcessamento(lerManifestoOperacional({ ...raw, despacho: { ...despacho, estado: "PREPARADA", simulado: false, tentativas: 0 } }))).toContain("autorização específica");
  });
  it("orienta consulta, rejeição e recuperação do PDF conforme o resultado real", () => {
    expect(proximoPassoMTR(lerManifestoOperacional({ ...raw, despacho: { ...despacho, estado: "INDETERMINADA" } }))).toContain("Consulte o resultado");
    expect(proximoPassoMTR(lerManifestoOperacional({ ...raw, despacho: { ...despacho, estado: "REJEITADA" } }))).toContain("motivo da rejeição");
    const oficial = { ...raw, despacho: { ...despacho, simulado: false, emissao_oficial: true, numero_oficial: "900000000001" } };
    const ensaio = { ...oficial, despacho: { ...oficial.despacho, homologacao_ensaio: true } };
    const lido = lerManifestoOperacional(ensaio);
    expect(rotuloProcessamento(lido)).toBe("HOMOLOGAÇÃO — ENSAIO · confirmação SIGOR");
    expect(lido.despacho?.numero_oficial).toBe("900000000001");
    const doc = { disponivel: true, motivo: "PDF HML conferido", consulta: "CONFERIDA" };
    expect(lerManifestoOperacional({ ...ensaio, documento: doc }).documento).toEqual(doc);
    expect(() => lerManifestoOperacional({ ...oficial, documento: doc })).toThrow();
    expect(() => lerManifestoOperacional({ ...ensaio, documento: { ...doc, consulta: ["CONFERIDA"] } })).toThrow();
    expect(proximoPassoMTR(lerManifestoOperacional(oficial))).toContain("Recupere o PDF");
    expect(proximoPassoMTR(lerManifestoOperacional({ ...oficial, documento: { disponivel: true, motivo: "PDF recuperado" } }))).toContain("Baixe o PDF");
  });
  it("distingue tentativa inconclusiva de recebimento ambiental confirmado", () => {
    const confirmado = { ...despacho, simulado: false, emissao_oficial: true, homologacao_ensaio: true, numero_oficial: "900000000001" };
    const tentativa = { id: "t", acao: "API14_ENSAIO_TENTATIVA", criado_em: raw.criado_em };
    const resposta = { id: "f", acao: "API14_ENSAIO_RESULTADO", criado_em: raw.criado_em, detalhes: { estado: "recebido" } };
    expect(estadoRecebimentoMTR(lerManifestoOperacional({ ...raw, despacho: confirmado }))).toContain("pendente");
    expect(estadoRecebimentoMTR(lerManifestoOperacional({ ...raw, despacho: { ...confirmado, historico: [tentativa] } }))).toContain("inconclusivo");
    expect(estadoRecebimentoMTR(lerManifestoOperacional({ ...raw, despacho: { ...confirmado, historico: [tentativa, resposta] } }))).toContain("confirmado em homologação");
  });
  it("recusa PDF improvisado e dados aninhados", () => {
    expect(() => lerManifestoOperacional({ ...raw, documento: { disponivel: true, url: "historico.pdf" } })).toThrow();
    expect(() => lerManifestoOperacional({ ...raw, dados: { segredo: [] } })).toThrow();
  });
  it("só aceita capacidade de envio coerente com uma intenção não simulada ainda sem tentativa",()=>{
    const d={...despacho,estado:"PREPARADA",simulado:false,tentativas:0,emissao_real_habilitada:true};
    expect(lerManifestoOperacional({...raw,despacho:d,emissao_real_habilitada:true}).emissao_real_habilitada).toBe(true);
    for(const adulteracao of [{simulado:true},{tentativas:1},{estado:"CONFIRMADA"}]){
      expect(()=>lerManifestoOperacional({...raw,despacho:{...d,...adulteracao},emissao_real_habilitada:true})).toThrow();
    }
    expect(()=>lerManifestoOperacional({...raw,despacho:d,emissao_real_habilitada:false})).toThrow();
  });
  it("cliente não inicia emissão quando o servidor mantém o gate fechado",async()=>{
    const fetch=vi.spyOn(globalThis,"fetch");
    await expect(operacionalMTR.emitir(lerManifestoOperacional({...raw,despacho}),"chave","PESSOA-FICTICIA")).rejects.toThrow();
    expect(fetch).not.toHaveBeenCalled();
  });
  it("GET perdido após aceite não libera outra iniciativa, mesmo com 404", async () => {
    const fetch = vi.spyOn(globalThis, "fetch");
    fetch.mockResolvedValueOnce(new Response(JSON.stringify({ id: "d1", aceito: true, emissao_real_habilitada: false }), { status: 202 }));
    fetch.mockResolvedValueOnce(new Response(JSON.stringify({ message: "Não localizado" }), { status: 404 }));
    const erro = await operacionalMTR.simular(lerManifestoOperacional({ ...raw, despacho }), "sucesso", "chave", "PESSOA-FICTICIA").catch(e => e);
    expect(erro).toBeInstanceOf(Error); expect(resultadoIncerto(erro)).toBe(true);
    expect(fetch).toHaveBeenCalledTimes(2);
    expect(fetch.mock.calls[0][1]?.method).toBe("POST");
    expect(fetch.mock.calls[1][1]?.method).toBeUndefined();
  });
});

it("autentica o operador individual para o ensaio sem usar declaração empresarial", async () => {
  const sessao = vi.spyOn(servicoMTR, "sessao").mockResolvedValue({ token: "token-teste", nome: "Operador de teste" });
  const declaracao = vi.spyOn(servicoMTR, "declararResponsavel");
  const registrar = vi.fn();
  render(<ResponsavelMTR individual pessoa={null} disabled={false} registrar={registrar} falha={vi.fn()} />);
  fireEvent.change(screen.getByLabelText("Usuário pessoal"), { target: { value: "operador-teste" } });
  const senha = screen.getByLabelText("Senha pessoal");
  fireEvent.change(senha, { target: { value: "senha-sintetica" } });
  fireEvent.click(screen.getByRole("button", { name: "Entrar como operador" }));
  await waitFor(() => expect(registrar).toHaveBeenCalledWith({ token: "token-teste", nome: "Operador de teste", matricula: "" }));
  expect(sessao).toHaveBeenCalledWith("operador-teste", "senha-sintetica");
  expect(declaracao).not.toHaveBeenCalled();
  await waitFor(() => expect(senha).toHaveValue(""));
});

it("consulta o manifesto comercial confirmado após autenticação individual e confirmação", async () => {
  const dados = { ...raw, tipo: "HOMOLOGACAO_PEDIDO", frete_id: "frete-ficticio", estado: "PREPARADA",
    contexto: { ...raw.contexto, dados_simulados: false },
    despacho: { ...despacho, simulado: false, emissao_oficial: true, numero_oficial: "900000000001" },
    documento: { ...raw.documento, consulta: "PENDENTE" } };
  const lido = lerManifestoOperacional(dados);
  vi.spyOn(operacionalMTR, "obter").mockResolvedValue(lido);
  vi.spyOn(operacionalMTR, "catalogos").mockResolvedValue({ residuos: [] } as Awaited<ReturnType<typeof operacionalMTR.catalogos>>);
  vi.spyOn(servicoMTR, "sessao").mockResolvedValue({ token: "ator-ficticio", nome: "Operador de teste" });
  const conferida = lerManifestoOperacional({ ...dados, documento: { ...dados.documento, consulta: "CONFERIDA" } });
  const consultar = vi.spyOn(operacionalMTR, "conferirConsultaComercial").mockResolvedValue(conferida);
  window.history.replaceState({}, "", "/?rascunho=r1");
  try {
    render(<MemoryRouter><PainelMTROperacional empresaId="1" abrirLegado={vi.fn()} /></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: /Emitir e acessar/i }));
    const botao = screen.getByRole("button", { name: "Conferir manifesto no SIGOR HML" });
    expect(botao).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: /Usar conta pessoal/ }));
    fireEvent.change(screen.getByLabelText("Usuário pessoal"), { target: { value: "operador-teste" } });
    fireEvent.change(screen.getByLabelText("Senha pessoal"), { target: { value: "senha-sintetica" } });
    fireEvent.click(screen.getByRole("button", { name: "Entrar como operador" }));
    await waitFor(() => expect(botao).toBeEnabled());
    const confirmar = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    fireEvent.click(botao);
    expect(consultar).not.toHaveBeenCalled();
    fireEvent.click(botao);
    expect(await screen.findByText(/correspondência conferida/)).toBeInTheDocument();
    expect(consultar).toHaveBeenCalledExactlyOnceWith(lido, "ator-ficticio");
    expect(confirmar).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("button", { name: /emitir MTR de homologação/i })).not.toBeInTheDocument();
  } finally { window.history.replaceState({}, "", "/"); }
});

it("aguarda a entrega comercial e bloqueia novo envio após recebimento inconclusivo", async () => {
  const frete = {
    id: "frete-ficticio", entrega: {}, recebimento_confirmado: false,
    contratacao_compra: { mtr: { number: "1234", quantity: "1.000", unit: "kg", receiptStatus: "pendente" } },
  } as FreteDetalheDTO;
  const sessao = vi.spyOn(servicoMTR, "sessao").mockResolvedValue({ token: "operador-ficticio", nome: "Destinador" });
  const api = vi.spyOn(http, "requisitar").mockResolvedValue({ estado: "indeterminado" });
  const tela = render(<BaixaAmbiental frete={frete} />);
  expect(screen.getByText("Aguardando a confirmação comercial da entrega.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Confirmar recebimento ambiental" })).not.toBeInTheDocument();
  tela.rerender(<BaixaAmbiental frete={{ ...frete, recebimento_confirmado: true }} />);
  screen.getByText("Recebimento ambiental do MTR").click();
  fireEvent.change(screen.getByLabelText("Usuário pessoal da destinadora"), { target: { value: "destinador" } });
  fireEvent.change(screen.getByLabelText("Senha pessoal"), { target: { value: "senha-sintetica" } });
  fireEvent.change(screen.getByLabelText("Data e hora do recebimento"), { target: { value: "2026-12-01T09:10" } });
  fireEvent.change(screen.getByLabelText("Nome do motorista"), { target: { value: "Motorista fictício" } });
  fireEvent.change(screen.getByLabelText("Placa do veículo"), { target: { value: "AAA1B23" } });
  fireEvent.change(screen.getByLabelText("Quantidade recebida na unidade do MTR"), { target: { value: "1" } });
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(screen.getByRole("button", { name: "Confirmar recebimento ambiental" }));
  expect(await screen.findByText(/Recebimento ambiental inconclusivo/)).toBeInTheDocument();
  expect(sessao).toHaveBeenCalledWith("destinador", "senha-sintetica");
  expect(api).toHaveBeenCalledExactlyOnceWith("/mtr/fretes/frete-ficticio/recebimento/",
    expect.objectContaining({ method: "POST", headers: expect.objectContaining({ "X-MTR-Actor-Token": "operador-ficticio" }) }));
  expect(screen.queryByRole("button", { name: /Confirmar recebimento|Consultar a mesma tentativa/ })).not.toBeInTheDocument();
});

describe("Tela operacional com cliente simulado", () => {
  it("manifesto confirmado com PDF oferece visualizar e imprimir", async () => {
    const original = location.href;
    const visualizar = vi.spyOn(documentos, "visualizarDocumentoMTR").mockResolvedValue();
    vi.spyOn(conexaoSIGOR, "consultar").mockResolvedValue({ disponivel: true, ambiente: "HOMOLOGACAO", conexoes: [], autoriza_emissao: false });
    vi.spyOn(http, "requisitar").mockResolvedValue({});
    vi.spyOn(operacionalMTR, "catalogos").mockResolvedValue({ residuos: [] } as never);
    vi.spyOn(operacionalMTR, "obter").mockResolvedValue(lerManifestoOperacional({ ...raw, tipo: "HOMOLOGACAO_PEDIDO", frete_id: "f-pdf",
      documento: { disponivel: true, motivo: "PDF recuperado" }, despacho: { ...despacho, simulado: false, numero_oficial: "123", emissao_oficial: true, envio_interface_hml: true } }));
    history.replaceState({}, "", "?rascunho=r1");
    try {
      render(<MemoryRouter><PainelMTROperacional empresaId="1" /></MemoryRouter>);
      fireEvent.click(await screen.findByRole("button", { name: /Emitir e acessar/ }));
      fireEvent.click(await screen.findByRole("button", { name: "Visualizar e imprimir PDF" }));
      expect(visualizar).toHaveBeenCalledWith("f-pdf");
    } finally { history.replaceState({}, "", original); }
  });
  function leituras() {
    vi.spyOn(conexaoSIGOR, "consultar").mockResolvedValue({ disponivel: true, ambiente: "HOMOLOGACAO", conexoes: [], autoriza_emissao: false });
    vi.spyOn(operacionalMTR, "painel").mockResolvedValue({ resultados: [], contagens: { aguardando_pagamento: 0, aguardando_emissao: 0, rascunhos: 0, historico: 0 }, paginacao: { pagina: 1, total_paginas: 1, tamanho_pagina: 10, total: 0 } });
    vi.spyOn(operacionalMTR, "catalogos").mockResolvedValue({ residuos: [] } as never);
  }
  async function abrirDados() {
    leituras();
    vi.spyOn(operacionalMTR, "criarParaEnvio").mockResolvedValue(lerManifestoOperacional(raw));
    render(<PainelMTROperacional empresaId="1" abrirLegado={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Novo MTR para enviar ao SIGOR" }));
    fireEvent.click(await screen.findByRole("button", { name: "Continuar para dados ambientais" }));
    await screen.findByText(/cadastro da empresa autenticada/);
  }
  it("exige escolher entre conexões e informa a unidade na criação", async () => {
    leituras();
    vi.mocked(conexaoSIGOR.consultar).mockResolvedValue({ disponivel: true, ambiente: "HOMOLOGACAO", autoriza_emissao: false,
      conexoes: [19349, 19322].map(unidade => ({ id: String(unidade), unidade, estado: "VERIFICADA", verificada_em: "2026-12-09T10:00:00Z", autoriza_emissao: false })) });
    const criar = vi.spyOn(operacionalMTR, "criarParaEnvio").mockResolvedValue(lerManifestoOperacional(raw));
    render(<PainelMTROperacional empresaId="1" />);
    const seletor = await screen.findByLabelText("Unidade geradora do novo MTR");
    expect(screen.getByRole("button", { name: "Novo MTR para enviar ao SIGOR" })).toBeDisabled();
    fireEvent.change(seletor, { target: { value: "19322" } });
    fireEvent.click(screen.getByRole("button", { name: "Novo MTR para enviar ao SIGOR" }));
    await screen.findByRole("button", { name: "Continuar para dados ambientais" });
    expect(criar).toHaveBeenCalledWith(expect.any(String), 19322);
  });
  it("erro de tentativa pendente oferece abrir o manifesto original", async () => {
    leituras();
    const id = "78931079-868d-4052-a6b3-e1d85278e090";
    vi.spyOn(operacionalMTR, "criarParaEnvio").mockRejectedValue(new ErroApi("Reconcilie a tentativa da unidade 19349.", 409,
      { detalhes: { rascunho_id: id, unidade_pendente: 19349 } }));
    const obter = vi.spyOn(operacionalMTR, "obter").mockResolvedValue(lerManifestoOperacional({ ...raw, id }));
    render(<PainelMTROperacional empresaId="1" />);
    fireEvent.click(screen.getByRole("button", { name: "Novo MTR para enviar ao SIGOR" }));
    fireEvent.click(await screen.findByRole("button", { name: "Abrir tentativa pendente" }));
    await screen.findByRole("button", { name: "Continuar para dados ambientais" });
    expect(obter).toHaveBeenCalledWith(id);
  });
  it("oferece exemplo opcional sem sobrescrever edição, unidades ou autorizar envio", async () => {
    const salvar = vi.spyOn(operacionalMTR, "salvar").mockImplementation(async (r, dados, contexto) => lerManifestoOperacional({ ...r, versao: 2, dados, contexto }));
    const validar = vi.spyOn(operacionalMTR, "validar");
    const revisar = vi.spyOn(operacionalMTR, "revisar");
    await abrirDados();
    fireEvent.change(screen.getByLabelText("Quantidade expedida · decimal, sem conversão automática"), { target: { value: "3.500" } });
    fireEvent.change(screen.getByLabelText("Unidade SIGOR dos três papéis"), { target: { value: "12345" } });
    fireEvent.click(screen.getByRole("button", { name: "Usar dados fictícios" }));
    expect(screen.getByLabelText("Quantidade expedida · decimal, sem conversão automática")).toHaveValue("3.500");
    expect(screen.getByLabelText("Unidade SIGOR dos três papéis")).toHaveValue("12345");
    expect(screen.getByRole("combobox", { name: /Código do resíduo/ })).toHaveValue("000001");
    expect(screen.getByLabelText("Unidade de medida · código")).toHaveValue("9001");
    expect(screen.getByText(/Este exemplo contém códigos fictícios/)).toBeInTheDocument();
    expect(salvar).not.toHaveBeenCalled(); expect(validar).not.toHaveBeenCalled(); expect(revisar).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Salvar dados" }));
    await waitFor(() => expect(salvar).toHaveBeenCalledOnce());
    expect(salvar).toHaveBeenCalledWith(expect.anything(), expect.objectContaining({ gerador_cnpj: raw.empresa.cnpj, gerador_unidade: "12345", transportador_unidade: "12345", destinador_unidade: "12345", origem_codigo: "fixture_fase1a" }), expect.objectContaining({ dados_simulados: false, fonte_catalogo: "", evidencia_participantes: "", evidencia_classificacao: "" }), expect.any(String));
    await waitFor(() => expect(screen.getByRole("button", { name: "Usar dados fictícios" })).toBeEnabled());
    expect(screen.queryByText("Registro anterior · sem envio ao SIGOR")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Unidade de medida · código"), { target: { value: "3" } });
    fireEvent.click(screen.getByRole("button", { name: "Remover códigos fictícios" }));
    expect(screen.getByRole("combobox", { name: /Código do resíduo/ })).toHaveValue("");
    expect(screen.getByLabelText("Unidade de medida · código")).toHaveValue("3");
    expect(screen.getByLabelText("Quantidade expedida · decimal, sem conversão automática")).toHaveValue("3.500");
    expect(screen.getByLabelText("Unidade SIGOR dos três papéis")).toHaveValue("12345");
  });
  it("salva a edição visível antes de validar e avança automaticamente", async () => {
    const salvar = vi.spyOn(operacionalMTR, "salvar").mockResolvedValue(lerManifestoOperacional({ ...raw, versao: 2, dados: { ...raw.dados, marQuantidade: "3.000" } }));
    const validar = vi.spyOn(operacionalMTR, "validar").mockResolvedValue({ valido: true, pendencias: {} });
    await abrirDados();
    fireEvent.change(screen.getByLabelText("Quantidade expedida · decimal, sem conversão automática"), { target: { value: "3.000" } });
    fireEvent.click(screen.getByRole("button", { name: "Validar e continuar" }));
    expect(await screen.findByText("Revisão do MTR")).toBeInTheDocument();
    expect(salvar).toHaveBeenCalledWith(expect.objectContaining({ versao: 1 }), expect.objectContaining({ marQuantidade: "3.000" }), raw.contexto, expect.any(String));
    expect(salvar.mock.invocationCallOrder[0]).toBeLessThan(validar.mock.invocationCallOrder[0]);
    expect(screen.getByRole("button", { name: "3 Revisar informações" })).toHaveAttribute("aria-current", "step");
    expect(screen.getByRole("button", { name: "3 Revisar informações" })).toHaveFocus();
    expect(screen.queryByLabelText(/Senha/)).not.toBeInTheDocument();
  });
  it("mantém os dados e as pendências na segunda etapa quando inválidos", async () => {
    vi.spyOn(operacionalMTR, "validar").mockResolvedValue({ valido: false, pendencias: { marQuantidade: "Informe uma quantidade válida." } });
    await abrirDados();
    fireEvent.click(screen.getByRole("button", { name: "Validar e continuar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Informe uma quantidade válida.");
    expect(screen.getByRole("button", { name: "2 Dados ambientais" })).toHaveAttribute("aria-current", "step");
    expect(screen.queryByText("Revisão do MTR")).not.toBeInTheDocument();
  });
  it("falha de salvamento mostra o campo rejeitado sem manter pendências antigas", async () => {
    vi.spyOn(operacionalMTR, "validar").mockResolvedValue({ valido: false, pendencias: { evidencia_classificacao: "Comprovante antigo pendente" } });
    await abrirDados();
    fireEvent.click(screen.getByRole("button", { name: "Validar e continuar" }));
    await screen.findByText(/Comprovante antigo pendente/);
    vi.spyOn(operacionalMTR, "salvar").mockRejectedValue(new ErroApi("Unidade de medida: descrição inválida.", 400, { detalhes: { pendencias: { uniCodigo: "Descrição acima de 200 caracteres." } } }));
    fireEvent.click(screen.getByRole("button", { name: "Salvar dados" }));
    await screen.findByText(/Descrição acima de 200 caracteres/);
    expect(screen.queryByText(/Comprovante antigo pendente/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Salvar dados" })).toBeEnabled();
  });
  it("não avança nem valida uma versão antiga quando o salvamento fica incerto", async () => {
    vi.spyOn(operacionalMTR, "salvar").mockRejectedValue(new ErroApi("rede", 0));
    const validar = vi.spyOn(operacionalMTR, "validar");
    await abrirDados();
    fireEvent.change(screen.getByLabelText("Quantidade expedida · decimal, sem conversão automática"), { target: { value: "3.000" } });
    fireEvent.click(screen.getByRole("button", { name: "Validar e continuar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Resultado incerto");
    expect(validar).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Validar e continuar" })).toBeDisabled();
    expect(screen.getByLabelText("Quantidade expedida · decimal, sem conversão automática")).toHaveValue("3.000");
  });
  it("registra nome e matrícula sem login pessoal e avança após a aprovação", async () => {
    vi.spyOn(operacionalMTR, "validar").mockResolvedValue({ valido: true, pendencias: {} });
    const declarar = vi.spyOn(servicoMTR, "declararResponsavel").mockResolvedValue({ token: "DECLARACAO-TESTE", nome: "Gerente de teste", matricula: "00111445" });
    const sessao = vi.spyOn(servicoMTR, "sessao");
    const revisar = vi.spyOn(operacionalMTR, "revisar").mockResolvedValue(lerManifestoOperacional({ ...raw, estado: "APROVADO", versao: 2, revisao: { id: "rev1", resumo: "a".repeat(64), responsavel: "Gerente de teste", responsavel_matricula: "00111445", tipo_identificacao: "DECLARACAO_EMPRESA" } }));
    await abrirDados();
    fireEvent.click(screen.getByRole("button", { name: "Validar e continuar" }));
    await screen.findByText("Revisão do MTR");
    fireEvent.change(screen.getByLabelText("Nome do responsável"), { target: { value: "Gerente de teste" } });
    fireEvent.change(screen.getByLabelText("RE / matrícula"), { target: { value: "00111445" } });
    fireEvent.submit(screen.getByRole("button", { name: "Registrar responsável" }).closest("form")!);
    expect(await screen.findByText(/RE\/matrícula 00111445/)).toBeInTheDocument();
    for (const check of screen.getAllByRole("checkbox")) fireEvent.click(check);
    fireEvent.click(screen.getByRole("button", { name: "Aprovar revisão e continuar" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "4 Emitir e acessar" })).toHaveAttribute("aria-current", "step"));
    expect(declarar).toHaveBeenCalledExactlyOnceWith("Gerente de teste", "00111445");
    expect(sessao).not.toHaveBeenCalled();
    expect(revisar).toHaveBeenCalledWith(expect.objectContaining({ id: "r1" }), expect.any(String), "DECLARACAO-TESTE");
    fireEvent.click(screen.getByRole("button", { name: "3 Revisar informações" }));
    expect(screen.getByText(/Revisão aprovada por Gerente de teste/)).toHaveTextContent("00111445");
  });
  it("permanece nos dados quando a validação falha por rede", async () => {
    vi.spyOn(operacionalMTR, "validar").mockRejectedValue(new ErroApi("Falha na consulta de validação", 503));
    await abrirDados();
    fireEvent.click(screen.getByRole("button", { name: "Validar e continuar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Falha na consulta de validação");
    expect(screen.getByRole("button", { name: "2 Dados ambientais" })).toHaveAttribute("aria-current", "step");
  });
  it("explica o fluxo principal e mantém as ferramentas de teste recolhidas", async () => {
    leituras(); render(<PainelMTROperacional empresaId="1" abrirLegado={vi.fn()} />);
    expect(await screen.findByText("Nenhuma carga aguardando MTR.")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Como funciona o MTR" })).toHaveTextContent("1. Pedido pago");
    expect(screen.getByText("1. Pedido pago")).not.toBeVisible();
    expect(screen.queryByRole("navigation", { name: "Jornada do manifesto" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Acompanhar pedidos e fretes" })).toHaveAttribute("href", "/dashboard/freight-audit");
    expect(screen.queryByText("Novo MTR de simulação local")).not.toBeInTheDocument();
    expect(screen.queryByText(/chave Q2/)).not.toBeInTheDocument();
  });
  it("cria pelo endpoint existente e mostra origem empresarial sem exigir frete", async () => {
    leituras(); const criar = vi.spyOn(operacionalMTR, "criarParaEnvio").mockResolvedValue(lerManifestoOperacional(raw));
    render(<PainelMTROperacional empresaId="1" abrirLegado={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Novo MTR para enviar ao SIGOR" }));
    fireEvent.click(await screen.findByRole("button", { name: "Continuar para dados ambientais" }));
    expect(await screen.findByText(/cadastro da empresa autenticada/)).toBeInTheDocument();
    expect(criar).toHaveBeenCalledOnce(); expect(screen.getByText(/mesma empresa\/unidade/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Senha SIGOR")).not.toBeInTheDocument();
  });
  it("resultado incerto fica bloqueado mesmo apos remount e 404 do recibo", async () => {
    leituras(); const criar = vi.spyOn(operacionalMTR, "criarParaEnvio").mockRejectedValue(new ErroApi("rede", 0));
    vi.spyOn(operacionalMTR, "recibo").mockRejectedValue(new ErroApi("não localizado", 404));
    const mounted = render(<PainelMTROperacional empresaId="1" abrirLegado={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Novo MTR para enviar ao SIGOR" }));
    expect(await screen.findByText(/Resultado incerto/)).toBeInTheDocument();
    mounted.unmount(); render(<PainelMTROperacional empresaId="1" abrirLegado={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Novo MTR para enviar ao SIGOR" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Consultar comando original" }));
    expect(await screen.findByText(/Ausência de recibo não libera/)).toBeInTheDocument();
    expect(criar).toHaveBeenCalledOnce();
  });
  it("recupera resposta positiva sem criar outra intencao", async () => {
    leituras(); sessionStorage.setItem("zenwaste.mtr.pendente.1", JSON.stringify({ chave: "key", tipo: "criar", rascunhoId: null }));
    const criar = vi.spyOn(operacionalMTR, "criar"); vi.spyOn(operacionalMTR, "recibo").mockResolvedValue(raw);
    render(<PainelMTROperacional empresaId="1" abrirLegado={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Consultar comando original" }));
    expect(await screen.findByText(/Resposta recuperada/)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Continuar para dados ambientais" })).toBeInTheDocument();
    expect(criar).not.toHaveBeenCalled(); expect(sessionStorage.getItem("zenwaste.mtr.pendente.1")).toBeNull();
  });
  it("ação principal inicia rascunho HML sem abrir ferramentas de simulação", async () => {
    leituras();
    const criar = vi.spyOn(operacionalMTR, "criarParaEnvio").mockResolvedValue(lerManifestoOperacional({
      ...raw, id: "novo-hml", contexto: { ...raw.contexto, dados_simulados: false },
    }));
    const local = vi.spyOn(operacionalMTR, "criar");
    render(<PainelMTROperacional empresaId="1" abrirLegado={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Novo MTR para enviar ao SIGOR" }));
    fireEvent.click(await screen.findByRole("button", { name: "Continuar para dados ambientais" }));
    expect(screen.queryByLabelText("Natureza dos dados")).not.toBeInTheDocument();
    expect(criar).toHaveBeenCalledOnce();
    expect(local).not.toHaveBeenCalled();
  });
  it("registro local anterior é somente consulta e inicia um novo fluxo HML sem converter a tentativa", async () => {
    leituras();
    const original = location.href;
    const simular = vi.spyOn(operacionalMTR, "simular");
    const criar = vi.spyOn(operacionalMTR, "criarParaEnvio").mockResolvedValue(lerManifestoOperacional(raw));
    vi.spyOn(operacionalMTR, "obter").mockResolvedValue(lerManifestoOperacional({ ...raw,
      contexto: { ...raw.contexto, dados_simulados: true }, despacho }));
    history.replaceState({}, "", "?rascunho=r1");
    try {
      render(<PainelMTROperacional empresaId="1" />);
      expect(await screen.findByText("Registro anterior · sem envio ao SIGOR")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Enviar ao SIGOR de homologação" })).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Natureza dos dados")).not.toBeInTheDocument();
      expect(screen.queryByText("Preencher exemplo fictício")).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Usar dados fictícios" })).not.toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: "Preparar MTR para homologação" }));
      expect(await screen.findByRole("button", { name: "Continuar para dados ambientais" })).toBeInTheDocument();
      expect(criar).toHaveBeenCalledOnce(); expect(simular).not.toHaveBeenCalled();
    } finally { history.replaceState({}, "", original); }
  });
  it("mantem pendencia isolada por empresa", async () => {
    leituras(); sessionStorage.setItem("zenwaste.mtr.pendente.2", JSON.stringify({ chave: "outra", tipo: "criar", rascunhoId: null }));
    render(<PainelMTROperacional empresaId="1" abrirLegado={vi.fn()} />);
    await waitFor(() => expect(operacionalMTR.painel).toHaveBeenCalled());
    expect(screen.getByRole("button", { name: "Novo MTR para enviar ao SIGOR" })).not.toBeDisabled();
    expect(screen.queryByText(/outra/)).not.toBeInTheDocument();
  });
});
