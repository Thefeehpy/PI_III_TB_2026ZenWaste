from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [('mtr', '0012_recebimentodestinadora_eventorecebimentomtr_and_more')]
    operations = [migrations.RunSQL(
        """CREATE FUNCTION mtr_dest_congelar() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'RECEBIMENTO_NAO_EXCLUIVEL'; END IF;
 IF ROW(OLD.empresa_id,OLD.unidade,OLD.numero,OLD.original,OLD.original_sha256,OLD.vinculo_id)
    IS DISTINCT FROM ROW(NEW.empresa_id,NEW.unidade,NEW.numero,NEW.original,NEW.original_sha256,NEW.vinculo_id)
 THEN RAISE EXCEPTION 'ORIGEM_RECEBIMENTO_IMUTAVEL'; END IF;
 IF OLD.tentativas>0 AND (NEW.tentativas<>OLD.tentativas OR
    ROW(OLD.dados,OLD.versao,OLD.revisao,OLD.revisao_sha256,OLD.operador_id)
    IS DISTINCT FROM ROW(NEW.dados,NEW.versao,NEW.revisao,NEW.revisao_sha256,NEW.operador_id))
 THEN RAISE EXCEPTION 'RECEBIMENTO_CONGELADO'; END IF;
 IF OLD.estado IN ('CONFIRMADO','SIMULADO') AND NEW IS DISTINCT FROM OLD
 THEN RAISE EXCEPTION 'RESULTADO_RECEBIMENTO_IMUTAVEL'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER mtr_dest_guard BEFORE UPDATE OR DELETE ON mtr_recebimentodestinadora
 FOR EACH ROW EXECUTE FUNCTION mtr_dest_congelar();
CREATE FUNCTION mtr_dest_evento_imutavel() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'EVENTO_RECEBIMENTO_IMUTAVEL'; END $$;
CREATE TRIGGER mtr_dest_evento_guard BEFORE UPDATE OR DELETE ON mtr_eventorecebimentomtr
 FOR EACH ROW EXECUTE FUNCTION mtr_dest_evento_imutavel();""",
        """DROP TRIGGER mtr_dest_evento_guard ON mtr_eventorecebimentomtr;
DROP FUNCTION mtr_dest_evento_imutavel();
DROP TRIGGER mtr_dest_guard ON mtr_recebimentodestinadora;
DROP FUNCTION mtr_dest_congelar();"""
    )]
