/*
  ONE CONFIG FILE FOR THE WHOLE KIT.

  The two offer pages, the six policy pages, the message-pack filler and the
  Python tools all read their names, numbers and addresses from here.
  Change a value here and it changes everywhere. Nothing else in the repo
  may spell the brand name (a test checks this).

  HOW TO EDIT
  - Keep the shape below: "key": value, one per line, double quotes.
    The Python tools read this same file, so keep it plain (no functions).
  - A value in [SQUARE BRACKETS] means "a person has not filled this yet".
    The page shows a team note at the top until every one is filled.
  - Put only true things here. No made-up families, no stock photos,
    no numbers that are not real.

  KEYS
  brand_name          Working name. NOT trademark-checked. Change it here only.
  founder_name        The front person: the one real person the buyer talks to,
                      who answers WhatsApp from 9 am to 9 pm India time.
  founder_photo       Path to that person's real photo, e.g. "media/founder.jpg".
  front_takes_calls   true only when the front person has agreed to take
                      WhatsApp calls from buyers. The page then offers a call.
  city                City the team works from.
  business_name       The seller's business name, shown with the address.
  business_address    Postal address for the page and the Contact page.
  payment_name        The name the buyer sees on the UPI payment screen. It can
                      differ from business_name when the account is in a
                      person's own name. Copy it from a real Rs 1 test payment.
  whatsapp_digits     WhatsApp Business number, digits only, with country
                      code, no plus sign. Example shape: "9198XXXXXXXX".
  whatsapp_display    The same number as people read it.
  email               Contact email.
  card_route_live     LOCK 1. false keeps everything for buyers abroad shut:
                      abroad.html hides its offer, and the page check refuses
                      to publish abroad.html, the abroad messages and the
                      abroad ads. Set it to true only when a foreign card
                      charge and a refund have both worked AND the provider
                      has accepted the truthful written description of the
                      service, in writing. Not before.
  card_provider       The card payment provider whose page the buyer pays on.
  card_statement_name The name the buyer sees on the card statement.
  tax_line_abroad     One true sentence: is any tax added to $49 and $69?
                      Ask the accountant.
  card_consent_line   Off while empty. If the lawyer says a buyer abroad must
                      be told something at payment (for example about a right
                      to cancel), put the lawyer's sentence here.
  english_voice_checked_by
                      LOCK 2. While this is empty, no page, message or ad may
                      mention narration in English: the page check fails if
                      one does. Write a name here only after an English voice
                      has been judged by outside listeners, with Indian names
                      in the test.
  tax_line_en         One true sentence about GST and bills, in English,
  tax_line_hinglish   and the same in Hinglish. Ask the accountant first.
  site_url            The live address of the page, once the domain is bought.
  policy_date         Date the lawyer-approved policies take effect.
  grievance_name      Person who handles complaints and privacy requests.
  writing_service     The AI writing service the script writer sends text to.
                      tools/script_writer.py is built for this one service. If
                      the tool is ever pointed at another, change this too.
  voice_service       Name of the AI voice service the team chose.
  unpaid_delete_days  Days after the photos arrive within which an unpaid
                      buyer's photos are deleted. The founders' decision: 7.
  paid_delete_days    Days after the clean film is sent within which a paid
                      buyer's photos are deleted. The policy drafts say 30;
                      the lawyer must confirm it. Both numbers must match the
                      tracker and every page, policy and message (the page
                      check compares them).
  governing_law       Courts and law line for the Terms. The lawyer fills it.
  hinglish_checked_by Name of the native speaker who read the Hinglish text.
  music_tracks        Up to 6 licensed instrumental tracks. Each one:
                      {"title": "Track name", "file": "media/music/1.mp3"}
                      Add a track only after its licence is read and it
                      covers paid films made for clients.
  samples             Real sample films only: the stage 0 films of the team's own
                      parents. The page says exactly that, so list nothing else.
                      Each one:
                      {"title": "Occasion, city", "video": "media/samples/1.mp4",
                       "poster": "media/samples/1.jpg",
                       "page_consent_date": "2027-01-10",
                       "ads_consent_date": "", "social_consent_date": ""}
                      The three dates are three separate written consents. A
                      sample without page_consent_date is not shown on the page.
                      An ad clip may be cut only from a sample with
                      ads_consent_date. If consent is withdrawn, clear the date
                      and take the film down. Ship the list empty.
*/
window.KIT_CONFIG = {
  "brand_name": "Yaadgaar Film",
  "founder_name": "[FOUNDER NAME]",
  "founder_photo": "",
  "front_takes_calls": false,
  "city": "[CITY]",
  "business_name": "[BUSINESS NAME]",
  "business_address": "[BUSINESS ADDRESS]",
  "payment_name": "[NAME ON PAYMENT SCREEN]",
  "card_route_live": false,
  "card_provider": "[CARD PAYMENT PROVIDER]",
  "card_statement_name": "[NAME ON CARD STATEMENT]",
  "tax_line_abroad": "[TAX LINE ABROAD]",
  "card_consent_line": "",
  "english_voice_checked_by": "",
  "whatsapp_digits": "",
  "whatsapp_display": "[WHATSAPP NUMBER]",
  "email": "[EMAIL]",
  "tax_line_en": "[TAX LINE]",
  "tax_line_hinglish": "[TAX LINE]",
  "site_url": "[SITE URL]",
  "policy_date": "[POLICY DATE]",
  "grievance_name": "[GRIEVANCE CONTACT NAME]",
  "writing_service": "Claude (made by Anthropic)",
  "voice_service": "[VOICE SERVICE NAME]",
  "unpaid_delete_days": 7,
  "paid_delete_days": 30,
  "governing_law": "[GOVERNING LAW AND COURTS]",
  "hinglish_checked_by": "",
  "music_tracks": [],
  "samples": []
};
