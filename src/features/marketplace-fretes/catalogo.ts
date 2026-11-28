// Cat?logo B2/B3: especifica??o de 41 contratos; disponibilidade backend N?O presumida.
export const contratosMarketplace = {
  "A01": {
    "method": "GET",
    "path": "/api/fretes/marketplace/pedidos/{pedido_id}/responsabilidade/",
    "input": null,
    "response": "ResponsabilidadeContexto",
    "success": [
      200
    ],
    "permission": "PARTES_PEDIDO",
    "path_parameters": {
      "pedido_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "A02": {
    "method": "POST",
    "path": "/api/fretes/marketplace/pedidos/{pedido_id}/responsabilidade/versoes/",
    "input": "ProporAcordo",
    "response": "Comando<Acordo>",
    "success": [
      201
    ],
    "permission": "PARTES_PEDIDO",
    "path_parameters": {
      "pedido_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "VERSAO_SUPERADA",
      "ERRO_INTERNO"
    ]
  },
  "A03": {
    "method": "GET",
    "path": "/api/fretes/marketplace/fretes/{frete_id}/responsabilidade/",
    "input": null,
    "response": "ResponsabilidadeContexto",
    "success": [
      200
    ],
    "permission": "PARTES_FRETE",
    "path_parameters": {
      "frete_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "A04": {
    "method": "POST",
    "path": "/api/fretes/marketplace/fretes/{frete_id}/responsabilidade/versoes/",
    "input": "ProporAcordo",
    "response": "Comando<Acordo>",
    "success": [
      201
    ],
    "permission": "VENDEDORA_INICIAL_OU_PARTES_REVISAO",
    "path_parameters": {
      "frete_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "PUBLICACAO_CONGELADA",
      "ERRO_INTERNO"
    ]
  },
  "A05": {
    "method": "GET",
    "path": "/api/fretes/marketplace/acordos/{acordo_id}/",
    "input": null,
    "response": "Acordo",
    "success": [
      200
    ],
    "permission": "PARTES_ACORDO",
    "path_parameters": {
      "acordo_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "A06": {
    "method": "GET",
    "path": "/api/fretes/marketplace/acordos/{acordo_id}/versoes/",
    "input": null,
    "response": "Lista<VersaoAcordo>",
    "success": [
      200
    ],
    "permission": "PARTES_ACORDO",
    "path_parameters": {
      "acordo_id": "UUID"
    },
    "query": {
      "pagina": "inteiro>=1 default1",
      "tamanho_pagina": "inteiro1..100 default10"
    },
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "PAGINA_INVALIDA",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "A07": {
    "method": "GET",
    "path": "/api/fretes/marketplace/versoes-acordo/{versao_acordo_id}/",
    "input": null,
    "response": "VersaoAcordo",
    "success": [
      200
    ],
    "permission": "PARTES_ACORDO",
    "path_parameters": {
      "versao_acordo_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "A08": {
    "method": "POST",
    "path": "/api/fretes/marketplace/versoes-acordo/{versao_acordo_id}/manifestacoes/",
    "input": "ManifestarAcordo",
    "response": "Comando<VersaoAcordo>",
    "success": [
      201
    ],
    "permission": "PARTE_AINDA_NAO_MANIFESTANTE",
    "path_parameters": {
      "versao_acordo_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "VERSAO_SUPERADA",
      "MANIFESTACAO_JA_REGISTRADA",
      "PUBLICACAO_CONGELADA",
      "ERRO_INTERNO"
    ]
  },
  "A09": {
    "method": "GET",
    "path": "/api/fretes/marketplace/acordos/{acordo_id}/historico/",
    "input": null,
    "response": "Lista<Evento>",
    "success": [
      200
    ],
    "permission": "PARTES_ACORDO",
    "path_parameters": {
      "acordo_id": "UUID"
    },
    "query": {
      "pagina": "inteiro>=1 default1",
      "tamanho_pagina": "inteiro1..100 default10"
    },
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "PAGINA_INVALIDA",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "A10": {
    "method": "GET",
    "path": "/api/fretes/marketplace/fretes/{frete_id}/responsabilidade/vinculos/",
    "input": null,
    "response": "Lista<VinculoResponsabilidade>",
    "success": [
      200
    ],
    "permission": "PARTES_FRETE",
    "path_parameters": {
      "frete_id": "UUID"
    },
    "query": {
      "pagina": "inteiro>=1 default1",
      "tamanho_pagina": "inteiro1..100 default10"
    },
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "PAGINA_INVALIDA",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "O01": {
    "method": "GET",
    "path": "/api/fretes/marketplace/oportunidades/",
    "input": null,
    "response": "Lista<OportunidadeTransportadora|OportunidadeParte>",
    "success": [
      200
    ],
    "permission": "ESCOPO_AUTORIZADO",
    "path_parameters": {},
    "query": {
      "pagina": "inteiro>=1 default1",
      "tamanho_pagina": "inteiro1..100 default10",
      "escopo": "disponiveis|da_empresa obrigatório, sem união",
      "busca": "até160 somente material/termos públicos permitidos",
      "situacao": "enum do escopo; disponiveis só aberta, da_empresa estados internos; combinação inválida400",
      "uf_origem": "sigla UF válida opcional, sobre rota estruturada",
      "uf_destino": "sigla UF válida opcional",
      "municipio_origem_codigo": "código IBGE7 dígitos opcional validado",
      "municipio_destino_codigo": "código IBGE7 dígitos opcional validado"
    },
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "PAGINA_INVALIDA",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "O02": {
    "method": "GET",
    "path": "/api/fretes/marketplace/oportunidades/{oportunidade_id}/",
    "input": null,
    "response": "OportunidadeParte|OportunidadeTransportadora",
    "success": [
      200
    ],
    "permission": "PARTE_OU_AUDIENCIA_ATUAL",
    "path_parameters": {
      "oportunidade_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "O03": {
    "method": "POST",
    "path": "/api/fretes/marketplace/fretes/{frete_id}/oportunidade/",
    "input": "PrepararOportunidade",
    "response": "Comando<OportunidadeParte>",
    "success": [
      201
    ],
    "permission": "RESPONSAVEL",
    "path_parameters": {
      "frete_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "ACORDO_NAO_CONFIRMADO",
      "OPORTUNIDADE_EXISTENTE",
      "EMPRESA_INELEGIVEL",
      "MUNICIPIO_INVALIDO",
      "CATALOGO_INDISPONIVEL",
      "CONVITE_JA_ATIVO",
      "ERRO_INTERNO"
    ]
  },
  "O04": {
    "method": "POST",
    "path": "/api/fretes/marketplace/oportunidades/{oportunidade_id}/preparar/",
    "input": "PrepararOportunidade",
    "response": "Comando<OportunidadeParte>",
    "success": [
      200
    ],
    "permission": "RESPONSAVEL",
    "path_parameters": {
      "oportunidade_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "PUBLICACAO_CONGELADA",
      "MUNICIPIO_INVALIDO",
      "CATALOGO_INDISPONIVEL",
      "CONVITE_JA_ATIVO",
      "ERRO_INTERNO"
    ]
  },
  "O05": {
    "method": "POST",
    "path": "/api/fretes/marketplace/oportunidades/{oportunidade_id}/publicar/",
    "input": "Controle",
    "response": "Comando<OportunidadeParte>",
    "success": [
      200
    ],
    "permission": "RESPONSAVEL",
    "path_parameters": {
      "oportunidade_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "ACORDO_NAO_CONFIRMADO",
      "EMPRESA_INELEGIVEL",
      "PUBLICACAO_CONGELADA",
      "ROTA_PUBLICA_INCOMPLETA",
      "CATALOGO_INDISPONIVEL",
      "ERRO_INTERNO"
    ]
  },
  "O06": {
    "method": "POST",
    "path": "/api/fretes/marketplace/oportunidades/{oportunidade_id}/reabrir/",
    "input": "Controle",
    "response": "Comando<OportunidadeParte>",
    "success": [
      200
    ],
    "permission": "RESPONSAVEL",
    "path_parameters": {
      "oportunidade_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "SELECAO_EM_ANDAMENTO",
      "PUBLICACAO_CONGELADA",
      "ERRO_INTERNO"
    ]
  },
  "O07": {
    "method": "POST",
    "path": "/api/fretes/marketplace/oportunidades/{oportunidade_id}/encerrar/",
    "input": "Controle",
    "response": "Comando<OportunidadeParte>",
    "success": [
      200
    ],
    "permission": "RESPONSAVEL",
    "path_parameters": {
      "oportunidade_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "SELECAO_EM_ANDAMENTO",
      "ERRO_INTERNO"
    ]
  },
  "O08": {
    "method": "GET",
    "path": "/api/fretes/marketplace/oportunidades/{oportunidade_id}/historico/",
    "input": null,
    "response": "Lista<Evento>",
    "success": [
      200
    ],
    "permission": "PARTE_OU_HISTORICO_PROPRIO",
    "path_parameters": {
      "oportunidade_id": "UUID"
    },
    "query": {
      "pagina": "inteiro>=1 default1",
      "tamanho_pagina": "inteiro1..100 default10"
    },
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "PAGINA_INVALIDA",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "I01": {
    "method": "GET",
    "path": "/api/fretes/marketplace/oportunidades/{oportunidade_id}/convites/",
    "input": null,
    "response": "Lista<Convite>",
    "success": [
      200
    ],
    "permission": "PARTES_FRETE",
    "path_parameters": {
      "oportunidade_id": "UUID"
    },
    "query": {
      "pagina": "inteiro>=1 default1",
      "tamanho_pagina": "inteiro1..100 default10"
    },
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "PAGINA_INVALIDA",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "I02": {
    "method": "POST",
    "path": "/api/fretes/marketplace/oportunidades/{oportunidade_id}/convites/",
    "input": "Convidar",
    "response": "Comando<ConvitesCriados>",
    "success": [
      201
    ],
    "permission": "RESPONSAVEL",
    "path_parameters": {
      "oportunidade_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "EMPRESA_INELEGIVEL",
      "OPORTUNIDADE_FECHADA",
      "CONVITE_JA_ATIVO",
      "ERRO_INTERNO"
    ]
  },
  "I03": {
    "method": "POST",
    "path": "/api/fretes/marketplace/convites/{convite_id}/revogar/",
    "input": "Controle",
    "response": "Comando<Convite>",
    "success": [
      200
    ],
    "permission": "RESPONSAVEL",
    "path_parameters": {
      "convite_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "CONVITE_SELECIONADA",
      "ERRO_INTERNO"
    ]
  },
  "P01": {
    "method": "GET",
    "path": "/api/fretes/marketplace/propostas/minhas/",
    "input": null,
    "response": "Lista<Proposta|PropostaHistoricaRestrita>",
    "success": [
      200
    ],
    "permission": "AUTORA_PROPOSTA",
    "path_parameters": {},
    "query": {
      "pagina": "inteiro>=1 default1",
      "tamanho_pagina": "inteiro1..100 default10",
      "situacao": "ativa|retirada opcional",
      "busca": "até160 somente campos visíveis em cada projeção; restrita usa IDs conhecidos/observação própria, nunca atributos atuais ocultos"
    },
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "PAGINA_INVALIDA",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "P02": {
    "method": "GET",
    "path": "/api/fretes/marketplace/oportunidades/{oportunidade_id}/propostas/",
    "input": null,
    "response": "Lista<Proposta>",
    "success": [
      200
    ],
    "permission": "PARTES_FRETE",
    "path_parameters": {
      "oportunidade_id": "UUID"
    },
    "query": {
      "pagina": "inteiro>=1 default1",
      "tamanho_pagina": "inteiro1..100 default10",
      "situacao": "ativa|retirada opcional"
    },
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "PAGINA_INVALIDA",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "P03": {
    "method": "POST",
    "path": "/api/fretes/marketplace/oportunidades/{oportunidade_id}/propostas/",
    "input": "CondicoesProposta",
    "response": "Comando<Proposta>",
    "success": [
      201
    ],
    "permission": "TRANSPORTADORA_ELEGIVEL",
    "path_parameters": {
      "oportunidade_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "AUTOCOTACAO_PROIBIDA",
      "OPORTUNIDADE_FECHADA",
      "PROPOSTA_EXISTENTE",
      "EMPRESA_INELEGIVEL",
      "ERRO_INTERNO"
    ]
  },
  "P04": {
    "method": "GET",
    "path": "/api/fretes/marketplace/propostas/{proposta_id}/",
    "input": null,
    "response": "Proposta|PropostaHistoricaRestrita",
    "success": [
      200
    ],
    "permission": "AUTORA_OU_PARTES",
    "path_parameters": {
      "proposta_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "P05": {
    "method": "GET",
    "path": "/api/fretes/marketplace/propostas/{proposta_id}/versoes/",
    "input": null,
    "response": "Lista<VersaoProposta>",
    "success": [
      200
    ],
    "permission": "AUTORA_OU_PARTES",
    "path_parameters": {
      "proposta_id": "UUID"
    },
    "query": {
      "pagina": "inteiro>=1 default1",
      "tamanho_pagina": "inteiro1..100 default10"
    },
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "PAGINA_INVALIDA",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "P06": {
    "method": "GET",
    "path": "/api/fretes/marketplace/versoes-proposta/{versao_proposta_id}/",
    "input": null,
    "response": "VersaoProposta",
    "success": [
      200
    ],
    "permission": "AUTORA_OU_PARTES",
    "path_parameters": {
      "versao_proposta_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "P07": {
    "method": "POST",
    "path": "/api/fretes/marketplace/propostas/{proposta_id}/versoes/",
    "input": "CondicoesProposta",
    "response": "Comando<Proposta>",
    "success": [
      201
    ],
    "permission": "AUTORA_ELEGIVEL",
    "path_parameters": {
      "proposta_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "OPORTUNIDADE_FECHADA",
      "PROPOSTA_RETIRADA",
      "EMPRESA_INELEGIVEL",
      "ERRO_INTERNO"
    ]
  },
  "P08": {
    "method": "POST",
    "path": "/api/fretes/marketplace/propostas/{proposta_id}/retirar/",
    "input": "Controle",
    "response": "Comando<Proposta>",
    "success": [
      200
    ],
    "permission": "AUTORA_ELEGIVEL",
    "path_parameters": {
      "proposta_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "OPORTUNIDADE_FECHADA",
      "PROPOSTA_RETIRADA",
      "ERRO_INTERNO"
    ]
  },
  "P09": {
    "method": "POST",
    "path": "/api/fretes/marketplace/propostas/{proposta_id}/reenviar/",
    "input": "CondicoesProposta",
    "response": "Comando<Proposta>",
    "success": [
      201
    ],
    "permission": "AUTORA_ELEGIVEL",
    "path_parameters": {
      "proposta_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "OPORTUNIDADE_FECHADA",
      "PROPOSTA_JA_ATIVA",
      "EMPRESA_INELEGIVEL",
      "ERRO_INTERNO"
    ]
  },
  "S01": {
    "method": "POST",
    "path": "/api/fretes/marketplace/oportunidades/{oportunidade_id}/selecoes/",
    "input": "Selecionar",
    "response": "Comando<Selecao>",
    "success": [
      201
    ],
    "permission": "RESPONSAVEL",
    "path_parameters": {
      "oportunidade_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "VERSAO_SUPERADA",
      "SELECAO_EM_ANDAMENTO",
      "DISPONIBILIDADE_NECESSARIA",
      "EMPRESA_INELEGIVEL",
      "PROPOSTA_RETIRADA",
      "ERRO_INTERNO"
    ]
  },
  "S02": {
    "method": "GET",
    "path": "/api/fretes/marketplace/selecoes/{selecao_id}/",
    "input": null,
    "response": "Selecao",
    "success": [
      200
    ],
    "permission": "PARTES_OU_TRANSPORTADORA_DA_SELECAO",
    "path_parameters": {
      "selecao_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "S03": {
    "method": "GET",
    "path": "/api/fretes/marketplace/oportunidades/{oportunidade_id}/selecoes/",
    "input": null,
    "response": "Lista<Selecao>",
    "success": [
      200
    ],
    "permission": "PARTE_OU_HISTORICO_PROPRIO",
    "path_parameters": {
      "oportunidade_id": "UUID"
    },
    "query": {
      "pagina": "inteiro>=1 default1",
      "tamanho_pagina": "inteiro1..100 default10"
    },
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "PAGINA_INVALIDA",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "S04": {
    "method": "POST",
    "path": "/api/fretes/marketplace/selecoes/{selecao_id}/confirmar/",
    "input": "Controle",
    "response": "Comando<Selecao>",
    "success": [
      200
    ],
    "permission": "TRANSPORTADORA_DA_SELECAO_ELEGIVEL",
    "path_parameters": {
      "selecao_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "SELECAO_EXPIRADA",
      "SELECAO_FINALIZADA",
      "EMPRESA_INELEGIVEL",
      "ERRO_INTERNO"
    ]
  },
  "S05": {
    "method": "POST",
    "path": "/api/fretes/marketplace/selecoes/{selecao_id}/recusar/",
    "input": "Controle",
    "response": "Comando<Selecao>",
    "success": [
      200
    ],
    "permission": "TRANSPORTADORA_DA_SELECAO_ELEGIVEL",
    "path_parameters": {
      "selecao_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "SELECAO_EXPIRADA",
      "SELECAO_FINALIZADA",
      "ERRO_INTERNO"
    ]
  },
  "S06": {
    "method": "POST",
    "path": "/api/fretes/marketplace/selecoes/{selecao_id}/reafirmar-disponibilidade/",
    "input": "Controle",
    "response": "Comando<Disponibilidade>",
    "success": [
      201
    ],
    "permission": "TRANSPORTADORA_DA_SELECAO_ELEGIVEL",
    "path_parameters": {
      "selecao_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CAMPO_NAO_PERMITIDO",
      "CHAVE_OBRIGATORIA",
      "PRECONDICAO_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ESTADO_DESATUALIZADO",
      "ACAO_NAO_PERMITIDA",
      "SERVICO_INDISPONIVEL",
      "SELECAO_FINALIZADA",
      "VERSAO_SUPERADA",
      "DISPONIBILIDADE_JA_REGISTRADA",
      "EMPRESA_INELEGIVEL",
      "SELECAO_NAO_RECUSADA",
      "OPORTUNIDADE_FECHADA",
      "ERRO_INTERNO"
    ]
  },
  "S07": {
    "method": "GET",
    "path": "/api/fretes/marketplace/disponibilidades/{disponibilidade_id}/",
    "input": null,
    "response": "Disponibilidade",
    "success": [
      200
    ],
    "permission": "PARTES_OU_TRANSPORTADORA_DA_SELECAO",
    "path_parameters": {
      "disponibilidade_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "X01": {
    "method": "GET",
    "path": "/api/fretes/marketplace/operacoes-confirmadas/",
    "input": null,
    "response": "OperacaoConfirmada",
    "success": [
      200
    ],
    "permission": "AUTORA_OPERACAO",
    "path_parameters": {},
    "query": {
      "acao": "ID de comando novo do catálogo, obrigatório; procura empresa+ação+Idempotency-Key"
    },
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "CHAVE_OBRIGATORIA",
      "OPERACAO_NAO_LOCALIZADA",
      "ENTRADA_INVALIDA",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  },
  "L01": {
    "method": "POST",
    "path": "/api/fretes/",
    "input": "CriarFreteCompat",
    "response": "FreteDetalheLegado",
    "success": [
      201
    ],
    "permission": "VENDEDORA",
    "path_parameters": {},
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "CHAVE_OBRIGATORIA",
      "CHAVE_REUTILIZADA",
      "ACORDO_NAO_CONFIRMADO",
      "ERRO_INTERNO"
    ]
  },
  "M01": {
    "method": "GET",
    "path": "/api/fretes/marketplace/localidades/municipios/",
    "input": null,
    "response": "Lista<Municipio>",
    "success": [
      200
    ],
    "permission": "EMPRESA_ATIVA",
    "path_parameters": {},
    "query": {
      "pagina": "inteiro>=1 default1",
      "tamanho_pagina": "inteiro1..100 default10",
      "busca": "nome até160 opcional",
      "uf": "sigla válida opcional",
      "codigo": "código IBGE7 dígitos opcional, consulta exata para reuso/hidratação"
    },
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ENTRADA_INVALIDA",
      "PAGINA_INVALIDA",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO",
      "CATALOGO_INDISPONIVEL"
    ]
  },
  "R01": {
    "method": "GET",
    "path": "/api/fretes/marketplace/oportunidades/{oportunidade_id}/operacao-transporte/",
    "input": null,
    "response": "OperacaoTransporte",
    "success": [
      200
    ],
    "permission": "PARTES_OU_CONTRATADA_CONFIRMADA",
    "path_parameters": {
      "oportunidade_id": "UUID"
    },
    "query": {},
    "errors": [
      "AUTENTICACAO_OBRIGATORIA",
      "RECURSO_NAO_ENCONTRADO",
      "ACAO_NAO_PERMITIDA",
      "ERRO_INTERNO"
    ]
  }
} as const;
export type ContratoId = keyof typeof contratosMarketplace;
export type ComandoId = { [K in ContratoId]: typeof contratosMarketplace[K]["method"] extends "POST" ? K : never }[ContratoId];
export type ComandoMktId = Exclude<ComandoId, "L01">;
export type ConsultaId = Exclude<ContratoId, ComandoId>;
export const comandosMkt = Object.keys(contratosMarketplace).filter(id => contratosMarketplace[id as ContratoId].method === "POST" && id !== "L01") as ComandoMktId[];
export const errosMarketplace = {
  "ENTRADA_INVALIDA": {
    "http": 400,
    "message": "Confira os campos indicados."
  },
  "CAMPO_NAO_PERMITIDO": {
    "http": 400,
    "message": "Este campo não pertence à operação."
  },
  "CHAVE_OBRIGATORIA": {
    "http": 400,
    "message": "Não foi possível preparar a operação. Atualize a página."
  },
  "PRECONDICAO_OBRIGATORIA": {
    "http": 400,
    "message": "Atualize os dados antes de confirmar."
  },
  "PAGINA_INVALIDA": {
    "http": 400,
    "message": "Esta página não está disponível. Atualize a lista."
  },
  "AUTENTICACAO_OBRIGATORIA": {
    "http": 401,
    "message": "Entre novamente para continuar."
  },
  "ACAO_NAO_PERMITIDA": {
    "http": 403,
    "message": "Sua empresa não pode realizar esta ação."
  },
  "AUTOCOTACAO_PROIBIDA": {
    "http": 403,
    "message": "As partes deste frete não podem enviar propostas como transportadora."
  },
  "RECURSO_NAO_ENCONTRADO": {
    "http": 404,
    "message": "Recurso não encontrado para sua empresa."
  },
  "OPERACAO_NAO_LOCALIZADA": {
    "http": 404,
    "message": "Não há efeito confirmado disponível. Isso não comprova que a solicitação não foi processada."
  },
  "CHAVE_REUTILIZADA": {
    "http": 409,
    "message": "Esta identificação já foi usada com outro conteúdo. Preserve a operação anterior para conferência."
  },
  "ESTADO_DESATUALIZADO": {
    "http": 409,
    "message": "Os dados mudaram. Atualize e revise antes de continuar."
  },
  "ACORDO_NAO_CONFIRMADO": {
    "http": 409,
    "message": "As empresas precisam confirmar a responsabilidade antes de criar este frete."
  },
  "VERSAO_SUPERADA": {
    "http": 409,
    "message": "Existe uma versão mais recente. Revise as condições atuais."
  },
  "MANIFESTACAO_JA_REGISTRADA": {
    "http": 409,
    "message": "Sua empresa já registrou sua decisão para esta versão."
  },
  "OPORTUNIDADE_EXISTENTE": {
    "http": 409,
    "message": "Este frete já possui uma oportunidade. Abra o registro existente."
  },
  "OPORTUNIDADE_FECHADA": {
    "http": 409,
    "message": "Esta oportunidade não recebe propostas no momento."
  },
  "PROPOSTA_EXISTENTE": {
    "http": 409,
    "message": "Sua empresa já possui uma proposta aqui. Consulte, altere ou reenvie a mesma proposta."
  },
  "PROPOSTA_RETIRADA": {
    "http": 409,
    "message": "A proposta está retirada. Reenvie quando a oportunidade estiver aberta."
  },
  "PROPOSTA_JA_ATIVA": {
    "http": 409,
    "message": "A proposta já está ativa; use a alteração de condições."
  },
  "EMPRESA_INELEGIVEL": {
    "http": 409,
    "message": "A empresa não está elegível para esta operação."
  },
  "SELECAO_EM_ANDAMENTO": {
    "http": 409,
    "message": "Já existe uma seleção aguardando confirmação."
  },
  "SELECAO_FINALIZADA": {
    "http": 409,
    "message": "Esta tentativa já foi finalizada. Consulte o resultado."
  },
  "SELECAO_EXPIRADA": {
    "http": 409,
    "message": "O prazo de confirmação terminou. A responsável decidirá os próximos passos."
  },
  "DISPONIBILIDADE_NECESSARIA": {
    "http": 409,
    "message": "A transportadora precisa reafirmar disponibilidade após a recusa antes de uma nova seleção."
  },
  "DISPONIBILIDADE_JA_REGISTRADA": {
    "http": 409,
    "message": "A disponibilidade para esta recusa já foi registrada; consulte o fato existente."
  },
  "PUBLICACAO_CONGELADA": {
    "http": 409,
    "message": "As condições publicadas não podem ser alteradas neste fluxo."
  },
  "CONVITE_SELECIONADA": {
    "http": 409,
    "message": "Não é possível revogar o convite durante seleção pendente ou contratação confirmada."
  },
  "FLUXO_MARKETPLACE_OBRIGATORIO": {
    "http": 409,
    "message": "Use seleção e confirmação do marketplace para este frete."
  },
  "SERVICO_INDISPONIVEL": {
    "http": 503,
    "message": "Não foi possível confirmar o resultado. Preserve os dados e consulte antes de reenviar."
  },
  "SELECAO_NAO_RECUSADA": {
    "http": 409,
    "message": "Esta tentativa não registra recusa expressa; consulte seu resultado."
  },
  "ROTA_PUBLICA_INCOMPLETA": {
    "http": 409,
    "message": "Complete e valide o município de origem e destino antes de publicar."
  },
  "MUNICIPIO_INVALIDO": {
    "http": 400,
    "message": "Selecione um município válido da lista."
  },
  "CATALOGO_INDISPONIVEL": {
    "http": 503,
    "message": "Não foi possível validar os municípios. Preserve o rascunho e tente novamente."
  },
  "CONVITE_JA_ATIVO": {
    "http": 409,
    "message": "Uma das empresas já está convidada. Atualize a lista e selecione somente novos convites."
  },
  "ERRO_INTERNO": {
    "http": 500,
    "message": "Não foi possível concluir a solicitação. Preserve os dados e consulte antes de reenviar."
  }
} as const;
export type CodigoErro = keyof typeof errosMarketplace;
