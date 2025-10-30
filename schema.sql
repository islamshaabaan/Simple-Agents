-- init_rag_schema_devices.sql
-- Schema for "Identify Similar Devices" RAG Agent
-- Adjust EMBEDDING_DIM if you use a different embedding model.

-- ======= CONFIG ========
-- If you use a different embedder, set this dimension accordingly.
-- e.g. all-MiniLM-L6-v2 => 384, OpenAI text-embedding-3-small => 1536, nomic-embed-text.v1 => 768
-- Edit the two occurrences of 384 below if needed.
-- ========================

-- 1) Enable vector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- 2) Master table: one row per device (logical device record / 510(k) entry / product)
CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,                -- use FDA k-number if available (K#######) or UUID
    source TEXT,                        -- e.g., 'openFDA', 'manual-ingest', 'manufacturer'
    device_name TEXT,                   -- official device name
    intended_use TEXT,                  -- intended use / indication (short)
    full_summary TEXT,                  -- long text (510k summary / IFU / device description)
    manufacturer TEXT,
    product_code TEXT,                  -- regulatory product code
    k_number TEXT,                      -- 510(k) number (duplicate of id if you choose)
    model_number TEXT,
    clearance_date DATE,
    clearance_type TEXT,                -- Traditional / Special / Abbreviated
    fda_summary_url TEXT,               -- link to FDA page / PDF
    ifu_url TEXT,                       -- link to IFU (if available)
    keywords TEXT[],                    -- extracted keywords for filtering
    metadata JSONB DEFAULT '{}' ,       -- flexible field for any extra info
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
    embedding VECTOR(768)               -- change dimension if using another embedder
);

-- 3) Chunk table: store text chunks (optional / recommended for large documents)
--    Each chunk links to a parent device record. Use chunk-level retrieval for higher accuracy.
CREATE TABLE IF NOT EXISTS device_chunks (
    chunk_id TEXT PRIMARY KEY,          -- UUID or composite id like "<k_number>_c0"
    device_id TEXT REFERENCES devices(id) ON DELETE CASCADE,
    chunk_index INT,                    -- order of chunk within document
    chunk_text TEXT,
    chunk_excerpt TEXT,                 -- short excerpt (first N chars) for quick display
    chunk_embedding VECTOR(768),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
);

-- 4) Indexes for vector search + filtering
-- Vector ANN index (ivfflat) for devices table embedding
CREATE INDEX IF NOT EXISTS idx_devices_embedding_ivfflat
ON devices USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- Vector ANN index for chunks
CREATE INDEX IF NOT EXISTS idx_chunks_embedding_ivfflat
ON device_chunks USING ivfflat (chunk_embedding vector_cosine_ops) WITH (lists = 200);

-- Full-text search index on intended_use + full_summary (fallback textual search)
CREATE INDEX IF NOT EXISTS idx_devices_fulltext ON devices USING GIN (
  to_tsvector('english', coalesce(intended_use,'') || ' ' || coalesce(full_summary,''))
);

-- Logs of user queries and matched results
CREATE TABLE IF NOT EXISTS rag_queries (
    query_id SERIAL PRIMARY KEY,
    query_text TEXT NOT NULL,
    query_embedding VECTOR(768),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
);

CREATE TABLE IF NOT EXISTS rag_results (
    result_id SERIAL PRIMARY KEY,
    query_id INT REFERENCES rag_queries(query_id) ON DELETE CASCADE,
    device_id TEXT REFERENCES devices(id),
    similarity FLOAT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
);

-- Useful b-tree indexes for filtering/sorting
CREATE INDEX IF NOT EXISTS idx_devices_clearance_date ON devices (clearance_date);
CREATE INDEX IF NOT EXISTS idx_devices_product_code ON devices (product_code);
CREATE INDEX IF NOT EXISTS idx_devices_manufacturer ON devices (manufacturer);

-- 5) Helper view for quick card info (materialized if you prefer)
CREATE OR REPLACE VIEW device_cards AS
SELECT
  id AS device_id,
  device_name,
  intended_use,
  manufacturer,
  product_code,
  k_number,
  clearance_date,
  fda_summary_url,
  LEFT(full_summary, 1500) AS summary_excerpt
FROM devices;

-- Optional: materialize the view if you expect many reads (run manually to refresh)
-- CREATE MATERIALIZED VIEW device_cards_mat AS SELECT * FROM device_cards;
-- CREATE INDEX IF NOT EXISTS idx_device_cards_device_name ON device_cards_mat (device_name);

-- 6) Trigger to keep updated_at current
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at = now();
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_devices_update ON devices;
CREATE TRIGGER trg_devices_update
BEFORE UPDATE ON devices
FOR EACH ROW
EXECUTE FUNCTION set_updated_at();

-- End of schema
