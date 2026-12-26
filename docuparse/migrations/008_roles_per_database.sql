-- Roles belong to the whole server. Naming them after the database keeps the credentials of one
-- installation from opening the client with the same id in another.
CREATE OR REPLACE FUNCTION docuparse.current_client() RETURNS int
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT CASE
        WHEN starts_with(current_user, current_database() || '_client_')
        THEN substring(current_user FROM '_client_([0-9]{1,10})$')::int
    END
$$;
