// Oito vetores B3 confrontados com referência Python independente. VC03: errata NFC aprovada.
export const vetoresMkt = [
  {
    "id": "VC01",
    "raw": {
      "valor": "1200",
      "prazo_dias": 2,
      "precondicao": "pc1.teste.valor-opaco"
    },
    "documento": {
      "acao": "mkt.P03.v1",
      "autora": "17",
      "caminho": "/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/propostas/",
      "metodo": "POST",
      "versao": "mkt-c1",
      "corpo": {
        "precondicao": "pc1.teste.valor-opaco",
        "valor": "1200.00",
        "prazo_dias": 2,
        "observacao": ""
      }
    },
    "canonico": "{\"acao\":\"mkt.P03.v1\",\"autora\":\"17\",\"caminho\":\"/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/propostas/\",\"corpo\":{\"observacao\":\"\",\"prazo_dias\":2,\"precondicao\":\"pc1.teste.valor-opaco\",\"valor\":\"1200.00\"},\"metodo\":\"POST\",\"versao\":\"mkt-c1\"}",
    "resumo": "81cf408c3fd6feab6c1581c66856ab365ad59d541230dad4cefe8c31cc3a1549"
  },
  {
    "id": "VC02",
    "raw": {
      "precondicao": "pc1.teste.valor-opaco",
      "prazo_dias": 2,
      "valor": "001200.0",
      "observacao": ""
    },
    "documento": {
      "acao": "mkt.P03.v1",
      "autora": "17",
      "caminho": "/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/propostas/",
      "metodo": "POST",
      "versao": "mkt-c1",
      "corpo": {
        "precondicao": "pc1.teste.valor-opaco",
        "valor": "1200.00",
        "prazo_dias": 2,
        "observacao": ""
      }
    },
    "canonico": "{\"acao\":\"mkt.P03.v1\",\"autora\":\"17\",\"caminho\":\"/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/propostas/\",\"corpo\":{\"observacao\":\"\",\"prazo_dias\":2,\"precondicao\":\"pc1.teste.valor-opaco\",\"valor\":\"1200.00\"},\"metodo\":\"POST\",\"versao\":\"mkt-c1\"}",
    "resumo": "81cf408c3fd6feab6c1581c66856ab365ad59d541230dad4cefe8c31cc3a1549"
  },
  {
    "id": "VC03",
    "raw": {
      "valor": "1200.00",
      "prazo_dias": 2,
      "precondicao": "pc1.teste.valor-opaco",
      "observacao": "  Observação\r\nFictícia  "
    },
    "documento": {
      "acao": "mkt.P03.v1",
      "autora": "17",
      "caminho": "/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/propostas/",
      "metodo": "POST",
      "versao": "mkt-c1",
      "corpo": {
        "precondicao": "pc1.teste.valor-opaco",
        "valor": "1200.00",
        "prazo_dias": 2,
        "observacao": "Observação\nFictícia"
      }
    },
    "canonico": "{\"acao\":\"mkt.P03.v1\",\"autora\":\"17\",\"caminho\":\"/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/propostas/\",\"corpo\":{\"observacao\":\"Observação\\nFictícia\",\"prazo_dias\":2,\"precondicao\":\"pc1.teste.valor-opaco\",\"valor\":\"1200.00\"},\"metodo\":\"POST\",\"versao\":\"mkt-c1\"}",
    "resumo": "920e7a49d58564d035bff3a112cdb018985cfc93d5b621e8b6cf50ceeb1def77"
  },
  {
    "id": "VC04",
    "raw": {
      "observacao": "Observa??o\nFict?cia",
      "prazo_dias": 2,
      "precondicao": "pc1.teste.valor-opaco",
      "valor": "1200.00"
    },
    "documento": {
      "acao": "mkt.P03.v1",
      "autora": "17",
      "caminho": "/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/propostas/",
      "metodo": "POST",
      "versao": "mkt-c1",
      "corpo": {
        "precondicao": "pc1.teste.valor-opaco",
        "valor": "1200.00",
        "prazo_dias": 2,
        "observacao": "Observa??o\nFict?cia"
      }
    },
    "canonico": "{\"acao\":\"mkt.P03.v1\",\"autora\":\"17\",\"caminho\":\"/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/propostas/\",\"corpo\":{\"observacao\":\"Observa??o\\nFict?cia\",\"prazo_dias\":2,\"precondicao\":\"pc1.teste.valor-opaco\",\"valor\":\"1200.00\"},\"metodo\":\"POST\",\"versao\":\"mkt-c1\"}",
    "resumo": "c5996a3cd543468e79f85d49652ca10f06632e9dc7039be322c8285abcb8b4e5"
  },
  {
    "id": "VC05",
    "raw": {
      "observacao": "",
      "prazo_dias": 2,
      "precondicao": "pc1.teste.outro-token",
      "valor": "1200.00"
    },
    "documento": {
      "acao": "mkt.P03.v1",
      "autora": "17",
      "caminho": "/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/propostas/",
      "metodo": "POST",
      "versao": "mkt-c1",
      "corpo": {
        "precondicao": "pc1.teste.outro-token",
        "valor": "1200.00",
        "prazo_dias": 2,
        "observacao": ""
      }
    },
    "canonico": "{\"acao\":\"mkt.P03.v1\",\"autora\":\"17\",\"caminho\":\"/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/propostas/\",\"corpo\":{\"observacao\":\"\",\"prazo_dias\":2,\"precondicao\":\"pc1.teste.outro-token\",\"valor\":\"1200.00\"},\"metodo\":\"POST\",\"versao\":\"mkt-c1\"}",
    "resumo": "f0351ff5208385bd3a2c3d28213198818e6bcf9ada18a2465b98d662c38cd2c9"
  },
  {
    "id": "VC06",
    "raw": {
      "observacao": "",
      "prazo_dias": 2,
      "precondicao": "pc1.teste.valor-opaco",
      "valor": "1200.00"
    },
    "documento": {
      "acao": "mkt.P03.v1",
      "autora": "17",
      "caminho": "/api/fretes/marketplace/oportunidades/22222222-2222-4222-8222-222222222222/propostas/",
      "metodo": "POST",
      "versao": "mkt-c1",
      "corpo": {
        "precondicao": "pc1.teste.valor-opaco",
        "valor": "1200.00",
        "prazo_dias": 2,
        "observacao": ""
      }
    },
    "canonico": "{\"acao\":\"mkt.P03.v1\",\"autora\":\"17\",\"caminho\":\"/api/fretes/marketplace/oportunidades/22222222-2222-4222-8222-222222222222/propostas/\",\"corpo\":{\"observacao\":\"\",\"prazo_dias\":2,\"precondicao\":\"pc1.teste.valor-opaco\",\"valor\":\"1200.00\"},\"metodo\":\"POST\",\"versao\":\"mkt-c1\"}",
    "resumo": "1a17662d47ce0b19fdc8a9246b3feae0dadfe7d8dc448a5f3aea547eb0391413"
  },
  {
    "id": "VC07",
    "raw": {
      "transportadoras": [
        18,
        17
      ],
      "precondicao": "pc1.teste.lote"
    },
    "documento": {
      "acao": "mkt.I02.v1",
      "autora": "1",
      "caminho": "/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/convites/",
      "metodo": "POST",
      "versao": "mkt-c1",
      "corpo": {
        "precondicao": "pc1.teste.lote",
        "transportadoras": [
          17,
          18
        ]
      }
    },
    "canonico": "{\"acao\":\"mkt.I02.v1\",\"autora\":\"1\",\"caminho\":\"/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/convites/\",\"corpo\":{\"precondicao\":\"pc1.teste.lote\",\"transportadoras\":[17,18]},\"metodo\":\"POST\",\"versao\":\"mkt-c1\"}",
    "resumo": "f7d56f238d5bd03ec6b8939a210f1288b6155d9b10f6077362402cefc7f047bc"
  },
  {
    "id": "VC08",
    "raw": {
      "precondicao": "pc1.teste.lote",
      "transportadoras": [
        17,
        18
      ]
    },
    "documento": {
      "acao": "mkt.I02.v1",
      "autora": "1",
      "caminho": "/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/convites/",
      "metodo": "POST",
      "versao": "mkt-c1",
      "corpo": {
        "precondicao": "pc1.teste.lote",
        "transportadoras": [
          17,
          18
        ]
      }
    },
    "canonico": "{\"acao\":\"mkt.I02.v1\",\"autora\":\"1\",\"caminho\":\"/api/fretes/marketplace/oportunidades/11111111-1111-4111-8111-111111111111/convites/\",\"corpo\":{\"precondicao\":\"pc1.teste.lote\",\"transportadoras\":[17,18]},\"metodo\":\"POST\",\"versao\":\"mkt-c1\"}",
    "resumo": "f7d56f238d5bd03ec6b8939a210f1288b6155d9b10f6077362402cefc7f047bc"
  }
] as const;
