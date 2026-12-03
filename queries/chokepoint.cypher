MATCH (snap:Snapshot) WHERE snap.policy = 'in_scope' AND snap.max_hops = 30
MATCH p = (u:System WHERE NOT u.cde AND NOT u.skip)-[first:REACH WHERE first.seg IN ['none', 'restricted']]->(n1:System WHERE NOT n1.cde)
      ((x:System WHERE NOT x.cde)-[hop:REACH WHERE hop.seg IN ['none', 'restricted']
          AND (hop.relay = 'usable' OR (hop.relay = 'unrecorded' AND hop.seg = 'restricted'))
      ]->(y:System)){1,30}
WHERE last(nodes(p)).cde
WITH u, p, reduce(labels = [head(relationships(p)).op], r IN tail(relationships(p)) |
       reduce(out = [], t IN labels | out + [t2 IN
         (CASE WHEN 'any' IN r.ops OR t IN r.ops THEN [t] WHEN t = 'any' THEN r.ops ELSE [] END)
         WHERE r.op = 'any' OR t2 = 'any' OR t2 = r.op |
         CASE WHEN r.op = 'any' THEN t2 ELSE r.op END])) AS labels
WHERE size(labels) > 0
WITH collect(p) AS paths
UNWIND paths AS p
UNWIND relationships(p) AS h
WITH size(paths) AS total_paths, h.rid AS hop, h.seg AS seg, h.relay AS relay,
     count(DISTINCT p) AS paths_through, collect(DISTINCT head(nodes(p)).name) AS sources
RETURN hop, seg, relay, size(sources) AS source_systems, paths_through, total_paths, sources
ORDER BY source_systems DESC, paths_through DESC, hop
