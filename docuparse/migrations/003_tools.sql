-- The sentence that shares most stems with the queries, or the first one.
CREATE FUNCTION docuparse.snippet(body text, query_stems text[], max_length int) RETURNS text
LANGUAGE sql STABLE AS $$
    SELECT CASE
        WHEN length(sentence) > max_length THEN left(sentence, max_length - 1) || '…'
        ELSE sentence
    END
    FROM regexp_split_to_table(body, '(?<=[.!?])\s+') WITH ORDINALITY AS part (sentence, number)
    ORDER BY (
        SELECT count(*) FROM unnest(docuparse.stems(sentence)) AS stem WHERE stem = ANY (query_stems)
    ) DESC, number
    LIMIT 1
$$;

-- Always score through the BM25 index. The planner may otherwise read small tables in full, and
-- that path rounds scores differently, so ties could move as other data changes.
ALTER FUNCTION docuparse.rank_sections SET enable_sort = off;
