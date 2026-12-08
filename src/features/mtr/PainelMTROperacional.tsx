import { ArrowLeft, Link2 } from "lucide-react";
import { ConexaoSIGOR } from "./ConexaoSIGOR";
import { EnvioSIGORHML } from "./EnvioSIGORHML";
import { StatusConexaoSIGOR } from "./StatusConexaoSIGOR";
import { ConferirOperacaoMTR, ParticipantesAmbientaisMTR } from "./ConferirOperacaoMTR";
import { useEffect, useRef, useState } from "react";
import { requisitar } from "@/services/cliente-http";
import { baixarDocumentoMTR, baixarPdfEnsaio } from "./documento";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { SeletorResiduo } from "./SeletorResiduo";
import { OrientacaoMTR } from "./OrientacaoMTR";
import { ResponsavelMTR } from "./ResponsavelMTR";
import { FilaMTR } from "./FilaMTR";
import { CicloManifestoMTR, descricaoEventoMTR, estadoRecebimentoMTR } from "./CicloManifestoMTR";
import { lerExclusaoMTR } from "./painel-api";
import { novaChaveMTR, resultadoIncerto, type DadosAmbientais, type ItemCatalogo, type CatalogosMTR, type ResponsavelMTR as Identificacao } from "./servico";
import { operacionalMTR as api, lerManifestoOperacional, rotuloProcessamento, type ContextoOperacional, type ManifestoOperacional, type PreparacaoControlada } from "./operacional-api";

type Pendente = { chave: string; tipo: string; rascunhoId: string | null; despachoId?: string | null };
const tipos = [["uniCodigo", "Unidade de medida"], ["claCodigo", "Classe"], ["tieCodigo", "Estado físico"], ["tiaCodigo", "Acondicionamento"], ["traCodigo", "Tratamento"]] as const;
const confirma = ["Participantes e unidade conferidos", "Quantidade e medida conferidas", "Classificação ambiental revisada", "Tratamento compatível com a destinadora revisado", "Sem armazenador temporário e sem condicionais pendentes", "Ciência do ambiente de homologação e da natureza dos dados"];
const mascara = (cnpj: string) => cnpj.length === 14 ? `${cnpj.slice(0, 2)}.***.***/****-${cnpj.slice(-2)}` : "Documento empresarial não confirmado";
const motivos: Record<string,string> = {
  CADASTRO_PRIVADO_PENDENTE:"Cadastro de vínculo ainda não configurado no servidor.",
  CNPJ_COMPLETO_NAO_CONFIRMADO:"Confirmar o CNPJ completo de 14 dígitos na CETESB, sem completar zeros automaticamente.",
  EMPRESA_NAO_IDENTIFICADA:"Empresa correspondente ainda não identificada no ambiente isolado.",
  CNPJ_CADASTRAL_DIVERGENTE:"CNPJ empresarial não corresponde ao documento informado para a unidade.",
  PESSOA_INDIVIDUAL_NAO_IDENTIFICADA:"Conferir o responsável vinculado à configuração de homologação.",
  PERMISSOES_INDIVIDUAIS_NAO_VERIFICADAS:"Conferir a representação da empresa para homologação.",
  REPRESENTACAO_NAO_COMPROVADA:"Registrar evidência de poderes de representação.",
  REVISAO_AMBIENTAL_PENDENTE:"Confirmar classificação, tratamento e aptidão ambiental para esta nova operação.",
  REFERENCIA_CONTA_PENDENTE:"Preparar a referência privada da conta no servidor.",
  EXECUTOR_PENDENTE:"Identificar o executor do backend.",
};
const mensagemPendencia=(codigo:string) => motivos[codigo] || "Conferir pendência de preparação com o responsável.";

export function PainelMTROperacional({ empresaId, empresaNome, abrirLegado }: { empresaId: string; empresaNome?: string; abrirLegado: () => void }) {
  const bucket = `zenwaste.mtr.pendente.${empresaId}`;
  const [proposta, setProposta] = useState<PreparacaoControlada | null>(null);
  const [r, setR] = useState<ManifestoOperacional | null>(null);
  const [dados, setDados] = useState<DadosAmbientais>({});
  const [contexto, setContexto] = useState<ContextoOperacional | null>(null);
  const [etapa, setEtapa] = useState(0); const [conferindo, setConferindo] = useState(true); const [conexaoAberta, setConexaoAberta] = useState(false); const foco = useRef<HTMLHeadingElement>(null);
  const navegacao = useRef<HTMLElement>(null);
  const [busy, setBusy] = useState(false); const [erro, setErro] = useState(""); const [aviso, setAviso] = useState("");
  const [pendencias, setPendencias] = useState<Record<string, string>>({}); const [reload, setReload] = useState(0);
  const [itens, setItens] = useState<ItemCatalogo[]>([]); const [catalogo, setCatalogo] = useState<CatalogosMTR | null>(null); const [busca, setBusca] = useState(""); const [buscando, setBuscando] = useState(false);
  const [identificacao, setPessoa] = useState<Identificacao | null>(null);
  const [usarContaPessoal, setUsarContaPessoal] = useState(false);
  const [checks, setChecks] = useState<boolean[]>(confirma.map(() => false));
  const [modo, setModo] = useState<"SIMULACAO" | "HOMOLOGACAO">("SIMULACAO"); const [cenario, setCenario] = useState("sucesso");
  const [pendente, setPendente] = useState<Pendente | null>(() => {
    try { const v = JSON.parse(sessionStorage.getItem(bucket) || "null"); return v && typeof v.chave === "string" && typeof v.tipo === "string" ? v : null; } catch { return null; }
  });
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("rascunho");
    if (!id) return;
    let ativo = true;
    void api.obter(id).then(v => { if (ativo) { setR(v); setDados(v.dados); setContexto(v.contexto); setConferindo(true); setEtapa(1); } }).catch(e => { if (ativo) setErro(e.message); });
    return () => { ativo = false; };
  }, []);
  // A declaração empresarial já é aceita pelo backend; o fluxo assistido pessoal continua disponível.
  const exigePessoaIndividual = usarContaPessoal;
  const pessoa = exigePessoaIndividual && identificacao?.matricula ? null : identificacao;
  const bloqueado = busy || !!pendente; const editavel = r?.estado === "RASCUNHO" && !r.despacho;
  const escolhaResponsavel = !identificacao && <Button variant="link" disabled={bloqueado} onClick={() => setUsarContaPessoal(v => !v)}>{usarContaPessoal ? "Identificar responsável pela empresa" : "Usar conta pessoal · fluxo assistido"}</Button>;
  const falha = (e: unknown) => setErro(e instanceof Error ? e.message : "Não foi possível concluir a operação.");
  function concluirExclusao(body: unknown, id: string) {
    lerExclusaoMTR(body, id);
    if (r?.id === id) { setR(null); setContexto(null); setDados({}); }
    setEtapa(0); setReload(v => v + 1); setAviso("Rascunho excluído da lista. Histórico preservado.");
  }
  async function abrirManifesto(id: string) {
    if (bloqueado) return; setBusy(true); setErro(""); setAviso("");
    try { const v = await api.obter(id); setPessoa(null); receber(v); setConferindo(true); setEtapa(v.despacho || v.revisao ? 3 : 1); }
    catch (e) { falha(e); } finally { setBusy(false); }
  }
  function receber(v: ManifestoOperacional) { setR(v); setDados(v.dados); setContexto(v.contexto); setChecks(confirma.map(() => false)); setPendencias({}); setReload(x => x + 1); }
  function guardar(v: Pendente | null) { setPendente(v); if (v) sessionStorage.setItem(bucket, JSON.stringify(v)); else sessionStorage.removeItem(bucket); }
  useEffect(() => {
    if (etapa === 0) foco.current?.focus();
    else navegacao.current?.querySelector<HTMLButtonElement>('[aria-current="step"]')?.focus();
  }, [etapa, conferindo, conexaoAberta]);
  useEffect(() => {
    const c = new AbortController(); setBuscando(true);
    const t = setTimeout(() => { void api.catalogos(busca, c.signal).then(v => { if (!c.signal.aborted) { setItens(v.residuos); setCatalogo(v); } })
      .catch(e => { if (!c.signal.aborted) falha(e); }).finally(() => { if (!c.signal.aborted) setBuscando(false); }); }, 200);
    return () => { c.abort(); clearTimeout(t); };
  }, [busca]);
  async function executar(tipo: string, acao: (chave: string) => Promise<ManifestoOperacional | Record<string, unknown>>, alvo?: string) {
    if (bloqueado) return; setBusy(true); setErro(""); setAviso(""); let p: Pendente | null = null;
    try {
      p = { chave: novaChaveMTR(), tipo, rascunhoId: alvo || r?.id || null, despachoId: r?.despacho?.id || null }; guardar(p);
      const v = await acao(p.chave);
      if (tipo === "excluir") concluirExclusao(v, p.rascunhoId!);
      else if (tipo === "solicitar") setAviso("Solicitação registrada. Não concede emissão nem executa POST governamental.");
      else { receber(lerManifestoOperacional(v)); if (tipo === "criar") { setPessoa(null); setConferindo(true); setEtapa(1); } setAviso(tipo === "emitir" || tipo === "emitir-conectado" ? "Tentativa de envio registrada. Confira o resultado confirmado pelo SIGOR; não repita o envio se estiver inconclusivo." : tipo === "simular" ? "Simulação registrada. Confira o resultado; esta ação não gera um documento da CETESB." : "Dados registrados. Confira a próxima ação indicada para este manifesto."); }
      guardar(null);
      if (tipo === "revisar") setEtapa(3);
      return v;
    } catch (e) {
      if (p && resultadoIncerto(e)) setErro("Resultado incerto. Consulte o comando original; não crie outra intenção.");
      else { guardar(null); falha(e); }
    } finally { setBusy(false); }
  }
  async function recuperar() {
    if (!pendente || busy) return; setBusy(true);
    try {
      const body = await api.recibo(pendente.chave);
      if (pendente.tipo === "excluir" && pendente.rascunhoId) concluirExclusao(body, pendente.rascunhoId);
      else if (pendente.tipo === "simular" || pendente.tipo === "emitir" || pendente.tipo === "emitir-conectado" || pendente.tipo === "solicitar") {
        if (!body || typeof body !== "object" || !pendente.rascunhoId) throw new Error("Recibo incompatível.");
        const ack = body as Record<string, unknown>;
        if ((pendente.tipo === "simular" || pendente.tipo === "emitir" || pendente.tipo === "emitir-conectado") && (ack.id !== pendente.despachoId || ack.aceito !== true || ack.emissao_real_habilitada !== false)) throw new Error("Recibo não corresponde ao despacho.");
        if (pendente.tipo === "solicitar" && (ack.concedida !== false || ack.emissao_real_habilitada !== false || !ack.escopo || typeof ack.escopo !== "object" || (ack.escopo as Record<string, unknown>).intencao_id !== pendente.despachoId)) throw new Error("Recibo não corresponde à solicitação.");
        receber(await api.obter(pendente.rascunhoId));
      } else receber(lerManifestoOperacional(body));
      if (pendente.tipo === "criar") { setPessoa(null); setConferindo(true); setEtapa(1); }
      guardar(null); setErro(""); setAviso("Resposta recuperada do servidor sem repetir o comando.");
    } catch { setErro("Ainda não foi possível confirmar o comando. Ausência de recibo não libera novo envio."); }
    finally { setBusy(false); }
  }
  async function validar() {
    if (!r || !contexto || bloqueado) return;
    // A validação precisa conferir a edição visível, não uma versão antiga salva.
    if (editavel && (JSON.stringify(dados) !== JSON.stringify(r.dados) || JSON.stringify(contexto) !== JSON.stringify(r.contexto))) {
      const salvo = await executar("salvar", k => api.salvar(r, dados, contexto, k));
      if (!salvo) return;
    }
    setBusy(true); setErro(""); setAviso("");
    try {
      const v = await api.validar(r.id); setPendencias(v.pendencias);
      if (v.valido && Object.keys(v.pendencias).length === 0) { setEtapa(2); setAviso("Dados validados. Confira a revisão e informe o responsável."); }
      else setAviso("Corrija os campos indicados para continuar.");
    }
    catch (e) { falha(e); } finally { setBusy(false); }
  }
  async function abrirProposta() {
    if(bloqueado)return;setBusy(true);setErro("");
    try {setProposta(await api.preparacao());} catch(e) {falha(e);} finally {setBusy(false);}
  }
  function exemplo() {
    if (!r || !contexto) return;
    setDados({ ...r.dados, gerador_unidade: "99001", transportador_unidade: "99001", destinador_unidade: "99001", resCodigoIbama: "000001", origem_codigo: "fixture_fase1a", marQuantidade: "2.000", uniCodigo: "9001", traCodigo: "9002", tieCodigo: "9003", tiaCodigo: "9004", claCodigo: "9005" });
    setContexto({ dados_simulados: true, fonte_catalogo: "FIXTURE FICTÍCIA LOCAL, SEM VALIDADE GOVERNAMENTAL", evidencia_participantes: "1".repeat(64), evidencia_classificacao: "2".repeat(64), licencas_ficticias_homologacao: true,
      descricoes: { uniCodigo: "FICTÍCIO · quilograma", traCodigo: "FICTÍCIO · tratamento", tieCodigo: "FICTÍCIO · sólido", tiaCodigo: "FICTÍCIO · embalagem", claCodigo: "FICTÍCIO · classe" } });
    setAviso("Exemplo fictício aplicado. Não é cadastro, licença ou classificação oficial. Salve antes de validar.");
  }
  async function registrarEvidencia(chave: "evidencia_participantes" | "evidencia_classificacao", arquivo?: File) {
    if (!arquivo || bloqueado) return;
    setBusy(true);
    setErro("");
    try {
      const bytes = await crypto.subtle.digest("SHA-256", await arquivo.arrayBuffer());
      const resumo = Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, "0")).join("");
      setContexto(atual => atual && { ...atual, [chave]: resumo });
    } catch {
      setErro("Não foi possível ler o comprovante. Selecione o arquivo novamente.");
    } finally {
      setBusy(false);
    }
  }
  function campo(nome: string, label: string) { return <label className="block text-sm" key={nome} htmlFor={`op-${nome}`}>{label}<Input id={`op-${nome}`} value={String(dados[nome] ?? "")} onChange={e => setDados(d => ({ ...d, [nome]: e.target.value }))} aria-invalid={!!pendencias[nome]} /></label>; }
  const etapaVisual = etapa === 1 && conferindo ? 0 : etapa;
  if (conexaoAberta) return <ConexaoSIGOR empresa={empresaNome || r?.empresa.razao_social || "Empresa da sessão atual"} voltar={() => setConexaoAberta(false)} />;
  return <div className="mx-auto max-w-7xl space-y-6 p-4 md:p-8 md:pt-0">
    <header className="flex flex-wrap items-center justify-between gap-5 rounded-[28px] border border-primary/20 bg-primary/10 p-6"><div><h1 ref={foco} tabIndex={-1} className="font-display text-2xl font-semibold outline-none md:text-3xl">MTR Inteligente</h1><p className="mt-2 text-sm text-muted-foreground">Confira a operação antes de preparar o manifesto.</p></div><div className="flex flex-wrap items-center gap-3"><StatusConexaoSIGOR key={`${empresaId}:${r?.dados.gerador_unidade || "geral"}`} unidade={r ? Number(r.dados.gerador_unidade || 0) : undefined} /><Button variant="outline" disabled={bloqueado} onClick={() => setConexaoAberta(true)}><Link2 className="mr-2 size-4" />Conexão SIGOR</Button><span className="rounded-lg border border-warning/50 bg-warning/10 px-3 py-2 text-sm">Homologação · ambiente de teste</span></div></header>

    {erro && <div role="alert" className="rounded-xl border border-destructive p-3 text-sm">{erro}{!pendente && <Button variant="outline" className="ml-2" onClick={() => setReload(x => x + 1)}>Atualizar dados</Button>}</div>}
    {aviso && <p role="status" className="rounded-xl bg-accent p-3 text-sm">{aviso}</p>}
    {busy && <p role="status" className="text-sm text-muted-foreground">{busy ? "Processando a operação…" : "Carregando manifestos…"}</p>}
    {pendente && <div className="rounded-xl border p-4"><p className="break-all text-sm">Operação pendente de confirmação.</p><Button disabled={busy} onClick={() => void recuperar()}>Consultar comando original</Button></div>}
    {etapa > 0 && <><nav ref={navegacao} aria-label="Jornada do manifesto" className="grid grid-cols-2 gap-2 md:grid-cols-4">{["Conferir operação", "Dados ambientais", "Revisar informações", "Emitir e acessar"].map((t, i) => <Button key={t} className={`h-auto min-h-11 justify-start gap-3 whitespace-normal rounded-xl px-3 py-3 text-left ${etapaVisual === i ? "border-primary/30 bg-primary/10 text-primary" : ""}`} variant="outline" aria-current={etapaVisual === i ? "step" : undefined} disabled={bloqueado || !r} onClick={() => { setConferindo(i === 0); setEtapa(i < 2 ? 1 : i); }}><span className="flex size-7 shrink-0 items-center justify-center rounded-full border border-current/30">{i + 1}</span>{t}</Button>)}</nav></>}
    {etapa === 1 && conferindo && r && <ConferirOperacaoMTR key={r.id} manifesto={r} bloqueado={bloqueado} continuar={() => setConferindo(false)} />}
    {etapa === 0 && <div className="space-y-4"><div className="space-y-2"><Button disabled={bloqueado} onClick={() => void executar("criar", k => api.criarParaEnvio(k))}>Novo MTR para enviar ao SIGOR</Button><p className="text-sm text-muted-foreground">Cria um rascunho independente de homologação para preencher e revisar. O envio exige confirmação na última etapa.</p></div><FilaMTR reload={reload} bloqueado={bloqueado} abrir={id => void abrirManifesto(id)} excluir={item => void executar("excluir", k => api.excluir(item, k), item.rascunho_id!)} /></div>}
    {etapa === 1 && !conferindo && r && contexto && <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]"><Card className="min-w-0 rounded-2xl"><CardHeader><CardTitle>Complete os dados ambientais</CardTitle></CardHeader><CardContent className="space-y-4"><p className="text-sm"><strong>{r.empresa.razao_social}</strong> · {mascara(r.empresa.cnpj)} · fonte: cadastro da empresa autenticada.</p><p className="text-sm text-muted-foreground">{r.frete_id ? "Pedido pago: confirme a unidade e a habilitação de cada participante. O papel de compradora não comprova habilitação como destinadora ambiental." : "Cenário independente: os três papéis usam a mesma empresa/unidade, por escolha explícita. Isso não comprova habilitação SIGOR."}</p><fieldset disabled={bloqueado || !editavel} className="space-y-4">
      <details className="rounded-xl border p-4"><summary className="cursor-pointer text-sm font-medium">Unidades e identificação dos participantes</summary><div className="mt-4">{r.frete_id ? <div className="grid gap-3 md:grid-cols-3">{([ ["gerador", "Geradora"], ["transportador", "Transportadora"], ["destinador", "Destinadora"] ] as const).map(([prefixo, nome]) => <div key={prefixo} className="space-y-3 rounded-xl border p-3">{campo(`${prefixo}_cnpj`, `${nome} · CNPJ`)}{campo(`${prefixo}_unidade`, `${nome} · unidade SIGOR`)}</div>)}</div> : <>
      <div className="grid gap-3 md:grid-cols-3">{["Geradora", "Transportadora", "Destinadora"].map(p => <label key={p} className="text-sm">{p}<select aria-label={p} className="mt-1 min-h-10 w-full rounded-lg border bg-background p-2"><option>{r.empresa.razao_social} · mesma empresa</option></select></label>)}</div>
      <label className="block text-sm">Unidade SIGOR dos três papéis<Input value={String(dados.gerador_unidade || "")} onChange={e => setDados(d => ({ ...d, gerador_unidade: e.target.value, transportador_unidade: e.target.value, destinador_unidade: e.target.value }))} /></label>
      </>}</div></details>
      <SeletorResiduo valor={String(dados.resCodigoIbama || "")} itens={itens} carregando={buscando} buscar={setBusca} selecionar={v => setDados(d => ({ ...d, resCodigoIbama: String(v.codigo), origem_codigo: v.origem || "" }))} />
      {campo("marQuantidade", "Quantidade expedida · decimal, sem conversão automática")}
      <div className="grid gap-4 sm:grid-cols-2">{tipos.map(([k, nome]) => {
        const fonte = ({ uniCodigo: "unidades", traCodigo: "tratamentos", tieCodigo: "estados", tiaCodigo: "acondicionamentos", claCodigo: "classes" } as const)[k];
        const opcoes = contexto.dados_simulados ? catalogo?.[fonte] || [] : [];
        return <div key={k} className="min-w-0 space-y-2"><label htmlFor={`catalogo-${k}`} className="text-sm font-medium">{nome}</label><select id={`catalogo-${k}`} className="h-11 w-full rounded-lg border bg-background px-3 text-sm" value={String(dados[k] || "")} disabled={!opcoes.length} onChange={e => { const item = opcoes.find(o => String(o.codigo) === e.target.value); if (item) { setDados(d => ({ ...d, [k]: String(item.codigo) })); setContexto(c => c && { ...c, descricoes: { ...c.descricoes, [k]: item.descricao } }); } }}><option value="">Selecione</option>{dados[k] && !opcoes.some(o => String(o.codigo) === String(dados[k])) && <option value={String(dados[k])}>{contexto.descricoes[k] || "Referência informada"}</option>}{opcoes.map(o => <option key={String(o.codigo)} value={String(o.codigo)}>{o.descricao}</option>)}</select><details className="rounded-lg border p-3"><summary className="cursor-pointer text-xs text-muted-foreground">Conferir código e fonte</summary><div className="mt-3 space-y-2">{campo(k, `${nome} · código`)}<label className="block text-sm">{nome} · descrição da fonte<Input value={contexto.descricoes[k] || ""} onChange={e => setContexto(c => c && { ...c, descricoes: { ...c.descricoes, [k]: e.target.value } })} /></label></div></details></div>;
      })}</div>
      {!contexto.dados_simulados && <p className="text-xs leading-5 text-muted-foreground">Seletores dependem de catálogos verificados para esta operação. Confira códigos e fontes enquanto essa referência não estiver disponível.</p>}

      <p className="text-sm text-muted-foreground">Os 895 códigos fornecidos pelo operador são referência, não classificação aprovada. Descrições e relações dos demais códigos exigem fonte e revisão ambiental.</p>
      <details className="rounded-xl border p-4"><summary className="cursor-pointer text-sm font-medium">Comprovantes e origem das informações</summary><div className="mt-4 space-y-4">      <label className="block text-sm">Natureza dos dados<select className="mt-1 min-h-10 w-full rounded-lg border bg-background p-2" value={contexto.dados_simulados ? "teste" : "operador"} onChange={e => setContexto(c => c ? { ...c, dados_simulados: e.target.value === "teste" } : c)}><option value="teste">Dados fictícios para teste local</option><option value="operador">Dados de homologação declarados pelo operador</option></select></label>
      <Button type="button" variant="outline" onClick={exemplo}>Preencher exemplo fictício</Button>
      <label className="block text-sm">Fonte dos códigos<Input value={contexto.fonte_catalogo} onChange={e => setContexto(c => c && { ...c, fonte_catalogo: e.target.value })} /></label>
      {([["evidencia_participantes", "Comprovante dos participantes"], ["evidencia_classificacao", "Comprovante da classificação"]] as const).map(([chave, rotulo]) => <label key={chave} className="block text-sm">{rotulo}<Input type="file" aria-label={rotulo} onChange={e => void registrarEvidencia(chave, e.target.files?.[0])} /><span className="text-muted-foreground">{contexto[chave] ? "Comprovante registrado" : "Comprovante pendente"}</span></label>)}
      <label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={contexto.licencas_ficticias_homologacao} onChange={e => setContexto(c => c ? { ...c, licencas_ficticias_homologacao: e.target.checked } : c)} />Licenças informadas são fictícias e exclusivas de homologação; não apresentá-las como licenças de produção.</label>
</div></details>
      <Button variant="outline" disabled={bloqueado} onClick={() => void executar("salvar", k => api.salvar(r, dados, contexto, k))}>Salvar dados</Button>
    </fieldset><Button disabled={bloqueado} onClick={() => void validar()}>{busy ? "Validando…" : "Validar e continuar"}</Button>{Object.entries(pendencias).map(([k, msg]) => <p key={k} className="text-sm text-destructive" role="alert">{k}: {msg}</p>)}{!editavel && <p className="text-sm">Revisão aprovada. Os dados ficam disponíveis para consulta.</p>}</CardContent></Card><ParticipantesAmbientaisMTR manifesto={{ ...r, dados }} /></div>}
    {etapa === 2 && r && <Card><CardHeader><CardTitle>Revisão do MTR</CardTitle></CardHeader><CardContent className="space-y-4"><dl className="grid gap-3 text-sm md:grid-cols-3">{([ ["gerador", "Geradora"], ["transportador", "Transportadora"], ["destinador", "Destinadora"] ] as const).map(([prefixo, nome]) => <div key={prefixo} className="rounded-xl border p-3"><dt className="font-medium">{nome}</dt><dd>{mascara(String(r.dados[`${prefixo}_cnpj`] || "")) || "CNPJ pendente"} · unidade {String(r.dados[`${prefixo}_unidade`] || "pendente")}</dd></div>)}</dl><p className="text-sm">Resíduo {r.dados.resCodigoIbama || "pendente"} · quantidade {r.dados.marQuantidade || "pendente"}. Origem: {String(r.dados.origem_codigo || "não informada")}.</p><dl className="grid gap-2 text-sm md:grid-cols-2">{tipos.map(([k, nome]) => <div key={k}><dt className="font-medium">{nome}</dt><dd>{r.dados[k] || "pendente"} · {r.contexto.descricoes[k] || "descrição pendente"}</dd></div>)}</dl><p role="note" className="rounded-xl bg-warning/10 p-3 text-sm">Revise expressamente a compatibilidade entre classe e tratamento, inclusive Classe II B / Aterro Classe I. O sucesso histórico não aprova uma nova carga.</p>
      {!r.revisao && <>{escolhaResponsavel}<ResponsavelMTR individual={exigePessoaIndividual} pessoa={pessoa} disabled={bloqueado} registrar={p => { setPessoa(p); setErro(""); }} falha={falha} /></>}
      <fieldset disabled={bloqueado || !!r.revisao} className="space-y-2">{confirma.map((t, i) => <label key={t} className="flex gap-2 text-sm"><input type="checkbox" checked={checks[i]} onChange={e => setChecks(c => c.map((v, j) => j === i ? e.target.checked : v))} />{t}</label>)}</fieldset>
      {r.revisao ? <div className="text-sm"><p>Revisão aprovada por {r.revisao.responsavel}{r.revisao.responsavel_matricula && ` · RE/matrícula ${r.revisao.responsavel_matricula}`}</p></div> : <Button disabled={bloqueado || !pessoa || !checks.every(Boolean)} onClick={() => pessoa && void executar("revisar", k => api.revisar(r, k, pessoa.token))}>Aprovar revisão e continuar</Button>}
      <Button variant="outline" disabled={busy} onClick={() => setEtapa(3)}>Ver emissão e documento</Button>
    </CardContent></Card>}
    {etapa === 3 && r && <Card><CardHeader><CardTitle>Emissão e documento</CardTitle></CardHeader><CardContent className="space-y-4"><p className="font-medium">{rotuloProcessamento(r)}</p>{!pessoa && <>{escolhaResponsavel}<ResponsavelMTR individual={exigePessoaIndividual} pessoa={pessoa} disabled={bloqueado} registrar={setPessoa} falha={falha} /></>}
      {!r.despacho && <details open={r.contexto.dados_simulados} className="space-y-3 rounded-xl border p-4"><summary className="cursor-pointer text-sm font-medium">Simulação local e preparação assistida</summary><label className="block text-sm">Finalidade da preparação<select className="mt-1 min-h-10 w-full rounded-lg border bg-background p-2" value={modo} onChange={e => setModo(e.target.value as "SIMULACAO" | "HOMOLOGACAO")}><option value="SIMULACAO">Simulação local sem envio à CETESB</option><option value="HOMOLOGACAO" disabled={r.contexto.dados_simulados}>Preparação de homologação · sem envio</option></select></label><Button disabled={bloqueado || !pessoa || !r.revisao} onClick={() => pessoa && void executar("preparar", k => api.preparar(r, modo, k, pessoa.token))}>Preparar emissão para conferência</Button></details>}
      {r.despacho && <><dl className="space-y-2 text-sm"><div><dt>Referência ZenWaste</dt><dd className="break-all font-mono">{r.despacho.referencia}</dd></div><div><dt>Origem do resultado</dt><dd>{r.despacho.simulado ? "Simulação local" : "SIGOR de homologação"}</dd></div><div><dt>Iniciativas registradas</dt><dd>{r.despacho.tentativas} / 1</dd></div></dl>
      {r.despacho.simulado && <><label className="block text-sm">Cenário local<select className="mt-1 min-h-10 w-full rounded-lg border bg-background p-2" value={cenario} onChange={e => setCenario(e.target.value)} disabled={bloqueado || r.despacho.tentativas > 0}><option value="sucesso">Resposta positiva simulada</option><option value="rejeicao">Rejeição simulada</option><option value="timeout">Timeout simulado</option></select></label><Button disabled={bloqueado || !pessoa || r.despacho.tentativas > 0} onClick={() => pessoa && void executar("simular", k => api.simular(r, cenario, k, pessoa.token))}>Testar emissão sem enviar à CETESB</Button></>}
      {!r.despacho.simulado && !r.despacho.envio_interface_hml && r.despacho.estado === "PREPARADA" && <Button disabled={bloqueado || !pessoa || r.despacho.tentativas > 0} onClick={() => pessoa && void executar("solicitar", k => api.solicitar(r, k, pessoa.token))}>Solicitar autorização específica · sem envio</Button>}
      {r.emissao_real_habilitada && r.despacho.emissao_real_habilitada && !r.despacho.simulado && r.despacho.estado === "PREPARADA" && <Button disabled={bloqueado || !pessoa || r.despacho.tentativas!==0} onClick={() => pessoa && window.confirm("Confirma o envio ao SIGOR de homologação para este manifesto?") && void executar("emitir", k => api.emitir(r,k,pessoa.token))}>Emitir MTR de homologação na CETESB</Button>}
      {r.despacho.estado === "PREPARADA" && !r.despacho.simulado && !r.despacho.envio_interface_hml && <p className="text-sm">{r.emissao_real_habilitada ? "Revise os dados antes de enviar ao SIGOR de homologação." : "Aguardando autorização para envio ao SIGOR."}</p>}{r.despacho.emissao_oficial && (r.despacho.homologacao_ensaio ? <div><p>Número SIGOR em HOMOLOGAÇÃO — ENSAIO: {r.despacho.numero_oficial}</p><p className="text-sm">Origem e aptidão simuladas. O ensaio não comprova licença ambiental.</p></div> : <p>Número SIGOR confirmado: {r.despacho.numero_oficial}</p>)}
      <p className="text-sm text-muted-foreground">{r.documento.motivo}</p>
      {!r.frete_id && r.despacho.homologacao_ensaio && r.despacho.emissao_oficial && <>
        <p className="text-sm">{estadoRecebimentoMTR(r)} A destinadora autorizada acompanha a consulta e o recebimento no terminal assistido.</p>
        {r.documento.consulta && <p className="text-sm">Consulta SIGOR: {r.documento.consulta === "CONFERIDA" ? "correspondência conferida" : r.documento.consulta === "INCONCLUSIVA" ? "resultado inconclusivo" : "aguardando consulta autorizada"}</p>}
        {r.documento.disponivel && r.despacho.numero_oficial && <Button variant="outline" disabled={!pessoa || busy} onClick={() => pessoa && r.despacho?.numero_oficial && void baixarPdfEnsaio(r.despacho.id, r.despacho.numero_oficial, pessoa.token).catch(falha)}>Baixar PDF do ensaio HML</Button>}
      </>}
      {r.frete_id && r.despacho.emissao_oficial && <div className="flex flex-wrap gap-3"><Button disabled={bloqueado || !pessoa} onClick={async () => { if (!pessoa) return; setBusy(true); setErro(""); try { await requisitar(`/mtr/fretes/${r.frete_id}/documento/`, { method: "POST", headers: { "X-MTR-Actor-Token": pessoa.token }, body: "{}" }); receber(await api.obter(r.id)); } catch(e) { falha(e); } finally { setBusy(false); } }}>Recuperar PDF da CETESB</Button>{r.documento.disponivel && <Button variant="outline" onClick={() => void baixarDocumentoMTR(r.frete_id!).catch(falha)}>Baixar MTR de homologação</Button>}</div>}</>}
      <EnvioSIGORHML r={r} pessoa={pessoa} bloqueado={bloqueado} executar={executar} atualizar={receber} falha={falha} conectar={() => setConexaoAberta(true)} iniciarHomologacao={() => void executar("criar", k => api.criarParaEnvio(k))} />
      <Button variant="outline" disabled={busy} onClick={() => { setBusy(true); void api.obter(r.id).then(receber).catch(falha).finally(() => setBusy(false)); }}>Atualizar resultado e histórico</Button>
      <details><summary className="cursor-pointer text-sm font-medium">Histórico do manifesto</summary><ul className="mt-3 space-y-2 text-sm">{[...r.eventos.map(e => ({ ...e, responsavel: e.detalhes?.responsavel })), ...(r.despacho?.historico || []).map(e => ({ ...e, responsavel: undefined }))].map(e => <li key={e.id}>{new Date(e.criado_em).toLocaleString("pt-BR")} · {descricaoEventoMTR(e.acao)}{e.responsavel && <span className="block text-muted-foreground">{e.responsavel.nome}{e.responsavel.matricula && ` · RE/matrícula ${e.responsavel.matricula}`}</span>}</li>)}</ul></details>
    </CardContent></Card>}
    {etapa > 0 && <Button variant="ghost" disabled={bloqueado} onClick={() => setEtapa(0)}><ArrowLeft className="mr-2 size-4" />Voltar aos manifestos</Button>}
    {r && etapa > 0 && <details className="rounded-xl border px-4 py-3"><summary className="cursor-pointer text-sm font-medium">Situação e acompanhamento do manifesto</summary><div className="mt-3"><CicloManifestoMTR manifesto={r} /></div></details>}
    {etapa === 0 && <div className="space-y-3"><OrientacaoMTR />
    <details className="rounded-xl border border-border p-4"><summary className="cursor-pointer text-sm font-medium">Ferramentas de homologação e testes</summary><p className="mt-3 text-sm text-muted-foreground">Use somente para testar cenários independentes de uma compra. Os MTRs dos pedidos com frete são criados após o pagamento e aparecem na lista de manifestos.</p><div className="mt-3 flex flex-wrap gap-3"><Button variant="outline" disabled={bloqueado} onClick={() => void executar("criar", k => api.criar(k))}>Novo MTR de simulação local</Button><Button variant="outline" disabled={bloqueado} onClick={() => void abrirProposta()}>Revisar cenário proposto</Button><Button variant="outline" disabled={bloqueado} onClick={abrirLegado}>Operações vinculadas a frete</Button></div>
    {proposta && <Card><CardHeader><CardTitle>Candidato MTR-05B · revisão pendente</CardTitle></CardHeader><CardContent className="space-y-3 text-sm">
      <p>{proposta.aviso}</p><p>Unidade proposta: {proposta.unidade_proposta ?? "configuração pendente"}. Vínculo efetivado: {proposta.unidade_vinculada ?? "não disponível"}.</p>
      <p>Resíduo {proposta.dados.resCodigoIbama} · {proposta.dados.marQuantidade} toneladas, conforme declaração do operador.</p>
      <dl className="grid gap-2 md:grid-cols-2">{tipos.map(([k,nome]) => <div key={k}><dt className="font-medium">{nome} · {proposta.dados[k]}</dt><dd>{proposta.descricoes[k]}</dd></div>)}</dl>
      <p>Responsável: {proposta.responsavel || "identificação e representação pendentes"}.</p>
      {proposta.pendencias.length>0 && <ul className="list-inside list-disc">{proposta.pendencias.map(p => <li key={p}>{mensagemPendencia(p)}</li>)}</ul>}
      <p>Uma proposta de cenário não é intenção aprovada nem autorização de emissão. A empresa demonstrativa não será usada como identidade da conta SIGOR.</p>
      <Button disabled={bloqueado || !proposta.pode_criar_candidato} onClick={() => void executar("criar",k => api.criarCandidato(k))}>Criar rascunho candidato</Button>
    </CardContent></Card>}</details>
    </div>}
  </div>;
}
