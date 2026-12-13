-- Учебные номера, без персональных данных. Только в пустой схеме.
SET search_path = desk, pg_catalog;
INSERT INTO device(tag,title) VALUES
 ('NB-01','Ноутбук Lenovo V15'), ('NB-02','Ноутбук Lenovo V15'),
 ('PJ-01','Проектор Epson EB-X49'), ('TB-01','Планшет Galaxy Tab A8'),
 ('CM-01','Камера Logitech C920'), ('HD-01','Диск SSD 1 ТБ');
INSERT INTO holder(card,cohort) VALUES
 ('1001','ЛАБ-01'),('1002','ЛАБ-01'),('1003','ЛАБ-02'),('1004','ЛАБ-03');
-- История импортируется отдельно от журнала действий пользователей.
ALTER TABLE loan DISABLE TRIGGER log_loan;
INSERT INTO loan(device_id,holder_id,issued,due,returned) VALUES
 (1,1,'2026-12-07','2026-12-08','2026-12-08'),
 (1,2,'2026-12-09','2026-12-10',NULL),
 (2,1,'2026-12-08','2026-12-10','2026-12-12'),
 (3,3,'2026-12-10','2026-12-11','2026-12-11'),
 (4,4,'2026-12-11','2026-12-14',NULL),
 (5,3,'2026-12-12','2026-12-13',NULL),
 (3,1,'2026-12-14','2026-12-15',NULL);
ALTER TABLE loan ENABLE TRIGGER log_loan;
