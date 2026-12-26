-- A spreadsheet table: its section describes it, so search finds it, and its rows keep their types.
CREATE TABLE docuparse.data_table (
    client_id int NOT NULL,
    section_id bigint NOT NULL,
    columns jsonb NOT NULL, -- [{"name": text, "kind": "number" | "date" | "text"}]
    notes text NOT NULL, -- Units and warnings around the table, repeated with every answer
    PRIMARY KEY (client_id, section_id),
    FOREIGN KEY (client_id, section_id) REFERENCES docuparse.section ON DELETE CASCADE
);
CREATE TABLE docuparse.data_row (
    client_id int NOT NULL,
    section_id bigint NOT NULL,
    position int NOT NULL,
    cells jsonb NOT NULL, -- One value per column, in the same order
    PRIMARY KEY (client_id, section_id, position),
    FOREIGN KEY (client_id, section_id) REFERENCES docuparse.data_table ON DELETE CASCADE
);
ALTER TABLE docuparse.data_table ENABLE ROW LEVEL SECURITY;
ALTER TABLE docuparse.data_row ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_client ON docuparse.data_table USING (client_id = docuparse.current_client());
CREATE POLICY own_client ON docuparse.data_row USING (client_id = docuparse.current_client());
GRANT SELECT ON docuparse.data_table, docuparse.data_row TO docuparse_agent;
