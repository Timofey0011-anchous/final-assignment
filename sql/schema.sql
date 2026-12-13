CREATE SCHEMA desk;
SET search_path = desk, pg_catalog;

CREATE TABLE device (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tag varchar(12) NOT NULL UNIQUE
        CHECK (tag ~ '^[A-Z0-9][A-Z0-9-]{1,11}$'),
    title varchar(60) NOT NULL CHECK (title ~ '[^[:space:]]')
);

CREATE TABLE holder (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    card varchar(8) NOT NULL UNIQUE CHECK (card ~ '^[0-9]{4,8}$'),
    cohort varchar(20) NOT NULL CHECK (cohort ~ '[^[:space:]]')
);

CREATE TABLE loan (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_id integer NOT NULL REFERENCES device(id),
    holder_id integer NOT NULL REFERENCES holder(id),
    issued date NOT NULL DEFAULT current_date,
    due date NOT NULL,
    returned date,
    CHECK (due BETWEEN issued AND issued + 30),
    CHECK (returned >= issued)
);

-- Повторная выдача возможна только после возврата.
CREATE UNIQUE INDEX one_open ON loan(device_id)
    WHERE returned IS NULL;
CREATE INDEX by_issue ON loan(issued);
CREATE INDEX by_holder ON loan(holder_id);
CREATE INDEX by_device ON loan(device_id);

CREATE TABLE audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    loan_id integer NOT NULL REFERENCES loan(id),
    action varchar(8) NOT NULL CHECK (action IN ('Выдача','Возврат')),
    actor name NOT NULL DEFAULT session_user,
    logged timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- У открытой записи можно изменить только дату возврата.
CREATE FUNCTION check_loan() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, desk, pg_temp AS $$
BEGIN
    IF OLD.returned IS NOT NULL OR NEW.returned IS NULL
       OR (NEW.id, NEW.device_id, NEW.holder_id, NEW.issued, NEW.due)
       IS DISTINCT FROM
          (OLD.id, OLD.device_id, OLD.holder_id, OLD.issued, OLD.due)
       OR NEW.returned <> current_date THEN
        RAISE EXCEPTION 'Недопустимое изменение выдачи';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER guard_return BEFORE UPDATE ON loan
    FOR EACH ROW EXECUTE FUNCTION check_loan();

-- Журнал входит в ту же транзакцию, что и сама операция.
CREATE FUNCTION write_log() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, desk, pg_temp AS $$
BEGIN
    INSERT INTO audit(loan_id, action)
    VALUES (NEW.id, CASE WHEN TG_OP = 'INSERT'
                        THEN 'Выдача' ELSE 'Возврат' END);
    RETURN NEW;
END $$;
CREATE TRIGGER log_loan AFTER INSERT OR UPDATE ON loan
    FOR EACH ROW EXECUTE FUNCTION write_log();

-- Ввод выполняется от имени владельца без права входа.
CREATE PROCEDURE issue(p_device int, p_holder int, p_due date)
LANGUAGE plpgsql SECURITY DEFINER SET timezone = 'Asia/Novosibirsk'
SET search_path = pg_catalog, desk, pg_temp AS $$
BEGIN
    IF p_due IS NULL OR p_due NOT BETWEEN current_date AND current_date + 30 THEN
        RAISE EXCEPTION 'Срок возврата должен быть в пределах 30 дней';
    END IF;
    INSERT INTO loan(device_id, holder_id, due)
    VALUES (p_device, p_holder, p_due);
EXCEPTION WHEN unique_violation THEN
    RAISE EXCEPTION 'Устройство уже выдано';
END $$;

-- Закрывается конкретная выдача, даже если страница устарела.
CREATE PROCEDURE take_back(p_loan int)
LANGUAGE plpgsql SECURITY DEFINER SET timezone = 'Asia/Novosibirsk'
SET search_path = pg_catalog, desk, pg_temp AS $$
BEGIN
    UPDATE loan SET returned = current_date
    WHERE id = p_loan AND returned IS NULL;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Открытая выдача не найдена';
    END IF;
END $$;

CREATE VIEW catalog AS
SELECT d.id, d.tag, d.title, l.id IS NULL AS free
FROM device d LEFT JOIN loan l
    ON l.device_id = d.id AND l.returned IS NULL;

CREATE VIEW history AS
SELECT l.id, d.tag, d.title, h.card, h.cohort,
       l.issued, l.due, l.returned
FROM loan l JOIN device d ON d.id = l.device_id
JOIN holder h ON h.id = l.holder_id;

-- На конец дня возврат в выбранную дату уже учтён.
CREATE FUNCTION overdue(p_day date)
RETURNS TABLE(tag varchar, card varchar, cohort varchar, due date, days int)
LANGUAGE plpgsql STABLE SET timezone = 'Asia/Novosibirsk'
SET search_path = pg_catalog, desk, pg_temp AS $$
BEGIN
    IF p_day IS NULL OR NOT isfinite(p_day) OR p_day > current_date THEN
        RAISE EXCEPTION 'Проверьте дату отчёта' USING ERRCODE = '22023';
    END IF;
    RETURN QUERY
    SELECT h.tag, h.card, h.cohort, h.due, p_day - h.due
    FROM history h
    WHERE h.issued <= p_day AND h.due < p_day
      AND (h.returned IS NULL OR h.returned > p_day)
    ORDER BY h.due, h.tag;
END $$;

-- Устройства без выдач сохраняются в сводке.
CREATE FUNCTION turnover(p_start date, p_end date)
RETURNS TABLE(tag varchar, title varchar, total bigint, closed bigint)
LANGUAGE plpgsql STABLE SET timezone = 'Asia/Novosibirsk'
SET search_path = pg_catalog, desk, pg_temp AS $$
BEGIN
    IF p_start IS NULL OR p_end IS NULL OR p_start > p_end
       OR NOT isfinite(p_start) OR NOT isfinite(p_end)
       OR p_end > current_date THEN
        RAISE EXCEPTION 'Проверьте период' USING ERRCODE = '22023';
    END IF;
    RETURN QUERY
    SELECT d.tag, d.title, count(l.id),
           count(l.id) FILTER (WHERE l.returned <= p_end)
    FROM device d LEFT JOIN loan l ON l.device_id = d.id
        AND l.issued BETWEEN p_start AND p_end
    GROUP BY d.id ORDER BY count(l.id) DESC, d.tag;
END $$;

REVOKE ALL ON SCHEMA desk FROM PUBLIC;
REVOKE ALL ON ALL ROUTINES IN SCHEMA desk FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA desk FROM PUBLIC;
GRANT USAGE ON SCHEMA desk TO lab_guest;
GRANT SELECT ON catalog TO lab_guest;
GRANT SELECT ON device, holder, loan, history TO lab_operator;
GRANT EXECUTE ON PROCEDURE issue(int,int,date),
    take_back(int) TO lab_operator;
GRANT EXECUTE ON FUNCTION overdue(date),
    turnover(date,date) TO lab_operator;
GRANT INSERT (tag,title) ON device TO lab_admin;
GRANT INSERT (card,cohort) ON holder TO lab_admin;
GRANT SELECT ON audit TO lab_admin;
