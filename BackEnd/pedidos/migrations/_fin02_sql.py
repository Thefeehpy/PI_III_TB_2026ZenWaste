"""SQL congelado da migration 0013. Restrições adicionais PostgreSQL FIN-02."""

CRIAR = r"""
CREATE FUNCTION fin02_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE t pedidos_paymentattempt; o pedidos_obrigacaopagamento; r pedidos_registrofinanceiro;
BEGIN
 IF TG_TABLE_NAME IN ('pedidos_registrofinanceiro','pedidos_recursopagamento') AND TG_OP <> 'INSERT' THEN
   RAISE EXCEPTION 'FIN02_REGISTRO_IMUTAVEL' USING ERRCODE='23514';
 END IF;
 IF TG_TABLE_NAME='pedidos_obrigacaopagamento' AND TG_OP <> 'INSERT' THEN
   IF TG_OP='DELETE' OR (to_jsonb(NEW)-'revisao') IS DISTINCT FROM (to_jsonb(OLD)-'revisao') OR NEW.revisao < OLD.revisao THEN
     RAISE EXCEPTION 'FIN02_OBRIGACAO_IMUTAVEL' USING ERRCODE='23514';
   END IF;
 END IF;
 IF TG_TABLE_NAME='pedidos_paymentattempt' AND TG_OP='UPDATE' THEN
   IF OLD.obrigacao_id IS NULL AND NEW.obrigacao_id IS NOT NULL THEN
     RAISE EXCEPTION 'FIN02_LEGADO_NAO_CONVERTIVEL' USING ERRCODE='23514';
   END IF;
   IF OLD.obrigacao_id IS NOT NULL AND (
     (to_jsonb(NEW)-ARRAY['situacao','financeiro_situacao','conciliacao','ocupa_obrigacao','confirmacao_id','checkpoint_id','atualizado_em'])
      IS DISTINCT FROM (to_jsonb(OLD)-ARRAY['situacao','financeiro_situacao','conciliacao','ocupa_obrigacao','confirmacao_id','checkpoint_id','atualizado_em'])
     OR (OLD.confirmacao_id IS NOT NULL AND NEW.confirmacao_id IS DISTINCT FROM OLD.confirmacao_id)) THEN
     RAISE EXCEPTION 'FIN02_CONTEXTO_IMUTAVEL' USING ERRCODE='23514';
   END IF;
 END IF;
 IF TG_TABLE_NAME='pedidos_paymentattempt' THEN
 IF TG_OP<>'DELETE' AND NEW.obrigacao_id IS NOT NULL THEN
   SELECT * INTO STRICT o FROM pedidos_obrigacaopagamento WHERE id=NEW.obrigacao_id;
   IF NEW.pedido_id<>o.pedido_id OR NEW.finalidade<>o.finalidade OR NEW.moeda<>o.moeda OR NEW.valor_centavos<>o.valor_centavos THEN
     RAISE EXCEPTION 'FIN02_OBRIGACAO_DIVERGENTE' USING ERRCODE='23514';
   END IF;
   IF NEW.confirmacao_id IS NOT NULL THEN
     SELECT * INTO STRICT r FROM pedidos_registrofinanceiro WHERE id=NEW.confirmacao_id;
     IF r.tentativa_id<>NEW.id_tentativa_pagamento OR r.tipo<>'confirmacao' THEN
       RAISE EXCEPTION 'FIN02_CONFIRMACAO_DIVERGENTE' USING ERRCODE='23514';
     END IF;
   END IF;
   IF NEW.checkpoint_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM pedidos_registrofinanceiro WHERE id=NEW.checkpoint_id AND tentativa_id=NEW.id_tentativa_pagamento AND tipo='checkpoint') THEN
     RAISE EXCEPTION 'FIN02_CHECKPOINT_DIVERGENTE' USING ERRCODE='23514';
   END IF;
 END IF;
 END IF;
 IF TG_TABLE_NAME='pedidos_recursopagamento' AND TG_OP='INSERT' THEN
   SELECT * INTO STRICT t FROM pedidos_paymentattempt WHERE id_tentativa_pagamento=NEW.tentativa_id;
   IF t.obrigacao_id IS NULL OR (t.provedor,t.ambiente,t.conta_recebedora_ref,t.aplicacao_ref)
      IS DISTINCT FROM (NEW.provedor,NEW.ambiente,NEW.conta_recebedora_ref,NEW.aplicacao_ref) THEN
     RAISE EXCEPTION 'FIN02_RECURSO_DIVERGENTE' USING ERRCODE='23514';
   END IF;
 END IF;
 IF TG_TABLE_NAME='pedidos_registrofinanceiro' AND TG_OP='INSERT' THEN
   IF NEW.tentativa_id IS NOT NULL THEN
     SELECT * INTO STRICT t FROM pedidos_paymentattempt WHERE id_tentativa_pagamento=NEW.tentativa_id;
     IF NEW.obrigacao_id IS DISTINCT FROM t.obrigacao_id OR t.obrigacao_id IS NULL OR
        (NEW.recurso_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM pedidos_recursopagamento WHERE id=NEW.recurso_id AND tentativa_id=t.id_tentativa_pagamento)) THEN
       RAISE EXCEPTION 'FIN02_REGISTRO_DIVERGENTE' USING ERRCODE='23514';
     END IF;
   ELSIF NEW.inbox_id IS NULL OR NEW.tipo<>'auditoria' OR NEW.obrigacao_id IS NOT NULL OR NEW.recurso_id IS NOT NULL THEN
     RAISE EXCEPTION 'FIN02_ORFAO_INVALIDO' USING ERRCODE='23514';
   END IF;
 END IF;
 IF TG_TABLE_NAME='pedidos_webhookevent' AND TG_OP='UPDATE' THEN
   IF OLD.financeiro_versao IS NULL AND NEW.financeiro_versao IS NOT NULL OR OLD.financeiro_versao=2 AND (
     (to_jsonb(NEW)-ARRAY['pagamento_id','processado','estado','codigo_erro','tentativas','lease_token','lease_ate'])
     IS DISTINCT FROM (to_jsonb(OLD)-ARRAY['pagamento_id','processado','estado','codigo_erro','tentativas','lease_token','lease_ate'])
     OR OLD.estado='divergente' AND NEW.estado<>'divergente') THEN
     RAISE EXCEPTION 'FIN02_INBOX_IMUTAVEL' USING ERRCODE='23514';
   END IF;
 END IF;
 IF TG_TABLE_NAME='pedidos_order' AND TG_OP='UPDATE' THEN
 IF OLD.financeiro_versao=2 THEN
   IF (NEW.financeiro_versao,NEW.snapshot_financeiro,NEW.snapshot_financeiro_sha256,NEW.empresa_compradora_id,NEW.anuncio_id,
       NEW.quantidade_negociada,NEW.preco_unitario_acordado,NEW.valor_total,NEW.modalidade_entrega,NEW.reserva_expira_em,
       NEW.item_nome_residuo,NEW.item_categoria,NEW.item_unidade)
      IS DISTINCT FROM (OLD.financeiro_versao,OLD.snapshot_financeiro,OLD.snapshot_financeiro_sha256,OLD.empresa_compradora_id,OLD.anuncio_id,
       OLD.quantidade_negociada,OLD.preco_unitario_acordado,OLD.valor_total,OLD.modalidade_entrega,OLD.reserva_expira_em,
       OLD.item_nome_residuo,OLD.item_categoria,OLD.item_unidade) OR OLD.material_cumprido AND NOT NEW.material_cumprido THEN
     RAISE EXCEPTION 'FIN02_SNAPSHOT_IMUTAVEL' USING ERRCODE='23514';
   END IF;
 END IF;
 END IF;
 IF TG_TABLE_NAME='pedidos_efeitocomercialpagamento' THEN
   IF TG_OP='DELETE' OR TG_OP='UPDATE' AND OLD.estado='aplicado' AND NEW IS DISTINCT FROM OLD THEN
     RAISE EXCEPTION 'FIN02_EFEITO_IMUTAVEL' USING ERRCODE='23514';
   END IF;
   SELECT * INTO STRICT t FROM pedidos_paymentattempt WHERE id_tentativa_pagamento=NEW.tentativa_id;
   IF NEW.obrigacao_id IS DISTINCT FROM t.obrigacao_id OR NEW.confirmacao_id IS DISTINCT FROM t.confirmacao_id THEN
     RAISE EXCEPTION 'FIN02_EFEITO_DIVERGENTE' USING ERRCODE='23514';
   END IF;
 END IF;
 IF TG_OP='DELETE' THEN RETURN OLD; END IF;
 RETURN NEW;
END $$;
"""

TABELAS = ("pedidos_obrigacaopagamento", "pedidos_recursopagamento", "pedidos_registrofinanceiro",
           "pedidos_paymentattempt", "pedidos_webhookevent", "pedidos_order", "pedidos_efeitocomercialpagamento")
CRIAR += "\n".join(f"CREATE TRIGGER fin02_guard BEFORE INSERT OR UPDATE OR DELETE ON {t} FOR EACH ROW EXECUTE FUNCTION fin02_guard();" for t in TABELAS)
REMOVER = "\n".join(f"DROP TRIGGER fin02_guard ON {t};" for t in TABELAS) + "\nDROP FUNCTION fin02_guard();"
