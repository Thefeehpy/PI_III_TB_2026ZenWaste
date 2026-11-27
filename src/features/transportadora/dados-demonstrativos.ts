import type { CotacaoTransportadora, FreteTransportadora } from "./modelo";

// Cenário visual independente: nenhum destes registros vem do backend.
export const OPORTUNIDADES: readonly FreteTransportadora[] = [
  { id: "FRT-1042", solicitante: "EcoPack Indústria", origem: "São Paulo · SP", destino: "Campinas · SP", material: "Plástico PEAD", pesoKg: 3400, cubagemM3: 12, volumes: 18, entregaPrevista: "2026-11-25" },
  { id: "FRT-1043", solicitante: "Circular Materiais", origem: "Sorocaba · SP", destino: "São Paulo · SP", material: "PET prensado", pesoKg: 1800, cubagemM3: 8, volumes: 12, entregaPrevista: "2026-11-24" },
  { id: "FRT-1044", solicitante: "Nova Fibra", origem: "Jundiaí · SP", destino: "Santos · SP", material: "Papelão", pesoKg: 6000, cubagemM3: 22, volumes: 30, entregaPrevista: "2026-11-26" },
  { id: "FRT-1045", solicitante: "MetalPrime", origem: "Contagem · MG", destino: "Betim · MG", material: "Sucata metálica", pesoKg: 4500, cubagemM3: 10, volumes: 8, entregaPrevista: "2026-11-26" },
  { id: "FRT-1046", solicitante: "EcoPack Indústria", origem: "Campinas · SP", destino: "Ribeirão Preto · SP", material: "Plástico PEAD", pesoKg: 2200, cubagemM3: 9, volumes: 15, entregaPrevista: "2026-11-27" },
  { id: "FRT-1047", solicitante: "Vidro Circular", origem: "Curitiba · PR", destino: "Joinville · SC", material: "Vidro industrial", pesoKg: 7200, cubagemM3: 14, volumes: 24, entregaPrevista: "2026-11-28" },
];

export const FRETES_COTADOS: readonly FreteTransportadora[] = [
  { id: "FRT-1039", solicitante: "Nova Fibra", origem: "Limeira · SP", destino: "Campinas · SP", material: "Papelão", pesoKg: 2800, cubagemM3: 11, volumes: 16, entregaPrevista: "2026-11-25" },
  { id: "FRT-1040", solicitante: "Circular Materiais", origem: "São Paulo · SP", destino: "Jundiaí · SP", material: "PET prensado", pesoKg: 1600, cubagemM3: 7, volumes: 10, entregaPrevista: "2026-11-26" },
  { id: "FRT-1041", solicitante: "MetalPrime", origem: "Betim · MG", destino: "Belo Horizonte · MG", material: "Sucata metálica", pesoKg: 3900, cubagemM3: 9, volumes: 6, entregaPrevista: "2026-11-25" },
];

export const COTACOES_INICIAIS: readonly CotacaoTransportadora[] = [
  { freteId: "FRT-1039", valorCentavos: 68000, prazoDias: 2, observacoes: "Coleta mediante agendamento." },
  { freteId: "FRT-1040", valorCentavos: 75000, prazoDias: 2, observacoes: "Carga paletizada na origem." },
  { freteId: "FRT-1041", valorCentavos: 54000, prazoDias: 1, observacoes: "Disponibilidade no período da manhã." },
];

export const FRETES_CONTRATADOS: readonly FreteTransportadora[] = [
  { id: "FRT-1031", solicitante: "EcoPack Indústria", origem: "São Paulo · SP", destino: "Campinas · SP", material: "Plástico PEAD", pesoKg: 3000, cubagemM3: 12, volumes: 18, entregaPrevista: "2026-11-24", situacao: "retirada_registrada", auditoria: "divergencia" },
  { id: "FRT-1032", solicitante: "Nova Fibra", origem: "Jundiaí · SP", destino: "Santos · SP", material: "Papelão", pesoKg: 4200, cubagemM3: 16, volumes: 22, entregaPrevista: "2026-11-24", situacao: "retirada_registrada", auditoria: "sem_pendencias" },
  { id: "FRT-1033", solicitante: "Vidro Circular", origem: "Sorocaba · SP", destino: "São Paulo · SP", material: "Vidro industrial", pesoKg: 5000, cubagemM3: 10, volumes: 20, entregaPrevista: "2026-11-26", situacao: "aguardando_coleta", auditoria: "sem_pendencias" },
  { id: "FRT-1034", solicitante: "Circular Materiais", origem: "Curitiba · PR", destino: "Joinville · SC", material: "PET prensado", pesoKg: 2400, cubagemM3: 9, volumes: 14, entregaPrevista: "2026-11-27", situacao: "aguardando_coleta", auditoria: "sem_pendencias" },
];

export const HISTORICO: readonly FreteTransportadora[] = [
  { id: "FRT-1028", solicitante: "Nova Fibra", origem: "Limeira · SP", destino: "Campinas · SP", material: "Papelão", pesoKg: 2100, cubagemM3: 8, volumes: 12, entregaPrevista: "2026-11-20", situacao: "recebido", auditoria: "concluida" },
  { id: "FRT-1029", solicitante: "EcoPack Indústria", origem: "São Paulo · SP", destino: "Jundiaí · SP", material: "Plástico PEAD", pesoKg: 3200, cubagemM3: 12, volumes: 18, entregaPrevista: "2026-11-21", situacao: "recebido", auditoria: "divergencia" },
  { id: "FRT-1030", solicitante: "MetalPrime", origem: "Contagem · MG", destino: "Betim · MG", material: "Sucata metálica", pesoKg: 4000, cubagemM3: 9, volumes: 8, entregaPrevista: "2026-11-22", situacao: "cancelado", auditoria: "sem_pendencias" },
];
