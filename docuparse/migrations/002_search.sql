-- Closest known word for each query word the client's documents never use.
CREATE FUNCTION docuparse.corrections(query text)
RETURNS TABLE (word text, suggestion text)
LANGUAGE sql STABLE AS $$
    SELECT asked.word, closest.word
    FROM docuparse.words(query) AS asked (word)
    CROSS JOIN LATERAL (
        SELECT CASE
            WHEN length(asked.word) < 4 THEN 0
            WHEN length(asked.word) < 7 THEN 1
            ELSE 2
        END AS max_edits
    ) AS allowed
    CROSS JOIN LATERAL (
        SELECT term.word
        FROM docuparse.term
        WHERE term.word % asked.word
          AND levenshtein_less_equal(term.word, asked.word, allowed.max_edits) <= allowed.max_edits
        ORDER BY levenshtein(term.word, asked.word), similarity(term.word, asked.word) DESC, term.word
        LIMIT 1
    ) AS closest
    WHERE allowed.max_edits > 0
      AND cardinality(docuparse.stems(asked.word)) > 0
      AND NOT EXISTS (
          SELECT FROM docuparse.term WHERE term.stems @> docuparse.stems(asked.word)
      )
$$;

-- Sections that share at least one stem with the query, best first.
CREATE FUNCTION docuparse.rank_sections(
    query text, max_results int, only_documents text[] DEFAULT NULL, only_collections text[] DEFAULT NULL
) RETURNS TABLE (section_id bigint, rank bigint)
LANGUAGE plpgsql STABLE AS $$
BEGIN
    -- pg_textsearch needs the query text at planning time to use its index.
    RETURN QUERY EXECUTE format(
        $sql$
        SELECT hit.id, row_number() OVER (ORDER BY hit.score, hit.id)
        FROM (
            SELECT section.id, section.search_text <@> to_bm25query(%L, 'docuparse.section_bm25') AS score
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
            LIMIT %s
        ) AS hit
        WHERE hit.score < 0
        $sql$,
        docuparse.fold(query), max_results
    ) USING only_documents, only_collections;
END
$$;

-- Reciprocal rank fusion over every query, plus a corrected copy (half weight) of those with typos.
CREATE FUNCTION docuparse.search_sections(
    queries text[], max_results int, only_documents text[] DEFAULT NULL, only_collections text[] DEFAULT NULL
) RETURNS TABLE (section_id bigint, score numeric)
LANGUAGE sql STABLE AS $$
    WITH variant (query, weight) AS (
        SELECT query, 1.0 FROM unnest(queries) AS query
        UNION ALL
        SELECT string_agg(coalesce(fix.suggestion, asked.word), ' '), 0.5
        FROM unnest(queries) WITH ORDINALITY AS original (query, number)
        CROSS JOIN LATERAL docuparse.words(original.query) AS asked (word)
        LEFT JOIN LATERAL docuparse.corrections(original.query) AS fix ON fix.word = asked.word
        GROUP BY original.number
        HAVING count(fix.suggestion) > 0
    )
    SELECT ranked.section_id, sum(variant.weight / (60 + ranked.rank)) AS score
    FROM variant
    CROSS JOIN LATERAL docuparse.rank_sections(
        variant.query, max_results, only_documents, only_collections
    ) AS ranked
    GROUP BY ranked.section_id
    ORDER BY score DESC, ranked.section_id
    LIMIT max_results
$$;
