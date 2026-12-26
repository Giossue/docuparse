ALTER TABLE docuparse.section
    ADD COLUMN first_page int,
    ADD COLUMN last_page int,
    ADD CHECK (first_page <= last_page);
