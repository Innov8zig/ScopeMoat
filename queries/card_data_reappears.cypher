// After checkout, where does full card data reappear?
MATCH (c:System {name: 'checkout-api'})-[:SENDS {data: 'PAN'}]->(v:System {is_tokenizer: true})-[:SENDS {data: 'PAN'}]->(d:System)
RETURN v.name AS vault, d.name AS reappears_in, d.role AS role, d.zone AS zone
