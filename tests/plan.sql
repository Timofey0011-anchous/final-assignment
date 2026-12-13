-- Для владельца учебной БД. Измерение на временной копии без изменения desk.
BEGIN;
CREATE TEMP TABLE sample AS
SELECT n AS id, date '2024-01-01' + n % 1000 AS issued
FROM generate_series(1,100000) AS n;
ANALYZE sample;
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF)
SELECT count(*) FROM sample WHERE issued = date '2025-01-01';
CREATE INDEX sample_issue ON sample(issued);
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF)
SELECT count(*) FROM sample WHERE issued = date '2025-01-01';
ROLLBACK;
