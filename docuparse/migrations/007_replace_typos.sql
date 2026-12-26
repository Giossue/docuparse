-- Reciprocal rank fusion over every query, with typos replaced by the client's own words.
-- Searching the original too would only count its common words twice: a word is corrected when no
-- section contains it, so it finds nothing by itself.
CREATE OR REPLACE FUNCTION docuparse.search_sections(
    queries text[], max_results int, only_documents text[] DEFAULT NULL, only_collections text[] DEFAULT NULL
) RETURNS TABLE (section_id bigint, score numeric)
LANGUAGE sql STABLE AS $$
    WITH variant (query) AS (
        SELECT CASE
            WHEN count(fix.suggestion) = 0 THEN original.query
            ELSE string_agg(coalesce(fix.suggestion, asked.word), ' ')
        END
        FROM unnest(queries) WITH ORDINALITY AS original (query, number)
        CROSS JOIN LATERAL docuparse.words(original.query) AS asked (word)
        LEFT JOIN docuparse.corrections(original.query) AS fix ON fix.word = asked.word
        GROUP BY original.number, original.query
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
