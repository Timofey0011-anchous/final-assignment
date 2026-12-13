-- Один раз на отдельном учебном экземпляре PostgreSQL.
CREATE ROLE lab_owner NOLOGIN;
CREATE ROLE lab_admin NOLOGIN;
CREATE ROLE lab_operator NOLOGIN;
CREATE ROLE lab_guest NOLOGIN;
GRANT lab_guest TO lab_operator;
GRANT lab_operator TO lab_admin;
CREATE ROLE desk_admin LOGIN IN ROLE lab_admin;
CREATE ROLE desk_user LOGIN IN ROLE lab_operator;
CREATE ROLE desk_view LOGIN IN ROLE lab_guest;
