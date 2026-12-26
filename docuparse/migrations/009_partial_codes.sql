-- Row security keeps array and trigram operators from using their indexes, because they are not
-- leakproof. Equality is, so known words are recognized here without reading the whole vocabulary.
CREATE TABLE docuparse.stem (
    client_id int NOT NULL REFERENCES docuparse.client ON DELETE CASCADE,
    stem text NOT NULL,
    PRIMARY KEY (client_id, stem)
);
ALTER TABLE docuparse.stem ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_client ON docuparse.stem USING (client_id = docuparse.current_client());
GRANT SELECT ON docuparse.stem TO docuparse_agent;

CREATE OR REPLACE FUNCTION docuparse.refresh_terms(target_client int) RETURNS void
LANGUAGE sql AS $$
    SELECT pg_advisory_xact_lock(hashtext('docuparse.term'), target_client);
    DELETE FROM docuparse.term WHERE client_id = target_client;
    INSERT INTO docuparse.term (client_id, word, stems)
    SELECT target_client, word, docuparse.stems(word)
    FROM (
        SELECT DISTINCT word FROM docuparse.section, docuparse.words(search_text) AS word
        WHERE client_id = target_client
    ) AS used
    WHERE cardinality(docuparse.stems(word)) > 0;
    DELETE FROM docuparse.stem WHERE client_id = target_client;
    INSERT INTO docuparse.stem (client_id, stem)
    SELECT DISTINCT target_client, unnest(stems) FROM docuparse.term WHERE client_id = target_client;
$$;
SELECT docuparse.refresh_terms(id) FROM docuparse.client;

-- A word nobody uses is replaced by what the client's documents do contain: the codes that include
-- it ("0600" finds "LIC-0600") or else the closest word.
CREATE OR REPLACE FUNCTION docuparse.corrections(query text)
RETURNS TABLE (word text, suggestion text)
LANGUAGE sql STABLE AS $$
    -- Stems are computed once per word asked, not once per word stored.
    WITH asked AS MATERIALIZED (
        SELECT word, docuparse.stems(word) AS stems FROM docuparse.words(query) AS word
    ),
    unknown AS MATERIALIZED (
        SELECT asked.word, CASE
            WHEN length(asked.word) NOT BETWEEN 4 AND 64 THEN 0
            WHEN length(asked.word) < 7 THEN 1
            ELSE 2
        END AS max_edits
        FROM asked
        WHERE cardinality(asked.stems) > 0
          AND EXISTS (
              SELECT FROM unnest(asked.stems) AS missing
              WHERE NOT EXISTS (
                  SELECT FROM docuparse.stem
                  WHERE stem.client_id = docuparse.current_client() AND stem.stem = missing
              )
          )
    )
    SELECT unknown.word, coalesce(codes.words, closest.word)
    FROM unknown
    LEFT JOIN LATERAL (
        SELECT string_agg(code.word, ' ' ORDER BY code.word) AS words
        FROM (
            SELECT term.word
            FROM docuparse.term
            -- Words only have letters, digits and hyphens, so there are no wildcards to escape.
            WHERE unknown.word ~ '[0-9]' AND length(unknown.word) BETWEEN 3 AND 64
              AND term.word LIKE '%' || unknown.word || '%'
            ORDER BY length(term.word), term.word
            LIMIT 5
        ) AS code
    ) AS codes ON true
    LEFT JOIN LATERAL (
        SELECT term.word
        FROM docuparse.term
        WHERE codes.words IS NULL
          AND unknown.max_edits > 0
          AND term.word % unknown.word
          AND CASE WHEN length(term.word) <= 66 THEN
              levenshtein_less_equal(term.word, unknown.word, unknown.max_edits) <= unknown.max_edits
          END
        ORDER BY levenshtein(left(term.word, 66), unknown.word), similarity(term.word, unknown.word) DESC, term.word
        LIMIT 1
    ) AS closest ON true
    WHERE coalesce(codes.words, closest.word) IS NOT NULL
$$;
