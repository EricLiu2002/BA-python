-- SQLite schema. Only portable types (INTEGER, TEXT) so the same file can be opened by
-- the Android app. Dates are ISO-8601 text (YYYY-MM-DD); timestamps are ISO-8601 UTC text.
-- Foreign keys are enforced because the connection URL sets foreign_keys=true.

CREATE TABLE category (
                          id   INTEGER PRIMARY KEY AUTOINCREMENT,
                          name TEXT    NOT NULL UNIQUE
);

CREATE TABLE transaction_entry (
                                   id           INTEGER PRIMARY KEY AUTOINCREMENT,
                                   type         TEXT    NOT NULL CHECK (type IN ('COST', 'EARNING')),
                                   amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
                                   entry_date   TEXT    NOT NULL,
                                   category_id  INTEGER NOT NULL REFERENCES category (id),
                                   note         TEXT,
                                   created_at   TEXT    NOT NULL,
                                   updated_at   TEXT    NOT NULL
);

-- Serves the monthly list: range on entry_date, newest first.
CREATE INDEX ix_transaction_entry_date_created ON transaction_entry (entry_date, created_at);
