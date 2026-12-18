-- Database triggers: ingestion guard + automatic audit logging on indicator_values

CREATE OR REPLACE FUNCTION trg_guard_indicator_values_fn()
RETURNS TRIGGER AS $$
DECLARE
    v_source TEXT := current_setting('app.ingestion_source', true);
BEGIN
    IF v_source IS NULL OR v_source NOT IN ('scraper', 'local_excel') THEN
        RAISE EXCEPTION 'Direct modifications to indicator_values are blocked (app.ingestion_source=%). Use scraper or local Excel ingestion.', COALESCE(v_source, 'NULL');
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_01_guard_indicator_values ON indicator_values;
CREATE TRIGGER trg_01_guard_indicator_values
BEFORE INSERT OR UPDATE OR DELETE ON indicator_values
FOR EACH ROW
EXECUTE FUNCTION trg_guard_indicator_values_fn();


CREATE OR REPLACE FUNCTION trg_log_audit_log_fn()
RETURNS TRIGGER AS $$
DECLARE
    v_reason TEXT := COALESCE(NULLIF(current_setting('app.revision_reason', true), ''), 'Manual SQL update');
BEGIN
    IF OLD.value IS DISTINCT FROM NEW.value THEN
        INSERT INTO audit_logs (
            indicator_id,
            indicator_value_id,
            downloaded_file_id,
            value_date,
            previous_value,
            new_value,
            value_difference,
            pct_change,
            revision_reason,
            revision_timestamp,
            created_at,
            updated_at
        ) VALUES (
            OLD.indicator_id,
            OLD.id,
            NEW.downloaded_file_id,
            OLD.value_date,
            OLD.value,
            NEW.value,
            NEW.value - OLD.value,
            CASE WHEN OLD.value <> 0 THEN ((NEW.value - OLD.value) / OLD.value) * 100.0 ELSE NULL END,
            v_reason,
            NOW(),
            NOW(),
            NOW()
        );
        NEW.is_revised := TRUE;
        NEW.revision_number := OLD.revision_number + 1;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_02_log_audit_log ON indicator_values;
DROP TRIGGER IF EXISTS trg_log_audit_log ON indicator_values;
CREATE TRIGGER trg_02_log_audit_log
BEFORE UPDATE ON indicator_values
FOR EACH ROW
EXECUTE FUNCTION trg_log_audit_log_fn();
