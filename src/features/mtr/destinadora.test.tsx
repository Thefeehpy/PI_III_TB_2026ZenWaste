import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { AreaAmbientalMTR } from "./AreaAmbientalMTR";
import { destinadoraAPI as api, lerRecebimento, type Recebimento, type UnidadeAmbiental } from "./destinadora-api";
import { ErroApi } from "@/services/cliente-http";
import { servicoMTR } from "./servico";

vi.mock("./StatusConexaoSIGOR", () => ({ StatusConexaoSIGOR: () => <span>SIGOR conectado</span> }));
vi.mock("./ConexaoSIGOR", () => ({ ConexaoSIGOR: ({ voltar }: { voltar: () => void }) => <button onClick={voltar}>Continuar no MTR</button> }));
vi.mock("./ResponsavelMTR", () => ({ ResponsavelMTR: ({ registrar }: { registrar: (p: unknown) => void }) => <button onClick={() => registrar({ token: "ATOR-FICTICIO", nome: "Pessoa Fictícia" })}>Identificar responsável verificado</button> }));
const unidade: UnidadeAmbiental = { vinculo_id: "v1", unidade: 99001, papel: "DESTINADOR" };
const p = { nome: "Empresa Fictícia", documento: "00000000000001", unidade: 99001 };
export const fixtureRecebimento: Recebimento = {
  id: "r1", numero: "123456789", unidade: 99001, ambiente: "HOMOLOGACAO", versao: 1,
  estado: "AGUARDANDO_CONFERENCIA", original_sha256: "a".repeat(64),
  original: { numero: "123456789", geradora: p, transportadora: { ...p, nome: "Transportadora Fictícia" }, destinadora: p,
    situacao: "Ativo", data_emissao: 100000, motorista: "Motorista Fictício", placa: "ABC1D23",
    residuos: ["010101", "010102"].map((codigo, indice) => ({ indice, resCodigoIbama: codigo, descricao: `Material ${indice + 1}`, marQuantidade: "5.125", marQuantidadeRecebida: null,
      uniCodigo: 3, uniDescricao: "Tonelada", traCodigo: 4, traDescricao: "Tratamento original", tieCodigo: 1, tieDescricao: "Sólido", tiaCodigo: 21, tiaDescricao: "Caixa", claCodigo: 1, claDescricao: "Classe" })) },
  dados: {}, revisao_sha256: "", revisao: {}, tentativas: 0, resultado: {}, autorizado_projeto: false, editavel: true, historico: [],
};
let r: Recebimento;
beforeEach(() => {
  sessionStorage.clear(); r = structuredClone(fixtureRecebimento);
  vi.spyOn(api, "perfis").mockResolvedValue({ unidades: [unidade], preparacao_geradora_disponivel: true });
  vi.spyOn(api, "listar").mockImplementation(async () => ({ resultados: [r], conhecidos: [] }));
  vi.spyOn(api, "tratamentos").mockResolvedValue([{ codigo: 4, descricao: "Original" }, { codigo: 17, descricao: "Alternativo" }]);
  vi.spyOn(api, "consultar").mockImplementation(async () => r);
  vi.spyOn(api, "obter").mockImplementation(async () => r);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); history.replaceState({}, "", "/"); });
const montar = () => render(<AreaAmbientalMTR empresaId="1" empresaNome="Empresa Fictícia"><p>Geradora existente preservada</p></AreaAmbientalMTR>);
async function abrir() {
  montar(); fireEvent.click(await screen.findByRole("button", { name: "Conferir recebimento" }));
  await screen.findByText("Conferir recebimento · MTR 123456789");
  fireEvent.click(screen.getByRole("button", { name: "Identificar responsável verificado" }));
}

it("abre diretamente destinadora quando for o único perfil", async () => {
  montar(); expect(await screen.findByText("MTR Inteligente · Destinadora")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Geradora" })).not.toBeInTheDocument();
  expect(screen.queryByText("Geradora existente preservada")).not.toBeInTheDocument();
});
it("alterna perfis mantendo a geradora existente", async () => {
  vi.mocked(api.perfis).mockResolvedValue({ unidades: [unidade, { ...unidade, papel: "GERADOR", vinculo_id: "g1" }], preparacao_geradora_disponivel: true });
  montar(); expect(await screen.findByText("Geradora existente preservada")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Destinadora" }));
  expect(await screen.findByText("MTR Inteligente · Destinadora")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Geradora" }));
  expect(screen.getByText("Geradora existente preservada")).toBeInTheDocument();
});
it("sem perfis nem capacidade de preparação não libera conteúdo por seleção visual", async () => {
  vi.mocked(api.perfis).mockResolvedValue({ unidades: [], preparacao_geradora_disponivel: false }); montar();
  expect(await screen.findByText(/Nenhum perfil ambiental habilitado/)).toBeInTheDocument();
  expect(screen.queryByText("Geradora existente preservada")).not.toBeInTheDocument();
  expect(api.listar).not.toHaveBeenCalled();
});
it("primeiro MTR pode ser preparado sem inventar perfil ou unidade ambiental", async () => {
  vi.mocked(api.perfis).mockResolvedValue({ unidades: [], preparacao_geradora_disponivel: true }); montar();
  expect(await screen.findByText("Geradora existente preservada")).toBeInTheDocument();
  expect(screen.queryByText(/Nenhum perfil ambiental habilitado/)).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Geradora" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Destinadora" })).not.toBeInTheDocument();
  expect(api.listar).not.toHaveBeenCalled();
  expect(api.consultar).not.toHaveBeenCalled();
});
it("voltar da conexão atualiza capacidades sem conceder papel ambiental", async () => {
  vi.mocked(api.perfis).mockResolvedValueOnce({ unidades: [], preparacao_geradora_disponivel: false })
    .mockResolvedValue({ unidades: [], preparacao_geradora_disponivel: true }); montar();
  fireEvent.click(await screen.findByRole("button", { name: "Conexão SIGOR" }));
  fireEvent.click(screen.getByRole("button", { name: "Continuar no MTR" }));
  expect(await screen.findByText("Geradora existente preservada")).toBeInTheDocument();
  expect(api.perfis).toHaveBeenCalledTimes(2);
  expect(api.listar).not.toHaveBeenCalled();
});
it("destinadora mantém sua unidade e pode abrir somente a preparação da geradora", async () => {
  montar(); await screen.findByText("MTR Inteligente · Destinadora");
  fireEvent.click(screen.getByRole("button", { name: "Preparar MTR" }));
  expect(screen.getByText("Geradora existente preservada")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Geradora" })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Destinadora" }));
  expect(await screen.findByText("MTR Inteligente · Destinadora")).toBeInTheDocument();
});
it("mostra somente geradora quando não há autorização de destinadora", async () => {
  vi.mocked(api.perfis).mockResolvedValue({ unidades: [{ ...unidade, papel: "GERADOR" }], preparacao_geradora_disponivel: false }); montar();
  expect(await screen.findByText("Geradora existente preservada")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Destinadora" })).not.toBeInTheDocument();
});
it("erro de perfis não libera geradora como fallback", async () => {
  vi.mocked(api.perfis).mockRejectedValue(new Error("Falha ao verificar permissões")); montar();
  expect(await screen.findByRole("alert")).toHaveTextContent("Falha ao verificar permissões");
  expect(screen.queryByText("Geradora existente preservada")).not.toBeInTheDocument();
});
it("consulta por número na unidade autorizada e preenche sem alterar declaração original", async () => {
  montar(); await screen.findByText("MTRs a receber");
  fireEvent.change(screen.getByLabelText("Número do MTR"), { target: { value: "123456789" } });
  fireEvent.click(screen.getByRole("button", { name: "Consultar no SIGOR" }));
  expect(await screen.findByText("Conferir recebimento · MTR 123456789")).toBeInTheDocument();
  expect(api.consultar).toHaveBeenCalledWith("v1", "123456789");
  expect(screen.getByLabelText("Motorista")).toHaveValue("Motorista Fictício");
  expect(screen.getAllByText(/Expedido: 5.125/)).toHaveLength(2);
  expect(screen.queryByLabelText("CNPJ da geradora")).not.toBeInTheDocument();
});
it("divergência pede justificativa e ainda precisa salvar antes de revisar", async () => {
  await abrir(); const row = within(screen.getByRole("region", { name: "Resíduo 010101" }));
  fireEvent.change(row.getByLabelText(/Quantidade recebida/), { target: { value: "4" } });
  expect(row.getByLabelText(/Justificativa/)).toBeRequired();
  expect(screen.getByRole("button", { name: "Revisar recebimento" })).toBeDisabled();
});
it("salvar, revisar e registrar intenção não executa envio", async () => {
  const comando = vi.spyOn(api, "comando").mockImplementation(async (_, acao, token, key, dados) => {
    expect(token).toBe("ATOR-FICTICIO"); expect(key).toBeTruthy();
    if (acao === "salvar") r = { ...r, dados: dados!, versao: 2, estado: "EM_CONFERENCIA" };
    if (acao === "revisar") r = { ...r, estado: "VALIDADO", revisao_sha256: "c".repeat(64) };
    if (acao === "preparar") r = { ...r, estado: "AGUARDANDO_AUTORIZACAO" };
    return r;
  });
  await abrir(); fireEvent.click(screen.getByRole("button", { name: "Salvar conferência" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Revisar recebimento" })).toBeEnabled());
  fireEvent.click(screen.getByRole("button", { name: "Revisar recebimento" }));
  const revisao = within(screen.getByRole("region", { name: "Revisão do recebimento" }));
  expect(revisao.getByRole("button", { name: "Registrar revisão" })).toBeDisabled();
  fireEvent.click(revisao.getByRole("checkbox")); fireEvent.click(revisao.getByRole("button", { name: "Registrar revisão" }));
  fireEvent.click(await screen.findByRole("button", { name: "Registrar intenção · sem enviar" }));
  expect(await screen.findByRole("button", { name: "Confirmar recebimento no SIGOR" })).toBeDisabled();
  expect(comando.mock.calls.map(c => c[1])).toEqual(["salvar", "revisar", "preparar"]);
});
it("timeout bloqueia novos comandos até recuperar o original", async () => {
  vi.spyOn(api, "comando").mockRejectedValue(new ErroApi("Timeout", 0)); await abrir();
  fireEvent.click(screen.getByRole("button", { name: "Salvar conferência" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Resposta não confirmada");
  expect(screen.getByRole("button", { name: "Salvar conferência" })).toBeDisabled();
  vi.spyOn(servicoMTR, "recibo").mockResolvedValue({ id: "r1" });
  fireEvent.click(screen.getByRole("button", { name: "Consultar comando original" }));
  expect(await screen.findByText("Comando recuperado sem repetir o envio.")).toBeInTheDocument();
  expect(api.comando).toHaveBeenCalledOnce();
});
it("resultado indeterminado oferece conciliação sem botão de reenvio", async () => {
  r = { ...r, estado: "INDETERMINADO", tentativas: 1, editavel: false }; await abrir();
  expect(screen.getByRole("button", { name: "Conciliar no SIGOR · sem reenviar" })).toBeEnabled();
  expect(screen.queryByRole("button", { name: "Confirmar recebimento no SIGOR" })).not.toBeInTheDocument();
  expect(screen.getByLabelText("Motorista")).toBeDisabled();
});
it("MOCK permanece identificado no histórico como sem confirmação governamental", async () => {
  r = { ...r, estado: "SIMULADO", tentativas: 1, editavel: false, resultado: { origem: "MOCK", confirmado_sigor: false } };
  await abrir(); expect(screen.getByText(/Simulação MOCK · sem confirmação governamental/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Confirmar recebimento no SIGOR" })).not.toBeInTheDocument();
});
it("mudar unidade desmonta o recebimento da unidade anterior", async () => {
  vi.mocked(api.perfis).mockResolvedValue({ unidades: [unidade, { ...unidade, unidade: 99002, vinculo_id: "v2" }], preparacao_geradora_disponivel: true });
  await abrir(); fireEvent.change(screen.getByLabelText("Unidade destinadora"), { target: { value: "v2" } });
  expect(screen.queryByText("Conferir recebimento · MTR 123456789")).not.toBeInTheDocument();
  await waitFor(() => expect(api.listar).toHaveBeenCalledWith("v2", "", expect.any(AbortSignal)));
});
it("parser não aceita ambiente de produção", () => {
  expect(() => lerRecebimento({ ...fixtureRecebimento, ambiente: "PRODUCAO" })).toThrow();
});
