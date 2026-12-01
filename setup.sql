-- Run in Supabase SQL Editor before deploying.
CREATE OR REPLACE FUNCTION public.santa_enroll(p_id uuid,p_recipient uuid,p_hash text,p_animal text,p_gifts text[])
RETURNS void LANGUAGE plpgsql SET search_path=public AS $$
BEGIN
 IF cardinality(p_gifts) IS NULL OR cardinality(p_gifts)<1 OR cardinality(p_gifts)>3 OR EXISTS(SELECT 1 FROM unnest(p_gifts) g WHERE g IS NULL OR btrim(g)='') THEN RAISE EXCEPTION 'Invalid wishlist'; END IF;
 UPDATE participants SET pin_hash=p_hash, animal_codename=p_animal,is_enrolled=true,enrolled_at=now() WHERE participant_id=p_id AND NOT is_enrolled;
 IF NOT FOUND THEN RAISE EXCEPTION 'Already enrolled'; END IF;
 INSERT INTO assignments(giver_id,recipient_id) VALUES(p_id,p_recipient);
 INSERT INTO wishlist(participant_id,gift_name,preference_rank) SELECT p_id,g,ord FROM unnest(p_gifts) WITH ORDINALITY AS t(g,ord);
END; $$;
CREATE OR REPLACE FUNCTION public.santa_update_wishlist(p_id uuid,p_gifts text[])
RETURNS void LANGUAGE plpgsql SET search_path=public AS $$
BEGIN
 IF cardinality(p_gifts) IS NULL OR cardinality(p_gifts)<1 OR cardinality(p_gifts)>3 OR EXISTS(SELECT 1 FROM unnest(p_gifts) g WHERE g IS NULL OR btrim(g)='') THEN RAISE EXCEPTION 'Invalid wishlist'; END IF;
 PERFORM 1 FROM participants WHERE participant_id=p_id AND is_enrolled FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Not enrolled'; END IF;
 DELETE FROM wishlist WHERE participant_id=p_id;
 INSERT INTO wishlist(participant_id,gift_name,preference_rank) SELECT p_id,g,ord FROM unnest(p_gifts) WITH ORDINALITY AS t(g,ord);
END; $$;
CREATE OR REPLACE FUNCTION public.santa_pin_result(p_id uuid,p_ok boolean)
RETURNS boolean LANGUAGE plpgsql SET search_path=public AS $$
DECLARE p participants%ROWTYPE;
BEGIN
 SELECT * INTO p FROM participants WHERE participant_id=p_id AND is_enrolled FOR UPDATE;
 IF NOT FOUND OR (p.locked_until IS NOT NULL AND p.locked_until>now()) THEN RETURN false; END IF;
 IF p_ok THEN UPDATE participants SET failed_pin_attempts=0,locked_until=NULL WHERE participant_id=p_id; RETURN true; END IF;
 UPDATE participants SET failed_pin_attempts=CASE WHEN coalesce(p.failed_pin_attempts,0)>=4 THEN 0 ELSE coalesce(p.failed_pin_attempts,0)+1 END,locked_until=CASE WHEN coalesce(p.failed_pin_attempts,0)>=4 THEN now()+interval '10 minutes' ELSE NULL END WHERE participant_id=p_id;
 RETURN false;
END; $$;
REVOKE ALL ON FUNCTION public.santa_enroll(uuid,uuid,text,text,text[]) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.santa_update_wishlist(uuid,text[]) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.santa_pin_result(uuid,boolean) FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.santa_enroll(uuid,uuid,text,text,text[]) TO service_role;
GRANT EXECUTE ON FUNCTION public.santa_update_wishlist(uuid,text[]) TO service_role;
GRANT EXECUTE ON FUNCTION public.santa_pin_result(uuid,boolean) TO service_role;
