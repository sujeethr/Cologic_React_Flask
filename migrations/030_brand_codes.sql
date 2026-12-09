-- 030: customer codes C## -> BR## (C stays for contract lines; B## is taken by transport resources).
UPDATE inventory.brands SET customer_code = 'BR' || substring(customer_code FROM 2)
 WHERE customer_code ~ '^C[0-9]+$';
