import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useEnderecoEntrega } from "./use-endereco-entrega";
import { formatarEnderecoEntrega } from "@/lib/endereco-entrega";
import { servicoEnderecos, type EnderecoCep } from "@/services/servico-enderecos";
import { promessaControlada } from "@/test/fixtures/acesso";

vi.mock("@/services/servico-enderecos", () => ({ servicoEnderecos: { consultarCep: vi.fn() } }));
const rua = { street: "Rua Teste", neighborhood: "Centro", city: "Campinas", state: "SP" };
beforeEach(() => { vi.mocked(servicoEnderecos.consultarCep).mockReset().mockResolvedValue(rua); });
afterEach(() => { cleanup(); vi.resetAllMocks(); });

describe("endereço da entrega por CEP", () => {
  it("preenche pelo CEP, exige número e inclui complemento somente quando informado", async () => {
    const { result } = renderHook(() => useEnderecoEntrega(true));
    act(() => result.current.alterar("cep", "13010-000"));
    await waitFor(() => expect(result.current.estado).toBe("pronto"));
    expect(formatarEnderecoEntrega(result.current.endereco)).toBe("");
    act(() => { result.current.alterar("number", "15"); result.current.alterar("complement", "Galpão B"); });
    expect(formatarEnderecoEntrega(result.current.endereco)).toBe("Rua Teste, 15, Galpão B, Centro, Campinas/SP, CEP 13010-000");
    act(() => result.current.alterar("cep", "01001000"));
    expect(result.current.endereco.street).toBe("");
    expect(formatarEnderecoEntrega(result.current.endereco)).toBe("");
  });

  it("ignora a resposta de outro CEP mesmo se o serviço não respeitar o cancelamento", async () => {
    const primeira = promessaControlada<EnderecoCep>();
    vi.mocked(servicoEnderecos.consultarCep).mockImplementation(cep => cep === "13010000" ? primeira.promessa : Promise.resolve({ ...rua, street: "Rua Atual" }));
    const { result } = renderHook(() => useEnderecoEntrega(true));
    act(() => result.current.alterar("cep", "13010000"));
    await waitFor(() => expect(servicoEnderecos.consultarCep).toHaveBeenCalledWith("13010000", expect.any(AbortSignal)));
    act(() => result.current.alterar("cep", "01001000"));
    await waitFor(() => expect(result.current.endereco.street).toBe("Rua Atual"));
    await act(() => primeira.resolver({ ...rua, street: "Rua Antiga" }));
    expect(result.current.endereco.street).toBe("Rua Atual");
  });

  it("permite completar CEP genérico e declarar endereço sem número", async () => {
    vi.mocked(servicoEnderecos.consultarCep).mockResolvedValue({ ...rua, street: "", neighborhood: "" });
    const { result } = renderHook(() => useEnderecoEntrega(true));
    act(() => result.current.alterar("cep", "13010000"));
    await waitFor(() => expect(result.current.estado).toBe("parcial"));
    act(() => { result.current.alterar("street", "Estrada Municipal"); result.current.alterar("semNumero", true); });
    expect(formatarEnderecoEntrega(result.current.endereco)).toBe("Estrada Municipal, s/n, Campinas/SP, CEP 13010-000");
  });

  it("informa falha e permite endereço manual sem usar dados de uma consulta anterior", async () => {
    vi.mocked(servicoEnderecos.consultarCep).mockRejectedValue(new Error("CEP não encontrado."));
    const { result } = renderHook(() => useEnderecoEntrega(true));
    act(() => result.current.alterar("cep", "00000000"));
    await waitFor(() => expect(result.current.estado).toBe("erro"));
    expect(result.current.erro).toBe("CEP não encontrado.");
    expect(formatarEnderecoEntrega(result.current.endereco)).toBe("");
    act(() => { result.current.alterar("street", "Rua Manual"); result.current.alterar("city", "Campinas"); result.current.alterar("state", "SP"); result.current.alterar("number", "1"); });
    expect(formatarEnderecoEntrega(result.current.endereco)).toContain("Rua Manual, 1");
  });
});
