MATCH (a:System)-[l:CONNECTS_TO]-(b:System)
WHERE a.name IN ['bi-dashboards', 'orders-api']
RETURN a.name AS system, b.name AS neighbour, b.zone AS zone, l.segmentation AS link
ORDER BY system, neighbour
