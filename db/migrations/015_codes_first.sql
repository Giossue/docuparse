-- Codes in a query are also searched on their own. In a long list, an exact code scored below short
-- sections that shared a common word of the question. Plain numbers and years are not codes.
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
        coded.query, max_results, only_documents, only_collections
    ) AS ranked
    GROUP BY ranked.section_id
    ORDER BY score DESC, ranked.section_id
    LIMIT max_results
$$;
