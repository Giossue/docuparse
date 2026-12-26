-- The client comes from the database role, which a session cannot change, instead of a setting.
CREATE OR REPLACE FUNCTION docuparse.current_client() RETURNS int
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT substring(current_user FROM '^docuparse_client_([0-9]{1,9})$')::int
$$;

ALTER ROLE docuparse_agent NOLOGIN PASSWORD NULL;
