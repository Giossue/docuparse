-- Typos in very long words are not worth correcting, and levenshtein rejects over 255 characters.
CREATE OR REPLACE FUNCTION docuparse.corrections(query text)
RETURNS TABLE (word text, suggestion text)
LANGUAGE sql STABLE AS $$
    SELECT asked.word, closest.word
    FROM docuparse.words(query) AS asked (word)
    CROSS JOIN LATERAL (
        SELECT CASE
            WHEN length(asked.word) NOT BETWEEN 4 AND 64 THEN 0
            WHEN length(asked.word) < 7 THEN 1
            ELSE 2
        END AS max_edits
    ) AS allowed
    CROSS JOIN LATERAL (
        SELECT term.word
        FROM docuparse.term
        WHERE allowed.max_edits > 0
          AND term.word % asked.word
          AND CASE WHEN length(term.word) <= 66 THEN
              levenshtein_less_equal(term.word, asked.word, allowed.max_edits) <= allowed.max_edits
          END
        ORDER BY levenshtein(left(term.word, 66), asked.word), similarity(term.word, asked.word) DESC, term.word
        LIMIT 1
    ) AS closest
    WHERE cardinality(docuparse.stems(asked.word)) > 0
      AND NOT EXISTS (
          SELECT FROM docuparse.term WHERE term.stems @> docuparse.stems(asked.word)
      )
$$;

CREATE OR REPLACE FUNCTION docuparse.refresh_terms(target_client int) RETURNS void
LANGUAGE sql AS $$
    SELECT pg_advisory_xact_lock(hashtext('docuparse.term'), target_client);
    DELETE FROM docuparse.term WHERE client_id = target_client;
    INSERT INTO docuparse.term (client_id, word, stems)
    SELECT DISTINCT target_client, word, docuparse.stems(word)
    FROM docuparse.section, docuparse.words(search_text) AS word
    WHERE client_id = target_client AND cardinality(docuparse.stems(word)) > 0;
$$;
