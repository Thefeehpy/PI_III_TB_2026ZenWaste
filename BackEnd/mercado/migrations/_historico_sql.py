"""SQL congelado da 0001; novas regras exigem nova migration."""

CRIAR = r"""
CREATE FUNCTION market_impedir_mutacao_historico() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'MARKET_HISTORICO_IMUTAVEL';
END $$;
CREATE TRIGGER market_serie_imutavel BEFORE UPDATE OR DELETE ON market_seriereferenciamercado
FOR EACH ROW EXECUTE FUNCTION market_impedir_mutacao_historico();
CREATE TRIGGER market_observacao_imutavel BEFORE UPDATE OR DELETE ON market_observacaoreferenciamercado
FOR EACH ROW EXECUTE FUNCTION market_impedir_mutacao_historico();

CREATE FUNCTION market_validar_observacao() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE fonte_serie text; fonte_execucao text; estado text;
        anterior market_observacaoreferenciamercado%ROWTYPE;
BEGIN
    SELECT fonte INTO fonte_serie FROM market_seriereferenciamercado WHERE id = NEW.serie_id;
    SELECT fonte, status INTO fonte_execucao, estado FROM market_execucaoimportacaomercado
        WHERE id = NEW.execucao_id FOR UPDATE;
    IF estado IS DISTINCT FROM 'processando' OR fonte_serie IS DISTINCT FROM fonte_execucao THEN
        RAISE EXCEPTION 'MARKET_EXECUCAO_OU_FONTE_INVALIDA';
    END IF;
    IF NEW.revisao_anterior_id IS NULL THEN
        IF NEW.revisao <> 1 THEN RAISE EXCEPTION 'MARKET_REVISAO_INVALIDA'; END IF;
    ELSE
        SELECT * INTO anterior FROM market_observacaoreferenciamercado WHERE id = NEW.revisao_anterior_id;
        IF anterior.id IS NULL OR anterior.serie_id <> NEW.serie_id
           OR anterior.periodo_inicio <> NEW.periodo_inicio OR anterior.periodo_fim <> NEW.periodo_fim
           OR NEW.revisao <> anterior.revisao + 1
           OR NOT EXISTS (SELECT 1 FROM market_execucaoimportacaomercado
                          WHERE id = anterior.execucao_id AND status = 'publicada') THEN
            RAISE EXCEPTION 'MARKET_REVISAO_INVALIDA';
        END IF;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER market_observacao_validada BEFORE INSERT ON market_observacaoreferenciamercado
FOR EACH ROW EXECUTE FUNCTION market_validar_observacao();

CREATE FUNCTION market_proteger_execucao() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE validos bigint; lacunas bigint; prefixo jsonb;
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'processando' THEN RAISE EXCEPTION 'MARKET_EXECUCAO_INICIAL_INVALIDA'; END IF;
        RETURN NEW;
    END IF;
    IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'MARKET_AUDITORIA_IMUTAVEL'; END IF;
    IF OLD.status = 'publicada' THEN
        IF jsonb_typeof(NEW.tentativas) IS DISTINCT FROM 'array' THEN
            RAISE EXCEPTION 'MARKET_AUDITORIA_SOMENTE_ACRESCIMO';
        END IF;
        SELECT coalesce(jsonb_agg(value ORDER BY ordinality), '[]'::jsonb) INTO prefixo
            FROM jsonb_array_elements(NEW.tentativas) WITH ORDINALITY
            WHERE ordinality <= jsonb_array_length(OLD.tentativas);
        IF (to_jsonb(NEW) - 'tentativas') IS DISTINCT FROM (to_jsonb(OLD) - 'tentativas')
            OR prefixo IS DISTINCT FROM OLD.tentativas
            OR jsonb_array_length(NEW.tentativas) <= jsonb_array_length(OLD.tentativas) THEN
            RAISE EXCEPTION 'MARKET_EXECUCAO_IMUTAVEL';
        END IF;
        RETURN NEW;
    END IF;
    IF ROW(NEW.id, NEW.fonte, NEW.artefato_sha256, NEW.versao_parser,
        NEW.fonte_url, NEW.parametros, NEW.coletado_em) IS DISTINCT FROM
        ROW(OLD.id, OLD.fonte, OLD.artefato_sha256, OLD.versao_parser,
        OLD.fonte_url, OLD.parametros, OLD.coletado_em) THEN
        RAISE EXCEPTION 'MARKET_EXECUCAO_IMUTAVEL';
    END IF;
    IF NEW.status = 'publicada' THEN
        SELECT count(*) FILTER (WHERE valor IS NOT NULL), count(*) FILTER (WHERE valor IS NULL)
            INTO validos, lacunas FROM market_observacaoreferenciamercado WHERE execucao_id = NEW.id;
        IF validos = 0 OR NEW.total_validos <> validos OR NEW.total_lacunas <> lacunas
           OR NEW.finalizado_em IS NULL OR NEW.codigo_falha <> '' OR NEW.artefato_sha256 IS NULL THEN
            RAISE EXCEPTION 'MARKET_LOTE_INCOMPLETO';
        END IF;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER market_execucao_protegida BEFORE INSERT OR UPDATE OR DELETE ON market_execucaoimportacaomercado
FOR EACH ROW EXECUTE FUNCTION market_proteger_execucao();
"""

REMOVER = r"""
DROP TRIGGER market_execucao_protegida ON market_execucaoimportacaomercado;
DROP FUNCTION market_proteger_execucao();
DROP TRIGGER market_observacao_validada ON market_observacaoreferenciamercado;
DROP FUNCTION market_validar_observacao();
DROP TRIGGER market_observacao_imutavel ON market_observacaoreferenciamercado;
DROP TRIGGER market_serie_imutavel ON market_seriereferenciamercado;
DROP FUNCTION market_impedir_mutacao_historico();
"""
