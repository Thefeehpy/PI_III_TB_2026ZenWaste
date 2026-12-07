import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { CargaCompra } from "./components/CargaCompra";
import { freteSintetico } from "@/test/fixtures/fretes";
import type { FreteDetalheDTO } from "./tipos-api";

function carga(alteracoes: Partial<FreteDetalheDTO> = {}) {
  return freteSintetico({ contratacao_compra: { situacao: "aguardando_carga", expira_em: "2099-12-01", condicoes_carga: "", contratante: "Compradora", entrega_informada: false, cotacao_publica: true, mtr: { status: "pendente", number: null, documentAvailable: false } }, ...alteracoes });
}

it("confirma com um clique usando os dados cadastrados", () => {
  const salvar = vi.fn();
  render(<CargaCompra frete={carga()} busy={false} salvar={salvar} recusar={vi.fn()} />);
  expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  expect(screen.queryByRole("spinbutton")).not.toBeInTheDocument();
  fireEvent.submit(screen.getByRole("button", { name: "Aprovar e abrir cotação" }).closest("form")!);
  expect(salvar).toHaveBeenCalledExactlyOnceWith({});
});

it("recusa com motivo curto e permite voltar antes do envio", () => {
  const recusar = vi.fn(); const salvar = vi.fn();
  render(<CargaCompra frete={carga()} busy={false} salvar={salvar} recusar={recusar} />);
  fireEvent.click(screen.getByRole("button", { name: "Recusar carga" }));
  fireEvent.change(screen.getByLabelText("Motivo da recusa"), { target: { value: "Material indisponível." } });
  fireEvent.submit(screen.getByRole("button", { name: "Confirmar recusa" }).closest("form")!);
  expect(recusar).toHaveBeenCalledExactlyOnceWith("Material indisponível.");
  expect(salvar).not.toHaveBeenCalled();
});

it("pede apenas os dados essenciais que faltam no cadastro", () => {
  const salvar = vi.fn();
  render(<CargaCompra frete={carga({ origem: "A confirmar pela vendedora", unidade: "un", peso_toneladas: null })} busy={false} salvar={salvar} recusar={vi.fn()} />);
  fireEvent.change(screen.getByLabelText("Endereço de coleta"), { target: { value: "Rua de coleta, 100" } });
  fireEvent.change(screen.getByLabelText("Peso total (toneladas)"), { target: { value: "0.020" } });
  fireEvent.submit(screen.getByRole("button", { name: "Aprovar e abrir cotação" }).closest("form")!);
  expect(salvar).toHaveBeenCalledExactlyOnceWith({ origem: "Rua de coleta, 100", peso_toneladas: "0.020" });
  expect(screen.queryByLabelText(/Cubagem/)).not.toBeInTheDocument();
});

it("oculta decisões da compradora e bloqueia cliques enquanto salva", () => {
  const { rerender } = render(<CargaCompra frete={carga({ permissoes: { gerenciar: false, registrar_retirada: false, confirmar_entrega: false } })} busy={false} salvar={vi.fn()} recusar={vi.fn()} />);
  expect(screen.queryByRole("button", { name: "Aprovar e abrir cotação" })).not.toBeInTheDocument();
  rerender(<CargaCompra frete={carga()} busy salvar={vi.fn()} recusar={vi.fn()} />);
  expect(screen.getByRole("button", { name: "Aprovando…" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Recusar carga" })).toBeDisabled();
});
