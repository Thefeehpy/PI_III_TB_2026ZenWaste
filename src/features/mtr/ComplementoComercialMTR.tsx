import { Input } from "@/components/ui/input";
import type { DadosAmbientais } from "./servico";
import type { ContextoOperacional, ManifestoOperacional } from "./operacional-api";
import { SeletorCatalogoSIGOR } from "./SeletorCatalogoSIGOR";

const campos = [
  ["empresa_vendedora", "Vendedora / geradora presumida"], ["cnpj_vendedora", "CNPJ da vendedora"],
  ["empresa_compradora", "Compradora comercial"], ["cnpj_compradora", "CNPJ da compradora"],
  ["empresa_transportadora", "Transportadora contratada"], ["cnpj_transportadora", "CNPJ da transportadora"],
  ["material_comercial", "Material da remessa"], ["descricao_negociada", "Descrição negociada"],
  ["categoria_comercial", "Categoria comercial"], ["quantidade_remessa", "Quantidade da remessa"],
  ["unidade_comercial", "Unidade comercial"], ["origem_comercial", "Origem da remessa"],
  ["destino_comercial", "Destino da remessa"],
] as const;
const codigos = [
  ["residuos", "resCodigoIbama", "Resíduo"], ["unidades-medida", "uniCodigo", "Unidade ambiental"],
  ["estados-fisicos", "tieCodigo", "Estado físico"], ["classes", "claCodigo", "Classe"],
  ["acondicionamentos", "tiaCodigo", "Acondicionamento"], ["tratamentos", "traCodigo", "Tratamento"],
] as const;
const pendenciasQuantidade: Record<string, string> = {
  EQUIVALENCIA_DESCONHECIDA: "Ainda não há equivalência verificada para as unidades informadas.",
  DIMENSOES_INCOMPATIVEIS: "As unidades comercial e ambiental medem grandezas diferentes.",
  QUANTIDADE_DIVERGENTE: "A quantidade ambiental normalizada difere da remessa.",
  CAPACIDADE_DIVERGENTE: "A massa ambiental excede a massa declarada para o frete.",
};

export function ComplementoComercialMTR({ manifesto, dados, contexto, alterar }: {
  manifesto:ManifestoOperacional; dados:DadosAmbientais; contexto:ContextoOperacional;
  alterar:(dados:DadosAmbientais, contexto:ContextoOperacional)=>void;
}) {
  const fonte=manifesto.preenchimento;
  if(!fonte)return null;
  const quantidadeSalva = dados.marQuantidade === manifesto.dados.marQuantidade && dados.uniCodigo === manifesto.dados.uniCodigo;
  const divergente = quantidadeSalva && fonte.divergencia_quantidade;
  function codigo(campo:string, valor:string, descricao:string, capturas:Record<string,string>) {
    const novos={...dados,[campo]:valor};
    const refs={...contexto.capturas_catalogos,...capturas};
    const descricoes={...contexto.descricoes,[campo]:descricao};
    // Uma mudanca de residuo/estado exige nova selecao da relacao dependente.
    if(campo==="resCodigoIbama" && dados.resCodigoIbama!==valor) {
      novos.claCodigo="";delete refs.classes;delete refs["classes-por-residuo"];delete descricoes.claCodigo;
    }
    if(campo==="tieCodigo" && dados.tieCodigo!==valor) {
      novos.tiaCodigo="";delete refs.acondicionamentos;delete refs["acondicionamentos-por-estado"];delete descricoes.tiaCodigo;
    }
    if(campo==="resCodigoIbama")novos.origem_codigo="captura_sigor";
    alterar(novos,{...contexto,descricoes,capturas_catalogos:refs});
  }
  return <div className="space-y-5">
    <section aria-label="Dados comerciais recuperados" className="rounded-xl border p-4">
      <h2 className="font-semibold">Dados recuperados do pedido e do frete</h2>
      <p className="mt-1 text-sm text-muted-foreground">Consulta ao backend. Para corrigir estes dados, revise o cadastro comercial de origem.</p>
      <dl className="mt-3 grid min-w-0 gap-3 text-sm md:grid-cols-2">
        {campos.map(([chave,nome])=>{
          const item=fonte.campos_comerciais.find(c=>c.campo===chave);
          return <div key={chave} className={item?.valor==null?"rounded-lg border border-warning p-2":"min-w-0"}>
            <dt className="font-medium">{nome}</dt><dd className="break-words">{item?.valor ?? "Não cadastrado"}
              <small className="block text-muted-foreground">Fonte: {item?.fonte || "indisponível"}</small>
            </dd></div>;
        })}
      </dl>
    </section>
    <section aria-label="Participantes ambientais" className="space-y-3">
      <h2 className="font-semibold">Complementação ambiental</h2>
      <p className="text-sm text-muted-foreground">A compradora aparece como referência comercial. Ela só pode ser destinadora após cadastro ambiental e conferência. Reaproveitar um vínculo não dispensa a revisão desta remessa.</p>
      <div className="grid gap-3 md:grid-cols-3">
        {([["GERADOR","gerador","Unidade geradora"],["TRANSPORTADOR","transportador","Unidade transportadora"],["DESTINADOR","destinador","Unidade destinadora"]] as const).map(([papel,prefixo,label])=>{
          const itens=fonte.vinculos_disponiveis.filter(v=>v.papel===papel);
          const valor=contexto.vinculos_reutilizados?.[papel] || "";
          return <label key={papel} className={valor?"block text-sm":"block rounded-xl border border-warning p-3 text-sm"}>
            {label}<select className="mt-1 min-h-10 w-full rounded-lg border bg-background p-2" value={valor}
              onChange={e=>{
                const v=itens.find(v=>v.id===e.target.value);
                if(!v)return;
                alterar({...dados,[prefixo+"_cnpj"]:v.cpf_cnpj,[prefixo+"_unidade"]:String(v.unidade)},
                  {...contexto,vinculos_reutilizados:{...contexto.vinculos_reutilizados,[papel]:v.id}});
              }}>
              <option value="" disabled>Selecione um cadastro ambiental</option>
              {itens.map(v=><option key={v.id} value={v.id}>{v.cpf_cnpj} · unidade {v.unidade}</option>)}
            </select>
            <small className="mt-1 block text-muted-foreground">{valor?"Fonte: vínculo ambiental com evidência registrada.":itens.length?"Confirme a unidade apropriada.":"Cadastro ambiental com evidência pendente. Não será inventada uma unidade SIGOR."}</small>
          </label>;
        })}
      </div>
    </section>
    <div className="grid gap-4 md:grid-cols-2">
      {codigos.map(([operacao,campo,label])=><div key={campo} className={dados[campo]?"min-w-0":"min-w-0 rounded-xl border border-warning p-3"}>
        <SeletorCatalogoSIGOR rascunho={manifesto.id} operacao={operacao} label={label}
          valor={String(dados[campo] || "")} descricao={contexto.descricoes[campo]}
          residuo={String(dados.resCodigoIbama || "")} estado={String(dados.tieCodigo || "")}
          selecionar={(valor,descricao,refs)=>codigo(campo,valor,descricao,refs)} />
      </div>)}
    </div>
    <label className="block text-sm">Quantidade ambiental · confirmar na revisão
      <Input value={String(dados.marQuantidade || "")} onChange={e=>alterar({...dados,marQuantidade:e.target.value},contexto)} />
      <small className="block text-muted-foreground">Sugestão: quantidade da remessa. Não representa pesagem comprovada. A unidade SIGOR exige seleção e conferência, sem conversão automática.</small>
    </label>
    {(divergente || !quantidadeSalva || contexto.justificativa_quantidade) && <label className={divergente ? "block rounded-xl border border-warning p-3 text-sm" : "block text-sm"}>Justificativa para divergência de quantidade ou unidade
      <Input maxLength={1000} value={contexto.justificativa_quantidade || ""}
        onChange={e=>alterar(dados,{...contexto,justificativa_quantidade:e.target.value})} />
      <small className="block text-muted-foreground">{divergente && pendenciasQuantidade[fonte.situacao_quantidade ?? ""]} O backend confere a equivalência. Divergências exigem justificativa e confirmação na revisão, além de regularização antes da emissão.</small>
    </label>}
    {Object.values(fonte.pendencias).map(msg=><p key={msg} role="alert" className="text-sm text-destructive">{msg}</p>)}
  </div>;
}
