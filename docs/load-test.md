# Authorized load test

Answers one question: how many visitors at once can the site serve before it slows down or fails?
Code: `backend/siteveriq/load.py`, screen: `/load`.

- Who: owners and admins, only for a hostname whose control is proven. The proof is read again every 5 seconds during the test.
- What: GET requests for up to 10 pages of the same site. A visitor opens a page about every second. No forms, no addresses
  that sign out or delete. Images and scripts of the page are not requested, so real browsers cost the site more than this.
- How much: at most 50 visitors for 120 seconds, one test per organization and site at a time, two on the machine
  (`SITEVERIQ_LOAD_MAX_VISITORS`, `SITEVERIQ_LOAD_MAX_SECONDS`, `SITEVERIQ_LOAD_MAX_TESTS`). Customers cannot raise this.
- Steps: 1 visitor (what is normal for this site), then 25%, 50% and 100% of the chosen number.
- Stops by itself: 20% errors in the last 5 seconds, or a 95th percentile above 8 seconds. Anyone in the organization can stop it.
- Verdict: the largest group with less than 1% errors and a 95th percentile that is under a second or at most double the first step.

The visitors come from one machine and one address: a CDN or firewall may treat them differently from real people.
