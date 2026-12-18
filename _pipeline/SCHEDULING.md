# Scheduling on YouTube Studio: mandatory read-back

Written 18 Dec 2026 after the Mercy long (WH8f7eAbgNE) went public at the start of its
scheduled day instead of at 20:00 Dubai.

## What actually happened

- The video was scheduled on 17 Dec and the content list showed `مُجدوَل 18‏/12‏/2026`.
- On 18 Dec it was already `علني` with a publish date of 18/12 and views by 09:00.
- The content list shows **the date only, never the time**. So a date-only confirmation
  cannot catch a wrong time. A picker left at `12:00 ص` (midnight) still passes it.
- The upload dialog keeps the picker's value between attempts: after a failed commit
  (`اختيار وقت في المستقبل`), clicking the commit button again commits **whatever the
  picker holds at that moment**, not what was typed earlier.

## Rule: never treat a schedule as done until it is read back

For every upload, in this order:

1. Set the date and the time in the picker.
2. **Read both back** from the picker itself, not from memory:
   - date: the trigger button text, e.g. `19‏/12‏/2026`
   - time: the input value, e.g. `8:00 م` (Arabic 12-hour, ص/م)
   If the time reads `12:00 ص` when it should be an evening slot, the value never took:
   focus the input, retype it, read it again.
3. Click `ضبط الجدول الزمني` only after the checks panel says
   `اكتملت عمليات التحقّق، ولم يتمّ العثور على أي مشاكل`.
4. Wait for the toast `تمّت جدولة الفيديو`.
5. Re-open the video (`/video/<id>/edit`) and read the visibility section:
   - `مُجدوَل` = scheduled (good, but the date/time still need the picker check below)
   - `علني` with a publish date = **FAILURE**: it is live. Go back in and reschedule.
6. Re-open the visibility dialog and read the date and time again. They must match the
   intended slot exactly. Close without changing anything.

## Failure handling

- If step 5 shows `علني` for something that was meant to be scheduled, treat it as an
  incident: report it to Main with the video id and the actual publish date, and do not
  quietly re-upload a duplicate.
- If the commit button stays disabled or the dialog stays open with an error, do not
  click blindly again: re-read the picker, fix the time, then click once.

## Slots in use (Dubai, Studio clock is GMT+4)

- Arabic long: 20:00
- English long: 20:00
- Arabic shorts: 13:00, 15:00, 17:00, 18:00 (Q&A last)
- English shorts: 14:00, 16:00, 18:00, 19:00 (Q&A last)
- TikTok English shorts: 21:00, 22:00, 23:00
