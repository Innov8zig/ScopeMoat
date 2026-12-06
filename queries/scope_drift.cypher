// What entered scope between snapshot $x and snapshot $y (both loaded into one database, tagged by s.snap).
// A system "enters scope" if it is in confirmed scope (CDE or OTHER) in $y and in neither class in $x;
// it "moves into the CDE" if it is OTHER in $x and CDE in $y. The set difference is this query's
// OPTIONAL MATCH plus WHERE; nothing outside Relate compares the two snapshots.
MATCH (y:System {snap: $y})
WHERE y.scope IN ['CDE', 'OTHER']
OPTIONAL MATCH (x:System {snap: $x, name: y.name})
WITH y, x, CASE WHEN x IS NULL OR NOT x.scope IN ['CDE', 'OTHER'] THEN 'enters scope'
                WHEN x.scope = 'OTHER' AND y.scope = 'CDE' THEN 'moves into the CDE' END AS drift
WHERE drift IS NOT NULL
RETURN drift, y.name AS system, coalesce(x.scope, 'absent') AS in_x, y.scope AS in_y, y.path AS path_in_y
ORDER BY drift, system
