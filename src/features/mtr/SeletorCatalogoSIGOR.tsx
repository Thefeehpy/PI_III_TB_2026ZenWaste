import { useEffect, useId, useRef, useState } from "react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { operacionalMTR, type CatalogoLocal } from "./operacional-api";

export function SeletorCatalogoSIGOR({ rascunho, operacao, label, valor, descricao, residuo = "", estado = "", selecionar }: {
  rascunho:string; operacao:string; label:string; valor:string; descricao?:string;
  residuo?:string; estado?:string;
  selecionar:(codigo:string, descricao:string, capturas:Record<string,string>)=>void;
}) {
  const id=useId(), raiz=useRef<HTMLDivElement>(null);
  const [aberto,setAberto]=useState(false), [busca,setBusca]=useState(""), [pagina,setPagina]=useState(1);
  const [ativo,setAtivo]=useState(-1), [carregando,setCarregando]=useState(false), [erro,setErro]=useState("");
  const [dados,setDados]=useState<CatalogoLocal|null>(null), [retry,setRetry]=useState(0);
  useEffect(()=>{
    if(!aberto)return;
    let vigente=true;const controller=new AbortController();
    setCarregando(true);setDados(null);setErro("");setAtivo(-1);
    const timer=setTimeout(()=>{
      operacionalMTR.catalogoLocal(rascunho,operacao,busca,pagina,residuo,estado,controller.signal)
        .then(v=>{if(vigente)setDados(v);})
        .catch(()=>{if(vigente)setErro("Não foi possível carregar o catálogo. Tente novamente.");})
        .finally(()=>{if(vigente)setCarregando(false);});
    },200);
    return()=>{vigente=false;clearTimeout(timer);controller.abort();};
  },[aberto,busca,pagina,residuo,estado,rascunho,operacao,retry]);
  const itens=dados?.itens||[];
  function escolher(indice:number){
    const item=itens[indice];if(!item || carregando || !dados)return;
    selecionar(String(item.codigo),item.descricao,dados.capturas);setAberto(false);
  }
  return <div ref={raiz} className="relative min-w-0" onBlur={e=>{if(!raiz.current?.contains(e.relatedTarget))setAberto(false);}}>
    <label htmlFor={id} className="text-sm font-medium">{label}</label>
    <Input id={id} role="combobox" autoComplete="off" aria-expanded={aberto} aria-autocomplete="list"
      aria-controls={aberto?`${id}-lista`:undefined} aria-activedescendant={aberto && itens[ativo]?`${id}-${ativo}`:undefined}
      value={aberto?busca:[valor,descricao].filter(Boolean).join(" · ")}
      placeholder="Pesquisar código ou descrição"
      onFocus={()=>{setAberto(true);setPagina(1);}}
      onChange={e=>{setBusca(e.target.value);setPagina(1);setAtivo(-1);setDados(null);setAberto(true);}}
      onKeyDown={e=>{
        if(e.key==="Escape"){setAberto(false);return;}
        if(e.key==="ArrowDown" || e.key==="ArrowUp"){e.preventDefault();setAberto(true);setAtivo(a=>Math.max(0,Math.min(itens.length-1,a+(e.key==="ArrowDown"?1:-1))));}
        if(e.key==="Enter" && aberto){e.preventDefault();escolher(ativo);}
      }}/>
    {aberto && <div className="absolute z-30 mt-1 max-h-80 w-full overflow-auto rounded-xl border bg-popover p-2 text-popover-foreground shadow-lg">
      {erro?<div role="alert" className="text-sm">{erro}<Button type="button" variant="outline" onClick={()=>setRetry(v=>v+1)}>Tentar novamente</Button></div>:
        <p role="status" className="p-2 text-xs">{carregando?"Carregando catálogo…":dados?.pendencia || "Selecione um resultado. A classificação exige revisão ambiental."}</p>}
      <ul id={`${id}-lista`} role="listbox" aria-label={label}>
        {!carregando && itens.map((item,i)=><li key={String(item.codigo)}><button type="button" role="option"
          id={`${id}-${i}`} tabIndex={-1} aria-selected={String(item.codigo)===valor}
          onMouseDown={e=>e.preventDefault()} onClick={()=>escolher(i)}
          className={`w-full break-words rounded-lg p-2 text-left text-sm ${i===ativo?"bg-accent":"hover:bg-accent/60"}`}>
          <strong>{item.codigo}</strong> · {item.descricao}</button></li>)}
      </ul>
      {dados && !carregando && <div className="space-y-2 p-2 text-xs">
        {dados.fonte && <p>Fonte: {dados.fonte.origem} · {new Date(dados.fonte.criada_em).toLocaleDateString("pt-BR")}</p>}
        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" variant="outline" disabled={pagina<=1} onClick={()=>{setDados(null);setPagina(p=>p-1);}}>Anterior</Button>
          <span>Página {pagina} de {dados.paginacao.total_paginas}</span>
          <Button type="button" variant="outline" disabled={pagina>=dados.paginacao.total_paginas} onClick={()=>{setDados(null);setPagina(p=>p+1);}}>Próxima</Button>
        </div>
      </div>}
    </div>}
  </div>;
}
