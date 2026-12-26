CREATE EXTENSION IF NOT EXISTS pg_textsearch;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;
CREATE EXTENSION IF NOT EXISTS fuzzystrmatch;
CREATE EXTENSION IF NOT EXISTS ltree;

CREATE SCHEMA docuparse;

-- Spanish text without accents, ready for the native 'spanish' configuration.
-- Chaining unaccent before spanish_stem breaks plurals: the stemmer needs the accent in
-- "-ción" to reach the same stem as "-ciones". Restoring it keeps both forms together.
CREATE FUNCTION docuparse.fold(value text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
    SELECT regexp_replace(
        lower(public.unaccent('public.unaccent'::regdictionary, value)),
        '([cs])ion\M', '\1ión', 'g'
    )
$$;

CREATE FUNCTION docuparse.stems(value text) RETURNS text[]
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
    SELECT tsvector_to_array(to_tsvector('pg_catalog.spanish', docuparse.fold(value)))
$$;

-- NULL when no client is set, so every policy below fails closed.
CREATE FUNCTION docuparse.current_client() RETURNS int
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT nullif(current_setting('docuparse.client_id', true), '')::int
$$;

CREATE TABLE docuparse.client (
    id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    slug text NOT NULL UNIQUE
);

CREATE TABLE docuparse.collection (
    client_id int NOT NULL REFERENCES docuparse.client ON DELETE CASCADE,
    id int GENERATED ALWAYS AS IDENTITY,
    name text NOT NULL,
    PRIMARY KEY (client_id, id),
    UNIQUE (client_id, name)
);

CREATE TABLE docuparse.document (
    client_id int NOT NULL,
    id int GENERATED ALWAYS AS IDENTITY,
    collection_id int NOT NULL,
    slug text NOT NULL,
    title text NOT NULL,
    version int NOT NULL DEFAULT 1,
    content_hash bytea NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (client_id, id),
    UNIQUE (client_id, slug),
    FOREIGN KEY (client_id, collection_id) REFERENCES docuparse.collection ON DELETE CASCADE
);

-- One partition per client: BM25 statistics are local to each partition, so one client's
-- documents never change another client's ranking.
CREATE TABLE docuparse.section (
    client_id int NOT NULL,
    id bigint GENERATED ALWAYS AS IDENTITY,
    document_id int NOT NULL,
    position int NOT NULL,
    title text NOT NULL,
    path text NOT NULL,
    body text NOT NULL,
    search_text text NOT NULL GENERATED ALWAYS AS (
        docuparse.fold(title || E'\n' || path || E'\n' || body)
    ) STORED,
    PRIMARY KEY (client_id, id),
    UNIQUE (client_id, document_id, position),
    FOREIGN KEY (client_id, document_id) REFERENCES docuparse.document ON DELETE CASCADE
) PARTITION BY LIST (client_id);

CREATE INDEX section_bm25 ON docuparse.section
    USING bm25 (search_text) WITH (text_config = 'pg_catalog.spanish');

-- Words each client actually uses, to correct typos against real vocabulary.
CREATE TABLE docuparse.term (
    client_id int NOT NULL REFERENCES docuparse.client ON DELETE CASCADE,
    word text NOT NULL,
    stems text[] NOT NULL,
    PRIMARY KEY (client_id, word)
);
CREATE INDEX term_word_trgm ON docuparse.term USING gin (word gin_trgm_ops);
CREATE INDEX term_stems ON docuparse.term USING gin (stems);

CREATE FUNCTION docuparse.create_client(new_slug text) RETURNS int
LANGUAGE plpgsql AS $$
DECLARE
    new_id int;
BEGIN
    INSERT INTO docuparse.client (slug) VALUES (new_slug) RETURNING id INTO new_id;
    EXECUTE format(
        'CREATE TABLE docuparse.section_c%s PARTITION OF docuparse.section FOR VALUES IN (%s)',
        new_id, new_id
    );
    RETURN new_id;
END
$$;

CREATE FUNCTION docuparse.words(value text) RETURNS SETOF text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
    SELECT DISTINCT match[1]
    FROM regexp_matches(docuparse.fold(value), '([[:alnum:]]+(?:-[[:alnum:]]+)*)', 'g') AS match
$$;

CREATE FUNCTION docuparse.refresh_terms(target_client int) RETURNS void
LANGUAGE sql AS $$
    DELETE FROM docuparse.term WHERE client_id = target_client;
    INSERT INTO docuparse.term (client_id, word, stems)
    SELECT DISTINCT target_client, word, docuparse.stems(word)
    FROM docuparse.section, docuparse.words(search_text) AS word
    WHERE client_id = target_client AND cardinality(docuparse.stems(word)) > 0;
$$;

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'docuparse_agent') THEN
        CREATE ROLE docuparse_agent NOLOGIN;
    END IF;
END
$$;

ALTER TABLE docuparse.client ENABLE ROW LEVEL SECURITY;
ALTER TABLE docuparse.collection ENABLE ROW LEVEL SECURITY;
ALTER TABLE docuparse.document ENABLE ROW LEVEL SECURITY;
ALTER TABLE docuparse.section ENABLE ROW LEVEL SECURITY;
ALTER TABLE docuparse.term ENABLE ROW LEVEL SECURITY;

CREATE POLICY own_client ON docuparse.client USING (id = docuparse.current_client());
CREATE POLICY own_client ON docuparse.collection USING (client_id = docuparse.current_client());
CREATE POLICY own_client ON docuparse.document USING (client_id = docuparse.current_client());
CREATE POLICY own_client ON docuparse.section USING (client_id = docuparse.current_client());
CREATE POLICY own_client ON docuparse.term USING (client_id = docuparse.current_client());

REVOKE EXECUTE ON FUNCTION docuparse.create_client, docuparse.refresh_terms FROM PUBLIC;
GRANT USAGE ON SCHEMA docuparse TO docuparse_agent;
-- Only the parent table: the agent cannot name another client's partition.
GRANT SELECT ON docuparse.client, docuparse.collection, docuparse.document,
    docuparse.section, docuparse.term TO docuparse_agent;
