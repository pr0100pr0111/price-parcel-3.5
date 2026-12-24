CREATE TABLE file_contents(sha256 TEXT PRIMARY KEY, content BLOB NOT NULL);
CREATE TABLE artifact_paths(
 id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, version TEXT NOT NULL,
 parent INTEGER REFERENCES artifact_paths, sha256 TEXT NOT NULL REFERENCES file_contents,
 records INTEGER, headers TEXT
);
CREATE INDEX by_hash ON artifact_paths(sha256);
CREATE VIEW artifacts AS
 SELECT id,path,version,parent,sha256,content,records,headers
 FROM artifact_paths JOIN file_contents USING(sha256);
CREATE TABLE sites(site_id TEXT PRIMARY KEY, position INTEGER UNIQUE, metadata TEXT NOT NULL);
CREATE TABLE queue(position INTEGER PRIMARY KEY, page_id TEXT UNIQUE,
 site_id TEXT REFERENCES sites, url TEXT UNIQUE, locator TEXT, metadata TEXT);
CREATE TABLE sections(id INTEGER PRIMARY KEY, site_id TEXT, url TEXT, name TEXT,
 UNIQUE(site_id,url,name));
CREATE TABLE sources(artifact INTEGER REFERENCES artifact_paths, n INTEGER,
 section INTEGER REFERENCES sections, page_id TEXT, locator TEXT, encoding TEXT,
 sha256 TEXT, status TEXT, fields TEXT, PRIMARY KEY(artifact,n));
CREATE VIEW html_sources AS SELECT s.*,a.path,a.content FROM sources s
 JOIN artifacts a ON a.sha256=s.sha256 AND a.path LIKE '%.html';
CREATE TABLE offer_values(id INTEGER PRIMARY KEY,
 section INTEGER REFERENCES sections, row_key TEXT, row_order TEXT, service_name TEXT,
 price_type TEXT, amount TEXT, amount_max TEXT, condition TEXT, parser_version TEXT,
 fields TEXT NOT NULL);
CREATE INDEX offer_identity ON offer_values(row_key);
CREATE TABLE offer_positions(
 artifact INTEGER REFERENCES artifact_paths, n INTEGER,
 value_id INTEGER NOT NULL REFERENCES offer_values, PRIMARY KEY(artifact,n)
) WITHOUT ROWID;
CREATE VIEW offers AS
 SELECT artifact,n,section,row_key,row_order,service_name,price_type,amount,amount_max,
        condition,parser_version,fields
 FROM offer_positions JOIN offer_values ON value_id=offer_values.id;
CREATE TABLE sample(row_key TEXT PRIMARY KEY, artifact INTEGER REFERENCES artifact_paths,
 gold INTEGER, n INTEGER, FOREIGN KEY(gold,n) REFERENCES offer_positions(artifact,n));
CREATE TABLE reviews(artifact INTEGER REFERENCES artifact_paths, n INTEGER,
 row_key TEXT REFERENCES sample, reviewer TEXT, checked TEXT, fields TEXT,
 PRIMARY KEY(artifact,n), UNIQUE(row_key,reviewer));
CREATE TABLE measurements(artifact INTEGER REFERENCES artifact_paths, n INTEGER,
 method TEXT, parser_version TEXT, volume_pages TEXT, mode TEXT, seconds TEXT,
 losses TEXT, fields TEXT, PRIMARY KEY(artifact,n));
CREATE TABLE metrics(artifact INTEGER REFERENCES artifact_paths, n INTEGER,
 method TEXT, split TEXT, site_id TEXT, precision TEXT, recall TEXT, fields TEXT,
 PRIMARY KEY(artifact,n));
CREATE TABLE errors(artifact INTEGER REFERENCES artifact_paths, n INTEGER,
 error_id TEXT, method TEXT, error_type TEXT, root_cause TEXT, fields TEXT,
 PRIMARY KEY(artifact,n));
CREATE TABLE events(artifact INTEGER REFERENCES artifact_paths, n INTEGER,
 url TEXT, at TEXT, status TEXT, fields TEXT, PRIMARY KEY(artifact,n));
CREATE TABLE evidence(artifact INTEGER REFERENCES artifact_paths, n INTEGER,
 site_id TEXT, fields TEXT, PRIMARY KEY(artifact,n));
CREATE VIEW runs AS SELECT id AS run_id,version,path,records FROM artifacts
 WHERE path LIKE '%predictions%.csv';
