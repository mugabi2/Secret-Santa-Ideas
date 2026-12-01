import hashlib
import hmac
import random
import re
import streamlit as st
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from supabase import create_client

st.set_page_config(page_title="DIP Secret Santa", page_icon="🎄", layout="centered")
ANIMALS = """Secretarybird|African Leopard|Honey Badger|Silverback Gorilla|Black Mamba|African Lion|Cheetah|African Elephant|White Rhino|Black Rhino|Hippopotamus|Giraffe|Plains Zebra|Mountain Zebra|African Buffalo|Wildebeest|Impala|Kudu|Eland|Topi|Waterbuck|Bushbuck|Sitatunga|Oryx|Springbok|Gazelle|Warthog|Bush Pig|Meerkat|Caracal|Serval|African Civet|Genet|Aardvark|Pangolin|Porcupine|Rock Hyrax|Bat-eared Fox|Jackal|Spotted Hyena|Striped Hyena|African Wild Dog|Nile Crocodile|Monitor Lizard|Shoebill|Crowned Crane|African Fish Eagle|Martial Eagle|Bateleur|Ostrich|Marabou Stork|Kingfisher|Hornbill|Turaco|Flamingo|Pelican|Otter|Chimpanzee|Colobus Monkey|Baboon|Vervet Monkey|Duiker|Bongo|Okapi|Giant Forest Hog|Sable Antelope""".split("|")
ph = PasswordHasher()
@st.cache_resource
def db():
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_SECRET_KEY"])
def pin_material(pin):
    return hmac.new(st.secrets["PIN_PEPPER"].encode(), pin.encode(), hashlib.sha256).hexdigest()
def valid_pin(pin):
    return re.fullmatch(r"[0-9]{4}",pin) is not None
def get_gifts(pid):
    return db().table("wishlist").select("gift_name,preference_rank").eq("participant_id",pid).order("preference_rank").execute().data
def fields(defaults=None):
    defaults = defaults or []
    return [st.text_input(f"My gift preference {i+1}" + (" (required)" if i==0 else " (optional)"),value=defaults[i] if i<len(defaults) else "",max_chars=250,key=f"gift_{i}") for i in range(3)]
def clean(gifts):
    return [g.strip() for g in gifts if g.strip()]
def render():
    st.title("🎄 DIP Secret Santa 2026")
    st.caption("Less guessing. Better gifting. Minimum gift value: UGX 100,000.")
    people = db().table("participants").select("participant_id,full_name,is_enrolled,animal_codename,enrolled_at").order("full_name").execute().data
    names = {p["participant_id"]:p["full_name"] for p in people}
    enrolled = [p for p in people if p["is_enrolled"]]
    a,b,c=st.columns(3)
    a.metric("Participants",len(people)); b.metric("Enrolled",len(enrolled)); c.metric("Pending",len(people)-len(enrolled))
    st.progress(len(enrolled)/len(people) if people else 0)
    st.markdown("**Recently enrolled**")
    recent=sorted(enrolled,key=lambda p:p["enrolled_at"] or "",reverse=True)[:5]
    for p in recent:
        st.text("✓ "+(p["animal_codename"] or "Mystery animal"))
    if not recent: st.caption("Be the first to join the safari!")
    st.divider()
    pid=st.session_state.get("participant_id")
    if pid and pid in names:
        me=next(p for p in people if p["participant_id"]==pid)
        if not me["is_enrolled"]:
            st.session_state.pop("participant_id",None); st.rerun()
        st.subheader("Welcome, "+(me["animal_codename"] or "Secret Santa"))
        if st.button("Sign out"):
            st.session_state.clear(); st.rerun()
        own=get_gifts(pid)
        if not own:
            st.warning("Submit your own wishlist to unlock your recipient.")
        with st.expander("My Christmas Wishlist",expanded=not own):
            with st.form("edit"):
                st.markdown("**What I wish to receive from my Secret Santa.**")
                gifts=fields([g["gift_name"] for g in own])
                save=st.form_submit_button("Save wishlist")
            if save:
                if not gifts[0].strip(): st.error("Enter your first gift preference.")
                else:
                    db().rpc("santa_update_wishlist",{"p_id":pid,"p_gifts":clean(gifts)}).execute()
                    st.rerun()
        if not own: return
        assignments=db().table("assignments").select("recipient_id").eq("giver_id",pid).execute().data
        if not assignments:
            st.warning("No assignment found. Contact the organizer."); return
        rid=assignments[0]["recipient_id"]
        st.subheader("🎁 "+names.get(rid,"Your recipient")+"'s wishlist")
        target=next((p for p in people if p["participant_id"]==rid),None)
        gifts=get_gifts(rid) if target and target["is_enrolled"] else []
        if gifts:
            for i,g in enumerate(gifts,1): st.text(f"{i}. {g['gift_name']}")
        else: st.info("Your person has not submitted a wishlist yet. Check back later.")
        if st.button("Refresh wishlist"): st.rerun()
        return
    st.subheader("Join or access your wishlist")
    chosen=st.selectbox("Your name",list(names),format_func=names.get,index=None,placeholder="Select your name")
    if not chosen: return
    # Always show the same entry screen; do not reveal enrollment status for other names.
    pin=st.text_input("Your four-digit PIN (create one on your first visit)",type="password",max_chars=4)
    if st.button("Continue",type="primary"):
        if not valid_pin(pin): st.error("Enter exactly four digits."); return
        record=db().table("participants").select("is_enrolled,pin_hash").eq("participant_id",chosen).single().execute().data
        if record["is_enrolled"]:
            ok=False
            try: ok=ph.verify(record["pin_hash"],pin_material(pin))
            except (VerificationError,TypeError,ValueError): pass
            allowed=db().rpc("santa_pin_result",{"p_id":chosen,"p_ok":ok}).execute().data
            if not allowed: st.error("Incorrect PIN or temporarily locked. Try later."); return
            st.session_state.clear(); st.session_state["participant_id"]=chosen; st.rerun()
        else:
            st.session_state["pending_id"]=chosen
            st.session_state["pending_hash"]=ph.hash(pin_material(pin))
    if st.session_state.get("pending_id")!=chosen: return
    with st.form("enroll"):
        recipient=st.selectbox("Who are you buying a Christmas gift for?",[p for p in names if p!=chosen],format_func=names.get,index=None,placeholder="Select your assigned recipient",help="Select the person assigned to you during the Secret Santa draw.")
        st.divider()
        st.subheader("🎁 My Christmas Wishlist")
        st.markdown("**What I wish to receive from my Secret Santa.**")
        st.caption("Enter gifts you would personally love to receive, not gifts you plan to buy for your recipient.")
        gifts=fields()
        st.caption("Minimum gift budget: UGX 100,000")
        submit=st.form_submit_button("Submit my wishlist & reveal my recipient’s wishlist",type="primary")
    if submit:
        if not recipient or not gifts[0].strip(): st.error("Choose your recipient and enter at least one gift."); return
        used={p["animal_codename"] for p in enrolled}
        available=[a for a in ANIMALS if a not in used]
        if not available: st.error("Contact the organizer: no codenames available."); return
        try:
            db().rpc("santa_enroll",{"p_id":chosen,"p_recipient":recipient,"p_hash":st.session_state["pending_hash"],"p_animal":random.SystemRandom().choice(available),"p_gifts":clean(gifts)}).execute()
        except Exception:
            st.error("Enrollment could not be saved. Check your selection or try again; contact the organizer if it persists."); return
        st.session_state.clear(); st.session_state["participant_id"]=chosen; st.rerun()

try:
    render()
except Exception:
    st.error("The app could not connect or complete the request. Please try again or contact the organizer.")
