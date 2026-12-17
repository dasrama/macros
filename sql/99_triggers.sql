-- Database triggers: automatic audit logging on indicator_values updates

CREATE OR REPLACE FUNCTION trg_log_audit_log_fn()
RETURNS TRIGGER AS $$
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
            'Automatic database trigger audit',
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

DROP TRIGGER IF EXISTS trg_log_audit_log ON indicator_values;
CREATE TRIGGER trg_log_audit_log
BEFORE UPDATE ON indicator_values
FOR EACH ROW
EXECUTE FUNCTION trg_log_audit_log_fn();
