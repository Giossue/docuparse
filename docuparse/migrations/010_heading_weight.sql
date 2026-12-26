-- Words in a heading count half as much again. Weights from 0.25 to 5 were compared on our own
-- questions; above 0.5 products and codes got worse.
ALTER TABLE docuparse.section ADD COLUMN heading_text text NOT NULL
    GENERATED ALWAYS AS (docuparse.fold(path)) STORED;
DROP INDEX docuparse.section_bm25;
CREATE INDEX section_bm25 ON docuparse.section
    USING bm25 (search_text, heading_text) WITH (text_config = 'pg_catalog.spanish');
ANALYZE docuparse.section;

CREATE OR REPLACE FUNCTION docuparse.rank_sections(
    query text, max_results int, only_documents text[] DEFAULT NULL, only_collections text[] DEFAULT NULL
) RETURNS TABLE (section_id bigint, rank bigint)
LANGUAGE plpgsql STABLE SET enable_sort = off AS $$
BEGIN
    -- pg_textsearch needs the query text at planning time to use its index.
    RETURN QUERY EXECUTE format(
        $sql$
        SELECT hit.id, row_number() OVER (ORDER BY hit.score, hit.id)
        FROM (
            SELECT section.id, section <@> bm25_query(
                'docuparse.section_bm25',
                bm25_field('search_text', %1$L, 1.0),
                bm25_field('heading_text', %1$L, 0.5)
            ) AS score
            FROM docuparse.section
            WHERE ($1 IS NULL AND $2 IS NULL) OR EXISTS (
                SELECT FROM docuparse.document
                JOIN docuparse.collection ON collection.client_id = document.client_id
                    AND collection.id = document.collection_id
                WHERE document.client_id = section.client_id AND document.id = section.document_id
                  AND ($1 IS NULL OR document.slug = ANY ($1))
                  AND ($2 IS NULL OR collection.name = ANY ($2))
            )
            ORDER BY score
            LIMIT %2$s
        ) AS hit
        WHERE hit.score < 0
        $sql$,
        docuparse.fold(query), max_results
    ) USING only_documents, only_collections;
END
$$;

-- Same result as before, but each query is corrected only once.
CREATE OR REPLACE FUNCTION docuparse.search_sections(
    queries text[], max_results int, only_documents text[] DEFAULT NULL, only_collections text[] DEFAULT NULL
) RETURNS TABLE (section_id bigint, score numeric)
LANGUAGE sql STABLE AS $$
    WITH original AS MATERIALIZED (
        SELECT DISTINCT query FROM unnest(queries) AS query
    ),
    fix AS MATERIALIZED (
        SELECT original.query, found.word, found.suggestion
        FROM original CROSS JOIN LATERAL docuparse.corrections(original.query) AS found
    ),
    variant AS MATERIALIZED (
        SELECT CASE
            WHEN count(fix.suggestion) = 0 THEN original.query
            ELSE string_agg(coalesce(fix.suggestion, asked.word), ' ')
        END AS query
        FROM original
        CROSS JOIN LATERAL docuparse.words(original.query) AS asked (word)
        LEFT JOIN fix ON fix.query = original.query AND fix.word = asked.word
        GROUP BY original.query
    )
    SELECT ranked.section_id, sum(1.0 / (60 + ranked.rank)) AS score
    FROM variant
    CROSS JOIN LATERAL docuparse.rank_sections(
        variant.query, max_results, only_documents, only_collections
    ) AS ranked
    GROUP BY ranked.section_id
    ORDER BY score DESC, ranked.section_id
    LIMIT max_results
$$;
