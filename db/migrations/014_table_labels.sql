-- Every label of a table can be searched, although its description only lists the first ones.
ALTER TABLE docuparse.section ADD COLUMN labels text NOT NULL DEFAULT '';
ALTER TABLE docuparse.section ALTER COLUMN search_text SET EXPRESSION AS (
    docuparse.fold(title || E'\n' || path || E'\n' || body || E'\n' || labels)
);
