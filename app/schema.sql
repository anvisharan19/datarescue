CREATE TABLE IF NOT EXISTS imports (
    id          uuid PRIMARY KEY,
    filename    text NOT NULL,
    status      text NOT NULL CHECK (status IN ('uploaded', 'queued', 'processing', 'ready', 'approved', 'failed')),
    headers     jsonb NOT NULL,
    suggested   jsonb NOT NULL,
    mapping     jsonb,
    attempts    int NOT NULL DEFAULT 0,
    report      jsonb,
    error       text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz
);
ALTER TABLE imports ADD COLUMN IF NOT EXISTS preview jsonb NOT NULL DEFAULT '[]';
CREATE INDEX IF NOT EXISTS imports_waiting ON imports (created_at) WHERE status IN ('queued', 'processing');

-- One line per spreadsheet row. raw is never changed; person says who the row belongs to now.
CREATE TABLE IF NOT EXISTS source_rows (
    import_id uuid NOT NULL REFERENCES imports ON DELETE CASCADE,
    row_no    int  NOT NULL,
    raw       jsonb NOT NULL,
    clean     jsonb NOT NULL,
    issues    jsonb NOT NULL,
    person    int  NOT NULL,
    PRIMARY KEY (import_id, row_no)
);
-- The row number the user sees in Excel, counting the header and any blank rows.
ALTER TABLE source_rows ADD COLUMN IF NOT EXISTS line int NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS rows_by_person ON source_rows (import_id, person);

-- Every merge remembers exactly which rows it moved, which is what makes undo possible.
CREATE TABLE IF NOT EXISTS merges (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    import_id  uuid NOT NULL REFERENCES imports ON DELETE CASCADE,
    kept       int  NOT NULL,
    absorbed   int  NOT NULL,
    moved      int[] NOT NULL,
    row_a      int  NOT NULL,
    row_b      int  NOT NULL,
    score      real NOT NULL,
    reasons    jsonb NOT NULL,
    source     text NOT NULL CHECK (source IN ('automatic', 'person')),
    created_at timestamptz NOT NULL DEFAULT now(),
    undone_at  timestamptz
);
CREATE INDEX IF NOT EXISTS merges_by_import ON merges (import_id, id);

CREATE TABLE IF NOT EXISTS reviews (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    import_id  uuid NOT NULL REFERENCES imports ON DELETE CASCADE,
    row_a      int  NOT NULL,
    row_b      int  NOT NULL,
    score      real NOT NULL,
    reasons    jsonb NOT NULL,
    decision   text CHECK (decision IN ('same', 'different')),
    decided_at timestamptz,
    UNIQUE (import_id, row_a, row_b)
);
