import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { EnvioSIGORHML } from "./EnvioSIGORHML";
import { envioHML, type EstadoEnvioHML } from "./envio-hml-api";
import { lerManifestoOperacional, operacionalMTR } from "./operacional-api";
import { resultadoIncerto } from "./servico";

const hash = "a".repeat(64);
const raw = { id: "r1", tipo: "HOMOLOGACAO_INDEPENDENTE", ambiente: "HOMOLOGACAO", frete_id: null,
  empresa: { id: 1, cnpj: "00000000000001", razao_social: "Empresa fictícia" }, versao: 2, estado: "PREPARADA",
  criado_em: "2026-12-07T12:00:00Z", dados: { resCodigoIbama: "010101", marQuantidade: "2.000", gerador_unidade: "99001", transportador_unidade: "99001", destinador_unidade: "99001" },
  contexto: { dados_simulados: false, descricoes: {}, fonte_catalogo: "Operador", evidencia_participantes: hash, evidencia_classificacao: hash, licencas_ficticias_homologacao: true },
  revisao: { id: "v1", resumo: hash, responsavel: "Pessoa fictícia" },
  despacho: { id: "d1", referencia: "ZWHM-TESTE", payload_sha256: hash, estado: "PREPARADA", simulado: false, tentativas: 0,
    numero_oficial: null, emissao_oficial: false, emissao_real_habilitada: false, resultado: {}, historico: [], envio_interface_hml: true },
  documento: { disponivel: false, motivo: "Pendente" }, eventos: [], emissao_real_habilitada: false };
const pronto: EstadoEnvioHML = { ambiente: "HOMOLOGACAO", habilitado: true, pendencias: [], versao: 2,
  conexao_id: "c1", conexao_verificada_em: "2026-12-07T12:00:00Z", despacho_id: "d1", payload_sha256: hash,
  revisao_sha256: hash, referencia: "ZWHM-TESTE", consulta_disponivel: false };
const pessoa = { token: "ATOR-FICTICIO", nome: "Pessoa fictícia", matricula: "" };
function props() { return { r: lerManifestoOperacional(raw), pessoa, bloqueado: false,
  executar: vi.fn(), atualizar: vi.fn(), falha: vi.fn(), conectar: vi.fn() }; }
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it("mantém opção visível e bloqueada com pendência de conexão", async () => {
  vi.spyOn(envioHML, "estado").mockResolvedValue({ ...pronto, habilitado: false, pendencias: ["Conecte o SIGOR da geradora."] });
  const enviar = vi.spyOn(envioHML, "enviar");
  render(<EnvioSIGORHML {...props()} />);
  await screen.findByText("Conecte o SIGOR da geradora.");
  expect(screen.getByRole("button", { name: "Enviar ao SIGOR de homologação" })).toBeDisabled();
  expect(enviar).not.toHaveBeenCalled();
});

it("exige checkbox, responsável e confirmação antes de executar envio", async () => {
  vi.spyOn(envioHML, "estado").mockResolvedValue(pronto);
  const confirmar = vi.spyOn(window, "confirm").mockReturnValue(false);
  const p = props(); render(<EnvioSIGORHML {...p} />);
  await screen.findByText(/Referência: ZWHM-TESTE/);
  const botao = screen.getByRole("button", { name: "Enviar ao SIGOR de homologação" });
  expect(botao).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox"));
  expect(botao).toBeEnabled(); fireEvent.click(botao);
  expect(p.executar).not.toHaveBeenCalled();
  confirmar.mockReturnValue(true); fireEvent.click(botao);
  expect(p.executar).toHaveBeenCalledExactlyOnceWith("emitir-conectado", expect.any(Function));
});

it("preparação não transmite e não habilita envio antes de criar intenção", async () => {
  vi.spyOn(envioHML, "estado").mockResolvedValue({ ...pronto, despacho_id: null, payload_sha256: null, referencia: null });
  const p = props(); p.r = lerManifestoOperacional({ ...raw, despacho: null, estado: "APROVADO" });
  render(<EnvioSIGORHML {...p} />);
  fireEvent.click(await screen.findByRole("button", { name: "Preparar envio ao SIGOR · sem transmitir" }));
  expect(p.executar).toHaveBeenCalledExactlyOnceWith("preparar-hml", expect.any(Function));
  expect(screen.getByRole("button", { name: "Enviar ao SIGOR de homologação" })).toBeDisabled();
});

it("resultado incerto oferece consulta e bloqueia novo envio", async () => {
  vi.spyOn(envioHML, "estado").mockResolvedValue({ ...pronto, habilitado: false, consulta_disponivel: true,
    pendencias: ["Já existe uma tentativa. Consulte o resultado."] });
  const consultar = vi.spyOn(envioHML, "consultar").mockResolvedValue(lerManifestoOperacional(raw));
  const p = props(); p.r = lerManifestoOperacional({ ...raw, despacho: { ...raw.despacho, estado: "INDETERMINADA", tentativas: 1 } });
  render(<EnvioSIGORHML {...p} />);
  fireEvent.click(await screen.findByRole("button", { name: "Consultar resultado no SIGOR · sem reenviar" }));
  await waitFor(() => expect(consultar).toHaveBeenCalledExactlyOnceWith("r1", pessoa.token));
  expect(p.executar).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: "Enviar ao SIGOR de homologação" })).toBeDisabled();
});

it("cliente recusa enviar versão divergente antes de qualquer requisição", async () => {
  const fetch = vi.spyOn(globalThis, "fetch");
  await expect(envioHML.enviar(lerManifestoOperacional(raw), { ...pronto, versao: 3 }, pessoa.token, "chave")).rejects.toThrow();
  expect(fetch).not.toHaveBeenCalled();
});

it("cliente vincula confirmação a snapshot, payload, conexão e chave", async () => {
  const final = { ...raw, despacho: { ...raw.despacho, estado: "CONFIRMADA", tentativas: 1, emissao_oficial: true, numero_oficial: "999999999999" } };
  const fetch = vi.spyOn(globalThis, "fetch")
    .mockResolvedValueOnce(new Response(JSON.stringify({ id: "d1", aceito: true, emissao_real_habilitada: false }), { status: 202 }))
    .mockResolvedValueOnce(new Response(JSON.stringify(final), { status: 200 }));
  await envioHML.enviar(lerManifestoOperacional(raw), pronto, pessoa.token, "CHAVE-FICTICIA");
  const init = fetch.mock.calls[0][1]!;
  const headers = new Headers(init.headers);
  expect(headers.get("Idempotency-Key")).toBe("CHAVE-FICTICIA");
  expect(headers.get("X-MTR-Actor-Token")).toBe(pessoa.token);
  expect(JSON.parse(init.body as string)).toEqual({ versao: 2, despacho_id: "d1", revisao_sha256: hash,
    payload_sha256: hash, conexao_id: "c1", conexao_verificada_em: pronto.conexao_verificada_em, confirmar_envio: true });
});

it("GET perdido após aceite mantém resultado incerto mesmo com 404", async () => {
  vi.spyOn(globalThis, "fetch")
    .mockResolvedValueOnce(new Response(JSON.stringify({ id: "d1", aceito: true, emissao_real_habilitada: false }), { status: 202 }))
    .mockResolvedValueOnce(new Response(JSON.stringify({ message: "Não localizado" }), { status: 404 }));
  const erro = await envioHML.enviar(lerManifestoOperacional(raw), pronto, pessoa.token, "CHAVE-FICTICIA").catch(e => e);
  expect(erro).toBeInstanceOf(Error);
  expect(resultadoIncerto(erro)).toBe(true);
});

it("oferece novo rascunho após simulação sem converter nem reenviar a intenção antiga", async () => {
  vi.spyOn(envioHML, "estado").mockResolvedValue({ ...pronto, habilitado: false,
    pendencias: ["Este rascunho usa dados de simulação local."] });
  const p = props();
  p.r = lerManifestoOperacional({ ...raw, contexto: { ...raw.contexto, dados_simulados: true },
    despacho: { ...raw.despacho, envio_interface_hml: undefined, simulado: true, estado: "CONFIRMADA", tentativas: 1 } });
  const criar = vi.fn();
  render(<EnvioSIGORHML {...p} iniciarHomologacao={criar} />);
  await screen.findByText("Este rascunho usa dados de simulação local.");
  expect(screen.getByText(/histórico desta simulação será preservado/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Novo MTR para enviar ao SIGOR" }));
  expect(criar).toHaveBeenCalledOnce();
  expect(p.executar).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: "Enviar ao SIGOR de homologação" })).toBeDisabled();
});

it("não cria cenário independente como alternativa a um manifesto de frete", async () => {
  vi.spyOn(envioHML, "estado").mockResolvedValue({ ...pronto, habilitado: false });
  const p = props();
  p.r = lerManifestoOperacional({ ...raw, tipo: "HOMOLOGACAO_PEDIDO", frete_id: "f1", despacho: null,
    contexto: { ...raw.contexto, dados_simulados: true } });
  render(<EnvioSIGORHML {...p} iniciarHomologacao={vi.fn()} />);
  await waitFor(() => expect(screen.queryByText("Conferindo conexão e pendências…")).not.toBeInTheDocument());
  expect(screen.queryByRole("button", { name: "Novo MTR para enviar ao SIGOR" })).not.toBeInTheDocument();
});

it("criação para envio pede finalidade HML sem copiar dados nem despachos antigos", async () => {
  const novo = { ...raw, id: "novo-hml", estado: "RASCUNHO", versao: 1, dados: { gerador_cnpj: raw.empresa.cnpj },
    revisao: null, despacho: null, contexto: { ...raw.contexto, dados_simulados: false } };
  const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(novo), { status: 201 }));
  const r = await operacionalMTR.criarParaEnvio("CHAVE-FICTICIA");
  const init = fetch.mock.calls[0][1]!;
  expect(JSON.parse(init.body as string)).toEqual({ tipo: "HOMOLOGACAO_INDEPENDENTE", finalidade: "ENVIO_SIGOR_HML" });
  expect(r.id).toBe("novo-hml");
  expect(r.contexto.dados_simulados).toBe(false);
  expect(r.revisao).toBeNull(); expect(r.despacho).toBeNull();
});
