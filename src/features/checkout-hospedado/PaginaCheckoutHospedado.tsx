import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, Route, Routes, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowRight, CheckCircle2, Clock3, ExternalLink, FlaskConical, LockKeyhole, Package, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { ThemeToggle } from "@/components/theme-toggle";
import { CheckoutShell, PaymentPanel } from "@/components/payment/CheckoutUI";
import { useAuth } from "@/contexts/AuthContext";
import { formatMoney, formatQuantity } from "@/lib/payment";
import { criarClienteCheckout, destinoCheckout, situacaoPagamento, type ClienteCheckout } from "./cliente";
import { modoCheckoutConectado, permiteConectado, permiteDemo, type CenarioDemo } from "./contrato";
import { limparIntencaoDemo } from "./intencao";
import { transporteCheckoutApi } from "./transporte-api";
import { mensagemCheckout, useCheckoutHospedado } from "./use-checkout";

const raiz = "/checkout/hospedado";
const select = "mt-2 h-11 w-full rounded-lg border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
const passos = ["Revisão", "Checkout", "Status"] as const;
const caminhoPedido = (empresa: string, status = false) => `${raiz}/pedido/pedido-demo-fin04${status ? "/status" : ""}?demo=${empresa}`;
const cenarios: Array<[CenarioDemo, string]> = [["normal", "Fluxo normal"], ["resposta_perdida", "Resposta perdida · recuperação por consulta"],
  ["sem_id", "Resposta perdida · ainda sem ID"], ["conflito", "Conflito de revisão"], ["expirado", "Sessão expirada"],
  ["indisponivel", "Serviço indisponível"], ["url_invalida", "Endereço de checkout inválido"]];

function Aviso({ titulo, children, erro = false }: { titulo: string; children: ReactNode; erro?: boolean }) {
  return <div role={erro ? "alert" : "status"} className={`rounded-xl border p-5 ${erro ? "border-destructive/40" : "bg-muted/30"}`}>
    <h2 className="font-semibold">{titulo}</h2><div className="mt-2 space-y-3 text-sm leading-relaxed text-muted-foreground">{children}</div></div>;
}
function AvisoDemo() {
  return <div className="mb-6 flex gap-3 rounded-xl border-2 border-amber-500/50 bg-amber-50 p-4 text-sm text-amber-950 dark:bg-amber-950/20 dark:text-amber-100">
    <FlaskConical className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true"/><div><strong>Demonstração · dados fictícios</strong>
    <p className="mt-1">Serviço e checkout simulados neste navegador. Não há cobrança, reserva ou pagamento real.</p></div></div>;
}
function AcessoConectado() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [pedido, definirPedido] = useState("");
  const modo = modoCheckoutConectado();
  return <PaymentPanel title="Consultar pedido" icon={<LockKeyhole className="h-5 w-5" aria-hidden="true"/>}>
    {auth.isLoading ? <p role="status">Validando sessão…</p> : auth.sessionStatus === "unavailable" ?
      <Aviso titulo="Sessão indisponível" erro>
        <Button variant="outline" onClick={() => void auth.retrySession()}>Consultar sessão novamente</Button>
      </Aviso> : !auth.isAuthenticated ?
      <Button asChild><Link to="/login" state={{ from: raiz }}>Entrar com a empresa compradora</Link></Button> :
      <form className="space-y-4" onSubmit={event => {
        event.preventDefault();
        navigate(`${raiz}/pedido/${encodeURIComponent(pedido.trim().toLowerCase())}`);
      }}>
        <p className="text-sm text-muted-foreground">{auth.user?.razaoSocial} · {modo === "ASAAS_PIX_SANDBOX" ? "Pix Asaas em sandbox" : "checkout MOCK local"}</p>
        <label className="block text-sm" htmlFor="pedido-hospedado">Identificador do pedido</label>
        <input id="pedido-hospedado" className={select} required pattern="[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
          value={pedido} onChange={event => definirPedido(event.target.value)} autoComplete="off"/>
        <Button type="submit" className="min-h-11 w-full">Revisar pedido</Button>
      </form>}
  </PaymentPanel>;
}

function Entrada() {
  const [empresa, mudarEmpresa] = useState("A"), [cenario, mudarCenario] = useState<CenarioDemo>("normal");
  const [ocupada, ocupar] = useState(false), [erro, definirErro] = useState("");
  const navigate = useNavigate();
  const abrir = async () => {
    if (ocupada) return;
    ocupar(true);
    try {
      if (import.meta.env.DEV || import.meta.env.MODE === "test") {
        const demo = await import("./demonstracao");
        demo.iniciarDemo(empresa, cenario); limparIntencaoDemo(empresa, demo.PEDIDO_DEMO);
        navigate(caminhoPedido(empresa));
      }
    } catch { definirErro("Não foi possível abrir a demonstração. Verifique o armazenamento local do navegador."); }
    finally { ocupar(false); }
  };
  return <CheckoutShell step={1} steps={passos} title="Checkout hospedado" description="Revise o material, continue no checkout e acompanhe a confirmação." backTo={raiz} backLabel="Início do checkout hospedado">
    <div className="grid gap-6 lg:grid-cols-2">{permiteConectado() ? <AcessoConectado/> : <PaymentPanel title="Integração em preparação" icon={<LockKeyhole className="h-5 w-5" aria-hidden="true"/>}>
      <p className="text-sm leading-relaxed text-muted-foreground">O pagamento hospedado ainda não está disponível neste ambiente. Você pode experimentar as etapas com um pedido fictício.</p>
      <p className="mt-4 text-sm leading-relaxed text-muted-foreground">O checkout de cartão e Pix atual continua disponível no fluxo original do pedido.</p>
      <Badge variant="outline" className="mt-5">Conectado · ainda não disponível</Badge>
    </PaymentPanel>}{permiteDemo() && <PaymentPanel title="Experimentar o fluxo" description="Abra um pedido fictício para testar todas as etapas." icon={<FlaskConical className="h-5 w-5" aria-hidden="true"/>}>
      <AvisoDemo/><div className="space-y-4"><label className="block text-sm font-medium">Empresa de demonstração<select aria-label="Empresa de demonstração" disabled={ocupada} className={select} value={empresa} onChange={e => mudarEmpresa(e.target.value)}><option value="A">Empresa A · fictícia</option><option value="B">Empresa B · fictícia</option></select></label>
      <label className="block text-sm font-medium">Cenário<select aria-label="Cenário" disabled={ocupada} className={select} value={cenario} onChange={e => mudarCenario(e.target.value as CenarioDemo)}>{cenarios.map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select></label>
      <Button disabled={ocupada} onClick={() => void abrir()} className="min-h-11 w-full">{ocupada ? "Abrindo…" : "Abrir pedido de demonstração"}<ArrowRight className="h-4 w-4" aria-hidden="true"/></Button>
      <p className="text-xs leading-relaxed text-muted-foreground">Abrir reinicia somente o pedido fictício da empresa selecionada. Recarregar a página de um pedido preserva sua intenção.</p>
      {erro && <p role="alert" className="text-sm text-destructive">{erro}</p>}</div>
    </PaymentPanel>}</div>
  </CheckoutShell>;
}

function Fluxo({ cliente, empresa, identidade, demo = false, acompanhando = false, simulador = false }: {
  cliente: ClienteCheckout; empresa: string; identidade: string; demo?: boolean; acompanhando?: boolean; simulador?: boolean;
}) {
  const { pedidoId, tentativaId } = useParams();
  const nav = useNavigate();
  const pedido = pedidoId ?? "pedido-demo-fin04";
  const f = useCheckoutHospedado(cliente, empresa, pedido, identidade);
  const [erroRedirect, definirErroRedirect] = useState("");
  const [escolha, escolher] = useState("aguardando"), [retornando, retornar] = useState(false);
  const r = f.revisao, e = f.estado, t = e?.tentativa;
  const modoAsaas = !demo && modoCheckoutConectado() === "ASAAS_PIX_SANDBOX";
  const urlPedido = (status = false) => demo ? caminhoPedido(empresa, status) :
    `${raiz}/pedido/${encodeURIComponent(pedido)}${status ? "/status" : ""}`;
  const replay = t && f.intencao && r?.replay_permitido && ["sessao_criada", "indeterminado"].includes(t.situacao);
  const situacao = e ? situacaoPagamento(e) : null;
  let destino: string | null = null;
  if ((t?.modo === "MOCK" || t?.modo === "ASAAS_PIX_SANDBOX") && t.checkout_url && situacao === "aguardando") {
    try { destino = destinoCheckout(t, demo ? empresa : undefined); } catch { /* URL não vira ação navegável. */ }
  }
  const ir = () => {
    try {
      if (!t || !destino) return;
      const url = destinoCheckout(t, demo ? empresa : undefined);
      if (t.modo === "ASAAS_PIX_SANDBOX") window.location.assign(url);
      else if (t.modo === "MOCK") nav(url);
    }
    catch (erro) { definirErroRedirect(mensagemCheckout(erro)); }
  };
  const voltar = async () => {
    if (!t || t.tentativa_id !== tentativaId || retornando) return;
    if (!demo) {
      nav(urlPedido(true) + "?approved=true");
      return;
    }
    retornar(true);
    try {
      if (import.meta.env.DEV || import.meta.env.MODE === "test") {
        const demo = await import("./demonstracao");
        demo.registrarRetornoDemo(empresa, t.tentativa_id, escolha as "aguardando" | "conciliacao" | "confirmado" | "expirado");
        nav(caminhoPedido(empresa, true) + "&approved=true");
      }
    } catch (erro) { definirErroRedirect(mensagemCheckout(erro)); }
    finally { retornar(false); }
  };
  const titulos = {
    aguardando: "Aguardando pagamento", conciliacao: "Pagamento em conciliação",
    confirmado: demo ? "Confirmado pelo serviço simulado" : t?.modo === "ASAAS_PIX_SANDBOX" ? "Material pago" : "Pagamento MOCK confirmado pelo servidor",
    expirado: "Sessão expirada",
  };
  return <CheckoutShell step={simulador ? 2 : acompanhando ? 3 : 1} steps={passos}
    title={simulador ? "Checkout local simulado" : acompanhando ? "Acompanhe seu pagamento" : "Revise antes de continuar"}
    description={simulador ? (demo ? "Escolha o resultado fictício que o serviço deve apresentar no retorno." :
      "Retorne ao ZenWaste para consultar o estado da tentativa.") : "O valor do material e a recebedora são fornecidos pelo serviço."}
    backTo={modoAsaas ? `/orders/${encodeURIComponent(pedido)}` : raiz}
    backLabel={demo ? "Escolher outro cenário de demonstração" : modoAsaas ? "Voltar ao pedido" : "Escolher outro pedido"}>
    {demo ? <><AvisoDemo/><div className="mb-6 flex flex-wrap items-center justify-between gap-3"><Badge variant="secondary">Empresa {empresa} · fictícia</Badge>
      {!simulador && <label className="text-sm">Trocar empresa fictícia<select aria-label="Trocar empresa fictícia" className={select} value={empresa} onChange={event => nav(caminhoPedido(event.target.value, acompanhando))}><option value="A">Empresa A</option><option value="B">Empresa B</option></select></label>}</div>
    </> : <Badge className="mb-6" variant="outline">Ensaio conectado · ambiente {t?.modo === "ASAAS_PIX_SANDBOX" ? "Asaas sandbox · Pix" : "MOCK"}</Badge>}
    {acompanhando && <p className="mb-5 rounded-lg border bg-muted/40 p-4 text-sm">O estado abaixo vem de uma nova consulta {demo ? "ao serviço simulado" : "à API do ZenWaste"}.</p>}
    {f.carregando && <Aviso titulo="Consultando pedido"><p>Aguarde a revisão e o estado da tentativa.</p></Aviso>}
    {(f.erro || erroRedirect) && <Aviso titulo="Consulta indisponível" erro><p>{f.erro || erroRedirect}</p><Button variant="outline" onClick={() => { definirErroRedirect(""); f.atualizar(); }}>Atualizar revisão e consultar status</Button></Aviso>}
    {r && <div className="mt-5 grid items-start gap-6 lg:grid-cols-[1.1fr_1fr]">
      <PaymentPanel title="Resumo do material" description={`Pedido ${r.numero}`} icon={<Package className="h-5 w-5" aria-hidden="true"/>}>
        <div className="rounded-xl bg-primary/5 p-5"><p className="font-semibold">{r.item.nome}</p><p className="mt-2 text-sm text-muted-foreground">{formatQuantity(Number(r.item.quantidade))} {r.item.unidade}</p></div>
        <dl className="mt-6 space-y-4 text-sm"><div className="flex justify-between gap-4"><dt>Recebedora do material</dt><dd className="text-right font-medium">{r.recebedora?.nome ?? "Ainda não informada pelo serviço"}</dd></div>
        <div className="flex justify-between gap-4 border-t pt-4"><dt className="font-semibold">Material · BRL</dt><dd className="text-xl font-bold">{formatMoney(r.material_centavos)}</dd></div></dl>
        <div className="mt-5 rounded-xl border border-dashed p-4"><h3 className="text-sm font-semibold">Frete separado</h3><p className="mt-2 text-sm text-muted-foreground">{r.frete.valor_centavos === null ? "Valor não informado" : formatMoney(r.frete.valor_centavos)} · {r.frete.descricao}.</p><p className="mt-2 text-xs text-muted-foreground">O checkout hospedado desta etapa inclui somente o material.</p></div>
      </PaymentPanel>
      <PaymentPanel title={simulador ? (demo ? "Resultado de teste" : "Retorno ao ZenWaste") : "Pagamento do material"} icon={situacao === "confirmado" ? <CheckCircle2 className="h-5 w-5" aria-hidden="true"/> : <Clock3 className="h-5 w-5" aria-hidden="true"/>}>
        {simulador ? <>{!t || t.tentativa_id !== tentativaId ? <Aviso titulo="Tentativa não encontrada"><p>Retorne à revisão do pedido desta empresa.</p></Aviso> : <div className="space-y-5">
          {demo ? <>
          <p className="text-sm leading-relaxed text-muted-foreground">A escolha atualiza a fixture local antes da consulta de status.</p>
          <label className="block text-sm font-medium">Resultado no serviço simulado<select aria-label="Resultado no serviço simulado" value={escolha} onChange={event => escolher(event.target.value)} className={select}>
            <option value="aguardando">Retornar com approved sem confirmar</option><option value="conciliacao">Manter em conciliação</option><option value="confirmado">Confirmar no serviço fictício</option><option value="expirado">Expirar sessão</option></select></label></> :
          <p className="text-sm text-muted-foreground">A confirmação depende da conciliação no servidor.</p>}
          <Button disabled={retornando} className="min-h-11 w-full" onClick={() => void voltar()}>Simular retorno à aplicação<ArrowRight className="h-4 w-4" aria-hidden="true"/></Button>
        </div>}</> : <div className="space-y-5">
          {situacao && <Aviso titulo={titulos[situacao]}><p>{situacao === "confirmado" ? (demo ? "A confirmação foi registrada pela fixture do serviço." : t?.modo === "ASAAS_PIX_SANDBOX" ? "O Asaas confirmou a cobrança Pix e o servidor reconciliou o material." : "A conciliação registrou o pagamento fictício do material.") : situacao === "conciliacao" ? "A tentativa permanece registrada enquanto faltam evidências." : situacao === "expirado" ? "A sessão venceu. Consulte a revisão para acompanhar o pedido." : t?.modo === "ASAAS_PIX_SANDBOX" ? "Sua sessão Asaas está pronta. Você pode continuar no checkout Pix ou consultar novamente." : t ? "Sua sessão está pronta. Você pode continuar no checkout local ou consultar novamente." : "Revise o material antes de preparar o checkout."}</p></Aviso>}
          {t && <p className="break-all text-xs text-muted-foreground">Tentativa: {t.tentativa_id} · Ambiente {t.modo === "ASAAS_PIX_SANDBOX" ? "Asaas sandbox" : "MOCK"}</p>}
          {((!t && e) || replay) && <Button className="min-h-11 w-full" disabled={f.ocupada || (!demo && !r.replay_permitido)} onClick={() => void f.criarOuRecuperar()}>{f.ocupada ? "Consultando e preparando…" : f.intencao ? "Recuperar mesma intenção" : demo ? "Preparar checkout simulado" : modoCheckoutConectado() === "ASAAS_PIX_SANDBOX" ? "Iniciar Pix no Asaas sandbox" : "Iniciar checkout MOCK"}<ArrowRight className="h-4 w-4" aria-hidden="true"/></Button>}
          {t?.checkout_url && situacao === "aguardando" && <><Button disabled={!destino || f.ocupada} className="min-h-11 w-full" onClick={ir}>{t.modo === "ASAAS_PIX_SANDBOX" ? "Abrir checkout Pix do Asaas" : "Ir ao checkout local simulado"}<ExternalLink className="h-4 w-4" aria-hidden="true"/></Button>{!destino && <p role="alert" className="text-sm text-destructive">Endereço de checkout não autorizado. Consulte o status para continuar com segurança.</p>}</>}
          <Button variant="outline" className="min-h-11 w-full" disabled={f.ocupada} onClick={f.atualizar}><RefreshCw className="h-4 w-4" aria-hidden="true"/>Consultar pagamento</Button>
          {!acompanhando && <Button variant="ghost" className="w-full" asChild><Link to={urlPedido(true)}>Abrir acompanhamento</Link></Button>}
          {acompanhando && <Button variant="ghost" className="w-full" asChild><Link to={urlPedido()}>Voltar à revisão</Link></Button>}
          <p className="text-xs leading-relaxed text-muted-foreground">A mesma intenção é preservada neste navegador. Recarregar ou voltar do checkout não cria outra cobrança.</p>
        </div>}
      </PaymentPanel>
    </div>}
  </CheckoutShell>;
}

function PedidoDemo({ acompanhando = false, simulador = false }: { acompanhando?: boolean; simulador?: boolean }) {
  const [parametros] = useSearchParams();
  const empresa = parametros.get("demo");
  const auth = useAuth();
  const local = useLocation();
  const identidade = `${auth.user?.id ?? "anonima"}:${auth.sessionVersion}:${empresa}:${local.pathname}`;
  const [carregado, carregar] = useState<{ chave: string; cliente: ClienteCheckout } | null>(null);
  const [erro, definirErro] = useState("");
  useEffect(() => {
    let cancelada = false; definirErro("");
    if (empresa && ["A", "B"].includes(empresa) && (import.meta.env.DEV || import.meta.env.MODE === "test")) {
      void import("./demonstracao").then(demo => {
        if (cancelada) return;
        demo.garantirDemo(empresa);
        carregar({ chave: identidade, cliente: criarClienteCheckout(demo.criarTransporteDemo(empresa), empresa) });
      }).catch(() => { if (!cancelada) definirErro("Demonstração indisponível. Verifique o armazenamento local."); });
    }
    return () => { cancelada = true; };
  }, [empresa, identidade]);
  if (!permiteDemo() || !empresa || !["A", "B"].includes(empresa)) return <div className="container max-w-3xl py-12"><Aviso titulo="Checkout conectado ainda indisponível"><p>Este fluxo ainda não está conectado ao serviço de pagamentos. A demonstração exige uma escolha explícita.</p><Button asChild variant="outline"><Link to={raiz}>Voltar ao início</Link></Button></Aviso></div>;
  if (erro) return <div className="container py-12"><Aviso titulo="Demonstração indisponível" erro><p>{erro}</p></Aviso></div>;
  if (carregado?.chave !== identidade) return <div className="container py-12"><Aviso titulo="Preparando consulta"><p>Carregando a empresa fictícia selecionada.</p></Aviso></div>;
  return <Fluxo key={identidade} cliente={carregado.cliente} empresa={empresa} identidade={identidade} demo acompanhando={acompanhando} simulador={simulador}/>;
}

function Pedido({ acompanhando = false, simulador = false }: { acompanhando?: boolean; simulador?: boolean }) {
  const [parametros] = useSearchParams();
  const { pedidoId } = useParams();
  const local = useLocation();
  const auth = useAuth();
  const empresa = auth.user?.id;
  const cliente = useMemo(() => empresa ? criarClienteCheckout(transporteCheckoutApi, empresa) : null, [empresa]);

  if (parametros.has("demo") || !permiteConectado()) return <PedidoDemo acompanhando={acompanhando} simulador={simulador}/>;
  if (auth.isLoading) return <div className="container py-12"><Aviso titulo="Validando sessão"><p>Aguarde a identificação da empresa.</p></Aviso></div>;
  if (auth.sessionStatus === "unavailable") return <div className="container py-12"><Aviso titulo="Sessão indisponível" erro>
    <Button variant="outline" onClick={() => void auth.retrySession()}>Consultar sessão novamente</Button>
  </Aviso></div>;
  if (!auth.isAuthenticated || !empresa || !cliente) return <div className="container py-12"><Aviso titulo="Entre para consultar o pedido">
    <Button asChild><Link to="/login" state={{ from: local.pathname }}>Entrar com a empresa compradora</Link></Button>
  </Aviso></div>;
  if (!pedidoId) return <Entrada/>;
  const identidade = `${empresa}:${auth.sessionVersion}:${local.pathname}`;
  return <Fluxo key={identidade} cliente={cliente} empresa={empresa} identidade={identidade} acompanhando={acompanhando} simulador={simulador}/>;
}
export default function PaginaCheckoutHospedado() {
  // Contextos comerciais não montam nesta rota; demonstração não consulta APIs existentes.
  const marca = useMemo(() => <Link to={raiz} className="text-2xl font-bold tracking-tight text-primary">ZenWaste</Link>, []);
  return <div className="min-h-screen bg-background text-foreground"><header className="border-b bg-card"><div className="container flex min-h-16 max-w-6xl flex-wrap items-center justify-between gap-3 py-3">{marca}<div className="flex items-center gap-3"><span className="hidden text-xs text-muted-foreground sm:inline">Checkout hospedado</span><ThemeToggle/></div></div></header>
    <main><Routes><Route index element={<Entrada/>}/><Route path="pedido/:pedidoId" element={<Pedido/>}/><Route path="pedido/:pedidoId/status" element={<Pedido acompanhando/>}/><Route path="pedido/:pedidoId/simulador/:tentativaId" element={<Pedido simulador/>}/><Route path="simulador/:tentativaId" element={<PedidoDemo simulador/>}/><Route path="*" element={<Entrada/>}/></Routes></main></div>;
}
