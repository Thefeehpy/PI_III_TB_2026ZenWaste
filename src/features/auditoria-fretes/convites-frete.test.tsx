import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { ConvitesFrete } from "./components/ConvitesFrete";
import { freteSintetico } from "@/test/fixtures/fretes";

it("seleciona empresas cadastradas e mantém a seleção quando o envio falha", async () => {
  const enviar = vi.fn().mockResolvedValueOnce(null).mockResolvedValue(freteSintetico());
  const consultar = vi.fn().mockResolvedValue({ resultados: [{ id: 3, razao_social: "Transportadora real" }], paginacao: { pagina: 1, total_paginas: 1, total: 1, tamanho_pagina: 20 } });
  render(<ConvitesFrete frete={freteSintetico()} podeConvidar executando={false} consultar={consultar} enviar={enviar} />);
  fireEvent.focus(screen.getByRole("combobox")); fireEvent.click(await screen.findByRole("option"));
  fireEvent.click(screen.getByRole("button", { name: "Enviar convites" }));
  await waitFor(() => expect(enviar).toHaveBeenCalledWith([3]));
  expect(screen.getByRole("button", { name: "Remover Transportadora real" })).toBeInTheDocument();
  expect(screen.queryByText(/Convites confirmados/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Enviar convites" }));
  await screen.findByText(/Convites confirmados/);
  expect(screen.getByRole("button", { name: "Enviar convites" })).toBeDisabled();
});
