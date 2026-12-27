-- What people call something and what the documents call it: "hoja rosa" is the "nota de crédito".
-- It points to a document and a path, not to a section id, because ids change with every new version.
CREATE TABLE docuparse.alias (
    client_id int NOT NULL,
    id bigint GENERATED ALWAYS AS IDENTITY,
    said text NOT NULL,
    stems text[] NOT NULL CHECK (cardinality(stems) BETWEEN 1 AND 6),
    means text NOT NULL,
    document_id int NOT NULL,
    path text NOT NULL,
    times int NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    confirmed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (client_id, id),
    UNIQUE (client_id, stems, document_id, path),
    FOREIGN KEY (client_id, document_id) REFERENCES docuparse.document ON DELETE CASCADE
);
ALTER TABLE docuparse.alias ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_client ON docuparse.alias USING (client_id = docuparse.current_client());
-- An agent can add and confirm. Only the administrator corrects or deletes.
GRANT SELECT, INSERT ON docuparse.alias TO docuparse_agent;
GRANT UPDATE (means, times, confirmed_at) ON docuparse.alias TO docuparse_agent;

-- Aliases whose words are all in one of the queries. Those whose section is gone, or no longer uses
-- the words that explain them, are left out.
CREATE FUNCTION docuparse.recall(
    queries text[], max_results int, only_documents text[] DEFAULT NULL, only_collections text[] DEFAULT NULL
) RETURNS TABLE (said text, means text, document text, path text, section_id bigint, times int)
LANGUAGE sql STABLE AS $$
    WITH asked AS MATERIALIZED (
        SELECT docuparse.stems(query) AS stems FROM unnest(queries) AS query
    ),
    -- Matched first: checking the section costs more than comparing words.
    matched AS MATERIALIZED (
        SELECT * FROM docuparse.alias
        WHERE client_id = docuparse.current_client()
          AND EXISTS (SELECT FROM asked WHERE asked.stems @> alias.stems)
    )
    SELECT matched.said, matched.means, document.slug, document.title || ' > ' || matched.path, place.id, matched.times
    FROM matched
    JOIN docuparse.document ON document.client_id = matched.client_id AND document.id = matched.document_id
    JOIN docuparse.collection ON collection.client_id = document.client_id AND collection.id = document.collection_id
    CROSS JOIN LATERAL (
        SELECT section.id
        FROM docuparse.section
        WHERE section.client_id = matched.client_id AND section.document_id = matched.document_id
          AND section.path = matched.path
          AND docuparse.stems(section.search_text) @> docuparse.stems(matched.means)
        ORDER BY section.position
        LIMIT 1
    ) AS place
    WHERE (only_documents IS NULL OR document.slug = ANY (only_documents))
      AND (only_collections IS NULL OR collection.name = ANY (only_collections))
    ORDER BY cardinality(matched.stems) DESC, matched.times DESC, matched.confirmed_at DESC, matched.id
    LIMIT max_results
$$;
