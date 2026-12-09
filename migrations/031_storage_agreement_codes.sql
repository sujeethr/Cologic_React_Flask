-- 031: storage agreement headers WH### -> ST### ("warehouse" is the place; the service is storage). Transport stays TH###.
UPDATE inventory.warehouse_agreements SET code = 'ST' || substring(code FROM 3) WHERE code ~ '^WH[0-9]+$';
