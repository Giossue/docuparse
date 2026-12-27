-- Search by families of words, and by synonyms with less weight.
--
-- Weights and `b` were chosen with our own questions and checked with 1,400 public ones in Spanish:
-- see odd/tasks/familias-de-palabras.md.

-- Folded text without the stop words that folding hides from Postgres, whose list has accents: "más",
-- "sí" or "están" counted as rare words. "Cuánto" was never in that list. "Tenía" and "sería" still
-- count, because without accents they are also a parasite and "serious".
CREATE FUNCTION docuparse.search_words(value text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
    SELECT regexp_replace(docuparse.fold(value), $re$(?x) (?<![[:alnum:]-]) (?:
        cuanta|cuantas|cuanto|cuantos|eramos|estabamos|estais|estan|estara|estaran|estaras|estare
        |estareis|estaria|estariais|estariamos|estarian|estarias|esteis|esten|estes|estuvieramos
        |estuviesemos|fueramos|fuesemos|habeis|habia|habiais|habiamos|habian|habias|habra|habran|habras
        |habre|habreis|habria|habriais|habriamos|habrian|habrias|hayais|hubieramos|hubiesemos|mas|mia
        |mias|mio|mios|seais|sera|seran|seras|sere|sereis|seriais|seriamos|serian|si|tambien|tendra
        |tendran|tendras|tendre|tendreis|tendria|tendriais|tendriamos|tendrian|tendrias|teneis|tengais
        |teniais|teniamos|tenian|tuvieramos|tuviesemos
    ) (?![[:alnum:]-])$re$, '', 'g')
$$;

CREATE OR REPLACE FUNCTION docuparse.stems(value text) RETURNS text[]
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
    SELECT tsvector_to_array(to_tsvector('pg_catalog.spanish', docuparse.search_words(value)))
$$;

-- A word of the client for each stem: a query can only ask for words, and a stem is not always one.
ALTER TABLE docuparse.stem ADD COLUMN word text;

CREATE OR REPLACE FUNCTION docuparse.refresh_terms(target_client int) RETURNS void
LANGUAGE sql AS $$
    SELECT pg_advisory_xact_lock(hashtext('docuparse.term'), target_client);
    DELETE FROM docuparse.term WHERE client_id = target_client;
    INSERT INTO docuparse.term (client_id, word, stems)
    SELECT target_client, word, stems
    FROM (
        SELECT word, docuparse.stems(word) AS stems
        FROM (
            SELECT DISTINCT word FROM docuparse.section, docuparse.words(search_text) AS word
            WHERE client_id = target_client
        ) AS used
    ) AS stemmed
    WHERE cardinality(stems) > 0;
    DELETE FROM docuparse.stem WHERE client_id = target_client;
    INSERT INTO docuparse.stem (client_id, stem, word)
    SELECT target_client, stem, min(word) FILTER (WHERE cardinality(stems) = 1)
    FROM docuparse.term, unnest(stems) AS stem
    WHERE client_id = target_client
    GROUP BY stem;
$$;
SELECT docuparse.refresh_terms(id) FROM docuparse.client;

GRANT SELECT ON docuparse.word_group TO docuparse_agent;

-- Words the client's documents use that are related to the query, without the query's own.
CREATE FUNCTION docuparse.related_words(query text, OUT family text, OUT synonyms text)
LANGUAGE sql STABLE AS $$
    WITH asked AS MATERIALIZED (SELECT docuparse.stems(query) AS stems),
    related AS MATERIALIZED (
        SELECT stem, bool_or(kind = 'family') AS is_family
        FROM asked
        JOIN docuparse.word_group ON word_group.stems && asked.stems
        CROSS JOIN LATERAL unnest(word_group.stems) AS stem
        WHERE stem <> ALL (asked.stems)
        GROUP BY stem
    )
    SELECT string_agg(word, ' ' ORDER BY word) FILTER (WHERE is_family),
           string_agg(word, ' ' ORDER BY word) FILTER (WHERE NOT is_family)
    FROM related
    JOIN docuparse.stem USING (stem)
    WHERE stem.client_id = docuparse.current_client()
$$;

-- Long sections were punished too much: b was 0.75.
DROP INDEX docuparse.section_bm25;
CREATE INDEX section_bm25 ON docuparse.section
    USING bm25 (search_text, heading_text) WITH (text_config = 'pg_catalog.spanish', b = 0.4);
ANALYZE docuparse.section;

CREATE OR REPLACE FUNCTION docuparse.rank_sections(
    query text, max_results int, only_documents text[] DEFAULT NULL, only_collections text[] DEFAULT NULL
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
    WHERE words IS NOT NULL;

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
