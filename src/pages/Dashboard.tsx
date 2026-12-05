import { useQuery } from "@tanstack/react-query";
import { Activity, ArrowRight, Boxes, FileText, Tag, Truck, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { EstadoConsulta } from "@/components/EstadoConsulta";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useAuth } from "@/contexts/AuthContext";
import { useEstoque } from "@/contexts/InventoryContext";
import { useAnuncios } from "@/contexts/MarketplaceContext";
import { formatarMassa, resumirEstoque } from "@/features/dashboard/estoque";
import { consultarPainelMTR, rotuloItemMTR, type ItemPainelMTR } from "@/features/mtr/painel-api";
import { formatInventoryCalendarDate, formatInventoryQuantity } from "@/lib/inventory";
import { formatMoney } from "@/lib/payment";

const rotas = {
  estoque: "/dashboard/inventory",
  mtr: "/dashboard/mtr",
  anuncios: "/dashboard/ads",
  criarAnuncio: "/dashboard/create-ad",
};

const limiteMateriais = 5;
const limiteAtividades = 3;

interface IndicadorDados {
  rotulo: string;
  valor: number | string | undefined;
}

function Indicador({ rotulo, valor }: IndicadorDados) {
  return (
    <div className="flex min-w-0 flex-col-reverse gap-0.5">
      <dt className="text-sm text-muted-foreground">{rotulo}</dt>
      <dd className="text-2xl font-semibold tabular-nums">
        {valor ?? <span aria-label="Dado indisponível">—</span>}
      </dd>
    </div>
  );
}

interface ResumoModuloProps {
  titulo: string;
  icone: LucideIcon;
  indicadores: [IndicadorDados, IndicadorDados];
  detalhe: ReactNode;
  destino: string;
  acao: string;
}

function ResumoModulo({ titulo, icone: Icone, indicadores, detalhe, destino, acao }: ResumoModuloProps) {
  return (
    <Card className="flex min-w-0 flex-col px-4 pt-4 shadow-none sm:px-5">
      <h3 className="flex items-center gap-3 text-lg font-semibold tracking-tight">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-accent text-accent-foreground">
          <Icone aria-hidden="true" className="size-5" />
        </span>
        {titulo}
      </h3>
      <dl className="my-3 grid grid-cols-2 gap-3 divide-x">
        <Indicador {...indicadores[0]} />
        <div className="min-w-0 pl-3"><Indicador {...indicadores[1]} /></div>
      </dl>
      <div className="flex min-h-11 items-center gap-2 border-t py-2 text-sm text-muted-foreground">{detalhe}</div>
      <div className="mt-auto border-t">
        <Button asChild variant="link" className="h-11 w-full justify-between px-0">
          <Link to={destino}>{acao}<ArrowRight aria-hidden="true" /></Link>
        </Button>
      </div>
    </Card>
  );
}

function destinoPendencia(item: ItemPainelMTR) {
  if (item.rascunho_id) return rotas.mtr + "?rascunho=" + encodeURIComponent(item.rascunho_id);
  if (item.frete_id) return "/dashboard/freight-audit?frete=" + encodeURIComponent(item.frete_id);
  return rotas.mtr;
}

function compararDataRecente(a: string, b: string) {
  return Date.parse(b) - Date.parse(a);
}

function dataDaAtividade(valor: string) {
  const dia = formatInventoryCalendarDate(valor);
  const ontem = new Date();
  if (dia === formatInventoryCalendarDate(ontem.toISOString())) return "Hoje";
  ontem.setDate(ontem.getDate() - 1);
  return dia === formatInventoryCalendarDate(ontem.toISOString()) ? "Ontem" : dia;
}

export default function Dashboard() {
  const { user, sessionVersion } = useAuth();
  const estoque = useEstoque();
  const anuncios = useAnuncios();
  const podeAnunciar = user?.roles.includes("vendedora");
  const cargas = useQuery({
    queryKey: ["dashboard", "mtr", user?.id, sessionVersion, "cargas"],
    queryFn: ({ signal }) => consultarPainelMTR({ secao: "cargas", pagina: 1, busca: "" }, signal),
    enabled: Boolean(user?.id),
    retry: false,
  });
  const contagens = cargas.data?.contagens;
  const temRascunhos = (contagens?.rascunhos ?? 0) > 0;
  const rascunhos = useQuery({
    queryKey: ["dashboard", "mtr", user?.id, sessionVersion, "rascunhos"],
    queryFn: ({ signal }) => consultarPainelMTR({ secao: "rascunhos", pagina: 1, busca: "" }, signal),
    enabled: Boolean(user?.id) && temRascunhos,
    retry: false,
  });

  const estoqueDisponivel = !estoque.carregando && !estoque.erro;
  const anunciosDisponiveis = !anuncios.carregandoEmpresa && !anuncios.erroEmpresa;
  const historicoDisponivel = !estoque.carregando && !estoque.erroMovimentacoes;

  const { materiais, produtosComSaldo, massaDisponivelKg } = resumirEstoque(estoqueDisponivel ? estoque.itens : []);
  const materiaisVisiveis = materiais.slice(0, limiteMateriais);
  const temMaisMateriais = materiais.length > materiaisVisiveis.length;
  const materiaisComMassa = materiaisVisiveis.filter(material => material.massa);
  const subtotalKg = materiaisComMassa.reduce((total, material) => total + material.quantidade, 0);
  const subtotalEstimado = materiaisComMassa.reduce((total, material) => total + (material.estimativa ?? 0), 0);

  const limiteSeteDias = Date.now() - 7 * 24 * 60 * 60 * 1000;
  const movimentosDaSemana = estoque.movimentacoes.filter(movimento => Date.parse(movimento.createdAt) >= limiteSeteDias).length;
  const anunciosPorData = anunciosDisponiveis
    ? [...anuncios.anunciosEmpresa].sort((a, b) => compararDataRecente(a.createdAt, b.createdAt))
    : [];
  const ultimoAnuncio = anunciosPorData[0];

  const cargasPendentes = cargas.data?.resultados ?? [];
  const emissoes = cargasPendentes.filter(item => item.situacao === "aguardando_emissao");
  const pagamentos = cargasPendentes.filter(item => item.situacao === "aguardando_pagamento");
  const pendencias = new Map<string, ItemPainelMTR>();
  for (const item of [...emissoes, ...(temRascunhos ? rascunhos.data?.resultados ?? [] : []), ...pagamentos]) {
    const chave = item.rascunho_id ? "mtr:" + item.rascunho_id : "frete:" + (item.frete_id ?? item.id);
    if (!pendencias.has(chave)) pendencias.set(chave, item);
  }
  const pendenciasVisiveis = Array.from(pendencias.entries()).slice(0, limiteAtividades);
  const carregandoPendencias = cargas.isLoading || (temRascunhos && rascunhos.isLoading);
  const erroMtr = cargas.isError || (temRascunhos && rascunhos.isError);

  const atividades = [
    ...anunciosPorData.slice(0, limiteAtividades).map(anuncio => ({
      chave: "anuncio:" + anuncio.id,
      titulo: anuncio.name,
      descricao: "Anúncio publicado",
      data: anuncio.createdAt,
      icone: Tag,
      cor: "bg-accent text-accent-foreground",
    })),
    ...(historicoDisponivel ? estoque.movimentacoes.slice(0, limiteAtividades) : []).map(movimento => ({
      chave: "movimento:" + movimento.id,
      titulo: movimento.itemName,
      descricao: movimento.type === "entrada" ? "Entrada no estoque" : "Saída do estoque",
      data: movimento.createdAt,
      icone: Boxes,
      cor: "bg-info/10 text-info",
    })),
  ].sort((a, b) => compararDataRecente(a.data, b.data)).slice(0, limiteAtividades);
  const carregandoAtividades = estoque.carregando || anuncios.carregandoEmpresa;
  const erroAtividades = estoque.erroMovimentacoes || anuncios.erroEmpresa;

  return (
    <div className="mx-auto max-w-[1600px] space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">Visão geral</h2>
          {user?.razaoSocial && <p className="mt-1 break-words text-sm text-muted-foreground">{user.razaoSocial}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button asChild variant="outline" className="min-h-11"><Link to={rotas.estoque}>Ver estoque</Link></Button>
          {podeAnunciar && (
            <Button asChild className="min-h-11"><Link to={rotas.criarAnuncio}>Criar anúncio</Link></Button>
          )}
        </div>
      </div>

      <section aria-labelledby="resumo-operacao" className="space-y-3">
        <h2 id="resumo-operacao" className="text-lg font-semibold tracking-tight">Resumo da operação</h2>
        <div className="grid gap-4 lg:grid-cols-3">
          <ResumoModulo
            titulo="Estoque"
            icone={Boxes}
            indicadores={[
              { rotulo: "Produtos com saldo", valor: estoqueDisponivel ? produtosComSaldo : undefined },
              { rotulo: "Massa disponível", valor: estoqueDisponivel ? formatarMassa(massaDisponivelKg) : undefined },
            ]}
            detalhe={<><Activity aria-hidden="true" className="size-4 shrink-0" />{historicoDisponivel
              ? movimentosDaSemana + (movimentosDaSemana === 1 ? " movimentação" : " movimentações") + " nos últimos 7 dias"
              : estoque.carregando ? "Carregando movimentações…" : "Histórico de movimentações indisponível"}</>}
            destino={rotas.estoque}
            acao="Abrir estoque"
          />
          <ResumoModulo
            titulo="MTR Inteligente"
            icone={FileText}
            indicadores={[
              { rotulo: "Aguardando emissão", valor: contagens?.aguardando_emissao },
              { rotulo: "Rascunhos", valor: contagens?.rascunhos },
            ]}
            detalhe={<>
              <span aria-hidden="true" className="size-2 shrink-0 rounded-full bg-warning" />
              {contagens ? contagens.aguardando_pagamento + " aguardando pagamento" : cargas.isLoading ? "Carregando cargas…" : "Contagem de cargas indisponível"}
            </>}
            destino={rotas.mtr}
            acao="Abrir fila de MTR"
          />
          <ResumoModulo
            titulo="Meus anúncios"
            icone={Tag}
            indicadores={[
              { rotulo: "Ativos", valor: anunciosDisponiveis ? anunciosPorData.filter(item => item.status === "ativo").length : undefined },
              { rotulo: "Vendidos", valor: anunciosDisponiveis ? anunciosPorData.filter(item => item.status === "vendido").length : undefined },
            ]}
            detalhe={<><Tag aria-hidden="true" className="size-4 shrink-0" />
              <span className="min-w-0 break-words">
                {ultimoAnuncio ? "Último anúncio: " + ultimoAnuncio.name : anunciosDisponiveis ? "Nenhum anúncio cadastrado" : anuncios.carregandoEmpresa ? "Carregando anúncios…" : "Anúncios indisponíveis"}
              </span>
            </>}
            destino={rotas.anuncios}
            acao="Ver meus anúncios"
          />
        </div>
      </section>

      <section aria-labelledby="estoque-material">
        <Card className="shadow-none">
          <div className="flex flex-wrap items-start justify-between gap-3 px-4 py-4 sm:px-5">
            <div>
              <h2 id="estoque-material" className="text-lg font-semibold tracking-tight">Estoque por material</h2>
              <p id="estimativa-material" className="text-sm text-muted-foreground">Estimativa demonstrativa de venda sobre o saldo disponível.</p>
            </div>
            <Button asChild variant="outline" className="min-h-11"><Link to={rotas.estoque}>Ver estoque completo</Link></Button>
          </div>
          {!estoqueDisponivel ? (
            <div className="px-4 sm:px-5">
              <EstadoConsulta carregando={estoque.carregando} erro={estoque.erro} tentarNovamente={() => void estoque.atualizarEstoque()} />
            </div>
          ) : materiaisVisiveis.length === 0 ? (
            <p className="border-t px-4 py-6 text-sm text-muted-foreground sm:px-5">Nenhum material com saldo disponível.</p>
          ) : (
            <div className="overflow-hidden rounded-b-lg">
              <table className="w-full table-fixed break-words text-sm" aria-describedby="estimativa-material">
                <colgroup>
                  <col className="w-[40%]" />
                  <col className="w-[25%]" />
                  <col className="w-[35%]" />
                </colgroup>
                <thead className="bg-muted/70 text-muted-foreground">
                  <tr>
                    <th scope="col" className="px-2 py-2.5 text-left font-medium sm:px-5">Material</th>
                    <th scope="col" className="px-2 py-2.5 text-right font-medium sm:px-5">Volume disponível</th>
                    <th scope="col" className="px-2 py-2.5 text-right font-medium sm:px-5">Valor estimado de venda</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {materiaisVisiveis.map(material => (
                    <tr key={material.chave}>
                      <th scope="row" className="px-2 py-2.5 text-left font-medium sm:px-5">
                        {material.nome}
                        <span className="block text-xs font-normal text-muted-foreground">{material.tipo}</span>
                      </th>
                      <td className="px-2 py-2.5 text-right tabular-nums sm:px-5">
                        {material.massa ? formatarMassa(material.quantidade) : formatInventoryQuantity(material.quantidade, material.unidade)}
                      </td>
                      <td className="px-2 py-2.5 text-right tabular-nums sm:px-5">
                        {material.estimativa === null ? "Sem estimativa" : formatMoney(material.estimativa)}
                      </td>
                    </tr>
                  ))}
                </tbody>
                {materiaisComMassa.length > 0 && (
                  <tfoot className="border-t bg-accent text-accent-foreground">
                    <tr>
                      <th scope="row" className="px-2 py-2.5 text-left font-semibold sm:px-5">
                        {temMaisMateriais ? "Subtotal exibido" : "Total dos materiais estimados"}
                      </th>
                      <td className="px-2 py-2.5 text-right font-semibold tabular-nums sm:px-5">{formatarMassa(subtotalKg)}</td>
                      <td className="px-2 py-2.5 text-right font-semibold tabular-nums sm:px-5">{formatMoney(subtotalEstimado)}</td>
                    </tr>
                  </tfoot>
                )}
              </table>
            </div>
          )}
        </Card>
      </section>

      <div className="grid gap-4 lg:grid-cols-[1.15fr_1fr]">
        <section aria-labelledby="precisa-atencao" className="min-w-0">
          <Card className="h-full shadow-none">
            <header className="flex items-center gap-2 border-b px-4 py-3 sm:px-5">
              <h2 id="precisa-atencao" className="text-lg font-semibold tracking-tight">Precisa de atenção</h2>
              {pendenciasVisiveis.length > 0 && <Badge variant="secondary">{pendenciasVisiveis.length}</Badge>}
            </header>
            <div className="px-4 sm:px-5">
              <EstadoConsulta
                carregando={carregandoPendencias}
                erro={erroMtr ? "Não foi possível carregar todas as pendências de MTR." : null}
                tentarNovamente={() => {
                  if (cargas.isError) void cargas.refetch();
                  if (rascunhos.isError) void rascunhos.refetch();
                }}
              />
              <ul className="divide-y">
                {pendenciasVisiveis.map(([chave, item]) => {
                  const Icone = item.frete_id ? Truck : FileText;
                  return (
                    <li key={chave}>
                      <Link
                        to={destinoPendencia(item)}
                        className="flex min-h-12 flex-wrap items-center gap-2 rounded-sm py-2 text-sm hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:gap-3"
                      >
                        <Icone aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
                        <span className="min-w-0 flex-1 break-words font-medium">{item.referencia}</span>
                        <Badge variant="outline" className={item.situacao === "rascunho" ? "bg-accent text-accent-foreground" : "border-warning/30 bg-warning/10"}>
                          {rotuloItemMTR(item)}
                        </Badge>
                        <ArrowRight aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
                      </Link>
                    </li>
                  );
                })}
              </ul>
              {!carregandoPendencias && !erroMtr && pendenciasVisiveis.length === 0 && <p className="py-5 text-sm text-muted-foreground">Nenhuma pendência de MTR no momento.</p>}
            </div>
          </Card>
        </section>

        <section aria-labelledby="atividade-recente" className="min-w-0">
          <Card className="h-full shadow-none">
            <header className="border-b px-4 py-3 sm:px-5">
              <h2 id="atividade-recente" className="text-lg font-semibold tracking-tight">Atividade recente</h2>
            </header>
            <div className="px-4 sm:px-5">
              <EstadoConsulta
                carregando={carregandoAtividades}
                erro={erroAtividades ? "Não foi possível carregar toda a atividade recente." : null}
                tentarNovamente={() => {
                  if (estoque.erroMovimentacoes) void estoque.atualizarEstoque();
                  if (anuncios.erroEmpresa) void anuncios.atualizarAnunciosEmpresa();
                }}
              />
              <ul className="divide-y">
                {atividades.map(({ chave, titulo, descricao, data, icone: Icone, cor }) => (
                  <li key={chave} className="flex min-h-12 items-center gap-3 py-2 text-sm">
                    <span className={"flex size-8 shrink-0 items-center justify-center rounded-lg " + cor}>
                      <Icone aria-hidden="true" className="size-4" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="break-words font-medium">{titulo}</p>
                      <p className="text-xs text-muted-foreground">{descricao}</p>
                    </div>
                    <time dateTime={data} className="shrink-0 text-xs text-muted-foreground">{dataDaAtividade(data)}</time>
                  </li>
                ))}
              </ul>
              {!carregandoAtividades && !erroAtividades && atividades.length === 0 && <p className="py-5 text-sm text-muted-foreground">Nenhuma movimentação ou publicação recente.</p>}
            </div>
          </Card>
        </section>
      </div>
    </div>
  );
}

