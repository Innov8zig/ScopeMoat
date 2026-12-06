// ScopeMoat store schema: constraints for graph/brightline.rl, one statement per line ending in ';'.
// Applied only to a throwaway copy by `python -m experiments.schema_check`; the committed store is opened
// read-only and never altered. Every statement runs on Relate 1.4.0.
CREATE CONSTRAINT system_name_unique IF NOT EXISTS FOR (s:System) REQUIRE s.name IS UNIQUE;
CREATE CONSTRAINT system_name_exists IF NOT EXISTS FOR (s:System) REQUIRE s.name IS NOT NULL;
CREATE CONSTRAINT system_zone_string IF NOT EXISTS FOR (s:System) REQUIRE s.zone IS :: STRING;
CREATE CONSTRAINT system_stores_pan_bool IF NOT EXISTS FOR (s:System) REQUIRE s.stores_pan IS :: BOOLEAN;
CREATE CONSTRAINT system_processes_pan_bool IF NOT EXISTS FOR (s:System) REQUIRE s.processes_pan IS :: BOOLEAN;
CREATE CONSTRAINT baseline_name_unique IF NOT EXISTS FOR (b:Baseline) REQUIRE b.name IS UNIQUE;
CREATE CONSTRAINT connects_segmentation_exists IF NOT EXISTS FOR ()-[r:CONNECTS_TO]-() REQUIRE r.segmentation IS NOT NULL;
CREATE CONSTRAINT sends_data_exists IF NOT EXISTS FOR ()-[r:SENDS]-() REQUIRE r.data IS NOT NULL;
