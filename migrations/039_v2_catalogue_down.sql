-- Undo 039 (catalogue). The old catalogue tables were never touched.
DROP TABLE IF EXISTS inventory.rate_card;
DROP FUNCTION IF EXISTS inventory.rate_card_no_overlap();
DROP TABLE IF EXISTS inventory.item_addons;
DROP TABLE IF EXISTS inventory.items;
