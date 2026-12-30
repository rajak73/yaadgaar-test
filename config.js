/*
  ONE CONFIG FILE FOR THE WHOLE KIT.

  The offer page, the six policy pages, the message-pack filler and the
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
  founder_name        The one real person who fronts the service.
  founder_photo       Path to that person's real photo, e.g. "media/founder.jpg".
  city                City the team works from.
  business_name       The name the buyer sees on the UPI / payment page.
  business_address    Postal address for the Contact page.
  whatsapp_digits     WhatsApp Business number, digits only, with country
                      code, no plus sign. Example shape: "9198XXXXXXXX".
  whatsapp_display    The same number as people read it.
  email               Contact email.
  tax_line_en         One true sentence about GST and bills, in English,
  tax_line_hinglish   and the same in Hinglish. Ask the accountant first.
  site_url            The live address of the page, once the domain is bought.
  policy_date         Date the lawyer-approved policies take effect.
  grievance_name      Person who handles complaints and privacy requests.
  voice_service       Name of the AI voice service the team chose.
  moving_photo_service Name of the tool used when a buyer asks for face movement.
  governing_law       Courts and law line for the Terms. The lawyer fills it.
  hinglish_checked_by Name of the native speaker who read the Hinglish text.
  music_tracks        Up to 6 licensed instrumental tracks. Each one:
                      {"title": "Track name", "file": "media/music/1.mp3"}
                      Add a track only after its licence is read and it
                      covers paid films made for clients.
  samples             Real sample films only. Each one:
                      {"title": "Occasion, city", "video": "media/samples/1.mp4",
                       "poster": "media/samples/1.jpg",
                       "public_consent_date": "2027-01-03"}
                      A sample without public_consent_date is not shown.
                      The page prints the true count of this list. Ship it empty.
*/
window.KIT_CONFIG = {
  "brand_name": "Yaadgaar Film",
  "founder_name": "[FOUNDER NAME]",
  "founder_photo": "",
  "city": "[CITY]",
  "business_name": "[BUSINESS NAME]",
  "business_address": "[BUSINESS ADDRESS]",
  "whatsapp_digits": "",
  "whatsapp_display": "[WHATSAPP NUMBER]",
  "email": "[EMAIL]",
  "tax_line_en": "[TAX LINE]",
  "tax_line_hinglish": "[TAX LINE]",
  "site_url": "[SITE URL]",
  "policy_date": "[POLICY DATE]",
  "grievance_name": "[GRIEVANCE CONTACT NAME]",
  "voice_service": "[VOICE SERVICE NAME]",
  "moving_photo_service": "[MOVING PHOTO SERVICE NAME]",
  "governing_law": "[GOVERNING LAW AND COURTS]",
  "hinglish_checked_by": "",
  "music_tracks": [],
  "samples": []
};
