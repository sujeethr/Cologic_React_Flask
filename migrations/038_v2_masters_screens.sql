-- 038 · Contracting v2: masters on the Admin screens.
-- * registrations: the Trucks screen now writes vehicle_type_id; size (old B-code, still read by v1 pricing) follows it, and a
--   write of size still sets vehicle_type_id (replaces the one-way trigger of 037).
-- * parties: state_code follows the GSTIN's first two digits whenever a GSTIN is saved.

CREATE OR REPLACE FUNCTION inventory.registrations_vehicle_type() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.vehicle_type_id IS NOT NULL THEN
      NEW.size := (SELECT legacy_code FROM inventory.vehicle_types WHERE vehicle_type_id = NEW.vehicle_type_id);
    ELSE
      NEW.vehicle_type_id := (SELECT vehicle_type_id FROM inventory.vehicle_types WHERE legacy_code = NEW.size);
    END IF;
  ELSIF NEW.vehicle_type_id IS DISTINCT FROM OLD.vehicle_type_id THEN
    NEW.size := (SELECT legacy_code FROM inventory.vehicle_types WHERE vehicle_type_id = NEW.vehicle_type_id);
  ELSIF NEW.size IS DISTINCT FROM OLD.size THEN
    NEW.vehicle_type_id := (SELECT vehicle_type_id FROM inventory.vehicle_types WHERE legacy_code = NEW.size);
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS registrations_vehicle_type ON inventory.registrations;
CREATE TRIGGER registrations_vehicle_type BEFORE INSERT OR UPDATE ON inventory.registrations
    FOR EACH ROW EXECUTE FUNCTION inventory.registrations_vehicle_type();

CREATE OR REPLACE FUNCTION inventory.parties_state_code() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.gstin ~ '^[0-9]{2}' THEN
    NEW.state_code := left(NEW.gstin, 2);
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS parties_state_code ON inventory.parties;
CREATE TRIGGER parties_state_code BEFORE INSERT OR UPDATE OF gstin ON inventory.parties
    FOR EACH ROW EXECUTE FUNCTION inventory.parties_state_code();
