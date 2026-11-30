import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { AssistenteCompra } from "./AssistenteCompra";
import { requisitar } from "@/services/cliente-http";

vi.mock("@/services/cliente-http", () => ({ requisitar: vi.fn(), EVENTO_SESSAO_ALTERADA: "zenwaste:sessao-alterada" }));
vi.mock("@/components/WasteCard", () => ({ WasteCard: ({ item }: { item: { name: string } }) => <p>{item.name}</p> }));
beforeEach(() => vi.resetAllMocks());

it("envia o pedido e mostra custo calculado, pendências e perguntas", async () => {
  vi.mocked(requisitar).mockResolvedValue({
    intent: { materials: ["plástico"], quantity: "500", unit: "kg", budget: "2000", requirements: ["fabricar vasos"] },
    message: "Compare as opções", questions: ["Qual composição do material você precisa?"],
    recommendations: [{ item: { id: "1", name: "Plástico anunciado", unit: "kg" }, requestedQuantity: "500", materialCost: "1400", reason: "Quantidade atende", pending: ["Confirmar com o vendedor: fabricar vasos"] }],
  });
  render(<AssistenteCompra />);
  fireEvent.change(screen.getByLabelText("Pedido para o assistente de compra"), { target: { value: "Preciso de 500 kg de plástico" } });
  fireEvent.click(screen.getByRole("button", { name: "Encontrar opções com IA" }));
  expect(await screen.findByText("Plástico anunciado")).toBeInTheDocument();
  expect(screen.getByText(/Material: R\$/)).toHaveTextContent("1.400,00");
  expect(screen.getByText("Confirmar com o vendedor: fabricar vasos")).toBeInTheDocument();
  expect(screen.getByText("Qual composição do material você precisa?")).toBeInTheDocument();
  expect(screen.queryByText(/frete|entrega/i)).not.toBeInTheDocument();
  expect(requisitar).toHaveBeenCalledWith("/marketplace/assistant/", expect.objectContaining({ method: "POST", body: JSON.stringify({ message: "Preciso de 500 kg de plástico" }) }));
});

it("mostra falha e permite tentar novamente", async () => {
  vi.mocked(requisitar).mockRejectedValue(new Error("Assistente indisponível"));
  render(<AssistenteCompra />);
  fireEvent.change(screen.getByLabelText("Pedido para o assistente de compra"), { target: { value: "Preciso de 500 kg de plástico" } });
  fireEvent.click(screen.getByRole("button", { name: "Encontrar opções com IA" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Assistente indisponível");
  expect(screen.getByRole("button", { name: "Encontrar opções com IA" })).toBeEnabled();
});
