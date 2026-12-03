import { ErroApi, requisitar } from "@/services/cliente-http";
import { ErroCheckout, type TransporteCheckout } from "./contrato";

export const transporteCheckoutApi: TransporteCheckout = async ({ metodo, caminho, signal, cabecalhos, corpo }) => {
  try {
    return await requisitar(caminho, {
      method: metodo,
      headers: cabecalhos,
      body: corpo ? JSON.stringify(corpo) : undefined,
      signal,
      cache: "no-store",
      redirect: "error",
    });
  } catch (erro) {
    if (erro instanceof ErroApi) throw new ErroCheckout(erro.codigo ?? "API_INDISPONIVEL", erro.status);
    throw erro;
  }
};
