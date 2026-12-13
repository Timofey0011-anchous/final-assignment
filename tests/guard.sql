-- Для свежей демонстрационной базы. Требуются права владельца.
BEGIN;
SET LOCAL ROLE lab_owner;
DO $$
BEGIN
    IF (SELECT count(*) FROM pg_trigger
        WHERE tgrelid = 'desk.loan'::regclass
          AND tgname IN ('guard_return','log_loan') AND tgenabled='O') <> 2 THEN
        RAISE EXCEPTION 'Проверьте состояние триггеров';
    END IF;
    BEGIN
        UPDATE desk.loan SET due = date '2026-12-11' WHERE id = 2;
        RAISE EXCEPTION 'Нет ожидаемого запрета';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM <> 'Недопустимое изменение выдачи' THEN
            RAISE;
        END IF;
        RAISE NOTICE 'OK. %', SQLERRM;
    END;
END $$;
ROLLBACK;
