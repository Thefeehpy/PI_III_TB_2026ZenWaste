import { useEffect, useState } from "react";
import { servicoEnderecos } from "@/services/servico-enderecos";
import { enderecoEntregaVazio, type EnderecoEntrega } from "@/lib/endereco-entrega";
import { normalizarCep } from "@/utils/cep";

export function useEnderecoEntrega(ativo: boolean) {
  const [endereco, setEndereco] = useState<EnderecoEntrega>(enderecoEntregaVazio);
  const [estado, setEstado] = useState<"inicial"|"buscando"|"pronto"|"parcial"|"erro">("inicial");
  const [erro, setErro] = useState("");
  const [tentativa, setTentativa] = useState(0);
  const cep = endereco.cep;
  useEffect(() => {
    if (!ativo || cep.length !== 8) { setEstado("inicial"); setErro(""); return; }
    let atual = true;
    const controle = new AbortController();
    setEstado("buscando"); setErro("");
    const timer = window.setTimeout(() => {
      void servicoEnderecos.consultarCep(cep, controle.signal).then(dados => {
        if (!atual) return;
        setEndereco(e => e.cep === cep ? { ...e, ...dados } : e);
        setEstado(dados.street ? "pronto" : "parcial");
      }).catch(causa => {
        if (!atual) return;
        setEstado("erro"); setErro(causa instanceof Error ? causa.message : "Não foi possível consultar o CEP.");
      });
    }, 300);
    return () => { atual = false; controle.abort(); window.clearTimeout(timer); };
  }, [cep, ativo, tentativa]);
  function alterar<K extends keyof EnderecoEntrega>(campo: K, valor: EnderecoEntrega[K]) {
    setEndereco(e => campo === "cep" ? { ...enderecoEntregaVazio, cep: normalizarCep(String(valor)) } : { ...e, [campo]: valor });
  }
  return { endereco, estado, erro, alterar, tentarNovamente: () => setTentativa(t => t+1) };
}
