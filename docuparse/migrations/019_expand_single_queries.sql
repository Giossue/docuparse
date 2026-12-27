-- Related words are only added when there is a single query. An agent sends several, already with the
-- synonyms and terms it expects, and adding ours put worse sections first: see evals/replay.py.
DROP FUNCTION docuparse.rank_sections;
CREATE FUNCTION docuparse.rank_sections(
    query text, max_results int, only_documents text[] DEFAULT NULL, only_collections text[] DEFAULT NULL,
    expand boolean DEFAULT true
) RETURNS TABLE (section_id bigint, rank bigint)
LANGUAGE plpgsql STABLE SET enable_sort = off AS $$
DECLARE
    fields text;
BEGIN
    SELECT string_agg(
        format('bm25_field(%L, %L, %s), bm25_field(%L, %L, %s)',
            'search_text', words, weight, 'heading_text', words, weight / 2),
        ', '
    )
    INTO fields
    FROM docuparse.related_words(query) AS related
    CROSS JOIN LATERAL (
        VALUES (docuparse.search_words(query), 1.0), (related.family, 0.5), (related.synonyms, 0.1)
    ) AS part (words, weight)
    WHERE words IS NOT NULL AND (expand OR weight = 1);

    -- pg_textsearch needs the query text at planning time to use its index.
    RETURN QUERY EXECUTE format(
        $sql$
        SELECT hit.id, row_number() OVER (ORDER BY hit.score, hit.id)
        FROM (
            SELECT section.id, section <@> bm25_query('docuparse.section_bm25', %1$s) AS score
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
        fields, max_results
    ) USING only_documents, only_collections;
END
$$;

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
    ),
    coded AS (
        SELECT query FROM variant
        UNION ALL
        SELECT string_agg(word, ' ' ORDER BY word)
        FROM variant CROSS JOIN LATERAL docuparse.words(variant.query) AS word
        WHERE word ~ '^0[0-9]+$|^[0-9]{5,}$|[0-9].*[a-z-]|[a-z-].*[0-9]'
        GROUP BY variant.query
        -- A query that is only a code would repeat itself.
        HAVING count(*) < (SELECT count(*) FROM docuparse.words(variant.query))
    )
    SELECT ranked.section_id, sum(1.0 / (60 + ranked.rank)) AS score
    FROM coded
    CROSS JOIN LATERAL docuparse.rank_sections(
        coded.query, max_results, only_documents, only_collections, (SELECT count(*) = 1 FROM original)
    ) AS ranked
    GROUP BY ranked.section_id
    ORDER BY score DESC, ranked.section_id
    LIMIT max_results
$$;
