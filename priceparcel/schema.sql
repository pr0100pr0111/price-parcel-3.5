CREATE TABLE artifacts(
 id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, version TEXT NOT NULL,
 parent INTEGER REFERENCES artifacts, sha256 TEXT NOT NULL, content BLOB NOT NULL,
 records INTEGER, headers TEXT
);
CREATE INDEX by_hash ON artifacts(sha256);
CREATE TABLE sites(site_id TEXT PRIMARY KEY, position INTEGER UNIQUE, metadata TEXT NOT NULL);
CREATE TABLE queue(position INTEGER PRIMARY KEY, page_id TEXT UNIQUE,
 site_id TEXT REFERENCES sites, url TEXT UNIQUE, locator TEXT, metadata TEXT);
CREATE TABLE sections(id INTEGER PRIMARY KEY, site_id TEXT, url TEXT, name TEXT,
 UNIQUE(site_id,url,name));
CREATE TABLE sources(artifact INTEGER REFERENCES artifacts, n INTEGER,
 section INTEGER REFERENCES sections, page_id TEXT, locator TEXT, encoding TEXT,
 sha256 TEXT, status TEXT, fields TEXT, PRIMARY KEY(artifact,n));
CREATE VIEW html_sources AS SELECT s.*,a.path,a.content FROM sources s
 JOIN artifacts a ON a.sha256=s.sha256 AND a.path LIKE '%.html';
CREATE TABLE offers(artifact INTEGER REFERENCES artifacts, n INTEGER,
 section INTEGER REFERENCES sections, row_key TEXT, row_order TEXT, service_name TEXT,
 price_type TEXT, amount TEXT, amount_max TEXT, condition TEXT, parser_version TEXT,
 fields TEXT NOT NULL, PRIMARY KEY(artifact,n));
CREATE INDEX offer_identity ON offers(row_key);
CREATE TABLE sample(row_key TEXT PRIMARY KEY, artifact INTEGER REFERENCES artifacts,
 gold INTEGER, n INTEGER, FOREIGN KEY(gold,n) REFERENCES offers(artifact,n));
CREATE TABLE reviews(artifact INTEGER REFERENCES artifacts, n INTEGER,
 row_key TEXT REFERENCES sample, reviewer TEXT, checked TEXT, fields TEXT,
 PRIMARY KEY(artifact,n), UNIQUE(row_key,reviewer));
CREATE TABLE measurements(artifact INTEGER REFERENCES artifacts, n INTEGER,
 method TEXT, parser_version TEXT, volume_pages TEXT, mode TEXT, seconds TEXT,
 losses TEXT, fields TEXT, PRIMARY KEY(artifact,n));
CREATE TABLE metrics(artifact INTEGER REFERENCES artifacts, n INTEGER,
 method TEXT, split TEXT, site_id TEXT, precision TEXT, recall TEXT, fields TEXT,
 PRIMARY KEY(artifact,n));
CREATE TABLE errors(artifact INTEGER REFERENCES artifacts, n INTEGER,
 error_id TEXT, method TEXT, error_type TEXT, root_cause TEXT, fields TEXT,
 PRIMARY KEY(artifact,n));
CREATE TABLE events(artifact INTEGER REFERENCES artifacts, n INTEGER,
 url TEXT, at TEXT, status TEXT, fields TEXT, PRIMARY KEY(artifact,n));
CREATE TABLE evidence(artifact INTEGER REFERENCES artifacts, n INTEGER,
 site_id TEXT, fields TEXT, PRIMARY KEY(artifact,n));
CREATE VIEW runs AS SELECT id AS run_id,version,path,records FROM artifacts
 WHERE path LIKE '%predictions%.csv';
